"""Record campaign dice and edit an outcome through the same HTML and JSON views."""

from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.core.campaign_permissions import may_record_campaign
from n26.core.campaign_records import (
    outcome_revision,
    record_roll_page,
    recorded_roll_page,
)
from n26.core.campaigns import campaign_operation
from n26.core.forms import CampaignRollForm, CampaignRollOutcomeForm
from n26.core.models import CampaignRoll, TableCommandReceipt
from n26.core.operations import Refusal
from n26.core.views.campaign_commands import fingerprint
from n26.core.views.campaign_table_pages import form_errors, posted_key
from n26.core.views.permissions import (
    _any_campaign_or_404,
    _campaign_form_login,
    _own_campaign_or_404,
    _recording_campaign_or_404,
)


def _roll(campaign, key):
    try:
        return get_object_or_404(
            CampaignRoll.objects.select_related("gang", "miniature", "battle"),
            campaign=campaign,
            pk=key,
        )
    except ValidationError:
        raise Http404("No such dice roll") from None


def _editable(roll, actor):
    return roll.actor_id == actor.pk and not (roll.battle_id and roll.battle.archived)


def _json(request):
    return (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )


def _conflict(message):
    return {"errors": {"__all__": [message]}, "status": 409}


def _save(request, op, form, roll):
    """Resolve retries under the campaign lock, before choices can invalidate a saved roll."""
    campaign, actor = op.campaign, op.actor
    if actor is None or not may_record_campaign(campaign, actor):
        raise Http404
    note = roll is not None
    if note and not _editable(roll, actor):
        raise Http404
    key = posted_key(request)
    revision = request.POST.get("revision", "")
    if note and (_json(request) or revision or "request_key" in request.POST):
        if not key or not revision:
            return _conflict("Reload the saved roll before editing this note.")
    if not note and not key:
        if "request_key" not in form.errors:
            form.add_error("request_key", "Reload this page before rolling.")
        return {"errors": form_errors(form), "status": 422}
    command = "dice-note" if note else "dice-roll"
    # Only keep a digest of submitted text. The roll and log own the actual note.
    payload = {
        "digest": fingerprint(
            str(roll.pk) if note else "",
            revision,
            {
                name: request.POST.get(name, "")
                for name in form.fields
                if name != "request_key"
            },
        )
    }
    if key:
        receipt = TableCommandReceipt.objects.filter(
            campaign=campaign, request_key=key
        ).first()
        if receipt:
            if (
                receipt.actor_id != actor.pk
                or receipt.command != command
                or receipt.payload != payload
            ):
                return _conflict(
                    "This save key was used for another change. Review the form before saving."
                )
            result = receipt.result
            if (
                note
                and "version" in result
                and result["version"] != outcome_revision(roll)
            ):
                result = _conflict(
                    "Your earlier save succeeded, but the note has since changed."
                )
            return {**result, "recorded": True}
        if not note and campaign.dice_rolls.filter(request_key=key).exists():
            # Older page submissions have no receipt to compare with this request.
            return _conflict(
                "This roll has already been recorded. Check the campaign log."
            )

    if note and revision and revision != outcome_revision(roll):
        result = _conflict(
            "This note changed in another tab. Compare the saved note with your draft."
        )
    else:
        if form.is_valid():
            try:
                if note:
                    roll = op.note_roll(roll, form.cleaned_data["outcome"])
                else:
                    roll = op.record_roll(**form.cleaned_data)
            except Refusal as exc:
                form.add_error(None, exc.public_message)
        if form.errors:
            result = {"errors": form_errors(form), "status": 422}
        else:
            result = {"roll": str(roll.pk), "version": outcome_revision(roll)}
    if key and (_json(request) or "roll" in result):
        TableCommandReceipt.objects.create(
            campaign=campaign,
            actor=actor,
            request_key=key,
            command=command,
            payload=payload,
            result=result,
        )
        return {**result, "recorded": True}
    return result


def _failure(request, result, page):
    return JsonResponse(
        {
            "errors": result["errors"],
            "recorded": result.get("recorded", False),
            "requestKey": request.POST.get("request_key", ""),
            "page": page,
        },
        status=result["status"],
    )


def _success(request, page, notice):
    return JsonResponse(
        {
            "requestKey": request.POST["request_key"],
            "page": page,
            "notice": notice,
        }
    )


def _result(request, campaign, roll, form=None):
    may_note = _editable(roll, request.user) and may_record_campaign(
        campaign, request.user
    )
    if form is None:
        form = CampaignRollOutcomeForm(initial={"outcome": roll.outcome})
    return recorded_roll_page(request, campaign, roll, form, may_note=may_note)


@never_cache
@vary_on_headers("Accept")
@_campaign_form_login
@require_http_methods(["GET", "HEAD", "POST"])
def record_campaign_roll(request, pk):
    campaign = _recording_campaign_or_404(request, pk)
    saving = request.method == "POST"
    again = request.GET.get("again") if not saving else None
    previous = _roll(campaign, again) if again else None
    if previous and previous.actor_id != request.user.pk:
        raise Http404
    form = CampaignRollForm(request.POST if saving else None, campaign=campaign)
    if saving:
        with campaign_operation(campaign, actor=request.user) as op:
            result = _save(request, op, form, None)
        if "roll" in result:
            if not _json(request):
                return redirect(
                    "n26-campaign-roll", pk=campaign.pk, roll_pk=result["roll"]
                )
            roll = _roll(campaign, result["roll"])
            return _success(
                request, _result(request, campaign, roll), "Dice roll recorded."
            )
        if _json(request):
            fresh = CampaignRollForm(campaign=campaign)
            return _failure(request, result, record_roll_page(request, campaign, fresh))
        if not form.errors:
            form.add_error(None, result["errors"])
        # A corrected submission from a native error page is a new command.
        form.data = request.POST.copy()
        form.data["request_key"] = str(uuid4())
    page = record_roll_page(request, campaign, form, previous=previous)
    if _json(request):
        return JsonResponse(page)
    return render(
        request,
        "n26/record_campaign_roll.html",
        {
            "campaign": campaign,
            "form": form,
            "record_roll": page,
            "roll_source": page["source"],
            "roll_attribution": page["attribution"],
        },
    )


@never_cache
@vary_on_headers("Accept")
@_campaign_form_login
@require_http_methods(["GET", "HEAD", "POST"])
def campaign_roll(request, pk, roll_pk):
    campaign = _any_campaign_or_404(request, pk)
    if request.method == "POST":
        form = CampaignRollOutcomeForm(request.POST)
        with campaign_operation(campaign, actor=request.user) as op:
            roll = _roll(campaign, roll_pk)
            result = _save(request, op, form, roll)
            # Read the saved revision before releasing the lock to another editor.
            if "roll" in result and _json(request):
                roll = _roll(campaign, roll_pk)
        if "roll" in result:
            if _json(request):
                message = (
                    "Outcome note saved." if roll.outcome else "Outcome note cleared."
                )
                return _success(request, _result(request, campaign, roll), message)
            messages.success(request, "Outcome note saved.")
            return redirect("n26-campaign", pk=campaign.pk)
        if _json(request):
            return _failure(request, result, _result(request, campaign, roll))
        if not form.errors:
            form.add_error(None, result["errors"])
    else:
        roll = _roll(campaign, roll_pk)
        form = CampaignRollOutcomeForm(initial={"outcome": roll.outcome})
    page = _result(request, campaign, roll, form)
    if _json(request):
        return JsonResponse(page)
    return render(
        request,
        "n26/campaign_roll.html",
        {
            "campaign": campaign,
            "roll": roll,
            "form": form,
            "may_note": page["mayNote"],
            "faces": page["faces"],
            "dice_groups": page["groups"],
            "recorded_roll": page,
        },
    )


@login_required
@require_GET
def preview_pool_roll(request, pk):
    """Read the same table and visible entries used when adding to the pool."""
    from n26.core.campaigns import roll_table_entries, tables_in_play
    from n26.core.views.campaigns import _asset_type_asked_for
    from n26.library.models import Dice
    from n26.library.staged import sees_staged

    campaign = _own_campaign_or_404(request, pk, with_owner_badge=False)
    asset_type = _asset_type_asked_for(campaign, request.GET.get("type", ""))
    if asset_type is None:
        raise Http404("No such asset type")
    tables = (
        tables_in_play(campaign, include_staged=sees_staged(request.user))
        .filter(asset_type=asset_type)
        .exclude(dice="")
    )
    try:
        table = get_object_or_404(tables, pk=request.GET.get("table", ""))
    except ValidationError:
        raise Http404("No such table") from None
    try:
        rolled = int(request.GET.get("rolled", ""))
    except ValueError:
        return JsonResponse(
            {"status": "invalid", "message": "Enter a whole-number roll."}
        )
    dice = Dice(table.dice)
    if rolled not in Dice.rolls(dice):
        return JsonResponse(
            {
                "status": "invalid",
                "message": f"You cannot roll {rolled} on a {dice.label}.",
            }
        )
    entry = table.landing(rolled, roll_table_entries(table, request.user))
    if entry is None:
        return JsonResponse(
            {
                "status": "invalid",
                "message": f"No result on this table covers a roll of {rolled}.",
            }
        )
    return JsonResponse({"status": "valid", "message": str(entry.asset)})
