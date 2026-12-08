"""Quote, remove and restore selected lasting effects for a model in the gang."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from graphlib import CycleError, TopologicalSorter
from typing import cast

from django.db.models import Exists, OuterRef, Q
from ulid import ULID

from n26.core.models import Assignment
from n26.core.operations import Refusal
from n26.core.status import Status
from n26.library.models import Modifier


class EffectSelectionChanged(Refusal):
    """One or more reviewed effects can no longer be removed."""


def held_picks(record):
    # Model picks have an assignment anchor. Holding choices belong to the gang.
    return Assignment.objects.filter(
        gang_root_id=record.gang_id,
        miniature_root__isnull=False,
        archived=False,
        removes=False,
        pickable__record_only=False,
        chosen_for__archived=False,
    )


def sets_critical_status():
    return Exists(
        Modifier.objects.filter(
            library_pickable_set=OuterRef("pickable_id"),
            op_sets_status__status=Status.CRITICAL,
        )
    )


def _critical_ancestors(record):
    """Removal follows both host and cause edges, including through archived rows."""
    graph = (
        Assignment.objects.filter(gang_root_id=record.gang_id)
        .annotate(critical_pick=sets_critical_status())
        .values_list("pk", "parent_id", "caused_by_id", "archived", "critical_pick")
    )
    parents = {}
    pending = []
    rows = cast(Iterable[tuple[ULID, ULID | None, ULID | None, bool, bool]], graph)
    for key, parent, cause, archived, critical in rows:
        parents[key] = (parent, cause)
        if critical and not archived:
            pending.append(key)
    protected = set()
    while pending:
        key = pending.pop()
        if key not in protected:
            protected.add(key)
            pending.extend(parent for parent in parents.get(key, ()) if parent)
    return protected


def assignments(record, configured):
    held = held_picks(record)
    if configured.other_model_type_id:
        held = held.filter(
            miniature_root__membership__profile__profile_type_id=configured.other_model_type_id,
            miniature_root__membership__gang_id=record.gang_id,
            miniature_root__membership__archived=False,
        ).exclude(miniature_root_id=record.fighter_id)
    else:
        held = held.filter(miniature_root_id=record.fighter_id)
    if configured.exclude_critical:
        held = held.annotate(removes_critical=Q(pk__in=_critical_ancestors(record)))
    return (
        held.filter(pickable__slot_type_id=configured.slot_type_id)
        .select_related("pickable", "miniature_root__membership__profile")
        .annotate(causes_critical=sets_critical_status())
        .order_by("created", "pk")
    )


def single_effect(record, configured):
    eligible = assignments(record, configured)
    if configured.exclude_critical:
        eligible = eligible.filter(removes_critical=False)
    keys = list(eligible.values_list("pk", flat=True)[:2])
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


def fighter_choice(patient, injuries):
    from n26.core.post_cycle import fighter_label

    label = fighter_label(patient)
    conditions = [
        name if count == 1 else f"{name} ×{count}"
        for name, count in Counter(name for name, _ in injuries).items()
    ]
    critical_marker = patient.status == Status.CRITICAL and any(
        critical for _, critical in injuries
    )
    if patient.status and patient.status != Status.ACTIVE and not critical_marker:
        conditions.insert(0, Status(patient.status).label)
    return {
        "value": str(patient.pk),
        "label": label["name"],
        "profile": label["profile"],
        "condition": " · ".join(conditions) or "No lasting injuries",
    }


def selection_choices(rows, configured):
    if not configured.other_model_type_id:
        return [], options(
            [
                r
                for r in rows
                if not configured.exclude_critical or not r.removes_critical
            ]
        )
    grouped = defaultdict(list)
    for row in rows:
        grouped[row.miniature_root_id].append(row)
    choices = []
    patients = []
    for group in grouped.values():
        if configured.exclude_critical and all(row.removes_critical for row in group):
            continue
        patients.append(
            fighter_choice(
                group[0].miniature_root,
                [(row.pickable.name, row.causes_critical) for row in group],
            )
        )
        for row, choice in zip(group, options(group), strict=True):
            choices.append(
                {
                    **choice,
                    "patient": str(row.miniature_root_id),
                    "patientName": row.miniature_root.name,
                    "disabled": bool(
                        configured.exclude_critical and row.removes_critical
                    ),
                }
            )
    return patients, choices


def discount(record, configured):
    if not configured.discount_counter_id:
        return 0, ""
    from n26.core.trading import model_counter_readings

    amount, source = model_counter_readings(record.fighter).get(
        configured.discount_counter_id, (0, "")
    )
    return max(0, amount), source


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
    if (
        len(chosen) != len(selected)
        or len({r.miniature_root_id for r in chosen}) != 1
        or (configured.exclude_critical and any(r.removes_critical for r in chosen))
    ):
        raise EffectSelectionChanged(
            "The selected effects changed. Choose the effects again."
        )
    patient = chosen[0].miniature_root
    rows = [row for row in rows if row.miniature_root_id == patient.pk]
    reduction, source = discount(record, configured)
    return {
        **(
            {
                "patient": str(patient.pk),
                "patient_name": patient.name,
                "acting_name": record.fighter.name,
                "warn_patient_action": configured.warn_patient_action,
            }
            if configured.other_model_type_id
            else {}
        ),
        **(
            {
                "discount": min(reduction, configured.unit_price * len(chosen)),
                "discount_source": source,
            }
            if reduction
            else {}
        ),
        "effects": [choice for choice in options(rows) if choice["key"] in keys],
        "unit_price": configured.unit_price,
        "clear_critical": configured.clear_critical
        and patient.status == Status.CRITICAL
        and any(row.causes_critical for row in chosen)
        and not any(row.causes_critical for row in rows if str(row.pk) not in keys)
        and not held_picks(record)
        .filter(
            miniature_root_id=patient.pk,
            pickable__modifiers__op_sets_status__status=Status.CRITICAL,
        )
        .exclude(pickable__slot_type_id=configured.slot_type_id)
        .exists(),
    }


def apply(op, record, configured, reviewed):
    keys = [row["key"] for row in reviewed["effects"]]
    rows = list(assignments(record, configured).filter(pk__in=keys))
    if len(rows) != len(keys) or (
        configured.exclude_critical and any(row.removes_critical for row in rows)
    ):
        raise EffectSelectionChanged(
            "The selected effects changed. Choose the effects again."
        )
    for row in rows:
        op.remove(row, action_record=record, before_pick=row)
    if reviewed["clear_critical"]:
        op.set_status(
            rows[0].miniature_root,
            Status.ACTIVE,
            note=str(record.action),
            action_record=record,
        )


def treatment_receipt(record):
    target = record.review.get("target")
    return (
        isinstance(target, dict)
        and bool(target.get("patient") and target.get("effects"))
        and not target.get("clear_critical")
        and all(
            line["resource"] == "credits" for line in record.review.get("price", [])
        )
    )


def undo_snapshot(record):
    from n26.core.models import ActionRecord, LedgerEvent

    if record.state != ActionRecord.State.COMPLETED or not treatment_receipt(record):
        raise Refusal("This action has no completed treatment to undo.")
    target = record.review["target"]
    removed = record.ledger_events.filter(kind=LedgerEvent.Kind.REMOVED)
    selected = {effect["key"] for effect in target["effects"]}
    keys = set(removed.values_list("assignment_id", flat=True))
    rows = list(
        Assignment.objects.filter(
            pk__in=keys,
            archived=True,
            gang_root_id=record.gang_id,
            miniature_root_id=target["patient"],
            miniature_root__membership__archived=False,
            miniature_root__membership__gang_id=record.gang_id,
            modified__lte=record.completed_event.created,
        ).order_by("pk")
    )
    roots = {
        str(pk)
        for pk in removed.exclude(before_pick=None).values_list(
            "before_pick_id", flat=True
        )
    }
    dependencies = {
        row.pk: {
            key for key in (row.parent_id, row.caused_by_id, row.chosen_for_id) if key
        }
        for row in rows
    }
    external = {key for parents in dependencies.values() for key in parents} - keys
    rolls = {row.roll_id for row in rows if row.roll_id}
    if (
        not roots.issubset(selected)
        or not selected.issubset(str(key) for key in keys)
        or len(rows) != len(keys)
        or Assignment.objects.filter(
            Q(pk__in=external, archived=True) | Q(roll_id__in=rolls, archived=False)
        ).exists()
    ):
        raise Refusal(
            "The treated injuries or their assignments changed. Review the fighter’s card."
        )
    try:
        order = TopologicalSorter(
            {
                key: sorted(parents & keys, key=str)
                for key, parents in dependencies.items()
            }
        ).static_order()
        restore = [str(key) for key in order]
    except CycleError as exc:
        raise Refusal(
            "The treated injuries depend on each other and cannot be restored."
        ) from exc
    amount = sum(line["amount"] for line in record.review.get("price", []))
    balance = record.gang.recompute_credits()
    if balance is not None and balance + amount > 2_147_483_647:
        raise Refusal("The stash cannot hold the refund.")
    return {
        "record": str(record.pk),
        "revision": record.revision,
        "completed": str(record.completed_event_id),
        "effects": restore,
        "amount": amount,
    }


def undo(op, record, expected):
    from n26.core.models import ActionRecord, LedgerEvent

    if (
        record.state == ActionRecord.State.UNDONE
        and str(record.completed_event_id) == expected.get("completed")
        and record.revision == expected.get("revision", -2) + 1
    ):
        return record
    if expected != undo_snapshot(record):
        raise Refusal("The treatment changed. Review it again before undoing it.")
    rows = {
        str(row.pk): row
        for row in Assignment.objects.filter(pk__in=expected["effects"])
    }
    for key in expected["effects"]:
        row = rows[key]
        op.restore(
            row, action_record=record, after_pick=row if row.pickable_id else None
        )
    if expected["amount"]:
        op.receive_credits(
            expected["amount"], f"Undo {record.action}", action_record=record
        )
    record.state = ActionRecord.State.UNDONE
    record.revision += 1
    record.save(update_fields=["state", "revision", "modified"])
    op.event(
        record.fighter,
        LedgerEvent.Kind.ACTION_USE_UNDONE,
        action_record=record,
        note=str(record.action),
    )
    return record
