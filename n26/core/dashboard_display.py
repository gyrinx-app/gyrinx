"""Home page data prepared from the dashboard's loaded rows."""

from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.formats import date_format

from n26.badges import svg_tree
from n26.core.icons import resolve
from n26.core.invite_pages import invitation_rows
from n26.core.people import person_link
from n26.core.templatetags.artwork import safe_artwork
from n26.core.templatetags.record_tables import record_table_controls
from n26.core.templatetags.richtext import changelog_nodes
from n26.core.templatetags.theme import css_color
from n26.core.views.changelog import CHANGELOG_TAG, changelog_href


def _gang_row(gang):
    return {
        "id": str(gang.pk),
        "name": gang.name,
        "type": str(gang.gang_type),
        "artwork": svg_tree(safe_artwork(gang.gang_type.artwork)),
        "colour": css_color(gang.colour) if gang.colour else "",
        "href": reverse("n26-gang", args=[gang.pk]),
        "editHref": reverse("n26-edit-gang", args=[gang.pk]),
        "printHref": reverse("n26-print-setup", args=[gang.pk]),
        "campaignName": gang.campaign_name,
        "campaignHref": gang.campaign_href,
        "models": gang.model_count,
        "rating": gang.rating,
        "credits": None if gang.credits_unlimited else gang.credits,
        "equipment": gang.stash_rating,
        "wealth": gang.wealth,
    }


def _brand_icon(name):
    """Allowlisted SVG tree for a filled brand mark drawn beside the greeting."""
    icon = resolve(name)
    return svg_tree(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{icon.viewbox}" '
        f'fill="currentColor">{icon.body}</svg>'
    )


def dashboard_panels(request, table, campaigns, invitations, tabs, selected):
    badges = {}
    return {
        "selected": selected,
        "tabs": tabs,
        "query": table["query"],
        "gangFilters": record_table_controls(
            reverse("n26-gangs"),
            table["query"],
            "gangs",
            "gang",
            table["gang_type_options"],
        ),
        "campaignFilters": record_table_controls(
            reverse("n26-campaigns"), "", "campaigns", "campaign", []
        ),
        "newGangHref": reverse("n26-create-gang"),
        "newCampaignHref": reverse("n26-create-campaign"),
        "gangs": [_gang_row(gang) for gang in table["gangs"]],
        "campaigns": [
            {
                "id": str(row.pk),
                "name": row.name,
                "href": reverse("n26-campaign", args=[row.pk]),
                "owner": person_link(row.arbitrator, badges)
                if row.arbitrator
                else None,
                "type": row.campaign_type.name if row.campaign_type else "",
                "status": row.get_status_display(),
                "gangs": row.active_gangs,
                "battles": row.battle_count,
            }
            for row in campaigns
        ],
        "invitations": invitation_rows(invitations, badges),
        "badges": badges,
        "csrfToken": get_token(request) if invitations else "",
        "returnHref": request.get_full_path(),
    }


def dashboard_page(
    request, table, campaigns, invitations, tabs, selected, changelog, preview
):
    """Greeting, actions, panels and Latest updates for the signed-in home island."""
    panels = dashboard_panels(request, table, campaigns, invitations, tabs, selected)
    badges = panels["badges"]
    person = person_link(request.user, badges)
    return {
        **panels,
        "person": person,
        "patreonHref": "https://www.patreon.com/c/Gyrinx",
        "discordHref": "https://discord.gg/WnJFKfyEuj",
        "patreonIcon": _brand_icon("patreon"),
        "discordIcon": _brand_icon("discord"),
        "changelog": {
            "heading": "Latest updates",
            "href": changelog_href(CHANGELOG_TAG),
            "empty": "Nothing new yet.",
            "preview": preview,
            "entries": [
                {
                    "id": str(entry.pk),
                    "title": entry.title,
                    "date": date_format(entry.date, "j M"),
                    "href": changelog_href(CHANGELOG_TAG, entry.pk),
                    "flairs": entry.flairs,
                    "body": changelog_nodes(entry.body, summary=True),
                }
                for entry in changelog
            ],
        },
    }
