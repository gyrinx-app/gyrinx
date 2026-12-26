"""Owner commands from the gang sheet's card manager."""

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from n26.analytics import EventVerb, N26Noun, record
from n26.core.card_departures import removal_choices, review_selection
from n26.core.card_layout import save_layout
from n26.core.gang_sheet_changes import SheetChanged
from n26.core.operations import Refusal
from n26.core.render import roster
from n26.core.views.gangs import _confirmation_login
from n26.core.views.permissions import _own_gang_or_404


@never_cache
@_confirmation_login
@require_POST
def arrange_cards(request, pk):
    gang = _own_gang_or_404(request, pk)
    try:
        replay = save_layout(gang, request.user, request.POST)
    except SheetChanged as error:
        return JsonResponse(
            {"code": "sheet_changed", "error": error.public_message}, status=409
        )
    except Refusal as error:
        return JsonResponse({"error": error.public_message}, status=422)
    if not replay:
        record(request, N26Noun.GANG, EventVerb.UPDATE, gang, cards_arranged=True)
    return JsonResponse(
        {
            "requestKey": request.POST["request_key"],
            "replay": replay,
            "message": "Card layout saved.",
        }
    )


@never_cache
@_confirmation_login
@require_GET
def card_departures(request, pk):
    gang = _own_gang_or_404(request, pk)
    try:
        choices = removal_choices(request.GET)
        if not choices:
            raise Refusal("Select a model to refund or delete.")
        preview, _ = review_selection(gang, roster(gang), choices)
        return JsonResponse(preview)
    except Refusal as error:
        return JsonResponse({"error": error.public_message})
