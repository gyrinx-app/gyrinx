"""Resolve choices for a gang pick before buying it, then apply them together.

The caller supplies ordered bindings from the library. Only the selected IDs
and the reviewed revision come from the player. The purchase command locks
the campaign before the gang for holding choices, validates the offer, takes
payment and records live references in the same operation as the picks.
"""

from collections import defaultdict
from dataclasses import asdict, dataclass, replace
from json import dumps

from django.core.signing import Signer
from django.db.models import prefetch_related_objects

from n26.core import select
from n26.core.browse import usability_for
from n26.core.card import Node, build_gang_card, build_modifier_index, carriers
from n26.core.effects import compute
from n26.core.models import Assignment, CampaignMembership, Gang, Miniature
from n26.core.operations import Refusal
from n26.core.skill_selection import content_key, known_on
from n26.core.status import INACTIVE
from n26.library.models import (
    AssetType,
    Pickable,
    PicklistMember,
    ProfileType,
    Slot,
    Subtype,
)
from n26.library.models.assignable import USABLE_BY_LISTS
from n26.library.models.modifier import EFFECT_FIELDS, SCOPE_FIELDS
from n26.library.staged import sees_staged


@dataclass(frozen=True)
class FighterTargets:
    subtype: Subtype | None = None
    exclude: bool = False
    profile_type: ProfileType | None = None

    def matches(self, fighter):
        if self.profile_type and not select.Has(self.profile_type).matches(fighter):
            return False
        if self.subtype is None:
            return True
        return select.Has(self.subtype).matches(fighter) != self.exclude


@dataclass(frozen=True)
class HoldingTargets:
    asset_type: AssetType | None = None


@dataclass(frozen=True)
class FormationInput:
    """A choice's bounds come from its slot. A live reference can be optional."""

    key: str
    prompt: str
    source: Slot | FighterTargets | HoldingTargets
    required: bool = True
    target_key: str = ""


@dataclass(frozen=True)
class FormationOption:
    key: str
    label: str
    summary: str = ""


@dataclass(frozen=True)
class FormationQuestion:
    key: str
    prompt: str
    minimum: int
    maximum: int
    target_key: str
    options: tuple[FormationOption, ...]
    repeats: bool = False


@dataclass(frozen=True)
class FormationReview:
    questions: tuple[FormationQuestion, ...]
    complete: bool
    revision: str


def _validate_inputs(inputs):
    earlier = set()
    slots = set()
    keys = set()
    for item in inputs:
        if not item.key or item.key in keys:
            raise ValueError("Each formation input needs a unique key.")
        keys.add(item.key)
        source = item.source
        if item.target_key and (
            not isinstance(source, Slot) or item.target_key not in earlier
        ):
            raise ValueError("Only a slot can target an earlier required fighter.")
        if isinstance(source, Slot):
            if source.pk in slots:
                raise ValueError("A slot can only be bound once.")
            slots.add(source.pk)
        elif isinstance(source, FighterTargets):
            if source.exclude and source.subtype is None:
                raise ValueError("Choose a subtype to exclude.")
            if item.required:
                earlier.add(item.key)
        elif not isinstance(source, HoldingTargets):
            raise ValueError("Unknown formation input.")
    return keys


def _available(content, pick, staged):
    return (
        content.pack_id == pick.pack_id
        and not content.archived
        and (staged or not content.staged)
    )


def _choices(gang, pick, inputs, source):
    """Use the same computed grant paths before and after purchase."""
    card = build_gang_card(gang, with_statlines=False)
    with_models = any(isinstance(item.source, FighterTargets) for item in inputs)
    members = card.members if with_models else {}
    if source is None:
        # A bare pick has no effects. Link the preview to a virtual offer.
        node = Node(pick, key=object(), chosen_for_key=object())
        card.roots.append(node)
        for member in members.values():
            member.roots.append(replace(node, broadcast=True))
        key = node.key
    else:
        key = source.pk
    index = build_modifier_index(carriers(card, *members.values()))
    computed = {None: compute(card, index)}
    fighters = []
    if members:
        fighters = list(
            Miniature.objects.filter(membership__gang=gang, membership__archived=False)
            .exclude(status__in=INACTIVE)
            .order_by("name", "pk")
        )
        computed.update(
            (m.pk, compute(members[m.pk], index)) for m in fighters if m.pk in members
        )
    grants = {
        (host, choice.slot.pk)
        for host, result in computed.items()
        for choice in result.choices
        if choice.slot is not None
        and choice.anchor is not None
        and choice.anchor.key == key
        and not choice.picks
    }
    return card.holdings, fighters, computed, grants


def _catalogue(inputs, pick, staged):
    """Read the ordered picklists once, including direct power grants."""
    ids = [item.source.pk for item in inputs if isinstance(item.source, Slot)]
    slots = {
        slot.pk: slot
        for slot in Slot.objects.filter(pk__in=ids).select_related(
            "slot_type", "picklist"
        )
    }
    for slot in slots.values():
        if (
            not all(
                _available(x, pick, staged)
                for x in (slot, slot.slot_type, slot.picklist)
            )
            or slot.picklist.slot_type_id != slot.slot_type_id
            or slot.mode != Slot.Mode.STANDARD
            or slot.hidden
            or slot.follows_status
            or slot.picklist.dice
        ):
            raise Refusal("This choice is no longer available.")
    if len(slots) != len(ids):
        raise Refusal("This choice is no longer available.")
    lists = defaultdict(list)
    members = (
        PicklistMember.available_for_choices(
            [slot.picklist_id for slot in slots.values()], include_staged=staged
        )
        .filter(
            pack_id=pick.pack_id,
            pickable__pack_id=pick.pack_id,
            pickable__record_only=False,
        )
        .prefetch_related("pickable__modifiers__adds_assignable__power")
    )
    for member in members:
        lists[member.picklist_id].append(member)
    if any(item.target_key for item in inputs):
        prefetch_related_objects(
            list(members),
            *(
                f"pickable__modifiers__adds_assignable__power__{field}"
                for field in USABLE_BY_LISTS
            ),
        )
    return slots, lists


def _slot_options(slot, members, target, pick, staged):
    if target is not None:
        known = known_on(target.card) | {content_key(c.thing) for c in target.powers}
        fighter = usability_for(target)
        # As in the skill picker, access to a discipline comes from its
        # placement on this fighter, independently of use restrictions.
        placed = {row.category.pk for row in target.placements}
    for member in members:
        option = member.pickable
        if option.slot_type_id != slot.slot_type_id:
            continue
        if target is not None and any(
            not _available(modifier, pick, staged)
            or not _available(power, pick, staged)
            or (power.category_id and power.category_id not in placed)
            or content_key(power) in known
            or not power.is_usable_by(fighter)
            for modifier in option.modifiers.all()
            if modifier.adds_assignable_id and (power := modifier.adds_assignable.power)
        ):
            continue
        yield member.label, option


def _grant_revisions(option):
    for modifier in option.modifiers.all():
        effect = modifier.adds_assignable
        power = effect.power if effect and effect.power_id else None
        yield (
            modifier.pk,
            modifier.modified,
            [
                (name, value)
                for name in (*SCOPE_FIELDS, *EFFECT_FIELDS)
                if (value := getattr(modifier, f"{name}_id")) is not None
            ],
            (power.pk, power.modified) if power else None,
        )


def _selection(options, wanted, maximum, *, repeats):
    choices = {str(obj.pk): obj for _, obj in options}
    if (
        not isinstance(wanted, (tuple, list))
        or not all(isinstance(key, str) and key in choices for key in wanted)
        or len(wanted) > maximum
        or (not repeats and len(set(wanted)) != len(wanted))
    ):
        raise Refusal("Choose from the available options.")
    return tuple(choices[key] for key in wanted)


def _resolve(gang, actor, pick, inputs, selections, *, source=None):
    inputs = tuple(inputs)
    keys = _validate_inputs(inputs)
    if not isinstance(selections, dict) or not keys.issuperset(selections):
        raise Refusal("Review your choices again.")
    staged = sees_staged(actor)
    packs = CampaignMembership.objects.filter(gang=gang, left=None).values(
        "campaign__pack"
    )
    pick = (
        Pickable.objects.selectable(packs=packs, include_staged=staged)
        .filter(pk=pick.pk, record_only=False)
        .first()
    )
    if pick is None:
        raise Refusal("This offer is no longer available.")
    facts = [gang.pk, getattr(actor, "pk", None), pick.pk, pick.modified]
    questions = []
    selected = {}
    complete = True
    slots, lists = _catalogue(inputs, pick, staged)
    if inputs:
        holdings, fighters, computed, grants = _choices(gang, pick, inputs, source)
    for item in inputs:
        kind = item.source
        minimum, maximum = int(item.required), 1
        repeats = False
        if isinstance(kind, FighterTargets):
            dependent = [
                other.source.pk for other in inputs if other.target_key == item.key
            ]
            options = [
                (m.name, m)
                for m in fighters
                if m.pk in computed
                and kind.matches(usability_for(computed[m.pk]))
                and all((m.pk, pk) in grants for pk in dependent)
            ]
            facts.append(
                [
                    "fighter",
                    getattr(kind.subtype, "pk", None),
                    kind.exclude,
                    getattr(kind.profile_type, "pk", None),
                ]
            )
        elif isinstance(kind, HoldingTargets):
            options = [
                (str(h), h)
                for h in holdings
                if kind.asset_type is None
                or h.asset.asset_type_id == kind.asset_type.pk
            ]
            facts.append(["holding", getattr(kind.asset_type, "pk", None)])
        else:
            slot = slots[kind.pk]
            minimum, maximum = slot.min_picks, slot.max_picks
            repeats = slot.slot_type.allows_repeats and maximum > 1
            facts.append(
                [
                    "slot",
                    slot.pk,
                    slot.modified,
                    slot.picklist.modified,
                    slot.slot_type.modified,
                ]
            )
            target = selected.get(item.target_key, ())
            if item.target_key and not target:
                options = []
            else:
                host = target[0].pk if target else None
                if (host, slot.pk) not in grants or (
                    target and slot.assigned_to != Slot.WillBeAssignedTo.BEARER
                ):
                    raise Refusal("This choice is no longer available.")
                options = list(
                    _slot_options(
                        slot,
                        lists[slot.picklist_id],
                        computed[host] if target else None,
                        pick,
                        staged,
                    )
                )
        wanted = selections.get(item.key, ())
        selected[item.key] = _selection(options, wanted, maximum, repeats=repeats)
        complete &= len(wanted) >= minimum
        questions.append(
            FormationQuestion(
                item.key,
                item.prompt,
                minimum,
                maximum,
                item.target_key,
                tuple(
                    FormationOption(str(obj.pk), label, getattr(obj, "summary", ""))
                    for label, obj in options
                ),
                repeats,
            )
        )
        facts.append(
            [
                asdict(questions[-1]),
                list(wanted),
                [
                    [
                        obj.modified,
                        getattr(obj, "status_revision", None),
                        getattr(obj, "ownership_revision", None),
                        list(_grant_revisions(obj))
                        if isinstance(obj, Pickable)
                        else None,
                    ]
                    for _, obj in options
                ],
            ]
        )
    revision = Signer(salt="n26.formation").signature(dumps(facts, default=str))
    return FormationReview(tuple(questions), complete, revision), selected, slots


def review_formation(gang, actor, pick, inputs, selections, *, require_complete=False):
    """Preview without writing. Require complete selections before charging."""
    review, _, _ = _resolve(gang, actor, pick, inputs, selections)
    if require_complete and not review.complete:
        raise Refusal("Complete the required choices before paying.")
    return review


def apply_formation(op, source, inputs, selections, revision):
    """Recheck the purchase under lock and return the picks and live references."""
    if (
        not op.actor
        or not op.actor.is_authenticated
        or not Gang.objects.filter(
            pk=op.gang.pk, owner=op.actor, archived=False
        ).exists()
    ):
        raise Refusal("Only the gang owner can make these choices.")
    if str(source.pk) not in op.written:
        raise ValueError("Formation must run with the purchase.")
    source = (
        Assignment.objects.filter(
            pk=source.pk,
            gang=op.gang,
            archived=False,
            removes=False,
            chosen_for__archived=False,
            chosen_for_slot__isnull=False,
            pickable__isnull=False,
        )
        .select_related("pickable")
        .first()
    )
    if source is None:
        raise Refusal("This offer is no longer available.")
    inputs = tuple(inputs)
    review, selected, slots = _resolve(
        op.gang, op.actor, source.pickable, inputs, selections, source=source
    )
    if not review.complete or review.revision != revision:
        raise Refusal("The choices have changed. Review them before paying.")
    for item in inputs:
        if isinstance(item.source, Slot):
            target = selected.get(item.target_key, ())
            host = {"miniature": target[0]} if target else {"gang": op.gang}
            selected[item.key] = tuple(
                op.choose(source, option, slot=slots[item.source.pk], rating=0, **host)
                for option in selected[item.key]
            )
    return selected
