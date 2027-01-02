"""Switcher destinations, ownership boundaries and query counts.

Verify initial destinations and paginated switcher_rows use the same visibility
rules. Gang switchers offer the viewer's gangs; fighter switchers offer the
current gang's roster on the corresponding screen.
"""

import pytest
from django.contrib.auth.models import User
from django.test import RequestFactory
from django.urls import reverse

from n26.core.models import Gang
from n26.core.navigation import (
    SWITCHER_PAGE,
    campaign_switcher,
    fighter_switcher,
    gang_switcher,
    owned_gangs,
    places_switcher,
)

pytestmark = [pytest.mark.django_db, pytest.mark.core]


@pytest.fixture
def tester(db):
    """The signed-in person these tests look at the app as."""
    return User.objects.create_user("player")


@pytest.fixture
def stranger(db):
    return User.objects.create_user("someone-else")


@pytest.fixture
def author(db):
    """Staff, and so the one reader the authoring places are offered to."""
    return User.objects.create_user("author", is_staff=True)


@pytest.fixture
def make_gang(gang_type, tester):
    def make(name, owner=None):
        return Gang.objects.create(
            name=name,
            owner=owner or tester,
            gang_type=gang_type,
            starting_credits=1000,
            credits=1000,
        )

    return make


def request_for(user):
    request = RequestFactory().get("/n26/")
    request.user = user
    return request


class TestWhoseGangsAreListed:
    """The switcher is built from the viewer's own roster and nothing else."""

    def test_it_lists_the_viewers_gangs(self, tester, make_gang):
        make_gang("The Ashen Choir")
        make_gang("Pit of Teeth")
        switcher = gang_switcher(request_for(tester), make_gang("Salt and Iron"))
        assert {item.label for item in switcher.items} == {
            "The Ashen Choir",
            "Pit of Teeth",
            "Salt and Iron",
        }

    def test_someone_elses_gangs_are_not_in_it(self, tester, stranger, make_gang):
        mine = make_gang("The Ashen Choir")
        make_gang("Their Gang", owner=stranger)
        switcher = gang_switcher(request_for(tester), mine)
        assert [item.label for item in switcher.items] == ["The Ashen Choir"]

    def test_a_deleted_gang_is_not_offered(self, tester, make_gang):
        mine = make_gang("The Ashen Choir")
        make_gang("Gone").archive()
        switcher = gang_switcher(request_for(tester), mine)
        assert [item.label for item in switcher.items] == ["The Ashen Choir"]

    def test_the_gang_you_are_on_is_marked(self, tester, make_gang):
        make_gang("Pit of Teeth")
        here = make_gang("The Ashen Choir")
        switcher = gang_switcher(request_for(tester), here)
        marked = [item.label for item in switcher.items if item.current]
        assert marked == ["The Ashen Choir"]
        assert switcher.label == "The Ashen Choir"

    def test_the_gang_you_are_on_is_in_the_first_page(self, tester, make_gang):
        """Include the current gang even when its sorted position falls on a later page."""
        for index in range(SWITCHER_PAGE + 2):
            make_gang(f"Gang {index:02d}")
        here = make_gang("Zzz, the last one")
        switcher = gang_switcher(request_for(tester), here)
        assert switcher.items[0].label == "Zzz, the last one"
        assert switcher.items[0].current


class TestWhatItCosts:
    """Drawer and bar share one gang query regardless of list size."""

    def test_the_list_is_read_once_per_request(
        self, tester, make_gang, django_assert_num_queries
    ):
        here = make_gang("The Ashen Choir")
        request = request_for(tester)
        with django_assert_num_queries(1):
            owned_gangs(request)
            gang_switcher(request, here)
            owned_gangs(request)

    def test_the_query_does_not_grow_with_the_roster(
        self, tester, make_gang, django_assert_num_queries
    ):
        here = make_gang("The Ashen Choir")
        with django_assert_num_queries(1):
            gang_switcher(request_for(tester), here)
        for index in range(SWITCHER_PAGE + 5):
            make_gang(f"Gang {index:02d}")
        with django_assert_num_queries(1):
            gang_switcher(request_for(tester), here)


class TestThePlaces:
    """The default bar switcher on a page that is not one of anything lists
    the app itself, so the keyboard way into the bar lands everywhere."""

    @pytest.mark.parametrize("signed_in", [False, True])
    def test_home_in_the_header_drawer_and_pages(self, client, tester, signed_in):
        import json

        from bs4 import BeautifulSoup
        from django.contrib.auth.models import AnonymousUser
        from django.template.loader import render_to_string

        if signed_in:
            client.force_login(tester)
        home = reverse("n26-dashboard") if signed_in else "/"
        # The shell also renders in isolation, without a request.
        for page in (
            client.get(reverse("changelog")).content,
            render_to_string(
                "n26/layouts/base.html",
                {"user": tester if signed_in else AnonymousUser()},
            ),
        ):
            soup = BeautifulSoup(page, "html.parser")
            header = soup.select_one("header.n26-site-nav")
            brand = header.select_one(".n26-site-brand")
            assert brand["href"] == home
            assert brand["aria-label"] == "Gyrinx"
            drawer = header.select_one('template[x-teleport="body"]')
            for menu in (drawer, header.find_all("noscript")[-1]):
                assert menu.find("a", string="Home")["href"] == home
            host = header.select_one('[data-react-name="quick-switcher"]')
            props = json.loads(soup.find(id=host["data-react-props"]).string)
            assert {"label": "Home", "href": home} in props["items"]

    def test_it_lists_the_apps_places(self, author):
        switcher = places_switcher(request_for(author))
        assert [item.label for item in switcher.items] == [
            "Home",
            "Gangs",
            "Campaigns",
            "Help",
            "Content management",
            "Action builder",
            "Actions",
            "Staged content",
            "Modifiers",
            "Foundations",
            "Visit Trading Post",
            "Ingest",
            "Documentation",
        ]

    def test_changelog_switcher_requires_editor_access(self, author, settings):
        settings.CHANGELOG_EDITOR_ENABLED = True
        request = request_for(author)
        assert "Changelog" not in [
            item.label for item in places_switcher(request).items
        ]
        author.is_superuser = True
        assert places_switcher(request, here="changelog").href == reverse(
            "changelog-list"
        )
        settings.CHANGELOG_EDITOR_ENABLED = False
        assert "Changelog" not in [
            item.label for item in places_switcher(request).items
        ]

    def test_pages_switcher_requires_editor_access(
        self, author, settings, django_assert_num_queries
    ):
        settings.FLATPAGE_EDITOR_ENABLED = True
        request = request_for(author)
        assert "Pages" not in [item.label for item in places_switcher(request).items]
        author.is_superuser = True
        with django_assert_num_queries(0):
            switcher = places_switcher(request, here="pages")
        assert switcher.href == reverse("flatpage-list")
        settings.FLATPAGE_EDITOR_ENABLED = False
        assert "Pages" not in [item.label for item in places_switcher(request).items]

    def test_campaigns_are_one_of_the_places(self, tester, django_assert_num_queries):
        with django_assert_num_queries(0):
            switcher = places_switcher(request_for(tester), here="campaigns")
        assert [item.label for item in switcher.items] == [
            "Home",
            "Gangs",
            "Campaigns",
            "Help",
        ]
        assert switcher.label == "Campaigns"
        assert switcher.href == reverse("n26-campaigns")
        assert [item.label for item in switcher.items if item.current] == ["Campaigns"]

    def test_the_guides_are_one_of_the_places(self, tester):
        """A written-out path rather than a reversed route: the guides are
        flatpages, addressed by the URL they are stored under."""
        switcher = places_switcher(request_for(tester))
        labels = [item.label for item in switcher.items]
        assert labels.index("Help") == labels.index("Campaigns") + 1
        assert [item.href for item in switcher.items if item.label == "Help"] == [
            "/help/n26/"
        ]

    def test_authoring_is_not_offered_to_a_reader_who_does_not_write(self, stranger):
        """The drawer draws the authoring section for staff only, and a
        switcher that named those pages for everyone would be the drawer
        disagreeing with itself."""
        switcher = places_switcher(request_for(stranger))
        assert [item.label for item in switcher.items] == [
            "Home",
            "Gangs",
            "Campaigns",
            "Help",
        ]

    def test_naming_the_place_turns_the_leading_link_on(self, tester):
        """The linked shape: a page that is one of the places names itself
        as the way back to itself, exactly as a gang's screens do."""
        switcher = places_switcher(request_for(tester), here="home")
        assert switcher.label == "Home"
        assert switcher.href == reverse("n26-dashboard")
        assert [item.label for item in switcher.items if item.current] == ["Home"]

    def test_a_page_that_is_no_place_gets_the_chevron_alone(self, tester):
        switcher = places_switcher(request_for(tester))
        assert switcher.label == ""
        assert not any(item.current for item in switcher.items)


@pytest.fixture
def hire(tester, make_profile, make_statline):
    """Put a fighter on a gang's roster, by name.

    Free, so a test can fill a roster past the cap without the gang running
    out of credits half way.
    """
    from n26.core.operations import operation

    profile = make_profile("Ganger", price=0)
    make_statline(profile)

    def _hire(gang, name):
        with operation(gang, actor=tester) as op:
            return op.hire(profile, name)

    return _hire


class TestWhichFightersAreListed:
    """Fighter switchers list only the current gang's roster."""

    def test_it_lists_the_gangs_own_fighters(self, make_gang, hire):
        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        hire(gang, "Karn")
        switcher = fighter_switcher(gang, here)
        assert {item.label for item in switcher.items} == {"Vex", "Karn"}

    def test_another_gangs_fighters_are_not_in_it(
        self, tester, stranger, make_gang, hire
    ):
        """Including one would be a way of finding out that someone else's
        fighter exists, and what they called it."""
        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        hire(make_gang("Their Gang", owner=stranger), "Their Fighter")
        hire(make_gang("Pit of Teeth"), "My Other Fighter")
        switcher = fighter_switcher(gang, here)
        assert [item.label for item in switcher.items] == ["Vex"]

    def test_a_fighter_off_the_roster_is_not_offered(self, make_gang, hire):
        """Leaving the gang is the membership being archived, which is what
        the sheet reads too — so the switcher and the sheet agree on who is
        in the gang."""
        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        gone = hire(gang, "Karn")
        gone.membership.archive()
        switcher = fighter_switcher(gang, here)
        assert [item.label for item in switcher.items] == ["Vex"]

    def test_every_row_leads_to_the_screen_it_is_drawn_on(self, make_gang, hire):
        """Switching fighters preserves the current workflow screen."""
        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        other = hire(gang, "Karn")
        switcher = fighter_switcher(gang, here, route="n26-skills")
        assert {item.href for item in switcher.items} == {
            reverse("n26-skills", args=[here.pk]),
            reverse("n26-skills", args=[other.pk]),
        }
        assert switcher.menu_label == "Select skills for another fighter"

    def test_the_kit_screen_is_where_it_leads_by_default(self, make_gang, hire):
        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        switcher = fighter_switcher(gang, here)
        assert [item.href for item in switcher.items] == [
            reverse("n26-equip", args=[here.pk])
        ]
        assert switcher.menu_label == "Equip another fighter"

    def test_a_screen_with_no_address_of_its_own_leads_to_the_kit_screen(
        self, make_gang, hire
    ):
        """A choice slot names one card and one question, so there is no
        such page for anybody else. Rather than leave the control off those
        screens, the rows go to the page every fighter has."""
        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        switcher = fighter_switcher(gang, here, route="n26-choose")
        assert [item.href for item in switcher.items] == [
            reverse("n26-equip", args=[here.pk])
        ]
        assert switcher.menu_label == "Equip another fighter"

    def test_the_fighter_you_are_on_is_in_the_first_page(self, make_gang, hire):
        gang = make_gang("The Ashen Choir")
        for index in range(SWITCHER_PAGE + 2):
            hire(gang, f"Fighter {index:02d}")
        here = hire(gang, "Zzz, the last one")
        switcher = fighter_switcher(gang, here)
        assert switcher.items[0].label == "Zzz, the last one"
        assert switcher.items[0].current

    def test_the_query_does_not_grow_with_the_roster(
        self, make_gang, hire, django_assert_num_queries
    ):
        """One query for the first page, on a screen a player opens for
        every fighter in turn — so a big gang must cost it what a small one
        does."""
        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        with django_assert_num_queries(1):
            fighter_switcher(gang, here)
        for index in range(SWITCHER_PAGE + 5):
            hire(gang, f"Fighter {index:02d}")
        with django_assert_num_queries(1):
            fighter_switcher(gang, here)


class TestTheBar:
    """What a gang's screens actually put in the HTML."""

    def test_the_gang_sheet_names_its_gang_in_the_bar(self, client, tester, make_gang):
        here = make_gang("The Ashen Choir")
        other = make_gang("Pit of Teeth")
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[here.pk])).content.decode()
        assert 'aria-label="Switch to another gang"' in body
        # The other gang is a real link in the HTML, not something the panel
        # fetches when it opens.
        assert reverse("n26-gang", args=[other.pk]) in body
        assert 'aria-current="page"' in body

    def test_the_bar_is_an_index_that_reads_the_rest_of_the_list(
        self, client, tester, make_gang
    ):
        """Pass the initial page and source URL so every gang remains reachable."""
        import json

        from bs4 import BeautifulSoup

        here = make_gang("The Ashen Choir")
        for index in range(SWITCHER_PAGE + 1):
            make_gang(f"Gang {index:02d}")
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[here.pk])).content.decode()
        soup = BeautifulSoup(body, "html.parser")
        props = [
            json.loads(soup.find(id=host["data-react-props"]).string)
            for host in soup.select("[data-react-module]")
        ]
        bar = next(p for p in props if p["menuLabel"] == "Switch to another gang")
        assert bar["source"] == reverse("n26-switcher-rows", args=["gangs"])
        assert bar["next"] == SWITCHER_PAGE
        assert bar["current"] == reverse("n26-gang", args=[here.pk])
        assert bar["hotkey"] == "f"
        # The first page, with the gang being looked at rescued in front.
        assert len(bar["items"]) == SWITCHER_PAGE + 1
        assert bar["items"][0]["href"] == bar["current"]

    def test_a_fighters_screen_names_the_gang(
        self, client, tester, make_gang, make_profile, make_statline
    ):
        """The bar names the gang while the page heading names its fighter."""
        from n26.core.operations import operation

        here = make_gang("The Ashen Choir")
        make_gang("Pit of Teeth")
        profile = make_profile("Ganger", price=55)
        make_statline(profile)
        with operation(here, actor=tester) as op:
            fighter = op.hire(profile, "Vex")
        client.force_login(tester)
        body = client.get(reverse("n26-equip", args=[fighter.pk])).content.decode()
        assert 'aria-label="Switch to another gang"' in body
        assert "Pit of Teeth" in body

    def test_a_page_that_is_not_one_of_a_gang_offers_the_apps_places(
        self, client, tester, make_gang
    ):
        """The gangs listing is no one gang, so the bar switches pages
        instead — named, because the listing is one of the app's places,
        with the same chord every bar switcher answers."""
        make_gang("The Ashen Choir")
        client.force_login(tester)
        body = client.get(reverse("n26-gangs")).content.decode()
        assert 'aria-label="Switch to another gang"' not in body
        assert 'aria-label="Go to another page"' in body
        assert reverse("n26-dashboard") in body
        assert "(⌥⇧F)" in body

    def test_the_dashboard_names_itself_in_the_bar(self, client, tester):
        client.force_login(tester)
        body = client.get(reverse("n26-dashboard")).content.decode()
        assert 'aria-label="Go to another page"' in body
        assert ">Home</span>" in body
        assert reverse("n26-gangs") in body

    def test_the_bar_and_the_heading_answer_different_chords(
        self, client, tester, make_gang
    ):
        """⌥⇧F is the bar's switcher and ⌥⇧R the heading's, on every screen
        that has both — two controls answering one chord would both open."""
        here = make_gang("The Ashen Choir")
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[here.pk])).content.decode()
        assert 'aria-keyshortcuts="Alt+Shift+F"' in body
        assert 'aria-keyshortcuts="Alt+Shift+R"' in body
        assert "(⌥⇧F)" in body
        assert "(⌥⇧R)" in body


class TestTheHeading:
    """A page's own name gets a switcher too, and it switches whatever the
    name is — which is not always what the bar is showing."""

    def test_the_gang_sheet_offers_the_others_beside_its_name(
        self, client, tester, make_gang
    ):
        """Repeated gang switchers use distinct accessible names."""
        here = make_gang("The Ashen Choir")
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[here.pk])).content.decode()
        assert 'aria-label="Switch to another gang"' in body
        assert 'aria-label="Your other gangs"' in body

    def test_the_gangs_beside_the_heading_cost_nothing_extra(
        self, client, tester, make_gang
    ):
        """Both switchers and the drawer read the same memoised list, so
        drawing it a second time on the same page is free."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        here = make_gang("The Ashen Choir")
        for index in range(5):
            make_gang(f"Gang {index:02d}")
        client.force_login(tester)
        with CaptureQueriesContext(connection) as captured:
            assert client.get(reverse("n26-gang", args=[here.pk])).status_code == 200
        capped = [
            query
            for query in captured.captured_queries
            if f"LIMIT {SWITCHER_PAGE + 1}" in query["sql"]
            and "n26_gang" in query["sql"]
        ]
        assert len(capped) == 1

    def test_the_equip_screen_offers_the_gangs_other_fighters(
        self, client, tester, make_gang, hire
    ):
        """The bar switches gangs and the heading switches fighters. Both are
        on the screen, and the one beside "Equip Vex" is the one that moves a
        player to the next fighter."""
        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        other = hire(gang, "Karn")
        client.force_login(tester)
        response = client.get(reverse("n26-equip", args=[here.pk]))
        switcher = response.context["equip_props"]["model"]["switcher"]
        assert switcher["menuLabel"] == "Equip another fighter"
        assert switcher["current"] == reverse("n26-equip", args=[here.pk])
        assert reverse("n26-equip", args=[other.pk]) in [
            item["href"] for item in switcher["items"]
        ]
        assert 'aria-label="Switch to another gang"' in response.content.decode()

    def test_the_equip_screen_costs_the_same_whatever_the_roster(
        self, client, tester, make_gang, hire
    ):
        """A list of fighters on the screen of every fighter is exactly where
        a per-row query would hide: opened once per fighter, and worst on the
        gangs with the most of them."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        gang = make_gang("The Ashen Choir")
        here = hire(gang, "Vex")
        client.force_login(tester)
        url = reverse("n26-equip", args=[here.pk])
        # Once first: the session row is written on the first request of a
        # session and updated on the rest.
        client.get(url)

        with CaptureQueriesContext(connection) as alone:
            assert client.get(url).status_code == 200
        for index in range(SWITCHER_PAGE + 5):
            hire(gang, f"Fighter {index:02d}")
        with CaptureQueriesContext(connection) as crowded:
            assert client.get(url).status_code == 200

        assert len(crowded.captured_queries) == len(alone.captured_queries)


class TestTheColourScheme:
    """The control lives in the account menu; it still has to be there and
    still has to be able to set all three states."""

    def test_every_scheme_is_reachable_from_the_account_menu(
        self, client, tester, make_gang
    ):
        import json

        from bs4 import BeautifulSoup

        client.force_login(tester)
        soup = BeautifulSoup(client.get(reverse("n26-gangs")).content, "html.parser")
        host = soup.select_one('[data-react-name="account-menu"]')
        menu = json.loads(soup.find(id=host["data-react-props"]).string)
        (group,) = [e for e in menu["items"] if e.get("label") == "Theme"]
        (theme,) = group["items"]
        # ThemeChoice's own tests click each scheme; here all three reach it.
        assert [scheme for scheme, _, _ in theme["choices"]] == [
            "light",
            "dark",
            "system",
        ]

    def test_the_bar_no_longer_carries_a_toggle_for_a_signed_in_reader(
        self, client, tester
    ):
        """Its whole purpose in moving was the horizontal space, so a copy
        left behind in the bar would have bought nothing."""
        client.force_login(tester)
        body = client.get(reverse("n26-gangs")).content.decode()
        assert 'aria-label="Toggle dark mode"' not in body

    def test_a_visitor_with_no_account_menu_keeps_the_toggle(self, rf):
        """Signed-out layout rendering must retain a theme toggle without an account menu.

        Render the layout directly because the edition gate redirects anonymous visitors.
        """
        from django.contrib.auth.models import AnonymousUser
        from django.template.loader import render_to_string

        request = rf.get("/n26/")
        request.user = AnonymousUser()
        body = render_to_string(
            "n26/layouts/base.html", {"user": AnonymousUser()}, request=request
        )
        assert 'aria-label="Toggle dark mode"' in body


class TestWhoseCampaignsAreListed:
    """The same rules a gang's switcher follows, on the screens that belong
    to one campaign."""

    @pytest.fixture
    def make_campaign(self, tester, campaign_type):
        def make(name, owner=None):
            from n26.tests.sandbox.actions import found_campaign

            return found_campaign(name, campaign_type, owner=owner or tester)

        return make

    def test_it_lists_the_viewers_campaigns(self, tester, make_campaign):
        make_campaign("Ashfall")
        make_campaign("Sump City")
        switcher = campaign_switcher(request_for(tester), make_campaign("Dust Falls"))
        assert {item.label for item in switcher.items} == {
            "Ashfall",
            "Sump City",
            "Dust Falls",
        }

    def test_someone_elses_campaigns_are_not_in_it(
        self, tester, stranger, make_campaign
    ):
        mine = make_campaign("Ashfall")
        make_campaign("Theirs", owner=stranger)
        switcher = campaign_switcher(request_for(tester), mine)
        assert [item.label for item in switcher.items] == ["Ashfall"]

    def test_an_archived_campaign_is_not_offered(self, tester, make_campaign):
        mine = make_campaign("Ashfall")
        make_campaign("Gone").archive()
        switcher = campaign_switcher(request_for(tester), mine)
        assert [item.label for item in switcher.items] == ["Ashfall"]

    def test_the_campaign_you_are_on_is_marked(self, tester, make_campaign):
        make_campaign("Sump City")
        here = make_campaign("Ashfall")
        switcher = campaign_switcher(request_for(tester), here)
        assert [item.label for item in switcher.items if item.current] == ["Ashfall"]
        assert switcher.label == "Ashfall"

    def test_the_campaign_you_are_on_is_in_the_first_page(self, tester, make_campaign):
        """Include the current campaign even when it sorts beyond the first page."""
        for index in range(SWITCHER_PAGE + 2):
            make_campaign(f"Campaign {index:02d}")
        here = make_campaign("Zzz, the last one")
        switcher = campaign_switcher(request_for(tester), here)
        assert switcher.items[0].label == "Zzz, the last one"
        assert switcher.items[0].current

    def test_the_list_is_read_once_however_often_it_is_drawn(
        self, tester, make_campaign, django_assert_num_queries
    ):
        """Memoised on the request: a page drawing the bar and the switcher
        beside a heading would otherwise fetch the same campaigns twice."""
        for index in range(5):
            make_campaign(f"Campaign {index}")
        here = make_campaign("Ashfall")
        request = request_for(tester)
        with django_assert_num_queries(1):
            campaign_switcher(request, here)
            campaign_switcher(request, here)

    def test_the_rest_of_the_list_is_the_readers_campaigns(
        self, client, tester, make_campaign
    ):
        make_campaign("Ashfall")
        client.force_login(tester)
        url = reverse("n26-switcher-rows", args=["campaigns"])
        assert [item["label"] for item in client.get(url).json()["items"]] == [
            "Ashfall"
        ]


class TestTheRestOfTheList:
    """A switcher is an index: past the first page, the rows are read a page
    at a time, and a search looks at all of them — under the same rules
    about whose rows they are."""

    def rows(self, client, source, **params):
        response = client.get(reverse("n26-switcher-rows", args=[source]), params)
        assert response.status_code == 200
        return response.json()

    def test_a_long_list_says_there_is_more(self, tester, make_gang):
        for index in range(SWITCHER_PAGE + 1):
            make_gang(f"Gang {index:02d}")
        switcher = gang_switcher(request_for(tester), make_gang("Gang 00"))
        assert switcher.more
        assert len(switcher.items) == SWITCHER_PAGE
        assert switcher.source == reverse("n26-switcher-rows", args=["gangs"])

    def test_a_short_list_does_not(self, tester, make_gang):
        switcher = gang_switcher(request_for(tester), make_gang("The Ashen Choir"))
        assert not switcher.more

    def test_the_next_page_follows_the_first(self, client, tester, make_gang):
        for index in range(SWITCHER_PAGE + 3):
            make_gang(f"Gang {index:02d}")
        client.force_login(tester)
        page = self.rows(client, "gangs", offset=SWITCHER_PAGE)
        assert [item["label"] for item in page["items"]] == [
            f"Gang {index:02d}" for index in range(SWITCHER_PAGE, SWITCHER_PAGE + 3)
        ]
        assert page["next"] is None
        assert self.rows(client, "gangs")["next"] == SWITCHER_PAGE

    def test_a_search_finds_a_row_the_page_was_never_sent(
        self, client, tester, make_gang
    ):
        for index in range(SWITCHER_PAGE):
            make_gang(f"Gang {index:02d}")
        far = make_gang("Zzz, the last one")
        client.force_login(tester)
        page = self.rows(client, "gangs", q="the LAST")
        assert page["items"] == [
            {"label": "Zzz, the last one", "href": reverse("n26-gang", args=[far.pk])}
        ]

    def test_someone_elses_gangs_are_never_read(
        self, client, tester, stranger, make_gang
    ):
        make_gang("Their Gang", owner=stranger)
        client.force_login(tester)
        assert self.rows(client, "gangs", q="their")["items"] == []

    def test_a_visitor_is_sent_to_sign_in(self, client):
        response = client.get(reverse("n26-switcher-rows", args=["gangs"]))
        assert response.status_code == 302

    def test_an_unknown_list_is_not_found(self, client, tester):
        client.force_login(tester)
        assert (
            client.get(reverse("n26-switcher-rows", args=["nothing"])).status_code
            == 404
        )

    def test_a_nonsense_offset_reads_from_the_start(self, client, tester, make_gang):
        make_gang("The Ashen Choir")
        client.force_login(tester)
        assert len(self.rows(client, "gangs", offset="soon")["items"]) == 1

    def test_fighters_lead_to_the_screen_they_were_listed_from(
        self, client, tester, make_gang, hire
    ):
        gang = make_gang("The Ashen Choir")
        vex = hire(gang, "Vex")
        client.force_login(tester)
        page = self.rows(client, "fighters", gang=gang.pk, route="n26-skills")
        assert page["items"] == [
            {"label": "Vex", "href": reverse("n26-skills", args=[vex.pk])}
        ]
        switcher = fighter_switcher(gang, vex, route="n26-skills")
        assert switcher.source == (
            reverse("n26-switcher-rows", args=["fighters"])
            + f"?gang={gang.pk}&route=n26-skills"
        )

    def test_another_players_fighters_are_not_found(
        self, client, tester, stranger, make_gang, hire
    ):
        theirs = make_gang("Their Gang", owner=stranger)
        hire(theirs, "Vex")
        client.force_login(tester)
        url = reverse("n26-switcher-rows", args=["fighters"])
        assert client.get(url, {"gang": theirs.pk}).status_code == 404
        assert client.get(url, {"gang": "not-a-ulid"}).status_code == 404

    def test_the_authoring_lists_are_for_staff(self, client, tester):
        client.force_login(tester)
        url = reverse("n26-switcher-rows", args=["siblings"])
        assert client.get(url, {"kind": "weapon"}).status_code == 404

    def test_an_author_finds_a_row_by_the_qualifier_its_label_shows(
        self, client, author, default_pack
    ):
        from n26.library.authoring import create_rule

        create_rule("Lead Ritual", qualifier="Cawdor")
        create_rule("Lead Ritual", qualifier="Delaque")
        client.force_login(author)
        page = self.rows(client, "siblings", kind="rule", q="delaque")
        assert [item["label"] for item in page["items"]] == ["Lead Ritual — Delaque"]

    def test_an_unknown_kind_is_not_found(self, client, author):
        client.force_login(author)
        url = reverse("n26-switcher-rows", args=["siblings"])
        assert client.get(url, {"kind": "nothing"}).status_code == 404

    def test_a_weapons_profiles_are_read_by_staff_only(
        self, client, author, tester, default_pack
    ):
        from n26.library.authoring import add_weapon_profile, create_weapon

        weapon = create_weapon("Autogun")
        add_weapon_profile(weapon, name="Warp round")
        url = reverse("n26-switcher-rows", args=["weapon-profiles"])
        client.force_login(tester)
        assert client.get(url, {"weapon": weapon.pk}).status_code == 404
        client.force_login(author)
        assert client.get(url, {"weapon": "not-a-ulid"}).status_code == 404
        page = self.rows(client, "weapon-profiles", weapon=weapon.pk, q="warp")
        assert [item["label"] for item in page["items"]] == ["Warp round (Autogun)"]

    def test_a_fighter_screen_with_no_address_of_its_own_leads_to_the_kit(
        self, client, tester, make_gang, hire
    ):
        gang = make_gang("The Ashen Choir")
        vex = hire(gang, "Vex")
        client.force_login(tester)
        page = self.rows(client, "fighters", gang=gang.pk, route="n26-choose")
        assert page["items"][0]["href"] == reverse("n26-equip", args=[vex.pk])

    def test_the_drawer_lists_the_first_few_gangs_only(self, tester, make_gang):
        from n26.core.navigation import DRAWER_GANGS

        for index in range(DRAWER_GANGS + 3):
            make_gang(f"Gang {index:02d}")
        assert len(owned_gangs(request_for(tester))) == DRAWER_GANGS

    def test_an_author_reads_a_kinds_rows(self, client, author, default_pack):
        from n26.library.views import _label_for, _model_for, _rows, _spec_for

        client.force_login(author)
        page = self.rows(client, "siblings", kind="weapon")
        model = _model_for(_spec_for("weapon"))
        expected = [_label_for(row) for row in _rows(model, "weapon")[:SWITCHER_PAGE]]
        assert [item["label"] for item in page["items"]] == expected
