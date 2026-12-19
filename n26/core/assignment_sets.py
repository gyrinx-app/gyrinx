"""Named model cards: equipment-display preferences, not purchases."""

import json
from hashlib import sha256

from django.core.exceptions import ValidationError
from django.db.models import Q, Value
from django.db.models.functions import Lower

from n26.core.models import (
    Assignment,
    AssignmentSet,
    Gang,
    Miniature,
    ModelChoiceReceipt,
)
from n26.write_pause import guarded_write


def equipment_for(miniature):
    """Selectable equipment roots; ammunition follows its weapon."""
    return (
        Assignment.objects.filter(
            miniature=miniature,
            parent__isnull=True,
            archived=False,
            removes=False,
        )
        .filter(Q(weapon__isnull=False) | Q(wargear__isnull=False))
        .select_related("weapon", "wargear")
        .order_by("weapon__name", "wargear__name", "created", "pk")
    )


def _lock_model(miniature):
    # Equipment operations lock the gang first. The same order keeps a sale
    # from racing the validation below without recording a ledger event.
    gang = miniature.gang
    if not (
        Gang.objects.select_for_update()
        .filter(pk=gang.pk, owner_id=gang.owner_id, archived=False)
        .first()
    ):
        raise ValidationError("This gang changed. Reload the page and try again.")
    locked = (
        Miniature.objects.select_for_update(of=("self",))
        .filter(
            pk=miniature.pk,
            membership__gang=gang,
            membership__archived=False,
        )
        .first()
    )
    if locked is None:
        raise ValidationError("This model is no longer in the gang.")
    return locked


def _lock_card(miniature, assignment_set, revision):
    found = (
        AssignmentSet.objects.select_for_update()
        .filter(pk=assignment_set.pk, miniature=miniature)
        .first()
    )
    if found is None:
        raise ValidationError("This model card has been removed.")
    if not revision or revision != found.modified.isoformat():
        raise ValidationError(
            "This model card changed. Reload the page before saving or removing it."
        )
    return found


@guarded_write
def save_model_card(
    miniature, *, name, assignments, assignment_set=None, revision=None
):
    """Save only this model's live equipment, serialised with its purchases."""
    return _save_locked(
        _lock_model(miniature),
        name=name,
        assignments=assignments,
        assignment_set=assignment_set,
        revision=revision,
    )


def _save_locked(locked, *, name, assignments, assignment_set, revision):
    card = (
        _lock_card(locked, assignment_set, revision)
        if assignment_set is not None
        else AssignmentSet(miniature=locked)
    )
    name = name.strip()
    AssignmentSet._meta.get_field("name").clean(name, card)  # ty: ignore[missing-union-attribute]  # name is a CharField; get_field also returns relations
    duplicate = AssignmentSet.objects.filter(miniature=locked).annotate(
        folded_name=Lower("name")
    )
    if card.pk:
        duplicate = duplicate.exclude(pk=card.pk)
    if duplicate.filter(folded_name=Lower(Value(name))).exists():
        raise ValidationError({"name": "This model already has a card with that name."})
    selected = {row.pk for row in assignments}
    available = set(equipment_for(locked).values_list("pk", flat=True))
    if not selected <= available:
        raise ValidationError(
            {
                "assignments": "Some equipment is no longer on this model. Reload the page and choose again."
            }
        )
    card.name = name
    # Saving even an equipment-only edit advances the stale-form token.
    card.save()
    card.assignments.set(selected)
    return card


@guarded_write
def remove_model_card(miniature, assignment_set, *, revision):
    """Remove a display preference, leaving equipment and battle copies alone."""
    _remove_locked(_lock_model(miniature), assignment_set, revision)


def _remove_locked(locked, assignment_set, revision):
    _lock_card(locked, assignment_set, revision).delete()


def equipment_revision(miniature):
    """Include hosted equipment and modifiers that can change any preview on this model."""
    assignments = (
        Assignment.objects.filter(miniature_root=miniature, archived=False)
        .order_by("pk")
        .values_list("pk", "parent_id", "modified")
    )
    versions = [
        (str(pk), str(parent), modified.isoformat())
        for pk, parent, modified in assignments
    ]
    return sha256(json.dumps(versions).encode()).hexdigest()


def _conflict(message, *, code="cards_changed"):
    return {"status": 409, "code": code, "errors": {"__all__": [message]}}


def _change_locked(locked, action, card_id, data):
    from n26.core.assignment_set_forms import ModelCardForm, RemoveModelCardForm

    card = None
    if action != "create":
        card = AssignmentSet.objects.filter(miniature=locked, pk=card_id).first()
        if card is None:
            return _conflict(
                "This card has been removed. Return to the model cards to see what is available."
            )
        if data.get("revision") != card.modified.isoformat():
            return _conflict(
                "This card changed. Review the saved card before continuing."
            )
    if data.get("equipment_revision") != equipment_revision(locked):
        return _conflict(
            "This model’s equipment changed. Review the new choices before continuing."
        )
    if action == "remove":
        assert card is not None
        last = (
            not AssignmentSet.objects.filter(miniature=locked)
            .exclude(pk=card.pk)
            .exists()
        )
        if data.get("last") != ("1" if last else "0"):
            return _conflict(
                "The number of cards changed. Check what will remain before removing this card."
            )
        form = RemoveModelCardForm(data, assignment_set=card)
        if form.is_valid():
            _remove_locked(locked, card, form.cleaned_data["revision"])
            return {
                "status": 200,
                "card": str(card_id),
                "notice": "Model card removed.",
            }
    else:
        form = ModelCardForm(data, miniature=locked, assignment_set=card)
        if form.is_valid():
            try:
                named = _save_locked(locked, assignment_set=card, **form.cleaned_data)
            except ValidationError as error:
                form.add_error(None, error)
            else:
                return {
                    "status": 200,
                    "card": str(named.pk),
                    "revision": named.modified.isoformat(),
                    "notice": "Model card saved.",
                }
    return {
        "status": 422,
        "errors": {key: list(values) for key, values in form.errors.items()},
    }


@guarded_write
def change_model_card(miniature, *, actor, action, card_id, request_key, data):
    """Serialise with equipment writes. Check receipts before resolving a removed card."""
    if miniature.gang.owner_id != actor.pk:
        raise ValidationError("This gang changed. Reload the page and try again.")
    locked = _lock_model(miniature)
    fields = [
        data.get(name, "")
        for name in ("name", "revision", "equipment_revision", "last")
    ]
    fields.extend(sorted(data.getlist("assignments")))
    payload = {
        "action": "card-" + action,
        "model": str(locked.pk),
        "card": str(card_id or ""),
        "digest": sha256(json.dumps(fields).encode()).hexdigest(),
    }
    gang = miniature.gang
    prior = ModelChoiceReceipt.objects.filter(
        gang=gang, request_key=request_key
    ).first()
    if prior:
        if prior.actor_id != actor.pk or prior.payload != payload:
            return _conflict(
                "This save has already been used for another change. Review the card before continuing.",
                code="key_used",
            )
        return {**prior.result, "recorded": True, "replayed": True}
    result = _change_locked(locked, action, card_id, data)
    ModelChoiceReceipt.objects.create(
        gang=gang, actor=actor, request_key=request_key, payload=payload, result=result
    )
    return {**result, "recorded": True, "replayed": False}
