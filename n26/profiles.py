"""N26's reader for the platform-owned public account page.

Non-archived gang names, types and wealth are public. Campaigns require a
signed-in reader, matching their detail pages.
"""

from django.db.models import Count, F, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.urls import reverse

from gyrinx.accounts.public_profiles import (
    ProfileAction,
    ProfileSection,
    ProfileSource,
    register_profile_source,
)
from gyrinx.accounts.public_profiles import (
    profile_person as profile_person,
)
from gyrinx.accounts.public_profiles import (
    profile_redirect as profile_redirect,
)
from n26.core.listing_display import gang_row
from n26.core.models import Campaign, CampaignMembership, Gang, Miniature
from n26.core.status import Status

__all__ = ["profile_person", "profile_redirect"]


def sections(person, request):
    viewer = request.user

    membership = CampaignMembership.objects.filter(
        gang_id=OuterRef("pk"),
        left__isnull=True,
        campaign__in=Campaign.objects.involving(viewer).filter(archived=False),
    ).order_by("pk")
    living = (
        Miniature.objects.filter(
            membership__gang=OuterRef("pk"), membership__archived=False
        )
        .exclude(status=Status.DEAD)
        .order_by()
        .values("membership__gang")
        .annotate(count=Count("pk"))
        .values("count")
    )

    gangs = (
        Gang.objects.filter(owner=person, archived=False)
        .select_related("gang_type", "stash")
        .annotate(
            model_count=Coalesce(Subquery(living), 0),
            profile_wealth=F("rating") + F("credits") + Coalesce(F("stash__rating"), 0),
            visible_campaign=Subquery(membership.values("campaign__name")[:1]),
            visible_campaign_id=Subquery(membership.values("campaign_id")[:1]),
        )
    )

    def profile_gang(gang):
        gang.campaign_name = gang.visible_campaign or ""
        gang.campaign_href = (
            reverse("n26-campaign", args=[gang.visible_campaign_id])
            if gang.visible_campaign_id
            else ""
        )
        return gang_row(gang, owner="")

    def campaign_row(campaign):
        return {
            "href": reverse("n26-campaign", args=[campaign.pk]),
            "detail": campaign.campaign_type.name,
            "state": campaign.get_status_display(),
        }

    own = viewer.is_authenticated and viewer.pk == person.pk
    result = [
        ProfileSection(
            "Gangs",
            gangs,
            profile_gang,
            "No gangs yet.",
            reverse("n26-create-gang") if own else "",
            "gang",
            ("gang_type__name", "visible_campaign"),
        )
    ]
    if viewer.is_authenticated:
        result.append(
            ProfileSection(
                "Campaigns",
                Campaign.objects.involving(person)
                .filter(archived=False)
                .select_related("campaign_type"),
                campaign_row,
                "No campaigns yet.",
                reverse("n26-create-campaign") if own else "",
                "campaign",
            )
        )
    return tuple(result)


def actions(person, request) -> tuple[ProfileAction, ...]:
    from n26.core.views.profiles import _owned_campaigns

    viewer = request.user
    if (
        viewer.is_authenticated
        and viewer.pk != person.pk
        and _owned_campaigns(viewer, person).exists()
    ):
        return (
            ProfileAction(
                "Invite to campaign", reverse("n26-invite-user", args=[person.username])
            ),
        )
    return ()


register_profile_source(ProfileSource("n26", sections, actions))
