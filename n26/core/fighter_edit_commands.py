"""Responses for the model edits that stay on Fighter Edit."""

from django.contrib.messages import get_messages
from django.http import JsonResponse

from n26.core.equip_purchase import UnavailableEquipment
from n26.core.model_card_commands import tally_step
from n26.core.owned_actions import change
from n26.core.views.owned import counter_feedback, owned_feedback
from n26.library.staged import sees_staged


def wants_fighter_json(request):
    return request.headers.get("Accept") == "application/json"


def refused(message, *, status=422):
    return JsonResponse({"errors": {"__all__": [message]}}, status=status)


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
    return JsonResponse(fields, status=409)


def card_command(request, miniature, action):
    """Use equipment and counter receipts scoped to this model."""
    gang = miniature.gang
    data = request.POST
    counter = action == "counter-amount"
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
            )
        else:
            result = change(
                gang,
                request.user,
                "reassign" if action in {"fit", "detach"} else action,
                data.get("assignment", ""),
                data,
                include_staged=sees_staged(request.user),
                model_key=str(miniature.pk),
                require_key=True,
            )
    except UnavailableEquipment as error:
        return refused(error.public_message)
    if result.refused:
        return refused(result.refused, status=409 if result.conflict else 422)
    if counter:
        counter_feedback(request, gang, result)
    else:
        owned_feedback(request, result)
    return completed(request, requestKey=data["request_key"])
