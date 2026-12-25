from dataclasses import dataclass
from typing import TYPE_CHECKING

from n26.core.models import Assignment, ProfileRole

if TYPE_CHECKING:
    from n26.library.models import Assignable


def copies_of(member, carrier, include_archived=True):
    copies = Assignment.objects.filter(
        materialised_from=member, materialised_for=carrier
    )
    if not include_archived:
        copies = copies.filter(archived=False)
    return copies


def copies_of_set(default_set, carrier, include_archived=True):
    copies = Assignment.objects.filter(
        materialised_from__default_set=default_set,
        materialised_for=carrier,
    )
    if not include_archived:
        copies = copies.filter(archived=False)
    return copies


def is_satisfied(member, carrier, include_archived=True):
    return copies_of(member, carrier, include_archived=include_archived).exists()


def sets_for(carrier, built_ins=True):
    sets = []
    if built_ins:
        held = getattr(carrier.assignable, "built_ins", None)
        if held is not None:
            sets.append(held)
    for row in carrier.chosen_options.select_related("default_set"):
        sets.append(row.default_set)
    return sets


def kinds_for(carrier, default_set_id) -> tuple[type[Assignable], ...] | None:
    from n26.library.models import Collection, Rule, Subtype

    while carrier is not None:
        role = getattr(carrier, "profile_role", None)
        if role is not None and role.role == ProfileRole.Role.LEGACY:
            return (Collection,)
        if default_set_id != getattr(carrier.assignable, "built_ins_id", None):
            return None
        if role is not None and role.converted_from_id:
            return (Collection, Rule, Subtype)
        if not carrier.materialised_from_id:
            return None
        default_set_id = carrier.materialised_from.default_set_id
        carrier = carrier.materialised_for
    return None


@dataclass(frozen=True)
class MemberPlan:
    member: object
    satisfied: bool


@dataclass(frozen=True)
class DefaultsPlan:
    carrier: object
    entries: tuple

    @property
    def missing(self):
        return [entry.member for entry in self.entries if not entry.satisfied]


@dataclass(frozen=True)
class ReconcileOutcome:
    carrier: object
    plan: DefaultsPlan
    created: list
    skipped: list


def plan_defaults(carrier, kinds=None, built_ins=True, fresh=(), omit=()):
    fresh_pks = {default_set.pk for default_set in fresh}
    omitted = set(omit)
    entries = []
    for default_set in sets_for(carrier, built_ins=built_ins):
        permitted = kinds if kinds is not None else kinds_for(carrier, default_set.pk)
        include_archived = default_set.pk not in fresh_pks
        for member in default_set.members.filter(archived=False):
            assignable = member.assignable
            if assignable is None:
                continue
            if permitted is not None and not isinstance(assignable, permitted):
                continue
            entries.append(
                MemberPlan(
                    member=member,
                    satisfied=member.pk in omitted
                    or is_satisfied(member, carrier, include_archived=include_archived),
                )
            )
    return DefaultsPlan(carrier=carrier, entries=tuple(entries))
