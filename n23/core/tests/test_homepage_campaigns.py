"""Who the homepage shows in the campaign and campaign-gang columns."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from n23.core.models.campaign import Campaign
from n23.core.models.list import List


def _home(client, **params):
    response = client.get(reverse("core:index"), params)
    assert response.status_code == 200
    return response


def _ids(rows):
    return sorted(row.id for row in rows)


@pytest.mark.django_db
def test_homepage_campaign_membership(
    client, user, make_user, make_list, make_campaign
):
    """Lists, campaign gangs, and campaigns land in different columns.

    A campaign is included when the user owns it or has a gang in it, including
    a private campaign and one that has not started. A public campaign the user
    neither owns nor plays in is left out. Two gangs in one campaign must not
    list that campaign twice. A pre-campaign gang, and a gang owned by someone
    else, stay out of the gang column.
    """
    building = make_list("Yard list")
    active = make_campaign("Ash Wastes", status=Campaign.IN_PROGRESS, public=False)
    gang = make_list("Ash gang", status=List.CAMPAIGN_MODE, campaign=active)
    second = make_list("Ash gang two", status=List.CAMPAIGN_MODE, campaign=active)
    pre = make_campaign("Still recruiting", status=Campaign.PRE_CAMPAIGN)
    make_list("Not started", status=List.CAMPAIGN_MODE, campaign=pre)

    other = make_user("other", "password")
    participated = make_campaign(
        "Their war",
        owner=other,
        status=Campaign.IN_PROGRESS,
        public=False,
    )
    visiting = make_list(
        "Visiting gang", status=List.CAMPAIGN_MODE, campaign=participated
    )
    make_list(
        "Their gang",
        owner=other,
        status=List.CAMPAIGN_MODE,
        campaign=active,
    )
    make_campaign(
        "Open table",
        owner=other,
        status=Campaign.IN_PROGRESS,
        public=True,
    )

    client.force_login(user)
    response = _home(client)

    assert _ids(response.context["lists"]) == _ids([building])
    assert _ids(response.context["campaign_gangs"]) == _ids([gang, second, visiting])
    assert _ids(response.context["campaigns"]) == _ids([active, pre, participated])


@pytest.mark.django_db
def test_homepage_excludes_archived_campaigns_and_gangs(
    client, user, make_user, make_list, make_campaign
):
    """Archived campaigns and gangs are hidden, including ones the user plays in."""
    active = make_campaign("Live season", status=Campaign.IN_PROGRESS)
    active_gang = make_list("Live gang", status=List.CAMPAIGN_MODE, campaign=active)
    shelved = make_campaign(
        "Shelved season", status=Campaign.IN_PROGRESS, archived=True
    )
    make_list("Shelved gang", status=List.CAMPAIGN_MODE, campaign=shelved)
    make_list(
        "Retired gang",
        status=List.CAMPAIGN_MODE,
        campaign=active,
        archived=True,
    )
    other = make_user("other", "password")
    theirs = make_campaign(
        "Their shelved",
        owner=other,
        status=Campaign.IN_PROGRESS,
        archived=True,
    )
    make_list("Visiting shelved", status=List.CAMPAIGN_MODE, campaign=theirs)

    client.force_login(user)
    response = _home(client)

    assert _ids(response.context["campaigns"]) == _ids([active])
    assert _ids(response.context["campaign_gangs"]) == _ids([active_gang])


@pytest.mark.django_db
def test_homepage_search_filters_gangs_and_campaigns_independently(
    client, user, make_list, make_campaign
):
    """q_gangs and q_campaigns each filter one column and leave the other alone.

    The gang query is a word that appears only on the gang. q_gangs also
    searches the campaign name, so a shared word would still match after the
    gang name was dropped from that search.
    """
    alpha = make_campaign("Alpha Campaign", status=Campaign.IN_PROGRESS)
    beta = make_campaign("Beta Campaign", status=Campaign.IN_PROGRESS)
    red = make_list("Red Gang", status=List.CAMPAIGN_MODE, campaign=alpha)
    blue = make_list("Blue Gang", status=List.CAMPAIGN_MODE, campaign=beta)
    client.force_login(user)

    gangs = _home(client, q_gangs="Red")
    assert _ids(gangs.context["campaign_gangs"]) == _ids([red])
    assert _ids(gangs.context["campaigns"]) == _ids([alpha, beta])
    assert gangs.context["search_gangs_query"] == "Red"
    assert gangs.context["search_campaigns_query"] is None

    missed_gangs = _home(client, q_gangs="Nonexistent")
    assert list(missed_gangs.context["campaign_gangs"]) == []
    assert _ids(missed_gangs.context["campaigns"]) == _ids([alpha, beta])
    assert missed_gangs.context["search_gangs_query"] == "Nonexistent"

    camps = _home(client, q_campaigns="Alpha")
    assert _ids(camps.context["campaigns"]) == _ids([alpha])
    assert _ids(camps.context["campaign_gangs"]) == _ids([red, blue])
    assert camps.context["search_campaigns_query"] == "Alpha"

    missed_camps = _home(client, q_campaigns="Nonexistent")
    assert list(missed_camps.context["campaigns"]) == []
    assert _ids(missed_camps.context["campaign_gangs"]) == _ids([red, blue])
    assert missed_camps.context["search_campaigns_query"] == "Nonexistent"


@pytest.mark.django_db
def test_homepage_hides_campaigns_from_anonymous(
    client, make_user, make_list, make_campaign
):
    """A logged-out visitor does not receive another player's lists or campaigns."""
    owner = make_user("owner", "password")
    campaign = make_campaign(
        "Public season",
        owner=owner,
        status=Campaign.IN_PROGRESS,
        public=True,
    )
    make_list(
        "Public gang",
        owner=owner,
        status=List.CAMPAIGN_MODE,
        campaign=campaign,
    )
    make_list("Public list", owner=owner)

    response = _home(client)
    assert list(response.context["lists"]) == []
    assert list(response.context["campaign_gangs"]) == []
    assert list(response.context["campaigns"]) == []


@pytest.mark.django_db
def test_homepage_shows_five_newest_campaigns(client, user, make_campaign, make_list):
    """The campaign column is the five most recently edited campaigns, newest first.

    Edit order is the reverse of creation order. Campaign.Meta.ordering is
    `-created`, so dropping `order_by("-modified")` returns a different five.
    Two gangs on the most recently edited campaign must not take two slots.
    """
    now = timezone.now()
    campaigns = []
    for index in range(6):
        campaign = make_campaign(f"Season {index}", status=Campaign.IN_PROGRESS)
        # index 0 is created first and edited most recently.
        Campaign.objects.filter(pk=campaign.pk).update(
            modified=now - timedelta(days=index + 1)
        )
        campaigns.append(campaign)
    newest_edited = campaigns[0]
    make_list("First gang", status=List.CAMPAIGN_MODE, campaign=newest_edited)
    make_list("Second gang", status=List.CAMPAIGN_MODE, campaign=newest_edited)

    client.force_login(user)
    shown = list(_home(client).context["campaigns"])
    assert [campaign.id for campaign in shown] == [
        campaign.id for campaign in campaigns[:5]
    ]
