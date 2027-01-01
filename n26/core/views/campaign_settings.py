"""Campaign setup, settings and archive. Django owns the form and the write."""

from uuid import uuid4

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.analytics import EventVerb, N26Noun, record
from n26.core.campaigns import campaign_operation
from n26.core.confirm_page import archive_campaign_page, page_owner
from n26.core.forms import EditCampaignForm, FoundCampaignForm
from n26.core.models import Campaign, TableCommandReceipt
from n26.core.operations import Refusal
from n26.core.views import campaign_additions
from n26.core.views.campaign_commands import (
    CampaignConflict,
    check_owner,
    command_key,
    fingerprint,
    problem,
    with_alliance_losses,
)
from n26.core.views.campaign_table_pages import form_errors
from n26.core.views.permissions import (
    _campaign_form_json,
    _campaign_form_login,
    _own_campaign_or_404,
)
from n26.library.staged import sees_staged

CREATE = "campaign-create"
EDIT = "campaign-edit"
ARCHIVE = "campaign-archive"
TABS = (
    ("general", "General"),
    ("counters-and-labels", "Counters and labels"),
    ("asset-types", "Asset types"),
)


def _json(request):
    return (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )


def _values(campaign):
    return {
        "name": campaign.name,
        "budget": campaign.budget,
        "summary": campaign.summary,
        "status": campaign.status,
        "starting_from_pool": campaign.starting_from_pool,
    }


def _revision(campaign):
    # Editing a counter or a custom asset type leaves a General draft valid.
    return fingerprint(campaign.pk, _values(campaign))


def _archive_preview(campaign):
    memberships = list(
        campaign.memberships.filter(left__isnull=True)
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    last_event = (
        campaign.events.order_by("-created", "-pk").values_list("pk", flat=True).first()
    )
    revision = fingerprint(_revision(campaign), memberships, last_event)
    return len(memberships), with_alliance_losses(revision, memberships)


def _payload(request):
    return {
        "digest": fingerprint(
            [
                (k, request.POST.getlist(k))
                for k in sorted(request.POST)
                if k not in ("request_key", "csrfmiddlewaretoken")
            ]
        )
    }


def _check_retry(receipt, user, command, payload):
    if (
        receipt.actor_id != user.pk
        or receipt.command != command
        or receipt.payload != payload
    ):
        raise CampaignConflict(
            "This request has already been used. Review the current details before saving."
        )


def _remember(op, key, command, payload):
    if key:
        TableCommandReceipt.objects.create(
            actor=op.actor,
            campaign=op.campaign,
            command=command,
            request_key=key,
            payload=payload,
            result={"saved": True},
        )


def _invalid(request, form):
    # An identical delivery cannot pass field validation. The one exception
    # is a campaign type that could become selectable after this response.
    errors = form_errors(form)
    terminal = bool({"name", "budget", "summary", "status"} & errors.keys()) or (
        "campaign_type" in errors and not request.POST.get("campaign_type")
    )
    return JsonResponse(
        {
            "requestKey": str(command_key(request)),
            "errors": errors,
            "terminal": terminal,
        },
        status=422,
    )


def _done(request, key, campaign, action, *, replay):
    if action == ARCHIVE:
        href = reverse("n26-campaigns")
        notice = f"Archived {campaign.name}."
    else:
        href = reverse("n26-campaign", args=[campaign.pk])
        notice = (
            f"Set up {campaign.name}."
            if action == CREATE
            else f"Saved {campaign.name}."
        )
    if action == EDIT and _campaign_form_json(request):
        return JsonResponse(
            {
                "requestKey": str(key),
                "message": "Your earlier changes were saved. Here are the current settings."
                if replay
                else notice,
                "form": _general(request, campaign),
            }
        )
    if not replay:
        messages.success(request, notice)
    if _campaign_form_json(request):
        return JsonResponse({"requestKey": str(key), "nextUrl": href})
    return redirect(href)


def _campaign_form_props(request, form, *, action, cancel_href, submit_label):
    """Project the value and validation state of the bound Django form."""
    from django.middleware.csrf import get_token

    from n26.core.widgets import rich_text_field_props

    def field_props(name):
        field = form[name]
        return {
            "label": field.label,
            "description": field.help_text,
            "errors": list(field.errors),
        }

    def text_props(name):
        value = form[name].value()
        return {**field_props(name), "value": "" if value is None else str(value)}

    props = {
        "action": action,
        "requestKey": str(uuid4()),
        "viewer": str(request.user.pk),
        "revision": "",
        "cancelHref": cancel_href,
        "submitLabel": submit_label,
        "csrfToken": get_token(request),
        "errors": list(form.non_field_errors()),
        "name": text_props("name"),
        "budget": text_props("budget"),
        "summary": rich_text_field_props(form["summary"]),
    }
    if "campaign_type" in form.fields:
        props["campaignType"] = {
            **field_props("campaign_type"),
            "options": [
                {
                    "pk": option.pk,
                    "name": option.name,
                    "description": option.description,
                    "details": [*option.kinds, option.starts_with, *option.rules],
                    "checked": option.checked,
                }
                for option in form.campaign_type_choices()
            ],
        }
    if "status" in form.fields:
        props["status"] = {
            **text_props("status"),
            "options": list(form.fields["status"].choices),
        }
        props["startingFromPool"] = {
            **field_props("starting_from_pool"),
            "checked": bool(form["starting_from_pool"].value()),
        }
    return props


def _create(request, form):
    key = command_key(request)
    payload = _payload(request)
    with transaction.atomic():
        if key:
            # A new campaign has no row to lock. Serialise setup for this
            # arbitrator only, including creation of the private pack.
            get_user_model().objects.select_for_update(no_key=True).get(
                pk=request.user.pk
            )
            previous = (
                TableCommandReceipt.objects.filter(
                    actor=request.user, command=CREATE, request_key=key
                )
                .select_related("campaign")
                .first()
            )
            if previous:
                _check_retry(previous, request.user, CREATE, payload)
                if (
                    previous.campaign.archived
                    or previous.campaign.owner_id != request.user.pk
                ):
                    raise CampaignConflict(
                        "This campaign is no longer available. Return to Campaigns to check your list."
                    )
                return _done(request, key, previous.campaign, CREATE, replay=True)

        if not form.is_valid():
            return None
        campaign = Campaign(
            name=form.cleaned_data["name"],
            budget=form.cleaned_data["budget"],
            summary=form.cleaned_data["summary"],
            owner=request.user,
        )
        with campaign_operation(campaign, actor=request.user) as op:
            op.found(form.cleaned_data["campaign_type"])
            _remember(op, key, CREATE, payload)
    record(
        request, N26Noun.CAMPAIGN, EventVerb.CREATE, campaign, budget=campaign.budget
    )
    return _done(request, key, campaign, CREATE, replay=False)


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
@_campaign_form_login
def create_campaign(request):
    form = FoundCampaignForm(
        request.POST if request.method == "POST" else None,
        include_staged=sees_staged(request.user),
    )
    if request.method == "POST":
        try:
            response = _create(request, form)
        except Refusal as error:
            if _campaign_form_json(request):
                return problem(error)
            form.add_error(None, error.public_message)
        else:
            if response is not None:
                return response
            if _campaign_form_json(request):
                return _invalid(request, form)
    props = _campaign_form_props(
        request,
        form,
        action=reverse("n26-create-campaign"),
        cancel_href=reverse("n26-campaigns"),
        submit_label="Set up campaign",
    )
    props.update(
        {
            "tab": "new",
            "owner": page_owner(request.user),
            "listHref": reverse("n26-campaigns"),
        }
    )
    if _json(request):
        return JsonResponse(props)
    return render(
        request, "n26/create_campaign.html", {"form": form, "campaign_form": props}
    )


def _general(request, campaign, form=None):
    props = _campaign_form_props(
        request,
        form if form is not None else EditCampaignForm(initial=_values(campaign)),
        action=reverse("n26-edit-campaign", args=[campaign.pk]),
        cancel_href=reverse("n26-campaign", args=[campaign.pk]),
        submit_label="Save campaign",
    )
    props["revision"] = _revision(campaign)
    return props


def _save(op, values):
    op.rename(values["name"])
    op.set_budget(values["budget"])
    op.edit_summary(values["summary"])
    op.set_starting_from_pool(values["starting_from_pool"])
    if values["status"]:
        op.set_status(values["status"])


def _change(request, campaign, action, form=None):
    key = command_key(request)
    payload = _payload(request)
    with campaign_operation(campaign, actor=request.user) as op:
        if campaign.owner_id != request.user.pk:
            raise Http404
        if key:
            previous = TableCommandReceipt.objects.filter(
                campaign=campaign, request_key=key
            ).first()
            if previous:
                _check_retry(previous, request.user, action, payload)
                if action == EDIT and campaign.archived:
                    raise CampaignConflict(
                        "This campaign was archived. Return to Campaigns to check your list."
                    )
                return _done(request, key, campaign, action, replay=True)
        check_owner(op)
        if key or "revision" in request.POST:
            expected = (
                _archive_preview(campaign)[1]
                if action == ARCHIVE
                else _revision(campaign)
            )
            if request.POST.get("revision") != expected:
                if action == ARCHIVE:
                    raise CampaignConflict(
                        "The campaign has changed. Review it before archiving."
                    )
                message = "The settings changed before you saved."
                if _campaign_form_json(request):
                    from n26.core.templatetags.richtext import rich_text_nodes

                    return JsonResponse(
                        {
                            "code": "revision_conflict",
                            "requestKey": str(key),
                            "errors": {"__all__": [message]},
                            "current": _general(request, campaign),
                            "summary": rich_text_nodes(campaign.summary),
                        },
                        status=409,
                    )
                raise CampaignConflict(message)
        if action == ARCHIVE:
            op.archive()
        else:
            if form is None or not form.is_valid():
                return None
            _save(op, form.cleaned_data)
        _remember(op, key, action, payload)
    record(
        request,
        N26Noun.CAMPAIGN,
        EventVerb.ARCHIVE if action == ARCHIVE else EventVerb.UPDATE,
        campaign,
    )
    return _done(request, key, campaign, action, replay=False)


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
@_campaign_form_login
def edit_campaign(request, pk):
    campaign = _own_campaign_or_404(
        request, pk, with_owner_badge=request.method == "GET" and not _json(request)
    )
    edit_url = reverse("n26-edit-campaign", args=[campaign.pk])
    tab = request.GET.get("tab")
    if tab not in {"asset-types", "counters-and-labels"} or request.method == "POST":
        tab = "general"

    form = None
    additions = {}
    types = None
    if tab == "general":
        if request.method == "POST":
            form = EditCampaignForm(request.POST)
            try:
                response = _change(request, campaign, EDIT, form)
            except Refusal as error:
                if _campaign_form_json(request):
                    return problem(error)
                form.add_error(None, error.public_message)
            else:
                if response is not None:
                    return response
                if _campaign_form_json(request):
                    return _invalid(request, form)
            from n26.core.render import load_owner_badges

            load_owner_badges(campaign.owner)
        else:
            form = EditCampaignForm(initial=_values(campaign))
        panel = _general(request, campaign, form)
        if request.method == "POST" and "revision" in request.POST:
            panel["revision"] = request.POST["revision"]
    elif tab == "asset-types":
        from n26.core.views.asset_types import type_settings

        types = type_settings(campaign)
        panel = types
    else:
        additions = campaign_additions.definitions(request, campaign)
        panel = additions["settings"]
    if _json(request):
        return JsonResponse(panel)
    tabs = [
        {
            "id": name,
            "label": label,
            "href": edit_url if name == "general" else f"{edit_url}?tab={name}",
            "current": tab == name,
        }
        for name, label in TABS
    ]
    from n26.core.navigation import campaign_switcher, switcher_props

    props = {
        "tab": tab,
        "tabs": tabs,
        "editorScripts": [
            static("n26/richtext.js"),
            static("tinymce/tinymce.min.js"),
        ],
        "viewer": str(request.user.pk),
        "switcher": switcher_props(campaign_switcher(request, campaign), hotkey="f"),
        "owner": page_owner(campaign.owner),
        "listHref": reverse("n26-campaigns"),
        "campaign": {
            "name": campaign.name,
            "href": reverse("n26-campaign", args=[campaign.pk]),
        },
        **(panel if tab == "general" else {"panel": panel}),
    }
    return render(
        request,
        "n26/edit_campaign.html",
        {
            "campaign": campaign,
            "campaign_form": props,
            "tab": tab,
            "form": form,
            "edit_tabs": tabs,
            "asset_types": types,
            **additions,
        },
    )


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
@_campaign_form_login
def archive_campaign(request, pk):
    if request.method == "POST":
        # An exact retry still needs the owner's archived row.
        try:
            campaign = get_object_or_404(Campaign, owner=request.user, pk=pk)
        except ValidationError:
            raise Http404 from None
        try:
            return _change(request, campaign, ARCHIVE)
        except Refusal as error:
            if _campaign_form_json(request):
                return problem(error)
            messages.error(request, error.public_message)
            return redirect("n26-archive-campaign", pk=campaign.pk)

    campaign = _own_campaign_or_404(
        request, pk, with_owner_badge=request.method == "GET"
    )
    count, revision = _archive_preview(campaign)
    page = archive_campaign_page(request, campaign)
    page["command"] = {
        "viewer": str(request.user.pk),
        "requestKey": str(uuid4()),
        "revision": revision,
    }
    if count:
        page["lead"] = (
            "One gang will leave the campaign."
            if count == 1
            else f"{count} gangs will leave the campaign."
        )
    if _json(request):
        return JsonResponse(page)
    return render(
        request,
        "n26/confirm_action.html",
        {
            "page": page,
            "head_title": f"Archive {campaign.name}",
            "nav_here": "campaigns",
            "campaign": campaign,
        },
    )
