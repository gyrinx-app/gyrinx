"""JSON props for the gangs and campaigns index islands.

A gang colour is resolved before it reaches the browser. Stored text can
otherwise add a second CSS declaration. The gangs list prints an owner as
text. A campaign row links the arbitrator, and their badge is shared.
"""

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.badges import svg_tree
from n26.core.people import person_link
from n26.core.templatetags.artwork import safe_artwork
from n26.core.templatetags.record_tables import record_table_controls
from n26.core.templatetags.theme import css_color


def swatch(colour):
    """Return a style colour, or empty when the gang has none.

    A non-empty invalid value stays transparent, so the disc is present and
    the stored text is not.
    """
    if not colour:
        return ""
    return css_color(colour)


def artwork_node(markup):
    cleaned = safe_artwork(markup)
    if not cleaned:
        return None
    return svg_tree(str(cleaned))


def pagination_props(pages):
    if not pages:
        return None
    return {
        "previous": pages["previous"],
        "next": pages["next"],
        "label": f"Page {pages['number']} of {pages['of']}",
        "numbers": pages["numbers"],
    }


def _empty(matched, none, action, href, *, offer):
    # The founding sentence is only on a list with nothing to find. A search
    # that matches nothing must not carry it in the page data.
    return {
        "matched": matched,
        "none": none if offer else "",
        "action": action,
        "href": href,
    }


def gang_row(gang, *, owner):
    return {
        "id": str(gang.pk),
        "name": gang.name,
        "type": str(gang.gang_type),
        "artwork": artwork_node(gang.gang_type.artwork),
        "colour": swatch(gang.colour),
        "href": reverse("n26-gang", args=[gang.pk]),
        "owner": owner,
        "campaignName": gang.campaign_name,
        "campaignHref": gang.campaign_href,
        "models": gang.model_count,
        "rating": gang.rating,
        "credits": None if gang.credits_unlimited else gang.credits,
        "equipment": gang.stash_rating,
        "wealth": gang.wealth,
    }


def gang_index(table):
    """Props for the gangs index. The list does not post."""
    everyone = table["everyone"]
    return {
        "filters": record_table_controls(
            reverse("n26-gangs"),
            table["query"],
            "gangs",
            "gang",
            table["gang_type_options"],
            table["mine_only"],
        ),
        "rows": [
            gang_row(gang, owner=gang.owner.username if everyone else "")
            for gang in table["gangs"]
        ],
        "total": table["total"] or 0,
        "pages": pagination_props(table["pages"]),
        "empty": _empty(
            "No gangs match that. Try a shorter search.",
            "No gangs yet — ",
            "Create one",
            reverse("n26-create-gang"),
            offer=not table["gangs"] and not table["query"],
        ),
    }


def campaign_row(row, badges):
    owner = row.arbitrator
    return {
        "id": str(row.pk),
        "name": row.name,
        "href": reverse("n26-campaign", args=[row.pk]),
        "owner": person_link(owner, badges) if owner else None,
        "type": row.campaign_type.name if row.campaign_type else "",
        "status": row.get_status_display(),
        "gangs": row.active_gangs,
        "battles": row.battle_count,
    }


def invitation_row(invitation, badges):
    owner = invitation.campaign.owner
    return {
        "id": str(invitation.pk),
        "name": invitation.campaign.name,
        "href": reverse("n26-campaign", args=[invitation.campaign_id]),
        "answerHref": reverse(
            "n26-campaign-answer-invitation", args=[invitation.campaign_id]
        ),
        "owner": person_link(owner, badges) if owner else None,
        "message": invitation.message or "",
    }


def campaign_index(request, invitations, campaigns, query, total, pages):
    badges = {}
    invitation_rows = [invitation_row(item, badges) for item in invitations]
    return {
        "filters": record_table_controls(
            reverse("n26-campaigns"), query or "", "campaigns", "campaign", []
        ),
        "rows": [campaign_row(row, badges) for row in campaigns],
        "invitations": invitation_rows,
        "badges": badges,
        "csrfToken": get_token(request) if invitation_rows else "",
        "returnHref": request.get_full_path(),
        "total": total or 0,
        "pages": pagination_props(pages),
        "empty": _empty(
            "No campaigns match that. Try a shorter search.",
            "No campaigns yet — ",
            "set one up",
            reverse("n26-create-campaign"),
            offer=not campaigns and not query,
        ),
    }
