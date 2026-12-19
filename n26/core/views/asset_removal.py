"""Confirm the specific unclaimed holding and its battle links before removal."""

from uuid import uuid4

from django.contrib import messages
from django.core import signing
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.core.campaign_table import table_view_href
from n26.core.campaigns import campaign_operation
from n26.core.confirm_page import remove_asset_page
from n26.core.models import TableCommandReceipt
from n26.core.operations import Refusal
from n26.core.views.campaign_asset_rolls import campaign_changes
from n26.core.views.campaign_commands import (
    CampaignConflict,
    check_owner,
    command_key,
    fingerprint,
)
from n26.core.views.campaigns import _campaign_asset_or_404
from n26.core.views.permissions import (
    _campaign_form_json,
    _campaign_form_login,
    _own_campaign_or_404,
)

REMOVE = "remove-holding"
SALT = "n26.remove-holding"


def _facts(holding, user):
    battles = list(holding.staked_in.order_by("pk").values_list("pk", "archived"))
    return {
        "actor": user.pk,
        "campaign": str(holding.campaign_id),
        "holding": str(holding.pk),
        "name": str(holding),
        "modified": holding.modified.isoformat(),
        "owner": str(holding.holder_id),
        "revision": holding.ownership_revision,
        "battles": fingerprint(battles),
        "count": len(battles),
        "archived": sum(archived for _, archived in battles),
    }


def _remove(request, campaign, asset_pk):
    key = command_key(request)
    token = request.POST.get("revision", "")
    payload = {"holding": str(asset_pk), "snapshot": fingerprint(token)}
    with campaign_operation(campaign, actor=request.user) as op:
        check_owner(op)
        if key:
            # The first request may already have removed the holding.
            receipt = TableCommandReceipt.objects.filter(
                campaign=campaign, request_key=key
            ).first()
            if receipt:
                if (
                    receipt.command != REMOVE
                    or receipt.actor_id != request.user.pk
                    or receipt.payload != payload
                ):
                    raise Refusal("This save key belongs to a different change.")
                return receipt.result["message"]
        try:
            holding = _campaign_asset_or_404(campaign, asset_pk)
        except Http404:
            if not key:
                raise
            raise CampaignConflict(
                "This asset is no longer in this campaign."
            ) from None
        if holding.held:
            raise CampaignConflict(
                f"{holding.holder.gang.name} holds this asset. Unassign it first."
            )
        if key or token:
            try:
                previous = signing.Signer(salt=SALT).unsign_object(token)
            except signing.BadSignature:
                raise Refusal(
                    "Reopen the confirmation before removing this asset."
                ) from None
            if previous != _facts(holding, request.user):
                raise CampaignConflict(
                    "This asset or its battle links changed. Review the campaign before removing it."
                )
        message = f"Removed {holding}."
        if op.remove_asset(holding) is None:
            raise CampaignConflict("This asset is no longer in this campaign.")
        if key:
            TableCommandReceipt.objects.create(
                campaign=campaign,
                actor=request.user,
                request_key=key,
                command=REMOVE,
                payload=payload,
                result={"message": message},
            )
    return message


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "HEAD", "POST"])
@_campaign_form_login
def remove_asset(request, pk, asset_pk):
    campaign = _own_campaign_or_404(
        request, pk, with_owner_badge=request.method == "GET"
    )
    back = table_view_href(request, reverse("n26-campaign", args=[pk])) + "#assets"
    detail = request.GET.get("from") == "detail"
    if request.method == "POST":
        json = _campaign_form_json(request)
        response = {"nextUrl": back, "requestKey": request.POST.get("request_key", "")}
        try:
            message = _remove(request, campaign, asset_pk)
        except Refusal as error:
            if json:
                changed = isinstance(error, CampaignConflict)
                return JsonResponse(
                    {
                        **response,
                        "code": "revision_conflict" if changed else "invalid",
                        "errors": {"__all__": [error.public_message]},
                    },
                    status=409 if changed else 422,
                )
            messages.error(request, error.public_message)
            return redirect(back)
        if json and request.GET.get("dialog") == "1" and not detail:
            response["changes"] = campaign_changes(request, campaign)
        else:
            messages.success(request, message)
        if json:
            return JsonResponse({**response, "message": message})
        return redirect(back)

    wants_json = (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )
    try:
        holding = _campaign_asset_or_404(campaign, asset_pk)
    except Http404:
        if (
            not wants_json
            and TableCommandReceipt.objects.filter(
                campaign=campaign,
                actor=request.user,
                command=REMOVE,
                payload__holding=str(asset_pk),
            ).exists()
        ):
            messages.info(request, "This asset was already removed.")
            return redirect(back)
        raise
    facts = _facts(holding, request.user)
    cancel = (
        table_view_href(request, reverse("n26-campaign-asset", args=[pk, asset_pk]))
        if detail
        else back
    )
    page = remove_asset_page(request, campaign, holding, cancel)
    page.update(
        kind="remove",
        command={
            "requestKey": str(uuid4()),
            "viewer": str(request.user.pk),
            "revision": signing.Signer(salt=SALT).sign_object(facts),
        },
        fromDetail=detail,
        campaignHref=back,
    )
    if holding.held:
        page["submitLabel"] = ""
    elif count := facts["count"]:
        archived = facts["archived"]
        active = count - archived
        groups = []
        if active:
            qualifier = "active " if archived else ""
            groups.append(
                f"one {qualifier}battle"
                if active == 1
                else f"{active} {qualifier}battles"
            )
        if archived:
            groups.append(
                "one archived battle"
                if archived == 1
                else f"{archived} archived battles"
            )
        affected = " and ".join(groups)
        page["notes"] = [
            f"Removing this asset clears the stake from {affected}. Battle results and gang history stay in place."
        ]
    if wants_json:
        return JsonResponse(page)
    return render(
        request,
        "n26/confirm_action.html",
        {
            "page": page,
            "campaign": campaign,
            "back": back,
            "head_title": page["title"],
            "nav_here": "campaigns",
        },
    )
