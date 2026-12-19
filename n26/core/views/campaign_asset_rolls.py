"""Campaign-held and gang-held table rolls share validation, receipts and results."""

from collections import defaultdict
from urllib.parse import urlencode
from uuid import UUID, uuid4

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.campaign_table import (
    asset_table_props,
    gang_table_props,
)
from n26.core.campaigns import (
    campaign_operation,
    starting_asset_types_received,
    tables_held_by,
    tables_in_play,
    unclaimed_roll_holdings,
)
from n26.core.forms import PoolRollForm, RollAssetForm
from n26.core.models import TableCommandReceipt
from n26.core.operations import Refusal
from n26.core.owned import with_query
from n26.core.views.campaign_commands import check_owner, fingerprint
from n26.core.views.campaign_table_pages import first_message, form_errors, posted_key
from n26.core.views.permissions import _campaign_form_json, _own_campaign_or_404
from n26.library.models import AssetTable, AssetTableEntry, Dice
from n26.library.staged import sees_staged
from n26.library.territory_table import TERRITORY

CHECK_ROLL = "The table or available results have changed. Review them before rolling."
UNAVAILABLE = "This roll is no longer available. Check the campaign before continuing."
BAD_KEY = "Reload the campaign before rolling again."


def _table_choices(campaign, tables, *, actor, membership_id, allocating):
    """Resolve at most 36 faces per die using the same bands as the eventual roll."""
    by_table = defaultdict(list)
    entries = AssetTableEntry.objects.filter(table_id__in=[t.table_id for t in tables])
    if not sees_staged(actor):
        entries = entries.live().filter(asset__staged=False)
    entries = list(entries.select_related("table", "asset__asset_type"))
    for entry in entries:
        by_table[str(entry.table_id)].append(entry)
    pool = defaultdict(list)
    if allocating:
        for holding in unclaimed_roll_holdings(campaign, entries):
            pool[holding.asset_id].append(holding)
    options = []
    for table in tables:
        bands = by_table[table.table_id]
        names = {}
        available = {}
        for face in Dice.rolls(table.dice):
            hit = bands[0].table.landing(face, bands) if bands else None
            if hit is None:
                names[str(face)] = None
                continue
            copies = pool.get(hit.asset_id, [])
            if allocating:
                # An edited or reassigned copy can change what a gang receives
                # without changing the total shown for this table.
                available[str(hit.asset_id)] = [
                    (
                        item.pk,
                        item.ownership_revision,
                        item.name,
                        item.income_override_id,
                    )
                    for item in copies
                ]
            names[str(face)] = {
                "name": str(copies[0]) if copies else hit.label,
                "available": not allocating or bool(copies),
            }
        option = {
            "value": table.table_id,
            "label": table.name,
            "die": table.die,
            "lowest": table.lowest,
            "highest": table.highest,
            "faces": names,
            "revision": fingerprint(
                campaign.pk,
                membership_id,
                table.table_id,
                table.name,
                table.dice,
                allocating,
                sorted(available.items()),
                [(e.pk, e.asset_id, e.label, e.roll_low, e.roll_high) for e in bands],
            ),
        }
        if allocating:
            option["availableCount"] = sum(len(copies) for copies in available.values())
        options.append(option)
    return options


def _target(campaign, gang_id):
    if gang_id:
        if not gang_id.isascii() or not gang_id.isalnum() or len(gang_id) > 36:
            return ""
        return reverse("n26-campaign-roll-starting", args=[campaign.pk, gang_id])
    return reverse("n26-campaign-roll-asset", args=[campaign.pk])


def _link(here, asset_type, gang_id=""):
    query = (
        {"starting": gang_id, "type": asset_type} if gang_id else {"roll": asset_type}
    )
    return here + "?" + urlencode(query)


def _result_page(campaign, sheet, key, result):
    """Result links only offer actions the arbitrator can take on the current sheet."""
    here = reverse("n26-campaign", args=[campaign.pk])
    asked = result["assetType"]
    following = next(
        (
            {"label": line.name, "href": roll.href}
            for line in sheet.gangs
            for roll in line.starting_rolls
            if roll.asset_type_id == asked
            and roll.href
            and line.gang_id != result["gangId"]
        ),
        None,
    )
    again = next((t.roll_href for t in sheet.assets if t.asset_type_id == asked), "")
    if again and not result["gangId"]:
        again = with_query(
            again,
            table=result["tableId"],
            count=len(result["draws"]),
            avoid_duplicates="1" if result["avoidDuplicates"] else "0",
        )
    return {
        **result,
        "href": with_query(sheet.table_href or here, asset_roll=str(key)),
        "nextGang": following,
        "again": "" if result["gangId"] else again,
    }


def _read_result(campaign, sheet, actor, value):
    try:
        key = UUID(value)
    except ValueError:
        return None
    receipt = TableCommandReceipt.objects.filter(
        campaign=campaign,
        actor=actor,
        request_key=key,
        command__in=["pool-roll", "starting-roll"],
    ).first()
    if receipt is None or not receipt.result.get("draws"):
        return None
    return _result_page(campaign, sheet, key, receipt.result)


def _field(bound):
    value = bound.value()
    return {
        "label": bound.label,
        "helpText": bound.help_text,
        "value": "" if value is None else str(value),
        "errors": list(bound.errors),
    }


def dialog_context(
    request, campaign, sheet, *, form=None, redrawn=False, asked=None, gang_id=None
):
    """Prepare both the initial React owner and a plain form at the same URL."""
    from n26.core.views.campaigns import _rolling, _starting

    if asked is None:
        asked = request.GET.get("roll") or (
            request.GET.get("type", "") if request.GET.get("starting") else ""
        )
    if gang_id is None:
        gang_id = "" if request.GET.get("roll") else request.GET.get("starting", "")
    here = reverse("n26-campaign", args=[campaign.pk])
    cancel = sheet.table_href or here
    requested = request.GET.get("asset_roll")
    result = (
        _read_result(campaign, sheet, request.user, requested)
        if requested and not asked
        else None
    )
    rolling = _rolling(campaign, sheet, asked) if asked and not gang_id else None
    starting = _starting(sheet, gang_id, asked) if gang_id and asked else None
    question = rolling or starting
    page = None
    if question:
        tables = question["tables"]
        if form is None:
            form_class = PoolRollForm if rolling else RollAssetForm
            initial = {}
            if rolling:
                # Roll again keeps the setup but clears the face and issues
                # a new key. Only display choices still offered by this page.
                count = request.GET.get("count", "")
                initial = {
                    "table": request.GET.get("table", ""),
                    "count": int(count)
                    if len(count) <= 3 and count.isdecimal() and 1 <= int(count) <= 100
                    else question["default_count"],
                    "avoid_duplicates": request.GET.get("avoid_duplicates") == "1",
                }
            form = form_class(
                initial=initial,
                tables=AssetTable.objects.filter(pk__in=[t.table_id for t in tables]),
            )
        if rolling:
            form.fields["count"].help_text = question["count_help"]
        form.fields[
            "avoid_duplicates"
        ].label = f"Avoid duplicate {question.get('plural', question['label'])}"
        chosen = str(form["table"].value() or "")
        if chosen not in {table.table_id for table in tables}:
            chosen = tables[0].table_id
        question["choices"] = [(table, table.table_id == chosen) for table in tables]
        membership_id = None
        if gang_id:
            membership_id = (
                campaign.memberships.filter(gang_id=gang_id, left=None)
                .values_list("pk", flat=True)
                .first()
            )
        allocating = question.get("allocating", False)
        options = _table_choices(
            campaign,
            tables,
            actor=request.user,
            membership_id=membership_id,
            allocating=allocating,
        )
        page = {
            "kind": question["kind"],
            "title": question["title"],
            "lead": question["lead"],
            "action": question["action"],
            "assetType": asked,
            "gangId": gang_id,
            "href": _link(here, asked, gang_id),
            "table": chosen,
            "tables": options,
            "tableErrors": list(form["table"].errors),
            "allocating": allocating,
            "count": _field(form["count"]) if rolling else None,
            "rolled": _field(form["rolled"]),
            "inputId": f"{question['kind']}-roll",
            "avoidDuplicates": None
            if allocating
            else {
                "label": form["avoid_duplicates"].label,
                "helpText": form["avoid_duplicates"].help_text,
                "checked": bool(form["avoid_duplicates"].value()),
            },
            "errors": form_errors(form),
            "cancelUrl": cancel,
            "poolHref": next(
                (t.roll_href for t in sheet.assets if t.asset_type_id == asked), ""
            )
            if allocating
            else "",
            "requestKey": str(uuid4()),
        }
    manager = {
        "href": here,
        "csrfToken": get_token(request),
        "recoveryKey": f"n26:campaign-roll:{request.user.pk}:{campaign.pk}",
        "prompt": page,
        "result": result,
        "action": _target(campaign, gang_id) if asked else "",
        "unavailable": UNAVAILABLE
        if (asked or requested) and not (page or result)
        else "",
    }
    return {
        "campaign": campaign,
        "rolling": rolling,
        "starting": starting,
        "form": form,
        "redrawn": redrawn,
        "reopened": bool(redrawn and form and form.is_bound),
        "cancel_url": cancel,
        "roll_manager": manager,
    }


def _new_sheet(request, campaign):
    from n26.core.render import render_campaign
    from n26.core.views.campaigns import _fill_addresses

    sheet = render_campaign(campaign, viewer=request.user)
    _fill_addresses(
        sheet,
        campaign,
        yours=request.user.pk == campaign.owner_id,
        viewer=request.user,
        request=request,
    )
    return sheet


def campaign_changes(request, campaign, sheet=None):
    """The sections whose contents can change after assigning or rolling a holding."""
    from n26.core.campaign_records import recent_activity
    from n26.core.campaign_setup import setup_checklist
    from n26.core.cycle_display import dashboard_summary
    from n26.core.views.campaigns import _recent_acts

    if sheet is None:
        sheet = _new_sheet(request, campaign)
    setup = None
    if campaign.owner_id == request.user.pk:
        setup = setup_checklist(
            campaign,
            sheet,
            campaign.participants.only("state", "campaign_id"),
            dashboard_summary(campaign, request.user),
            actor=request.user,
        )
    acts, more = _recent_acts(campaign, request.user)
    return {
        "href": reverse("n26-campaign", args=[campaign.pk]),
        "gangs": gang_table_props(sheet),
        "assets": [asset_table_props(table) for table in sheet.assets],
        "setup": setup,
        "activity": recent_activity(acts, more),
    }


def _form_and_result(request, act, *, gang_id, asked, key, live):
    """Only new commands consult membership, table choices and current availability."""
    from n26.core.render import _held_table
    from n26.core.views.campaigns import _asset_type_asked_for

    campaign = act.campaign
    asset_type = _asset_type_asked_for(campaign, asked)
    if asset_type is None:
        return None, _conflict(UNAVAILABLE)

    membership = None
    staged = sees_staged(request.user)
    if gang_id:
        try:
            membership = (
                campaign.memberships.select_related("gang")
                .select_for_update(of=("gang",), no_key=True)
                .filter(gang_id=gang_id, left=None, gang__archived=False)
                .first()
            )
        except ValidationError:
            raise Http404 from None
        if membership is None:
            if not live:
                raise Http404
            return None, _conflict(UNAVAILABLE)
        if (
            asset_type.pk
            in starting_asset_types_received(campaign, [membership])[membership.pk]
        ):
            return None, _conflict(
                f"{membership.gang.name} has already received its starting {asset_type.label_singular.lower()}."
            )
        held = tables_held_by(membership.gang, campaign, include_staged=staged)
        offered = AssetTable.objects.filter(pk__in=[t.pk for t in held])
    else:
        offered = tables_in_play(campaign, include_staged=staged)

    tables = (
        offered.filter(asset_type=asset_type)
        .exclude(dice="")
        .select_related("asset_type")
    )
    cls = RollAssetForm if membership else PoolRollForm
    form = cls(request.POST, tables=tables)
    if not form.is_valid():
        if live and "table" in form.errors:
            return form, _conflict(CHECK_ROLL)
        return form, {"errors": form_errors(form), "status": 422}
    data = form.cleaned_data
    table = data.get("table")
    if table is None:
        return None, _conflict(UNAVAILABLE)
    allocating = bool(
        membership
        and campaign.starting_from_pool
        and asset_type.label_singular == TERRITORY
    )
    if live or _submitted_revision(request) is not None:
        (option,) = _table_choices(
            campaign,
            [_held_table(table)],
            actor=request.user,
            membership_id=membership.pk if membership else None,
            allocating=allocating,
        )
        if (
            str(table.pk) != request.POST.get("table")
            or _submitted_revision(request) != option["revision"]
        ):
            return None, _conflict(CHECK_ROLL)
    if key is not None and campaign.events.filter(batch=key).exists():
        # A pool generated before receipts existed has no trustworthy result
        # snapshot. Never roll it a second time or infer faces from log prose.
        return None, _conflict(
            "That request has already been used. Check the campaign log."
        )

    try:
        # A later missing band must unwind the entire batch before a refusal
        # receipt can be written within the outer campaign lock.
        with transaction.atomic():
            if membership:
                if key:
                    act.batch = key
                rolls = [
                    act.roll_asset(
                        table,
                        membership=membership,
                        rolled=data["rolled"],
                        avoid_duplicates=data["avoid_duplicates"],
                    )
                ]
            else:
                rolls = act.roll_assets(
                    table,
                    count=data["count"],
                    rolled=data["rolled"],
                    request_key=key,
                    avoid_duplicates=data["avoid_duplicates"],
                )
    except Refusal as refused:
        field = (
            "rolled"
            if data["rolled"] is not None
            else "count"
            if not membership and data["avoid_duplicates"]
            else None
        )
        form.add_error(field, refused.public_message)
        return form, {"errors": form_errors(form), "status": 422}

    if not rolls:
        return None, _conflict("That selection was already rolled.")
    first = rolls[0]
    if membership:
        message = f"Rolled {first.roll}: {first.campaign_asset} assigned to {membership.gang.name}."
    elif len(rolls) == 1:
        message = f"Rolled {first.roll}: {first.campaign_asset} added to the campaign, unclaimed."
    else:
        message = f"Rolled {len(rolls)} {asset_type.plural.lower()}, added to the campaign unclaimed."
    return form, {
        "notice": message,
        "assetType": asked,
        "gangId": gang_id,
        "gangName": membership.gang.name if membership else "",
        "table": table.name,
        "tableId": str(table.pk),
        "avoidDuplicates": bool(data["avoid_duplicates"] and data["rolled"] is None),
        "die": table.get_dice_display(),
        "allocating": allocating,
        "manual": data["rolled"] is not None,
        "draws": [
            {"face": item.roll, "name": str(item.campaign_asset)} for item in rolls
        ],
    }


def _conflict(message):
    return {"errors": {"__all__": [message]}, "status": 409}


def _submitted_revision(request):
    # A native radio selection chooses the matching hidden revision. Older
    # open forms predate these fields and can still finish through Django.
    if _campaign_form_json(request) or "revision" in request.POST:
        return request.POST.get("revision")
    return request.POST.get(f"revision_{request.POST.get('table', '')}")


def _command(request, act, *, gang_id, asked, key, live):
    check_owner(act)
    command = "starting-roll" if gang_id else "pool-roll"
    inputs = {
        name: request.POST.get(name, "")
        for name in ("table", "rolled", "count", "avoid_duplicates")
    }
    inputs["revision"] = _submitted_revision(request) or ""
    payload = {"digest": fingerprint(asked, gang_id, inputs)}
    if key:
        prior = TableCommandReceipt.objects.filter(
            campaign=act.campaign, request_key=key
        ).first()
        if prior:
            if (
                prior.actor_id != act.actor.pk
                or prior.command != command
                or prior.payload != payload
            ):
                return (
                    None,
                    _conflict(
                        "This request was used for a different change. Check the campaign log."
                    ),
                    False,
                )
            return None, prior.result, True
    form, result = _form_and_result(
        request, act, gang_id=gang_id, asked=asked, key=key, live=live
    )
    if key and (live or _submitted_revision(request) is not None or "draws" in result):
        TableCommandReceipt.objects.create(
            campaign=act.campaign,
            actor=act.actor,
            command=command,
            request_key=key,
            payload=payload,
            result=result,
        )
    return form, result, False


def roll(request, pk, *, gang_id=""):
    from n26.core.views.campaigns import (
        _asset_type_asked_for,
        _back_to_the_page,
        _campaign_page,
        _roll_made,
        _roll_refused,
        _rolling,
        _starting,
    )

    campaign = _own_campaign_or_404(request, pk, with_owner_badge=False)
    live = _campaign_form_json(request)
    asked = request.POST.get("type", "") or request.GET.get("type", "")
    here = _campaign_page(campaign)
    if not live:
        asset_type = _asset_type_asked_for(campaign, asked)
        again = _link(here, str(asset_type.pk), gang_id) if asset_type else here
        if request.method != "POST" or asset_type is None:
            return _back_to_the_page(request, again)
    key = posted_key(request)
    if live and (
        not key
        or not request.POST.get("revision")
        or request.POST.get("gang", gang_id) != gang_id
    ):
        return JsonResponse({"errors": {"__all__": [BAD_KEY]}}, status=422)
    with campaign_operation(campaign, actor=request.user) as act:
        form, result, replayed = _command(
            request, act, gang_id=gang_id, asked=asked, key=key, live=live
        )

    if not live:
        if "errors" in result:
            if form is not None:
                return _roll_refused(
                    request,
                    campaign,
                    form,
                    again,
                    lambda sheet: (
                        _starting(sheet, gang_id, asked)
                        if gang_id
                        else _rolling(campaign, sheet, asked)
                    ),
                )
            messages.info(request, first_message(result["errors"]))
        elif replayed:
            messages.info(request, "That selection was already rolled.")
        else:
            messages.success(request, result["notice"])
        return _roll_made(request, campaign)

    sheet = _new_sheet(request, campaign)
    response = {
        "requestKey": str(key),
        "changes": campaign_changes(request, campaign, sheet),
    }
    if "errors" in result:
        dialog = dialog_context(request, campaign, sheet, gang_id=gang_id, asked=asked)
        response.update(
            errors=result["errors"],
            recorded=True,
            prompt=dialog["roll_manager"]["prompt"],
        )
        return JsonResponse(response, status=result["status"])
    response.update(
        result=_result_page(campaign, sheet, key, result),
        notice="This roll was already saved." if replayed else result["notice"],
    )
    return JsonResponse(response)
