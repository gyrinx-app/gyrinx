"""Confirm Refund and Delete from the model editor or the gang sheet."""

from uuid import UUID

from django.contrib import messages
from django.contrib.messages.storage.base import BaseStorage
from django.core.signing import BadSignature
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from n26.analytics import EventVerb, N26Noun, record
from n26.core.departure import apply_departure, departure_for
from n26.core.departure_display import offer_for, review_for, signer
from n26.core.models import Gang, Miniature, ModelChoiceReceipt
from n26.core.operations import Refusal, operation
from n26.core.owned_actions import refund_words, refunded_credits
from n26.core.views.permissions import _own_miniature_or_404


@require_POST
@never_cache
def departure_command(request, pk):
    if not request.user.is_authenticated:
        return JsonResponse(
            {"error": "Sign in again to change the roster."}, status=401
        )
    return _confirmed(request, pk)


def dismiss(request, pk, kind):
    """Keep ordinary confirmation links and forms rendered before the upgrade."""
    if request.method == "POST" and (
        "request_key" in request.POST
        or request.content_type == "application/json"
        or request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    ):
        return _confirmed(request, pk, native=kind)
    miniature = _own_miniature_or_404(request, pk)
    sheet = reverse("n26-gang", args=[miniature.gang.pk])
    if request.method != "POST":
        return redirect(f"{sheet}?{kind}={miniature.pk}")
    return _confirmed(
        request, str(miniature.pk), native=kind, legacy_gang=miniature.gang.pk
    )


def _message(miniature, left):
    gang = miniature.gang
    if refunded_credits(gang, left.paid) or left.points:
        amount = refund_words(gang, left.paid, left.points)
        message = f"Refunded {miniature.name} — {amount} back."
    else:
        message = f"Deleted {miniature.name}."
    if left.moved:
        message += f" Their kit is in the stash ({left.moved} line{'s' if left.moved != 1 else ''})."
    return message


def _message_tag(actor, pk):
    return f"departure-{actor.pk}-{pk}"


def departure_messages(request, leaving):
    # A browser can receive the flash cookie but lose the confirmation. Let
    # the exact retry confirm that removal and keep every unrelated message.
    if not leaving or "removed" not in leaving:
        return {}
    tag = _message_tag(request.user, leaving["removed"])
    return {
        "messages": [
            m
            for m in messages.get_messages(request)
            if tag not in (m.extra_tags or "").split()
        ]
    }


def _declined(message, *, field="__all__", status=409):
    return {"outcome": "refused", "errors": {field: [message]}, "status": status}


@transaction.atomic
def _confirmed(request, pk, *, native="", legacy_gang=None):
    """Serialise the live review, the operation and its receipt on the gang.

    A lost response can be retried after membership removal. Record rejections
    too, so a delayed delivery cannot apply a previously rejected confirmation.
    """
    actor = request.user
    tokens = request.POST.getlist("request_key")
    kind, gang_id, key, revision = native, legacy_gang, None, ""
    if legacy_gang is None:
        if len(tokens) != 1:
            raise Http404
        try:
            issued = signer(actor, pk).unsign_object(tokens[0])
        except BadSignature:
            raise Http404 from None
        key = UUID(issued["id"])
        kind, gang_id, revision = issued["kind"], issued["gang"], issued["revision"]
        if native and kind != native:
            raise Http404
    gang = get_object_or_404(
        Gang.objects.select_for_update(), pk=gang_id, owner=actor, archived=False
    )
    choices = request.POST.getlist("kit")
    if native and not choices:
        # The original primary submit button posts no kit field.
        choices = ["with"]
    kit = choices[0] if choices in (["with"], ["stash"]) else ""
    payload = {
        "action": "departure",
        "model": pk,
        "kind": kind,
        "kit": kit,
        "revision": revision,
    }
    previous = (
        ModelChoiceReceipt.objects.filter(gang=gang, request_key=key).first()
        if key
        else None
    )
    if previous and (previous.actor_id != actor.pk or previous.payload != payload):
        raise Http404
    if previous and previous.result["outcome"] == "saved":
        return _respond(request, gang, native, pk, previous.result)

    miniature = (
        Miniature.objects.select_related("membership__gang__stash")
        .filter(pk=pk, membership__gang=gang, membership__archived=False)
        .first()
    )
    replacement = None
    try:
        if miniature is None:
            raise Refusal("This model has already left the roster.")
        departure = departure_for(miniature)
        review, current = review_for(miniature, kind, departure)
        if previous:
            result = previous.result
        elif key and current != revision:
            result = _declined(
                "The model or their equipment changed. Check the new details before confirming."
            )
        elif not kit or (kit == "stash" and not departure.stashable and key):
            result = _declined(
                "Choose what to do with the equipment.", field="kit", status=422
            )
        else:
            with operation(gang, actor=actor) as op:
                left = apply_departure(op, miniature, departure, kind, kit)
                result = {
                    "outcome": "saved",
                    "message": _message(miniature, left),
                    "model_name": miniature.name,
                }
                if key:
                    op.record_model_choice_receipt(key, payload, result)
            record(
                request,
                N26Noun.MODEL,
                EventVerb.DELETE,
                miniature,
                kind=left.kind,
                kit=kit,
                refunded=left.paid,
                trade_points=left.points,
            )
            return _respond(request, gang, native, pk, result)
        replacement = offer_for(actor, miniature, review, current)
    except Refusal as refusal:
        result = _declined(refusal.public_message)
    if key and not previous:
        with operation(gang, actor=actor) as op:
            op.record_model_choice_receipt(key, payload, result)
    return _respond(request, gang, native, pk, result, replacement)


def _respond(request, gang, native, pk, result, replacement=None):
    sheet = reverse("n26-gang", args=[gang.pk])
    if result["outcome"] == "saved":
        tag = _message_tag(request.user, pk)
        storage = messages.get_messages(request)
        assert isinstance(storage, BaseStorage)
        queued = any(tag in (m.extra_tags or "").split() for m in storage)
        storage.used = False
        if not queued:
            messages.success(request, result["message"], extra_tags=tag)
        data = {"nextUrl": sheet}
    else:
        if native:
            messages.error(request, next(iter(result["errors"].values()))[0])
        data = {"errors": result["errors"], "offer": replacement}
    if native:
        return redirect(sheet)
    return JsonResponse(
        {
            "outcome": result["outcome"],
            "requestKey": request.POST["request_key"],
            **data,
        },
        status=result.get("status", 200),
    )
