"""Display props for campaign asset forms and the gang chooser."""

from uuid import uuid4

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.confirm_page import page_owner


def _crumb(label, href=""):
    crumb = {"label": label, "person": None}
    if href:
        crumb["href"] = href
    return crumb


def _trail(campaign, current):
    # A campaign can be saved with no arbitrator. The trail then has no person.
    owner = (
        {"label": "", "person": page_owner(campaign.owner)}
        if campaign.owner_id
        else _crumb("")
    )
    return [
        owner,
        _crumb("Campaigns", reverse("n26-campaigns")),
        _crumb(campaign.name, reverse("n26-campaign", args=[campaign.pk])),
        _crumb(current),
    ]


def _asset_form(request, campaign, form, *, kind, title, lead, action, submit, back):
    return {
        "kind": kind,
        "requestKey": str(uuid4()),
        "recoveryKey": f"campaign-asset:{request.user.pk}:{campaign.pk}:{kind}:{request.GET.get('type', '')}",
        "title": title,
        "lead": lead,
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": submit,
        "cancelUrl": back,
        "breadcrumbs": _trail(campaign, title),
        "errors": list(form.non_field_errors()),
    }


def _input(form, name, field_id, *, label=None, number=False):
    bound = form[name]
    value = bound.value()
    return {
        "name": name,
        "id": field_id,
        "label": label or bound.label,
        "help": bound.help_text,
        "value": "" if value is None else str(value),
        "errors": list(bound.errors),
        "number": number,
    }


def asset_catalogue_page(
    request, campaign, form, *, back, noun, selection, source, empty_next
):
    from uuid import uuid4

    page = _asset_form(
        request,
        campaign,
        form,
        kind="catalogue",
        title=f"Add {noun}",
        lead="Each stays unclaimed until you assign it to a gang.",
        action=request.get_full_path(),
        submit=f"Add {noun}" if selection["options"] else "",
        back=back,
    )
    page["errors"].extend([*form["request_key"].errors, *form["name"].errors])
    return {
        **page,
        "source": source,
        "selection": selection,
        "selectionErrors": list(form["asset"].errors),
        "requestKey": str(
            uuid4()
            if form["request_key"].errors
            else form["request_key"].value() or uuid4()
        ),
        "recoveryKey": f"catalogue-assets:{request.user.pk}:{campaign.pk}:{request.GET.get('type', '')}",
        "income": _input(form, "income", "asset-income-override", number=True),
        "empty": f"This campaign has no {noun} to add.",
        "emptyNext": empty_next,
    }


def new_asset_page(request, campaign, form, *, back, types, source):
    custom = source is not None
    title = source["customLabel"] if custom else "New asset"
    page = _asset_form(
        request,
        campaign,
        form,
        kind="custom",
        title=title,
        lead=(
            "Created in this campaign, initially unclaimed."
            if custom
            else "Created assets are added to this campaign. Transferable assets start unclaimed."
        ),
        action=request.get_full_path(),
        submit="Create" if custom else "Create asset",
        back=back,
    )
    return {
        **page,
        "source": source,
        "radios": {
            "name": "asset_type",
            "label": "Asset type *",
            "errors": list(form["asset_type"].errors),
            "options": types,
            "hidden": custom and len(types) == 1,
        },
        "inputs": [
            _input(form, "name", "asset-name", label="Name *"),
            _input(form, "annotation", "asset-annotation"),
            _input(form, "income", "asset-income", number=True),
        ],
    }


def add_asset_type_page(request, campaign, form, *, back, ownerships):
    page = _asset_form(
        request,
        campaign,
        form,
        kind="type",
        title="Add an asset type",
        lead="An asset type this campaign deals in, such as Territories. Add the assets themselves afterwards.",
        action=reverse("n26-campaign-add-asset-type", args=[campaign.pk]),
        submit="Add asset type",
        back=back,
    )
    return {
        **page,
        "radios": {
            "name": "ownership",
            "label": "Ownership *",
            "errors": list(form["ownership"].errors),
            "options": ownerships,
            "hidden": False,
        },
        "inputs": [
            _input(form, "label_singular", "asset-type-label", label="Label *"),
            _input(form, "label_plural", "asset-type-plural"),
            _input(form, "display_group", "asset-type-display-group"),
        ],
    }


def asset_gang_page(
    request,
    campaign,
    asset,
    form,
    memberships,
    *,
    verb,
    legend,
    empty,
    held_by,
    back,
    action,
    dialog,
):
    """The gangs a held or unclaimed asset can move to."""
    chosen = str(form["membership"].value() or "")
    gangs = []
    for membership in memberships:
        gang = membership.gang
        # A gang can be saved with no owner. The card still names its type.
        username = gang.owner.username if gang.owner_id else ""
        gangs.append(
            {
                "value": str(membership.pk),
                "label": gang.name,
                "description": f"{gang.gang_type} · {username}",
                "checked": str(membership.pk) == chosen,
            }
        )
    return {
        "presentation": "dialog" if dialog else "page",
        "title": f"{verb} {asset}",
        "verb": verb,
        "action": action,
        "csrfToken": get_token(request),
        "cancelUrl": back,
        "legend": legend,
        "empty": empty,
        "heldBy": held_by,
        "errors": list(form.non_field_errors()),
        "membershipErrors": list(form["membership"].errors),
        "gangs": gangs,
        "breadcrumbs": _trail(campaign, verb),
    }
