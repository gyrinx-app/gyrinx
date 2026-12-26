"""Owners manage Trading Post visits, founding and personal Trade Points."""

from dataclasses import dataclass
from urllib.parse import urlencode
from uuid import UUID, uuid4

from django import forms
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.http import Http404, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.analytics import EventVerb, N26Noun, record
from n26.core.built_in_actions import trading_post_visit_relevant
from n26.core.operations import Refusal
from n26.core.trade_points_workflow import (
    FOUNDING,
    HIRE_TIME,
    VISIT,
    TradeConflict,
    TradePoints,
    Unavailable,
    change,
)
from n26.core.trading import as_offer
from n26.core.views.gang_settings import render_gang_editor
from n26.core.views.permissions import (
    _own_gang_or_404,
    _own_miniature_or_404,
    may_see_founding,
    own_address,
)
from n26.flags import post_cycle_enabled


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
def fighter_hire_time_action(request, pk):
    from n26.core.fighter_edit_commands import completed, refused

    if not request.user.is_authenticated:
        return _login(request)
    miniature = _own_miniature_or_404(request, pk)
    gang = miniature.membership.gang
    at = reverse("n26-edit-fighter", args=[miniature.pk]) + "#actions"
    if request.method != "POST":
        return redirect(at)

    as_json = _json(request)
    data = request.POST
    key = None
    if as_json or "request_key" in data:
        try:
            key = UUID(data.get("request_key", ""))
        except ValueError:
            return (
                refused("Check the current hire-time action.")
                if as_json
                else redirect(at)
            )
        if not data.get("revision") or data.get("act") not in (
            "start",
            "reopen",
            "finish",
        ):
            return (
                refused("Check the current hire-time action.")
                if as_json
                else redirect(at)
            )
    try:
        result = change(
            gang, request.user, HIRE_TIME, data, key=key, model_id=miniature.pk
        )
    except Unavailable:
        raise Http404 from None
    except Refusal as error:
        if as_json:
            return JsonResponse(
                {
                    "requestKey": str(key),
                    "code": "activity_changed",
                    "errors": {"__all__": [error.public_message]},
                },
                status=409,
            )
        messages.error(request, error.public_message)
        return redirect(at)
    if not result.replay:
        record(
            request,
            N26Noun.MODEL,
            EventVerb.UPDATE,
            miniature,
            action=HIRE_TIME,
            act=data.get("act"),
        )
        messages.success(request, result.message)
    elif as_json:
        messages.info(
            request,
            "This change was already saved. Check the current hire-time action.",
        )
    if as_json:
        return completed(request, requestKey=str(key), replayed=result.replay)
    return redirect(at)


def hire_time_context(gang, miniature, computed):
    """Keep the reviewed allowance and the displayed spending on the same read."""
    from n26.core.founding import hire_time_review
    from n26.core.hire_policy import equipment_is_fixed

    review = hire_time_review(gang, miniature, computed)
    if not review:
        return {}
    equip_at = ""
    if review.state.act == "finish" and not equipment_is_fixed(miniature):
        post = _the_trading_post()
        if post is not None:
            equip_at = reverse("n26-equip", args=[miniature.pk]) + f"?list={post.pk}"
    return {
        "hire_time_review": review,
        "hire_time_action_url": reverse(
            "n26-fighter-hire-time-action", args=[miniature.pk]
        ),
        "hire_time_equip_url": equip_at,
    }


def _trade_points_form(gang, offered):
    """Build visit-selection props with each model's contribution and an optional total override."""
    points = {visitor.key: visitor.trade_points for visitor in offered}
    return {
        "amountLabel": "Custom TP amount" if offered else "Trade Points",
        "amountDescription": "Optional. Replaces the selected models' total."
        if offered
        else "",
        "emptyMessage": f"No model in {gang.name} adds Trade Points.",
        "groups": [
            {
                "name": group.name,
                "options": [
                    {
                        "key": option.key,
                        "name": option.name,
                        "points": points[option.key],
                    }
                    for option in group.options
                ],
            }
            for group in as_offer(offered).groups
        ],
    }


def _the_trading_post():
    """Resolve the standard Trading Post in the default pack, excluding same-named custom posts."""
    from n26.library.models import Collection, get_default_pack
    from n26.library.standard_content import TRADING_POST_COLLECTION

    return Collection.objects.filter(
        name=TRADING_POST_COLLECTION, pack=get_default_pack()
    ).first()


@dataclass(frozen=True)
class TradeLinks:
    visit: str
    founding: str
    manual: bool
    resume: str
    expected: str

    def ended(self, gang):
        """Only resume an action that sent the player to one specific visit."""
        return bool(
            self.resume
            and self.expected
            and (not gang.open_visit or str(gang.open_visit.pk) != self.expected)
        )


def _links(request, gang):
    visit = reverse("n26-gang-trade-points", args=[gang.pk])
    founding = reverse("n26-gang-founding-action", args=[gang.pk])
    manual = request.GET.get("manual") == "1" and post_cycle_enabled(request.user)
    resume = own_address(request, request.GET.get("return_url"))
    expected = request.GET.get("visit", "")
    params = {"manual": "1"} if manual else {}
    if resume and expected:
        params.update(visit=expected, return_url=resume)
    if params:
        visit += "?" + urlencode(params)
    params.setdefault("return_url", visit)
    return TradeLinks(
        visit, founding + "?" + urlencode(params), manual, resume, expected
    )


def _panel(request, gang, links):
    state = TradePoints(gang)
    visit = gang.open_visit
    latest = gang.latest_founding_activity()
    founding_act = state.founding_action if may_see_founding(gang, request.user) else ""
    allowances = state.allowances if founding_act else []
    post = _the_trading_post() if visit or allowances else None

    from n26.core.hire_policy import fixed_equipment

    fixed = set(fixed_equipment(gang)) if post else set()

    def member(model):
        return {
            "id": str(model.pk),
            "name": model.name,
            "equipHref": reverse("n26-equip", args=[model.pk]) + f"?list={post.pk}"
            if post and model.pk not in fixed
            else "",
        }

    receipt = state.receipt
    offer = None
    if not receipt:
        offered = state.offered
        offer = _trade_points_form(gang, offered)

    return {
        "tab": "trade-points",
        "action": reverse("n26-edit-gang", args=[gang.pk]),
        "viewer": str(request.user.pk),
        "csrfToken": get_token(request),
        "excludedType": ""
        if trading_post_visit_relevant(gang)
        else str(gang.gang_type),
        "manual": links.manual,
        "visit": {
            "href": links.visit,
            "revision": state.visit_revision,
            "requestKey": str(uuid4()),
            "activity": str(visit.pk) if visit else "",
            "offer": offer,
            "receipt": {
                "available": receipt.available,
                "spent": receipt.spent,
                "remaining": receipt.remaining,
                "sources": receipt.summary,
                "visitors": [c.name for c in receipt.contributors if c.name],
                "roster": [member(m) for m in state.members] if post else [],
            }
            if receipt
            else None,
        },
        "founding": {
            "href": links.founding,
            "act": founding_act,
            "revision": state.founding_revision if founding_act else "",
            "requestKey": str(uuid4()),
            "activity": str(latest.pk) if latest else "",
            "allowances": [
                {
                    **member(row.model),
                    "available": row.granted,
                    "spent": row.spent,
                    "remaining": row.remaining,
                }
                for row in allowances
            ],
        },
    }


def _json(request):
    return (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )


def _command(request, gang, kind, links, *, back):
    as_json = _json(request)
    data = request.POST
    sheet = as_json and kind == FOUNDING and data.get("source") == "sheet"
    key = None
    if as_json or "request_key" in data:
        try:
            key = UUID(data.get("request_key", ""))
        except ValueError:
            return (
                JsonResponse(
                    {"errors": {"__all__": ["Reload Trade Points and try again."]}},
                    status=422,
                )
                if as_json
                else HttpResponseRedirect(back)
            )
        if not data.get("revision"):
            return (
                JsonResponse(
                    {"errors": {"__all__": ["Review Trade Points before saving."]}},
                    status=422,
                )
                if as_json
                else HttpResponseRedirect(back)
            )
    try:
        result = change(
            gang,
            request.user,
            kind,
            data,
            key=key,
            expected_visit=links.expected if kind == VISIT else "",
        )
    except Unavailable:
        raise Http404 from None
    except forms.ValidationError as error:
        if as_json:
            return JsonResponse(
                {
                    "requestKey": str(key),
                    "errors": error.message_dict,
                    "terminal": True,
                },
                status=422,
            )
        messages.error(request, error.messages[0])
        return HttpResponseRedirect(back)
    except Refusal as error:
        if as_json:
            if isinstance(error, TradeConflict):
                if sheet:
                    return JsonResponse(
                        {
                            "requestKey": str(key),
                            "code": "sheet_changed",
                            "error": error.public_message,
                        },
                        status=409,
                    )
                gang = _own_gang_or_404(request, gang.pk)
                if links.ended(gang):
                    return JsonResponse(
                        {
                            "requestKey": str(key),
                            "code": "visit_ended",
                            "nextUrl": links.resume,
                            "errors": {
                                "__all__": ["This Trading Post visit has ended."]
                            },
                        },
                        status=409,
                    )
                return JsonResponse(
                    {
                        "requestKey": str(key),
                        "code": "activity_conflict",
                        "errors": {"__all__": [error.public_message]},
                        "panel": _panel(request, gang, links),
                    },
                    status=409,
                )
            return JsonResponse(
                {
                    "requestKey": str(key),
                    "errors": {"__all__": [error.public_message]},
                },
                status=422,
            )
        messages.error(request, error.public_message)
        return HttpResponseRedirect(back)

    if not result.replay:
        detail = (
            {"trade_points": result.brought}
            if kind == VISIT
            else {"action": kind, "act": data.get("act")}
        )
        record(request, N26Noun.GANG, EventVerb.UPDATE, gang, **detail)
    if sheet:
        return JsonResponse(
            {"requestKey": str(key), "message": result.message, "replay": result.replay}
        )
    finishing = kind == VISIT and data.get("act") == "finish"
    resume = links.resume if finishing and (links.expected or not as_json) else ""
    if not as_json or resume:
        if not result.replay:
            messages.success(request, result.message)
        if as_json:
            return JsonResponse({"requestKey": str(key), "nextUrl": resume})
        return HttpResponseRedirect(resume or back)
    gang = _own_gang_or_404(request, gang.pk)
    if links.ended(gang):
        if not result.replay:
            messages.success(request, result.message)
        return JsonResponse({"requestKey": str(key), "nextUrl": links.resume})
    return JsonResponse(
        {
            "requestKey": str(key),
            "message": result.message,
            "replay": result.replay,
            "panel": _panel(request, gang, links),
        }
    )


def _login(request):
    if _json(request):
        return JsonResponse(
            {"error": "Sign in again to manage Trade Points."}, status=401
        )
    return redirect_to_login(request.get_full_path())


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
def gang_trade_points(request, pk):
    """Show the visit picker and personal grants, or apply a reviewed visit."""
    if not request.user.is_authenticated:
        return _login(request)
    gang = _own_gang_or_404(request, pk)
    links = _links(request, gang)
    if request.method == "POST":
        return _command(request, gang, VISIT, links, back=links.visit)
    if links.ended(gang):
        if _json(request):
            return JsonResponse({"nextUrl": links.resume})
        return HttpResponseRedirect(links.resume)
    panel = _panel(request, gang, links)
    if _json(request):
        return JsonResponse(panel)
    return render_gang_editor(request, gang, panel)


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
def gang_founding_action(request, pk):
    """Use the same founding rules from the gang sheet and the Trade Points tab."""
    if not request.user.is_authenticated:
        return _login(request)
    gang = _own_gang_or_404(request, pk)
    if not may_see_founding(gang, request.user):
        raise Http404
    back = own_address(
        request, request.POST.get("return_url") or request.GET.get("return_url")
    ) or reverse("n26-gang", args=[gang.pk])
    if request.method == "GET":
        if _json(request):
            state = TradePoints(gang)
            latest = gang.latest_founding_activity()
            return JsonResponse(
                {
                    "act": state.founding_action,
                    "activity": str(latest.pk) if latest else "",
                    "revision": state.founding_revision,
                    "allowances": [
                        {"name": row.model.name, "remaining": row.remaining}
                        for row in state.allowances
                    ],
                }
            )
        return HttpResponseRedirect(back)
    return _command(request, gang, FOUNDING, _links(request, gang), back=back)
