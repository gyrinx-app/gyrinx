"""Resolve a whole group's equipment before hiring any of its members."""

from dataclasses import dataclass

from n26.core.hire_workflow import UnavailableHire, quote_sets, resolve_sets
from n26.core.models import Assignment
from n26.core.operations import HireRole
from n26.creation_counts import record_fighter
from n26.library.models import DefaultAssignment, FighterGroup, Profile


@dataclass(frozen=True)
class GroupLine:
    """The trusted composition in display order. Each line has a stable key."""

    key: str
    profile: Profile
    quantity: int


@dataclass(frozen=True)
class MemberChoice:
    line: str
    ordinal: int
    options: tuple[str, ...]


def members(lines):
    """Number copies from one within their line, independent of display order."""
    profiles = {}
    for line in lines:
        if not line.key or line.quantity < 1 or (line.key, 1) in profiles:
            raise ValueError("Invalid fighter group line.")
        for ordinal in range(1, line.quantity + 1):
            profiles[line.key, ordinal] = line.profile
    if not profiles:
        raise ValueError("A fighter group needs at least one member.")
    return profiles


def hire_group(
    op,
    lines,
    choices,
    *,
    source=None,
    role: HireRole | None = None,
    free=False,
    temporary=False,
):
    """Hire within the caller's operation. Only choices come from the player.

    Require a decision for every copy, even when accepting all defaults.
    The source supplies terms and can leave the group at normal catalogue prices.
    """
    if temporary and source is None:
        raise UnavailableHire("Temporary hires need a source")
    if (
        source is not None
        and not Assignment.objects.filter(
            pk=source.pk, gang=op.gang, archived=False
        ).exists()
    ):
        raise UnavailableHire("Invalid group source")
    profiles = members(lines)
    resolved = resolve_members(lines, choices)
    hires = {}
    for key, (selection, price) in resolved.items():
        profile = profiles[key]
        hires[key] = op.hire(
            profile,
            profile.name,
            paid=0 if free else price,
            option=selection,
            role=role,
            # Only a temporary membership retires with its source.
            caused_by=source if temporary else None,
        )
        if op.actor is not None:
            record_fighter(op.actor, hires[key], profile)
    return hires


def _exclusive_picks(set_ids):
    """Read the non-repeatable starting picks for the entire group together."""
    picks = {}
    for set_id, pick_id in DefaultAssignment.objects.filter(
        default_set_id__in=set_ids,
        archived=False,
        default_pickable__isnull=False,
        slot__slot_type__allows_repeats=False,
    ).values_list("default_set_id", "default_pickable_id"):
        picks.setdefault(set_id, []).append(str(pick_id))
    return picks


def exclusive_options(lines):
    """Expose conflicts by option ID, independent of a group's display order."""
    options = {
        str(option.pk): option.default_set_id
        for line in lines
        for option in line.profile.options.all()
    }
    picks = _exclusive_picks(set(options.values()))
    return {key: picks[pk] for key, pk in options.items() if pk in picks}


def resolve_members(lines, choices):
    profiles = members(lines)
    selected = {}
    for choice in choices:
        key = choice.line, choice.ordinal
        if (
            not isinstance(choice.line, str)
            or type(choice.ordinal) is not int
            or key not in profiles
            or key in selected
            or not isinstance(choice.options, tuple)
            or not all(isinstance(option, str) for option in choice.options)
        ):
            raise UnavailableHire("Invalid group member")
        selected[key] = choice.options
    if selected.keys() != profiles.keys():
        raise UnavailableHire("Incomplete group")

    resolved = {}
    taken = {}
    for key, profile in profiles.items():
        selection = resolve_sets(profile, selected[key])
        price = quote_sets(profile, selection, None)
        resolved[key] = selection, price
        # Includes defaults for mandatory groups omitted by the client.
        taken[key] = [item.pk for item in profile.resolve_selection(selection)]
        if profile.built_ins_id:
            taken[key].append(profile.built_ins_id)

    picks = _exclusive_picks({pk for sets in taken.values() for pk in sets})
    for sets in taken.values():
        chosen = [pick for pk in sets for pick in picks.get(pk, ())]
        if len(chosen) != len(set(chosen)):
            raise UnavailableHire("Choose different options for this fighter.")
    return resolved


@dataclass(frozen=True)
class GroupOffer:
    """Terms resolved by the recruiting feature from its active source."""

    group: FighterGroup
    role: HireRole | None = None
    free: bool = False
    temporary: bool = False


@dataclass(frozen=True)
class GroupReview:
    offer: GroupOffer
    lines: tuple[GroupLine, ...]
    revision: str
    total: int


def _payload(source_key, choices, revision):
    if not isinstance(revision, str) or not revision:
        raise UnavailableHire("Review the group again.")
    for choice in choices:
        if (
            not isinstance(choice, MemberChoice)
            or not isinstance(choice.line, str)
            or type(choice.ordinal) is not int
            or not isinstance(choice.options, tuple)
            or not all(isinstance(key, str) for key in choice.options)
        ):
            raise UnavailableHire("Invalid group member")
    return {
        "source": str(source_key),
        "revision": revision,
        "members": sorted(
            [
                [member.line, member.ordinal, sorted(member.options)]
                for member in choices
            ]
        ),
    }


def _kit_revision(roots, *, shown):
    """Record each reachable default member once, including nested equipment."""
    from n26.library.models import (
        DefaultAssignment,
        DefaultAssignmentSet,
        WeaponProfile,
    )
    from n26.library.models.defaults import DEFAULT_ASSIGNABLE_FIELDS

    found = set()
    facts = []
    pending = set(roots)
    while pending:
        current = list(
            DefaultAssignmentSet.objects.filter(pk__in=pending).order_by("pk")
        )
        if len(current) != len(pending) or any(
            item.archived or (item.staged and not shown) for item in current
        ):
            raise UnavailableHire("Starting equipment is no longer available.")
        facts.extend(["set", item.pk, item.modified, item.price] for item in current)
        items = (
            DefaultAssignment.objects.filter(default_set_id__in=pending, archived=False)
            .select_related(*DEFAULT_ASSIGNABLE_FIELDS, "default_pickable")
            .order_by("pk")
        )
        found.update(pending)
        pending = set()
        weapons = set()
        for item in items:
            thing = item.assignable
            if (
                thing is None
                or thing.archived
                or (not shown and (thing.staged or item.staged))
            ):
                raise UnavailableHire("Starting equipment is no longer available.")
            pick = item.default_pickable
            if pick and (pick.archived or (pick.staged and not shown)):
                raise UnavailableHire("A starting choice is no longer available.")
            facts.append(
                [
                    "member",
                    item.pk,
                    item.modified,
                    item.default_set_id,
                    thing.pk,
                    thing.modified,
                    item.position,
                    item.amount,
                    item.gun_member_id,
                    [pick.pk, pick.modified] if pick else None,
                ]
            )
            if item.weapon_id:
                weapons.add(item.weapon_id)
            for grant in (thing, pick):
                if getattr(grant, "built_ins_id", None):
                    pending.add(grant.built_ins_id)
        for profile in WeaponProfile.objects.filter(
            weapon_id__in=weapons, price=0
        ).order_by("pk"):
            facts.append(
                ["weapon_profile", profile.pk, profile.modified, profile.weapon_id]
            )
        pending -= found
    return facts


def _role_revision(role, actor):
    from n26.library.models import HirePolicy

    if not role:
        return None
    try:
        current = role.resolve(actor)
    except ValueError as error:
        raise UnavailableHire(
            "This recruitment role is no longer available."
        ) from error
    policy = HirePolicy.objects.filter(role=current.pick).values().first()
    return [
        current.slot.pk,
        current.slot.modified,
        current.pick.pk,
        current.pick.modified,
        policy,
    ]


def review_group(gang, actor, source, offer, choices, *, lock=False):
    """Use the same stable option identities and prices for review and settlement."""
    from json import dumps

    from django.core.signing import Signer

    from n26.core.hire_workflow import offer_review
    from n26.library.models import FighterGroupLine
    from n26.library.staged import sees_staged

    shown = sees_staged(actor)
    groups = FighterGroup.objects.selectable(include_staged=shown)
    if lock:
        groups = groups.select_for_update(of=("self",))
    group = groups.filter(pk=offer.group.pk, pack__archived=False).first()
    if not group:
        raise UnavailableHire("This group is no longer available.")
    rows = list(
        FighterGroupLine.objects.filter(group=group, archived=False)
        .select_related(
            "profile__pack", "profile__profile_type", "profile__built_ins", "pack"
        )
        .prefetch_related("profile__options__group", "profile__options__default_set")
    )
    if not rows or any(
        row.pack.archived
        or row.profile.pack.archived
        or row.profile.archived
        or row.profile.pack_id != group.pack_id
        or (not shown and (row.staged or row.profile.staged))
        for row in rows
    ):
        raise UnavailableHire("This group has an unavailable profile.")
    lines = tuple(GroupLine(str(row.pk), row.profile, row.quantity) for row in rows)
    resolved = resolve_members(lines, choices)
    role = _role_revision(offer.role, actor)
    signature = [
        source.pk,
        source.modified,
        group.pk,
        group.modified,
        [(line.pk, line.modified, line.quantity, line.position) for line in rows],
        offer.free,
        offer.temporary,
        role,
    ]
    total = 0
    profiles = members(lines)
    roots = set()
    for key, (selection, price) in resolved.items():
        profile = profiles[key]
        total += 0 if offer.free else price
        taken = profile.resolve_selection(selection)
        if profile.built_ins_id:
            roots.add(profile.built_ins_id)
        roots.update(item.pk for item in taken)
        signature.append(
            [
                key,
                offer_review(gang, profile, None, (), price),
                [item.pk for item in taken],
            ]
        )
    signature.append(_kit_revision(roots, shown=shown))
    return GroupReview(
        offer,
        lines,
        Signer(salt="n26.group-hire").signature(dumps(signature, default=str)),
        total,
    )


class _Replay(Exception):
    def __init__(self, receipt):
        self.receipt = receipt


def recruit_group(
    gang, actor, source_key, request_key, choices, revision, *, resolve_offer
):
    """Resolve trusted terms after locking. A retry needs no surviving offer."""
    from n26.core.models import GroupIntake
    from n26.core.operations import Refusal, operation

    choices = tuple(choices)
    payload = _payload(source_key, choices, revision)
    try:
        with operation(gang, actor=actor) as op:
            gang.refresh_from_db()
            gang.forget_open_activities()
            if not actor.is_authenticated or gang.owner_id != actor.pk or gang.archived:
                raise Refusal("You can no longer hire models for this gang.")
            previous = GroupIntake.objects.filter(
                gang=gang, request_key=request_key
            ).first()
            if previous is not None:
                if previous.actor_id != actor.pk or previous.payload != payload:
                    raise Refusal("This request was already used for a different hire.")
                raise _Replay(previous)
            source = Assignment.objects.filter(
                gang=gang, pk=source_key, archived=False
            ).first()
            if source is None:
                raise UnavailableHire("This offer is no longer available.")
            if GroupIntake.objects.filter(source=source).exists():
                raise Refusal("You already recruited this group.")
            offer = resolve_offer(source)
            review = review_group(gang, actor, source, offer, choices, lock=True)
            if review.revision != revision:
                raise Refusal("The group has changed. Review the fighters again.")
            hires = hire_group(
                op,
                review.lines,
                choices,
                source=source,
                role=offer.role,
                free=offer.free,
                temporary=offer.temporary,
            )
            return op.record_group_intake(source, offer, request_key, payload, hires)
    except _Replay as replay:
        return replay.receipt
