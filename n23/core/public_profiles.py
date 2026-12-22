"""N23 records visible on a shared public account page."""

from django.db.models import (
    Case,
    CharField,
    Count,
    Exists,
    F,
    OuterRef,
    Q,
    Subquery,
    When,
)
from django.db.models.functions import Coalesce
from django.urls import reverse

from gyrinx.accounts.public_profiles import (
    ProfileSection,
    ProfileSource,
    register_profile_source,
)
from gyrinx.svg_tree import svg_tree
from n23.core.models import ListFighter
from n23.core.models.campaign import Campaign
from n23.core.models.list import List
from n23.core.models.pack import CustomContentPack
from n23.core.templatetags.color_tags import house_icon


def sections(person, request):
    viewer = request.user
    own = viewer.is_authenticated and viewer.pk == person.pk
    living = (
        ListFighter.objects.filter(
            list=OuterRef("pk"), archived=False, content_fighter__is_stash=False
        )
        .exclude(injury_state="dead")
        .order_by()
        .values("list")
        .annotate(count=Count("pk"))
        .values("count")
    )
    gangs = (
        List.objects.filter(
            owner=person,
            archived=False,
            status__in=(List.LIST_BUILDING, List.CAMPAIGN_MODE),
        )
        .select_related("content_house", "campaign")
        .annotate(
            profile_wealth=F("rating_current")
            + F("credits_current")
            + F("stash_current"),
            model_count=Coalesce(Subquery(living), 0),
        )
        .order_by("name", "pk")
    )

    if not own:
        gangs = gangs.filter(public=True)
    visible = Q(campaign__public=True)
    if own:
        visible = Q(campaign__isnull=False)
    elif viewer.is_authenticated:
        shared = Campaign.objects.filter(
            Q(lists__owner=viewer) | Q(admins=viewer), pk=OuterRef("campaign_id")
        )
        visible |= Q(campaign__owner=viewer) | Q(Exists(shared))
    gangs = gangs.annotate(
        visible_campaign=Case(
            When(visible & Q(campaign__archived=False), then=F("campaign__name")),
            output_field=CharField(),
        )
    )
    icons = {}

    def gang_row(gang):
        if gang.content_house_id not in icons:
            icons[gang.content_house_id] = svg_tree(str(house_icon(gang.content_house)))
        return {
            "href": reverse("core:list", args=[gang.pk]),
            "type": gang.content_house_name
            + (" · Unlisted" if not gang.public else ""),
            "colour": gang.theme_color,
            "artwork": icons[gang.content_house_id],
            "campaignName": gang.visible_campaign or "",
            "campaignHref": reverse("core:campaign", args=[gang.campaign_id])
            if gang.visible_campaign
            else "",
            "models": gang.model_count,
            "rating": gang.rating_current,
            "credits": gang.credits_current,
            "equipment": gang.stash_current,
            "wealth": gang.wealth_current,
        }

    campaigns = Campaign.objects.filter(owner=person, archived=False)
    packs = CustomContentPack.objects.filter(owner=person, archived=False)
    if not own:
        campaigns = campaigns.filter(public=True)
        packs = packs.filter(listed=True)

    def campaign_row(campaign):
        return {
            "href": reverse("core:campaign", args=[campaign.pk]),
            "state": campaign.get_status_display(),
            "stars": campaign.star_count,
        }

    def pack_row(pack):
        return {
            "href": reverse("core:pack", args=[pack.pk]),
            "state": "Listed" if pack.listed else "Unlisted",
        }

    return (
        ProfileSection(
            "Campaign Gangs",
            gangs.filter(status=List.CAMPAIGN_MODE),
            gang_row,
            "No campaign gangs yet.",
            kind="gang",
            search_fields=("content_house__name", "visible_campaign"),
        ),
        ProfileSection(
            "Campaigns",
            campaigns.annotate(star_count=Count("starred_by", distinct=True)),
            campaign_row,
            "No campaigns yet.",
            reverse("core:campaigns-new") if own else "",
            "campaign",
        ),
        ProfileSection(
            "Lists",
            gangs.filter(status=List.LIST_BUILDING),
            gang_row,
            "No lists yet.",
            reverse("core:lists-new") if own else "",
            "gang",
            ("content_house__name",),
        ),
        ProfileSection(
            "Content Packs",
            packs,
            pack_row,
            "No content packs yet.",
            reverse("core:packs-new") if own else "",
        ),
    )


register_profile_source(ProfileSource("n23", sections))
