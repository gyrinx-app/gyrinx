"""Home panel data prepared from the dashboard's loaded rows."""

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.badges import svg_tree
from n26.core.people import person_link
from n26.core.templatetags.artwork import safe_artwork
from n26.core.templatetags.record_tables import record_table_controls
from n26.core.templatetags.theme import css_color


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
        "invitations": [
            {
                "id": str(invitation.pk),
                "name": invitation.campaign.name,
                "href": reverse("n26-campaign", args=[invitation.campaign_id]),
                "answerHref": reverse(
                    "n26-campaign-answer-invitation", args=[invitation.campaign_id]
                ),
                "owner": person_link(invitation.campaign.owner, badges)
                if invitation.campaign.owner
                else None,
                "message": invitation.message,
            }
            for invitation in invitations
        ],
        "badges": badges,
        "csrfToken": get_token(request) if invitations else "",
        "returnHref": request.get_full_path(),
    }
