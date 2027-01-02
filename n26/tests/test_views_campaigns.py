"""Verify campaign pages, permissions, invitations, membership, history and query growth
through their HTTP endpoints. Platform-specific fixtures and account settings belong in
this test tree.
"""

import re
from datetime import date

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse

from n26.core.models import (
    Battle,
    Campaign,
    CampaignEvent,
    CampaignMembership,
    CampaignParticipant,
)
from n26.core.views.campaigns import BATTLES_ON_THE_PAGE, LOG_ON_THE_PAGE
from n26.library.authoring import create_wargear
from n26.tests.fixtures import island_props
from n26.tests.sandbox.actions import assign, found_campaign, found_gang, hire

pytestmark = pytest.mark.django_db


@pytest.fixture
def arbitrator(client):
    person = User.objects.create_user("arbitrator")
    client.force_login(person)
    return person


@pytest.fixture
def campaign(arbitrator, campaign_type):
    return found_campaign("Dust Falls", campaign_type, owner=arbitrator, budget=1000)


def founding(campaign_type, **fields):

    return {
        "name": "Dust Falls",
        "budget": "1000",
        "summary": "",
        "campaign_type": str(campaign_type.pk),
        **fields,
    }


def seat(campaign, user):
    """Invite the user and accept, making their gangs eligible for campaign addition."""
    from n26.core.campaigns import campaign_operation

    with campaign_operation(campaign, actor=campaign.owner) as act:
        act.invite(user)
    with campaign_operation(campaign, actor=user) as act:
        act.answer_invitation(user, accepted=True)


#: Campaign addresses that work without child rows. Check removal endpoints separately
#: with their required fixtures.
def addresses(campaign):
    return [
        "/n26/campaigns/",
        "/n26/campaigns/new/",
        f"/n26/campaigns/{campaign.pk}/",
        f"/n26/campaigns/{campaign.pk}/edit/",
        f"/n26/campaigns/{campaign.pk}/archive/",
        f"/n26/campaigns/{campaign.pk}/gangs/add/",
        f"/n26/campaigns/{campaign.pk}/players/add/",
        f"/n26/campaigns/{campaign.pk}/battles/new/",
        f"/n26/campaigns/{campaign.pk}/rolls/new/",
    ]


class TestWhoReachesCampaignsAtAll:
    def test_the_arbitrator_reaches_every_page(self, client, campaign):
        for address in addresses(campaign):
            assert client.get(address).status_code == 200, address

    def test_a_visitor_is_asked_to_sign_in(self, client, campaign):
        client.logout()
        for address in addresses(campaign):
            response = client.get(address)
            assert response.status_code == 302, address
            assert "/accounts/login/" in response["Location"], address


class TestTheDashboardTab:
    """List the reader's owned and accepted campaigns on the home page."""

    def test_a_reader_with_it_gets_their_campaigns(
        self, client, arbitrator, campaign_type
    ):
        found_campaign("Dust Falls", campaign_type, owner=arbitrator)
        body = client.get("/n26/").content.decode()

        assert "Dust Falls" in body
        assert "/n26/campaigns/new/" in body

    def test_it_leaves_out_a_campaign_the_reader_has_no_place_in(
        self, client, arbitrator, campaign_type
    ):
        found_campaign(
            "Not Yours", campaign_type, owner=User.objects.create_user("someone-else")
        )
        assert "Not Yours" not in client.get("/n26/").content.decode()


class TestSearchingTheList:
    """Filter the campaign list by the submitted query."""

    def test_it_narrows_to_what_was_asked_for(self, client, arbitrator, campaign_type):
        found_campaign("Dust Falls", campaign_type, owner=arbitrator)
        found_campaign("Sump City Nights", campaign_type, owner=arbitrator)

        body = client.get("/n26/campaigns/?q=dust").content.decode()

        assert "Dust Falls" in body
        assert "Sump City Nights" not in body

    def test_a_query_that_matches_nothing_says_so(
        self, client, arbitrator, campaign_type
    ):
        found_campaign("Dust Falls", campaign_type, owner=arbitrator)
        assert "No campaigns match that" in (
            client.get("/n26/campaigns/?q=zzzz").content.decode()
        )


class TestALongList:
    """Render pagination controls when campaigns span more than one page."""

    @pytest.fixture(autouse=True)
    def _type(self, campaign_type):
        self.campaign_type = campaign_type

    def _many(self, arbitrator, count):
        from n26.core.views.campaigns import CAMPAIGNS_PER_PAGE

        return [
            found_campaign(f"Campaign {n:03}", self.campaign_type, owner=arbitrator)
            for n in range(count)
        ], CAMPAIGNS_PER_PAGE

    def test_a_short_list_draws_no_pager(self, client, arbitrator):
        found_campaign("Only One", self.campaign_type, owner=arbitrator)
        assert client.get("/n26/campaigns/").context["pages"] is None

    def test_a_long_list_can_be_turned(self, client, arbitrator):
        _, per_page = self._many(arbitrator, 30)

        first = client.get("/n26/campaigns/")
        assert len(first.context["page"].object_list) == per_page

        onward = first.context["pages"]["next"]
        assert onward, "no way off the first page"

        # Follow the returned pagination link.
        second = client.get(f"/n26/campaigns/{onward}")
        names = {row.name for row in second.context["page"].object_list}
        assert names, "the second page is empty"
        assert names.isdisjoint({row.name for row in first.context["page"].object_list})

    def test_the_pager_is_drawn_where_there_is_one(self, client, arbitrator):
        """Verify pagination in markup as well as response context."""
        self._many(arbitrator, 30)
        assert "page=2" in client.get("/n26/campaigns/").content.decode()


class TestSettingOneUp:
    def test_it_creates_a_campaign_and_lands_on_its_page(
        self, client, arbitrator, campaign_type
    ):
        response = client.post("/n26/campaigns/new/", founding(campaign_type))
        made = Campaign.objects.get(name="Dust Falls")
        assert made.owner == arbitrator
        assert made.budget == 1000
        assert made.campaign_type == campaign_type
        assert response.status_code == 302
        assert response["Location"] == f"/n26/campaigns/{made.pk}/"

    def test_founding_gives_it_a_pack_and_an_additions_type(
        self, client, arbitrator, campaign_type
    ):
        """Create the arbitrator-owned pack and an empty additions type named for the
        campaign.
        """
        client.post("/n26/campaigns/new/", founding(campaign_type))
        made = Campaign.objects.get(name="Dust Falls")
        assert made.pack.owner == arbitrator
        assert made.additions.pack == made.pack
        assert made.additions.name == "Dust Falls"
        assert made.additions.built_ins is None

    def test_the_form_offers_the_types_a_campaign_can_be_founded_on(
        self, client, arbitrator, campaign_type, campaign
    ):
        """Exclude campaign additions from the system campaign-type picker."""
        response = client.get("/n26/campaigns/new/")
        options = island_props(response.content, "campaign-form")["campaignType"][
            "options"
        ]
        available = {option["pk"] for option in options}
        assert str(campaign_type.pk) in available
        assert str(campaign.additions_id) not in available

    def test_each_card_says_what_founding_on_the_type_gives(
        self, client, arbitrator, default_pack
    ):
        """Summarise asset ownership and starting grants on each campaign-type card."""
        from django.apps import apps

        from n26.library.core_campaign import seed_core_campaign

        seed_core_campaign(apps)

        body = client.get("/n26/campaigns/new/").content.decode()
        assert "Territory campaign" in body
        assert "gangs fight for control of Territory" in body
        assert "Each gang has its own settlement." in body
        assert "Each Territory is held by one gang at a time." in body
        assert (
            "Every gang starts with Reputation at 1, one Settlement and Income at 0."
            in body
        )

    def test_a_campaign_wide_rule_is_drawn_on_the_card(
        self, client, arbitrator, campaign_type
    ):
        """Show type modifiers even without built-ins; omit a starting-grants sentence when
        there are none.
        """
        from n26.library.authoring import (
            create_rule,
            ef_adds,
            modifier,
            targets_gang,
        )

        modifier(
            "Everyone is wanted",
            targets_gang(),
            ef_adds(create_rule("Wanted")),
            attach_to=campaign_type,
        )

        body = client.get("/n26/campaigns/new/").content.decode()
        assert "Wanted" in body
        assert "Every gang starts with" not in body

    def test_a_campaign_without_a_type_is_refused(
        self, client, arbitrator, campaign_type
    ):
        response = client.post(
            "/n26/campaigns/new/", {**founding(campaign_type), "campaign_type": ""}
        )
        assert response.status_code == 200
        assert "Select a campaign type." in response.content.decode()
        assert not Campaign.objects.exists()

    def test_the_page_names_the_type(self, client, campaign):

        body = client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()
        assert "Territory campaign" in body
        assert "Arbitrator:" not in body
        assert "Campaign type" not in body

    def test_the_form_opens_with_a_thousand_credit_budget(self, client, arbitrator):
        response = client.get("/n26/campaigns/new/")
        assert response.context["form"]["budget"].value() == 1000
        props = island_props(response.content, "campaign-form")
        assert props["budget"]["value"] == "1000"
        assert (
            props["budget"]["description"]
            == "Available credits for hiring and equipping the gang."
        )
        assert not response.context["form"].fields["summary"].help_text
        assert not props["summary"]["description"]

    def test_a_blank_budget_means_no_limit_rather_than_zero(
        self, client, arbitrator, campaign_type
    ):
        """Clearing the budget default means no agreed limit, represented by None rather
        than zero.
        """
        client.post(
            "/n26/campaigns/new/",
            founding(campaign_type, name="Open House", budget=""),
        )
        assert Campaign.objects.get(name="Open House").budget is None

    def test_a_nameless_campaign_is_refused(self, client, arbitrator, campaign_type):
        response = client.post("/n26/campaigns/new/", founding(campaign_type, name=""))
        assert response.status_code == 200
        assert not Campaign.objects.exists()


class TestSomebodyElsesCampaign:
    """Signed-in readers can view active campaigns. Management endpoints and controls
    remain restricted to the arbitrator; unauthorised edits return 404.
    """

    @pytest.fixture
    def theirs(self, campaign_type):
        return found_campaign(
            "Not Yours", campaign_type, owner=User.objects.create_user("someone-else")
        )

    def test_it_is_readable(self, client, arbitrator, theirs):
        response = client.get(f"/n26/campaigns/{theirs.pk}/")
        assert response.status_code == 200
        assert "Not Yours" in response.content.decode()

    def test_it_offers_no_controls(self, client, arbitrator, theirs):
        """Hide management links that this reader cannot use."""
        drawn = client.get(f"/n26/campaigns/{theirs.pk}/").content.decode()
        for address in (
            f"/n26/campaigns/{theirs.pk}/edit/",
            f"/n26/campaigns/{theirs.pk}/archive/",
            f"/n26/campaigns/{theirs.pk}/players/add/",
            f"/n26/campaigns/{theirs.pk}/gangs/add/",
            f"/n26/campaigns/{theirs.pk}/battles/new/",
        ):
            assert address not in drawn

    def test_an_archived_one_is_gone(self, client, arbitrator, theirs):

        theirs.archived = True
        theirs.save()
        assert client.get(f"/n26/campaigns/{theirs.pk}/").status_code == 404

    def test_it_is_not_editable(self, client, arbitrator, theirs):
        response = client.post(
            f"/n26/campaigns/{theirs.pk}/edit/", {"name": "Mine Now", "budget": ""}
        )
        assert response.status_code == 404
        theirs.refresh_from_db()
        assert theirs.name == "Not Yours"

    def test_it_is_not_archivable(self, client, arbitrator, theirs):
        assert client.post(f"/n26/campaigns/{theirs.pk}/archive/").status_code == 404
        theirs.refresh_from_db()
        assert theirs.archived is False

    def test_it_is_not_listed(self, client, arbitrator, theirs):
        """Being readable by URL does not put a campaign in the reader's own list."""
        assert "Not Yours" not in client.get("/n26/campaigns/").content.decode()

    def test_it_can_be_shared(self, client, arbitrator, theirs):
        """Expose a fallback campaign link that React enhances with sharing or clipboard
        actions.
        """
        drawn = client.get(f"/n26/campaigns/{theirs.pk}/").content.decode()
        assert f'href="/n26/campaigns/{theirs.pk}/"' in drawn
        assert 'aria-label="Share"' in drawn
        assert "data-react-fallback" in drawn
        assert "Link copied." in drawn

    def test_the_shared_address_reads_for_whoever_is_signed_in(
        self, arbitrator, theirs
    ):
        """Sharing preserves the campaign's sign-in requirement and allows any signed-in
        reader to open its page.
        """
        bystander = Client()
        assert bystander.get(f"/n26/campaigns/{theirs.pk}/").status_code == 302

        bystander.force_login(User.objects.create_user("bystander"))
        response = bystander.get(f"/n26/campaigns/{theirs.pk}/")
        assert response.status_code == 200
        drawn = response.content.decode()
        assert "Not Yours" in drawn
        assert f'href="/n26/campaigns/{theirs.pk}/"' in drawn
        assert 'aria-label="Share"' in drawn

    def test_the_edit_page_has_no_share_button(self, client, arbitrator, campaign):
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/edit/").content.decode()
        assert "clicked($event)" not in drawn


class TestEditing:
    @pytest.mark.parametrize("status", Campaign.Status.values)
    def test_the_arbitrator_can_set_status_and_the_log_records_only_changes(
        self, client, campaign, status
    ):
        payload = {"name": campaign.name, "budget": campaign.budget, "status": status}
        response = client.post(f"/n26/campaigns/{campaign.pk}/edit/", payload)
        assert response.status_code == 302
        campaign.refresh_from_db()
        assert campaign.status == status
        events = campaign.events.filter(kind=CampaignEvent.Kind.STATUS_CHANGED)
        expected = int(status != Campaign.Status.PRE_CAMPAIGN)
        assert events.count() == expected
        if expected:
            assert (
                events.get().note == f"Pre-campaign → {campaign.get_status_display()}"
            )
        client.post(f"/n26/campaigns/{campaign.pk}/edit/", payload)
        assert events.count() == expected
        page = client.get(f"/n26/campaigns/{campaign.pk}/")
        assert page.context["sheet"].status == campaign.get_status_display()
        edit = client.get(f"/n26/campaigns/{campaign.pk}/edit/")
        assert edit.context["form"]["status"].value() == status
        assert island_props(edit.content, "campaign-form")["status"]["value"] == status

    def test_an_unknown_status_is_refused_and_a_missing_status_preserves_it(
        self, client, campaign
    ):
        from n26.core.campaigns import campaign_operation

        with campaign_operation(campaign, actor=campaign.owner) as act:
            act.set_status(Campaign.Status.IN_PROGRESS)
        payload = {"name": campaign.name, "budget": campaign.budget}
        assert (
            client.post(
                f"/n26/campaigns/{campaign.pk}/edit/", {**payload, "status": "unknown"}
            ).status_code
            == 200
        )
        assert (
            client.post(f"/n26/campaigns/{campaign.pk}/edit/", payload).status_code
            == 302
        )
        campaign.refresh_from_db()
        assert campaign.status == Campaign.Status.IN_PROGRESS
        assert (
            campaign.events.filter(kind=CampaignEvent.Kind.STATUS_CHANGED).count() == 1
        )

    def test_it_saves_the_changed_facts(self, client, campaign):
        client.post(
            f"/n26/campaigns/{campaign.pk}/edit/",
            {"name": "Dust Falls Reborn", "budget": "1500", "summary": ""},
        )
        campaign.refresh_from_db()
        assert (campaign.name, campaign.budget) == ("Dust Falls Reborn", 1500)

    def test_clearing_the_budget_removes_the_limit(self, client, campaign):
        client.post(
            f"/n26/campaigns/{campaign.pk}/edit/",
            {"name": campaign.name, "budget": ""},
        )
        campaign.refresh_from_db()
        assert campaign.budget is None

    def test_an_unlimited_campaign_stays_blank_on_the_edit_form(
        self, client, arbitrator, campaign_type
    ):
        """Apply the 1000-credit default only during creation; editing must preserve an
        unlimited budget.
        """
        campaign = found_campaign(
            "Open House", campaign_type, owner=arbitrator, budget=None
        )
        response = client.get(f"/n26/campaigns/{campaign.pk}/edit/")
        assert response.context["form"]["budget"].value() is None
        assert island_props(response.content, "campaign-form")["budget"]["value"] == ""

    def test_a_zero_budget_stays_zero_on_the_edit_form(
        self, client, arbitrator, campaign_type
    ):
        """Preserve zero explicitly: treating it as empty would clear the limit on save."""
        campaign = found_campaign(
            "Broke House", campaign_type, owner=arbitrator, budget=0
        )
        response = client.get(f"/n26/campaigns/{campaign.pk}/edit/")
        assert response.context["form"]["budget"].value() == 0
        assert island_props(response.content, "campaign-form")["budget"]["value"] == "0"


class TestArchiving:
    def test_the_question_page_changes_nothing(self, client, campaign):
        assert client.get(f"/n26/campaigns/{campaign.pk}/archive/").status_code == 200
        campaign.refresh_from_db()
        assert campaign.archived is False

    def test_the_post_archives_rather_than_destroys(self, client, campaign):
        """Retain the campaign row and its history after archiving."""
        client.post(f"/n26/campaigns/{campaign.pk}/archive/")
        campaign.refresh_from_db()
        assert campaign.archived is True
        assert Campaign.objects.filter(pk=campaign.pk).exists()

    def test_archiving_takes_every_gang_out_first(self, client, campaign, gang_type):
        player = User.objects.create_user("player")
        gang = found_gang("The Ashen Choir", gang_type, owner=player)
        seat(campaign, player)
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})

        client.post(f"/n26/campaigns/{campaign.pk}/archive/")
        membership = CampaignMembership.objects.get(gang=gang)
        assert not membership.playing
        assert membership.type_carrier.archived

    def test_a_deleted_campaign_stops_opening(self, client, campaign):
        client.post(f"/n26/campaigns/{campaign.pk}/archive/")
        assert client.get(f"/n26/campaigns/{campaign.pk}/").status_code == 404


class TestCampaignDashboardLayout:
    """Show play sections before player administration, with controls appropriate to the
    reader.
    """

    @pytest.mark.parametrize("owner", [True, False])
    def test_navigation_reaches_every_section_even_without_gangs_or_battles(
        self, client, campaign, owner
    ):
        if not owner:
            client.force_login(User.objects.create_user("campaign-reader"))
        page = BeautifulSoup(
            client.get(reverse("n26-campaign", args=[campaign.pk])).content,
            "html.parser",
        )
        nav = page.select_one('nav[aria-label="Campaign sections"]')
        anchors = nav.select("a[href]")
        assert [anchor["href"] for anchor in anchors] == [
            "#gangs",
            "#battles",
            "#assets",
            "#log",
            "#players",
        ]
        for anchor in anchors:
            assert len(page.select(anchor["href"])) == 1

    def test_campaign_figures_count_only_gangs_and_battles(self, client, campaign):
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()
        figures = re.search(
            r'<div id="n26-campaign-figures".*?</dl>', drawn, re.S
        ).group()
        assert "Gangs in this campaign" in figures
        assert "Battles recorded" in figures
        assert "Held" not in figures
        assert "Unclaimed" not in figures
        assert "Cycles" not in figures
        assert "Arbitrator:" not in drawn
        props = island_props(drawn, "campaign-figures")
        assert props["gangsFull"] == "Gangs in this campaign"
        assert props["battlesFull"] == "Battles recorded"
        assert props["gangs"] == 0
        assert props["battles"] == 0

    @pytest.mark.parametrize("owner", [True, False])
    def test_players_follow_battles_and_log_for_every_reader(
        self, client, campaign, owner
    ):
        if not owner:
            client.force_login(User.objects.create_user("reader"))
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()
        assert (
            drawn.index('id="battles"')
            < drawn.index('id="log"')
            < drawn.index('id="players"')
        )
        invite = f"/n26/campaigns/{campaign.pk}/players/add/"
        if owner:
            page = BeautifulSoup(drawn, "html.parser")
            checklist = page.select_one('[data-react-name="campaign-setup"]')
            assert (
                checklist.select_one(f'a[href="{invite}"]').get_text(strip=True)
                == "Invite players"
            )
            outside_checklist = [
                link
                for link in page.select(f'a[href="{invite}"]')
                if checklist not in link.parents
            ]
            assert len(outside_checklist) == 1
            assert outside_checklist[0].get_text(strip=True) == "Invite players"
            assert page.select("main a.bg-accent") == outside_checklist
            assert page.select_one("#gangs a[href$='/gangs/add/']")
            record = page.select_one("#battles a[href$='/battles/new/']")
            assert record.get_text(strip=True) == "Record a battle"
            assert (
                page.select_one("#campaign-overview").find_previous("a", href=invite)
                == outside_checklist[0]
            )
        else:
            assert invite not in drawn

    def test_wealth_is_drawn_beside_rating_and_credits(
        self, client, campaign, arbitrator, gang_type, make_profile
    ):
        from n26.core.reconcile import assert_reconciled
        from n26.tests.sandbox.actions import join_campaign

        gang = found_gang("The Ashen Choir", gang_type, owner=arbitrator, budget=1000)
        hire(gang, make_profile("Leader"), "Yolanda", paid=125)
        assign(create_wargear("Spare kit", price=75), stash=gang.stash, paid=75)
        join_campaign(gang, campaign)
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()
        row = island_props(drawn, "campaign-gangs")["gangs"][0]
        assert (row["rating"], row["credits"], row["wealth"]) == (125, 800, 1000)
        assert_reconciled(gang)

    def test_labels_share_one_detail_line_without_adding_numeric_columns(
        self, client, campaign, arbitrator, gang_type
    ):
        from n26.tests.sandbox.actions import add_campaign_label, join_campaign

        gang = found_gang("The Ashen Choir", gang_type, owner=arbitrator)
        join_campaign(gang, campaign)
        for name in ["Alignment", "Campaign objective"]:
            add_campaign_label(campaign, name, ["Unset", "Selected"], actor=arbitrator)
        response = client.get(f"/n26/campaigns/{campaign.pk}/")
        props = island_props(response.content, "campaign-gangs")
        assert [label["label"] for label in props["labels"]] == [
            "Alignment",
            "Campaign objective",
        ]
        assert props["gangs"][0]["labels"] == ["", ""]
        assert not {"Alignment", "Campaign objective"} & {
            counter["label"] for counter in props["counters"]
        }

    def test_gang_name_precedes_its_log_action(
        self, client, campaign, arbitrator, gang_type
    ):
        from n26.tests.sandbox.actions import join_campaign

        gang = found_gang("The Ashen Choir", gang_type, owner=arbitrator)
        join_campaign(gang, campaign)
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()
        log = drawn.split('id="n26-campaign-log"', 1)[1].split("</ol>", 1)[0]
        assert log.index("The Ashen Choir") < log.index("added the gang to Dust Falls")

    def test_asset_management_controls_keep_their_section(self, client, campaign):
        from n26.library.authoring import add_asset_type

        before = BeautifulSoup(
            client.get(f"/n26/campaigns/{campaign.pk}/").content, "html.parser"
        )
        first_add = before.select_one("#assets").find(
            "a", href=reverse("n26-campaign-add-asset-type", args=[campaign.pk])
        )
        add_asset_type(
            campaign.campaign_type, "Territory", "pooled", label_plural="Territories"
        )
        document = BeautifulSoup(
            client.get(f"/n26/campaigns/{campaign.pk}/").content, "html.parser"
        )
        assets = document.select_one("#n26-campaign-assets #assets")
        heading = assets.find("h2")
        assert heading.get_text(strip=True) == "Campaign assets"
        assert heading.parent.select_one('[data-react-name="help"]') is not None
        asset_heading = assets.find("h3")
        assert "Territories" in asset_heading.get_text()
        # Campaign assets and Gangs are peers. Territories belongs to Campaign assets.
        assert heading["class"] == document.select_one("#gangs h2")["class"]
        assert asset_heading["class"] != heading["class"]
        header = assets.find("div", recursive=False)
        tables = header.find(
            "a", href=reverse("n26-campaign-tables", args=[campaign.pk])
        )
        assert tables.get_text(" ", strip=True) == "Asset selection tables"
        add = header.find(
            "a", href=reverse("n26-campaign-add-asset-type", args=[campaign.pk])
        )
        assert tables["class"] == add["class"] == first_add["class"]


class TestTheLogOnTheCampaignsPage:
    """Verify rendered campaign history, including founding, changed fields, attribution
    and the recent-entry limit.
    """

    def page(self, client, campaign):
        return client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()

    def test_a_fresh_campaign_opens_with_its_founding_line(
        self, client, arbitrator, campaign_type
    ):
        """Founding supplies the first log entry, including the campaign type."""
        made = found_campaign("Quiet Start", campaign_type, owner=arbitrator)
        drawn = self.page(client, made)
        assert "Log" in drawn
        assert "set the campaign up on Territory campaign" in drawn
        assert "Nothing in the log yet." not in drawn

    def test_setting_one_up_writes_its_first_line(
        self, client, arbitrator, campaign_type
    ):
        client.post("/n26/campaigns/new/", founding(campaign_type))
        made = Campaign.objects.get(name="Dust Falls")
        assert [event.kind for event in made.events.all()] == [
            CampaignEvent.Kind.CREATED
        ]
        assert "set the campaign up on Territory campaign" in self.page(client, made)

    def test_editing_writes_what_changed_and_the_page_says_it(self, client, campaign):
        client.post(
            f"/n26/campaigns/{campaign.pk}/edit/",
            {"name": "Dust Falls II", "budget": "1200", "summary": ""},
        )
        drawn = self.page(client, campaign)
        assert "renamed the campaign Dust Falls to Dust Falls II" in drawn
        assert "set the gang budget to 1200¢" in drawn
        log = BeautifulSoup(drawn, "html.parser").find(id="n26-campaign-log")
        actors = log.find_all("span", class_="font-medium")
        assert actors
        assert all(actor.get_text(strip=True) == "You" for actor in actors)

    def test_saving_an_untouched_form_writes_nothing(self, client, campaign):
        """Submitting unchanged fields must not create campaign events."""
        client.post(
            f"/n26/campaigns/{campaign.pk}/edit/",
            {"name": campaign.name, "budget": "1000", "summary": campaign.summary},
        )
        assert [event.kind for event in campaign.events.all()] == [
            CampaignEvent.Kind.CREATED
        ]

    def test_only_the_most_recent_acts_are_drawn(self, client, campaign):
        """Limit the dashboard history and disclose how many earlier acts are omitted."""
        for number in range(1, 15):
            client.post(
                f"/n26/campaigns/{campaign.pk}/edit/",
                {"name": f"Dust Falls {number}", "budget": "1000", "summary": ""},
            )
        drawn = self.page(client, campaign)
        log = BeautifulSoup(drawn, "html.parser").find(id="n26-campaign-log")
        assert log.get_text().count("renamed the campaign") == LOG_ON_THE_PAGE
        assert (
            len(island_props(drawn, "campaign-log")["recent"]["acts"])
            == LOG_ON_THE_PAGE
        )
        # The fixture has 15 acts: founding and 14 renames.
        assert "5 earlier acts not shown" in drawn

    def test_the_newest_act_is_drawn_first(self, client, campaign):
        client.post(
            f"/n26/campaigns/{campaign.pk}/edit/",
            {"name": "Dust Falls II", "budget": "1000", "summary": ""},
        )
        client.post(
            f"/n26/campaigns/{campaign.pk}/edit/",
            {"name": "Dust Falls II", "budget": "1500", "summary": ""},
        )
        drawn = self.page(client, campaign)
        assert drawn.index("set the gang budget") < drawn.index("renamed the campaign")

    def test_log_timestamps_follow_the_reader_timezone(
        self, client, arbitrator, campaign
    ):
        """A 06:27 UTC event displays as 02:27 in Eastern Daylight Time."""
        from datetime import UTC, datetime

        from gyrinx.accounts.models import UserProfile

        UserProfile.objects.create(user=arbitrator, timezone="America/New_York")
        client.post(
            f"/n26/campaigns/{campaign.pk}/edit/",
            {"name": "Dust Falls II", "budget": "1000", "summary": ""},
        )
        CampaignEvent.objects.filter(campaign=campaign).update(
            created=datetime(2026, 8, 29, 6, 27, tzinfo=UTC)
        )
        drawn = self.page(client, campaign)
        assert "29 Aug 02:27" in drawn
        assert "29 Aug 06:27" not in drawn

    def test_archiving_is_recorded_even_though_the_page_shuts(self, client, campaign):
        client.post(f"/n26/campaigns/{campaign.pk}/archive/")
        assert [event.kind for event in campaign.events.all()] == [
            CampaignEvent.Kind.CREATED,
            CampaignEvent.Kind.ARCHIVED,
        ]


class TestTheFullLog:
    """Paginate all campaign acts in newest-first order under the campaign's read
    permissions.
    """

    def rename(self, client, campaign, times):
        for number in range(1, times + 1):
            client.post(
                f"/n26/campaigns/{campaign.pk}/edit/",
                {"name": f"Dust Falls {number}", "budget": "1000", "summary": ""},
            )

    def test_every_act_is_drawn(self, client, campaign):
        self.rename(client, campaign, 14)
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/log/").content.decode()
        assert drawn.count("renamed the campaign") == 14
        assert "set the campaign up on Territory campaign" in drawn
        assert "earlier act" not in drawn

    def test_the_newest_act_is_drawn_first(self, client, campaign):
        self.rename(client, campaign, 1)
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/log/").content.decode()
        assert drawn.index("renamed the campaign") < drawn.index("set the campaign up")

    def test_a_long_log_is_paged(self, client, campaign, monkeypatch):
        """The final page includes the founding entry after all later acts."""
        from n26.core.views import campaigns

        monkeypatch.setattr(campaigns, "LOG_PER_PAGE", 5)
        self.rename(client, campaign, 14)
        first = client.get(f"/n26/campaigns/{campaign.pk}/log/").content.decode()
        assert first.count("renamed the campaign") == 5
        assert "Page 1 of 3" in first
        assert "15 entries" in first
        last = client.get(f"/n26/campaigns/{campaign.pk}/log/?page=3").content.decode()
        assert "set the campaign up on Territory campaign" in last

    def test_it_opens_for_a_reader_who_does_not_arbitrate(self, client, campaign):
        client.force_login(User.objects.create_user("reader"))
        assert client.get(f"/n26/campaigns/{campaign.pk}/log/").status_code == 200


class TestTheRollOfGangs:
    """Manage gangs belonging to the arbitrator or accepted campaign participants."""

    @pytest.fixture
    def gang(self, gang_type, campaign):
        player = User.objects.create_user("player")
        seat(campaign, player)
        return found_gang("The Ashen Choir", gang_type, owner=player)

    def page(self, client, campaign):
        return client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()

    def test_a_campaign_with_nobody_in_it_says_so(self, client, campaign):
        drawn = self.page(client, campaign)
        assert "Gangs" in drawn
        assert "No gangs in this campaign yet." in drawn

    def test_a_gang_is_added_by_its_key(self, client, campaign, gang):
        response = client.post(
            f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)}
        )
        assert response.status_code == 302
        assert CampaignMembership.objects.filter(
            campaign=campaign, gang=gang, left__isnull=True
        ).exists()

    def test_the_roll_draws_the_gang(self, client, campaign, gang):
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        assert "The Ashen Choir" in self.page(client, campaign)

    def test_the_log_says_the_gang_joined(self, client, campaign, gang):
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        assert "added the gang to Dust Falls" in self.page(client, campaign)

    def test_joining_with_many_built_ins_is_one_recent_and_full_campaign_act(
        self, client, campaign, gang
    ):
        from n26.core.history import campaign_history, campaign_history_size
        from n26.core.models import LedgerEvent
        from n26.library.authoring import add_built_in, create_rule

        for index in range(LOG_ON_THE_PAGE + 5):
            add_built_in(campaign.additions, create_rule(f"Joining rule {index}"))
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        assert (
            LedgerEvent.objects.filter(gang=gang, kind=LedgerEvent.Kind.GRANTED).count()
            > LOG_ON_THE_PAGE
        )
        for limit in (None, 1, LOG_ON_THE_PAGE):
            acts = campaign_history(campaign, viewer=gang.owner, limit=limit)
            joined = [
                act
                for act in acts
                if "added the gang" in "".join(span.text for span in act.spans)
            ]
            assert len(joined) == 1
            assert joined[0].gang_name == gang.name
            assert joined[0].actor_pk == campaign.owner_id
            assert joined[0].subs == []
        assert campaign_history_size(campaign) == len(campaign_history(campaign))
        drawn = self.page(client, campaign)
        assert "added the gang to Dust Falls" in drawn
        assert "Joining rule" not in drawn

    def test_the_gang_type_draws_its_existing_icon_next_to_its_name(
        self, client, campaign, gang, monkeypatch
    ):
        artwork = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8" /></svg>'
        monkeypatch.setattr(
            "n26.library.models.gang_type.read_artwork", lambda _: artwork
        )
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        response = client.get(f"/n26/campaigns/{campaign.pk}/")
        assert response.context["sheet"].gangs[0].type_icon == artwork
        table = BeautifulSoup(response.content, "html.parser").find(
            id="n26-campaign-gangs"
        )
        props = island_props(response.content, "campaign-gangs")
        assert props["gangs"][0]["type"] == gang.gang_type.name
        assert (
            props["artwork"][props["gangs"][0]["artwork"]]["children"][0]["tag"]
            == "circle"
        )
        assert not table.select('[data-react-name="action-menu"]')

    def test_a_key_naming_nothing_is_refused(self, client, campaign):
        response = client.post(
            f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": "not-a-gang"}
        )
        assert response.status_code == 200
        assert not CampaignMembership.objects.exists()

    def test_a_gang_belonging_to_nobody_at_the_table_is_refused(
        self, client, campaign, gang_type
    ):
        """Validate POSTed gangs against the same accepted-player set offered by the
        picker.
        """
        outsider = found_gang(
            "Not Invited", gang_type, owner=User.objects.create_user("outsider")
        )
        response = client.post(
            f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(outsider.pk)}
        )
        assert response.status_code == 200
        assert not CampaignMembership.objects.filter(gang=outsider).exists()

    def test_a_gang_already_playing_elsewhere_is_refused_in_words(
        self, client, campaign, gang, arbitrator, campaign_type
    ):
        elsewhere = found_campaign("Sump City", campaign_type, owner=arbitrator)
        # Accept membership in the other campaign so only the existing gang membership
        # prevents joining.
        seat(elsewhere, gang.owner)
        client.post(f"/n26/campaigns/{elsewhere.pk}/gangs/add/", {"gang": str(gang.pk)})

        response = client.post(
            f"/n26/campaigns/{campaign.pk}/gangs/add/",
            {"gang": str(gang.pk)},
            follow=True,
        )
        assert "already playing Sump City" in response.content.decode()
        assert CampaignMembership.objects.filter(gang=gang).count() == 1

    def test_joining_gives_the_gang_the_campaigns_types(self, client, campaign, gang):
        """Membership records both gang-hosted carriers so campaign grants can be removed
        when the gang leaves.
        """
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        membership = CampaignMembership.objects.get(gang=gang)
        assert membership.type_carrier.assignable == campaign.campaign_type
        assert membership.additions_carrier.assignable == campaign.additions
        assert membership.type_carrier.gang == gang

    def test_the_arbitrator_is_offered_remove_on_every_gang(
        self, client, campaign, gang
    ):
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        assert f"/gangs/{gang.pk}/remove/" in self.page(client, campaign)

    def test_the_question_lists_what_goes_and_changes_nothing(
        self, client, campaign, gang
    ):
        from n26.tests.sandbox.actions import add_campaign_counter

        add_campaign_counter(campaign, "Infamy", opening=2)
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        response = client.get(f"/n26/campaigns/{campaign.pk}/gangs/{gang.pk}/remove/")
        props = island_props(response.content, "confirm-action")
        assert response.status_code == 200
        assert props["alerts"][0]["title"] == "The Ashen Choir will lose campaign data"
        assert props["submitLabel"] == "Remove gang"
        assert props["submitVariant"] == "danger"
        assert props["action"].endswith(f"/gangs/{gang.pk}/remove/")
        removed = next(
            section
            for section in props["sections"]
            if section["title"] == "Removed from The Ashen Choir"
        )
        assert {"label": "Infamy", "value": "2", "muted": False} in removed["lines"]
        assert CampaignMembership.objects.get(gang=gang).playing

    def test_the_post_takes_the_gang_out_and_returns_its_things(
        self, client, campaign, gang
    ):
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        response = client.post(
            f"/n26/campaigns/{campaign.pk}/gangs/{gang.pk}/remove/", follow=True
        )
        assert "Removed The Ashen Choir from Dust Falls." in response.content.decode()
        membership = CampaignMembership.objects.get(gang=gang)
        assert not membership.playing
        assert membership.type_carrier.archived
        assert membership.additions_carrier.archived
        assert not gang.assignments.filter(
            archived=False, campaign_type__isnull=False
        ).exists()

    def test_the_post_lands_at_the_top_of_the_campaign_page(
        self, client, campaign, gang
    ):
        """Omit a fragment so the redirect reveals the confirmation message at the top."""
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        response = client.post(f"/n26/campaigns/{campaign.pk}/gangs/{gang.pk}/remove/")
        assert response["Location"] == f"/n26/campaigns/{campaign.pk}/"

    def test_a_second_post_says_the_gang_is_not_in_the_campaign(
        self, client, campaign, gang
    ):
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        address = f"/n26/campaigns/{campaign.pk}/gangs/{gang.pk}/remove/"
        client.post(address)

        assert client.post(address).status_code == 404

    def test_removing_a_gang_that_is_not_playing_answers_404(
        self, client, campaign, gang
    ):
        assert (
            client.post(
                f"/n26/campaigns/{campaign.pk}/gangs/{gang.pk}/remove/"
            ).status_code
            == 404
        )

    def test_somebody_elses_campaign_takes_no_gangs(self, client, gang, campaign_type):
        theirs = found_campaign(
            "Not Yours", campaign_type, owner=User.objects.create_user("someone-else")
        )
        assert (
            client.post(
                f"/n26/campaigns/{theirs.pk}/gangs/add/", {"gang": str(gang.pk)}
            ).status_code
            == 404
        )
        assert not CampaignMembership.objects.exists()


class TestBattlesOnTheCampaignsPage:
    @pytest.fixture
    def gang(self, gang_type, campaign):
        player = User.objects.create_user("player")
        seat(campaign, player)
        return found_gang("The Ashen Choir", gang_type, owner=player)

    def page(self, client, campaign):
        return client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()

    @pytest.mark.parametrize(
        "role, actions",
        [
            ("arbitrator", ["Record a battle", "Battle actions"]),
            ("player", ["Record a battle"]),
            ("reader", []),
        ],
    )
    def test_recording_precedes_the_arbitrators_menu(
        self, client, campaign, role, actions
    ):
        if role != "arbitrator":
            user = User.objects.create_user(role)
            if role == "player":
                seat(campaign, user)
            client.force_login(user)

        page = BeautifulSoup(self.page(client, campaign), "html.parser")
        assert [
            control.get("aria-label") or control.get_text(strip=True)
            for control in page.select("#battles a, #battles button")
        ] == actions

    def test_a_campaign_with_no_battles_says_so(self, client, campaign):
        drawn = self.page(client, campaign)
        props = island_props(drawn, "campaign-recent-battles")
        assert "Battles" in drawn
        assert props["empty"] == "No battles yet."
        assert props["lines"] == []
        assert props["showAll"] == ""

    def test_recording_one_draws_it_and_logs_it(self, client, campaign, gang):
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        response = client.post(
            f"/n26/campaigns/{campaign.pk}/battles/new/",
            {
                "scenario": "Stand-off",
                "result": "not_recorded",
                "date": "2026-08-03",
                "gangs": [str(gang.pk)],
            },
        )
        assert response.status_code == 302

        drawn = self.page(client, campaign)
        props = island_props(drawn, "campaign-recent-battles")
        battles = BeautifulSoup(drawn, "html.parser").find(id="battles")
        assert "1 battle" in battles.find("h2").get_text()
        assert props["lines"][0]["date"] == "3 Aug 2026"
        assert props["lines"][0]["result"] == "No outcome yet"
        battle = Battle.objects.get(campaign=campaign)
        assert battle.gangs.count() == 1
        (log,) = BeautifulSoup(drawn, "html.parser").select("#n26-campaign-log")
        assert "recorded Stand-off on 2026-08-03" in log.get_text()
        href = reverse("n26-battle", args=[campaign.pk, battle.pk])
        (link,) = log.find_all("a", href=href)
        assert link.get_text() == "Stand-off"

    def test_a_battle_with_nobody_named_still_draws(self, client, campaign):
        client.post(
            f"/n26/campaigns/{campaign.pk}/battles/new/",
            {"scenario": "Stand-off", "result": "not_recorded", "date": "2026-08-03"},
        )
        props = island_props(self.page(client, campaign), "campaign-recent-battles")
        assert props["lines"][0]["gangs"] == []
        assert props["noGangs"] == "No gangs named"

    def test_only_this_campaigns_gangs_are_offered(
        self, client, campaign, gang, arbitrator, campaign_type
    ):
        """A battle picker must exclude gangs playing in other campaigns."""
        elsewhere = found_campaign("Sump City", campaign_type, owner=arbitrator)

        seat(elsewhere, gang.owner)
        client.post(f"/n26/campaigns/{elsewhere.pk}/gangs/add/", {"gang": str(gang.pk)})

        response = client.get(f"/n26/campaigns/{campaign.pk}/battles/new/")
        assert response.context["battle_editor"]["choices"]["gangs"] == []

    def test_a_battle_needs_a_date(self, client, campaign):
        response = client.post(f"/n26/campaigns/{campaign.pk}/battles/new/", {})
        assert response.status_code == 200
        assert not Battle.objects.exists()

    def test_the_question_page_removes_nothing(self, client, campaign):
        client.post(
            f"/n26/campaigns/{campaign.pk}/battles/new/",
            {"scenario": "Stand-off", "result": "not_recorded", "date": "2026-08-03"},
        )
        battle = Battle.objects.get()
        address = f"/n26/campaigns/{campaign.pk}/battles/{battle.pk}/remove/"
        assert client.get(address).status_code == 200
        assert Battle.objects.exists()

    def test_the_post_removes_it(self, client, campaign):
        client.post(
            f"/n26/campaigns/{campaign.pk}/battles/new/",
            {"scenario": "Stand-off", "result": "not_recorded", "date": "2026-08-03"},
        )
        battle = Battle.objects.get()
        client.post(
            f"/n26/campaigns/{campaign.pk}/battles/{battle.pk}/remove/",
            {"revision": battle.revision},
        )

        assert Battle.objects.get().archived
        drawn = self.page(client, campaign)
        props = island_props(drawn, "campaign-recent-battles")
        assert props["lines"] == []
        assert props["empty"] == "No battles yet."
        (log,) = BeautifulSoup(drawn, "html.parser").select("#n26-campaign-log")
        assert "archived the battle: Stand-off" in log.get_text()
        href = reverse("n26-battle", args=[campaign.pk, battle.pk])
        assert [a.get_text() for a in log.find_all("a", href=href)] == [
            "Stand-off",
            "Stand-off",
        ]

    def battles_drawn(self, drawn):
        return island_props(drawn, "campaign-recent-battles")["lines"]

    def test_a_long_campaign_links_to_every_battle(self, client, campaign):
        for day in range(1, BATTLES_ON_THE_PAGE + 3):
            Battle.objects.create(campaign=campaign, date=date(2026, 8, day))
        Battle.objects.create(campaign=campaign, date=date(2026, 9, 1), archived=True)

        drawn = self.page(client, campaign)
        props = island_props(drawn, "campaign-recent-battles")
        assert len(self.battles_drawn(drawn)) == BATTLES_ON_THE_PAGE
        assert props["showAll"] == f"Show all {BATTLES_ON_THE_PAGE + 2} battles"
        assert props["showAllHref"] == f"/n26/campaigns/{campaign.pk}/battles/"

    def test_a_short_campaign_still_links_to_the_battles_page(self, client, campaign):
        for day in range(1, 4):
            Battle.objects.create(campaign=campaign, date=date(2026, 8, day))
        drawn = self.page(client, campaign)
        props = island_props(drawn, "campaign-recent-battles")
        assert len(self.battles_drawn(drawn)) == 3
        assert props["showAll"] == "Show all 3 battles"
        assert props["showAllHref"] == f"/n26/campaigns/{campaign.pk}/battles/"

    def test_one_battle_links_without_a_count(self, client, campaign):
        Battle.objects.create(campaign=campaign, date=date(2026, 8, 1))
        props = island_props(self.page(client, campaign), "campaign-recent-battles")
        assert props["showAll"] == "Show all battles"
        assert props["showAll"] != "Show all 1 battles"

    def test_another_campaigns_battle_is_not_reachable(
        self, client, campaign, arbitrator, campaign_type
    ):
        elsewhere = found_campaign("Sump City", campaign_type, owner=arbitrator)
        client.post(
            f"/n26/campaigns/{elsewhere.pk}/battles/new/",
            {"scenario": "Stand-off", "result": "not_recorded", "date": "2026-08-03"},
        )
        battle = Battle.objects.get()
        assert (
            client.get(
                f"/n26/campaigns/{campaign.pk}/battles/{battle.pk}/remove/"
            ).status_code
            == 404
        )


class TestTheCampaignInTheBar:
    """Render the campaign link and campaign switcher on pages scoped to one campaign."""

    @pytest.fixture
    def gang(self, gang_type, campaign):
        player = User.objects.create_user("player")
        seat(campaign, player)
        return found_gang("The Ashen Choir", gang_type, owner=player)

    def screens(self, campaign, gang, battle):
        return [
            f"/n26/campaigns/{campaign.pk}/",
            f"/n26/campaigns/{campaign.pk}/edit/",
            f"/n26/campaigns/{campaign.pk}/archive/",
            f"/n26/campaigns/{campaign.pk}/gangs/add/",
            f"/n26/campaigns/{campaign.pk}/battles/new/",
            f"/n26/campaigns/{campaign.pk}/battles/{battle.pk}/remove/",
        ]

    def test_every_screen_carries_it(self, client, campaign, gang, arbitrator):
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})
        client.post(
            f"/n26/campaigns/{campaign.pk}/battles/new/",
            {"scenario": "Stand-off", "result": "not_recorded", "date": "2026-08-03"},
        )
        battle = Battle.objects.get()

        for address in self.screens(campaign, gang, battle):
            drawn = client.get(address).content.decode()
            # Check the switcher label because a list search can share its placeholder.
            assert "Switch to another campaign" in drawn, address
            assert f'href="/n26/campaigns/{campaign.pk}/"' in drawn, address

    def test_it_offers_the_readers_other_campaigns(
        self, client, campaign, arbitrator, campaign_type
    ):
        found_campaign("Sump City", campaign_type, owner=arbitrator)
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()
        assert "Sump City" in drawn

    def test_the_list_and_the_setup_screen_keep_the_places_switcher(
        self, client, arbitrator
    ):
        """Campaign list and creation pages have no individual campaign to name in the
        header.
        """
        for address in ("/n26/campaigns/", "/n26/campaigns/new/"):
            drawn = client.get(address).content.decode()
            assert "Switch to another campaign" not in drawn, address


class TestInvitingSomebody:
    @pytest.fixture
    def player(self):
        return User.objects.create_user("vex_ordo")

    def add_page(self, campaign, query=""):
        address = f"/n26/campaigns/{campaign.pk}/players/add/"
        return f"{address}?q={query}" if query else address

    def test_the_search_finds_by_part_of_a_name(self, client, campaign, player):
        drawn = client.get(self.add_page(campaign, "vex")).content.decode()
        assert "vex_ordo" in drawn

    def test_an_empty_search_offers_nobody(self, client, campaign, player):
        """Require a search term rather than exposing an account directory."""
        drawn = client.get(self.add_page(campaign)).content.decode()
        assert "vex_ordo" not in drawn
        assert "Type a username to search" in drawn

    def test_the_arbitrator_is_not_offered_themselves(
        self, client, campaign, arbitrator
    ):
        drawn = client.get(self.add_page(campaign, "arbitrator")).content.decode()
        assert "No users match that name" in drawn

    def test_the_message_box_opens_from_the_address(self, client, campaign, player):
        from n26.tests.test_react_helpers import island_props

        response = client.get(f"{self.add_page(campaign, 'vex')}&invite={player.pk}")
        props = island_props(response, "add-player")
        assert props["asking"]["title"] == "Invite vex_ordo"
        assert props["asking"]["id"] == str(player.pk)

    def test_inviting_records_it_and_says_so(
        self, client, campaign, player, arbitrator
    ):
        response = client.post(
            self.add_page(campaign),
            {"user": str(player.pk), "message": "Sunday."},
        )
        assert response.status_code == 302
        invitation = CampaignParticipant.objects.get()
        assert invitation.user == player
        assert invitation.message == "Sunday."
        assert (
            "invited vex_ordo"
            in client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()
        )

    def test_somebody_already_asked_is_not_offered_again(
        self, client, campaign, player
    ):
        client.post(self.add_page(campaign), {"user": str(player.pk)})
        drawn = client.get(self.add_page(campaign, "vex")).content.decode()
        assert "Already asked" in drawn

    def test_an_account_that_has_gone_is_refused_in_words(self, client, campaign):
        response = client.post(self.add_page(campaign), {"user": "999999"}, follow=True)
        assert "no longer exists" in response.content.decode()
        assert not CampaignParticipant.objects.exists()

    def test_somebody_elses_campaign_takes_no_participants(
        self, client, arbitrator, player, campaign_type
    ):
        theirs = found_campaign(
            "Not Yours", campaign_type, owner=User.objects.create_user("someone-else")
        )
        assert client.get(self.add_page(theirs)).status_code == 404
        assert (
            client.post(self.add_page(theirs), {"user": str(player.pk)}).status_code
            == 404
        )


class TestAnsweringAnInvitation:
    @pytest.fixture
    def theirs(self, arbitrator, campaign_type):
        """A campaign somebody else runs, so the reader is the one asked."""
        from n26.core.campaigns import campaign_operation

        owner = User.objects.create_user("kesh")
        campaign = found_campaign("Sump Wars", campaign_type, owner=owner)
        with campaign_operation(campaign, actor=owner) as act:
            act.invite(arbitrator, message="You in?")
        return campaign

    def test_it_shows_on_the_campaigns_list(self, client, theirs):
        drawn = client.get("/n26/campaigns/").content.decode()
        assert "Sump Wars" in drawn
        assert "You in?" in drawn

    def test_the_home_page_knows_an_invitation_is_waiting(self, client, theirs):
        """Expose the pending invitation count and campaign in the home-page response."""
        response = client.get("/n26/")
        assert response.context["waiting_invitations"] == 1
        assert "Sump Wars" in response.content.decode()

    def test_accepting_joins_and_stops_the_page_asking(
        self, client, theirs, arbitrator
    ):
        client.post(
            f"/n26/campaigns/{theirs.pk}/invitation/",
            {"answer": "accept", "next": "/n26/campaigns/"},
        )
        assert CampaignParticipant.objects.get(user=arbitrator).state == (
            CampaignParticipant.State.ACCEPTED
        )
        assert client.get("/n26/").context["waiting_invitations"] == 0

    def test_declining_is_recorded(self, client, theirs, arbitrator):
        client.post(f"/n26/campaigns/{theirs.pk}/invitation/", {"answer": "decline"})
        assert CampaignParticipant.objects.get(user=arbitrator).state == (
            CampaignParticipant.State.DECLINED
        )

    def test_accepting_opens_the_campaign(self, client, theirs):
        response = client.post(
            f"/n26/campaigns/{theirs.pk}/invitation/",
            {"answer": "accept", "next": "/n26/"},
        )
        assert response["Location"] == f"/n26/campaigns/{theirs.pk}/"

    def test_it_will_not_be_sent_somewhere_else(self, client, theirs):
        """Do not redirect an invitation response to an external target supplied by the
        form.
        """
        response = client.post(
            f"/n26/campaigns/{theirs.pk}/invitation/",
            {"answer": "accept", "next": "https://example.test/"},
        )
        assert response["Location"] == f"/n26/campaigns/{theirs.pk}/"

    def test_somebody_never_asked_gets_404(self, client, arbitrator, campaign_type):
        uninvited = found_campaign(
            "Elsewhere", campaign_type, owner=User.objects.create_user("stranger")
        )
        assert (
            client.post(
                f"/n26/campaigns/{uninvited.pk}/invitation/", {"answer": "accept"}
            ).status_code
            == 404
        )


class TestWhatAParticipantSees:
    """Accepted campaigns remain in the reader's lists and navigation after the invitation
    is answered.
    """

    @pytest.fixture
    def theirs(self, arbitrator, campaign_type):
        from n26.core.campaigns import campaign_operation

        owner = User.objects.create_user("kesh")
        campaign = found_campaign("Sump Wars", campaign_type, owner=owner)
        with campaign_operation(campaign, actor=owner) as act:
            act.invite(arbitrator)
        return campaign

    def accept(self, client, campaign):
        client.post(f"/n26/campaigns/{campaign.pk}/invitation/", {"answer": "accept"})

    def test_the_list_holds_it_once_accepted(self, client, theirs):
        self.accept(client, theirs)
        response = client.get("/n26/campaigns/")
        assert [row.pk for row in response.context["campaigns"]] == [theirs.pk]
        assert 'data-react-name="campaign-invitations"' not in response.content.decode()

    def test_the_home_page_holds_it_too(self, client, theirs):
        self.accept(client, theirs)
        response = client.get("/n26/")
        assert [row.pk for row in response.context["campaigns"]] == [theirs.pk]

    def test_the_row_names_who_runs_it_and_offers_nothing(self, client, theirs):
        from n26.tests.test_react_helpers import island_props

        self.accept(client, theirs)
        response = client.get("/n26/campaigns/")
        drawn = response.content.decode()
        owner = island_props(response, "campaign-index")["rows"][0]["owner"]
        assert owner["name"] == "kesh"
        assert owner["href"] == reverse("user-profile", args=[theirs.owner.username])
        assert "Arbitrator:" not in drawn
        assert f"/n26/campaigns/{theirs.pk}/edit/" not in drawn

    def test_a_question_still_waiting_is_not_one_of_their_campaigns(
        self, client, theirs
    ):
        """Show pending invitations separately from accepted campaign memberships."""
        response = client.get("/n26/campaigns/")
        assert list(response.context["campaigns"]) == []
        panel = island_props(response.content, "campaign-invitations")
        assert len(panel["invitations"]) == 1

    def test_declining_leaves_it_out(self, client, theirs):
        client.post(f"/n26/campaigns/{theirs.pk}/invitation/", {"answer": "decline"})
        assert list(client.get("/n26/campaigns/").context["campaigns"]) == []

    def test_searching_finds_it(self, client, theirs):
        """Search must preserve participant joins and campaign deduplication."""
        self.accept(client, theirs)
        response = client.get("/n26/campaigns/", {"q": "Sump"})
        assert [row.pk for row in response.context["campaigns"]] == [theirs.pk]

    def test_searching_for_something_else_finds_nothing(self, client, theirs):
        self.accept(client, theirs)
        assert (
            list(client.get("/n26/campaigns/", {"q": "Ashfall"}).context["campaigns"])
            == []
        )

    def test_the_bar_offers_it(self, client, theirs):
        """Include accepted campaigns in switcher navigation."""
        from n26.core.navigation import reader_campaigns

        self.accept(client, theirs)
        response = client.get(f"/n26/campaigns/{theirs.pk}/")
        rows, _ = reader_campaigns(response.wsgi_request)
        assert [row.pk for row in rows] == [theirs.pk]

    def test_they_read_the_log(self, client, theirs, arbitrator):

        self.accept(client, theirs)
        response = client.get(f"/n26/campaigns/{theirs.pk}/")
        assert response.context["acts"]

    def test_the_arbitrator_still_gets_the_controls(self, client, campaign):
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/").content.decode()
        assert f"/n26/campaigns/{campaign.pk}/edit/" in drawn
        assert f"/n26/campaigns/{campaign.pk}/players/add/" in drawn


class TestAPlayerBringingTheirOwnGang:
    """Accepted participants may add their own gangs. Campaign budgets provide guidance
    without blocking addition.
    """

    @pytest.fixture
    def theirs(self, arbitrator, campaign_type):
        """A campaign somebody else runs, which the reader has joined."""
        from n26.core.campaigns import campaign_operation

        owner = User.objects.create_user("kesh")
        campaign = found_campaign(
            "Sump Wars", campaign_type, owner=owner, budget=100_000
        )
        with campaign_operation(campaign, actor=owner) as act:
            act.invite(arbitrator)
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.answer_invitation(arbitrator, accepted=True)
        return campaign

    @pytest.fixture
    def mine(self, arbitrator, gang_type):
        return found_gang("My Own", gang_type, owner=arbitrator)

    def test_the_screen_opens_for_them(self, client, theirs, mine):
        response = client.get(f"/n26/campaigns/{theirs.pk}/gangs/add/")
        assert response.status_code == 200
        assert response.context["arbitrating"] is False
        assert [row["name"] for row in response.context["gangs"]] == ["My Own"]

    def test_they_are_offered_nobody_elses(self, client, theirs, mine, gang_type):
        """Only the arbitrator can select gangs belonging to other accepted participants."""
        found_gang("Not Mine", gang_type, owner=theirs.owner)
        response = client.get(f"/n26/campaigns/{theirs.pk}/gangs/add/")
        assert [row["name"] for row in response.context["gangs"]] == ["My Own"]

    def test_they_can_bring_it(self, client, theirs, mine):
        client.post(f"/n26/campaigns/{theirs.pk}/gangs/add/", {"gang": str(mine.pk)})
        assert CampaignMembership.objects.filter(
            campaign=theirs, gang=mine, left__isnull=True
        ).exists()

    def test_somebody_elses_gang_is_not_on_offer(self, client, theirs, mine, gang_type):
        """Reject another owner's gang through the picker form's allowed choices."""
        not_theirs = found_gang(
            "Not Mine", gang_type, owner=User.objects.create_user("stranger")
        )
        client.post(
            f"/n26/campaigns/{theirs.pk}/gangs/add/", {"gang": str(not_theirs.pk)}
        )
        assert not CampaignMembership.objects.filter(gang=not_theirs).exists()

    def test_a_gang_already_playing_is_not_on_offer(self, client, theirs, mine):
        """Retain the row marked as playing so the picker can explain why the gang is
        unavailable.
        """
        client.post(f"/n26/campaigns/{theirs.pk}/gangs/add/", {"gang": str(mine.pk)})
        response = client.get(f"/n26/campaigns/{theirs.pk}/gangs/add/")

        assert [row["playing"] for row in response.context["gangs"]] == [True]
        assert not any(row["playing"] is False for row in response.context["gangs"])

    def test_a_reader_with_no_gangs_is_sent_to_make_one(self, client, theirs):
        response = client.get(f"/n26/campaigns/{theirs.pk}/gangs/add/")
        assert response.context["nothing_to_offer"] is True
        drawn = response.content.decode()
        assert "No gangs yet" in drawn
        assert "/n26/gangs/new/" in drawn

    def test_a_gang_over_the_budget_joins_and_is_said_to_be_over(
        self, client, arbitrator, gang_type, make_profile, campaign_type
    ):
        from n26.core.campaigns import campaign_operation

        owner = User.objects.create_user("kesh")
        tight = found_campaign("Shoestring", campaign_type, owner=owner, budget=0)
        with campaign_operation(tight, actor=owner) as act:
            act.invite(arbitrator)
        with campaign_operation(tight, actor=arbitrator) as act:
            act.answer_invitation(arbitrator, accepted=True)
        rich = found_gang("Too Rich", gang_type, owner=arbitrator)
        rich.credits = 0
        rich.save()
        # Give the gang positive rating so it exceeds the zero budget.
        hire(rich, make_profile("Escher Ganger"), "Yolanda", paid=55)

        response = client.post(
            f"/n26/campaigns/{tight.pk}/gangs/add/",
            {"gang": str(rich.pk)},
            follow=True,
        )
        assert response.status_code == 200
        assert CampaignMembership.objects.filter(
            campaign=tight, gang=rich, left__isnull=True
        ).exists()

        said = [str(message) for message in response.context["messages"]]
        assert any("joined" in message for message in said), said
        # Include the budget calculation so the owner can compare it with the gang
        # sheet.
        over = next(message for message in said if "over the budget" in message)
        assert "rating 55¢" in over, over
        assert "stash 0¢" in over, over
        assert "budget is 0¢" in over, over

    def test_somebody_with_no_place_at_the_table_gets_404(
        self, client, arbitrator, campaign_type
    ):
        elsewhere = found_campaign(
            "Elsewhere", campaign_type, owner=User.objects.create_user("stranger")
        )
        assert (
            client.get(f"/n26/campaigns/{elsewhere.pk}/gangs/add/").status_code == 404
        )

    def test_an_invitation_still_waiting_is_not_a_place(
        self, client, arbitrator, campaign_type
    ):
        from n26.core.campaigns import campaign_operation

        owner = User.objects.create_user("kesh")
        campaign = found_campaign("Sump Wars", campaign_type, owner=owner)
        with campaign_operation(campaign, actor=owner) as act:
            act.invite(arbitrator)
        assert client.get(f"/n26/campaigns/{campaign.pk}/gangs/add/").status_code == 404

    def test_the_campaign_page_offers_it_to_them(self, client, theirs, mine):
        response = client.get(f"/n26/campaigns/{theirs.pk}/")
        assert response.context["may_add_gang"] is True
        assert f"/n26/campaigns/{theirs.pk}/gangs/add/" in response.content.decode()

    def test_recording_does_not_grant_campaign_management(self, client, theirs, mine):
        """Joining with a gang does not grant access to campaign editing, archiving or
        invitations.
        """
        self.accept_and_bring(client, theirs, mine)
        drawn = client.get(f"/n26/campaigns/{theirs.pk}/").content.decode()
        for address in (
            f"/n26/campaigns/{theirs.pk}/edit/",
            f"/n26/campaigns/{theirs.pk}/archive/",
            f"/n26/campaigns/{theirs.pk}/players/add/",
        ):
            assert address not in drawn, address

    def test_the_screens_behind_those_controls_refuse_them(self, client, theirs, mine):
        """Check endpoint permission separately from hidden management links."""
        self.accept_and_bring(client, theirs, mine)
        for address in (
            f"/n26/campaigns/{theirs.pk}/edit/",
            f"/n26/campaigns/{theirs.pk}/archive/",
            f"/n26/campaigns/{theirs.pk}/players/add/",
        ):
            assert client.get(address).status_code == 404, address

    def test_they_can_take_their_own_gang_out(self, client, theirs, mine):
        self.accept_and_bring(client, theirs, mine)
        drawn = client.get(f"/n26/campaigns/{theirs.pk}/").content.decode()
        remove = f"/n26/campaigns/{theirs.pk}/gangs/{mine.pk}/remove/"
        assert remove in drawn

        assert client.get(remove).status_code == 200
        client.post(remove)
        assert not CampaignMembership.objects.filter(
            campaign=theirs, gang=mine, left__isnull=True
        ).exists()

    def test_they_cannot_take_out_somebody_elses(
        self, client, theirs, mine, gang_type, arbitrator
    ):
        from n26.core.operations import operation

        stranger = User.objects.create_user("stranger")
        not_theirs = found_gang("Not Mine", gang_type, owner=stranger)
        with operation(not_theirs, actor=stranger) as op:
            op.join_campaign(theirs)

        remove = f"/n26/campaigns/{theirs.pk}/gangs/{not_theirs.pk}/remove/"
        assert remove not in client.get(f"/n26/campaigns/{theirs.pk}/").content.decode()
        assert client.get(remove).status_code == 404
        client.post(remove)
        assert CampaignMembership.objects.filter(
            campaign=theirs, gang=not_theirs, left__isnull=True
        ).exists()

    def accept_and_bring(self, client, campaign, gang):

        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(gang.pk)})


class TestTheRollsQueryCount:
    """Keep campaign gang-list queries constant as gangs and stash contents increase."""

    def test_it_does_not_grow_with_the_gangs(
        self, client, arbitrator, campaign, gang_type, make_profile
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.operations import operation

        def seat(name, stashed):
            gang = found_gang(
                name, gang_type, owner=User.objects.create_user(f"owner-{name}")
            )
            hire(gang, make_profile(f"Fighter {name}"), "Yolanda", paid=55)
            if stashed:
                assign(
                    create_wargear(f"Crate {name}", price=25),
                    stash=gang.stash,
                    paid=25,
                )
            with operation(gang, actor=arbitrator) as op:
                op.join_campaign(campaign)

        seat("One", stashed=True)
        # Warm the page before measuring so one-off setup queries are excluded.
        client.get(f"/n26/campaigns/{campaign.pk}/")
        with CaptureQueriesContext(connection) as one_gang:
            client.get(f"/n26/campaigns/{campaign.pk}/")

        seat("Two", stashed=True)
        seat("Three", stashed=False)
        with CaptureQueriesContext(connection) as three_gangs:
            client.get(f"/n26/campaigns/{campaign.pk}/")

        assert len(three_gangs) == len(one_gang)


class TestTheAddGangScreensQueryCount:
    """Load owners and stash data without adding a query for each eligible gang."""

    def test_it_does_not_grow_with_the_gangs(
        self, client, arbitrator, campaign, gang_type, make_profile
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def seat_a_gang_owner(name):
            player = User.objects.create_user(name)
            seat(campaign, player)
            gang = found_gang(f"Gang of {name}", gang_type, owner=player)
            hire(gang, make_profile(f"Fighter {name}"), "Yolanda", paid=55)
            assign(
                create_wargear(f"Crate {name}", price=25),
                stash=gang.stash,
                paid=25,
            )

        address = f"/n26/campaigns/{campaign.pk}/gangs/add/"
        seat_a_gang_owner("one")
        client.get(address)
        with CaptureQueriesContext(connection) as few:
            client.get(address)

        seat_a_gang_owner("two")
        seat_a_gang_owner("three")
        with CaptureQueriesContext(connection) as many:
            client.get(address)

        assert len(many) == len(few)


class TestTheArbitratorsOwnAddGangScreen:
    """The arbitrator can add gangs belonging to all accepted players, as well as their
    own.
    """

    @pytest.fixture
    def rich(self, campaign, gang_type, make_profile):
        player = User.objects.create_user("player")
        seat(campaign, player)
        gang = found_gang("Too Rich", gang_type, owner=player)
        hire(gang, make_profile("Escher Ganger"), "Yolanda", paid=55)
        return gang

    def test_it_offers_the_gangs_of_everybody_seated(
        self, client, campaign, rich, gang_type, arbitrator
    ):
        mine = found_gang("The Arbitrator's Own", gang_type, owner=arbitrator)
        outsider = found_gang(
            "Not Invited", gang_type, owner=User.objects.create_user("outsider")
        )

        response = client.get(f"/n26/campaigns/{campaign.pk}/gangs/add/")
        assert response.context["arbitrating"] is True
        offered = {row["name"] for row in response.context["gangs"]}
        assert offered == {"Too Rich", mine.name}
        assert outsider.name not in offered

    def test_the_newest_touched_gang_comes_first(
        self, client, campaign, rich, gang_type, make_profile
    ):
        """Order eligible gangs by their latest ledger activity."""
        older = found_gang("Long Untouched", gang_type, owner=rich.owner)
        hire(older, make_profile("Escher Juve"), "Nadia", paid=25)
        hire(rich, make_profile("Escher Champ"), "Vala", paid=80)

        response = client.get(f"/n26/campaigns/{campaign.pk}/gangs/add/")
        assert [row["name"] for row in response.context["gangs"]][:2] == [
            "Too Rich",
            "Long Untouched",
        ]

    def test_it_says_which_gangs_are_already_playing(
        self, client, campaign, rich, arbitrator
    ):
        """Keep playing gangs in the response data with their availability state."""
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(rich.pk)})
        response = client.get(f"/n26/campaigns/{campaign.pk}/gangs/add/")
        assert [row["playing"] for row in response.context["gangs"]] == [True]
        assert not any(row["playing"] is False for row in response.context["gangs"])

    def test_a_gang_over_the_budget_joins_and_is_marked(
        self, client, campaign, rich, arbitrator
    ):
        campaign.budget = 0
        campaign.save()
        client.post(f"/n26/campaigns/{campaign.pk}/gangs/add/", {"gang": str(rich.pk)})
        assert CampaignMembership.objects.filter(
            campaign=campaign, gang=rich, left__isnull=True
        ).exists()

        response = client.get(f"/n26/campaigns/{campaign.pk}/")
        assert [line.over_budget for line in response.context["sheet"].gangs] == [True]
        assert island_props(response.content, "campaign-gangs")["gangs"][0][
            "overBudget"
        ]


class TestNothingTypedIntoAnAddressIsAServerError:
    """Malformed IDs must produce a validation message or 404 rather than a server error."""

    @pytest.fixture
    def gone(self, campaign):
        return f"/n26/campaigns/{campaign.pk}/players/add/"

    def test_a_post_with_no_account_says_so(self, client, campaign, gone):
        response = client.post(gone, {"message": "hello"}, follow=True)
        assert response.status_code == 200
        assert "no longer exists" in response.content.decode()

    def test_a_post_naming_nonsense_says_so(self, client, campaign, gone):
        response = client.post(gone, {"user": "not-a-number"}, follow=True)
        assert response.status_code == 200
        assert "no longer exists" in response.content.decode()

    def test_an_invite_parameter_of_nonsense_draws_the_page(
        self, client, campaign, gone
    ):
        assert client.get(f"{gone}?invite=not-a-number").status_code == 200

    def test_removing_a_participant_by_nonsense_is_a_404(self, client, campaign):
        address = f"/n26/campaigns/{campaign.pk}/players/not-a-number/remove/"
        assert client.get(address).status_code == 404

    def test_answering_at_a_malformed_campaign_is_a_404(self, client, arbitrator):
        response = client.post(
            "/n26/campaigns/not-a-ulid/invitation/", {"answer": "accept"}
        )
        assert response.status_code == 404


class TestTheArbitratorIsNotAParticipant:
    """Reject direct invitations to the arbitrator as well as excluding them from search."""

    def test_inviting_the_owner_is_refused_in_words(self, client, campaign, arbitrator):
        response = client.post(
            f"/n26/campaigns/{campaign.pk}/players/add/",
            {"user": str(arbitrator.pk)},
            follow=True,
        )
        assert "an arbitrator cannot also be a player" in response.content.decode()
        assert not CampaignParticipant.objects.exists()

    def test_an_account_switched_off_is_not_invited(self, client, campaign):
        gone = User.objects.create_user("retired", is_active=False)
        response = client.post(
            f"/n26/campaigns/{campaign.pk}/players/add/",
            {"user": str(gone.pk)},
            follow=True,
        )
        assert "no longer exists" in response.content.decode()
        assert not CampaignParticipant.objects.exists()


class TestCampaignListingFacts:
    def test_home_and_list_name_the_arbitrator_type_status_and_counts(
        self, client, campaign
    ):
        from bs4 import BeautifulSoup

        from n26.tests.test_react_helpers import island_props

        home = client.get("/n26/?tab=Campaigns")
        soup = BeautifulSoup(home.content, "html.parser")
        row = next(
            row
            for row in soup.select("[data-record-row]")
            if "Dust Falls" in row.get_text()
        )
        text = row.get_text(" ", strip=True)
        assert campaign.campaign_type.name in text
        assert "Arbitrator:" not in text and "arbitrator" in text
        assert "Pre-campaign" in text
        assert "0 gangs" in text and "0 battles" in text
        assert not row.find("button")
        assert "Edit" not in text

        listed = island_props(client.get("/n26/campaigns/"), "campaign-index")["rows"][
            0
        ]
        assert listed["type"] == campaign.campaign_type.name
        assert listed["owner"]["name"] == campaign.owner.username
        assert listed["status"] == "Pre-campaign"
        assert (listed["gangs"], listed["battles"]) == (0, 0)
        assert "Arbitrator:" not in client.get("/n26/campaigns/").content.decode()

    def test_campaign_rows_add_no_queries_as_the_list_grows(
        self, client, campaign, campaign_type, arbitrator
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def queries():
            client.get("/n26/campaigns/")
            with CaptureQueriesContext(connection) as captured:
                assert client.get("/n26/campaigns/").status_code == 200
            return len(captured)

        before = queries()
        for index in range(5):
            found_campaign(f"More {index}", campaign_type, owner=arbitrator)
        assert queries() == before

    @pytest.mark.parametrize("nested_loops", ["on", "off"])
    def test_counts_do_not_join_memberships_to_battle_history(
        self, client, campaign, gang_type, nested_loops
    ):
        from datetime import date

        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.campaigns import campaign_operation
        from n26.tests.sandbox.actions import join_campaign

        for index in range(12):
            player = User.objects.create_user(f"campaign-player-{index}")
            seat(campaign, player)
            gang = found_gang(f"Gang {index}", gang_type, owner=player)
            join_campaign(gang, campaign)
        with campaign_operation(campaign, actor=campaign.owner) as op:
            for index in range(120):
                op.record_battle(date(2026, 8, 3), scenario=f"Battle {index}")

        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('enable_nestloop', %s, true)", [nested_loops]
            )

        counted_tables = {CampaignMembership._meta.db_table, Battle._meta.db_table}

        def joined_relations(node):
            if node["Node Type"] == "Aggregate":
                return set()
            tables = {node["Relation Name"]} if "Relation Name" in node else set()
            for child in node.get("Plans", []):
                # Correlated counts are evaluated separately from a join's inputs.
                if child.get("Parent Relationship") not in {"SubPlan", "InitPlan"}:
                    tables.update(joined_relations(child))
            return tables

        def joins(node):
            if "Join Type" in node:
                yield node
            for child in node.get("Plans", []):
                yield from joins(child)

        for url in ["/n26/?tab=Campaigns", "/n26/campaigns/"]:
            with CaptureQueriesContext(connection) as captured:
                response = client.get(url)
            row = response.context["campaigns"][0]
            assert (row.active_gangs, row.battle_count) == (12, 120)
            sql = next(
                query["sql"]
                for query in captured
                if 'AS "active_gangs"' in query["sql"]
            )
            with connection.cursor() as cursor:
                cursor.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + sql)
                plan = cursor.fetchone()[0][0]["Plan"]

            for node in joins(plan):
                assert not counted_tables <= joined_relations(node), node


def test_submitted_campaign_search_matches_the_type_shown_in_live_search(
    client, campaign
):
    response = client.get(reverse("n26-campaigns"), {"q": campaign.campaign_type.name})
    assert response.status_code == 200
    assert campaign.pk in {row.pk for row in response.context["campaigns"]}
