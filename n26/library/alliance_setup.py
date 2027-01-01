"""Stage verified alliance content without changing existing purchases.

Run from Foundations after importing equipment. Each ally is independent.
Missing dependencies leave its entire draft out of the library. Re-running
after an import fills the gaps and preserves staff edits and staging choices.
"""

import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q

from n26 import flags
from n26.library import asset_actions
from n26.library import authoring as a
from n26.library.action_builder import create_from_draft
from n26.library.alliance_catalogue import ALLIES, CORE_POWERS
from n26.library.alliance_slot import (
    HOUSE,
    house_for_progress,
    slot_and_house,
)
from n26.library.gang_action_content import builder_draft
from n26.library.models import (
    Action,
    AddsAssignable,
    AllianceOffer,
    AllianceTerms,
    Category,
    Collection,
    DefaultAssignment,
    GangType,
    Pickable,
    Picklist,
    Power,
    Profile,
    ProfileType,
    Rule,
    Skill,
    Slot,
    SlotType,
    Stat,
    Subtype,
    Wargear,
    Weapon,
)
from n26.library.models.pack import ContentPack, get_default_pack
from n26.write_pause import guarded_write

KEY = "alliances"
ROLE = "Alliance delegate"
INJURY = "Delegation Lasting Injury"
POWER_LIST = "Delegation Wyrd Powers"
MAGISTRATE_SKULLS = "Slaved sensor skulls"


@dataclass
class Installation:
    created: list[str] = field(default_factory=list)
    preserved: list[str] = field(default_factory=list)
    review: dict[str, str] = field(default_factory=dict)


def _existing(model, name, *, for_update=False, **filters):
    matches = model.objects.in_default_pack().filter(name__iexact=name, **filters)
    if for_update:
        matches = matches.select_for_update(of=("self",))
    rows = list(matches[:2])
    if len(rows) > 1 or (rows and (rows[0].archived or rows[0].staged)):
        raise ValidationError(f"Review the existing {name} in the library.")
    return rows[0] if rows else None


def _required(model, name, **filters):
    row = _existing(model, name, **filters)
    if not row:
        raise ValidationError(f"Add {name} to the library first.")
    return row


def _offer(slot):
    if (
        slot.slot_type.name != asset_actions.ALLIANCE
        or slot.picklist.name != "Alliances"
    ):
        raise ValidationError("Review the existing Alliance slot and picklist.")
    existing = AllianceOffer.objects.filter(slot=slot).first()
    if existing:
        if existing.archived:
            raise ValidationError("The Alliance offer has been archived.")
        existing.clean()
        return existing
    injury = _required(Slot, INJURY, qualifier="")
    if _existing(SlotType, ROLE) or _existing(Pickable, ROLE):
        raise ValidationError(
            "Review the existing delegate role before adding an alliance offer."
        )
    kind = a.create_slot_type(ROLE, allows_repeats=False)
    role = a.create_pickable(ROLE, kind)
    roster = a.create_picklist("Alliance delegates", kind, members=[role])
    role_slot = a.create_slot(ROLE, kind, roster, hidden=True, allow_dismissal=False)
    a.hire_policy(
        role,
        prevent_departure=True,
        prevent_equipment_changes=True,
        prevent_xp=True,
        prevent_post_cycle_actions=True,
    )
    a.modifier(
        "Delegation injuries", a.targets_model(), a.ef_adds(injury), attach_to=role
    )
    return a.create_alliance_offer(slot, role_slot, role)


def _equipment():
    from n26.library.ingest import _norm

    catalogue = defaultdict(list)
    for model in (Weapon, Wargear):
        for item in model.objects.in_default_pack().selectable().filter(qualifier=""):
            catalogue[_norm(item.name)].append(item)
    return catalogue


def _kit(ally, catalogue):
    from n26.library.ingest import _norm

    names = {
        name
        for fighter in ally.delegation
        for kit in (fighter.kit, *fighter.sets)
        for name in kit
    }
    result = {}
    # The Magistrate's included skulls have no separate shop entry.
    if MAGISTRATE_SKULLS in names and not catalogue[_norm(MAGISTRATE_SKULLS)]:
        names.remove(MAGISTRATE_SKULLS)
        result[MAGISTRATE_SKULLS] = _existing(
            Wargear, MAGISTRATE_SKULLS
        ) or a.create_wargear(MAGISTRATE_SKULLS, is_exclusive=True)
    missing = sorted(name for name in names if len(catalogue[_norm(name)]) != 1)
    if missing:
        raise ValidationError(
            f"Check missing or ambiguous equipment — {', '.join(missing)}."
        )
    return result | {name: catalogue[_norm(name)][0] for name in names}


def _power_list(*, training=False):
    """The two delegate profiles use the core set. Ty can teach other available powers."""
    name = "Psychic Training" if training else POWER_LIST
    choices = _existing(Picklist, name)
    if choices:
        if choices.slot_type.allows_repeats or choices.available_members().count() < 3:
            raise ValidationError(f"Review the existing {name} picklist.")
        return choices
    if _existing(SlotType, name):
        raise ValidationError(f"Review the existing {name} slot type.")
    powers = []
    category = _existing(
        Category, "Wyrd Powers", section__name="Wyrd Powers"
    ) or a.create_category("Wyrd Powers", "Wyrd Powers")
    for index, power in enumerate(CORE_POWERS, start=1):
        powers.append(
            _existing(Power, power, qualifier="")
            or a.create_power(power, category=category, position=index)
        )
    if training:
        powers = list(
            Power.objects.in_default_pack()
            .selectable()
            .filter(category__isnull=False)
            .select_related("category")
            .order_by("name", "category__name", "pk")
        )
    kind = a.create_slot_type(name, allows_repeats=False)
    names = Counter(str(power) for power in powers)
    picks = []
    for power in powers:
        label = str(power)
        if names[label] > 1 and power.category_id:
            label = f"{label} ({power.category.name})"
        pick = a.create_pickable(label, kind, qualifier=name)
        a.modifier(
            f"{name} grants {label}",
            a.targets_model(),
            a.ef_adds(power),
            attach_to=pick,
        )
        picks.append(pick)
    return a.create_picklist(name, kind, members=picks)


def _power_options(profile, amount):
    choices = _power_list()
    picks = [member.pickable for member in choices.available_members()]
    for position in range(amount):
        group = a.create_option_group(profile, f"Power {position + 1}")
        slot = a.create_slot(
            f"{profile.name} power {position + 1}",
            choices.slot_type,
            choices,
            hidden=True,
            allow_dismissal=False,
        )
        # Distinct defaults produce a valid starting loadout for each copy.
        for pick in picks[position:] + picks[:position]:
            a.offer_option(
                profile, pick.name, group=group, thing=slot, default_pickable=pick
            )


def _core_power_access(terms, wyrd):
    """An imported Wyrd already places the core set. Keep fallback grants on this pick."""
    from n26.library.standard_content import (
        SKILLS_COLLECTION,
        _create_skills_collection,
    )

    category = _required(Category, "Wyrd Powers", section__name="Wyrd Powers")
    if wyrd.modifiers.selectable().filter(places_category__category=category).exists():
        return
    collection = _existing(Collection, SKILLS_COLLECTION, qualifier="")
    if collection is None:
        _create_skills_collection()
        collection = _required(Collection, SKILLS_COLLECTION, qualifier="")
    secondary = collection.sections.filter(
        name="Secondary", archived=False, staged=False
    ).first()
    if not secondary:
        raise ValidationError("Prepare the Secondary section in Skills & Powers first.")
    a.modifier(
        "Psychic Training gives access to core powers",
        a.targets_every_model(a.has_subtypes(wyrd)),
        a.ef_places(category, secondary),
        attach_to=terms.pick,
    )


def _profile(fighter, kit, pick, role, group_rules):
    from n26.library.standard_content import MODEL_CHARACTERISTICS

    stats = dict(
        zip(
            (Stat.derive_field_name(full) for _, full, _, _ in MODEL_CHARACTERISTICS),
            fighter.stats,
            strict=True,
        )
    )
    existing = _existing(Profile, fighter.name, qualifier="")
    if existing:
        expected = Counter(
            [_required(Subtype, rank, qualifier="") for rank in fighter.subtypes]
            + [_required(Skill, skill, qualifier="") for skill in fighter.skills]
            + [kit[name] for name in fighter.kit]
        )
        present = Counter(
            m.assignable
            for m in existing.built_in_members.select_related(
                "weapon", "wargear", "skill", "subtype", "rule"
            )
        )
        # Two imports lack the delegation-specific powers. The Magistrate
        # also has issued gear missing from the shop. Never edit a shared
        # profile that may already have been hired in another capacity.
        missing_skulls = (
            MAGISTRATE_SKULLS in fighter.kit and not present[kit[MAGISTRATE_SKULLS]]
        )
        if missing_skulls:
            del expected[kit[MAGISTRATE_SKULLS]]
        options = list(
            existing.options.filter(archived=False).select_related("default_set")
        )
        if (
            existing.price
            or existing.gang_type.name != "Allies"
            or existing.profile_type.name != "Fighter"
            or not existing.category_id
            or existing.category.section.name != "Allies"
            or not existing.has_statline
            or {
                row.field_name: row.value.rstrip('"+')
                for row in existing.statline.ordered_stats()
            }
            != {field: str(value) for field, value in stats.items()}
            or {item: n for item, n in present.items() if not isinstance(item, Rule)}
            != expected
            or any(o.price or o.group_id or o.staged for o in options)
            or Counter(
                frozenset(
                    m.assignable
                    for m in option.default_set.members.filter(archived=False)
                )
                for option in options
            )
            != Counter(
                frozenset(kit[name] for name in loadout) for loadout in fighter.sets
            )
        ):
            raise ValidationError(
                f"Review the existing {fighter.name} profile before using it in a delegation."
            )
        if not missing_skulls and not fighter.powers:
            # An imported card is also recruitable outside this delegation.
            # Only its bearers of this role gain missing tabletop rules.
            for name in (*group_rules, *fighter.rules):
                rule = _existing(
                    Rule, name, qualifier="", annotation=""
                ) or a.create_rule(name)
                if not present[rule]:
                    a.modifier(
                        f"{existing.name} gains {name} as a delegate",
                        a.targets_every_model(
                            a.is_profile(existing), a.has_pickable(role)
                        ),
                        a.ef_adds(rule),
                        attach_to=pick,
                    )
            return existing
    allies = _existing(GangType, "Allies", qualifier="") or a.create_gang_type(
        "Allies", foundable=False
    )
    category = _existing(
        Category, "Alliance", section__name="Allies"
    ) or a.create_category("Allies", "Alliance")
    profile = a.create_profile(
        fighter.name,
        _required(ProfileType, "Fighter"),
        allies,
        price=0,
        category=category,
        hireable=False,
        qualifier=ROLE if existing else "",
    )
    known = {
        link.field_name for link in profile.statline_type.stats.select_related("stat")
    }
    if not known.issuperset(stats):
        raise ValidationError("Check the Fighter statline before adding delegates.")
    a.set_statline(profile, **stats)
    for rank in fighter.subtypes:
        a.add_built_in(profile, _required(Subtype, rank, qualifier=""))
    for skill in fighter.skills:
        a.add_built_in(profile, _required(Skill, skill, qualifier=""))
    for rule in (*group_rules, *fighter.rules):
        a.add_built_in(
            profile,
            _existing(Rule, rule, qualifier="", annotation="") or a.create_rule(rule),
        )
    for name in fighter.kit:
        a.add_built_in(profile, kit[name])
    for loadout in fighter.sets:
        option = a.offer_option(profile, " and ".join(loadout))
        for name in loadout:
            a.add_default_member(option.default_set, kit[name])
    if fighter.powers:
        _power_options(profile, fighter.powers)
    return profile


def _formation(terms, source):
    if source == "relic":
        kind = a.create_slot_type("Religious Relic", allows_repeats=False)
        relics = []
        for name, roll in (("Defensive relic", "Save"), ("Offensive relic", "Hit")):
            rule = a.create_rule(name)
            relics.append(
                a.create_pickable(
                    name,
                    kind,
                    summary=f"Reroll a failed {roll} roll once per battle.",
                    effects=[
                        (
                            a.targets_every_model(
                                a.has_subtypes(
                                    _required(Subtype, "Leader", qualifier="")
                                )
                            ),
                            a.ef_adds(rule),
                        )
                    ],
                )
            )
        choices = a.create_picklist("Religious Relics", kind, members=relics)
        slot = a.create_slot("Religious Relic", kind, choices, assigned_to="gang")
        a.modifier(
            "Choose a religious relic",
            a.targets_gang_alone(),
            a.ef_adds(slot),
            attach_to=terms.pick,
        )
        a.add_alliance_input(
            terms, "Which relic does your Leader carry?", "slot", slot=slot
        )
    elif source == "training":
        wyrd = _required(Subtype, "Wyrd", qualifier="")
        fighter = a.add_alliance_input(
            terms,
            "Which Wyrd receives training?",
            "fighter",
            subtype=wyrd,
            profile_type=_required(ProfileType, "Fighter"),
        )
        choices = _power_list(training=True)
        _core_power_access(terms, wyrd)
        slot = a.create_slot("Psychic Training", choices.slot_type, choices)
        a.modifier(
            "Offer Psychic Training",
            a.targets_every_model(a.has_subtypes(wyrd)),
            a.ef_adds(slot),
            attach_to=terms.pick,
        )
        a.add_alliance_input(
            terms,
            "Which power do they learn?",
            "slot",
            slot=slot,
            target=fighter,
            position=1,
        )
    elif source == "awakening":
        a.add_alliance_input(
            terms,
            "Awaken a fighter as a Wyrd?",
            "fighter",
            required=False,
            profile_type=_required(ProfileType, "Fighter"),
            subtype=_required(Subtype, "Wyrd", qualifier=""),
            power_picklist=_power_list(),
            exclude=True,
            purpose=source,
        )
    elif source == "appointment":
        territory = asset_actions._territory()
        if not territory:
            raise ValidationError(
                "Set up the Territory campaign before adding Imperial House."
            )
        a.add_alliance_input(
            terms,
            "Appoint a held territory with a Battlefield Effect. Leave this blank to appoint none.",
            "holding",
            required=False,
            asset_type=territory,
            purpose=source,
        )


def _action(offer, pick, key):
    if key == asset_actions.TITHE:
        action = (
            Action.objects.in_default_pack()
            .selectable()
            .filter(foundation_key=key)
            .first()
        )
        if (
            not action
            or not pick.modifiers.filter(
                archived=False, adds_assignable__action=action
            ).exists()
        ):
            raise ValidationError("Set up Territory boons to grant Collect Tithe.")
        return action
    participant = str(offer.delegate_role_id)
    actions = {
        "levy": dict(
            name="Share battle earnings",
            timing="rewards",
            condition="won",
            participantRole=participant,
            dice="d3",
            amount=5,
            change="pay",
        ),
        "water": dict(
            name="Pure Water Supplies",
            timing="before_post_cycle_actions",
            target="recovering",
            optional=True,
            dice="d6",
            minimum=6,
            change="recover",
        ),
        "penance": dict(
            name="Penance for the Unworthy",
            timing="wrap_up",
            condition="lost",
            participantRole=participant,
            target="participant",
            change="recovery",
        ),
        # Capture the loss and participating role at Wrap-up. The reminder
        # schedules the decision before the ended cycle's fighter actions.
        "service": dict(
            name="Martial Pride",
            timing="wrap_up",
            condition="lost",
            participantRole=participant,
            change="reminder",
        ),
        "bounty": dict(
            name="Cut off the Head",
            timing="rewards",
            condition="enemy_leader_out",
            dice="2d3",
            minimum=2,
            amount=10,
            change="credits",
        ),
    }
    spec = (
        dict(
            subject="gang",
            condition="always",
            participantRole="",
            target="gang",
            targetRole="",
            optional=False,
            dice="",
            minimum=1,
            amount=0,
        )
        | actions[key]
    )
    foundation = f"alliance-{key}"
    action = Action.objects.in_default_pack().filter(foundation_key=foundation).first()
    if action:
        if action.archived or action.staged or builder_draft(action) != spec:
            raise ValidationError(f"Review the existing {action.name} Action.")
    else:
        if _existing(Action, spec["name"]):
            raise ValidationError(f"An Action named {spec['name']} already exists.")
        action = create_from_draft(json.dumps(spec))
        a.revise(action, foundation_key=foundation)
    a.modifier(
        f"{pick.name} grants {action.name}",
        a.targets_gang_alone(),
        a.ef_adds(action),
        attach_to=pick,
    )
    return action


def _placeholder_member(offer, pick):
    """Only an unused choice exclusive to this list can take new grants safely."""
    # Restoring an archived membership would expose these grants on another list.
    members = list(pick.listed_on.select_for_update(of=("self",)).order_by("pk")[:2])
    if (
        len(members) != 1
        or members[0].archived
        or members[0].picklist_id != offer.slot.picklist_id
        or members[0].pack_id != offer.pack_id
        or pick.record_only
        or pick.category_id
        or pick.rating_contribution
        or pick.modifiers.exists()
        or pick.assignments.exists()
        or AddsAssignable.objects.filter(with_pick=pick).exists()
        or DefaultAssignment.objects.filter(default_pickable=pick).exists()
    ):
        raise ValidationError(
            f"Add terms to the existing {pick.name} pick in the editor."
        )
    return members[0]


def _stage(offer, ally, catalogue, house):
    # Read eligibility fields under the same lock used by the free picker.
    pick = (
        house
        if ally.name == HOUSE
        else _existing(Pickable, ally.name, qualifier="", for_update=True)
    )
    if pick:
        if (
            pick.slot_type_id != offer.slot.slot_type_id
            or not offer.slot.picklist.members.filter(
                pickable=pick, archived=False
            ).exists()
        ):
            raise ValidationError(f"Review the existing {ally.name} pick.")
        existing = AllianceTerms.objects.filter(pick=pick).first()
        if existing:
            if existing.archived:
                raise ValidationError(f"The terms for {ally.name} are archived.")
            return False
        if pick != house:
            member = _placeholder_member(offer, pick)
            # The new grants must not be selectable through the free picker.
            if not member.staged:
                a.stage(member)
    kit = _kit(ally, catalogue)
    if not pick:
        pick = a.create_pickable(ally.name, offer.slot.slot_type)
        # Existing campaigns may still expose the old, free alliance picker.
        a.add_picklist_member(offer.slot.picklist, pick, staged=True)
    group = a.create_fighter_group(ally.group)
    for position, fighter in enumerate(ally.delegation):
        profile = _profile(fighter, kit, pick, offer.delegate_role, ally.group_rules)
        a.add_fighter_group_line(
            group, profile, quantity=fighter.quantity, position=position
        )
    terms = a.create_alliance_terms(
        pick,
        ally.tithe,
        reserves_pick=pick != house,
        group=group,
        strong_with=[_required(GangType, ally.strong_with, qualifier="")],
    )
    _formation(terms, ally.formation)
    for side, cues in (("benefit", ally.benefits), ("drawback", ally.drawbacks)):
        for position, cue in enumerate(cues):
            action = _action(offer, pick, cue.action) if cue.action else None
            a.add_alliance_rule(
                terms,
                side,
                cue.name,
                cue.summary,
                timing=cue.timing,
                position=position,
                action=action,
            )
    return True


@guarded_write
@transaction.atomic
def install(*, allies=ALLIES):
    """Stage one draft per ally and preserve existing terms and delegations."""
    pack = get_default_pack()
    ContentPack.objects.select_for_update(no_key=True).get(pk=pack.pk)
    if pack.archived:
        raise ValidationError("Choose an available content pack.")
    if not flags.switched_on(flags.ALLIANCES):
        raise ValidationError("Enable alliances before preparing alliance content.")
    result = Installation()
    slot, house = slot_and_house()
    offer = _offer(slot)
    catalogue = _equipment()
    for ally in allies:
        try:
            with transaction.atomic():
                created = _stage(offer, ally, catalogue, house)
        except ValidationError as error:
            result.review[ally.name] = " ".join(error.messages)
        except IntegrityError:
            result.review[ally.name] = "Review conflicting names in the library."
        else:
            if created:
                result.created.append(ally.name)
            else:
                result.preserved.append(ally.name)
    return result


def check():
    catalogue = Q(pick__name__in=[ally.name for ally in ALLIES if ally.name != HOUSE])
    if house := house_for_progress():
        catalogue |= Q(pick=house)
    count = (
        AllianceTerms.objects.in_default_pack()
        .unarchived()
        .filter(
            catalogue,
            pick__slot_type__name=asset_actions.ALLIANCE,
            group__lines__archived=False,
        )
        .distinct()
        .count()
    )
    return count, len(ALLIES)
