"""Recover legacy profile conversions from the recorded outcome."""

from dataclasses import dataclass

from django.db.models import Q

from n26.core.fighter_check_results import preserved_values
from n26.core.fighter_edit_versions import save_fighter_details_version
from n26.core.models import ActionRecord, Gang, LedgerEvent, Miniature
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled


@dataclass(frozen=True)
class Plan:
    gangs: tuple
    problems: tuple

    @property
    def nothing_here(self):
        return not self.gangs and not self.problems

    @property
    def ok(self):
        return not self.problems

    def preview(self):
        return [line for _, line in self.gangs]


def candidates():
    return Miniature.objects.filter(
        membership__profile_role__converted_from__isnull=False,
        membership__profile_role__preserved_stats__isnull=True,
    ).select_related("membership__profile_role", "membership__gang")


def recovery(fighter):
    records = list(
        ActionRecord.objects.filter(
            Q(
                review__model_result__passed=True,
                review__target__branches__pass__profile__isnull=False,
            )
            | Q(
                review__model_result__passed=False,
                review__target__branches__fail__profile__isnull=False,
            ),
            gang_id=fighter.membership.gang_id,
            state=ActionRecord.State.COMPLETED,
            review__target__subject=str(fighter.pk),
        ).select_related("completed_event")[:2]
    )
    if len(records) != 1:
        return None
    record = records[0]
    event = record.completed_event
    outcome = "pass" if record.review["model_result"]["passed"] else "fail"
    branch = record.review["target"]["branches"][outcome]
    if (
        not event
        or not event.batch
        or branch["profile"] != str(fighter.membership.profile_id)
        or not all(
            isinstance(branch.get(key), dict) for key in ("old_values", "new_values")
        )
    ):
        return None
    bases = preserved_values(branch)
    written = list(
        LedgerEvent.objects.filter(
            miniature=fighter, batch=event.batch, kind=LedgerEvent.Kind.STAT_SET
        ).values_list("created", "note")
    )
    # A matching value alone is insufficient. Players can set the same number
    # before conversion or enter it again later.
    generated = []
    for row in fighter.stat_overrides.select_related("statline_type_stat__stat"):
        cell = row.statline_type_stat
        key = str(cell.pk)
        if row.modified > event.created or row.created < record.created:
            continue
        if branch["old_values"].get(key) == branch["new_values"].get(key):
            continue
        if bases.get(key) != row.value:
            continue
        if not any(
            when >= row.modified and note.endswith(f" · keep {cell.stat.full_name}")
            for when, note in written
        ):
            return None
        generated.append(row.pk)
    return bases, generated


def find():
    gangs = {}
    problems = []
    for fighter in candidates():
        result = recovery(fighter)
        if result is None:
            problems.append(
                f"Check conversion history for {fighter.name} ({fighter.pk})"
            )
            continue
        gang = fighter.membership.gang
        count = len(result[1])
        noun = "override" if count == 1 else "overrides"
        gangs.setdefault(gang.pk, []).append(
            f"{gang} · {fighter.name} ({count} automatic {noun})"
        )
    return Plan(
        tuple((key, "; ".join(lines)) for key, lines in gangs.items()), tuple(problems)
    )


def apply_one(gang_id):
    gang = Gang.objects.get(pk=gang_id)
    count = 0
    with operation(gang, actor=None):
        assert_reconciled(gang)
        for fighter in candidates().filter(membership__gang=gang):
            result = recovery(fighter)
            if result is None:
                raise ValueError(f"Check conversion history for {fighter.pk}")
            role = fighter.membership.profile_role
            role.preserved_stats, generated = result
            role.save(update_fields=["preserved_stats", "modified"])
            fighter.stat_overrides.filter(pk__in=generated).delete()
            save_fighter_details_version(fighter)
            count += 1
        assert_reconciled(gang)
    return f"{gang} · restored {count} converted fighters"
