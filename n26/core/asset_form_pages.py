"""Props for assigning and transferring a campaign asset.

The dialog keeps its shell. The island draws the gang choices, and the shell
posts them so the campaign sheet can refresh without leaving the page.
"""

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
