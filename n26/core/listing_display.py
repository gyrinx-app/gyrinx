from django.urls import reverse

from n26.badges import svg_tree
from n26.core.people import person_link
from n26.core.templatetags.artwork import safe_artwork
from n26.core.templatetags.record_tables import record_table_controls
from n26.core.templatetags.theme import css_color


def swatch(colour):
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
            gang_row(
                gang,
                owner=gang.owner.username if everyone and gang.owner_id else "",
            )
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


def campaign_index(campaigns, query, total, pages):
    badges = {}
    return {
        "filters": record_table_controls(
            reverse("n26-campaigns"), query or "", "campaigns", "campaign", []
        ),
        "rows": [campaign_row(row, badges) for row in campaigns],
        "badges": badges,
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
