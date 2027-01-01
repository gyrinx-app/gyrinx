"""Resolve computed choices and record picks, rolls and dismissal state.

Assignment choice URLs identify the displayed card, carrier assignment and
offer. Status follow-ups add a status revision. Recompute the card to resolve
each address; removed carriers or changed revisions invalidate it.

Holding choices identify the holding, ownership revision and slot.
Lock affected campaigns before the gang, matching ownership operations.

Single-pick choices replace their existing pick. Multi-pick choices add or
remove one result per submission without evicting another pick when full.
Rolls are recorded before selection and scoped to the same card and choice.
"""

from uuid import uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.messages.storage.base import BaseStorage
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST
from django.views.decorators.vary import vary_on_headers

# Preserve the chooser import surface while native card and asset callers migrate.
from n26.core.choice_workflow import (
    NotOnTheList as NotOnTheList,
)
from n26.core.choice_workflow import (
    _campaign_label_or_404 as _campaign_label_or_404,
)
from n26.core.choice_workflow import (
    _Found as _Found,
)
from n26.core.choice_workflow import (
    _host as _host,
)
from n26.core.choice_workflow import (
    _pick_of as _pick_of,
)
from n26.core.choice_workflow import (
    _roll_at as _roll_at,
)
from n26.core.choice_workflow import (
    _roll_result as _roll_result,
)
from n26.core.choice_workflow import (
    _roll_table as _roll_table,
)
from n26.core.choice_workflow import (
    _settled as _settled,
)
from n26.core.choice_workflow import (
    choice_operation as choice_operation,
)
from n26.core.choice_workflow import (
    find_slot as find_slot,
)
from n26.core.choice_workflow import (
    find_slots as find_slots,
)
from n26.core.owned import with_query
from n26.core.views.permissions import (
    _campaign_form_login,
    _own_gang_or_404,
    own_address,
)

#: URL state requesting dismissed offers and their restoration controls.
SHOW_DISMISSED = "dismissed"
SHOWING = "show"


def showing_dismissed(url):
    """Read dismissed-choice display state from an explicit source URL.

    Partial redraw requests may use an operation URL rather than the page URL.
    """
    from urllib.parse import parse_qs, urlsplit

    query = parse_qs(urlsplit(url).query)
    return SHOWING in query.get(SHOW_DISMISSED, [])


def settle_dismissed(gang, *holders, hide_only=()):
    """Read dismissal keys once for all holders.

    Move model choices into their dismissed list; hide_only holders receive no
    restoration controls.
    """
    from n26.core.models import DismissedOffer
    from n26.core.render import hide_dismissed

    keys = DismissedOffer.keys_for(gang)
    for holder in holders:
        hide_dismissed(keys, holder, removed=holder.dismissed_choices)
    for holder in hide_only:
        hide_dismissed(keys, holder)


def link_slots(gang, *holders, back="", dismiss_back=None, back_by_slot=None):
    """Link all addressable questions to their picker and permitted dismissal actions.

    Use the supplied source-page back destination rather than an operation request
    path. dismiss_back can independently choose where dismissal controls return.
    Preview questions without keys remain unlinked.
    """
    from n26.core.owned import with_query
    from n26.core.status import Status

    back_by_slot = back_by_slot or {}
    for holder in holders:
        # Dead models retain picker links but receive no dismissal or restoration controls.
        dead = getattr(holder, "status", None) == Status.DEAD
        for line in [*holder.questions, *getattr(holder, "dismissed_choices", ())]:
            if not line.key:
                continue
            if line.is_tier_ladder and getattr(holder, "equipment_fixed", False):
                continue
            if line.is_full and not line.is_resolved:
                # Zero-capacity choices remain plain facts; resolved choices keep links for editing.
                continue
            line.href = reverse("n26-choose", args=[gang.pk, line.key])
            picker_back = back_by_slot.get(line.key, back)
            if picker_back:
                line.href = with_query(line.href, **{"return": picker_back})
            if dead:
                continue
            # Add dismissal controls only to eligible unresolved, non-full owner questions.
            # Dismissed questions offer restoration instead.
            line.back = picker_back if dismiss_back is None else dismiss_back
            if not line.allow_dismissal:
                continue
            if line.dismissed:
                line.restore_href = with_query(
                    reverse("n26-restore-offer", args=[gang.pk, line.key]),
                    request_key=uuid4(),
                )
            elif not line.is_resolved and not line.is_full:
                line.dismiss_href = with_query(
                    reverse("n26-dismiss-offer", args=[gang.pk, line.key]),
                    request_key=uuid4(),
                )


def _choice_addresses(request, gang, slot):
    returning = (
        request.POST.get("returning", request.POST.get("return", ""))
        if request.method == "POST"
        else request.GET.get("return", "")
    )
    returning = own_address(request, returning)
    back = returning or reverse("n26-gang", args=[gang.pk])
    here = reverse("n26-choose", args=[gang.pk, slot])
    if returning:
        here = with_query(here, **{"return": returning})
    if request.GET.get("dialog") == "campaign":
        here = with_query(here, dialog="campaign")
    return here, back, returning


def _choice_feedback(request, gang, result, *, inline=False):
    from n26.analytics import EventVerb, N26Noun, record

    if not result.replayed:
        choices = result.facts.get("choices", [result.facts])
        for facts in choices:
            intent = facts.get("action")
            if intent in {"choose", "remove", "none"}:
                verb = (
                    EventVerb.ARCHIVE
                    if intent in {"remove", "none"}
                    else EventVerb.CONFIRM
                )
                record(
                    request,
                    N26Noun.CHOICE,
                    verb,
                    gang,
                    offer=facts["offer"],
                    picked=facts["picked"],
                )
            elif intent in {"roll", "enter"}:
                record(
                    request,
                    N26Noun.CHOICE,
                    EventVerb.UPDATE,
                    gang,
                    offer=facts["offer"],
                    action="roll",
                    entered=facts["entered"],
                )
            elif intent == "dismiss":
                record(
                    request,
                    N26Noun.CHOICE,
                    EventVerb.ARCHIVE,
                    gang,
                    offer=facts["offer"],
                    action="dismiss",
                )
            elif intent == "restore":
                record(
                    request,
                    N26Noun.CHOICE,
                    EventVerb.RESTORE,
                    gang,
                    offer=facts["offer"],
                )
    if result.message:
        message = result.message
        if result.replayed and result.facts.get("action") in {"dismiss", "restore"}:
            action = (
                "dismissal" if result.facts["action"] == "dismiss" else "restoration"
            )
            message = f"This {action} was already saved. Review the current choice on the Edit page."
        elif result.replayed:
            message = (
                "These choices were already saved. No new change was made."
                if "choices" in result.facts
                else "This choice was already saved. No new change was made."
            )
        if inline:
            return message
        tag = f"computed-choice-{result.form.cleaned_data['request_key']}"
        storage = messages.get_messages(request)
        assert isinstance(storage, BaseStorage)
        retained = list(storage)
        queued = any(tag in (item.extra_tags or "").split() for item in retained)
        storage.used = False
        if result.replayed and queued:
            for item in retained:
                if tag in (item.extra_tags or "").split():
                    item.message = message
            # Persist the historical replacement without adding a second tagged message.
            storage.added_new = True
        elif not queued:
            messages.success(request, message, extra_tags=tag)


def _choice_destination(request, gang, result):
    # An embedded screen consumes its own confirmation. A different destination
    # still needs the message on the next page load.
    inline = result.next_url in request.POST.getlist("__choice_inline_return")
    notice = _choice_feedback(request, gang, result, inline=inline)
    data = {"nextUrl": result.next_url}
    if notice:
        data["notice"] = notice
    return data


@login_required
@never_cache
@vary_on_headers("Accept", "HX-Request")
@require_http_methods(["GET", "POST"])
def choose(request, pk, slot):
    """Only the current gang owner may inspect or resolve a computed choice."""
    from n26.core import choice_display, choice_workflow
    from n26.core.action_records import guarded_action_for_slot

    gang = _own_gang_or_404(request, pk)
    here, back, returning = _choice_addresses(request, gang, slot)
    as_json = (
        request.method == "GET"
        and request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )
    result = None
    if request.method == "POST":
        result = choice_workflow.change(
            gang,
            request.user,
            slot,
            request.POST,
            here=here,
            back=back,
            campaign_dialog=request.GET.get("dialog") == "campaign",
        )
        if result.saved:
            _choice_feedback(request, gang, result)
            return redirect(result.next_url)
        if "roll" in result.form.errors:
            raise Http404("No such roll")
        if not result.terminal and "request_key" not in result.form.errors:
            for errors in result.form.errors.values():
                for message in errors:
                    messages.error(request, message)
            return redirect(here)
    try:
        found = find_slot(gang, slot)
    except Http404:
        if not (result and result.terminal) and request.GET.get("recover") != "1":
            raise
        found = None
    if found:
        guarded_action = guarded_action_for_slot(found.anchor)
        if guarded_action is not None:
            destination = reverse(
                "n26-action-flow",
                kwargs={
                    "pk": guarded_action.fighter_id,
                    "record_id": guarded_action.pk,
                    "step": "resume",
                },
            )
            return (
                JsonResponse({"nextUrl": destination})
                if as_json
                else redirect(destination)
            )
        if request.GET.get("dialog") == "campaign":
            table = request.GET.get("display") in {"table", "sheet"}
            _campaign_label_or_404(gang, found, active_only=table)
            if table and as_json:
                return JsonResponse(
                    choice_display.table_label(
                        request,
                        gang,
                        slot,
                        found,
                        here=here,
                        back=back,
                        sheet=request.GET.get("display") == "sheet",
                    )
                )
    form = result.form if result else choice_workflow.initial(found)
    context = {"gang": gang}
    props = choice_display.picker(
        request,
        gang,
        slot,
        found,
        form=form,
        here=here,
        back=back,
        returning=returning,
        terminal=bool(result and result.terminal),
        context=context,
    )
    if as_json and not props["dialog"]:
        return JsonResponse({"page": props})
    template = (
        "n26/includes/campaign_label_dialog.html"
        if props["dialog"]
        else "n26/choose.html"
    )
    context["choice_props"] = props
    response = render(
        request,
        template,
        context,
        status=409 if result and result.terminal else 422 if result else 200,
    )
    if props["dialog"]:
        response["HX-Replace-Url"] = here
    return response


def _label_table(request, gang, back):
    from n26.core.campaign_table import gang_table_props
    from n26.core.models import CampaignMembership
    from n26.core.views.campaigns import refreshed_gang_table

    campaign_id = (
        CampaignMembership.objects.filter(
            gang=gang, left__isnull=True, campaign__archived=False
        )
        .values_list("campaign_id", flat=True)
        .first()
    )
    if campaign_id is None:
        return None
    sheet = refreshed_gang_table(request, campaign_id, back)
    return gang_table_props(sheet) if sheet else None


@never_cache
@require_POST
def choose_command(request, pk, slot):
    """Resolve native and React commands through the same locked workflow."""
    from urllib.parse import parse_qs, urlsplit

    from n26.core import choice_display, choice_workflow

    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in again to save this choice."}, status=401)
    gang = _own_gang_or_404(request, pk)
    here, back, returning = _choice_addresses(request, gang, slot)
    campaign_dialog = request.GET.get("dialog") == "campaign"
    table = campaign_dialog and request.GET.get("display") == "table"
    sheet = campaign_dialog and request.GET.get("display") == "sheet"
    result = choice_workflow.change(
        gang,
        request.user,
        slot,
        request.POST,
        here=here,
        back=back,
        campaign_dialog=campaign_dialog,
        table_revision=request.POST.get("revision", "") if table or sheet else None,
    )
    if result.saved:
        if sheet and result.next_url in {here, back}:
            _choice_feedback(request, gang, result, inline=True)
            return JsonResponse(
                {
                    "requestKey": request.POST["request_key"],
                    "notice": "This choice was already saved."
                    if result.replayed
                    else result.message,
                }
            )
        if table and result.next_url in {here, back}:
            snapshot = _label_table(request, gang, back)
            if snapshot:
                _choice_feedback(request, gang, result, inline=True)
                return JsonResponse(
                    {
                        "requestKey": request.POST["request_key"],
                        "table": snapshot,
                        "notice": "This choice was already saved."
                        if result.replayed
                        else result.message,
                    }
                )
        destination = _choice_destination(request, gang, result)
        if (
            request.GET.get("dialog") == "campaign"
            and request.GET.get("display") == "dialog"
            and urlsplit(result.next_url).path == urlsplit(here).path
        ):
            try:
                found = find_slot(gang, slot)
                _campaign_label_or_404(gang, found)
                page = choice_display.picker(
                    request,
                    gang,
                    slot,
                    found,
                    form=choice_workflow.initial(found),
                    here=here,
                    back=back,
                    returning=returning,
                    dialog=True,
                    roll_key=parse_qs(urlsplit(result.next_url).query).get(
                        "roll", [""]
                    )[0],
                )
            except Http404:
                return JsonResponse({"nextUrl": back})
            return JsonResponse({"nextUrl": result.next_url, "page": page})
        return JsonResponse(destination)
    if result.terminal:
        conflict = {"code": "choice_unavailable", "errors": dict(result.form.errors)}
        if table:
            conflict["table"] = _label_table(request, gang, back)
        return JsonResponse(conflict, status=409)
    return JsonResponse({"errors": dict(result.form.errors)}, status=422)


def _dismissal(request, pk, slot, intent):
    from n26.core import choice_workflow
    from n26.core.fighter_edit_commands import (
        completed,
        terminal_refusal,
        wants_fighter_json,
    )

    gang = _own_gang_or_404(request, pk)
    fallback = (
        with_query(reverse("n26-edit-gang", args=[gang.pk]), tab="dismissed")
        if intent == "restore"
        else reverse("n26-gang", args=[gang.pk])
    )
    back = own_address(request, request.POST.get("back", "")) or fallback
    data = request.POST.copy()
    data["act"] = intent
    if "request_key" not in data:
        data["request_key"] = request.GET.get("request_key", "")
    card = {}
    territory = None
    if data.get("source") == "territory":
        territory = data.get("card_key", "")
        if (
            not wants_fighter_json(request)
            or len(territory) > 150
            or not territory.startswith(f"territory:{request.user.pk}:{gang.pk}:")
        ):
            raise Http404
        card["cardKey"] = territory
    elif data.get("source") == "model":
        from n26.core.views.permissions import model_card_key

        if intent != "dismiss":
            raise Http404
        card["cardKey"] = model_card_key(request, gang, slot.partition(":")[0])
    from_panel = intent == "restore" and data.get("panel") == "dismissed"
    result = choice_workflow.change(
        gang,
        request.user,
        slot,
        data,
        here=reverse("n26-choose", args=[gang.pk, slot]),
        back=back,
        territory=territory,
        dismissal=data.get("dismissal", "")
        if from_panel or (territory is not None and intent == "restore")
        else None,
    )
    if result.saved:
        if card or (wants_fighter_json(request) and data.get("source") == "sheet"):
            _choice_feedback(request, gang, result, inline=True)
            return JsonResponse(
                {
                    **card,
                    "requestKey": data["request_key"],
                    "notice": "This change was already saved."
                    if result.replayed
                    else result.message,
                }
            )
        _choice_feedback(request, gang, result)
        if wants_fighter_json(request):
            if from_panel:
                from n26.core.views.gang_settings import dismissed_panel

                return completed(
                    request,
                    requestKey=data.get("request_key", ""),
                    panel=dismissed_panel(request, _own_gang_or_404(request, pk)),
                )
            return completed(request, requestKey=data.get("request_key", ""))
    elif wants_fighter_json(request):
        errors = dict(result.form.errors)
        if result.terminal:
            return terminal_refusal(
                str(result.form.cleaned_data["request_key"]),
                errors,
                code="choice_unavailable",
                **card,
            )
        return JsonResponse({"errors": errors}, status=422)
    else:
        for errors in result.form.errors.values():
            for message in errors:
                messages.error(request, message)
    return redirect(back)


@_campaign_form_login
@require_POST
@never_cache
def dismiss_offer(request, pk, slot):
    """Dismiss one eligible choice through its rendered command identity."""
    return _dismissal(request, pk, slot, "dismiss")


@_campaign_form_login
@require_POST
@never_cache
def restore_offer(request, pk, slot):
    """Restore a choice, including vanished keys, through the shared command."""
    return _dismissal(request, pk, slot, "restore")


def _write_pick(op, request, gang, slot_key, found, offer, wanted, *, dropped=""):
    """Keep native callers on the current, locked computed-choice validation."""
    from n26.core.choice_workflow import write_pick

    gang.refresh_from_db(fields=["owner", "archived"])
    if gang.owner_id != request.user.pk or gang.archived:
        from n26.core.operations import Refusal

        raise Refusal("You can no longer change this gang's choices.")
    _, _, picked = write_pick(
        op,
        gang,
        request.user,
        slot_key,
        wanted,
        dropped=dropped,
        roll=request.POST.get("roll", ""),
    )
    return picked


def _record_pick(request, gang, offer, picked, dropped):
    """Record the submitted choice outcome without rewriting earlier analytics events."""
    from n26.analytics import EventVerb, N26Noun, record

    record(
        request,
        N26Noun.CHOICE,
        EventVerb.ARCHIVE if dropped or picked is None else EventVerb.CONFIRM,
        gang,
        offer=offer.label,
        picked="None" if picked is None else picked.name,
    )
