"""Validated equipment actions shared by native and JSON command views."""

from dataclasses import dataclass
from uuid import UUID

from django.core.exceptions import ValidationError

from n26.core.equip_purchase import (
    UnavailableEquipment,
    choices_picked,
    selection_keys,
    stable_choices,
)
from n26.core.owned import (
    can_unbolt,
    is_built_in_profile,
    is_detachable,
    is_possession,
    thing_key,
)


@dataclass(frozen=True)
class Touched:
    key: str
    miniature: object | None


def row_behind(assignment):
    node = assignment
    while node.parent_id is not None:
        node = node.parent
    return Touched(key=thing_key(node.assignable), miniature=node.miniature_root)


@dataclass
class OwnedResult:
    assignment: object | None = None
    touched: Touched | None = None
    also: str = ""
    message: str = ""
    tone: str = "success"
    refused: str = ""
    changed: bool = False
    verb: str = "update"
    facts: dict | None = None
    detached_to_stash: bool = False
    replayed: bool = False
    conflict: bool = False
    terminal: bool = False
    field: str = ""


class _Recalled(Exception):
    """Exit the transaction before operation settlement can touch the gang."""

    def __init__(self, result):
        self.result = result


def change(
    gang,
    user,
    action,
    assignment_key,
    data,
    *,
    include_staged=False,
    require_key=False,
    model_key="",
    settle_unavailable=False,
    review_stash=False,
    equip_holder="",
    fighter_panel=None,
):
    """Recheck access and the current possession under the gang's write lock."""
    from n26.core.equipment_review import validate_fighter_panel
    from n26.core.gang_sheet_changes import SheetChanged
    from n26.core.models import Assignment, EquipReceipt
    from n26.core.operations import NotEnoughCredits, Refusal, operation
    from n26.core.stash_review import review_for

    raw_key = data.get("request_key", "")
    try:
        key = UUID(raw_key) if raw_key else None
    except ValueError, AttributeError:
        return OwnedResult(refused="Reload this page before changing equipment.")
    if key is None and (require_key or review_stash):
        return OwnedResult(refused="Reload this page before changing equipment.")
    review = data.get("equipment_review", "")
    try:
        payload = owned_payload(action, assignment_key, data, model_key=model_key)
    except UnavailableEquipment as error:
        if review and action == "rechoose":
            return OwnedResult(refused=error.public_message, field="selection")
        raise
    if equip_holder and "recovery_key" in data:
        # Older Equip tabs retry with receipts that predate holder identity.
        payload["holder"] = equip_holder
    from_stash = equip_holder == "stash"
    if equip_holder and not from_stash:
        model_key = equip_holder
    if "equipment_review" in data and (
        not review or len(review) > 128 or not fighter_panel or not model_key or not key
    ):
        return OwnedResult(refused="Review this equipment again.", conflict=True)
    if review_stash:
        revision = data.get("revision", "")
        if not revision or len(revision) > 128:
            return OwnedResult(
                refused="Review this item in the stash again.", conflict=True
            )
        payload["stash"] = revision
    can_settle = (
        key is not None
        and assignment_key
        and (equip_holder or (model_key and settle_unavailable))
    )
    try:
        with operation(gang, actor=user) as op:
            gang.refresh_from_db()
            gang.forget_open_activities()
            if not user.is_authenticated or gang.owner_id != user.pk or gang.archived:
                raise Refusal("You can no longer equip this gang.")
            if key is not None:
                previous = EquipReceipt.objects.filter(
                    gang=gang, request_key=key
                ).first()
                if previous is not None:
                    if previous.actor_id != user.pk or previous.payload != payload:
                        raise _Recalled(
                            OwnedResult(
                                refused="This form was already used for a different equipment change. Reload the page.",
                                conflict=True,
                            )
                        )
                    raise _Recalled(recall_owned(previous.result))
            try:
                assignment = (
                    Assignment.objects.select_related(
                        "ledger_entry",
                        "miniature_root__membership",
                        "parent",
                        "gang_root",
                    )
                    .filter(pk=assignment_key, gang_root=gang, archived=False)
                    .first()
                )
            except ValidationError:
                raise UnavailableEquipment("No such possession") from None

            if review_stash and key is not None:
                try:
                    review_for(gang, assignment, action).validate(data)
                except SheetChanged as error:
                    # An earlier delivery can still be waiting for the same lock.
                    # Settle this key so a later move back cannot revive the command.
                    message = error.public_message
                    op.record_equip_receipt(
                        key, payload, {"outcome": "unavailable", "message": message}
                    )
                    return OwnedResult(refused=message, terminal=True)
            if (
                assignment is None
                or (from_stash and not assignment.stash_root_id)
                or (
                    model_key
                    and (
                        str(assignment.miniature_root_id) != model_key
                        or assignment.miniature_root is None
                        or assignment.miniature_root.membership is None
                        or assignment.miniature_root.membership.archived
                        or assignment.miniature_root.membership.gang_id != gang.pk
                    )
                )
            ):
                refusal = (
                    "No such possession"
                    if assignment is None
                    else "That equipment is not on this model."
                )
                if can_settle:
                    message = (
                        "That equipment is no longer in the stash. This change was not saved."
                        if from_stash
                        else "That equipment is no longer on this model. This change was not saved."
                    )
                    op.record_equip_receipt(
                        key, payload, {"outcome": "unavailable", "message": message}
                    )
                    return OwnedResult(refused=message, terminal=True)
                raise UnavailableEquipment(refusal)

            if not is_possession(assignment.assignable):
                raise UnavailableEquipment("Not something the gang owns")
            op.require_equipment_change(assignment.miniature_root_id)
            reviewed_price = None
            if review and key is not None and fighter_panel is not None:
                try:
                    panel = fighter_panel(gang, assignment, action)
                    reviewed_price = validate_fighter_panel(panel, data)
                except SheetChanged as error:
                    # A late delivery cannot revive this request if the terms revert.
                    message = error.public_message
                    op.record_equip_receipt(
                        key, payload, {"outcome": "unavailable", "message": message}
                    )
                    return OwnedResult(refused=message, terminal=True)
            result = OwnedResult(
                assignment=assignment,
                touched=row_behind(assignment),
                facts={
                    "gang_id": str(gang.pk),
                    "miniature_id": str(assignment.miniature_root_id)
                    if assignment.miniature_root_id
                    else None,
                    "thing": str(assignment.assignable),
                    "action": action,
                },
            )
            if action in {"sell", "refund", "remove"} and is_built_in_profile(
                assignment
            ):
                parent = (
                    str(assignment.parent.assignable)  # ty: ignore[missing-union-attribute]  # parent_id is set, so the parent row is present
                    if assignment.parent_id
                    else "the weapon"
                )
                name = assignment.assignable.name or str(assignment.assignable)
                raise Refusal(
                    f"You cannot {action} {name} on its own. It comes with {parent}."
                )
            if action == "sell":
                _sell(op, assignment, data, result)
            elif action == "reassign":
                _reassign(op, assignment, data, result)
            elif action == "rechoose":
                _rechoose(op, assignment, data, result)
            elif action == "accessorise":
                _accessorise(
                    op,
                    assignment,
                    data,
                    result,
                    include_staged=include_staged,
                    reviewed_price=reviewed_price,
                )
            elif action in {"remove", "refund"}:
                _remove(op, assignment, action, result)
            else:
                raise UnavailableEquipment("No such equipment action")
            if key is not None:
                op.record_equip_receipt(key, payload, owned_record(result))
            return result
    except _Recalled as replay:
        return replay.result
    except Refusal as error:
        gang.refresh_from_db()
        gang.forget_open_activities()
        field = getattr(error, "field", "")
        if review and isinstance(error, NotEnoughCredits):
            field = {"accessorise": "accessory", "rechoose": "selection"}.get(
                action, ""
            )
        return OwnedResult(refused=error.public_message, field=field)


def _sell(op, assignment, data, result):
    from n26.core.operations import detachable_children

    name = str(assignment.assignable)
    stash = getattr(op.gang, "stash", None)
    keeping = (
        []
        if data.get("accessories") == "sell" or stash is None
        else detachable_children(assignment)
    )
    for child in keeping:
        op.move(child, stash)
    proceeds = op.sell(assignment)
    if proceeds is None:
        result.message = f"{name} was already removed."
        result.tone = "info"
        return
    result.changed = True
    result.verb = "archive"
    result.facts.update(proceeds=proceeds, stashed=len(keeping))
    kept = ", ".join(str(child.assignable) for child in keeping)
    result.message = f"Sold {name} for {proceeds}¢."
    if kept:
        result.message += f" {kept} went to the stash."


def _reassign(op, assignment, data, result):
    from n26.core.models import Assignment, Miniature
    from n26.core.operations import FieldRefusal, Refusal

    name = str(assignment.assignable)
    came_from = assignment.miniature_root
    off = str(assignment.parent.assignable) if assignment.parent_id else ""
    stays_on = (
        f"You cannot take {name} off {off}. Only a bought accessory can come off."
    )
    if (
        assignment.parent_id is not None
        and assignment.caused_by_id is not None
        and is_detachable(assignment.assignable)
    ):
        raise Refusal(stays_on)
    wanted = data.get("to")
    if wanted == "stash":
        destination = getattr(op.gang, "stash", None)
    elif wanted == "held":
        if assignment.parent_id is None:
            destination = None
        elif not can_unbolt(assignment):
            raise Refusal(stays_on)
        else:
            destination = came_from or getattr(op.gang, "stash", None)
    elif wanted == "weapon":
        try:
            destination = (
                Assignment.objects.filter(
                    pk=data.get("weapon", ""),
                    gang_root=op.gang,
                    archived=False,
                )
                .exclude(weapon=None)
                .exclude(pk=assignment.pk)
                .exclude(pk=assignment.parent_id)
                .first()
            )
        except ValidationError:
            destination = None
    else:
        try:
            destination = Miniature.objects.filter(
                pk=data.get("miniature", ""),
                membership__gang=op.gang,
                membership__archived=False,
            ).first()
        except ValidationError:
            destination = None
    if destination is None:
        message = f"There is nowhere to move {name} to."
        if wanted in {"weapon", "model"}:
            raise FieldRefusal("weapon" if wanted == "weapon" else "miniature", message)
        raise Refusal(message)
    if wanted == "held":
        result.also = thing_key(assignment.assignable)
    elif isinstance(destination, Assignment):
        landed = row_behind(destination)
        if landed.miniature == result.touched.miniature:
            result.also = landed.key
    op.reassign(assignment, destination)
    result.changed = True
    result.facts["to"] = wanted if wanted in {"stash", "weapon", "held"} else "model"
    if wanted == "stash":
        result.message = f"Moved {name} to the stash."
    elif wanted == "weapon":
        result.message = f"Fitted {name} to {destination.assignable}."  # ty: ignore[missing-union-attribute]  # a weapon move lands on an Assignment
    elif wanted == "held":
        result.message = f"Took {name} off {off}."
        if came_from is None:
            result.message += " It is in the stash."
            result.detached_to_stash = True
    else:
        result.message = f"Moved {name} to {destination.name}."  # ty: ignore[missing-union-attribute]  # a model move lands on a Miniature


def _rechoose(op, assignment, data, result):
    from n26.core.browse import offered_choices
    from n26.core.operations import FieldRefusal
    from n26.library.models.assignable import Optioned

    thing = assignment.assignable
    if not isinstance(thing, Optioned) or not thing.offers_a_choice:
        raise UnavailableEquipment("Nothing to choose")
    try:
        picked = (
            stable_choices(data["selection"], offered_choices(thing))
            if "selection" in data
            else choices_picked(data, thing_key(thing), offered_choices(thing))
        )
    except UnavailableEquipment as error:
        if data.get("equipment_review"):
            raise FieldRefusal("selection", error.public_message) from None
        raise
    taken = {row.default_set_id for row in assignment.chosen_options.all()}
    entry = getattr(assignment, "ledger_entry", None)
    before = entry.paid if entry is not None else 0
    try:
        op.rechoose(assignment, option=[option.default_set for option in picked])
    except ValueError:
        if data.get("equipment_review"):
            raise FieldRefusal(
                "selection", "Choose the equipment options again."
            ) from None
        raise UnavailableEquipment("Choose the equipment options again.") from None
    if entry is not None:
        entry.refresh_from_db()
    after = entry.paid if entry is not None else 0
    result.facts["delta"] = after - before
    now = {row.default_set_id for row in assignment.chosen_options.all()}
    if now == taken:
        result.message = f"{thing}'s options are unchanged."
        return
    result.changed = True
    holds = ", ".join(option.name for option in thing.options_taken(now))
    settled = (
        f" — {after - before}¢ more."
        if after > before
        else f" — {before - after}¢ back."
        if after < before
        else "."
    )
    result.message = f"{thing} now has {holds}{settled}"


def _accessorise(op, assignment, data, result, *, include_staged, reviewed_price):
    from n26.core.operations import FieldRefusal
    from n26.library.models import Weapon, WeaponAccessory

    if not isinstance(assignment.assignable, Weapon):
        raise UnavailableEquipment("Not a weapon")
    try:
        accessory = WeaponAccessory.objects.selectable(
            include_staged=include_staged
        ).get(pk=data.get("accessory", ""))
    except WeaponAccessory.DoesNotExist, ValidationError, ValueError:
        raise FieldRefusal(
            "accessory", "That accessory does not fit this weapon."
        ) from None
    # The gang lock does not prevent the library from changing a price.
    if reviewed_price is not None and accessory.price != reviewed_price:
        raise FieldRefusal(
            "accessory", "The price changed. Reopen this weapon to check it."
        )
    bought = op.buy(assignment, thing=accessory)
    result.assignment = bought
    result.changed = True
    result.verb = "create"
    result.facts.update(
        thing=accessory.name, onto=str(assignment.assignable), paid=bought.rating
    )
    result.message = f"Fitted {accessory.name} to {assignment.assignable} — {bought.ledger_entry.paid}¢."


def _remove(op, assignment, action, result):
    from n26.core.operations import refund_of, trade_points_in

    name = str(assignment.assignable)
    if action == "refund":
        refunding, paid = refund_of(assignment)
        points = trade_points_in(refunding)
        if op.gang.credits_unlimited and not points:
            action = "remove"
    removed = op.refund(assignment) if action == "refund" else op.remove(assignment)
    if removed is None:
        result.message = f"{name} was already removed."
        result.tone = "info"
        return
    result.changed = True
    result.verb = "archive"
    result.facts["action"] = action
    if action == "refund":
        result.facts.update(refunded=paid, trade_points=points)
        result.message = (
            f"Refunded {name} — {refund_words(op.gang, paid, points)} back."
        )
    else:
        result.message = f"Removed {name}."


def refunded_credits(gang, paid):
    """Return recorded credit payment only when the gang tracks a credit budget."""
    return 0 if gang.credits_unlimited else paid


def refund_words(gang, paid, trade_points):
    """Describe refundable credits and founding trade points, omitting unused resources."""
    from django.template.defaultfilters import pluralize

    credits = refunded_credits(gang, paid)
    if not trade_points:
        return f"{credits}¢"
    points = f"{trade_points} trade point{pluralize(trade_points)}"
    return f"{credits}¢ and {points}" if credits else points


def removal_words(gang, paid, trade_points):
    """Explain that removal returns nothing and identify any available refund alternative."""
    if not gang.credits_unlimited:
        return "No credits are returned. Use Refund instead to recover the amount paid."
    if trade_points:
        return (
            "No trade points are returned. Use Refund instead to recover "
            f"{refund_words(gang, paid, trade_points)}."
        )
    return "Removal does not refund the purchase."


def owned_payload(action, assignment_key, data, *, model_key=""):
    names = {"accessories", "to", "weapon", "miniature", "accessory"}
    payload = {"action": action, "assignment": str(assignment_key)}
    if model_key:
        payload["model"] = model_key
    if review := data.get("equipment_review"):
        payload["equipment_review"] = review
    if "selection" in data:
        return {
            **payload,
            "version": 2,
            "selection": sorted(selection_keys(data["selection"])),
            "fields": {
                name: data.getlist(name) for name in sorted(names) if name in data
            },
        }
    return {
        **payload,
        "version": 1,
        "fields": {
            name: data.getlist(name)
            for name in sorted(data)
            if name in names or ":option:" in name
        },
    }


def owned_record(result):
    return {
        "touched": {
            "key": result.touched.key,
            "miniature": str(result.touched.miniature.pk)
            if result.touched.miniature
            else "",
        },
        "also": result.also,
        "message": result.message,
        "tone": result.tone,
        "changed": result.changed,
        "detachedToStash": result.detached_to_stash,
    }


def recall_owned(record):
    from n26.core.models import Miniature

    if record.get("outcome") == "unavailable":
        return OwnedResult(refused=record["message"], replayed=True, terminal=True)
    miniature = (
        Miniature.objects.filter(pk=record["touched"]["miniature"]).first()
        if record["touched"]["miniature"]
        else None
    )
    return OwnedResult(
        touched=Touched(record["touched"]["key"], miniature),
        also=record["also"],
        message=record["message"],
        tone=record["tone"],
        changed=record["changed"],
        detached_to_stash=record["detachedToStash"],
        replayed=True,
    )
