"""The gang editor and native Trading Post actions use the same operations."""

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.models import Gang, LedgerEvent
from n26.core.operations import operation
from n26.library.models import Subtype
from n26.tests.fixtures import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def tester(db):
    return User.objects.create_user("player")


@pytest.fixture
def gang(tester, gang_type):
    return Gang.objects.create(
        name="The Ashen Choir",
        owner=tester,
        gang_type=gang_type,
        starting_credits=1000,
        credits=1000,
    )


@pytest.fixture
def ranks(default_pack):
    """The two ranks that add Trade Points, as content says so.

    The figures are not in the code: the standard seed writes the
    undrawn visit-contribution counter and a modifier on each rank that
    raises it, and the page reads what those come to.
    """
    from n26.library.standard_content import STANDARD_CONTENT

    STANDARD_CONTENT["visit-contribution"].create()
    return {name: Subtype.objects.get(name=name) for name in ("Leader", "Champion")}


@pytest.fixture
def roster(tester, gang, ranks, make_profile, make_statline):
    """A Leader, a Champion and a Ganger, who adds nothing but may go."""
    made = {}
    for name, rank in [("Vex", "Leader"), ("Sura", "Champion"), ("Nix", None)]:
        profile = make_profile(f"{name} entry", price=50)
        make_statline(profile)
        with operation(gang, actor=tester) as op:
            model = op.hire(profile, name)
            if rank:
                op.assign(ranks[rank], miniature=model)
        made[name] = model
    gang.refresh_from_db()
    return made


def page(gang):
    return reverse("n26-gang-trade-points", args=[gang.pk])


def start(client, gang, *models, brought=None):
    """Perform the action, as the form posts it.

    ``brought`` is a figure typed in the box. Left alone, the box is not
    sent — an empty override, so the ticks decide.
    """
    data = {"visiting": [str(m.pk) for m in models]}
    if brought is not None:
        data["brought"] = str(brought)
    return client.post(page(gang), data)


def visit_panel(client, gang):
    response = client.get(page(gang))
    assert response.status_code == 200
    return island_props(response.content, "gang-edit")["visit"]


def offered_keys(client, gang):
    return {
        row["key"]
        for group in visit_panel(client, gang)["offer"]["groups"]
        for row in group["options"]
    }


class TestTheWayIn:
    def test_it_is_a_tab_on_the_gangs_edit_screen(self, client, tester, gang):
        client.force_login(tester)
        general = client.get(reverse("n26-edit-gang", args=[gang.pk]))
        trade_points = client.get(page(gang))
        tabs = island_props(general.content, "gang-edit")["page"]["tabs"]
        trade = island_props(trade_points.content, "gang-edit")
        assert trade["tab"] == "trade-points"
        assert trade["visit"]["href"] == page(gang)
        assert [(t["label"], t["href"]) for t in tabs] == [
            (t["label"], t["href"]) for t in trade["page"]["tabs"]
        ]
        assert [t["id"] for t in tabs if t["current"]] == ["general"]
        assert [t["id"] for t in trade["page"]["tabs"] if t["current"]] == [
            "trade-points"
        ]

    def test_somebody_elses_gang_is_not_theirs_to_visit(self, client, gang):
        client.force_login(User.objects.create_user("stranger"))
        assert client.get(page(gang)).status_code == 404

    def test_signing_in_is_required(self, client, gang):
        assert client.get(page(gang)).status_code == 302


class TestTheFigureThatLeadsHere:
    """Only authorised viewers receive the balance control's action URL."""

    def test_the_owners_stash_screen_links_the_figure(self, client, tester, gang):
        client.force_login(tester)
        response = client.get(reverse("n26-equip-gang", args=[gang.pk]))
        figures = response.context["equip_props"]["figures"]["items"]
        assert next(figure for figure in figures if figure["short"] == "TP")[
            "href"
        ] == page(gang)

    def test_the_owners_gang_sheet_links_it_too(self, client, tester, gang):
        client.force_login(tester)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert f'href="{page(gang)}"' in body

    def test_a_stranger_reading_the_roster_gets_a_number(self, client, gang):
        """They still see the figure — the sheet is theirs to read — but it
        is not a link, because the page behind it is not theirs to open."""
        client.force_login(User.objects.create_user("stranger"))
        answer = client.get(reverse("n26-gang", args=[gang.pk]))
        assert answer.status_code == 200
        assert f'href="{page(gang)}"' not in answer.content.decode()

    def test_a_signed_out_reader_gets_a_number(self, client, gang):
        answer = client.get(reverse("n26-gang", args=[gang.pk]))
        assert answer.status_code == 200
        assert f'href="{page(gang)}"' not in answer.content.decode()


class TestTheCallToAction:
    """Under the figures on both buying screens, a way to start tracking
    what gets spent — but only while there is nothing to track, since an
    open action already puts a number there that leads to the same page."""

    def equip_screens(self, gang, fighter):
        return [
            reverse("n26-equip-gang", args=[gang.pk]),
            reverse("n26-equip", args=[fighter.pk]),
        ]

    def test_both_buying_screens_offer_it(self, client, tester, roster, gang):
        client.force_login(tester)
        for at in self.equip_screens(gang, roster["Vex"]):
            response = client.get(at)
            if "equip_props" in response.context:
                props = response.context["equip_props"]
                assert props["tradePointsHref"] == page(gang)
                assert props["visitingTradingPost"] is False
                assert props["postIsShut"] is False
            else:
                assert (
                    "Track TP spend by starting an action" in response.content.decode()
                ), at

    def test_it_goes_once_an_action_is_open(self, client, tester, roster, gang):
        client.force_login(tester)
        start(client, gang, roster["Vex"])

        for at in self.equip_screens(gang, roster["Vex"]):
            response = client.get(at)
            if "equip_props" in response.context:
                assert response.context["equip_props"]["visitingTradingPost"] is True
            else:
                assert (
                    "Track TP spend by starting an action"
                    not in response.content.decode()
                ), at

    def test_a_stranger_is_not_offered_it(self, client, roster, gang):
        """It leads where they cannot go, so they are not sent."""
        client.force_login(User.objects.create_user("stranger"))
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Track TP spend by starting an action" not in body


class TestTheActivitiesSquare:
    """Where the gang sheet says the Trading Post stands. One square for
    everything the gang has open, ahead of the stash, so what is open is
    read in one place rather than found under whatever it is spent on."""

    def sheet(self, client, gang):
        return client.get(reverse("n26-gang", args=[gang.pk])).content.decode()

    def test_it_offers_a_way_to_start_one(self, client, tester, gang):
        client.force_login(tester)
        body = self.sheet(client, gang)
        assert "Actions" in body
        assert f'href="{page(gang)}"' in body

    def test_it_says_what_an_open_activity_has_left(self, client, tester, roster, gang):
        client.force_login(tester)
        start(client, gang, roster["Vex"])

        body = self.sheet(client, gang)
        assert "Trading Post visit open" in body
        assert "Manage visit" in body

    def test_an_open_visit_is_said_once_in_actions(self, client, tester, roster, gang):
        """Actions already says an open visit. The stash does not repeat it."""
        client.force_login(tester)
        start(client, gang, roster["Vex"])

        body = self.sheet(client, gang)
        assert body.count("Trading Post visit open") == 1
        actions = BeautifulSoup(body, "html.parser").select_one(
            '[role="region"][aria-label="Actions"]'
        )
        assert "Trading Post visit open" in actions.get_text()

    def test_it_leads_the_grid_ahead_of_the_stash(self, client, tester, gang):
        client.force_login(tester)
        body = self.sheet(client, gang)
        assert body.index('aria-label="Actions"') < body.index(
            "Nothing in the stash yet."
        )

    def test_a_stranger_is_told_none_of_it(self, client, gang):
        """The roster is theirs to read; the gang's actions are not."""
        client.force_login(User.objects.create_user("stranger"))
        body = self.sheet(client, gang)
        assert "No action is open." not in body
        assert "Trading Post visit open" not in body


class TestWhoIsOffered:
    def test_only_the_ranks_that_add_something_are_offered(
        self, client, tester, roster, gang
    ):
        client.force_login(tester)
        boxes = offered_keys(client, gang)
        assert set(boxes) == {str(roster["Vex"].pk), str(roster["Sura"].pk)}

    def test_each_rank_says_what_it_adds(self, client, tester, roster, gang):
        client.force_login(tester)
        first, second = visit_panel(client, gang)["offer"]["groups"]
        assert first == {
            "name": "2 Trade Points each",
            "options": [
                {"key": str(roster["Vex"].pk), "name": "Vex · 2 TP", "points": 2}
            ],
        }
        assert second == {
            "name": "1 Trade Point each",
            "options": [
                {"key": str(roster["Sura"].pk), "name": "Sura · 1 TP", "points": 1}
            ],
        }

    def test_the_editor_receives_the_override_alongside_contributions(
        self, client, tester, roster, gang
    ):
        client.force_login(tester)
        offer = visit_panel(client, gang)["offer"]
        assert offer["amountLabel"] == "Custom TP amount"
        assert (
            offer["amountDescription"]
            == "Optional. Replaces the selected models' total."
        )

    def test_the_typed_amount_is_available_without_contributors(
        self, client, tester, gang
    ):
        client.force_login(tester)
        offer = visit_panel(client, gang)["offer"]
        assert not offer["groups"]
        assert offer["amountLabel"] == "Trade Points"
        assert offer["emptyMessage"] == f"No model in {gang.name} adds Trade Points."

    def test_a_typed_amount_starts_a_visit_with_nobody_to_tick(
        self, client, tester, gang
    ):
        client.force_login(tester)
        client.post(page(gang), {"brought": "3"})

        gang.refresh_from_db()
        assert gang.visiting_trading_post is True
        assert gang.open_visit_brought == 3

    def test_a_model_promoted_into_a_rank_is_offered(
        self, client, tester, roster, gang, ranks
    ):
        """The figure follows what the model holds now, not the entry
        they were hired as."""
        with operation(gang, actor=tester) as op:
            op.assign(ranks["Champion"], miniature=roster["Nix"])

        client.force_login(tester)
        boxes = offered_keys(client, gang)
        assert str(roster["Nix"].pk) in boxes

    def test_a_model_holding_both_ranks_adds_the_better_figure(
        self, client, tester, roster, gang, ranks
    ):
        """The same fighter cannot perform the action twice, so the two
        contributions do not add up."""
        with operation(gang, actor=tester) as op:
            op.assign(ranks["Champion"], miniature=roster["Vex"])

        client.force_login(tester)
        start(client, gang, roster["Vex"])

        gang.refresh_from_db()
        assert gang.open_visit_brought == 2

    def test_a_rank_taken_away_is_not_one_held(
        self, client, tester, roster, gang, ranks
    ):
        """A removal is machinery, not a line: reading the assignments
        straight from the database has to cancel the pair itself, or a
        Leader the owner took away goes on adding two points."""
        with operation(gang, actor=tester) as op:
            op.assign(ranks["Leader"], miniature=roster["Vex"], removes=True)

        client.force_login(tester)
        start(client, gang, roster["Vex"], roster["Sura"])

        gang.refresh_from_db()
        assert gang.open_visit_brought == 1


class TestWhatThePageCosts:
    """Both the first page and JSON refresh should cost the same for three or seven models."""

    # Only the picker needs contribution calculations. The receipt reads
    # recorded attendance and spending directly from the gang's journal.
    BUDGET = 30
    WITH_A_VISIT = 16

    @pytest.fixture
    def bigger(self, tester, gang, ranks, make_profile, make_statline):
        """Four more models on the roster, two of them ranked — so the
        second reading differs from the first in size alone, never in
        which kinds of content are in play."""

        def grow():
            for name in ("Ain", "Bex", "Cor", "Dax"):
                profile = make_profile(f"{name} entry", price=50)
                make_statline(profile)
                with operation(gang, actor=tester) as op:
                    model = op.hire(profile, name)
                    if name in ("Ain", "Bex"):
                        op.assign(ranks["Champion"], miniature=model)

        return grow

    def test_it_holds_at_its_budget(self, client, tester, roster, gang, bigger):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(tester)
        # The first visit warms whatever a signed-in request looks up
        # once; the reading that counts is the ordinary second one.
        client.get(page(gang))
        with CaptureQueriesContext(connection) as few:
            assert client.get(page(gang)).status_code == 200
        assert len(few) == self.BUDGET, [q["sql"] for q in few.captured_queries]

        bigger()

        with CaptureQueriesContext(connection) as more:
            assert client.get(page(gang)).status_code == 200
        assert len(more) == self.BUDGET

    def test_an_open_visit_does_not_recalculate_contributions(
        self, client, tester, roster, gang, bigger
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(tester)
        start(client, gang, roster["Vex"], roster["Sura"])
        client.get(page(gang))

        with CaptureQueriesContext(connection) as few:
            assert client.get(page(gang)).status_code == 200
        assert len(few) == self.WITH_A_VISIT, [q["sql"] for q in few.captured_queries]

        bigger()

        with CaptureQueriesContext(connection) as more:
            assert client.get(page(gang)).status_code == 200
        assert len(more) == self.WITH_A_VISIT

    @pytest.mark.parametrize("open_visit", [True, False])
    def test_refresh_cost_stays_flat_as_the_roster_grows(
        self, client, tester, roster, gang, bigger, open_visit
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(tester)
        if open_visit:
            start(client, gang, roster["Vex"], roster["Sura"])
        _review(client, gang)
        with CaptureQueriesContext(connection) as small:
            _review(client, gang)
        bigger()
        with CaptureQueriesContext(connection) as large:
            _review(client, gang)
        assert len(large) == len(small)


class TestALibraryWithNoVisitContribution:
    """The counter is what says what a model adds, so a library where it
    was never authored offers nobody — however many Leaders are on the
    roster. The page still works: the typed figure never depended on it.
    """

    @pytest.fixture
    def unauthored(self, tester, gang, make_profile, make_statline):
        """A Leader and a Champion, and no counter for them to raise."""
        made = {}
        for name, rank in [("Vex", "Leader"), ("Sura", "Champion")]:
            profile = make_profile(f"{name} entry", price=50)
            make_statline(profile)
            with operation(gang, actor=tester) as op:
                model = op.hire(profile, name)
                op.assign(Subtype.objects.create(name=rank), miniature=model)
            made[name] = model
        gang.refresh_from_db()
        return made

    def test_the_page_says_nobody_adds_anything(self, client, tester, gang, unauthored):
        client.force_login(tester)
        offer = visit_panel(client, gang)["offer"]
        assert not offer["groups"]
        assert offer["emptyMessage"] == f"No model in {gang.name} adds Trade Points."

    def test_the_typed_amount_still_opens_a_visit(
        self, client, tester, gang, unauthored
    ):
        client.force_login(tester)
        assert visit_panel(client, gang)["offer"]["amountLabel"] == "Trade Points"

        client.post(page(gang), {"brought": "5"})

        gang.refresh_from_db()
        assert gang.open_visit_brought == 5

    def test_ticking_a_model_sends_nobody(self, client, tester, gang, unauthored):
        """No model is offered, so a stale form naming one names nobody
        the page could have named."""
        client.force_login(tester)
        answer = client.post(
            page(gang), {"visiting": [str(unauthored["Vex"].pk)]}, follow=True
        )

        gang.refresh_from_db()
        assert gang.visiting_trading_post is False
        told = [str(m) for m in answer.context["messages"]]
        assert any("at least one model" in line for line in told)


class TestStartingTheAction:
    @pytest.fixture(autouse=True)
    def signed_in(self, client, tester):
        client.force_login(tester)

    def test_it_takes_what_the_visitors_add(self, client, roster, gang):
        start(client, gang, roster["Vex"], roster["Sura"])

        gang.refresh_from_db()
        assert gang.visiting_trading_post is True
        assert gang.open_visit_brought == 3
        assert gang.trade_points_left == 3

    def test_a_fighter_who_adds_nothing_is_not_a_visitor(self, client, roster, gang):
        """They are not offered, so a post naming one names nobody the
        form could have named — and a visit nobody performed is not one."""
        answer = client.post(
            page(gang), {"visiting": [str(roster["Nix"].pk)]}, follow=True
        )

        gang.refresh_from_db()
        assert gang.visiting_trading_post is False
        told = [str(m) for m in answer.context["messages"]]
        assert any("at least one model" in line for line in told)

    def test_sending_nobody_is_refused(self, client, roster, gang):
        """Neither ticks nor a typed amount: there is nothing to start."""
        answer = client.post(page(gang), {}, follow=True)

        gang.refresh_from_db()
        assert gang.visiting_trading_post is False
        told = [str(m) for m in answer.context["messages"]]
        assert any("at least one model" in line for line in told)

    def test_it_records_who_went(self, client, roster, gang):
        start(client, gang, roster["Vex"])

        went = LedgerEvent.objects.filter(
            gang=gang, kind=LedgerEvent.Kind.VISITED_TRADING_POST
        )
        assert [event.miniature.name for event in went] == ["Vex"]
        assert [event.note for event in went] == ["Leader"]

    def test_a_second_action_is_refused_while_one_is_open(self, client, roster, gang):
        """A gang performs one at a time. The form is shut while one is
        open, so a start arriving anyway is a stale page — and it would
        silently discard what the open action has left."""
        start(client, gang, roster["Vex"], roster["Sura"])

        answer = client.post(
            page(gang), {"visiting": [str(roster["Sura"].pk)]}, follow=True
        )

        gang.refresh_from_db()
        assert gang.open_visit_brought == 3
        assert gang.trade_points_left == 3
        told = [str(m) for m in answer.context["messages"]]
        assert any("Complete the open" in line for line in told)

    def test_the_operation_refuses_it_too(self, client, roster, gang, tester):
        """Revalidate open activity state under lock to reject stale submissions."""
        from n26.core.operations import Refusal, operation
        from n26.core.trading import visitors

        start(client, gang, roster["Vex"])

        with pytest.raises(Refusal):
            with operation(gang, actor=tester) as op:
                op.visit_trading_post(visitors(gang))

        gang.refresh_from_db()
        assert gang.trade_points_left == 2

    def test_a_visit_opened_since_the_gang_was_read_is_still_refused(
        self, client, roster, gang, tester
    ):
        """The refusal is decided on what stands under the gang's line,
        not on what was read before taking it. A reading held from before
        would let the second click through to the database, which would
        stop it — as a server error rather than as a sentence."""
        from n26.core.operations import Refusal, operation
        from n26.core.trading import visitors

        stale = Gang.objects.get(pk=gang.pk)
        # Read, and only then does somebody else open one.
        assert stale.open_visit is None
        start(client, gang, roster["Vex"])

        with pytest.raises(Refusal):
            with operation(stale, actor=tester) as op:
                op.visit_trading_post(visitors(stale))

        gang.refresh_from_db()
        assert gang.trade_points_left == 2

    def test_it_moves_no_money(self, client, roster, gang):
        before = Gang.objects.get(pk=gang.pk).credits

        start(client, gang, roster["Vex"])

        gang.refresh_from_db()
        assert gang.credits == before

    def test_a_ticked_box_naming_nothing_on_this_roster_sends_nobody(
        self, client, roster, gang
    ):
        answer = client.post(page(gang), {"visiting": ["not-a-model"]}, follow=True)

        gang.refresh_from_db()
        assert gang.visiting_trading_post is False
        assert answer.status_code == 200

    def test_it_lands_back_on_the_action(self, client, roster, gang):
        answer = start(client, gang, roster["Vex"])
        assert answer.status_code == 302
        assert answer["Location"] == page(gang)

    def test_it_says_what_the_fighters_added(self, client, roster, gang):
        answer = client.post(
            page(gang), {"visiting": [str(roster["Vex"].pk)]}, follow=True
        )

        told = [str(m) for m in answer.context["messages"]]
        assert any("adding 2 Trade Points" in line for line in told)
        assert not any("bringing" in line for line in told)


class TestATypedFigure:
    """The box opens empty. Left empty the ticks decide; filled, the typed
    figure wins — a territory that adds a point, or an arbitrator's own
    number — and the ticks shut, because the number is then the box's."""

    @pytest.fixture(autouse=True)
    def signed_in(self, client, tester):
        client.force_login(tester)

    def test_left_alone_the_ticks_decide(self, client, roster, gang):
        start(client, gang, roster["Vex"])

        gang.refresh_from_db()
        assert gang.open_visit_brought == 2

    def test_a_typed_figure_wins(self, client, roster, gang):
        start(client, gang, roster["Vex"], brought=7)

        gang.refresh_from_db()
        assert gang.open_visit_brought == 7

    def test_a_typed_nought_wins_too(self, client, roster, gang):
        """Nought is a figure somebody meant, not an empty box."""
        start(client, gang, roster["Vex"], roster["Sura"], brought=0)

        gang.refresh_from_db()
        assert gang.visiting_trading_post is True
        assert gang.open_visit_brought == 0

    def test_an_empty_box_falls_back_to_the_ticks(self, client, roster, gang):
        start(client, gang, roster["Vex"], brought="")

        gang.refresh_from_db()
        assert gang.open_visit_brought == 2

    def test_a_typed_figure_needs_nobody_ticked(self, client, roster, gang):
        """The box replaces the ticks: a number there is the amount, and
        who went is not asked."""
        answer = client.post(page(gang), {"brought": "4"}, follow=True)

        gang.refresh_from_db()
        assert gang.visiting_trading_post is True
        assert gang.open_visit_brought == 4
        told = [str(m) for m in answer.context["messages"]]
        assert any("adding 4 Trade Points" in line for line in told)

    def test_a_figure_that_is_not_a_whole_number_is_refused(self, client, roster, gang):
        answer = client.post(
            page(gang),
            {
                "visiting": [str(roster["Vex"].pk)],
                "brought": "-4",
            },
            follow=True,
        )

        gang.refresh_from_db()
        assert gang.visiting_trading_post is False
        told = [str(m) for m in answer.context["messages"]]
        assert any("whole number" in line for line in told)

    def test_an_enormous_figure_is_refused(self, client, roster, gang):
        answer = client.post(
            page(gang),
            {
                "visiting": [str(roster["Vex"].pk)],
                "brought": "100000",
            },
            follow=True,
        )

        gang.refresh_from_db()
        assert gang.visiting_trading_post is False
        told = [str(m) for m in answer.context["messages"]]
        assert any("whole number" in line for line in told)


class TestTheReceipt:
    @pytest.fixture(autouse=True)
    def signed_in(self, client, tester):
        client.force_login(tester)

    def test_a_visit_replaces_the_picker_with_the_current_receipt(
        self, client, roster, gang
    ):
        initial = visit_panel(client, gang)
        assert initial["offer"]["groups"]
        assert initial["receipt"] is None
        start(client, gang, roster["Vex"])
        current = visit_panel(client, gang)
        assert current["offer"] is None
        gang.refresh_from_db()
        assert current["activity"] == str(gang.open_visit.pk)
        assert current["revision"] != initial["revision"]
        receipt = current["receipt"]
        assert receipt["available"] == 2
        assert receipt["spent"] == 0
        assert receipt["remaining"] == 2
        assert receipt["visitors"] == ["Vex"]

    def test_it_names_the_ranks_that_added_the_figure(self, client, roster, gang):
        start(client, gang, roster["Vex"], roster["Sura"])

        assert visit_panel(client, gang)["receipt"]["sources"] == "Leader, Champion"

    def test_it_offers_every_fighter_to_equip(self, client, roster, gang):
        """What a visit added is the gang's, and it is spent on whoever
        it was for — including the fighters who did not go."""
        from n26.library.authoring import create_trading_post
        from n26.library.models import Wargear

        create_trading_post("Trading Post", contains=[Wargear])
        start(client, gang, roster["Vex"])

        models = visit_panel(client, gang)["receipt"]["roster"]
        assert {m["name"] for m in models} == {"Vex", "Sura", "Nix"}

    def test_each_fighter_gets_a_way_to_spend_what_they_added(
        self, client, roster, gang
    ):
        """Having sent a fighter to the post, the next thing an owner
        wants is that fighter's own equip screen, opened on the post."""
        from n26.library.authoring import create_trading_post, create_wargear
        from n26.library.models import Wargear

        create_wargear("Mesh armour", price=15, trade_point_price=1)
        post = create_trading_post("Trading Post", contains=[Wargear])
        start(client, gang, roster["Vex"])

        models = visit_panel(client, gang)["receipt"]["roster"]
        links = {m["name"]: m["equipHref"] for m in models}
        assert (
            links["Vex"]
            == f"{reverse('n26-equip', args=[roster['Vex'].pk])}?list={post.pk}"
        )

    def test_a_fighter_who_has_left_is_not_offered(self, client, tester, roster, gang):
        """Off the roster is off the list: there is no page left to send
        anybody to."""
        from n26.library.authoring import create_trading_post, create_wargear
        from n26.library.models import Wargear

        create_wargear("Mesh armour", price=15, trade_point_price=1)
        create_trading_post("Trading Post", contains=[Wargear])
        start(client, gang, roster["Vex"], roster["Sura"])
        with operation(gang, actor=tester) as op:
            op.remove(roster["Vex"].membership)

        receipt = visit_panel(client, gang)["receipt"]
        assert "Vex" in receipt["visitors"]
        assert {m["name"] for m in receipt["roster"]} == {"Sura", "Nix"}


class TestFinishingTheAction:
    @pytest.fixture(autouse=True)
    def signed_in(self, client, tester):
        client.force_login(tester)

    def test_it_shuts_the_post(self, client, roster, gang):
        start(client, gang, roster["Vex"])

        client.post(page(gang), {"act": "finish"})

        gang.refresh_from_db()
        assert gang.visiting_trading_post is False
        assert gang.open_visit_brought is None
        assert gang.trade_points_left is None

    def test_it_says_unspent_points_were_discarded(self, client, roster, gang):
        start(client, gang, roster["Vex"])

        answer = client.post(page(gang), {"act": "finish"}, follow=True)

        told = [str(m) for m in answer.context["messages"]]
        assert any("2 unspent Trade Points were discarded" in line for line in told)

    def test_finishing_a_shut_post_changes_nothing(self, client, roster, gang):
        answer = client.post(page(gang), {"act": "finish"})

        assert answer.status_code == 302
        gang.refresh_from_db()
        assert gang.visiting_trading_post is False
        assert not LedgerEvent.objects.filter(
            gang=gang, kind=LedgerEvent.Kind.TRADE_POINTS_SET
        ).exists()

    def test_native_completion_returns_to_the_picker(self, client, roster, gang):
        start(client, gang, roster["Vex"])
        response = client.post(page(gang), {"act": "finish"}, follow=True)
        assert response.redirect_chain == [(page(gang), 302)]
        assert island_props(response.content, "gang-edit")["visit"]["offer"]
        assert "left the Trading Post" in response.content.decode()

    def test_it_is_said_once(self, client, roster, gang):
        """Reading the storage is what consumes it, so a page that moves
        its messages and does not clear the layout's own slot draws every
        one of them twice."""
        start(client, gang, roster["Vex"])

        body = client.post(page(gang), {"act": "finish"}, follow=True).content.decode()

        assert body.count("left the Trading Post") == 1

    def test_the_figure_goes_back_to_an_em_dash(self, client, roster, gang):
        start(client, gang, roster["Vex"])
        client.post(page(gang), {"act": "finish"})

        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "No Visit Trading Post action open" in body


class TestTheShutPostSaysSo:
    """Informing, never blocking: the rules open the Trading Post only to
    a gang whose fighter performed the action, and the listing says as
    much rather than hiding itself."""

    @pytest.fixture
    def post(self, db):
        from n26.library.authoring import create_trading_post, create_wargear
        from n26.library.models import Wargear

        create_wargear("Mesh armour", price=15, trade_point_price=1)
        return create_trading_post("Trading Post", contains=[Wargear])

    def stash(self, client, gang, post):
        at = reverse("n26-equip-gang", args=[gang.pk])
        return client.get(f"{at}?list={post.pk}").context["equip_props"]

    def test_the_stash_screen_says_the_post_is_shut(self, client, tester, gang, post):
        client.force_login(tester)
        assert self.stash(client, gang, post)["postIsShut"] is True

    def test_it_offers_one_way_in_and_not_two(self, client, tester, gang, post):
        """The rail's block and the link under the figures say the same
        thing. On a list that deals in Trade Points only the fuller one
        draws."""
        client.force_login(tester)
        props = self.stash(client, gang, post)
        assert props["postIsShut"] is True
        assert props["visitingTradingPost"] is False
        assert props["tradePointsHref"] == page(gang)

    def test_and_stops_saying_it_once_somebody_has(
        self, client, tester, roster, gang, post
    ):
        client.force_login(tester)
        start(client, gang, roster["Vex"])
        props = self.stash(client, gang, post)
        assert props["postIsShut"] is False
        assert props["visitingTradingPost"] is True


_JSON = {"HTTP_ACCEPT": "application/json"}


def _review(client, gang):
    response = client.get(page(gang), **_JSON)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert "Accept" in response["Vary"]
    return response.json()


def _submit(client, panel, *, status=200, endpoint_result=None, **values):
    data = {
        "act": panel.get("act", "finish" if panel["activity"] else "start"),
        "activity": panel["activity"],
        "request_key": panel["requestKey"],
        "revision": panel["revision"],
        **values,
    }
    response = client.post(panel["href"], data, **_JSON)
    assert response.status_code == status, response.content[:400]
    reply = endpoint_result(response) if endpoint_result else response.json()
    assert reply["requestKey"] == str(data["request_key"])
    return reply


class TestLiveTradePoints:
    def test_a_duplicate_start_returns_the_same_receipt_and_does_not_mint_twice(
        self, client, tester, gang, roster, endpoint_result
    ):
        client.force_login(tester)
        root = _review(client, gang)
        assert root["viewer"] == str(tester.pk)
        assert root["action"] == reverse("n26-edit-gang", args=[gang.pk])
        visit = root["visit"]
        ids = [str(roster[name].pk) for name in ("Sura", "Vex")]
        first = _submit(client, visit, visiting=ids, endpoint_result=endpoint_result)
        assert not first["replay"]
        opened = first["panel"]["visit"]
        assert opened["activity"] and not opened["offer"]
        receipt = opened["receipt"]
        assert receipt["available"] == receipt["remaining"] == 3
        assert receipt["spent"] == 0
        assert sorted(receipt["visitors"]) == ["Sura", "Vex"]
        events = LedgerEvent.objects.filter(gang=gang)
        count = events.count()
        assert events.filter(request_key=visit["requestKey"]).count() == 1
        retried = _submit(client, visit, visiting=ids)
        assert retried["replay"]
        assert retried["panel"]["visit"]["activity"] == opened["activity"]
        assert retried["panel"]["visit"]["receipt"] == receipt
        refused = _submit(client, visit, visiting=ids, brought=99, status=409)
        assert refused["code"] == "activity_conflict"
        assert refused["panel"]["visit"]["receipt"] == receipt
        assert events.count() == count

    @pytest.mark.parametrize("amount", ["-1", "1.2", "1000", "9" * 5000])
    def test_an_invalid_override_never_spends_the_key_or_falls_back_to_a_sum(
        self, client, tester, gang, roster, amount
    ):
        client.force_login(tester)
        visit = _review(client, gang)["visit"]
        ids = [str(roster["Vex"].pk)]
        refused = _submit(client, visit, visiting=ids, brought=amount, status=422)
        assert set(refused["errors"]) == {"brought"}
        assert refused["terminal"]
        assert not LedgerEvent.objects.filter(
            gang=gang, request_key=visit["requestKey"]
        ).exists()
        opened = _submit(client, visit, visiting=ids, brought="0")["panel"]["visit"]
        assert opened["receipt"]["available"] == 0
        assert opened["receipt"]["visitors"] == ["Vex"]
        assert "discarded" not in _submit(client, opened)["message"]

    def test_a_forged_choice_is_rejected_at_the_picker(
        self, client, tester, gang, roster
    ):
        client.force_login(tester)
        visit = _review(client, gang)["visit"]
        rejected = _submit(client, visit, visiting=[str(roster["Nix"].pk)], status=422)
        assert set(rejected["errors"]) == {"visiting"}
        assert set(_submit(client, visit, status=422)["errors"]) == {"brought"}
        assert not _review(client, gang)["visit"]["activity"]

    def test_a_changed_contribution_needs_another_review(
        self, client, tester, gang, roster, ranks
    ):
        client.force_login(tester)
        old = _review(client, gang)["visit"]
        with operation(gang, actor=tester) as op:
            op.assign(ranks["Champion"], miniature=roster["Nix"])
        reply = _submit(client, old, visiting=[str(roster["Vex"].pk)], status=409)
        assert reply["panel"]["visit"]["revision"] != old["revision"]
        assert not reply["panel"]["visit"]["activity"]

    def test_a_late_finish_or_start_never_changes_a_subsequent_visit(
        self, client, tester, gang
    ):
        client.force_login(tester)
        stale = _review(client, gang)["visit"]
        first = _submit(client, _review(client, gang)["visit"], brought=1)["panel"][
            "visit"
        ]
        other = _review(client, gang)["visit"]
        _submit(client, other, activity="", status=409)
        response = _submit(client, first)
        assert "1 unspent Trade Point was discarded" in response["message"]
        _submit(client, stale, brought=8, status=409)
        second = _submit(client, response["panel"]["visit"], brought=6)["panel"][
            "visit"
        ]
        assert second["activity"] != first["activity"]
        for reply in (_submit(client, first), _submit(client, other, status=409)):
            assert reply["panel"]["visit"]["activity"] == second["activity"]
        gang.refresh_from_db()
        assert gang.trade_points_left == 6

    def test_the_cycle_link_can_only_complete_its_own_visit(self, client, tester, gang):
        client.force_login(tester)
        active = _submit(client, _review(client, gang)["visit"], brought=4)["panel"][
            "visit"
        ]
        query = {"return_url": "/n26/?tab=actions", "visit": active["activity"]}
        visit = client.get(page(gang), query, **_JSON).json()["visit"]
        stale = client.get(page(gang), query, **_JSON).json()["visit"]
        assert _submit(client, visit)["nextUrl"] == query["return_url"]
        assert _submit(client, visit)["nextUrl"] == query["return_url"]
        second = _submit(client, _review(client, gang)["visit"], brought=3)["panel"][
            "visit"
        ]
        assert client.get(page(gang), query, **_JSON).json() == {
            "nextUrl": query["return_url"]
        }
        expired = _submit(client, stale, status=409)
        assert expired["code"] == "visit_ended"
        assert expired["nextUrl"] == query["return_url"]
        assert "panel" not in expired
        _submit(client, {**second, "href": visit["href"]}, status=409)
        assert _review(client, gang)["visit"]["activity"] == second["activity"]
        unsafe = {"return_url": "//outside.invalid/", "visit": second["activity"]}
        panel = client.get(page(gang), unsafe, **_JSON).json()["visit"]
        assert panel["href"] == page(gang)
        assert "nextUrl" not in _submit(client, panel)

    def test_both_commands_require_a_review_and_the_current_owner(
        self, client, tester, gang
    ):
        client.force_login(tester)
        root = _review(client, gang)
        for panel in (root["visit"], root["founding"]):
            for payload in ({}, {"request_key": panel["requestKey"]}):
                assert client.post(panel["href"], payload, **_JSON).status_code == 422
        client.logout()
        assert client.get(page(gang), **_JSON).status_code == 401
        client.force_login(User.objects.create_user("other_owner"))
        for panel in (root["visit"], root["founding"]):
            assert client.get(panel["href"], **_JSON).status_code == 404
            assert client.post(panel["href"], {}, **_JSON).status_code == 404

    def test_a_founding_correction_keeps_only_the_original_grants(
        self, client, tester, gang, make_profile, make_statline, endpoint_result
    ):
        from n26.library.authoring import (
            create_counter,
            ef_contributes_to_counter,
            modifier,
            targets_model,
        )
        from n26.library.standard_content import FOUNDING_BUDGET_COUNTER

        profile = make_profile("Hunter", price=0)
        make_statline(profile)
        modifier(
            "Personal Trade Points",
            targets_model(),
            ef_contributes_to_counter(create_counter(FOUNDING_BUDGET_COUNTER), 3),
            attach_to=profile,
        )
        with operation(gang, actor=tester) as op:
            op.hire(profile, "Vex")
        client.force_login(tester)
        start = _review(client, gang)["founding"]
        assert start["act"] == "start"
        finish = _submit(client, start)["panel"]["founding"]
        assert finish["act"] == "finish"
        closed = _submit(client, finish)["panel"]["founding"]
        assert closed["act"] == "reopen"
        with operation(gang, actor=tester) as op:
            op.hire(profile, "Late hire")
        other = _review(client, gang)["founding"]
        assert [row["name"] for row in other["allowances"]] == ["Vex"]
        assert other["allowances"][0]["remaining"] == 3
        _submit(client, other, activity="", status=409)
        reopened = _submit(client, closed, endpoint_result=endpoint_result)["panel"][
            "founding"
        ]
        assert reopened["activity"] != finish["activity"]
        assert reopened["act"] == "finish"
        _submit(client, other, status=409)
        for old in (start, finish, closed):
            replay = _submit(client, old)
            assert replay["replay"]
            assert replay["panel"]["founding"]["activity"] == reopened["activity"]

    def test_finishing_without_grants_removes_the_founding_control(
        self, client, tester, gang
    ):
        client.force_login(tester)
        opened = _submit(client, _review(client, gang)["founding"])["panel"]["founding"]
        assert not _submit(client, opened)["panel"]["founding"]["act"]

    @pytest.mark.django_db(transaction=True)
    def test_simultaneous_retries_have_one_recorded_opening(self, client, tester, gang):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from uuid import UUID

        from django.db import close_old_connections
        from django.http import QueryDict

        from n26.core.models import Activity
        from n26.core.trade_points_workflow import VISIT, change

        client.force_login(tester)
        visit = _review(client, gang)["visit"]
        key = UUID(visit["requestKey"])
        ready = Barrier(2)

        def submit(_):
            close_old_connections()
            try:
                local_gang = Gang.objects.get(pk=gang.pk)
                actor = User.objects.get(pk=tester.pk)
                data = QueryDict("", mutable=True)
                data.update(
                    {"act": "start", "brought": "3", "revision": visit["revision"]}
                )
                ready.wait(timeout=15)
                return change(local_gang, actor, VISIT, data, key=key).replay
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(pool.map(submit, range(2))) == [False, True]
        assert Activity.objects.filter(gang=gang, kind=VISIT).count() == 1
        assert LedgerEvent.objects.filter(gang=gang, request_key=key).count() == 1
        gang.refresh_from_db()
        assert gang.trade_points_left == 3


def test_sheet_starts_and_completes_founding_once(
    client, tester, gang, make_profile, make_statline, endpoint_result
):
    from uuid import uuid4

    from n26.library.authoring import (
        create_counter,
        ef_contributes_to_counter,
        modifier,
        targets_model,
    )
    from n26.library.standard_content import FOUNDING_BUDGET_COUNTER

    profile = make_profile("Hunter", price=0)
    make_statline(profile)
    modifier(
        "Personal Trade Points",
        targets_model(),
        ef_contributes_to_counter(create_counter(FOUNDING_BUDGET_COUNTER), 3),
        attach_to=profile,
    )
    with operation(gang, actor=tester) as op:
        op.hire(profile, "Vex")
    client.force_login(tester)
    sheet = reverse("n26-gang-sheet-data", args=[gang.pk])
    url = client.get(sheet, **_JSON).json()["commands"]["founding"]
    for act in ("start", "finish"):
        review = client.get(url, **_JSON).json()
        assert review["act"] == act
        assert review["allowances"] == [{"name": "Vex", "remaining": 3}]
        data = {k: review[k] for k in ("act", "activity", "revision")}
        data.update(source="sheet", request_key=str(uuid4()))
        for replay in (False, True):
            result = endpoint_result(client.post(url, data, **_JSON))
            assert result["requestKey"] == data["request_key"]
            assert result["replay"] == replay
            assert result["message"] and "panel" not in result
        page = client.get(sheet, **_JSON).json()
        assert bool(page["activities"]["founding"]) == (act == "start")
        assert page["foundingBlocksVisit"] == (act == "start")
