"""Display props for the campaign sheet players and recent battles.

The campaign page embeds these dictionaries in React islands. Copy, URLs and
permission-filtered facts stay in Python so the islands only draw them.
"""

from django.template.defaultfilters import pluralize
from django.urls import reverse
from django.utils.dateformat import format as date_format

from n26.core.listing_display import swatch
from n26.core.models import CampaignParticipant
from n26.core.people import person_link

PLAYER_STATUS = {
    CampaignParticipant.State.ACCEPTED: ("Accepted", "green"),
    CampaignParticipant.State.DECLINED: ("Declined", "ink"),
    CampaignParticipant.State.INVITED: ("Invited", "orange"),
}


def campaign_players_props(players, gangs):
    """Players table props: invitation counts, names, gangs and badges."""
    accepted = CampaignParticipant.State.ACCEPTED
    badges = {}
    lines = []
    for player in players:
        owned = [
            gang for gang in gangs if gang.owner and gang.owner.pk == player.user_id
        ]
        status, colour = PLAYER_STATUS[player.state]
        participation = ""
        if player.state == accepted:
            participation = "Playing" if owned else "No gang yet"
        lines.append(
            {
                "person": person_link(player.user, badges),
                "gangs": [{"name": gang.name, "href": gang.href} for gang in owned],
                "status": status,
                "colour": colour,
                "participation": participation,
            }
        )
    player_count = sum(player.state == accepted for player in players)
    invitation_count = sum(player.waiting for player in players)
    return {
        "counts": (
            f"{player_count} accepted player{pluralize(player_count)} · "
            f"{invitation_count} pending invitation{pluralize(invitation_count)}"
        ),
        "players": lines,
        "empty": "No players yet.",
        "badges": badges,
        "playerHeading": "Player",
        "statusHeading": "Status",
    }


def campaign_recent_battles_props(campaign, battles, battles_fought):
    """Recent battles on the campaign sheet, with the full-list link."""
    lines = []
    for battle in battles:
        result = (
            "No outcome yet"
            if battle.result == battle.Result.NOT_RECORDED
            else battle.result_label
        )
        lines.append(
            {
                "href": reverse("n26-battle", args=[campaign.pk, battle.pk]),
                "title": battle.title,
                "date": date_format(battle.date, "j M Y"),
                "dateIso": battle.date.isoformat(),
                "result": result,
                "gangs": [
                    {
                        "name": gang.name,
                        "colour": swatch(gang.colour),
                        "won": won,
                    }
                    for gang, won in battle.gang_outcomes
                ],
            }
        )
    show_all = ""
    if lines:
        show_all = (
            f"Show all {battles_fought} battles"
            if battles_fought > 1
            else "Show all battles"
        )
    return {
        "lines": lines,
        "empty": "No battles yet.",
        "noGangs": "No gangs named",
        "showAll": show_all,
        "showAllHref": reverse("n26-campaign-battles", args=[campaign.pk]),
    }
