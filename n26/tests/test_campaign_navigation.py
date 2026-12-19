"""The app menu leads to campaigns and their pages link back to the current one."""

import json

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core.campaigns import campaign_operation
from n26.core.cycle_display import schedule_url
from n26.flags import CYCLE_TRACKING
from n26.tests.sandbox.actions import found_campaign

pytestmark = pytest.mark.django_db


def header_switcher(response):
    assert response.status_code == 200
    page = BeautifulSoup(response.content, "html.parser")
    host = page.select_one('header.n26-site-nav [data-react-name="quick-switcher"]')
    assert host is not None
    return json.loads(page.find(id=host["data-react-props"]).string)


def test_the_home_menu_offers_campaigns(client):
    client.force_login(User.objects.create_user("menu-reviewer"))
    places = header_switcher(client.get(reverse("n26-dashboard")))
    assert places["menuLabel"] == "Go to another page"
    hrefs = {item["label"]: item["href"] for item in places["items"]}
    assert hrefs["Home"] == reverse("n26-dashboard")
    assert hrefs["Gangs"] == reverse("n26-gangs")
    assert hrefs["Campaigns"] == reverse("n26-campaigns")


@pytest.fixture
def campaign(campaign_type):
    FeatureFlag.objects.create(
        slug=CYCLE_TRACKING, name="Campaign cycles", availability=Availability.EVERYONE
    )
    owner = User.objects.create_user("arbitrator")
    return found_campaign("Dust Falls", campaign_type, owner=owner)


@pytest.mark.parametrize(
    "route", ["n26-campaign-schedule", "n26-campaign-log", "n26-campaign-battles"]
)
def test_campaign_pages_keep_the_link_back_to_the_campaign(client, campaign, route):
    client.force_login(campaign.owner)
    switcher = header_switcher(client.get(reverse(route, args=[campaign.pk])))
    assert switcher["label"] == campaign.name
    assert (
        switcher["href"]
        == switcher["current"]
        == reverse("n26-campaign", args=[campaign.pk])
    )
    assert switcher["hotkey"] == "f"


def test_the_schedule_offers_the_readers_campaigns_and_the_one_being_read(
    client, campaign, campaign_type
):
    reader = User.objects.create_user("reader")
    mine = found_campaign("Ash Gates", campaign_type, owner=reader)
    joined = found_campaign("Sump City", campaign_type, owner=campaign.owner)
    pending = found_campaign("North Wall", campaign_type, owner=campaign.owner)
    for other in (joined, pending):
        with campaign_operation(other, actor=campaign.owner) as op:
            op.invite(reader)
    with campaign_operation(joined, actor=reader) as op:
        op.answer_invitation(reader, accepted=True)

    client.force_login(reader)
    switcher = header_switcher(client.get(schedule_url(campaign)))
    assert {item["label"] for item in switcher["items"]} == {
        campaign.name,
        mine.name,
        joined.name,
    }


def test_schedule_queries_stay_flat_with_more_campaigns(
    client, campaign, campaign_type
):
    client.force_login(campaign.owner)
    url = schedule_url(campaign)
    client.get(url)  # Warm the template and permission caches.
    with CaptureQueriesContext(connection) as before:
        first = client.get(url)
    for index in range(5):
        found_campaign(f"Campaign {index}", campaign_type, owner=campaign.owner)
    with CaptureQueriesContext(connection) as after:
        second = client.get(url)
    assert len(header_switcher(first)["items"]) == 1
    assert len(header_switcher(second)["items"]) == 6
    assert len(after) <= len(before)
