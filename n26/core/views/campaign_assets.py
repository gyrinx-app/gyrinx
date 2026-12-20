"""Read one campaign holding and its recorded ownership and battles."""

import json
from dataclasses import replace
from hashlib import sha256
from uuid import UUID, uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.messages.storage.base import BaseStorage
from django.core import signing
from django.core.paginator import Paginator
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.template.defaultfilters import date as format_date
from django.urls import reverse
from django.utils.timezone import localtime
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from django.views.decorators.vary import vary_on_headers

from n26.core.campaign_table import table_view_href
from n26.core.history import asset_ownership_history
from n26.core.income import (
    boon_option_adjustments,
    holding_income_sources,
    unclaimed_income_source,
)
from n26.core.model_card_display import choice_control
from n26.core.models import Battle
from n26.core.render import (
    CampaignAssetAction,
    CampaignAssetBattle,
    CampaignAssetDetails,
)
from n26.core.views.campaigns import _campaign_asset_or_404, _holding_owner
from n26.core.views.gangs import _pages
from n26.core.views.permissions import (
    _any_campaign_or_404,
    _campaign_form_login,
    _own_campaign_or_404,
)


def _edit_context(request, pk, asset_pk):
    from n26.core.views.campaigns import _asset_back

    campaign = _own_campaign_or_404(request, pk)
    holding = _campaign_asset_or_404(campaign, asset_pk)
    query = "?" + request.GET.urlencode() if request.GET else ""
    return {
        "campaign": campaign,
        "holding": holding,
        "detail_href": table_view_href(
            request, reverse("n26-campaign-asset", args=[campaign.pk, holding.pk])
        ),
        "back": _asset_back(request, campaign, holding),
        "action": reverse("n26-campaign-asset-edit", args=[campaign.pk, holding.pk])
        + query,
        "command_href": reverse(
            "n26-campaign-asset-edit-command", args=[campaign.pk, holding.pk]
        )
        + query,
    }


def _edit_feedback(request, result):
    payload = json.dumps(result.form.cleaned_data, sort_keys=True)
    tag = "holding-" + sha256(payload.encode()).hexdigest()
    storage = messages.get_messages(request)
    assert isinstance(storage, BaseStorage)
    queued = any(tag in (message.extra_tags or "").split() for message in storage)
    storage.used = False
    if not queued:
        message = result.message
        if not result.applied and message != "Nothing changed.":
            message = "These asset details were already saved."
        messages.success(request, message, extra_tags=tag)


def _edit_props(request, context, form, result=None):
    from n26.library.income import income_of

    holding = context["holding"]
    campaign = context["campaign"]
    return {
        "heading": f"Edit {holding}",
        "kind": "edit",
        "holdingName": str(holding),
        "campaignName": campaign.name,
        "campaignHref": table_view_href(
            request, reverse("n26-campaign", args=[campaign.pk])
        ),
        "campaignsHref": reverse("n26-campaigns"),
        "detailHref": context["detail_href"],
        "back": context["back"],
        "action": context["action"],
        "commandHref": context["command_href"],
        "csrfToken": get_token(request),
        "recoveryKey": f"holding:{request.user.pk}:{holding.pk}",
        "catalogueName": str(holding.asset),
        "catalogueIncome": income_of(holding.asset),
        "values": {
            name: "" if form[name].value() is None else str(form[name].value())
            for name in ("name", "income", "snapshot")
        },
        "fields": {
            name: {
                "label": form.fields[name].label,
                "help": form.fields[name].help_text,
            }
            for name in ("name", "income")
        },
        "errors": dict(form.errors),
        "conflict": result.current if result and result.conflict else None,
    }


@login_required
@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
def edit_asset(request, pk, asset_pk):
    from n26.core import asset_edit

    context = _edit_context(request, pk, asset_pk)
    campaign, holding = context["campaign"], context["holding"]
    result = None
    if request.method == "POST":
        result = asset_edit.change(campaign, holding, request.user, request.POST)
        form = result.form
        if result.saved:
            _edit_feedback(request, result)
            return redirect(context["detail_href"])
    else:
        form = asset_edit.initial_form(holding, request.user)
    context.update(form=form, edit_props=_edit_props(request, context, form, result))
    if (
        request.method == "GET"
        and request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    ):
        return JsonResponse(context["edit_props"])
    return render(request, "n26/edit_asset.html", context)


@require_POST
def edit_asset_command(request, pk, asset_pk):
    from n26.core import asset_edit

    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in again to save this change."}, status=401)
    context = _edit_context(request, pk, asset_pk)
    result = asset_edit.change(
        context["campaign"], context["holding"], request.user, request.POST
    )
    if result.saved:
        if request.GET.get("dialog") == "1":
            from n26.core.views.campaign_asset_rolls import campaign_changes

            response = {"message": result.message}
            if request.GET.get("from") == "detail":
                response["detail"] = _asset_context(
                    request, pk, asset_pk, back=context["detail_href"]
                )["asset_page"]
            else:
                response["changes"] = campaign_changes(request, context["campaign"])
            return JsonResponse(response)
        _edit_feedback(request, result)
        return JsonResponse({"nextUrl": context["detail_href"]})
    return JsonResponse(
        {
            "errors": dict(result.form.errors),
            "code": "revision_conflict" if result.conflict else "invalid",
            "current": result.current,
        },
        status=409 if result.conflict else 422,
    )


@login_required
@require_GET
@never_cache
@vary_on_headers("Accept")
def asset_detail(request, pk, asset_pk):
    if request.headers.get("Accept") == "application/json":
        if request.GET.get("holding_summary") == "1":
            _own_campaign_or_404(request, pk)
            return JsonResponse(_asset_context(request, pk, asset_pk)["asset_page"])
        campaign = _any_campaign_or_404(request, pk)
        holding = _campaign_asset_or_404(campaign, asset_pk)
        if not _holding_owner(holding, request.user):
            raise Http404
        return JsonResponse(
            _territory_read(_territory_facts(request, campaign, holding))
        )
    return render(
        request, "n26/campaign_asset.html", _asset_context(request, pk, asset_pk)
    )


def _asset_detail_update(request, pk, asset_pk):
    from n26.core.views.htmx import with_toasts

    context = _asset_context(
        request,
        pk,
        asset_pk,
        back=table_view_href(
            request, reverse("n26-campaign-asset", args=[pk, asset_pk])
        ),
    )
    context["redrawn"] = True
    response = with_toasts(
        request, render(request, "n26/includes/campaign_asset_update.html", context)
    )
    response["HX-Replace-Url"] = table_view_href(
        request, reverse("n26-campaign-asset", args=[pk, asset_pk])
    )
    return response


def _row_choices(row):
    return [
        {
            **choice_control(part.value),
            "chosen": part.value.chosen or "",
            "dismissed": part.value.dismissed,
        }
        for part in row.parts
    ]


def _boon_rows(boons):
    rows = []
    for boon in boons:
        effects = [
            {"name": effect.name, "text": effect.text} for effect in boon.effects
        ]
        detail_rows = list(boon.detail_rows)
        show_label = len(boon.choices) > 1
        if not detail_rows:
            rows.append(
                {"name": boon.name, "label": "", "choices": [], "effects": effects}
            )
            continue
        for index, row in enumerate(detail_rows):
            rows.append(
                {
                    "name": boon.name,
                    "label": row.label if show_label else "",
                    "choices": _row_choices(row),
                    "effects": effects if index == 0 else [],
                }
            )
    return rows


def _detail_props(details):
    return {
        "kind": details.kind,
        "catalogue": details.library_name,
        "holder": details.holder,
        "holderHref": details.holder_href,
        "created": format_date(localtime(details.created), "j M Y, H:i"),
        "income": details.income_explanation,
    }


def _territory_read(context):
    """Return the same choices and income for initial, saved and refreshed views."""
    return {
        "details": _detail_props(context["details"]),
        "editor": context["boon_editor"],
        "boons": [] if context["boon_editor"] else _boon_rows(context["boons"]),
        "choiceContext": context["choice_context"],
    }


def _asset_page(request, campaign, context):
    details = context["details"]
    pages = context["pages"]
    pagination = None
    if pages:
        pagination = {
            "previous": pages["previous"],
            "next": pages["next"],
            "numbers": pages["numbers"],
            "label": (
                f"Page {pages['number']} of {pages['of']} · {context['total']} changes"
            ),
        }
    return {
        "title": details.name,
        "breadcrumbs": [
            {"label": "Campaigns", "href": reverse("n26-campaigns")},
            {"label": campaign.name, "href": context["campaign_href"]},
            {"label": details.name},
        ],
        "actions": [
            {
                "label": action.label,
                "href": action.href,
                "variant": action.variant,
                "dialog": True,
            }
            for action in context["actions"]
        ],
        **_territory_read(context),
        "battles": [
            {
                "title": battle.title,
                "href": battle.href,
                "date": format_date(battle.date, "j M Y"),
                "gangs": battle.gangs,
                "outcome": battle.outcome,
                "transferredTo": battle.transferred_to,
            }
            for battle in context["battles"]
        ],
        "history": [
            {
                "datetime": format_date(localtime(act.when), "c"),
                "when": format_date(localtime(act.when), "j M Y, H:i"),
                "text": "".join(span.text for span in act.spans),
            }
            for act in context["history"]
        ],
        "pages": pagination,
        "csrfToken": get_token(request),
    }


def _asset_context(request, pk, asset_pk, *, back=None):
    campaign = _any_campaign_or_404(request, pk)
    holding = _campaign_asset_or_404(campaign, asset_pk)
    held = holding.held
    arbitrating = campaign.owner_id == request.user.pk
    may_release = held and (arbitrating or _holding_owner(holding, request.user))
    actions = []

    def action(label, route, danger=False):
        href = table_view_href(request, reverse(route, args=[campaign.pk, holding.pk]))
        href += ("&" if "?" in href else "?") + "from=detail"
        attrs = {} if danger else {"hx-get": href, "hx-swap": "none"}
        actions.append(
            CampaignAssetAction(
                label=label,
                href=href,
                attrs=attrs,
                variant="danger" if danger else "default",
            )
        )

    if arbitrating:
        edit_href = table_view_href(
            request,
            reverse("n26-campaign-asset-edit", args=[campaign.pk, holding.pk]),
        )
        actions.append(
            CampaignAssetAction(
                label="Edit",
                href=edit_href + ("&" if "?" in edit_href else "?") + "from=detail",
                variant="default",
            )
        )
    if may_release:
        action(
            "Transfer" if arbitrating else "Hand over", "n26-campaign-asset-transfer"
        )
        action("Unassign", "n26-campaign-asset-unassign")
    elif not held and arbitrating:
        action("Assign", "n26-campaign-asset-assign")
        action("Remove", "n26-campaign-asset-remove", danger=True)

    battles = []
    for battle in (
        holding.staked_in.filter(archived=False)
        .select_related("stake_awarded_to")
        .prefetch_related("gangs", "winners")
    ):
        if battle.result == Battle.Result.NOT_RECORDED:
            outcome = "Result not recorded"
        elif battle.result == Battle.Result.DRAW:
            outcome = "Draw"
        else:
            outcome = "Winners: " + ", ".join(
                gang.name for gang in battle.winners.all()
            )
        battles.append(
            CampaignAssetBattle(
                title=battle.title,
                date=battle.date,
                href=reverse("n26-battle", args=[campaign.pk, battle.pk]),
                gangs=", ".join(gang.name for gang in battle.gangs.all()),
                outcome=outcome,
                transferred_to=battle.stake_awarded_to.name
                if battle.stake_transfer_mark and battle.stake_awarded_to_id
                else "",
            )
        )
    history = list(reversed(asset_ownership_history(holding)))
    page = Paginator(history, 50).get_page(request.GET.get("page"))
    context = {
        "campaign": campaign,
        "campaign_href": table_view_href(
            request, reverse("n26-campaign", args=[campaign.pk])
        )
        + "#assets",
        **_territory_facts(request, campaign, holding, back=back),
        "actions": actions,
        "battles": battles,
        "history": page.object_list,
        "pages": _pages(request, page) if page.paginator.num_pages > 1 else None,
        "total": page.paginator.count,
    }
    context["asset_page"] = _asset_page(request, campaign, context)
    return context


def _territory_href(request, path):
    """Keep the position in the ownership history alongside the table preferences."""
    from n26.core.owned import with_query

    url = table_view_href(request, path)
    if page := request.GET.get("page"):
        return with_query(url, page=page)
    return url


def _territory_facts(request, campaign, holding, *, back=None):
    held = holding.held
    choices = []
    boons = []
    income_modifiers = None
    boon_editor = None
    static_boons = []
    choice_context = None
    if held:
        from n26.core.card import build_gang_card, build_modifier_index, carriers
        from n26.core.effects import compute_gang
        from n26.core.models import DismissedOffer
        from n26.core.render import (
            hide_dismissed_choices,
            holding_boons,
            holding_choices,
        )
        from n26.core.views.choose import link_slots

        gang = holding.holder.gang
        card = build_gang_card(gang)
        index = build_modifier_index(carriers(card))
        computed = compute_gang(card, index)
        income_source = holding_income_sources(computed).get(
            (holding.pk, holding.ownership_revision)
        )
        income = income_source.value if income_source is not None else 0
        offered = holding_choices(computed, holding)
        owning = _holding_owner(holding, request.user)
        dismissals = dict(
            DismissedOffer.objects.filter(gang=gang).values_list("slot_key", "pk")
        )
        hide_dismissed_choices(frozenset(dismissals), offered.questions, reveal=owning)
        if owning:
            from n26.core.choice_workflow import territory_key
            from n26.core.owned import with_query

            detail_url = back or request.get_full_path()
            link_slots(gang, offered, back=detail_url)
            scope = f"{request.user.pk}:{gang.pk}"
            choice_context = {
                "scope": scope,
                "key": territory_key(request.user, gang, holding),
                "gangHref": reverse("n26-gang", args=[gang.pk]),
                "detailUrl": detail_url,
                # An earlier save can need confirmation after its final offer
                # disappears. Keep recovery independent of the visible groups.
                "saveUrl": _territory_href(
                    request,
                    reverse("n26-campaign-asset-boons", args=[campaign.pk, holding.pk]),
                ),
                "recoveryKey": _boon_key(request.user, holding),
                "signInHref": with_query(reverse("account_login"), next=detail_url),
                "csrfToken": get_token(request),
                "dismissals": {
                    line.key: str(dismissals[line.key])
                    for line in offered.questions
                    if line.restore_href
                },
            }
        choices = offered.questions
        boon = holding_boons(computed, holding, choices)
        if boon is not None and (boon.effects or boon.choices):
            boons = [boon]
            if choice_context is not None:
                groups = _boon_groups(computed, choices, request.user)
                if groups:
                    boon_option_adjustments(computed, holding, groups)
                    snapshot = _boon_snapshot(holding, groups)
                    boon_editor = {
                        "groups": [group["props"] for group in groups],
                        "showLabels": len(choices) > 1,
                        "effects": [
                            dict(name=effect.name, text=effect.text)
                            for effect in boon.effects
                            if not effect.is_income
                        ],
                        "saveUrl": choice_context["saveUrl"],
                        "csrfToken": choice_context["csrfToken"],
                        "requestKey": str(uuid4()),
                        "recoveryKey": choice_context["recoveryKey"],
                        "revision": sha256(
                            json.dumps(snapshot, sort_keys=True).encode()
                        ).hexdigest(),
                        "snapshot": signing.dumps(
                            snapshot, salt="territory-boon-choices"
                        ),
                    }
                    inline_keys = {group["props"]["key"] for group in groups}
                    remaining = tuple(
                        choice for choice in choices if choice.key not in inline_keys
                    )
                    if remaining:
                        static_boons = [replace(boon, choices=remaining, effects=())]
    else:
        income_modifiers = list(
            holding.asset.modifiers.select_related(
                "contributes_to_counter__counter", "targets_gang"
            ).prefetch_related("targets_gang__has_gang_pickable__pickables")
        )
    if not held:
        income_source = unclaimed_income_source(holding, income_modifiers)
        income = income_source.value
    details = CampaignAssetDetails(
        name=str(holding),
        library_name=holding.asset.name if holding.name else "",
        kind=holding.asset.asset_type.label_singular,
        created=holding.created,
        income=income,
        income_source=income_source,
        holder=holding.holder.gang.name if held else "",
        holder_href=reverse("n26-gang", args=[holding.holder.gang_id]) if held else "",
    )
    if boon_editor:
        boon_editor.update(
            detailUrl=back or request.get_full_path(),
            details=_detail_props(details),
            otherChoices=[
                {
                    "label": row.label,
                    "choices": _row_choices(row),
                }
                for extra in static_boons
                for row in extra.detail_rows
            ],
        )
    return {
        "details": details,
        "boon_editor": boon_editor,
        "choice_context": choice_context,
        "static_boons": static_boons,
        "choices": choices,
        "boons": boons,
    }


def _boon_groups(computed, choices, viewer):
    """The territory's single-choice offers, from the already-loaded card."""
    from n26.core.render import (
        GANG_SLOT_HOST,
        build_choice_offers,
        option_key,
        slot_key,
    )
    from n26.core.views.choose import _Found
    from n26.library.staged import sees_staged

    by_key = {
        slot_key(slot, GANG_SLOT_HOST): slot
        for slot in computed.choices
        if not slot.is_history_only
    }
    inline = [
        (line, by_key[line.key])
        for line in choices
        if not line.dismissed
        and line.key
        and line.key in by_key
        and by_key[line.key].slot is not None
        and by_key[line.key].max_picks == 1
        and not by_key[line.key].slot.picklist.dice
        and not by_key[line.key].slot.follows_status
    ]
    offers = build_choice_offers(
        [slot for _, slot in inline], computed, include_staged=sees_staged(viewer)
    )
    groups = []
    for (line, slot), offer in zip(inline, offers, strict=True):
        options = [option for group in offer.groups for option in group.options]
        if not options:
            continue
        current = next((option.key for option in options if option.is_current), "")
        if not current and slot.picks:
            current = option_key(slot.picks[0].assignable)
        props = {
            "key": line.key,
            "label": offer.label,
            "selected": current,
            "options": [
                dict(
                    value=option.key,
                    label=option.name,
                    description=" · ".join(
                        filter(None, [option.summary, option.remark])
                    ),
                    disabled=False,
                )
                for option in options
            ],
        }
        if current and current not in {option.key for option in options}:
            props["options"].insert(
                0,
                dict(
                    value=current,
                    label=line.chosen,
                    description="Current choice",
                    disabled=False,
                ),
            )
        groups.append(
            {
                "props": props,
                "found": _Found(
                    slot=slot,
                    computed=computed,
                    anchor=slot.holding or slot.anchor.assignment,
                ),
                "offer": offer,
                "assignments": [
                    str(pick.assignment.pk)
                    for pick in slot.picks
                    if pick.assignment is not None
                ],
            }
        )
    return groups


def _boon_snapshot(holding, groups):
    return {
        "holding": str(holding.pk),
        "revision": holding.ownership_revision,
        "holder": str(holding.holder_id),
        "groups": [
            dict(
                key=group["props"]["key"],
                selected=group["props"]["selected"],
                options=[option["value"] for option in group["props"]["options"]],
                assignments=group["assignments"],
            )
            for group in groups
        ],
    }


def _boon_key(user, holding):
    return f"territory-boons:{user.pk}:{holding.pk}:{holding.ownership_revision}"


def _boon_changes(request, gang, holding):
    """Validate every requested option against one locked version before writing."""
    from n26.core.card import build_gang_card, build_modifier_index, carriers
    from n26.core.effects import compute_gang
    from n26.core.models import DismissedOffer
    from n26.core.operations import Refusal
    from n26.core.render import hide_dismissed_choices, holding_choices

    card = build_gang_card(gang)
    computed = compute_gang(card, build_modifier_index(carriers(card)))
    choices = holding_choices(computed, holding).questions
    hide_dismissed_choices(DismissedOffer.keys_for(gang), choices, reveal=True)
    groups = _boon_groups(computed, choices, request.user)
    try:
        snapshot = signing.loads(
            request.POST.get("snapshot", ""),
            salt="territory-boon-choices",
            max_age=1800,
        )
    except signing.BadSignature:
        snapshot = None
    if snapshot != _boon_snapshot(holding, groups):
        raise Refusal(
            "The boon choices changed. Load the latest choices before saving."
        )
    fields = {"choice_" + group["props"]["key"]: group for group in groups}
    errors = {}
    if any(key.startswith("choice_") and key not in fields for key in request.POST):
        errors["__all__"] = ["Reopen this territory to see the available choices."]
    changes = []
    for field, group in fields.items():
        values = request.POST.getlist(field)
        if not values:
            continue
        wanted = values[0]
        if len(values) != 1:
            errors[field] = ["Select one option."]
        elif wanted == group["props"]["selected"]:
            continue
        elif wanted not in {
            option.key for part in group["offer"].groups for option in part.options
        }:
            errors[field] = ["Choose one of the available options."]
        else:
            changes.append((group, wanted))
    return changes, errors


def _save_boons(request, op, gang, holding):
    """Keep legacy snapshot-only posts working while new forms identify retries."""
    from n26.core.models import ModelChoiceReceipt
    from n26.core.operations import Refusal
    from n26.core.views.choose import NotOnTheList, _write_pick

    data = request.POST
    key = None
    payload = {}
    result = {"format": "territory-boons-v1", "outcome": "saved"}
    receipt = {}
    if "request_key" in data or "recovery_key" in data:
        if data.get("roll") or any(
            len(data.getlist(field)) != 1
            for field in ("request_key", "recovery_key", "snapshot")
        ):
            raise Refusal("Reopen this territory before saving.")
        if data.get("recovery_key") != _boon_key(request.user, holding):
            raise Http404
        try:
            key = UUID(data.get("request_key", ""))
        except ValueError:
            raise Refusal("Reopen this territory before saving.") from None
        # Include the original quote, even on a no-op. A retry after expiry
        # can recall a receipt but cannot authorise a different change.
        payload = {
            "format": result["format"],
            "scope": data["recovery_key"],
            "snapshot": sha256(data.get("snapshot", "").encode()).hexdigest(),
            "choices": {
                field: data.getlist(field)
                for field in data
                if field.startswith("choice_")
            },
        }
        receipt = {"requestKey": str(key), "recoveryKey": data["recovery_key"]}
        prior = ModelChoiceReceipt.objects.filter(gang=gang, request_key=key).first()
        if prior:
            if (
                prior.actor_id != request.user.pk
                or prior.payload != payload
                or prior.result != result
            ):
                raise Refusal(
                    "This save was already used for different choices. Review the current boons."
                )
            return [], {**receipt, "replayed": True}, {}

    changes, errors = _boon_changes(request, gang, holding)
    if errors:
        if key is None:
            raise NotOnTheList
        return [], receipt, errors
    written = []
    for group, wanted in changes:
        try:
            picked = _write_pick(
                op,
                request,
                gang,
                group["props"]["key"],
                group["found"],
                group["offer"],
                wanted,
            )
        except Http404, NotOnTheList:
            raise Refusal(
                "The boon choices changed. Load the latest choices before saving."
            ) from None
        written.append((group["offer"], picked))
    if key is not None:
        op.record_model_choice_receipt(key, payload, result)
        receipt["replayed"] = False
    return written, receipt, {}


@_campaign_form_login
@require_POST
def save_asset_boons(request, pk, asset_pk):
    """Save changed territory choices together under campaign and gang locks."""
    from n26.core.campaigns import campaign_operation
    from n26.core.operations import Refusal, operation
    from n26.core.views.choose import NotOnTheList, _record_pick

    campaign = _any_campaign_or_404(request, pk)
    try:
        with campaign_operation(campaign, actor=request.user):
            holding = _campaign_asset_or_404(campaign, asset_pk)
            if not _holding_owner(holding, request.user):
                raise Http404
            gang = holding.holder.gang
            with operation(gang, actor=request.user) as op:
                gang.refresh_from_db(fields=["owner", "archived"])
                if gang.owner_id != request.user.pk or gang.archived:
                    raise Http404
                written, receipt, errors = _save_boons(request, op, gang, holding)
                if errors:
                    return JsonResponse({**receipt, "errors": errors}, status=422)
            detail_url = _territory_href(
                request, reverse("n26-campaign-asset", args=[pk, asset_pk])
            )
            facts = _territory_facts(request, campaign, holding, back=detail_url)
    except NotOnTheList:
        return JsonResponse(
            {"error": "That boon is not one of the available options."}, status=400
        )
    except Refusal as error:
        if "request_key" not in request.POST:
            return JsonResponse({"error": error.public_message}, status=409)
        return JsonResponse(
            {
                "error": error.public_message,
                "code": "revision_conflict",
                "requestKey": request.POST.get("request_key", ""),
                "recoveryKey": request.POST.get("recovery_key", ""),
            },
            status=409,
        )
    for offer, picked in written:
        _record_pick(request, gang, offer, picked, "")
    return JsonResponse(
        {
            **_territory_read(facts),
            **receipt,
            "message": "These boons were already saved."
            if receipt.get("replayed")
            else "Boons saved.",
            "redirectUrl": detail_url + "#n26-territory-boons",
        }
    )
