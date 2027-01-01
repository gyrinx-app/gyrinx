"""Dashboard header links and responsive placement for Patreon and Discord."""

from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core import icons
from n26.core.models import Gang
from n26.tests.sandbox.actions import found_campaign, join_campaign
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def tester(db):
    """The signed-in person these tests look at the app as."""
    return User.objects.create_user("player")


@pytest.fixture
def header(client, tester):
    """The page from the greeting to the button, and nothing after it.

    Sliced rather than searched, because the footer links to Discord as
    well: a bare substring search over the page could not tell the
    header's mark from the one three screens down. The slice ends at the
    button’s label so the check also covers their order in the source.
    """
    client.force_login(tester)
    body = client.get(reverse("n26-dashboard")).content.decode()
    start = body.index("Hello,")
    return body[start : body.index("Create gang", start)]


class TestTheMarksBesideTheAction:
    """Two links, drawn as logos, in the row that holds Create gang."""

    def test_patreon_leads_to_the_project_page(self, header):
        assert 'href="https://www.patreon.com/c/Gyrinx"' in header

    def test_discord_leads_to_the_same_room_the_footer_does(self, header):
        assert 'href="https://discord.gg/WnJFKfyEuj"' in header

    def test_the_marks_open_in_a_new_tab(self, header):
        # Both marks leave the app; rel=noopener rides every target=_blank.
        assert header.count('target="_blank"') >= 2
        assert header.count('rel="noopener"') >= 2

    def test_each_one_says_what_it_is(self, header):
        """A link whose whole content is a drawing has no text to read
        out, so the name is on the link itself."""
        assert 'aria-label="Gyrinx on Patreon"' in header
        assert 'aria-label="Gyrinx on Discord"' in header

    def test_the_marks_are_the_approved_drawings(self, header):
        assert str(icons.resolve("patreon").body) in header
        assert str(icons.resolve("discord").body) in header

    def test_patreon_is_drawn_on_its_own_canvas(self, header):
        """The resolver keeps the mark as published, on a 1080 grid. On
        the 24 one the rest of the set uses, the page would show the
        top-left corner of it magnified past recognition."""
        # The host fallback parser lowercases SVG attribute names.
        assert 'viewbox="0 0 1080 1080"' in header.lower()

    def test_the_marks_take_the_colour_of_the_text_around_them(self, header):
        """Use currentColor so brand marks follow the surrounding theme colour."""
        assert 'fill="currentColor"' in header
        assert "#FFFFFF" not in header


@pytest.mark.parametrize("tab", ["Gangs", "Campaigns"])
def test_search_leaves_creation_as_the_primary_action(client, tester, tab):
    client.force_login(tester)
    response = client.get(reverse("n26-dashboard"), {"tab": tab})
    page = BeautifulSoup(response.content, "html.parser")
    primary = page.select("main a.bg-accent")
    assert [link.get_text(strip=True) for link in primary] == ["Create gang"]
    assert primary[0]["href"] == reverse("n26-create-gang")
    search = page.select_one("[data-record-table] button[type=submit]")
    assert search.get_text(strip=True) == "Search"
    assert "n26-button-default" in search["class"]


class TestTheHomeTabQuery:
    """?tab= is the URL for the home strip. An unknown name falls back
    to Gangs so the page always opens a panel."""

    def test_campaigns_is_the_open_tab_when_the_query_says_so(self, client, tester):
        client.force_login(tester)
        response = client.get(reverse("n26-dashboard"), {"tab": "Campaigns"})
        assert island_props(response, "dashboard-tabs")["selected"] == "Campaigns"

    def test_an_unknown_name_opens_gangs(self, client, tester):
        client.force_login(tester)
        response = client.get(reverse("n26-dashboard"), {"tab": "Nope"})
        assert island_props(response, "dashboard-tabs")["selected"] == "Gangs"


def test_home_island_carries_the_greeting_and_latest_updates(client, tester):
    client.force_login(tester)
    props = island_props(client.get(reverse("n26-dashboard")), "dashboard-tabs")
    assert props["person"]["name"] == tester.username
    assert props["person"]["href"]
    assert props["patreonHref"] == "https://www.patreon.com/c/Gyrinx"
    assert props["discordHref"] == "https://discord.gg/WnJFKfyEuj"
    assert props["patreonIcon"]["props"]["viewBox"] == "0 0 1080 1080"
    assert props["discordIcon"]["tag"] == "svg"
    assert props["changelog"]["heading"] == "Latest updates"
    assert props["changelog"]["empty"] == "Nothing new yet."
    assert props["changelog"]["href"] == "/changelog/?tag=N26"
    assert props["changelog"]["preview"] == 5
    assert props["changelog"]["entries"] == []
    assert props["newGangHref"] == reverse("n26-create-gang")
    assert props["newCampaignHref"] == reverse("n26-create-campaign")


def test_home_island_carries_changelog_flairs(client, tester, default_pack):
    from gyrinx.site.models import ChangelogEntry, ChangelogEntryTag

    tag, _ = ChangelogEntryTag.objects.get_or_create(name="N26")
    entry = ChangelogEntry.objects.create(
        date="2026-08-07",
        title="Trading post",
        flair_text="New",
        flair_colour="teal",
        flair_pulse=True,
        second_flair_text="Updated",
        second_flair_colour="violet",
    )
    entry.tags.add(tag)
    client.force_login(tester)
    props = island_props(client.get(reverse("n26-dashboard")), "dashboard-tabs")
    (row,) = props["changelog"]["entries"]
    assert row["flairs"] == [
        {"text": "New", "colour": "teal", "pulse": True},
        {"text": "Updated", "colour": "violet", "pulse": False},
    ]
    body = client.get(reverse("n26-dashboard")).content.decode()
    assert "New" in body
    assert "Updated" in body


def test_home_offers_all_three_sections_without_javascript(client, tester):
    client.force_login(tester)
    response = client.get(reverse("n26-dashboard"))
    props = island_props(response, "dashboard-tabs")
    assert props["tabs"] == ["Gangs", "Campaigns", "Content Packs"]
    soup = BeautifulSoup(response.content, "html.parser")
    nav = soup.find("nav", attrs={"aria-label": "Home sections"})
    links = nav.find_all("a")
    assert [link.get_text(strip=True) for link in links] == [
        "Gangs",
        "Campaigns",
        "Content packs",
    ]
    assert parse_qs(urlsplit(links[-1]["href"]).query) == {"tab": ["Content Packs"]}


ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
    '<circle cx="12" cy="12" r="9" fill="currentColor"/></svg>'
)


def flat(body):
    return body.replace(" ", "").replace("\n", "")


class TestTheGangRows:
    """A home row draws the gang type's artwork beside the wealth strip and
    an actions menu in place of the Edit button. The Gangs page keeps its
    button."""

    @pytest.fixture
    def gang(self, tester, gang_type):
        return Gang.objects.create(
            name="The Ashen Choir", owner=tester, gang_type=gang_type
        )

    @pytest.mark.parametrize("colour", ["ink", "rose", "green", ""])
    def test_home_swatch_uses_the_theme_colour(self, client, tester, gang_type, colour):
        Gang.objects.create(
            name="Outies", owner=tester, gang_type=gang_type, colour=colour
        )
        client.force_login(tester)
        response = client.get(reverse("n26-dashboard"))
        (row,) = island_props(response, "dashboard-tabs")["gangs"]
        assert row["colour"] == (f"var(--color-{colour}-500)" if colour else "")

    def test_campaign_links_from_the_type_line_without_javascript(
        self, client, tester, gang, campaign_type
    ):
        campaign = found_campaign("Flaying", campaign_type, owner=tester)
        join_campaign(gang, campaign)
        client.force_login(tester)
        response = client.get(reverse("n26-dashboard"))
        soup = BeautifulSoup(response.content, "html.parser")
        line = soup.select_one("[data-record-row] p")
        assert " ".join(line.stripped_strings) == f"{gang.gang_type} · Flaying"
        assert line.a["href"] == reverse("n26-campaign", args=[campaign.pk])

    def test_a_home_row_has_no_edit_button(self, client, tester, gang):
        client.force_login(tester)
        body = client.get(reverse("n26-dashboard")).content.decode()
        assert "The Ashen Choir" in body
        assert ">Edit<" not in flat(body)

    def test_a_home_row_has_a_menu_of_gang_actions(self, client, tester, gang):
        client.force_login(tester)
        response = client.get(reverse("n26-dashboard"))
        assert 'aria-label="Actions for The Ashen Choir"' in response.content.decode()
        (row,) = island_props(response, "dashboard-tabs")["gangs"]
        assert [row[key] for key in ("href", "editHref", "printHref")] == [
            reverse("n26-gang", args=[gang.pk]),
            reverse("n26-edit-gang", args=[gang.pk]),
            reverse("n26-print-setup", args=[gang.pk]),
        ]

    def test_the_home_rows_cost_no_query_per_gang(
        self, client, tester, gang, gang_type
    ):
        """Each row draws its menu from the row's own addresses, so the
        page asks the database the same questions however many gangs it
        lists."""
        client.force_login(tester)
        url = reverse("n26-dashboard")
        client.get(url)
        with CaptureQueriesContext(connection) as one:
            client.get(url)

        for name in ("The Bad Girls", "Cold Iron", "Rust Choir"):
            Gang.objects.create(name=name, owner=tester, gang_type=gang_type)
        with CaptureQueriesContext(connection) as four:
            response = client.get(url)

        assert len(island_props(response, "dashboard-tabs")["gangs"]) == 4
        assert len(four) == len(one)

    def test_a_home_row_draws_the_gang_type_artwork(
        self, client, tester, gang, store_artwork
    ):
        gang.gang_type.icon_url = store_artwork(ICON, "choir.svg")
        gang.gang_type.save(update_fields=["icon_url"])
        client.force_login(tester)
        body = client.get(reverse("n26-dashboard")).content.decode()
        soup = BeautifulSoup(body, "html.parser")
        assert soup.select_one('.n26-gang-totals .n26-icon-inline svg circle[r="9"]')

    def test_the_gangs_page_links_to_the_sheet_without_a_menu(
        self, client, tester, gang
    ):
        client.force_login(tester)
        response = client.get(reverse("n26-gangs"))
        row = island_props(response, "gang-index")["rows"][0]
        assert row["href"] == reverse("n26-gang", args=[gang.pk])
        assert "Actions for The Ashen Choir" not in response.content.decode()


def test_native_campaign_panel_counts_real_rows_and_keeps_submitters(client, tester):
    from n26.core.campaigns import campaign_operation
    from n26.library.authoring import create_campaign_type
    from n26.tests.sandbox.actions import found_campaign

    kind = create_campaign_type("League")
    found_campaign("Home league", kind, owner=tester)
    arbitrator = User.objects.create_user("arbitrator")
    invitation = found_campaign("Invited league", kind, owner=arbitrator)
    with campaign_operation(invitation, actor=arbitrator) as act:
        act.invite(tester)
    client.force_login(tester)

    response = client.get(reverse("n26-dashboard"), {"tab": "Campaigns"})
    soup = BeautifulSoup(response.content, "html.parser")
    host = soup.select_one('[data-react-name="dashboard-tabs"]')
    assert host.select_one("[data-record-count]").get_text(strip=True) == "1"
    assert host.select_one("[data-record-empty]").has_attr("hidden")
    submitters = host.select("button[type=submit]")
    assert [button.get_text(strip=True) for button in submitters] == [
        "Accept",
        "Decline",
        "Search",
    ]
