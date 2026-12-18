"""The gangs index: the bar's Gangs link, and where it lands.

The page draws the same table the dashboard's first tab does, so these
tests are about the wiring — whose gangs reach it, whose do not, that
the facets the filter needs come with them, and what ``?q=`` narrows.
"""

import re

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.models import Gang
from n26.core.status import Status
from n26.library.models import GangType
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def tester(db):
    """The signed-in person these tests look at the app as."""
    return User.objects.create_user("player")


@pytest.fixture
def make_gang(gang_type, tester):
    def _make(name, owner=None, type_=None, colour=""):
        return Gang.objects.create(
            name=name,
            owner=owner or tester,
            gang_type=type_ or gang_type,
            starting_credits=1000,
            credits=1000,
            colour=colour,
        )

    return _make


def test_lists_the_gangs_you_own(client, tester, make_gang):
    make_gang("The Ashen Choir")
    make_gang("The Bad Girls")

    client.force_login(tester)
    response = client.get(reverse("n26-gangs"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "The Ashen Choir" in body
    assert "The Bad Girls" in body


def test_a_strangers_gangs_are_not_yours(client, tester, make_gang):
    """Your own by default: the link in the bar is for your gangs, and a
    page of everybody's is a different question, asked in the address."""
    make_gang("The Ashen Choir")
    rival = User.objects.create_user("rival")
    make_gang("Someone Else's Problem", owner=rival)

    client.force_login(rival)
    body = client.get(reverse("n26-gangs")).content.decode()
    assert "Someone Else" in body
    assert "The Ashen Choir" not in body


def test_everyones_gangs_are_there_to_be_asked_for(client, tester, make_gang):
    """A roster is readable by whoever holds its address, and this is
    where an address is found."""
    make_gang("The Ashen Choir")
    rival = User.objects.create_user("rival")
    make_gang("Someone Else's Problem", owner=rival)

    client.force_login(rival)
    body = client.get(reverse("n26-gangs"), {"everyone": "1"}).content.decode()

    assert "Someone Else" in body
    assert "The Ashen Choir" in body


def test_a_wider_list_says_whose_each_gang_is(client, tester, make_gang):
    make_gang("The Ashen Choir")

    client.force_login(tester)
    yours = _gang_index(client.get(reverse("n26-gangs")))
    everyones = _gang_index(client.get(reverse("n26-gangs"), {"everyone": "1"}))

    # On a page of your own the name would sit on every row saying nothing.
    assert yours["rows"][0]["owner"] == ""
    assert everyones["rows"][0]["owner"] == "player"


def test_an_ownerless_gang_is_still_listed(client, tester, make_gang, gang_type):
    """A gang can outlive its account. The everyone list prints no owner
    rather than failing the page."""
    make_gang("The Ashen Choir")
    Gang.objects.create(
        name="No One's",
        owner=None,
        gang_type=gang_type,
        starting_credits=1000,
        credits=1000,
    )
    client.force_login(tester)
    response = client.get(reverse("n26-gangs"), {"everyone": "1"})
    assert response.status_code == 200
    rows = {row["name"]: row for row in _gang_index(response)["rows"]}
    assert rows["No One's"]["owner"] == ""
    assert rows["The Ashen Choir"]["owner"] == "player"


def _gang_index(response):
    return island_props(response, "gang-index")


def test_the_toggle_says_which_list_this_is(client, tester, make_gang):
    make_gang("The Ashen Choir")
    client.force_login(tester)

    yours = client.get(reverse("n26-gangs"))
    assert _gang_index(yours)["filters"]["mineOnly"] is True

    everyones = client.get(reverse("n26-gangs"), {"everyone": "1"})
    assert _gang_index(everyones)["filters"]["mineOnly"] is False


def test_the_scriptless_search_keeps_everyones_gangs_selected(client, tester):
    """The island's search form is built from these props, including the wider scope."""
    client.force_login(tester)
    filters = _gang_index(
        client.get(reverse("n26-gangs"), {"everyone": "1", "q": "ashen"})
    )["filters"]
    assert filters["action"] == reverse("n26-gangs")
    assert filters["query"] == "ashen"
    assert filters["mineOnly"] is False


def test_widening_the_list_keeps_the_search(client, tester, make_gang):
    """Narrowing the list and widening whose it is are two questions;
    answering one must not throw away the other."""
    make_gang("The Ashen Choir")
    client.force_login(tester)

    props = _gang_index(client.get(reverse("n26-gangs"), {"q": "ashen"}))

    assert props["filters"]["query"] == "ashen"
    assert props["filters"]["mineOnly"] is True


def test_an_archived_gang_is_gone_from_everyones_list_too(client, tester, make_gang):
    gang = make_gang("The Ashen Choir")
    gang.archived = True
    gang.save()

    client.force_login(tester)
    body = client.get(reverse("n26-gangs"), {"everyone": "1"}).content.decode()

    assert "The Ashen Choir" not in body


def test_an_archived_gang_is_gone_from_the_list(client, tester, make_gang):
    gang = make_gang("The Ashen Choir")
    gang.archived = True
    gang.save()

    client.force_login(tester)
    assert "The Ashen Choir" not in client.get(reverse("n26-gangs")).content.decode()


def test_the_rows_carry_the_facets_the_filter_reads(client, tester, make_gang):
    """The type filter is computed from the rows on the page, so the
    context the dashboard hands the table has to arrive here too."""
    make_gang("The Ashen Choir")

    client.force_login(tester)
    response = client.get(reverse("n26-gangs"))
    assert [option["label"] for option in response.context["gang_type_options"]] == [
        "Escher"
    ]


def test_each_row_links_to_its_sheet(client, tester, make_gang):
    gang = make_gang("The Ashen Choir")

    client.force_login(tester)
    body = client.get(reverse("n26-gangs")).content.decode()
    assert reverse("n26-gang", args=[gang.pk]) in body


def test_a_gangs_colour_is_a_mark_before_its_name(client, tester, make_gang):
    """Resolved to the palette's variable. A class built from the colour's
    name is a string Tailwind never sees, so the island receives the variable."""
    make_gang("The Ashen Choir", colour="teal")

    client.force_login(tester)
    colour = _gang_index(client.get(reverse("n26-gangs")))["rows"][0]["colour"]
    assert colour == "var(--color-teal-500)"


def test_a_stored_colour_outside_the_palette_is_never_drawn(client, tester, make_gang):
    """A colour saved before the forms checked it can still hold any
    text. It is drawn as transparent, and the stored text is not sent."""
    make_gang(
        "The Ashen Choir", colour="red; background-image: url(https://example.com/x)"
    )

    client.force_login(tester)
    response = client.get(reverse("n26-gangs"))
    assert "example.com" not in response.content.decode()
    assert _gang_index(response)["rows"][0]["colour"] == "transparent"


def test_a_gang_with_no_colour_gets_no_mark(client, tester, make_gang):
    """Nothing drawn and no space held. Most gangs have no colour, so a
    placeholder would be an empty gutter down the length of the list —
    and the palette has an `ink`, so a neutral mark would be a gang that
    chose grey."""
    make_gang("The Ashen Choir")

    client.force_login(tester)
    row = _gang_index(client.get(reverse("n26-gangs")))["rows"][0]
    assert row["name"] == "The Ashen Choir"
    assert row["colour"] == ""


def test_founding_is_offered_where_the_list_is(client, tester):
    """An empty list is the likeliest place for someone to want a gang,
    so the page carries the create action rather than pointing back at
    the dashboard for it."""
    client.force_login(tester)
    body = client.get(reverse("n26-gangs")).content.decode()
    assert reverse("n26-create-gang") in body
    assert "No gangs yet" in body


def test_the_index_does_not_swallow_founding(client, tester):
    """`gangs/` and `gangs/new/` are different pages, in that order."""
    client.force_login(tester)
    assert client.get(reverse("n26-create-gang")).status_code == 200


class TestSearchingForAGang:
    """Search narrows the paginated list through a shareable q query parameter.

    Assert context matches because switchers can also name gangs absent from
    the table.
    """

    @staticmethod
    def _search(client, query):
        response = client.get(reverse("n26-gangs"), {"q": query})
        return [gang.name for gang in response.context["gangs"]]

    def test_a_substring_of_a_name_finds_the_gang(self, client, tester, make_gang):
        """Substrings, not whole words — the fallback in the platform's
        search is why "ashen" need not be typed out in full."""
        make_gang("The Ashen Choir")
        make_gang("The Bad Girls")

        client.force_login(tester)
        assert self._search(client, "ashe") == ["The Ashen Choir"]

    def test_the_gang_type_is_searched_as_well_as_the_name(
        self, client, tester, make_gang
    ):
        """The row prints both and the in-page filter reads both, so the
        submitted search has to as well, or the box changes its mind on
        the way to the server."""
        make_gang("The Ashen Choir")
        make_gang("Hammers", type_=GangType.objects.create(name="Goliath"))

        client.force_login(tester)
        assert self._search(client, "goli") == ["Hammers"]

    def test_a_query_matching_nothing_says_so(self, client, tester, make_gang):
        """Two different emptinesses: nothing matched, and nothing owned.
        Offering to found a gang is only right for the second."""
        make_gang("The Ashen Choir")

        client.force_login(tester)
        response = client.get(reverse("n26-gangs"), {"q": "helmawr"})
        assert list(response.context["gangs"]) == []
        body = response.content.decode()
        assert "No gangs match that" in body
        assert "No gangs yet" not in body

    def test_the_query_comes_back_in_the_box(self, client, tester, make_gang):
        make_gang("The Ashen Choir")

        client.force_login(tester)
        response = client.get(reverse("n26-gangs"), {"q": "ashe"})
        assert _gang_index(response)["filters"]["query"] == "ashe"

    def test_a_strangers_gang_never_matches_your_search(
        self, client, tester, make_gang
    ):
        """The search runs inside the owner scope, not beside it."""
        rival = User.objects.create_user("rival")
        make_gang("The Ashen Choir")
        make_gang("The Ashen Rivals", owner=rival)

        client.force_login(tester)
        assert self._search(client, "ashen") == ["The Ashen Choir"]

    @pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "   "}])
    def test_no_query_lists_everything(self, client, tester, make_gang, params):
        """A blank box is not a search for nothing."""
        make_gang("The Ashen Choir")
        make_gang("The Bad Girls")

        client.force_login(tester)
        response = client.get(reverse("n26-gangs"), params)
        assert [gang.name for gang in response.context["gangs"]] == [
            "The Ashen Choir",
            "The Bad Girls",
        ]

    def test_the_dashboard_sends_its_search_here(self, client, tester, make_gang):
        """One search, wherever the box is drawn: the dashboard's tab
        cannot answer for gangs it did not carry, so it does not try."""
        make_gang("The Ashen Choir")

        client.force_login(tester)
        body = client.get(reverse("n26-dashboard")).content.decode()
        assert f'action="{reverse("n26-gangs")}"' in body


def test_a_long_list_comes_a_page_at_a_time(client, tester, make_gang):
    from n26.core.views.gangs import GANGS_PER_PAGE

    for number in range(GANGS_PER_PAGE + 5):
        make_gang(f"Gang {number:02d}")

    client.force_login(tester)
    response = client.get(reverse("n26-gangs"))
    body = response.content.decode()

    assert len(response.context["gangs"]) == GANGS_PER_PAGE
    props = _gang_index(response)
    assert props["total"] == GANGS_PER_PAGE + 5
    assert props["filters"]["noun"] == "gangs"
    assert "Page 1 of 2" in body


def test_the_second_page_holds_the_rest(client, tester, make_gang):
    from n26.core.views.gangs import GANGS_PER_PAGE

    for number in range(GANGS_PER_PAGE + 5):
        make_gang(f"Gang {number:02d}")

    client.force_login(tester)
    response = client.get(reverse("n26-gangs"), {"page": "2"})
    body = response.content.decode()

    assert len(response.context["gangs"]) == 5
    assert "Page 2 of 2" in body


def test_the_page_the_pager_cannot_turn_to_is_dead(client, tester, make_gang):
    """At either end the address is empty, so the control cannot navigate.

    An empty previous on the first page must not become a link that drops
    the question the reader asked.
    """
    from n26.core.views.gangs import GANGS_PER_PAGE

    for number in range(GANGS_PER_PAGE + 5):
        make_gang(f"Gang {number:02d}")

    client.force_login(tester)
    first = _gang_index(client.get(reverse("n26-gangs")))["pages"]
    assert first["previous"] == ""
    assert "page=2" in first["next"]

    last = _gang_index(client.get(reverse("n26-gangs"), {"page": "2"}))["pages"]
    assert last["next"] == ""
    assert "page=1" in last["previous"]


def test_a_short_list_is_not_paged_at_all(client, tester, make_gang):
    make_gang("The Ashen Choir")

    client.force_login(tester)
    body = client.get(reverse("n26-gangs")).content.decode()

    assert "Pagination" not in body


def test_turning_the_page_keeps_the_question_that_was_asked(client, tester, make_gang):
    """A reader who has searched, or asked for everybody's gangs, must
    not lose that by turning the page."""
    from n26.core.views.gangs import GANGS_PER_PAGE

    for number in range(GANGS_PER_PAGE + 5):
        make_gang(f"Gang {number:02d}")

    client.force_login(tester)
    body = client.get(
        reverse("n26-gangs"), {"q": "gang", "everyone": "1"}
    ).content.decode()

    assert "q=gang" in body
    assert "everyone=1" in body
    assert "page=2" in body


def test_a_page_number_past_the_end_lands_on_the_last_one(client, tester, make_gang):
    """A silly page in the address is somebody's stale link, not an
    error worth a page of its own."""
    from n26.core.views.gangs import GANGS_PER_PAGE

    for number in range(GANGS_PER_PAGE + 5):
        make_gang(f"Gang {number:02d}")

    client.force_login(tester)
    response = client.get(reverse("n26-gangs"), {"page": "999"})

    assert response.status_code == 200
    assert "Page 2 of 2" in response.content.decode()


def test_the_count_says_how_many_are_on_the_page_without_script(
    client, tester, make_gang
):
    """The live count replaces a server count that has to be right on its own."""
    make_gang("The Ashen Choir")
    make_gang("The Bad Girls")

    client.force_login(tester)
    props = _gang_index(client.get(reverse("n26-gangs")))

    assert len(props["rows"]) == 2
    assert props["total"] == 2


@pytest.fixture
def hire(tester, make_profile, make_statline):
    """Put a model on a gang's roster, by name, for free."""
    from n26.core.operations import operation

    profile = make_profile("Ganger", price=0)
    make_statline(profile)

    def _hire(gang, name):
        with operation(gang, actor=tester) as op:
            return op.hire(profile, name)

    return _hire


class TestTheModelCount:
    """Each row leads its figures with how many living models are in the
    gang, the same number the gang page's roster count shows. The gang
    page leads with Trade Points instead."""

    def test_each_row_counts_the_models_on_the_roster(
        self, client, tester, make_gang, hire
    ):
        choir = make_gang("The Ashen Choir")
        hire(choir, "Vex")
        hire(choir, "Karn")
        hire(choir, "Sable").membership.archive()
        make_gang("The Bad Girls")

        client.force_login(tester)
        response = client.get(reverse("n26-gangs"))

        counts = {gang.name: gang.model_count for gang in response.context["gangs"]}
        assert counts == {"The Ashen Choir": 2, "The Bad Girls": 0}

    def test_a_dead_model_is_not_counted(self, client, tester, make_gang, hire):
        """The gang page's roster count leaves the dead out, so the list
        does too, or the two would disagree after a battle."""
        from n26.core.operations import operation

        choir = make_gang("The Ashen Choir")
        hire(choir, "Vex")
        fallen = hire(choir, "Karn")
        with operation(choir, actor=tester) as op:
            op.set_status(fallen, Status.DEAD)

        client.force_login(tester)
        response = client.get(reverse("n26-gangs"))

        assert [gang.model_count for gang in response.context["gangs"]] == [1]

    def test_a_search_keeps_the_count(self, client, tester, make_gang, hire):
        hire(make_gang("The Ashen Choir"), "Vex")
        make_gang("The Bad Girls")

        client.force_login(tester)
        response = client.get(reverse("n26-gangs"), {"q": "ashen"})

        assert [gang.model_count for gang in response.context["gangs"]] == [1]

    @pytest.mark.parametrize("page", ["n26-gangs", "n26-dashboard"])
    def test_the_count_replaces_trade_points(
        self, client, tester, make_gang, hire, page
    ):
        choir = make_gang("The Ashen Choir")
        for name in ("Vex", "Karn", "Sable"):
            hire(choir, name)

        client.force_login(tester)
        response = client.get(reverse(page))
        body = response.content.decode()
        assert "No Visit Trading Post action open" not in body
        if page == "n26-gangs":
            assert _gang_index(response)["rows"][0]["models"] == 3
            return

        figure = body.split('aria-label="Models in the gang"', 1)[1]
        value = figure.split("<dd", 1)[1].split("</dd>", 1)[0]
        assert re.sub(r"<[^>]*>|\s", "", value.split(">", 1)[1]) == "3"

    def test_counting_costs_no_query_per_gang(self, client, tester, make_gang, hire):
        hire(make_gang("The Ashen Choir"), "Vex")
        client.force_login(tester)
        client.get(reverse("n26-gangs"))
        with CaptureQueriesContext(connection) as one:
            client.get(reverse("n26-gangs"))

        for name in ("The Bad Girls", "Cold Iron"):
            hire(make_gang(name), "Karn")
        with CaptureQueriesContext(connection) as three:
            client.get(reverse("n26-gangs"))

        assert len(three) == len(one)


def test_other_actions_mounts_an_empty_island_when_the_visit_is_on_the_gang_page(
    client, tester, make_gang
):
    """A gang type that already shows Visit Trading Post has nothing else here."""
    from n26.tests.fixtures import island_props

    gang = make_gang("The Ashen Choir")
    client.force_login(tester)
    response = client.get(reverse("n26-gang-other-actions", args=[gang.pk]))

    assert response.status_code == 200
    props = island_props(response.content, "other-actions")
    assert props["gangName"] == "The Ashen Choir"
    assert props["gangHref"] == reverse("n26-gang", args=[gang.pk])
    assert props["visit"] is None
    assert props["empty"] == (
        "No other actions for this gang. Available actions are shown on the gang page."
    )
    host = BeautifulSoup(response.content, "html.parser").select_one(
        '[data-react-name="other-actions"]'
    )
    assert not host.select("[x-data], [hx-target], [data-react-name]")
