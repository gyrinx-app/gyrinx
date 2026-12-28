"""Verify stash action-menu props and campaign-gang removal controls. The server supplies
stash action order and separators; see n26/core/test_stash_menu.py. Campaign removal
permissions are carried in the campaign-gangs island data. The sheet must keep its
stash menus after a campaign change.
"""

import json

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.models import CampaignParticipant
from n26.tests.sandbox.actions import (
    assign,
    create_wargear,
    found_campaign,
    found_gang,
)

pytestmark = pytest.mark.django_db


def menus(html, within=None):
    """Return action-menu props keyed by the control label."""
    soup = BeautifulSoup(html, "html.parser")
    root = soup.find(id=within) if within else soup
    found = {}
    for host in root.select('[data-react-name="action-menu"]'):
        props = json.loads(soup.find(id=host["data-react-props"]).string)
        found[props["label"]] = props
    sheet = root.select_one('[data-react-name="gang-sheet"]')
    if sheet:
        props = json.loads(soup.find(id=sheet["data-react-props"]).string)
        assert sheet.select_one("[data-react-name]") is None
        for group in props["stash"]:
            for line in group["lines"]:
                if menu := line["menu"]:
                    found[menu["label"]] = menu
    return found


def stash_menus(html):
    """Return stash action menus, excluding the sheet header's More actions control."""
    return {
        label: props
        for label, props in menus(html).items()
        if label.startswith("Actions for ")
    }


def drawn(props):
    """Return item labels with a separator marker before each divided group."""
    rows = []
    for item in props["items"]:
        if item["separatorBefore"]:
            rows.append("—")
        rows.append(item["label"])
    return rows


@pytest.fixture
def player():
    return User.objects.create_user("player")


@pytest.fixture
def gang(gang_type, player):
    return found_gang("The Ashen Choir", gang_type, owner=player, budget=1000)


@pytest.fixture
def stashed(gang, default_pack):
    return assign(create_wargear("Respirator", price=15), stash=gang.stash, paid=15)


class TestTheGangSheetStash:
    """Only the gang owner receives stash menus."""

    def test_the_owner_gets_one_menu_per_line_in_order(self, client, gang, stashed):
        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()

        props = menus(body)["Actions for Respirator"]
        assert drawn(props) == ["Reassign", "Refund", "—", "Sell", "—", "Delete"]
        assert (props["trigger"], props["variant"], props["align"]) == (
            "inline-chevron",
            "default",
            "end",
        )
        assert props["minWidth"] == "10rem"
        at = reverse("n26-gang", args=[gang.pk])
        assert [item["href"] for item in props["items"]] == [
            f"{at}?reassign={stashed.pk}",
            f"{at}?refund={stashed.pk}",
            f"{at}?sell={stashed.pk}",
            f"{at}?remove={stashed.pk}",
        ]
        assert [item["tone"] for item in props["items"]] == [
            "default",
            "default",
            "danger",
            "danger",
        ]
        # The fallback button supplies the accessible label before the React island
        # mounts.
        assert body.count('aria-label="Actions for Respirator"') == 1

    def test_a_reader_who_does_not_own_the_gang_gets_no_stash_menu(
        self, client, gang, stashed
    ):
        client.force_login(User.objects.create_user("reader"))
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()

        assert "Actions for Respirator" not in body
        assert not stash_menus(body)

    def test_more_lines_cost_no_more_queries(self, client, gang, stashed):
        client.force_login(gang.owner)
        address = reverse("n26-gang", args=[gang.pk])
        client.get(address)
        with CaptureQueriesContext(connection) as one:
            client.get(address)
        for name in ("Filter plugs", "Photo-goggles", "Grapnel"):
            assign(create_wargear(name, price=10), stash=gang.stash, paid=10)
        client.get(address)
        with CaptureQueriesContext(connection) as four:
            body = client.get(address).content.decode()

        assert len(stash_menus(body)) == 4
        assert len(four) <= len(one)


@pytest.fixture
def arbitrator():
    return User.objects.create_user("arbitrator")


@pytest.fixture
def campaign(campaign_type, arbitrator, gang, player):
    campaign = found_campaign("Dust Falls", campaign_type, owner=arbitrator)
    CampaignParticipant.objects.create(
        campaign=campaign, user=player, state=CampaignParticipant.State.ACCEPTED
    )
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.add_label("Allegiance", ["Loyal", "Rebel"])
        op.add_gang(gang)
    return campaign


@pytest.fixture
def rivals(campaign, gang_type, arbitrator):
    rivals = found_gang(
        "Rust Kings", gang_type, owner=User.objects.create_user("rust"), budget=1000
    )
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.add_gang(rivals)
    return rivals


class TestTheGangSheetAfterChoice:
    """A saved campaign label returns to a complete sheet with its stash menus."""

    def test_saving_a_campaign_label_returns_to_the_sheet_with_its_stash_menus(
        self, client, campaign, gang, stashed
    ):
        from n26.tests.fixtures import island_props

        client.force_login(gang.owner)
        page = BeautifulSoup(
            client.get(reverse("n26-gang", args=[gang.pk])).content, "html.parser"
        )
        url = page.find("a", {"aria-label": "Edit Allegiance"})["href"]
        fragment = client.get(url, HTTP_HX_REQUEST="true")
        props = island_props(fragment.content, "choice-workflow")
        assert props["dialog"]
        choice = props["offer"]["groups"][0]["options"][0]["key"]
        payload = {**props["values"], "thing": choice}
        response = client.post(
            props["commandHref"], payload, HTTP_ACCEPT="application/json"
        )
        assert response.status_code == 200
        assert (
            response.json()["nextUrl"]
            == reverse("n26-gang", args=[gang.pk]) + "#campaign"
        )
        body = client.get(response.json()["nextUrl"]).content.decode()
        assert BeautifulSoup(body, "html.parser").find(id="n26-gang-sheet") is not None
        menu = menus(body, within="n26-gang-sheet")["Actions for Respirator"]
        assert drawn(menu) == ["Reassign", "Refund", "—", "Sell", "—", "Delete"]


class TestTheCampaignGangs:
    """Provide removal targets only for gangs the current reader may remove."""

    def test_the_arbitrator_gets_a_remove_menu_on_every_gang(
        self, client, campaign, gang, rivals, arbitrator
    ):
        client.force_login(arbitrator)
        body = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()

        from n26.tests.fixtures import island_props

        rows = island_props(body, "campaign-gangs")["gangs"]
        assert {row["name"] for row in rows if row["removeHref"]} == {
            "The Ashen Choir",
            "Rust Kings",
        }
        row = next(row for row in rows if row["name"] == "Rust Kings")
        assert row["removeHref"] == reverse(
            "n26-campaign-remove-gang", args=[campaign.pk, rivals.pk]
        )
        assert not menus(body, within="n26-campaign-gangs")

    def test_an_owner_gets_the_menu_on_their_own_gang_alone(
        self, client, campaign, gang, rivals, player
    ):
        client.force_login(player)
        body = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()

        from n26.tests.fixtures import island_props

        rows = island_props(body, "campaign-gangs")["gangs"]
        assert {row["name"] for row in rows if row["removeHref"]} == {"The Ashen Choir"}
