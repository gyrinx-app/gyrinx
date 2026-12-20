"""Gang history groups ledger events into player-facing acts, including caused grants,
reversals and edits. Access is owner-only because the journal includes details absent
from the public roster.
"""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core import history
from n26.core.models import Gang, Reason
from n26.core.operations import operation
from n26.library.authoring import (
    add_built_in,
    create_rule,
    create_subtype,
    create_weapon,
)
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import found_gang, hire, refund

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(db):
    return User.objects.create_user("the-owner")


@pytest.fixture
@library_setup
def ganger(make_profile, make_statline):
    profile = make_profile("Ganger", price=55)
    make_statline(profile, movement=5, weapon_skill=4, toughness=3)
    add_built_in(profile, create_subtype("Loner"))
    add_built_in(profile, create_rule("Grit"))
    return profile


@pytest.fixture
def gang(gang_type, owner):
    return found_gang("The Ashen Choir", gang_type, owner=owner, budget=1000)


@pytest.fixture
def vex(gang, ganger, owner):
    return hire(gang, ganger, "Vex", paid=55, actor=owner)


def sentences(gang, viewer=None):
    acts = history.build(Gang.objects.get(pk=gang.pk), viewer=viewer)
    return ["".join(s.text for s in a.spans) for a in acts]


def act_saying(gang, fragment, viewer=None):
    acts = history.build(Gang.objects.get(pk=gang.pk), viewer=viewer)
    for act in acts:
        if fragment in "".join(s.text for s in act.spans):
            return act
    raise AssertionError(
        f"No act says {fragment!r}; the story reads: {sentences(gang)}"
    )


def edit(gang):
    return operation(gang, actor=gang.owner)


@pytest.fixture(autouse=True)
def the_books_stay_honest(gang):
    """Reload the gang before reconciling so operation updates cannot leave this check
    using stale balances.
    """
    yield
    from n26.core.reconcile import assert_reconciled

    assert_reconciled(Gang.objects.get(pk=gang.pk))


class TestTheStoryReadsPlainly:
    """Related grants appear beneath the acquisition that caused them."""

    def test_a_hire_and_refund_fold_their_built_ins_and_tell_the_money(self, gang, vex):
        act = act_saying(gang, "hired Vex, a Ganger")
        assert {sub.name for sub in act.subs} == {"Loner", "Grit"}
        told = sentences(gang)
        assert not any("Loner" in line or "Grit" in line for line in told)
        assert act.credits == -55
        assert act.rating == 55

        own = history.build(Gang.objects.get(pk=gang.pk), viewer=gang.owner)
        assert own
        assert all(a.actor == "You" for a in own)
        named = history.build(Gang.objects.get(pk=gang.pk))
        assert named
        assert all(a.actor == "the-owner" for a in named)

        refund(vex.membership, actor=gang.owner)
        act = act_saying(gang, "returned Ganger for a refund")
        assert act.credits == 55
        assert {sub.name for sub in act.subs} == {"Loner", "Grit"}
        assert not any("removed Loner" in line for line in sentences(gang))

    def test_a_paid_profile_leaves_in_the_story_too(self, gang, vex):
        """Default weapon profiles are omitted, while separately purchased profiles appear
        when acquired and sold.
        """
        from n26.library.authoring import add_weapon_profile
        from n26.tests.sandbox.actions import buy_weapon_profile, sell

        weapon = create_weapon("Autogun", profiles=[("Rapid fire", 0)], price=30)
        blaze = add_weapon_profile(weapon, "Blaze rounds", price=15)
        with edit(gang) as op:
            held = op.assign(weapon, miniature=vex, paid=30)
        act_saying(gang, "bought Autogun")
        acts = history.build(Gang.objects.get(pk=gang.pk))
        told = " ".join(
            "".join(s.text for s in a.spans) + " ".join(sub.name for sub in a.subs)
            for a in acts
        )
        assert "Rapid fire" not in told

        buy_weapon_profile(held, blaze, actor=gang.owner)
        act_saying(gang, "bought Blaze rounds")
        sell(held, actor=gang.owner)
        sold = act_saying(gang, "sold Autogun")
        names = {sub.name for sub in sold.subs}
        assert any("Blaze rounds" in name for name in names)
        assert not any("Rapid fire" in name for name in names)

    def test_the_founding_folds_what_the_gang_type_brings(self, gang_type, owner):
        add_built_in(gang_type, create_rule("Law of the Blade"))
        gang = found_gang("The Blades", gang_type, owner=owner)
        act = act_saying(gang, "created the gang")
        assert {sub.name for sub in act.subs} == {"Law of the Blade"}

    def test_nothing_says_the_machinery_underneath(self, gang, vex):
        with edit(gang) as op:
            op.take_away(vex, create_subtype("Mounted"))
            op.rename(vex, "Vex the Bold")
        told = " ".join(sentences(gang)).casefold()
        for word in ("assignment", "batch", "modifier", "archived"):
            assert word not in told


class TestUndoingReadsAsUndoing:
    """Removing a take-away edit restores the item, and history must describe that
    reversal.
    """

    def test_taking_away_and_resetting_read_as_opposites(self, gang, vex):
        mounted = create_subtype("Mounted")
        with edit(gang) as op:
            op.take_away(vex, mounted)
        act_saying(gang, "took Mounted away from Vex")
        with edit(gang) as op:
            op.reset_edits(vex, "subtype")
        act = act_saying(gang, "put Mounted back on Vex")
        assert act.category == "model"

    def test_one_save_of_several_changes_is_one_line(self, gang, vex):
        with edit(gang) as op:
            op.assign(
                create_subtype("Agile"),
                miniature=vex,
                paid=0,
                reason=Reason.EDITED,
            )
            op.assign(
                create_subtype("Wyrd"),
                miniature=vex,
                paid=0,
                reason=Reason.EDITED,
            )
            op.take_away(vex, create_subtype("Mounted"))
        act = act_saying(gang, "changed what Vex is")
        turns = {sub.name: sub.note for sub in act.subs}
        assert turns == {
            "Agile": "added",
            "Wyrd": "added",
            "Mounted": "taken away",
        }

    def test_a_reset_of_several_edits_is_one_line_saying_reset(self, gang, vex):
        with edit(gang) as op:
            op.assign(
                create_subtype("Agile"),
                miniature=vex,
                paid=0,
                reason=Reason.EDITED,
            )
            op.take_away(vex, create_subtype("Mounted"))
        with edit(gang) as op:
            op.reset_edits(vex, "subtype")
        act = act_saying(gang, "reset what Vex is")
        turns = {sub.name: sub.note for sub in act.subs}
        assert turns == {"Agile": "removed", "Mounted": "back"}


class TestWhenAGrantArrivesLater:
    """A later grant appears in its own batch rather than the original acquisition."""

    def test_a_later_grant_stands_alone_and_unmarked_records_fold_by_cause(
        self, gang, vex
    ):
        from n26.core.models import LedgerEvent

        skill = create_rule("Ferocity")
        with edit(gang) as op:
            op.assign(
                skill,
                miniature=vex,
                caused_by=vex.membership,
                kind=history.Kind.GRANTED,
            )
        act = act_saying(gang, "Vex gained Ferocity", viewer=gang.owner)
        hired = act_saying(gang, "hired Vex")
        assert act.actor == ""
        assert "Ferocity" not in {sub.name for sub in hired.subs}
        assert act.when > hired.when

        # Unmarked records recover their grouping from the recorded cause.
        LedgerEvent.objects.update(batch=None)
        hired = act_saying(gang, "hired Vex")
        assert "Ferocity" in {sub.name for sub in hired.subs}


class TestWhatAnActSaysAboutItself:
    """History preserves old names and identifies changed characteristics."""

    def test_a_rename_keeps_both_names(self, gang, vex):
        with edit(gang) as op:
            op.rename(vex, "Vex the Bold")
        act = act_saying(gang, "renamed Vex to Vex the Bold")
        assert act.note == "Vex → Vex the Bold"

    def test_setting_and_clearing_a_characteristic_name_the_cell_and_change(
        self, gang, vex
    ):
        from n26.core.forms import statline_override_form_for

        form_class = statline_override_form_for(vex.membership.profile)
        form = form_class.opened_on(vex, {"statline-weapon_skill": "2+"})
        assert form.is_valid(), form.errors
        with edit(gang) as op:
            op.set_stats(vex, form.changes())
        act = act_saying(gang, "set Vex's WS to 2+")
        assert "2+" in act.note

        form = form_class.opened_on(vex, {"statline-weapon_skill": ""})
        assert form.is_valid(), form.errors
        with edit(gang) as op:
            op.set_stats(vex, form.changes())
        act = act_saying(gang, "cleared Vex's WS")
        assert "prints again" in act.note


class TestTheGangsOwnFacts:
    """Budget and gang-name changes appear in history; display preferences do not."""

    def test_the_budget_change_is_in_the_history(self, gang, vex):
        with edit(gang) as op:
            op.set_budget(1500)
        act = act_saying(gang, "set the budget to 1500¢")
        assert act.note == "1000¢ → 1500¢"
        assert act.category == "credits"

    def test_lifting_the_budget_says_the_gang_spends_freely(self, gang):
        with edit(gang) as op:
            op.set_budget(None)
        act = act_saying(gang, "lifted the budget")
        assert act.note == "1000¢ → unlimited"

    def test_renaming_the_gang_keeps_both_names(self, gang):
        with edit(gang) as op:
            op.rename_gang("The Ashen Few")
        act = act_saying(gang, "renamed the gang The Ashen Choir to The Ashen Few")
        assert act.category == "gang"

    def test_a_budget_that_did_not_move_says_nothing(self, gang):
        before = len(sentences(gang))
        with edit(gang) as op:
            op.set_budget(gang.starting_credits)
            op.rename_gang(gang.name)
        assert len(sentences(gang)) == before

    def test_a_refused_budget_leaves_the_page_stating_what_is_stored(
        self, client, gang, vex
    ):
        """A refused budget change leaves the displayed gang values unchanged."""
        client.force_login(gang.owner)
        response = client.post(
            reverse("n26-edit-gang", args=[gang.pk]),
            {"name": "The Ashen Few", "starting_credits": "10", "colour": "red"},
        )
        assert response.status_code == 200
        assert response.context["gang"].name == "The Ashen Choir"
        assert response.context["gang"].starting_credits == 1000
        assert "budget" not in " ".join(sentences(gang))

    def test_the_edit_page_records_what_it_changed(self, client, gang):
        """Submitting the edit form records name and budget changes."""
        client.force_login(gang.owner)
        response = client.post(
            reverse("n26-edit-gang", args=[gang.pk]),
            {"name": "The Ashen Few", "starting_credits": "1500", "colour": "red"},
        )
        assert response.status_code == 302
        told = " ".join(sentences(gang))
        assert "renamed the gang The Ashen Choir to The Ashen Few" in told
        assert "set the budget to 1500¢" in told


class TestTheCostDoesNotFollowTheLength:
    """History and snapshot query counts stay fixed as events grow."""

    def _lengthen(self, gang, vex, acts):
        for number in range(acts):
            with edit(gang) as op:
                op.rename(vex, f"Vex {number}")

    def test_full_history_and_snapshots_keep_their_query_budgets_as_acts_grow(
        self, gang, vex, django_assert_num_queries
    ):
        self._lengthen(gang, vex, 5)
        short = Gang.objects.get(pk=gang.pk)
        with django_assert_num_queries(3):
            short_acts = history.build(short, viewer=gang.owner)
        short = Gang.objects.get(pk=gang.pk)
        with django_assert_num_queries(2):
            short_snapshot = history.latest(short, viewer=gang.owner)
        assert len(short_snapshot) == 5

        self._lengthen(gang, vex, 10)
        long = Gang.objects.get(pk=gang.pk)
        with django_assert_num_queries(3):
            long_acts = history.build(long, viewer=gang.owner)
        long = Gang.objects.get(pk=gang.pk)
        with django_assert_num_queries(2):
            long_snapshot = history.latest(long, viewer=gang.owner)
        assert len(long_acts) == len(short_acts) + 10
        assert len(long_snapshot) == 5


class TestASnapshotOfTheStory:
    """Snapshots read a bounded window of recent events and use the same act descriptions
    as full history.
    """

    def _lengthen(self, gang, vex, acts):
        for number in range(acts):
            with edit(gang) as op:
                op.rename(vex, f"Vex {number}")

    def told(self, acts):
        return ["".join(span.text for span in act.spans) for act in acts]

    def test_snapshots_name_the_newest_acts_without_links_and_respect_the_limit(
        self, gang, vex
    ):
        latest = history.latest(Gang.objects.get(pk=gang.pk), viewer=gang.owner)
        assert self.told(latest)[0].startswith("hired Vex")
        assert any("Vex" in line for line in self.told(latest))
        assert not any(span.href for act in latest for span in act.spans)

        self._lengthen(gang, vex, 4)
        whole = Gang.objects.get(pk=gang.pk)
        page = list(reversed(history.build(whole, viewer=gang.owner)))[:5]
        latest = history.latest(whole, viewer=gang.owner)
        assert self.told(latest) == self.told(page)

        latest = history.latest(Gang.objects.get(pk=gang.pk), limit=3)
        assert len(latest) == 3

    def test_a_gang_nothing_has_been_done_to_has_nothing_to_tell(
        self, gang_type, owner
    ):
        """A gang created directly without ledger events has no recent acts."""
        bare = Gang.objects.create(
            name="The Rust Sermon", owner=owner, gang_type=gang_type
        )

        assert history.latest(bare) == []

    def test_it_reads_only_the_last_stretch_of_events(self, gang, vex):
        """The snapshot event window bounds results even when the caller requests more
        acts.
        """
        self._lengthen(gang, vex, history.SNAPSHOT_WINDOW + 20)
        whole = Gang.objects.get(pk=gang.pk)

        snapshot = history.latest(whole, limit=1000, viewer=gang.owner)
        assert len(snapshot) <= history.SNAPSHOT_WINDOW
        assert len(history.build(whole, viewer=gang.owner)) > len(snapshot)


class TestThePageIsTheOwners:
    """Only owners can read history; URL parameters filter and paginate it."""

    def test_the_owner_reads_real_acts_and_address_filters_narrow_them(
        self, client, gang, vex
    ):
        from n26.tests.test_react_helpers import island_props

        def shown(response):
            props = island_props(response, "gang-history")
            return [act for day in props["days"] for act in day["acts"]], props

        def told(act):
            return "".join(span["text"] for span in act["spans"])

        client.force_login(gang.owner)
        at = reverse("n26-gang-history", args=[gang.pk])
        response = client.get(at)
        acts, props = shown(response)
        hired = [act for act in acts if told(act) == "hired Vex, a Ganger"]
        assert len(hired) == 1
        assert hired[0]["miniatureId"] == str(vex.pk)
        assert hired[0]["category"] == "credits"
        assert hired[0]["actor"] == "You"
        assert props["action"] == at
        assert props["query"] == ""
        assert props["kindField"]["name"] == "kind"
        assert props["kindField"]["label"] == "Action type"
        assert props["kindField"]["blank"] == "All action types"
        assert props["modelField"]["name"] == "model"

        with edit(gang) as op:
            op.rename(vex, "Vex the Bold")
        credits = client.get(at, {"kind": "credits"})
        credit_acts, credit_props = shown(credits)
        assert len(credit_acts) == 1
        assert credit_acts[0]["category"] == "credits"
        assert credit_acts[0]["miniatureId"] == str(vex.pk)
        assert credit_acts[0]["when"] == hired[0]["when"]
        assert told(credit_acts[0]).startswith("hired ")
        assert credit_props["narrowed"]
        assert credit_props["kindField"]["value"] == "credits"

        searched = client.get(at, {"q": "renamed"})
        renamed, searched_props = shown(searched)
        assert len(renamed) == 1
        assert told(renamed[0]) == "renamed Vex to Vex the Bold"
        assert renamed[0]["category"] == "model"
        assert renamed[0]["miniatureId"] == str(vex.pk)
        assert searched_props["query"] == "renamed"
        assert searched_props["narrowed"]

    def test_an_unknown_model_leaves_the_other_history_filters_alone(
        self, client, gang, vex
    ):
        from n26.tests.test_react_helpers import island_props

        client.force_login(gang.owner)
        at = reverse("n26-gang-history", args=[gang.pk])
        with edit(gang) as op:
            op.rename(vex, "Vex the Bold")

        for filters in ({}, {"kind": "credits", "q": "Vex"}):
            expected = island_props(client.get(at, filters), "gang-history")
            stale = island_props(
                client.get(at, {**filters, "model": "gone"}), "gang-history"
            )
            assert expected["days"]
            assert stale == expected

    def test_a_former_model_is_still_a_valid_filter(self, client, gang, vex):
        from n26.tests.test_react_helpers import island_props

        refund(vex.membership, actor=gang.owner)
        client.force_login(gang.owner)
        at = reverse("n26-gang-history", args=[gang.pk])
        props = island_props(client.get(at, {"model": vex.pk}), "gang-history")
        assert props["modelField"]["value"] == str(vex.pk)
        assert props["days"]
        assert all(
            act["miniatureId"] == str(vex.pk)
            for day in props["days"]
            for act in day["acts"]
        )

        excluded = island_props(
            client.get(at, {"model": vex.pk, "q": "Nobody"}), "gang-history"
        )
        assert excluded["modelField"]["value"] == str(vex.pk)
        assert not excluded["days"]

    def test_a_stranger_is_told_nothing_is_here(self, client, gang):
        client.force_login(User.objects.create_user("a-stranger"))
        response = client.get(reverse("n26-gang-history", args=[gang.pk]))
        assert response.status_code == 404

    def test_a_signed_out_reader_is_sent_to_sign_in(self, client, gang):
        response = client.get(reverse("n26-gang-history", args=[gang.pk]))
        assert response.status_code == 302

    def test_a_long_story_is_read_a_page_at_a_time(self, client, gang, vex):
        """Pagination limits displayed acts and preserves the search query."""
        from n26.core.views.history import PER_PAGE

        for number in range(PER_PAGE + 2):
            with edit(gang) as op:
                op.rename(vex, f"Vex {number}")
        from n26.tests.test_react_helpers import island_props

        client.force_login(gang.owner)
        at = reverse("n26-gang-history", args=[gang.pk])
        first = island_props(client.get(at), "gang-history")
        assert sum(len(day["acts"]) for day in first["days"]) == PER_PAGE
        assert first["pages"]["of"] == 2
        assert first["pages"]["previous"] == ""
        assert any(
            "page=2" in number["href"]
            for number in first["pages"]["numbers"]
            if not number["elided"]
        )
        second = island_props(
            client.get(at, {"page": 2, "q": "renamed"}), "gang-history"
        )
        assert "q=renamed" in second["pages"]["previous"]
        assert second["pages"]["label"] == "Page 2 of 2"


class TestCounterBookkeepingStaysOutOfHistory:
    """Counter baselines do not displace the gang's visible acts."""

    def test_checkpoints_do_not_displace_player_acts(self, gang, vex):
        from n26.core.models import LedgerEvent
        from n26.library.authoring import create_counter

        with edit(gang) as op:
            held = op.assign(create_counter("Kill Count"), miniature=vex)
        before = history.latest(gang)
        LedgerEvent.objects.bulk_create(
            [
                LedgerEvent(
                    gang=gang,
                    assignment=held,
                    kind=LedgerEvent.Kind.COUNTER_CHECKPOINTED,
                    counter_before=0,
                    counter_delta=0,
                    counter_after=0,
                )
                for _ in range(history.SNAPSHOT_WINDOW + 1)
            ]
        )
        assert [act.spans for act in history.latest(gang)] == [
            act.spans for act in before
        ]
        assert not any(
            "counter opened" in line or "counter checkpointed" in line
            for line in sentences(gang)
        )
