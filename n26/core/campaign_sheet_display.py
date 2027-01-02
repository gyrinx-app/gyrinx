"""Display props for the campaign sheet islands.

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


def campaign_figures_props(sheet):
    """Gang and battle counts for the campaign details strip."""
    return {
        "gangs": sheet.gang_count,
        "battles": sheet.battles_fought,
        "gangsLabel": "Gangs",
        "gangsFull": "Gangs in this campaign",
        "battlesLabel": "Battles",
        "battlesFull": "Battles recorded",
    }


def _cycle_dates(summary, start_format):
    if summary.starts_on and summary.ends_on:
        return {
            "kind": "range",
            "start": date_format(summary.starts_on, start_format),
            "startIso": summary.starts_on.isoformat(),
            "end": date_format(summary.ends_on, "j M Y"),
            "endIso": summary.ends_on.isoformat(),
        }
    if summary.starts_on:
        return {
            "kind": "starts",
            "start": date_format(summary.starts_on, "j M Y"),
            "startIso": summary.starts_on.isoformat(),
        }
    if summary.ends_on:
        return {
            "kind": "ends",
            "end": date_format(summary.ends_on, "j M Y"),
            "endIso": summary.ends_on.isoformat(),
        }
    return {"kind": "unset"}


def _post_cycle_income(gang):
    if gang["collected"]:
        return "Collected"
    if gang["unlimited"]:
        return "Unlimited credits"
    return "Ready to collect"


def _post_cycle_actions(gang):
    started_count = gang["started_count"]
    available = gang["available_count"]
    lines = []
    if started_count > 1:
        lines.append(f"{started_count} actions in progress")
    elif gang["started"]:
        lines.append(f"{gang['started']} in progress")
    elif available is None:
        lines.append("Check sequence")
    elif not available:
        lines.append("None available")
    if available:
        lines.append(f"{available} fighter{pluralize(available)} with actions")
    return lines


def _post_cycle_credits(gang):
    if gang["award"] is not None:
        receipt = gang["receipt"] or {}
        return {
            "kind": "receipt",
            "receipt": {
                "label": receipt.get("label", ""),
                "triggerContent": receipt.get("triggerContent", ""),
                "paragraphs": receipt.get("paragraphs", []),
                "cta": receipt.get("cta"),
            },
        }
    if gang["pending"]:
        return {
            "kind": "pending",
            "href": gang["receipt_href"],
            "collect": "Collect phase credits",
            "collectFor": f"Collect phase credits for {gang['name']}",
        }
    if gang["unlimited"]:
        return {"kind": "text", "text": "Unlimited credits"}
    return {"kind": "text", "text": "No automatic payment"}


def campaign_cycle_summary_props(
    summary,
    *,
    numbered_cycle,
    cycle_start_format,
    yours,
    campaign,
    post_cycle_links,
    post_cycle_open,
):
    """Current phase, cycle actions and the post-cycle table."""
    name = summary.name
    if numbered_cycle and summary.cycle_limit:
        name = f"{summary.name} of {summary.cycle_limit}"
    until = ""
    if summary.next_phase and summary.cycles_until_phase is not None:
        count = summary.cycles_until_phase
        until = f"{count} cycle{pluralize(count)} until {summary.next_phase}"
    gangs = []
    for gang in post_cycle_links:
        gangs.append(
            {
                "name": gang["name"],
                "href": gang["href"],
                "sequence": ("Resume sequence" if gang["started"] else "View sequence"),
                "sequenceFor": (
                    f"{'Resume sequence' if gang['started'] else 'View sequence'}"
                    f" for {gang['name']}"
                ),
                "income": _post_cycle_income(gang),
                "actions": _post_cycle_actions(gang),
                "credits": _post_cycle_credits(gang),
            }
        )
    cycle_name = post_cycle_links[0]["cycle"] if post_cycle_links else ""
    return {
        "phase": summary.phase,
        "phaseCaption": ("Last phase" if summary.complete else "Current phase"),
        "cycleCaption": ("Last cycle" if summary.complete else "Current cycle"),
        "name": name,
        "order": summary.order,
        "dates": _cycle_dates(summary, cycle_start_format) if summary.order else None,
        "until": until,
        "actionHref": summary.action_href,
        "actionLabel": summary.action_label,
        "scheduleHref": summary.schedule_href,
        "editHref": (
            reverse("n26-cycle-editor", args=[campaign.pk, "plan"]) if yours else ""
        ),
        "phaseDescription": summary.phase_description,
        "cycleDescription": summary.cycle_description,
        "phaseEffects": (
            summary.phase_effects_props if summary.phase_effects else None
        ),
        "cycleEffects": (
            summary.cycle_effects_props if summary.cycle_effects else None
        ),
        "postCycle": (
            {
                "cycle": cycle_name,
                "expanded": post_cycle_open,
                "gangs": gangs,
                "show": f"Show {len(gangs)} gangs",
                "hide": f"Hide {len(gangs)} gangs",
                "helpLabel": "About the post-cycle sequence",
                "help": (
                    "Open a gang’s sequence to collect income and resolve "
                    "fighter actions for the cycle that just ended. Phase "
                    "entry credits are a separate payment when a gang enters "
                    "a new phase."
                ),
                "headings": [
                    "Gang",
                    "Cycle income",
                    "Fighter actions",
                    "Phase entry credits",
                ],
                "caption": f"Post-cycle sequence for {cycle_name}",
            }
            if gangs
            else None
        ),
    }
