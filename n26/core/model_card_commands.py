"""Locked direct model-counter steps shared by native and React equipment controls."""

from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import ValidationError

from n26.core.equip_purchase import UnavailableEquipment

MOST_A_TALLY_MOVES = 1000


@dataclass
class CounterResult:
    assignment: object | None = None
    value: int | None = None
    change: int = 0
    name: str = ""
    refused: str = ""
    replayed: bool = False
    conflict: bool = False
    terminal: bool = False


def counter_payload(assignment_key, data, *, model_key="", amount=False):
    """Canonical input for a counter change and its receipt."""
    try:
        change = int(data.get("change", ""))
    except ValueError, TypeError:
        raise UnavailableEquipment("Enter an amount to add or remove.") from None
    if not change or abs(change) > MOST_A_TALLY_MOVES:
        raise UnavailableEquipment(
            f"Enter a non-zero amount between {-MOST_A_TALLY_MOVES} and {MOST_A_TALLY_MOVES}."
        )
    payload = {
        "format": "counter-step-v1",
        "assignment": str(assignment_key),
        "change": change,
        "model": model_key,
    }
    if amount:
        payload["amount"] = True
    return payload


def tally_step(
    gang,
    actor,
    assignment_key,
    data,
    *,
    require_key=False,
    model_key="",
    amount=False,
    settle_unavailable=False,
):
    """Apply a bounded recorded-counter delta once, rechecking access under the gang lock."""
    from n26.core.models import Assignment, EquipReceipt
    from n26.core.operations import Refusal, operation
    from n26.library.models import Counter

    payload = counter_payload(assignment_key, data, model_key=model_key, amount=amount)
    change = payload["change"]
    try:
        key = UUID(data["request_key"]) if data.get("request_key") else None
    except ValueError, AttributeError:
        return CounterResult(refused="Reload this page before changing the counter.")
    if require_key and key is None:
        return CounterResult(refused="Reload this page before changing the counter.")
    can_settle = settle_unavailable and key is not None and model_key and assignment_key
    try:
        with operation(gang, actor=actor) as op:
            gang.refresh_from_db()
            if not actor.is_authenticated or gang.owner_id != actor.pk or gang.archived:
                raise Refusal("You can no longer edit this gang.")
            if key:
                receipt = EquipReceipt.objects.filter(
                    gang=gang, request_key=key
                ).first()
                if receipt:
                    if receipt.actor_id != actor.pk or receipt.payload != payload:
                        return CounterResult(
                            refused="This form was already used for a different equipment change. Reload the page.",
                            conflict=True,
                        )
                    if receipt.result.get("outcome") == "unavailable":
                        return CounterResult(
                            refused=receipt.result["message"],
                            replayed=True,
                            terminal=True,
                        )
                    return CounterResult(
                        value=receipt.result["value"],
                        name=receipt.result["name"],
                        change=change,
                        replayed=True,
                    )
            try:
                assignment = (
                    Assignment.objects.select_related(
                        "counter", "miniature_root__membership"
                    )
                    .filter(pk=assignment_key, gang_root=gang, archived=False)
                    .first()
                )
            except ValidationError:
                raise UnavailableEquipment(
                    "That counter is no longer available."
                ) from None

            refusal = ""
            if assignment is None:
                refusal = "That counter is no longer available."
            elif not isinstance(assignment.assignable, Counter):
                raise UnavailableEquipment("That counter is not on an active model.")
            elif (
                assignment.miniature_root is None
                or assignment.miniature_root.membership is None
                or assignment.miniature_root.membership.archived
                or assignment.miniature_root.membership.gang_id != gang.pk
            ):
                refusal = "That counter is not on an active model."
            elif model_key and str(assignment.miniature_root_id) != model_key:
                refusal = "That counter is not on this model."
            if refusal:
                if can_settle:
                    message = refusal + " This change was not saved."
                    op.record_equip_receipt(
                        key, payload, {"outcome": "unavailable", "message": message}
                    )
                    return CounterResult(refused=message, terminal=True)
                raise UnavailableEquipment(refusal)

            if amount and change < 0 and assignment.counter.minimum == 0:  # ty: ignore[missing-union-attribute]  # refusal returns when assignment is None
                from n26.core.models import CounterValue

                if not CounterValue.objects.filter(
                    assignment=assignment, value__gt=0
                ).exists():
                    raise Refusal(
                        "This counter is already 0. Enter a positive amount to increase it."
                    )
            name = str(assignment.assignable)  # ty: ignore[missing-union-attribute]  # refusal returns when assignment is None
            value = op.tally(assignment, change)
            if key:
                op.record_equip_receipt(key, payload, {"value": value, "name": name})
            return CounterResult(
                assignment=assignment, value=value, change=change, name=name
            )
    except Refusal as error:
        gang.refresh_from_db()
        gang.forget_open_activities()
        return CounterResult(refused=error.public_message)
