"""Gang eligibility, membership receipts and the campaign gang picker."""

from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db.models import Exists, F, OuterRef, Q, Subquery
from django.http import Http404
from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.campaigns import campaign_operation, over_budget
from n26.core.confirm_page import page_owner
from n26.core.models import CampaignMembership, CampaignParticipant, Gang, LedgerEvent
from n26.core.people import person_link
from n26.core.tactics import too_many_for, too_many_tactics_sentence
from n26.core.views.campaign_commands import CampaignConflict, command_key, fingerprint


def picker_access(campaign, user):
    if campaign.archived:
        raise Http404
    if campaign.owner_id == user.pk:
        return True
    if campaign.participants.filter(
        user=user, state=CampaignParticipant.State.ACCEPTED
    ).exists():
        return False
    raise Http404


def addable_gangs(campaign, reader, arbitrating):
    """Offer active gangs owned by the reader, or by accepted players to an arbitrator.

    Order by each gang's latest ledger event, with untouched gangs last.
    """
    if arbitrating:
        owners = set(
            CampaignParticipant.objects.filter(
                campaign=campaign, state=CampaignParticipant.State.ACCEPTED
            ).values_list("user_id", flat=True)
        )
        owners.add(campaign.owner_id)
    else:
        owners = {reader.pk}

    return (
        Gang.objects.filter(owner_id__in=owners, archived=False)
        .select_related("owner", "stash")
        .annotate(
            # A correlated subquery reads one latest event per gang without grouping
            # all joined events.
            last_touched=Subquery(
                LedgerEvent.objects.filter(gang=OuterRef("pk"))
                .order_by("-created")
                .values("created")[:1]
            ),
            latest_enrolment=Subquery(
                CampaignMembership.objects.filter(gang=OuterRef("pk"))
                .order_by("-created", "-pk")
                .values("pk")[:1]
            ),
            playing_here=Exists(
                CampaignMembership.objects.filter(
                    gang=OuterRef("pk"), campaign=campaign, left__isnull=True
                )
            ),
            player_seat=Subquery(
                CampaignParticipant.objects.filter(
                    campaign=campaign,
                    user_id=OuterRef("owner_id"),
                    state=CampaignParticipant.State.ACCEPTED,
                ).values("pk")[:1]
            ),
            playing_now=Exists(
                CampaignMembership.objects.filter(
                    gang=OuterRef("pk"), left__isnull=True
                )
            ),
        )
        .order_by(F("last_touched").desc(nulls_last=True), "name")
    )


def enrolment_revision(gang, campaign):
    return fingerprint(
        gang.pk,
        gang.owner_id,
        gang.player_seat,
        gang.starting_credits,
        (campaign.budget, gang.wealth) if gang.credits_unlimited else None,
        gang.latest_enrolment,
        gang.playing_now,
    )


def picker_context(request, found, *, form=None, offering=None):
    if offering is None:
        arbitrating = picker_access(found, request.user)
        offering = addable_gangs(found, request.user, arbitrating)
    else:
        arbitrating = found.owner_id == request.user.pk
    # Render gang wealth in bulk to avoid a query per picker row.
    if arbitrating:
        # Preload owner badge data for the arbitrator's gang picker.
        offering = offering.select_related("owner__profile").prefetch_related(
            "owner__badge_grants"
        )
    badges = {}
    gangs = [
        {
            "pk": str(row.pk),
            "revision": enrolment_revision(row, found),
            "removeHref": reverse("n26-campaign-remove-gang", args=[found.pk, row.pk])
            if row.playing_here
            else "",
            "name": row.name,
            "href": reverse("n26-gang", args=[row.pk]),
            "unlimited": row.credits_unlimited,
            "budgetHref": reverse("n26-edit-gang", args=[row.pk]) + "#starting-credits"
            if row.credits_unlimited and row.owner_id == request.user.pk
            else "",
            "owner": row.owner.username,
            "owned_by": row.owner,
            "ownerLink": person_link(row.owner, badges) if arbitrating else None,
            "wealth": row.wealth,
            # Search owner names because they are visible in the arbitrator's picker.
            "search": f"{row.name} {row.owner.username}".lower(),
            "playing": row.playing_now,
        }
        for row in offering
    ]
    players = sorted({row.owner.username for row in offering})
    picker = {
        "action": reverse("n26-campaign-add-gang", args=[found.pk]),
        "campaignHref": reverse("n26-campaign", args=[found.pk]),
        "campaignName": found.name,
        "owner": page_owner(found.owner) if found.owner else None,
        "campaignsHref": reverse("n26-campaigns"),
        "createHref": reverse("n26-create-gang") if not arbitrating else "",
        "budget": found.budget,
        "csrfToken": get_token(request),
        "requestKey": str(uuid4()),
        "viewer": str(request.user.pk),
        "errors": list(form.errors.get("gang", [])) if form is not None else [],
        "gangs": [
            {key: value for key, value in row.items() if key != "owned_by"}
            for row in gangs
        ],
        # Deduplicate badge artwork across gangs with the same owner.
        "badges": badges,
        "playerOptions": [{"value": name, "label": name} for name in players]
        if len(players) > 1
        else [],
        "wealthCeiling": max((row.wealth for row in offering), default=0),
    }
    return {
        "form": form,
        "campaign": found,
        "arbitrating": arbitrating,
        "gangs": gangs,
        "picker": picker,
        "nothing_to_offer": not gangs,
    }


def join_warnings(campaign, gang):
    warnings = []
    if gang.credits_unlimited:
        warnings.append(
            f"{gang.name} uses unlimited credits. Its credit balance is not tracked. The gang owner can set a credits budget on the gang's Edit page."
        )
    if over_budget(campaign, gang):
        warnings.append(
            f"{gang.name} is over the budget. Its rating {gang.rating:,}¢, stash {gang.stash_rating:,}¢ and credits {gang.credits:,}¢ add up to {gang.wealth:,}¢. The budget is {campaign.budget:,}¢."
        )
    if too_many_for(campaign, gang):
        warnings.append(too_many_tactics_sentence(gang))
    return warnings


def gang_replay(op, gang_id, key, kind):
    """Joining and leaving are ledger events, unlike player invitations."""
    if key is None:
        return False
    try:
        receipt = (
            LedgerEvent.objects.filter(
                Q(gang_id=gang_id) | Q(campaign=op.campaign), request_key=key
            )
            .only("actor_id", "kind", "gang_id", "campaign_id")
            .first()
        )
    except ValidationError:
        # Leave an invalid identifier to the form or membership lookup.
        return False
    if receipt is None:
        return False
    if (receipt.actor_id, receipt.kind, str(receipt.gang_id), receipt.campaign_id) != (
        op.actor.pk,
        kind,
        str(gang_id),
        op.campaign.pk,
    ):
        raise CampaignConflict(
            "This save was used for a different change. Review the campaign before continuing."
        )
    return True


def enrol(request, campaign, form):
    key = command_key(request)
    with campaign_operation(campaign, actor=request.user) as op:
        arbitrating = picker_access(campaign, request.user)
        gang_id = request.POST.get("gang")
        if (
            key
            and gang_id
            and gang_replay(op, gang_id, key, LedgerEvent.Kind.JOINED_CAMPAIGN)
        ):
            # A retry can arrive after the original gang was withdrawn or archived.
            current = (
                addable_gangs(campaign, request.user, arbitrating)
                .filter(pk=gang_id, playing_here=True)
                .first()
            )
            if current is None:
                return (
                    "The gang joined this campaign earlier and has since left or become unavailable.",
                    [],
                )
            return f"{current.name} joined {campaign.name}.", join_warnings(
                campaign, current
            )
        if not form.is_valid():
            return None
        gang = form.cleaned_data["gang"]
        # A join in another campaign may have won the race since validation.
        # Lock first, then read eligibility and membership together.
        Gang.objects.select_for_update(no_key=True).only("pk").filter(
            pk=gang.pk
        ).first()
        fresh = (
            addable_gangs(campaign, request.user, arbitrating)
            .filter(pk=gang.pk)
            .first()
        )
        if not fresh:
            raise CampaignConflict(
                "This gang is no longer available. Review the list before choosing another."
            )
        if key and (
            fresh.playing_now
            or request.POST.get("revision") != enrolment_revision(fresh, campaign)
        ):
            raise CampaignConflict(
                "The gang or campaign has changed. Review the list before adding it."
            )
        op.add_gang(fresh, request_key=key)
        fresh.refresh_from_db()
        return f"{fresh.name} joined {campaign.name}.", join_warnings(campaign, fresh)
