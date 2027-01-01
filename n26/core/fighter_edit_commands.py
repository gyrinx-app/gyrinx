"""Responses for the model edits that stay on Fighter Edit."""

from uuid import UUID

from django.contrib import messages
from django.contrib.messages import get_messages
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse

from n26.core.equip_purchase import UnavailableEquipment, purchase_payload
from n26.core.fields import to_ulid
from n26.core.model_card_commands import counter_payload, tally_step
from n26.core.models import EquipReceipt, Miniature
from n26.core.operations import operation
from n26.core.owned_actions import change, owned_payload
from n26.core.status import Status
from n26.core.templatetags.richtext import rich_text_nodes
from n26.core.views.owned import counter_feedback, locked_fighter_dialog, owned_feedback
from n26.library.staged import sees_staged

_COUNTER_ACTION = "counter-amount"
_OWNED_ACTIONS = {"sell", "refund", "remove", "reassign", "rechoose", "accessorise"}
_REASSIGN_ACTIONS = {"fit", "detach"}
CARD_ACTIONS = _OWNED_ACTIONS | _REASSIGN_ACTIONS | {_COUNTER_ACTION}
_RECEIPT_NOTICE = "Your earlier change was saved before this model was removed."
_REMOVED_BEFORE_SAVE = "This model was removed before the change could be saved."


def wants_fighter_json(request):
    return request.headers.get("Accept") == "application/json"


def refused(message, *, status=422):
    return JsonResponse({"errors": {"__all__": [message]}}, status=status)


def terminal_refusal(request_key, errors, *, code="target_unavailable", **facts):
    return JsonResponse(
        {
            "code": code,
            "terminal": True,
            "requestKey": request_key,
            "errors": errors,
            **facts,
        },
        status=409,
    )


def completed(request, **facts):
    feedback = [
        {"text": str(message), "tone": message.level_tag or "info"}
        for message in get_messages(request)
    ]
    return JsonResponse({"outcome": "completed", "messages": feedback, **facts})


def stale_detail(snapshot, action):
    label = action if action == "picture" else f"saved {action}"
    fields = {
        "errors": {
            "__all__": [
                f"The {label} changed while you were editing. Save again to replace it."
            ]
        },
        "revision": snapshot.revisions[action],
    }
    if action == "picture":
        image = snapshot.subject.image
        fields["imageUrl"] = image.url if image else ""
    else:
        value = getattr(snapshot.subject, action)
        fields["savedText"] = {"value": value, "content": rich_text_nodes(value)}
    return JsonResponse(fields, status=409)


def equipment_command(request, pk, action):
    """The URL names the copy and command. Never infer the model from its new holder."""
    from n26.core.views.permissions import _own_miniature_or_404

    data = request.POST
    model = data.get("model", "")
    if (
        not model
        or data.get("recovery_key") != f"fighter-edit:{request.user.pk}:{model}"
        or data.get("assignment") != str(pk)
        or not data.get("equipment_review")
        or _owned_action(data.get("act")) != action
    ):
        return refused("Review this model’s equipment before saving.", status=409)
    try:
        miniature = _own_miniature_or_404(request, model)
    except Http404:
        return recall_card_command(request, model, action)
    return card_command(request, miniature, action)


def card_command(request, miniature, action):
    """Use equipment and counter receipts scoped to this model."""
    gang = miniature.gang
    data = request.POST
    counter = action == _COUNTER_ACTION
    try:
        if counter:
            result = tally_step(
                gang,
                request.user,
                data.get("assignment", ""),
                data,
                model_key=str(miniature.pk),
                require_key=True,
                amount=True,
                settle_unavailable=True,
            )
        else:
            result = change(
                gang,
                request.user,
                _owned_action(action),
                data.get("assignment", ""),
                data,
                include_staged=sees_staged(request.user),
                model_key=str(miniature.pk),
                require_key=True,
                settle_unavailable=True,
                fighter_panel=locked_fighter_dialog(request),
            )
    except UnavailableEquipment as error:
        return refused(error.public_message)
    if result.terminal:
        live = Miniature.objects.filter(
            pk=miniature.pk,
            membership__gang=gang,
            membership__archived=False,
        ).exists()
        facts = {} if live else {"reviewHref": reverse("n26-gang", args=[gang.pk])}
        return terminal_refusal(
            data["request_key"], {"__all__": [result.refused]}, **facts
        )
    if result.refused:
        if not counter and result.field and data.get("equipment_review"):
            return JsonResponse(
                {"errors": {result.field: [result.refused]}}, status=422
            )
        return refused(result.refused, status=409 if result.conflict else 422)
    if counter:
        counter_feedback(request, gang, result)
        message = (
            f"The earlier change to {result.name} was already saved."
            if result.replayed
            else f"Saved the change to {result.name}."
        )
        messages.success(request, message)
    else:
        owned_feedback(request, result)
    return completed(request, requestKey=data["request_key"])


def _owned_action(action):
    return "reassign" if action in _REASSIGN_ACTIONS else action


def model_receipts(user, pk, raw_key, *, equip=False):
    """Recall an actor's receipts for this model in a gang they still own."""
    if not user.is_active:
        raise Http404("No such model edit")
    try:
        key = UUID(raw_key)
        model_key = str(to_ulid(pk))
    except ValueError, AttributeError, TypeError:
        raise Http404("No such model edit") from None
    receipts = EquipReceipt.objects.filter(
        request_key=key,
        actor=user,
        gang__owner=user,
        gang__archived=False,
    )
    if equip:
        # A catalogue purchase binds its destination inside the offer identity.
        # Counter steps use the model, without Fighter Edit's amount marker.
        receipts = receipts.filter(
            Q(
                payload__holder=model_key,
                payload__equipment_review__isnull=False,
                payload__version__in=[1, 2],
                payload__action__in=_OWNED_ACTIONS,
            )
            | Q(
                payload__identity__holder=model_key,
                payload__action="buy",
                payload__version__in=[1, 2],
            )
            | Q(
                payload__model=model_key,
                payload__format="counter-step-v1",
                payload__amount__isnull=True,
            )
        )
    else:
        receipts = receipts.filter(payload__model=model_key)
    return receipts, model_key, key


def _removed_model(user, model_key, **filters):
    return get_object_or_404(
        Miniature.objects.select_related("membership__gang"),
        Q(membership__archived=True) | Q(status=Status.LEFT),
        pk=model_key,
        membership__gang__owner=user,
        membership__gang__archived=False,
        **filters,
    )


def _settle_removed_command(user, key, model_key, payload):
    gang = _removed_model(user, model_key).gang
    with operation(gang, actor=user) as op:
        _removed_model(user, model_key, membership__gang=gang)
        receipt = EquipReceipt.objects.filter(gang=gang, request_key=key).first()
        if receipt:
            if receipt.actor_id != user.pk or receipt.payload != payload:
                raise Http404("No such model edit")
            return receipt
        if payload.get("action") != "buy":
            try:
                to_ulid(payload["assignment"])
            except ValueError:
                raise Http404("No such model edit") from None
        return op.record_equip_receipt(
            key, payload, {"outcome": "unavailable", "message": _REMOVED_BEFORE_SAVE}
        )


def recall_card_command(request, pk, action, *, equip=False):
    """Recall or settle a card command that reached a removed model."""
    data = request.POST
    key = data.get("request_key", "")
    receipts, model_key, request_key = model_receipts(
        request.user, pk, key, equip=equip
    )
    if (
        equip
        and data.get("recovery_key") != f"equip-fighter:{request.user.pk}:{model_key}"
    ):
        raise Http404("No such equipment change")
    assignment = data.get("assignment", "")
    try:
        if equip and action == "buy":
            if not data.get("thing"):
                raise Http404("No such equipment change")
            payload = purchase_payload(
                data, {"holder": model_key, "list": data.get("list", "")}
            )
        elif equip and action == "tally":
            payload = counter_payload(assignment, data, model_key=model_key)
        elif equip:
            if action not in _OWNED_ACTIONS or not data.get("equipment_review"):
                raise Http404("No such equipment change")
            payload = owned_payload(action, assignment, data)
            payload["holder"] = model_key
        elif action == _COUNTER_ACTION:
            payload = counter_payload(
                assignment, data, model_key=model_key, amount=True
            )
        else:
            payload = owned_payload(
                _owned_action(action), assignment, data, model_key=model_key
            )
    except UnavailableEquipment:
        raise Http404("No such model edit") from None
    receipt = receipts.filter(payload=payload).first()
    if receipt is None:
        receipt = _settle_removed_command(request.user, request_key, model_key, payload)
    review = reverse("n26-gang", args=[receipt.gang_id])
    refusal = _announce_receipt(request, receipt)
    if refusal:
        return terminal_refusal(key, {"__all__": [refusal]}, reviewHref=review)
    return JsonResponse(
        {
            "outcome": "completed",
            "requestKey": key,
            "reviewHref": review,
            "messages": [{"text": _RECEIPT_NOTICE, "tone": "success"}],
        }
    )


def recall_card_receipt(request, pk, *, equip=False):
    """Recover the acknowledgement on an explicit revisit to a removed model."""
    receipts, model_key, key = model_receipts(
        request.user, pk, request.GET.get("recover", ""), equip=equip
    )
    if not equip:
        receipts = receipts.filter(
            Q(payload__format="counter-step-v1", payload__amount=True)
            | Q(payload__version__in=[1, 2], payload__action__in=_OWNED_ACTIONS)
        )
    receipt = receipts.first()
    if receipt is None:
        model = _removed_model(request.user, model_key)
        if EquipReceipt.objects.filter(gang=model.gang, request_key=key).exists():
            raise Http404("No such model edit")
        messages.warning(
            request, "This model was removed before its change could be confirmed."
        )
        return redirect("n26-gang", model.gang.pk)
    _announce_receipt(request, receipt)
    return redirect("n26-gang", receipt.gang_id)


def _announce_receipt(request, receipt):
    if receipt.result.get("confirmation"):
        detail = "This purchase still needed confirmation. No credits were spent."
        messages.warning(request, detail)
        return detail
    if receipt.result.get("outcome") == "unavailable":
        detail = receipt.result["message"]
        messages.warning(request, detail)
        return detail
    messages.success(request, _RECEIPT_NOTICE)
    return ""
