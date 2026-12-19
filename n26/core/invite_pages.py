"""The campaign roster and the two entry points for invitations."""

from uuid import uuid4

from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.dateformat import format as date_format

from n26.core.models import CampaignParticipant
from n26.core.people import person_link


def _text(form, name):
    field = form[name]
    value = field.value()
    return {
        "label": field.label,
        "description": field.help_text,
        "errors": list(field.errors),
        "value": "" if value is None else str(value),
    }


def invite_page(request, person, form, options, existing):
    """Campaign choice and message for inviting one person."""
    return {
        "action": reverse("n26-invite-user", args=[person.username]),
        "homeUrl": reverse("n26-dashboard"),
        "requestKey": str(uuid4()),
        "viewer": str(request.user.pk),
        "user": str(person.pk),
        "cancelUrl": reverse("user-profile", args=[person.username]),
        "csrfToken": get_token(request),
        "submitLabel": "Invite" if options else "",
        "errors": list(form.non_field_errors()),
        "username": person.username,
        "campaign": {
            "label": form["campaign"].label,
            "errors": list(form["campaign"].errors),
            "value": str(form["campaign"].value() or ""),
            "options": [
                {"value": option["value"], "label": option["label"]}
                for option in options
            ],
        },
        "message": _text(form, "message"),
        "existing": existing,
        "emptyTitle": "" if options else "No campaigns available",
        "emptyBody": (
            ""
            if options
            else (
                f"You have no active campaigns available to invite "
                f"{person.username} to."
            )
        ),
    }


_PLAYER_STATE = {
    CampaignParticipant.State.ACCEPTED: ("Accepted", "green"),
    CampaignParticipant.State.DECLINED: ("Declined", "ink"),
}


def _state(state):
    label, color = _PLAYER_STATE.get(state, ("Invited", "orange"))
    return {"label": label, "color": color}


def add_player_page(request, campaign, *, players, people, query, asking, removing):
    """Players already in the campaign, and the accounts a search found."""
    badges = {}
    asked = {
        player.user_id
        for player in players
        if player.state != CampaignParticipant.State.DECLINED
    }
    found = [
        {
            "id": str(person.pk),
            "person": person_link(person, badges),
            "note": "Already asked" if person.pk in asked else "",
        }
        for person in people
    ]
    return {
        "action": reverse("n26-campaign-add-player", args=[campaign.pk]),
        "csrfToken": get_token(request),
        "query": query,
        "viewer": str(request.user.pk),
        "removing": removing,
        "badges": badges,
        "players": [
            {
                "id": str(player.user_id),
                "person": person_link(player.user, badges),
                "state": _state(player.state),
                "removeHref": reverse(
                    "n26-campaign-remove-player",
                    args=[campaign.pk, player.user_id],
                ),
            }
            for player in players
        ],
        "people": found,
        "empty": "" if players else "Nobody yet.",
        "result": (
            "Type a username to search."
            if not query
            else ""
            if found
            else "No users match that name."
        ),
        "asking": (
            None
            if asking is None
            else {
                "id": str(asking.pk),
                "requestKey": str(uuid4()),
                "name": asking.username,
                "title": f"Invite {asking.username}",
                "lead": "This will send a notification. They can accept or decline.",
            }
        ),
    }


def invitation_revision(invitation):
    """A declined invitation can be offered again with the same participant ID."""
    return f"{invitation.pk}:{date_format(invitation.modified, 'U.u')}"


def invitation_rows(invitations, badges):
    """Share each reply's key and revision with the HTML fallback."""
    rows = []
    for invitation in invitations:
        invitation.answer_request_key = str(uuid4())
        invitation.answer_revision = invitation_revision(invitation)
        rows.append(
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
                "requestKey": invitation.answer_request_key,
                "revision": invitation.answer_revision,
            }
        )
    return rows


def invitation_panel(request, invitations, *, campaign=False):
    badges = {}
    return {
        "invitations": invitation_rows(invitations, badges),
        "badges": badges,
        "csrfToken": get_token(request) if invitations else "",
        "returnHref": request.get_full_path(),
        "campaign": campaign,
    }
