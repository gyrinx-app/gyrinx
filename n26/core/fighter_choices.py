"""Resolve an outcome’s display details for its eligible recipients."""

from collections import Counter, defaultdict

from n26.core.effect_removal import held_picks, sets_critical_status
from n26.core.effects import counter_readings
from n26.core.post_cycle import fighter_label
from n26.core.status import Status
from n26.core.trading import computed_members


def _condition(patient, injuries):
    labels = [
        name if count == 1 else f"{name} ×{count}"
        for name, count in Counter(name for name, _ in injuries).items()
    ]
    critical = patient.status == Status.CRITICAL and any(
        marker for _, marker in injuries
    )
    if patient.status and patient.status != Status.ACTIVE and not critical:
        labels.insert(0, Status(patient.status).label)
    return " · ".join(labels) or "No lasting injuries"


def fighter_choices(record, patients, *, folds=None):
    if not patients:
        return []
    fields = list(record.outcome.fighter_details.select_related("counter"))
    injuries = defaultdict(list)
    if any(field.counter_id is None for field in fields):
        picks = (
            held_picks(record)
            .filter(
                miniature_root_id__in=[p.pk for p in patients],
                pickable__slot_type__is_lasting_effect=True,
            )
            .annotate(critical_marker=sets_critical_status())
            .order_by("pickable__name", "pk")
        )
        for pk, name, marker in picks.values_list(
            "miniature_root_id", "pickable__name", "critical_marker"
        ):
            injuries[pk].append((name, marker))
    counters = {field.counter_id for field in fields if field.counter_id}
    if counters and folds is None:
        folds = computed_members(record.gang)
    choices = []
    for patient in patients:
        label = fighter_label(patient)
        values = defaultdict(list)
        if counters and folds and (fold := folds.get(patient.pk)):
            for reading in counter_readings(fold.card, fold):
                if reading.thing.pk in counters:
                    values[reading.thing.pk].append(str(reading.value))
        details = [
            f"{field.counter} {', '.join(values[field.counter_id]) or '—'}"
            if field.counter_id
            else _condition(patient, injuries[patient.pk])
            for field in fields
        ]
        choices.append(
            {
                "value": str(patient.pk),
                "label": label["name"],
                "profile": label["profile"],
                "details": details,
            }
        )
    return choices
