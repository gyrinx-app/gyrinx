from dataclasses import dataclass
from uuid import UUID, uuid4

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from n26.core.models import TableCommandReceipt

KEY_MESSAGE = "This form could not be verified. Reload the page before saving."
CONFLICT_MESSAGE = (
    "A different change was already saved from this form. Reload the page."
)
CHECK_MESSAGE = "Check the form and try again."


@dataclass(frozen=True)
class Outcome:
    message: str = ""
    next_url: str = ""
    errors: dict[str, list[str]] | None = None
    status: int = 422


class CommandRefusal(Exception):
    def __init__(self, outcome: Outcome):
        self.outcome = outcome


def accepts_json(request):
    return "application/json" in request.headers.get("Accept", "")


def form_errors(form):
    return {
        name: [str(error) for error in errors] for name, errors in form.errors.items()
    }


def first_message(errors):
    for items in errors.values():
        for message in items:
            return message
    return CHECK_MESSAGE


def posted_key(request):
    try:
        return UUID(str(request.POST.get("request_key", "")))
    except ValueError, TypeError:
        return None


def respond(request, outcome, *, redirect_errors=False):
    if outcome.errors is not None:
        if accepts_json(request):
            return JsonResponse({"errors": outcome.errors}, status=outcome.status)
        messages.error(request, first_message(outcome.errors))
        if redirect_errors and outcome.next_url:
            return redirect(outcome.next_url)
        return None
    messages.success(request, outcome.message)
    if accepts_json(request):
        return JsonResponse({"nextUrl": outcome.next_url})
    return redirect(outcome.next_url)


def _recall(campaign, user, key, command, payload):
    receipt = TableCommandReceipt.objects.filter(
        campaign=campaign, request_key=key
    ).first()
    if receipt is None:
        return None
    stored = receipt.result
    if (
        receipt.actor_id != user.pk
        or receipt.command != command
        or receipt.payload != payload
        or not isinstance(stored, dict)
    ):
        return Outcome(errors={"__all__": [CONFLICT_MESSAGE]}, status=409)
    if stored.get("rejected") and isinstance(stored.get("errors"), dict):
        return Outcome(errors=stored["errors"], status=stored["status"])
    message = stored.get("message")
    next_url = stored.get("nextUrl")
    if not isinstance(message, str) or not isinstance(next_url, str):
        return Outcome(errors={"__all__": [CONFLICT_MESSAGE]}, status=409)
    return Outcome(message=message, next_url=next_url)


def _remember(campaign, user, key, command, payload, outcome):
    TableCommandReceipt.objects.create(
        campaign=campaign,
        actor=user,
        request_key=key,
        command=command,
        payload=payload,
        result=(
            {"rejected": True, "errors": outcome.errors, "status": outcome.status}
            if outcome.errors
            else {"message": outcome.message, "nextUrl": outcome.next_url}
        ),
    )


def _posted_roll(request, name):
    raw = request.POST.get(name)
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


def _replay(request, campaign, command, payload):
    if not accepts_json(request):
        return None
    key = posted_key(request)
    if key is None:
        return None
    from n26.core.campaigns import campaign_operation

    with campaign_operation(campaign, actor=request.user):
        prior = _recall(campaign, request.user, key, command, payload)
    if prior is None:
        return None
    return respond(request, prior)


def _apply(request, campaign, command, payload, apply, *, redirect_errors=False):
    from n26.core.campaigns import campaign_operation

    user = request.user
    key = posted_key(request) if accepts_json(request) else None
    if accepts_json(request) and key is None:
        return respond(
            request,
            Outcome(errors={"request_key": [KEY_MESSAGE]}),
            redirect_errors=redirect_errors,
        )
    try:
        with campaign_operation(campaign, actor=user) as act:
            prior = (
                _recall(campaign, user, key, command, payload)
                if key is not None
                else None
            )
            if prior is None:
                outcome = apply(act)
                if key is not None:
                    _remember(campaign, user, key, command, payload, outcome)
            else:
                outcome = prior
    except CommandRefusal as refused:
        if key is not None:
            prior = _recall(campaign, user, key, command, payload)
            if prior is not None and prior.errors is None:
                return respond(request, prior, redirect_errors=redirect_errors)
        return respond(request, refused.outcome, redirect_errors=redirect_errors)
    except IntegrityError as exc:
        if key is None or "table_command_request_once" not in str(exc):
            raise
        prior = _recall(campaign, user, key, command, payload)
        if prior is None:
            raise
        return respond(request, prior, redirect_errors=redirect_errors)
    return respond(request, outcome, redirect_errors=redirect_errors)


def _crumb(label, href=""):
    crumb = {"label": label}
    if href:
        crumb["href"] = href
    return crumb


def _trail(campaign, *parts):
    from n26.core.confirm_page import page_owner

    trail = [{"label": "", "person": page_owner(campaign.owner)}]
    trail.append(_crumb("Campaigns", reverse("n26-campaigns")))
    trail.append(_crumb(campaign.name, reverse("n26-campaign", args=[campaign.pk])))
    for label, href in parts:
        trail.append(_crumb(label, href))
    return trail


def _base(
    request, campaign, *, task, title, lead, action, submit_label, cancel_url, scope=""
):
    from django.middleware.csrf import get_token

    return {
        "title": title,
        "lead": lead,
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": submit_label,
        "cancelUrl": cancel_url,
        "cancelLabel": "Cancel",
        "recoveryKey": ":".join(
            str(part)
            for part in (
                f"n26-{task}",
                campaign.pk,
                *([scope] if scope else []),
                request.user.pk,
            )
        ),
        "breadcrumbs": [],
        "errors": {},
        "values": {"request_key": str(uuid4())},
    }


def _tables_offered(campaign, *, include_staged):
    from django.db.models import Count, Q

    from n26.library.models import AssetTable

    offered = (
        AssetTable.objects.filter(
            asset_type__campaign_type_id__in=(
                campaign.campaign_type_id,
                campaign.additions_id,
            )
        )
        .filter(Q(pack__owner__isnull=True) | Q(pack=campaign.pack))
        .unarchived()
        .annotate(entry_count=Count("entries"))
        .select_related("asset_type")
        .order_by("asset_type__position", "name")
    )
    return offered if include_staged else offered.live()


def _id_set(campaign, built_ins_id):
    from n26.library.models import DefaultAssignment

    return set(
        DefaultAssignment.objects.filter(
            default_set_id=built_ins_id,
            archived=False,
            asset_table__isnull=False,
        ).values_list("asset_table_id", flat=True)
    )


def _table_said(table):
    asset_type = table.asset_type
    count = table.entry_count
    if count == 0:
        contains = f"no {asset_type.plural.lower()} yet"
    elif count == 1:
        contains = f"1 {asset_type.label_singular.lower()}"
    else:
        contains = f"{count} {asset_type.plural.lower()}"
    if table.dice:
        return f"{table.get_dice_display()} · {contains}"
    return contains


def _tables_lead(asset_types):
    from n26.library.territory_table import TERRITORY

    holding = [asset_type for asset_type in asset_types if asset_type.is_holding]
    if len(holding) == 1 and holding[0].label_singular == TERRITORY:
        return (
            "These are roll options. Generate the unclaimed pool separately "
            "with Roll territories."
        )
    return (
        "These are roll options. Generate unclaimed assets separately "
        "on the campaign page."
    )


def _tables_url(campaign):
    return reverse("n26-campaign-tables", args=[campaign.pk])


def _manage_tables_url(campaign):
    return reverse("n26-campaign-manage-tables", args=[campaign.pk])


def _table_url(campaign, table):
    return reverse("n26-campaign-table", args=[campaign.pk, table.pk])


def _own_table(campaign, table_pk):
    from n26.library.models import AssetTable

    try:
        return get_object_or_404(
            AssetTable.objects.unarchived().select_related("asset_type"),
            pk=table_pk,
            pack=campaign.pack,
        )
    except ValidationError:
        raise Http404("No such table in this campaign") from None


def campaign_tables_page(request, pk):
    from n26.core.views.campaigns import _own_campaign_or_404
    from n26.library.staged import sees_staged

    found = _own_campaign_or_404(request, pk, with_owner_badge=request.method == "GET")
    if request.method == "POST":
        return _open_tables(request, found, sees_staged(request.user))
    return render(
        request,
        "n26/campaign_tables.html",
        {"campaign": found, "page": _tables_props(request, found)},
    )


def _open_tables(request, campaign, include_staged):
    from n26.core.forms import OpenTablesForm
    from n26.core.operations import Refusal

    offered = _tables_offered(campaign, include_staged=include_staged)
    given = _id_set(campaign, campaign.campaign_type.built_ins_id)
    was_open = _id_set(campaign, campaign.additions.built_ins_id)
    openable = offered.exclude(pk__in=given)
    payload = {"open": sorted(request.POST.getlist("open"))}
    replayed = _replay(request, campaign, "open", payload)
    if replayed is not None:
        return replayed
    form = OpenTablesForm(request.POST, tables=openable)
    back = _tables_url(campaign)
    if not form.is_valid():
        return respond(
            request,
            Outcome(errors=form_errors(form), next_url=back),
            redirect_errors=not accepts_json(request),
        )
    wanted = {table.pk: table for table in form.cleaned_data["open"]}
    by_pk = {table.pk: table for table in openable}

    def apply(act):
        opened, closed = [], []
        try:
            for table_pk, table in wanted.items():
                if table_pk not in was_open and act.open_table(table):
                    opened.append(str(table))
            for table_pk in was_open - set(wanted):
                table = by_pk.get(table_pk)
                if table is not None and act.close_table(table):
                    closed.append(str(table))
        except Refusal as refused:
            raise CommandRefusal(
                Outcome(errors={"__all__": [str(refused)]}, next_url=back)
            ) from None
        said = []
        if opened:
            said.append(f"Made {', '.join(opened)} available to every gang.")
        if closed:
            said.append(f"Withdrew {', '.join(closed)}.")
        return Outcome(message=" ".join(said) or "Nothing changed.", next_url=back)

    return _apply(
        request,
        campaign,
        "open",
        payload,
        apply,
        redirect_errors=not accepts_json(request),
    )


def _tables_props(request, campaign):
    from n26.core.views.campaigns import _assets_anchor, _campaign_asset_types
    from n26.library.staged import sees_staged

    asset_types = list(_campaign_asset_types(campaign))
    offered = list(_tables_offered(campaign, include_staged=sees_staged(request.user)))
    given = _id_set(campaign, campaign.campaign_type.built_ins_id)
    was_open = _id_set(campaign, campaign.additions.built_ins_id)
    holding = [
        asset_type.label_singular for asset_type in asset_types if asset_type.is_holding
    ]
    sections = []
    for asset_type in asset_types:
        if not asset_type.is_holding:
            continue
        tables = [table for table in offered if table.asset_type_id == asset_type.pk]
        label = asset_type.label_singular.lower()
        plural = asset_type.plural.lower()
        included = f"Included with {campaign.campaign_type}. Available to every gang."
        sections.append(
            {
                "id": str(asset_type.pk),
                "title": asset_type.plural,
                "intro": (
                    "Use these tables for starting rolls or to generate "
                    f"unclaimed {plural}."
                ),
                "legend": f"Optional {label} tables",
                "ticksHelp": (
                    "Tick a table to make it available to every gang. Untick to "
                    f"withdraw it. {asset_type.plural} already rolled stay in the "
                    "campaign."
                ),
                "empty": (
                    f"No tables of {plural} yet. Create one and add {plural} to it."
                ),
                "included": included,
                "given": [
                    {
                        "id": str(table.pk),
                        "name": str(table),
                        "detail": _table_said(table),
                    }
                    for table in tables
                    if table.pk in given
                ],
                "offered": [
                    {
                        "value": str(table.pk),
                        "name": str(table),
                        "detail": _table_said(table),
                        "checked": table.pk in was_open,
                    }
                    for table in tables
                    if table.pk not in given
                ],
            }
        )
    page = _base(
        request,
        campaign,
        task="campaign-tables",
        title=(
            "Available territory tables"
            if holding == ["Territory"]
            else "Available tables"
        ),
        lead=_tables_lead(asset_types) if offered else "",
        action=_tables_url(campaign),
        submit_label="Save",
        cancel_url=_assets_anchor(campaign),
    )
    page["submitVariant"] = "success"
    page["manageHref"] = _manage_tables_url(campaign)
    page["createHref"] = reverse("n26-campaign-new-table", args=[campaign.pk])
    page["createLabel"] = "Create table"
    page["sections"] = sections
    page["emptyState"] = (
        None
        if sections
        else {
            "title": "No transferable asset types"
            if asset_types
            else "No asset types yet",
            "body": (
                "Each gang has its own inherent assets. "
                "Add a transferable asset type to use tables."
            )
            if asset_types
            else "Add a transferable asset type, such as territories, to use tables.",
            "addHref": reverse("n26-campaign-add-asset-type", args=[campaign.pk]),
        }
    )
    page["breadcrumbs"] = _trail(campaign, ("Tables", ""))
    return page


def manage_tables_page(request, campaign):
    from n26.library.staged import sees_staged

    tables = _tables_offered(campaign, include_staged=sees_staged(request.user)).filter(
        pack_id=campaign.pack_id
    )
    page = {
        "breadcrumbs": _trail(
            campaign, ("Tables", _tables_url(campaign)), ("Manage tables", "")
        ),
        "createHref": reverse("n26-campaign-new-table", args=[campaign.pk]),
        "tablesHref": _tables_url(campaign),
        "tables": [
            {
                "name": str(table),
                "detail": _table_said(table),
                "href": _table_url(campaign, table),
            }
            for table in tables
        ],
    }
    return render(
        request, "n26/manage_tables.html", {"campaign": campaign, "page": page}
    )


def new_table_page(request, pk):
    from n26.core.forms import NewTableForm
    from n26.core.views.campaigns import (
        _badge_a_redrawn_page,
        _campaign_asset_types,
        _own_campaign_or_404,
    )
    from n26.library.models import AssetType

    found = _own_campaign_or_404(request, pk, with_owner_badge=request.method == "GET")
    asset_types = _campaign_asset_types(found).filter(
        ownership=AssetType.Ownership.HOLDING
    )
    form = NewTableForm(
        request.POST if request.method == "POST" else None,
        asset_types=asset_types,
    )
    if request.method == "POST":
        response = _create_table(request, found, form)
        if response is not None:
            return response
    _badge_a_redrawn_page(request, found)
    return render(
        request,
        "n26/new_table.html",
        {
            "campaign": found,
            "page": _new_table_props(request, found, form, asset_types),
        },
    )


def _create_table(request, campaign, form):
    from n26.core.operations import Refusal

    payload = {
        "asset_type": request.POST.get("asset_type") or "",
        "name": (request.POST.get("name") or "").strip(),
        "dice": request.POST.get("dice") or "",
    }
    replayed = _replay(request, campaign, "create", payload)
    if replayed is not None:
        return replayed
    if not form.is_valid():
        if accepts_json(request):
            return respond(request, Outcome(errors=form_errors(form)))
        return None
    asset_type = form.cleaned_data["asset_type"]
    name = form.cleaned_data["name"]
    dice = form.cleaned_data["dice"]

    def apply(act):
        try:
            table = act.create_table(asset_type, name, dice=dice)
        except Refusal as refused:
            form.add_error(None, str(refused))
            raise CommandRefusal(Outcome(errors=form_errors(form))) from None
        return Outcome(
            message=(
                f"Created the table {table}. Add "
                f"{table.asset_type.plural.lower()} to it next."
            ),
            next_url=_table_url(campaign, table),
        )

    return _apply(request, campaign, "create", payload, apply)


def _new_table_props(request, campaign, form, asset_types):
    picked = str(form["asset_type"].value() or request.GET.get("type", ""))
    chosen = str(form["dice"].value() or "")
    page = _base(
        request,
        campaign,
        task="new-table",
        title="Create a table",
        lead="Give it a name and choose its die. You add what it contains next.",
        action=reverse("n26-campaign-new-table", args=[campaign.pk]),
        submit_label="Create table",
        cancel_url=_tables_url(campaign),
    )
    page["submitVariant"] = "success"
    page["errors"] = form_errors(form)
    page["values"] = {
        "request_key": str(uuid4()),
        "asset_type": picked,
        "name": form["name"].value() or "",
        "dice": chosen,
    }
    page["assetLegend"] = form["asset_type"].label
    page["assetDescription"] = "What the table contains."
    page["assetTypes"] = [
        {
            "value": str(asset_type.pk),
            "label": asset_type.label_singular,
            "description": f"A table of {asset_type.plural.lower()}.",
        }
        for asset_type in asset_types
    ]
    page["nameLabel"] = form["name"].label
    page["nameMaxLength"] = form.fields["name"].max_length
    page["diceLegend"] = form["dice"].label
    page["diceDescription"] = "Choose Not rolled for a plain list."
    page["dice"] = [
        {"value": value, "label": label} for value, label in form.fields["dice"].choices
    ]
    page["breadcrumbs"] = _trail(
        campaign,
        ("Tables", _tables_url(campaign)),
        ("Create a table", ""),
    )
    return page


def _table_form(request, campaign, table, *, data=None):
    from n26.core.forms import TableEntryForm
    from n26.core.views.campaigns import _holding_assets
    from n26.library.staged import sees_staged

    offered = _holding_assets(
        campaign, include_staged=sees_staged(request.user)
    ).filter(asset_type=table.asset_type)
    return TableEntryForm(data, offered=offered, table=table), offered


def _revision(table, rows, offered):
    """Include the die, eligible choices and exact entries the arbitrator saw."""
    from n26.core.views.campaign_commands import fingerprint

    return fingerprint(
        table.pk,
        table.name,
        table.dice,
        table.asset_type_id,
        [(row.pk, row.asset_id, row.label, row.position, row.band) for row in rows],
        sorted((str(asset.pk), asset.name) for asset in offered),
    )


def _editor(request, campaign, table):
    form, offered = _table_form(request, campaign, table)
    return _table_props(request, campaign, table, form, offered)


def _render_editor(request, campaign, table, page):
    from n26.core.views.campaigns import _badge_a_redrawn_page

    _badge_a_redrawn_page(request, campaign)
    return render(
        request,
        "n26/campaign_table.html",
        {"campaign": campaign, "table": table, "page": page},
    )


def campaign_table_page(request, pk, table_pk):
    from n26.core.views.campaigns import _own_campaign_or_404

    campaign = _own_campaign_or_404(
        request, pk, with_owner_badge=request.method == "GET"
    )
    if request.method == "POST":
        return _edit_entry(request, campaign, table_pk)
    table = _own_table(campaign, table_pk)
    page = _editor(request, campaign, table)
    if accepts_json(request):
        return JsonResponse(page)
    return _render_editor(request, campaign, table, page)


def remove_table_entry_page(request, pk, table_pk, entry_pk):
    from n26.core.views.campaigns import _own_campaign_or_404

    campaign = _own_campaign_or_404(request, pk, with_owner_badge=False)
    if request.method != "POST":
        return redirect(_table_url(campaign, _own_table(campaign, table_pk)))
    return _edit_entry(request, campaign, table_pk, entry_pk=entry_pk)


def _edit_entry(request, campaign, table_pk, *, entry_pk=None):
    """Serialise changes, including permission and preview checks, with the campaign."""
    from n26.core.campaigns import campaign_operation
    from n26.core.views.campaign_commands import check_owner, fingerprint

    adding = entry_pk is None
    command = "add" if adding else "remove"
    payload: dict = {"table": str(table_pk)}
    if adding:
        payload.update(
            asset=request.POST.get("asset") or "",
            roll_low=_posted_roll(request, "roll_low"),
            roll_high=_posted_roll(request, "roll_high"),
        )
    else:
        payload["entry"] = str(entry_pk)
    revision = request.POST.get("revision")
    if revision is not None:
        # A rejected draft can contain arbitrary invalid input. Keep only its
        # fingerprint, while retaining the receipt format for pre-revision forms.
        payload = {"digest": fingerprint(command, payload, revision)}
    json = accepts_json(request)
    key = posted_key(request)
    with campaign_operation(campaign, actor=request.user) as act:
        check_owner(act)
        table = _own_table(campaign, table_pk)
        back = _table_url(campaign, table)
        if key is None and (json or request.POST.get("request_key")):
            return respond(
                request,
                Outcome(errors={"request_key": [KEY_MESSAGE]}, next_url=back),
                redirect_errors=True,
            )

        # A successful removal has already deleted its row. Look up the receipt
        # before validating mutable choices or comparing table revisions.
        prior = _recall(campaign, request.user, key, command, payload) if key else None
        if prior is not None:
            outcome = prior
        else:
            form, offered = _table_form(request, campaign, table, data=request.POST)
            outcome = _write_entry(act, table, entry_pk, revision, form, offered)
            # A stale request must stay refused even if the table later returns
            # to the exact state it had when that request was first drafted.
            if key and (outcome.errors is None or revision is not None):
                _remember(campaign, request.user, key, command, payload, outcome)

        if outcome.errors:
            if json:
                return JsonResponse(
                    {
                        "requestKey": str(key),
                        "recorded": prior is not None or revision is not None,
                        "errors": outcome.errors,
                        "page": _editor(request, campaign, table),
                    },
                    status=outcome.status,
                )
            if adding and prior is None and outcome.status == 422:
                page = _table_props(request, campaign, table, form, offered)
                page["errors"] = outcome.errors
                return _render_editor(request, campaign, table, page)
            messages.error(request, first_message(outcome.errors))
            return redirect(back)

        if not json:
            return respond(request, outcome)
        result = {
            "requestKey": str(key),
            "notice": "This change was already saved." if prior else outcome.message,
            "page": _editor(request, campaign, table),
        }
        # Forms loaded before live editing still follow the saved destination.
        if revision is None:
            result["nextUrl"] = back
        return JsonResponse(result)


def _write_entry(act, table, entry_pk, revision, form, offered):
    from n26.core.operations import Refusal
    from n26.library.models import AssetTableEntry

    campaign = act.campaign
    if revision is not None:
        rows = _entries(table)
        if revision != _revision(table, rows, offered):
            return Outcome(
                errors={
                    "__all__": [
                        "This table has changed. Review the latest results before saving."
                    ]
                },
                status=409,
            )
    if entry_pk is not None:
        try:
            entry = get_object_or_404(
                AssetTableEntry.objects.select_related("asset"),
                pk=entry_pk,
                table=table,
            )
        except ValidationError:
            raise Http404("No such entry on this table") from None
        label = entry.label
        act.remove_table_entry(entry)
        message = f"Removed {label} from {table}."
    else:
        if not form.is_valid():
            return Outcome(errors=form_errors(form))
        try:
            entry = act.add_table_entry(table, **form.cleaned_data)
        except ValidationError as refused:
            return Outcome(errors={"__all__": refused.messages})
        except Refusal as refused:
            return Outcome(errors={"__all__": [refused.public_message]})
        message = f"Added {entry.label} to {table}."
    return Outcome(message=message, next_url=_table_url(campaign, table))


def _coverage_notice(table, rows):
    if not table.dice:
        return None
    said = table.coverage(rows)
    summary = f"{said.covered} of {said.total} rolls covered."
    if said.whole:
        lines = []
    else:
        unclaimed = ", ".join(str(roll) for roll in said.unclaimed)
        if unclaimed:
            summary += f" No result for {unclaimed}."
        lines = [
            (
                f"{roll} is claimed by more than one result — "
                f"{', '.join(row.label for row in who)}."
            )
            for roll, who in said.doubled
        ]
        lines += [
            f"{row.label} has no band, so no roll lands on it." for row in said.bandless
        ]
    return {
        "tone": "success" if said.whole else "warning",
        "summary": summary,
        "lines": lines,
        "nextRoll": next(iter(said.unclaimed), None),
    }


def _entries(table):
    from django.db.models import F

    return list(
        table.entries.select_related("asset").order_by(
            F("roll_low").asc(nulls_last=True), "position", "asset__name", "pk"
        )
    )


def _table_rows(campaign, table):
    rows = _entries(table)
    return rows, [
        {
            "entry": str(entry.pk),
            "band": entry.band,
            "label": entry.label,
            "removeLabel": f"Remove {entry.label}",
            "requestKey": str(uuid4()),
            "removeHref": reverse(
                "n26-campaign-table-entry-remove",
                args=[campaign.pk, table.pk, entry.pk],
            ),
        }
        for entry in rows
    ]


def _table_props(request, campaign, table, form, offered):
    label = table.asset_type.label_singular.lower()
    plural = table.asset_type.plural.lower()
    rows, listed = _table_rows(campaign, table)
    submitted = str(form["asset"].value() or "")
    if table.dice:
        lead = f"Rolled with a {table.get_dice_display()}. Assign each roll to one {label}."
    else:
        lead = f"Choose {plural} from this list without rolling."
    page = _base(
        request,
        campaign,
        task="campaign-table",
        scope=table.pk,
        title=str(table),
        lead=lead,
        action=_table_url(campaign, table),
        submit_label=f"Add {label}",
        cancel_url=_manage_tables_url(campaign),
    )
    page["submitVariant"] = "success"
    page["cancelLabel"] = "Manage tables"
    page["errors"] = form_errors(form)
    values = {
        "request_key": str(uuid4()),
        "asset": submitted,
        "revision": _revision(table, rows, offered),
    }
    if table.dice:
        values["roll_low"] = (
            "" if form["roll_low"].value() is None else str(form["roll_low"].value())
        )
        values["roll_high"] = (
            "" if form["roll_high"].value() is None else str(form["roll_high"].value())
        )
    page["values"] = values
    page["rolled"] = bool(table.dice)
    page["listTitle"] = table.asset_type.plural
    page["emptyList"] = (
        f"No {plural} yet. Add the {plural} a roll can land on."
        if table.dice
        else f"No {plural} yet."
    )
    page["removeTitle"] = f"Remove this {label}"
    page["rows"] = listed
    page["coverage"] = _coverage_notice(table, rows)
    page["addTitle"] = f"Add a {label}"
    page["assetLegend"] = table.asset_type.label_singular
    page["assetPlaceholder"] = f"Choose a {label}"
    page["assets"] = [
        {"value": str(asset.pk), "label": asset.name} for asset in offered
    ]
    page["nothingTitle"] = "Nothing to add"
    page["nothingBody"] = (
        f"This campaign has no {plural} yet. Create one from the campaign page first."
    )
    page["lowLabel"] = "Lowest roll"
    page["highLabel"] = "Highest roll"
    page["highDescription"] = "Leave blank for one roll."
    page["breadcrumbs"] = _trail(
        campaign,
        ("Tables", _tables_url(campaign)),
        ("Manage tables", _manage_tables_url(campaign)),
        (str(table), ""),
    )
    return page
