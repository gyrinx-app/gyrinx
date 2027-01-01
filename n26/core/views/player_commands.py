"""Campaign invitations and removal confirmations shared by the player pages."""

from uuid import uuid4

from django import forms
from django.contrib.auth.models import User
from django.db.models import F, FilteredRelation, Q
from django.shortcuts import get_object_or_404

from n26.core.campaigns import campaign_operation
from n26.core.confirm_page import remove_player_page
from n26.core.models import CampaignEvent, CampaignParticipant
from n26.core.operations import Refusal
from n26.core.views.campaign_commands import (
    CampaignConflict,
    check_owner,
    command_key,
    fingerprint,
    replayed,
    with_agreement_ids,
)


class InvitationMessageForm(forms.Form):
    message = forms.CharField(
        required=False,
        label="Message",
        help_text="Optional. Sent with the invitation.",
        widget=forms.Textarea(attrs={"rows": 3}),
    )


def account_id(value):
    try:
        key = int(value)
    except TypeError, ValueError:
        return None
    return key if 0 < key <= 2**31 - 1 else None


def send_invitation(request, campaign, user_id, message, *, username=None):
    key = command_key(request)
    digest = fingerprint(CampaignEvent.Kind.INVITED, user_id, message)
    with campaign_operation(campaign, actor=request.user) as op:
        check_owner(op)
        if replayed(op, key, digest):
            return "Invitation sent."
        person = User.objects.filter(pk=user_id, is_active=True).first()
        if person is None:
            raise Refusal("That account no longer exists.")
        if username is not None and person.username != username:
            raise Refusal("Check the account before sending an invitation.")
        if (
            campaign.participants.filter(user=person)
            .exclude(state=CampaignParticipant.State.DECLINED)
            .exists()
        ):
            raise Refusal(f"{person.username} has already been invited or is playing.")
        op.invite(person, message=message, command_digest=digest if key else None)
        return f"Invited {person.username}."


def _memberships(campaign, player):
    # A membership has at most one open agreement. Use the same IDs for the
    # warning and the revision, even if an alliance changes during the GET.
    return list(
        campaign.memberships.filter(left__isnull=True, gang__owner=player.user_id)
        .alias(active=FilteredRelation("agreements", condition=Q(agreements__ended="")))
        .annotate(agreement_id=F("active__pk"))
        .select_related("gang")
        .order_by("gang__name", "pk")
    )


def _revision(player, memberships, *, with_gangs=True):
    revision = fingerprint(
        player.pk,
        player.modified,
        player.state,
        [(m.pk, m.gang_id, m.gang.name) for m in memberships],
    )
    if not with_gangs:
        return revision
    return with_agreement_ids(
        revision, [m.agreement_id for m in memberships if m.agreement_id]
    )


def removal_page(request, campaign, player):
    memberships = _memberships(campaign, player)
    revision = _revision(player, memberships)
    page = remove_player_page(request, campaign, player, memberships)
    page["command"] = {
        "requestKey": str(uuid4()),
        "viewer": str(request.user.pk),
        "revision": revision,
    }
    return page


def remove_participant(request, campaign, user_id):
    key = command_key(request)
    choice = request.POST.get("gangs", "keep")
    revision = request.POST.get("revision", "")
    digest = fingerprint(CampaignEvent.Kind.PLAYER_REMOVED, user_id, choice, revision)
    with campaign_operation(campaign, actor=request.user) as op:
        check_owner(op)
        if replayed(op, key, digest):
            return "Player removed."
        players = campaign.participants.select_related("user")
        if key:
            player = players.filter(user_id=user_id).first()
            # Keeping the gangs leaves their agreements intact.
            with_gangs = choice == "remove"
            submitted = revision if with_gangs else revision.partition(":")[0]
            if player is None or submitted != _revision(
                player, _memberships(campaign, player), with_gangs=with_gangs
            ):
                raise CampaignConflict(
                    "The player or their gangs have changed. Check the latest details before removing them."
                )
        else:
            player = get_object_or_404(players, user_id=user_id)
        if choice not in ("keep", "remove"):
            raise Refusal("Choose whether to keep or remove the gangs.")
        name = player.user.username
        removed = op.remove_player(
            player,
            with_gangs=choice == "remove",
            command_digest=digest if key else None,
        )
        if removed is None:
            return f"{name} is no longer in {campaign.name}."
        if removed:
            gangs = "gangs" if len(removed) > 1 else "gang"
            return f"Removed {name} and their {gangs} from {campaign.name}."
        return f"Removed {name}."
