"""Resolve a priced selection against the acting model's current lasting effects."""

from collections import Counter

from django.db.models import Exists, OuterRef

from n26.core.models import Assignment
from n26.core.operations import Refusal
from n26.core.status import Status
from n26.library.models import Modifier


def assignments(record, configured):
    return (
        Assignment.objects.filter(
            gang_root_id=record.gang_id,
            miniature_root_id=record.fighter_id,
            archived=False,
            removes=False,
            pickable__record_only=False,
            pickable__slot_type_id=configured.slot_type_id,
        )
        .select_related("pickable")
        .annotate(
            causes_critical=Exists(
                Modifier.objects.filter(
                    library_pickable_set=OuterRef("pickable_id"),
                    archived=False,
                    staged=False,
                    op_sets_status__status=Status.CRITICAL,
                )
            )
        )
        .order_by("created", "pk")
    )


def single_effect(record, configured):
    keys = list(assignments(record, configured).values_list("pk", flat=True)[:2])
    return str(keys[0]) if len(keys) == 1 else None


def options(rows):
    totals = Counter(row.pickable.name for row in rows)
    seen = Counter()
    choices = []
    for row in rows:
        name = row.pickable.name
        seen[name] += 1
        label = f"{name} ({seen[name]} of {totals[name]})" if totals[name] > 1 else name
        choices.append({"key": str(row.pk), "label": label})
    return choices


def target(record, configured, terms):
    selected = terms.get("effects")
    if (
        not isinstance(selected, list)
        or not selected
        or not all(isinstance(key, str) for key in selected)
    ):
        raise Refusal("Select at least one effect to remove.")
    keys = set(selected)
    rows = list(assignments(record, configured))
    chosen = [row for row in rows if str(row.pk) in keys]
    if len(chosen) != len(selected):
        raise Refusal("The selected effects changed. Choose the effects again.")
    return {
        "effects": [choice for choice in options(rows) if choice["key"] in keys],
        "unit_price": configured.unit_price,
        "clear_critical": configured.clear_critical
        and record.fighter.status == Status.CRITICAL
        and any(row.causes_critical for row in chosen)
        and not any(row.causes_critical for row in rows if str(row.pk) not in keys)
        and not Assignment.objects.filter(
            miniature_root_id=record.fighter_id,
            archived=False,
            removes=False,
            pickable__record_only=False,
            pickable__modifiers__op_sets_status__status=Status.CRITICAL,
            pickable__modifiers__archived=False,
            pickable__modifiers__staged=False,
        )
        .exclude(pickable__slot_type_id=configured.slot_type_id)
        .exists(),
    }


def apply(op, record, configured, reviewed):
    keys = [row["key"] for row in reviewed["effects"]]
    for row in assignments(record, configured).filter(pk__in=keys):
        op.remove(row, action_record=record, before_pick=row)
    if reviewed["clear_critical"]:
        op.set_status(
            record.fighter, Status.ACTIVE, note=str(record.action), action_record=record
        )
