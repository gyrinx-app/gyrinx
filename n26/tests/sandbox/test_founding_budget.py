"""Model-specific Trade Point allowances during founding and hire-time actions. Content
modifiers grant allowances; purchases retain their original buyer and spending action.
Refunds return Trade Points to that balance, while sales and equipment moves leave them
spent. Reopening an action preserves earlier spending.

The first completed founding action separates original members from later recruits.
Later recruits use individual hire-time actions against their lifetime allowance.
Equipment-list purchases do not spend Trade Points; overspending can be explicitly
confirmed.
"""

import pytest
from django.contrib.auth.models import User
from django.db import transaction

from n26.core.browse import browse
from n26.core.card import build_card, build_modifier_index
from n26.core.effects import compute
from n26.core.founding import budget_for, budget_granted
from n26.core.models import Activity
from n26.core.reconcile import assert_reconciled
from n26.library.models import (
    GangType,
    Profile,
    ProfileType,
    Stat,
    Statline,
    StatlineType,
    StatlineTypeStat,
    Subtype,
    get_default_pack,
)
from n26.tests.fixtures import island_props, library_setup
from n26.tests.sandbox.actions import (
    add_entry,
    assign,
    buy,
    choose,
    complete_action,
    create_collection,
    create_pickable,
    create_picklist,
    create_slot,
    create_slot_type,
    create_trading_post,
    create_wargear,
    found_gang,
    hire_with_option,
    move,
    open_founding,
    refund,
    sell,
    start_action,
    visit_trading_post,
)
from n26.tests.test_react_helpers import fighter_edit_props

pytestmark = pytest.mark.django_db

FOUNDING_KIND = Activity.Kind.FOUNDING


def hold_as_affiliation(gang, pickable, slot_type):
    """Assign the affiliation pickable through a gang-held slot."""
    offered = create_picklist("Affiliations", slot_type, members=[pickable])
    slot = create_slot(
        "Affiliation",
        slot_type,
        offered,
        label="Affiliation",
        assigned_to="gang",
    )
    choose(assign(slot, gang=gang), pickable)


@pytest.fixture
def player():
    return User.objects.create_user("tom")


#: Gang-list profiles and their built-in rank subtypes. Hunters are Specialists; Hive
#: Scum are Gangers.
GANG_LISTS = {
    "Venators": [
        ("Hunt Leader", "Leader"),
        ("Hunt Champion", "Champion"),
        ("Hunter", "Specialist"),
    ],
    "Outcast": [
        ("Leader", "Leader"),
        ("Champion", "Champion"),
        ("Hive Scum", "Ganger"),
    ],
}

#: An allied Champion outside either gang’s own list.
ALLIES = [("Bone Scrivener", "Champion")]


@library_setup
def _build_ranks():
    from n26.library.models import Subtype

    return {
        name: Subtype.objects.create(name=name)
        for name in ("Leader", "Champion", "Specialist", "Ganger")
    }


@library_setup
def _build_budget_library(ranks, make_profile, make_statline):
    """Author two gang lists and one allied profile before running the seed. Standard
    grants target each gang’s own profiles rather than every profile sharing its rank.
    """
    from n26.library.authoring import add_built_in, create_category
    from n26.library.models import GangType
    from n26.library.standard_content import GANG_LIST_SECTION, STANDARD_CONTENT

    entries = {}

    def author(gang_type, section, name, rank):
        category = create_category(section, f"{gang_type.name} {rank} {section}")
        profile = make_profile(
            f"{gang_type.name} {name}", price=50, gang_type=gang_type, category=category
        )
        make_statline(profile)
        add_built_in(profile, ranks[rank])
        entries[(gang_type.name, name)] = profile

    for gang_type_name, rows in GANG_LISTS.items():
        gang_type = GangType.objects.create(name=gang_type_name)
        for name, rank in rows:
            author(gang_type, GANG_LIST_SECTION, name, rank)

    allies = GangType.objects.create(name="Allies")
    for name, rank in ALLIES:
        author(allies, "Allies", name, rank)

    STANDARD_CONTENT["founding-budgets"].create()
    return entries


@library_setup
def _seed_budget_catalogue():
    pack = get_default_pack()
    ranks = _build_ranks()
    shape = StatlineType.objects.create(name="Person", pack=pack)
    definitions = [
        ("M", "Movement", {"is_inches": True}),
        ("WS", "Weapon Skill", {"is_target": True, "is_inverted": True}),
        ("T", "Toughness", {}),
    ]
    for position, (short, full, flags) in enumerate(definitions):
        stat = Stat.objects.create(short_name=short, full_name=full, pack=pack, **flags)
        StatlineTypeStat.objects.create(
            statline_type=shape, stat=stat, position=position, pack=pack
        )
    person = ProfileType.objects.create(name="Fighter", statline_type=shape, pack=pack)
    escher = GangType.objects.create(name="Escher", pack=pack)

    def make_profile(name, **kwargs):
        kwargs.setdefault("profile_type", person)
        kwargs.setdefault("gang_type", escher)
        if "pack" not in kwargs and "pack_id" not in kwargs:
            kwargs["pack_id"] = pack.pk
        return Profile.objects.create(name=name, **kwargs)

    def make_statline(profile):
        # Entry statlines contain no values.
        return Statline.objects.create(profile=profile, pack=pack)

    _build_budget_library(ranks, make_profile, make_statline)


@pytest.fixture(scope="class")
def _prepared_budget_catalogue(django_db_setup, django_db_blocker):
    """Share the authored lists; ordinary rollback isolates each case's edits.

    The catalogue is for same-connection cases, not transactional or threaded ones.
    """
    with django_db_blocker.unblock(), transaction.atomic():
        _seed_budget_catalogue()
        try:
            yield
        finally:
            transaction.set_rollback(True)


@pytest.fixture
def person_statline_type(default_pack, _prepared_budget_catalogue):
    return StatlineType.objects.get(name="Person", pack=default_pack)


@pytest.fixture
def person_type(person_statline_type):
    return ProfileType.objects.get(name="Fighter", statline_type=person_statline_type)


@pytest.fixture
def gang_type(default_pack, _prepared_budget_catalogue):
    return GangType.objects.get(name="Escher", pack=default_pack)


@pytest.fixture
def ranks(default_pack, _prepared_budget_catalogue):
    return {
        name: Subtype.objects.get(name=name, pack=default_pack)
        for name in ("Leader", "Champion", "Specialist", "Ganger")
    }


@pytest.fixture
def library(default_pack, _prepared_budget_catalogue):
    return {
        (gang_name, name): Profile.objects.get(
            name=f"{gang_name} {name}", gang_type__name=gang_name, pack=default_pack
        )
        for gang_name, rows in [*GANG_LISTS.items(), ("Allies", ALLIES)]
        for name, _ in rows
    }


@pytest.fixture
def budgets(library):
    """Expose the authored catalogue with founding-budget standard content already seeded."""
    return library


@pytest.fixture
def venators(library):
    from n26.library.models import GangType

    return GangType.objects.get(name="Venators")


@pytest.fixture
def outcast(library):
    from n26.library.models import GangType

    return GangType.objects.get(name="Outcast")


@pytest.fixture
def gang(venators, player):
    return open_founding(
        found_gang("The Long Hunt", venators, owner=player, budget=1000)
    )


@pytest.fixture
def hire_into(library):
    """Hire a named catalogue profile, then assign any additional subtypes."""

    def make(gang, entry, name, *rank_rows):
        gang_type, entry_name = entry
        model = hire_with_option(gang, library[(gang_type, entry_name)], name)
        for rank in rank_rows:
            assign(rank, miniature=model)
        return model

    return make


@pytest.fixture
def leader(gang, hire_into):
    return hire_into(gang, ("Venators", "Hunt Leader"), "Rasp")


@pytest.fixture
@library_setup
def kit(db):
    """Two items with credit and Trade Point prices, plus one exclusive to equipment lists."""
    return {
        "mesh": create_wargear("Mesh armour", price=15, trade_point_price=1),
        "plate": create_wargear("Flak plate", price=40, trade_point_price=3),
        "relic": create_wargear("Hunt banner", price=20, is_exclusive=True),
    }


@pytest.fixture
def post(kit):
    return create_trading_post("Trading Post", contains=[type(kit["mesh"])])


@pytest.fixture
@library_setup
def legacy_list(kit):
    """An equipment-list fixture containing all three items."""
    listed = create_collection("House Escher Equipment List")
    for thing in kit.values():
        add_entry(listed, thing)
    return listed


def line_for(view, name):
    return next(line for line in view.all_lines() if line.name == name)


def reading(miniature):
    """Read the model’s total authored allowance from its computed card."""
    card = build_card(miniature, with_options=True)
    index = build_modifier_index([node.assignable for node in card.all_nodes()])
    return budget_granted(compute(card, index))


def budget(miniature):
    card = build_card(miniature, with_options=True)
    index = build_modifier_index([node.assignable for node in card.all_nodes()])
    return budget_for(miniature.gang, miniature, compute(card, index))


def buy_at_founding(miniature, line, **kwargs):
    """Buy from the Trading Post against the model's founding allowance."""
    return buy(
        miniature,
        line,
        activity=miniature.gang.open_activity(FOUNDING_KIND),
        **kwargs,
    )


def grant_on_hidden(name, amount):
    from n26.library.authoring import (
        create_hidden,
        ef_contributes_to_counter,
        modifier,
        targets_model,
    )
    from n26.library.standard_content import founding_budget_counter

    hidden = create_hidden(name)
    modifier(
        name,
        targets_model(),
        ef_contributes_to_counter(founding_budget_counter(), amount),
        attach_to=hidden,
    )
    return hidden


def change_before_lock(monkeypatch, change):
    """Insert a gang operation after the view reads state but before its write acquires the
    lock.
    """
    from contextlib import contextmanager

    from n26.core import operations

    original = operations.operation
    changed = False

    @contextmanager
    def intervening_operation(gang, **kwargs):
        nonlocal changed
        if not changed:
            changed = True
            with original(gang, actor=gang.owner) as op:
                change(op)
        with original(gang, **kwargs) as op:
            yield op

    monkeypatch.setattr(operations, "operation", intervening_operation)


class TestWhatTheBooksGrant:
    """Standard grants match profiles from the gang’s own list; allied profiles sharing
    their ranks receive no grant.
    """

    def test_each_venator_rank_reads_its_own_allowance(self, gang, leader, hire_into):
        assert reading(leader) == 5
        assert reading(hire_into(gang, ("Venators", "Hunt Champion"), "Kel")) == 4
        assert reading(hire_into(gang, ("Venators", "Hunter"), "Tuk")) == 3

    def test_an_outcast_hive_scum_may_spend_nothing(self, outcast, player, hire_into):

        gang = open_founding(
            found_gang("The Unhoused", outcast, owner=player, budget=1000)
        )

        assert reading(hire_into(gang, ("Outcast", "Hive Scum"), "Nix")) == 0

    def test_an_ally_ranked_champion_may_spend_nothing(
        self, outcast, player, hire_into
    ):
        """An allied Champion does not match the standard grant’s profile restriction."""
        gang = open_founding(
            found_gang("The Unhoused", outcast, owner=player, budget=1000)
        )

        hired = hire_into(gang, ("Allies", "Bone Scrivener"), "Aster")

        assert reading(hired) == 0

    def test_a_model_given_a_second_rank_still_spends_the_better_figure(
        self, gang, ranks, hire_into
    ):
        """Adding a Champion subtype to a Hunt Leader does not change its profile-specific
        allowance.
        """
        both = hire_into(gang, ("Venators", "Hunt Leader"), "Rasp", ranks["Champion"])

        assert reading(both) == 5

    def test_a_clanless_gang_adds_one_more(self, outcast, player, hire_into):
        from n26.library.models import Affiliation
        from n26.library.standard_content import STANDARD_CONTENT

        clanless = Affiliation.objects.create(name="Clanless")
        STANDARD_CONTENT["founding-budgets"].create()
        gang = open_founding(
            found_gang("The Unhoused", outcast, owner=player, budget=1000)
        )
        assign(clanless, gang=gang)

        assert reading(hire_into(gang, ("Outcast", "Leader"), "Sura")) == 5
        assert reading(hire_into(gang, ("Outcast", "Champion"), "Nix")) == 4
        assert reading(hire_into(gang, ("Outcast", "Hive Scum"), "Tuk")) == 0

    def test_a_clanless_pickable_adds_one_more(self, outcast, player, hire_into):
        """Grant the Clanless bonus through the gang-held affiliation pickable."""
        from n26.library.standard_content import STANDARD_CONTENT

        slot_type = create_slot_type("Affiliation", "Affiliations")
        clanless = create_pickable("Clanless", slot_type)
        STANDARD_CONTENT["founding-budgets"].create()
        gang = open_founding(
            found_gang("The Unhoused", outcast, owner=player, budget=1000)
        )
        hold_as_affiliation(gang, clanless, slot_type)

        assert reading(hire_into(gang, ("Outcast", "Leader"), "Sura")) == 5
        assert reading(hire_into(gang, ("Outcast", "Champion"), "Nix")) == 4
        assert reading(hire_into(gang, ("Outcast", "Hive Scum"), "Tuk")) == 0

    def test_a_gang_whose_book_grants_none_reads_nothing(
        self, gang_type, player, library, hire_with_escher
    ):

        escher = open_founding(
            found_gang("The Wire", gang_type, owner=player, budget=1000)
        )

        assert reading(hire_with_escher(escher, "Yolanda")) == 0


@pytest.fixture
def hire_with_escher(ranks, make_profile, make_statline):
    """Hire a Leader profile outside the standard founding-budget grants."""

    def make(gang, name):
        from n26.library.authoring import add_built_in

        profile = make_profile("Escher Leader", price=50, gang_type=gang.gang_type)
        make_statline(profile)
        add_built_in(profile, ranks["Leader"])
        return hire_with_option(gang, profile, name)

    return make


class TestWhatCountsAgainstIt:
    """Equipment lists use credits; Trading Post purchases spend TP."""

    def test_an_equipment_list_line_does_not_charge_or_print_tp(self, legacy_list):
        line = line_for(browse(legacy_list), "Flak plate")

        assert line.charges_trade_points is False
        assert line.shows_trade_points is False

    def test_a_trading_post_line_charges_and_prints_tp(self, post):
        line = line_for(browse(post), "Flak plate")

        assert line.charges_trade_points is True
        assert line.shows_trade_points is True

    def test_an_exclusive_line_stays_on_the_equipment_list(self, legacy_list):
        """Exclusive equipment-list items remain available without a Trade Point price."""
        line = line_for(browse(legacy_list), "Hunt banner")

        assert line.is_exclusive is True
        assert line.trade_points is None

    def test_an_equipment_list_purchase_leaves_the_allowance(
        self, gang, leader, legacy_list
    ):
        bought = buy(leader, line_for(browse(legacy_list), "Flak plate"))

        assert bought.ledger_entry.trade_points == 0
        assert bought.ledger_entry.activity is None
        assert budget(leader).remaining == 5
        assert_reconciled(gang)

    def test_a_purchase_takes_it_off_the_model(self, gang, leader, post):
        bought = buy_at_founding(leader, line_for(browse(post), "Flak plate"))

        assert bought.ledger_entry.trade_points == 3
        assert bought.ledger_entry.activity == gang.open_activity(FOUNDING_KIND)
        assert budget(leader).remaining == 2
        assert_reconciled(gang)

    def test_another_models_spending_is_not_this_ones(
        self, gang, leader, hire_into, post
    ):

        kel = hire_into(gang, ("Venators", "Hunt Champion"), "Kel")
        buy_at_founding(leader, line_for(browse(post), "Flak plate"))

        assert budget(leader).spent == 3
        assert budget(kel).spent == 0
        assert budget(kel).remaining == 4

    def test_a_weapons_paid_rounds_count_with_it(self, gang, leader, post):

        mesh = line_for(browse(post), "Mesh armour")
        plate = line_for(browse(post), "Flak plate")
        buy_at_founding(leader, mesh)
        buy_at_founding(leader, plate)

        assert budget(leader).spent == 4
        assert budget(leader).remaining == 1

    def test_spending_past_it_is_allowed(self, gang, leader, post):
        """Trade Point overspending leaves a negative balance: Inform rather than police."""
        for _ in range(2):
            buy_at_founding(leader, line_for(browse(post), "Flak plate"))

        assert budget(leader).remaining == -1
        assert_reconciled(gang)


class TestMovingWhatWasBought:
    """Equipment moves preserve the original buyer’s spending. Only refunding returns Trade
    Points.
    """

    def test_stashing_preserves_the_buyers_points_and_display_facts(
        self, gang, leader, post
    ):
        bought = buy_at_founding(leader, line_for(browse(post), "Flak plate"))
        before = budget(leader).facts

        move(bought, gang.stash)

        assert budget(leader).spent == 3
        assert budget(leader).remaining == 2
        assert budget(leader).facts == before
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_handing_it_over_preserves_the_buyer_and_refunds_return_to_them(
        self, gang, leader, hire_into, post
    ):
        kel = hire_into(gang, ("Venators", "Hunt Champion"), "Kel")
        bought = buy_at_founding(leader, line_for(browse(post), "Flak plate"))

        move(bought, kel)

        assert budget(leader).spent == 3
        assert budget(kel).spent == 0
        assert budget(kel).remaining == 4
        assert_reconciled(gang)

        refund(bought)

        assert budget(leader).spent == 0
        assert budget(kel).spent == 0
        assert budget(kel).remaining == 4
        gang.refresh_from_db()
        assert_reconciled(gang)


class TestGivingSomethingBack:
    """Refund Trade Points to the purchase’s original allowance; selling leaves them spent."""

    def test_a_refund_returns_to_the_founding_action(self, gang, leader, post):
        bought = buy_at_founding(leader, line_for(browse(post), "Flak plate"))

        refund(bought)

        assert budget(leader).spent == 0
        assert budget(leader).remaining == 5
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_a_purchase_that_paid_only_trade_points_is_refunded_all_the_same(
        self, gang, leader, post
    ):
        """A zero-credit purchase still has a refundable Trade Point payment."""
        from n26.core.models import LedgerEvent

        bought = buy_at_founding(leader, line_for(browse(post), "Flak plate"), paid=0)
        assert bought.ledger_entry.paid == 0

        refund(bought)

        event = LedgerEvent.objects.get(
            assignment=bought, kind=LedgerEvent.Kind.REFUNDED
        )
        assert event.trade_points_delta == -3
        assert event.credits_delta == 0
        assert budget(leader).spent == 0
        assert budget(leader).remaining == 5
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_a_sale_returns_no_trade_points(self, gang, leader, post):

        bought = buy_at_founding(leader, line_for(browse(post), "Flak plate"))

        sell(bought)

        assert budget(leader).spent == 3
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_a_refund_after_the_action_closed_returns_to_the_allowance(
        self, gang, leader, post
    ):
        """Refund the original completed action; the next founding action sees the returned
        points.
        """
        bought = buy_at_founding(leader, line_for(browse(post), "Flak plate"))
        complete_action(gang, FOUNDING_KIND)

        refund(bought)
        start_action(gang, FOUNDING_KIND)

        assert budget(leader).spent == 0
        assert budget(leader).remaining == 5
        gang.refresh_from_db()
        assert_reconciled(gang)


class TestFinishingAndStartingAgain:
    """Reopened founding actions retain prior spending. Models hired after founding
    completes require their own hire-time actions.
    """

    def test_a_completed_action_hides_the_budget_without_changing_the_grant(
        self, gang, leader
    ):
        complete_action(gang, FOUNDING_KIND)

        assert budget(leader) is None
        assert reading(leader) == 5

    def test_restarting_retains_spend_and_its_action_then_adds_later_purchases(
        self, gang, leader, hire_into, post
    ):
        first = buy_at_founding(leader, line_for(browse(post), "Flak plate"))
        complete_action(gang, FOUNDING_KIND)
        kel = hire_into(gang, ("Venators", "Hunt Champion"), "Kel")

        start_action(gang, FOUNDING_KIND)

        assert budget(leader).spent == 3
        assert budget(leader).remaining == 2
        assert budget(kel) is None
        from n26.core.operations import operation

        with operation(gang, actor=gang.owner) as op:
            op.start_hire_time_tp(kel)
        assert budget(kel).spent == 0
        assert budget(kel).remaining == 4
        assert first.ledger_entry.activity != gang.open_activity(FOUNDING_KIND)
        assert_reconciled(gang)

        buy_at_founding(leader, line_for(browse(post), "Mesh armour"))

        assert budget(leader).spent == 4
        assert budget(leader).remaining == 1
        gang.refresh_from_db()
        assert_reconciled(gang)


class TestTwoAllowancesAtOnce:
    """When personal and gang-visit allowances are both open, personal purchases leave the
    gang visit unchanged.
    """

    def test_a_founding_purchase_is_not_the_visits(self, gang, leader, post):
        visit_trading_post(gang, brought=6)

        buy_at_founding(leader, line_for(browse(post), "Mesh armour"))

        gang.refresh_from_db()
        assert budget(leader).spent == 1
        assert gang.trade_points_left == 6

    def test_and_the_visits_purchases_are_not_the_models(
        self, gang, leader, hire_into, post
    ):

        visit_trading_post(gang, brought=6)
        vesh = hire_into(gang, ("Allies", "Bone Scrivener"), "Vesh")

        buy(vesh, line_for(browse(post), "Mesh armour"))

        gang.refresh_from_db()
        assert gang.trade_points_left == 5
        assert budget(leader).spent == 0


class TestTheSeed:
    """Seed grants idempotently using modifier effects and scopes rather than display
    names.
    """

    def test_it_reports_complete_once_run(self, budgets):
        from n26.library.standard_content import STANDARD_CONTENT

        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert present == wanted

    def test_running_it_again_creates_nothing(self, budgets):
        from n26.library.models import Modifier
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        raising = Modifier.objects.filter(
            contributes_to_counter__counter=founding_budget_counter()
        )
        before = set(raising.values_list("pk", flat=True))

        STANDARD_CONTENT["founding-budgets"].create()

        assert set(raising.values_list("pk", flat=True)) == before

    def test_a_reworded_modifier_is_left_alone(self, budgets, venators):
        """Renaming a seeded modifier must not create a duplicate contribution."""
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        raising = venators.modifiers.filter(
            contributes_to_counter__counter=founding_budget_counter()
        )
        carried = raising.get(contributes_to_counter__amount=5)
        carried.name = "Hunt Leaders get five"
        carried.save()
        before = sorted(raising.values_list("pk", flat=True))

        STANDARD_CONTENT["founding-budgets"].create()

        assert sorted(raising.values_list("pk", flat=True)) == before
        assert raising.count() == 3

    def test_a_later_entry_is_reported_and_added_to_the_existing_modifier(
        self, budgets, venators, ranks, make_profile, make_statline
    ):
        from n26.library.authoring import add_built_in, create_category
        from n26.library.standard_content import (
            GANG_LIST_SECTION,
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        newcomer = make_profile(
            "Ogryn Hunt Leader",
            price=50,
            gang_type=venators,
            category=create_category(GANG_LIST_SECTION, "Venators Ogryn"),
        )
        make_statline(newcomer)
        add_built_in(newcomer, ranks["Leader"])

        raising = venators.modifiers.filter(
            contributes_to_counter__counter=founding_budget_counter()
        )
        before = sorted(raising.values_list("pk", flat=True))

        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert present == wanted - 1

        STANDARD_CONTENT["founding-budgets"].create()

        assert STANDARD_CONTENT["founding-budgets"].check() == (wanted, wanted)

        assert sorted(raising.values_list("pk", flat=True)) == before
        named = raising.get(contributes_to_counter__amount=5).targets_miniature
        assert newcomer.pk in {
            profile.pk
            for row in named.is_profile.all()
            for profile in row.profiles.all()
        }

    def test_a_contribution_reaching_the_wrong_models_is_brought_round(
        self, budgets, venators, ranks
    ):
        """Repair the existing grant’s scope to target the gang’s own profiles without
        creating a second contribution.
        """
        from n26.library.authoring import (
            ef_contributes_to_counter,
            has_subtypes,
            recompose_modifier,
            targets_every_model,
        )
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        counter = founding_budget_counter()
        raising = venators.modifiers.filter(contributes_to_counter__counter=counter)
        carried = raising.get(contributes_to_counter__amount=5)
        recompose_modifier(
            carried,
            carried.name,
            targets_every_model(has_subtypes(ranks["Leader"])),
            ef_contributes_to_counter(counter, 5),
        )
        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert present == wanted - 1

        STANDARD_CONTENT["founding-budgets"].create()

        assert STANDARD_CONTENT["founding-budgets"].check() == (wanted, wanted)
        assert raising.count() == 3

    def test_a_better_rank_replaces_the_lesser_contribution_and_reads_once(
        self, gang, budgets, venators, ranks, library, hire_into
    ):
        from n26.library.authoring import add_built_in
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        was_a_champion = library[("Venators", "Hunt Champion")]
        add_built_in(was_a_champion, ranks["Leader"])

        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert present == wanted - 2

        STANDARD_CONTENT["founding-budgets"].create()

        settled, expected = STANDARD_CONTENT["founding-budgets"].check()
        assert settled == expected
        raising = venators.modifiers.filter(
            contributes_to_counter__counter=founding_budget_counter()
        )
        named = {
            row.contributes_to_counter.amount: {
                profile.pk
                for condition in row.targets_miniature.is_profile.all()
                for profile in condition.profiles.all()
            }
            for row in raising
        }
        # Only the highest applicable rank grant names the profile. Remove the unused
        # lower grant when no profiles remain in it.
        assert was_a_champion.pk in named[5]
        assert all(
            was_a_champion.pk not in reached
            for reached in named.values()
            if reached is not named[5]
        )
        assert 4 not in named

        assert reading(hire_into(gang, ("Venators", "Hunt Champion"), "Kel")) == 5

    def test_a_removed_rank_loses_its_modifier_without_changing_other_grants(
        self, gang, budgets, venators, library, hire_into
    ):
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        library[("Venators", "Hunter")].delete()

        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert present == wanted - 1

        STANDARD_CONTENT["founding-budgets"].create()

        settled, expected = STANDARD_CONTENT["founding-budgets"].check()
        assert settled == expected
        assert not venators.modifiers.filter(
            contributes_to_counter__counter=founding_budget_counter(),
            contributes_to_counter__amount=3,
        ).exists()

        assert reading(hire_into(gang, ("Venators", "Hunt Leader"), "Rasp")) == 5
        assert reading(hire_into(gang, ("Venators", "Hunt Champion"), "Kel")) == 4

    def test_the_rank_scope_survives_an_emptied_entry_set_without_reaching_others(
        self, gang, budgets, venators, ranks, hire_into
    ):
        from n26.library.standard_content import founding_budget_counter

        carried = venators.modifiers.get(
            contributes_to_counter__counter=founding_budget_counter(),
            contributes_to_counter__amount=5,
        )
        scope = carried.targets_miniature
        assert scope.is_profile.filter(negate=False).exists()
        assert scope.has_subtypes.filter(negate=False).exists()

        for row in carried.targets_miniature.is_profile.all():
            row.profiles.clear()

        assert reading(hire_into(gang, ("Venators", "Hunter"), "Tuk")) == 3

    def test_a_homebrew_gang_type_of_the_same_name_is_not_it(
        self, budgets, homebrew, ranks, make_profile, make_statline
    ):
        """A same-name gang type in another pack must not receive the standard pack’s
        grants.
        """
        from n26.library.authoring import add_built_in, create_category
        from n26.library.models import GangType, Subtype
        from n26.library.standard_content import (
            GANG_LIST_SECTION,
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        theirs = GangType.objects.create(name="Venators", pack=homebrew)
        their_rank = Subtype.objects.create(name="Leader", pack=homebrew)
        their_entry = make_profile(
            "Their Hunt Leader",
            price=50,
            gang_type=theirs,
            pack=homebrew,
            category=create_category(GANG_LIST_SECTION, "Their Leaders", pack=homebrew),
        )
        make_statline(their_entry)
        add_built_in(their_entry, their_rank)

        STANDARD_CONTENT["founding-budgets"].create()

        assert not theirs.modifiers.filter(
            contributes_to_counter__counter=founding_budget_counter()
        ).exists()

    def test_an_affiliation_the_library_lacks_is_not_created(self, budgets):
        """The budget seed does not create missing affiliation content."""
        from n26.library.models import Affiliation
        from n26.library.standard_content import STANDARD_CONTENT

        assert not Affiliation.objects.filter(name__iexact="Clanless").exists()
        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert (present, wanted) == (wanted, 6)

    def test_and_is_wired_up_the_moment_it_exists(self, budgets):
        from n26.library.models import Affiliation
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        clanless = Affiliation.objects.create(name="Clanless")
        assert STANDARD_CONTENT["founding-budgets"].check() == (6, 7)

        STANDARD_CONTENT["founding-budgets"].create()

        assert STANDARD_CONTENT["founding-budgets"].check() == (7, 7)
        assert (
            clanless.modifiers.filter(
                contributes_to_counter__counter=founding_budget_counter()
            ).count()
            == 1
        )

    def test_and_is_wired_up_the_moment_the_pickable_exists(self, budgets):
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        clanless = create_pickable(
            "Clanless", create_slot_type("Affiliation", "Affiliations")
        )
        assert STANDARD_CONTENT["founding-budgets"].check() == (6, 7)

        STANDARD_CONTENT["founding-budgets"].create()

        assert STANDARD_CONTENT["founding-budgets"].check() == (7, 7)
        assert (
            clanless.modifiers.filter(
                contributes_to_counter__counter=founding_budget_counter()
            ).count()
            == 1
        )

    def test_the_pickable_is_preferred_when_both_exist(
        self, budgets, outcast, player, hire_into
    ):
        """Prefer the Clanless pickable and remove the old Affiliation row’s contribution
        to avoid duplicate grants.
        """
        from n26.library.models import Affiliation
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        affiliation = Affiliation.objects.create(name="Clanless")
        STANDARD_CONTENT["founding-budgets"].create()
        slot_type = create_slot_type("Affiliation", "Affiliations")
        clanless = create_pickable("Clanless", slot_type)

        assert STANDARD_CONTENT["founding-budgets"].check() == (6, 7)

        STANDARD_CONTENT["founding-budgets"].create()

        assert STANDARD_CONTENT["founding-budgets"].check() == (7, 7)
        assert (
            clanless.modifiers.filter(
                contributes_to_counter__counter=founding_budget_counter()
            ).count()
            == 1
        )
        assert not affiliation.modifiers.filter(
            contributes_to_counter__counter=founding_budget_counter()
        ).exists()

        gang = open_founding(
            found_gang("The Unhoused", outcast, owner=player, budget=1000)
        )
        hold_as_affiliation(gang, clanless, slot_type)
        assert reading(hire_into(gang, ("Outcast", "Leader"), "Sura")) == 5

    def test_the_counter_is_drawn_on_nothing(self, budgets):
        from n26.library.standard_content import founding_budget_counter

        assert founding_budget_counter().drawn is False

    def test_a_homebrew_counter_of_the_same_name_is_not_it(
        self, budgets, homebrew, gang, leader
    ):
        """A contribution to a same-name counter in another pack does not grant a founding
        allowance.
        """
        from n26.library.models import Counter
        from n26.library.standard_content import FOUNDING_BUDGET_COUNTER
        from n26.tests.sandbox.actions import (
            ef_contributes_to_counter,
            modifier,
            targets_model,
        )

        theirs = Counter.objects.create(name=FOUNDING_BUDGET_COUNTER, pack=homebrew)
        rule = create_wargear("Lucky charm", price=5, pack=homebrew)
        modifier(
            "Lucky charm raises somebody else's counter",
            targets_model(),
            ef_contributes_to_counter(theirs, 4),
            carried_by=rule,
        )
        assign(rule, miniature=leader)

        assert reading(leader) == 5


def sheet_of(gang):
    """Reload the gang before rendering its owner’s roster."""
    from n26.core.models import Gang
    from n26.core.render import render_gang

    return render_gang(Gang.objects.get(pk=gang.pk), for_owner=True)


def card_for(gang, name):
    return next(card for card in sheet_of(gang).models if card.name == name)


class TestTheRosterReadInOneGo:
    """Use computed roster cards and spending grouped by buyer to keep allowance query
    counts constant as the roster grows.
    """

    def test_a_budgeted_model_carries_its_figure(self, gang, leader):
        card = card_for(gang, "Rasp")

        assert card.founding_budget is True
        assert card.trade_points_left == 5

    def test_a_model_with_no_allowance_carries_none(self, gang, hire_into, leader):
        hire_into(gang, ("Allies", "Bone Scrivener"), "Wren")
        card = card_for(gang, "Wren")

        assert card.founding_budget is False
        assert card.trade_points_left is None

    def test_what_one_has_spent_is_not_charged_to_another(
        self, gang, hire_into, leader, kit, post
    ):
        champion = hire_into(gang, ("Venators", "Hunt Champion"), "Kade")
        buy_at_founding(leader, line_for(browse(post), "Flak plate"))

        assert card_for(gang, "Rasp").trade_points_left == 2
        assert card_for(gang, champion.name).trade_points_left == 4

    def test_the_figure_goes_when_the_action_is_complete(self, gang, leader, player):
        complete_action(gang, FOUNDING_KIND, actor=player)
        card = card_for(gang, "Rasp")

        assert card.founding_budget is False
        assert card.trade_points_left is None

    def test_starting_again_leaves_what_was_spent_on_the_card(
        self, gang, leader, player, post
    ):
        buy_at_founding(leader, line_for(browse(post), "Flak plate"))
        complete_action(gang, FOUNDING_KIND, actor=player)
        start_action(gang, FOUNDING_KIND, actor=player)

        assert card_for(gang, "Rasp").trade_points_left == 2

    def test_spending_past_it_reads_below_nothing(self, gang, hire_into, kit, post):
        """Display the negative remaining balance after Trade Point overspending."""
        hunter = hire_into(gang, ("Venators", "Hunter"), "Sull")
        for _ in range(2):
            buy_at_founding(hunter, line_for(browse(post), "Flak plate"))

        assert card_for(gang, "Sull").trade_points_left == -3

    def test_the_cost_does_not_follow_the_roster(
        self, gang, hire_into, leader, django_assert_num_queries
    ):
        """Rendering more budgeted models must stay within the same total query count."""
        from n26.core.models import Gang
        from n26.core.render import render_gang

        def measure():
            fresh = Gang.objects.get(pk=gang.pk)
            with django_assert_num_queries(self.SHEET):
                render_gang(fresh, for_owner=True)

        measure()
        for name in ("Kade", "Sull", "Nix"):
            hire_into(gang, ("Venators", "Hunt Champion"), name)
        measure()

    #: Total query budget for this owner-rendered roster, held constant as models are
    #: added.
    SHEET = 28

    def test_the_allowances_use_four_reads_without_a_prepared_roster(
        self, gang, hire_into, leader, django_assert_num_queries
    ):
        """With open activities cached, allowance lookup takes four queries independently
        of roster rendering.
        """
        from n26.core.card import build_gang_card, build_modifier_index
        from n26.core.effects import compute
        from n26.core.founding import budgets_by_model
        from n26.core.models import Gang

        fresh = Gang.objects.get(pk=gang.pk)
        card = build_gang_card(fresh)
        index = build_modifier_index(
            [
                node.assignable
                for member in card.members.values()
                for node in member.all_nodes()
            ]
        )
        folds = {pk: compute(member, index) for pk, member in card.members.items()}
        fresh.open_activities()

        with django_assert_num_queries(4):
            budgets_by_model(fresh, folds)

    def test_a_reader_who_is_not_the_owner_pays_for_none_of_it(
        self, gang, hire_into, leader, django_assert_num_queries
    ):
        """Non-owner rendering skips the three allowance queries and displays no balances."""
        from n26.core.models import Gang
        from n26.core.render import render_gang

        fresh = Gang.objects.get(pk=gang.pk)
        with django_assert_num_queries(self.SHEET - 3):
            sheet = render_gang(fresh)

        assert all(not card.founding_budget for card in sheet.models)
        assert all(card.trade_points_left is None for card in sheet.models)

    def test_a_gang_whose_books_grant_none_asks_nothing(
        self, outcast, player, make_profile, make_statline, django_assert_num_queries
    ):
        """Without computed allowance contributions, budget lookup returns immediately
        without queries.
        """
        from n26.core.card import build_gang_card, build_modifier_index
        from n26.core.effects import compute
        from n26.core.founding import budgets_by_model
        from n26.core.models import Gang
        from n26.library.models import GangType

        plain = GangType.objects.create(name="Corpse Grinder Cult")
        profile = make_profile("Cutter", price=45, gang_type=plain)
        make_statline(profile)
        theirs = found_gang("The Rust Sermon", plain, owner=player, budget=1000)
        hire_with_option(theirs, profile, "Sull")

        fresh = Gang.objects.get(pk=theirs.pk)
        card = build_gang_card(fresh)
        index = build_modifier_index(
            [
                node.assignable
                for member in card.members.values()
                for node in member.all_nodes()
            ]
        )
        folds = {pk: compute(member, index) for pk, member in card.members.items()}

        with django_assert_num_queries(0):
            assert budgets_by_model(fresh, folds) == {}


class TestTheFigureOnTheGangPage:
    """The owner’s roster displays remaining model allowances before rating; other readers
    see no allowance.
    """

    def allowances(self, body):
        return [
            (stored["tradePointsLeft"], stored["personalAction"])
            for member in island_props(body, "gang-sheet")["members"]
            if (stored := member["card"]["stored"])["foundingBudget"]
        ]

    def page(self, gang):
        from django.urls import reverse

        return reverse("n26-gang", args=[gang.pk])

    def body(self, client, gang, reader=None):
        client.force_login(reader or gang.owner)
        return client.get(self.page(gang)).content.decode()

    def test_the_owner_reads_the_marked_allowance_as_it_is_spent_and_completed(
        self, client, gang, leader, kit, post, player
    ):
        body = self.body(client, gang)
        assert ">5 TP<span" in body
        assert self.allowances(body) == [(5, "Spend founding TP")]
        figure = body.index(">5 TP<span")
        assert (
            "text-violet-600" in body[body.rindex("<span class=", 0, figure) : figure]
        )

        buy_at_founding(leader, line_for(browse(post), "Flak plate"))

        body = self.body(client, gang)
        assert ">2 TP<span" in body
        assert self.allowances(body) == [(2, "Spend founding TP")]
        assert_reconciled(gang)

        complete_action(gang, FOUNDING_KIND, actor=player)

        assert not self.allowances(self.body(client, gang))
        assert_reconciled(gang)

    def test_a_model_with_no_allowance_shows_nothing(self, client, gang, hire_into):
        """The allied Champion has no profile-specific founding grant."""
        hire_into(gang, ("Allies", "Bone Scrivener"), "Wren")

        assert not self.allowances(self.body(client, gang))

    def test_a_reader_who_does_not_own_it_is_not_shown_it(self, client, gang, leader):
        stranger = User.objects.create_user("a-stranger")

        assert not self.allowances(self.body(client, gang, reader=stranger))


class TestHireTimeTradePoints:
    """First completion separates founding models from later recruits.

    Each later recruit spends their own lifetime allowance. Completing an
    action ends ordinary availability; correction reopens the same balance.
    """

    def test_a_zero_grant_gang_can_finish_founding_before_its_first_tp_recruit(
        self, client, outcast, player, hire_into
    ):
        from django.urls import reverse

        gang = found_gang("The Quiet Ones", outcast, owner=player, budget=1000)
        original = hire_into(gang, ("Outcast", "Hive Scum"), "Wren")
        assert reading(original) == 0
        client.force_login(player)
        tab = reverse("n26-gang-trade-points", args=[gang.pk])
        action = reverse("n26-gang-founding-action", args=[gang.pk])
        start = island_props(client.get(tab).content, "gang-edit")["founding"]
        assert start["act"] == "start"
        assert start["href"].startswith(action)
        assert start["allowances"] == []
        response = client.post(start["href"], {"act": "start"})
        assert response.url == tab
        finish = island_props(client.get(tab).content, "gang-edit")["founding"]
        assert finish["act"] == "finish"
        response = client.post(
            finish["href"], {"act": "finish", "activity": finish["activity"]}
        )
        assert response.url == tab
        gang.refresh_from_db()
        assert gang.founding_completed_at() is not None

        recruit = hire_into(gang, ("Outcast", "Champion"), "Kel")
        edit = client.get(reverse("n26-edit-fighter", args=[recruit.pk]))
        hire_time = fighter_edit_props(edit)["activity"]["hireTime"]
        assert hire_time["title"] == "Hire-time Trade Points"
        assert hire_time["remaining"] == 3
        assert hire_time["act"] == "start"
        assert hire_time["url"] == self.action_url(recruit)
        self.open_personal(recruit)
        assert budget(recruit).remaining == 3
        assert_reconciled(gang)

    @pytest.fixture
    def recruit(self, gang, leader, hire_into):
        complete_action(gang, FOUNDING_KIND)
        return hire_into(gang, ("Venators", "Hunt Champion"), "Kel")

    def open_personal(self, model, *, reopen=False):
        from n26.core.operations import operation

        with operation(model.gang, actor=model.gang.owner) as op:
            return op.start_hire_time_tp(model, reopen=reopen)

    def finish_personal(self, model):
        from n26.core.operations import operation

        with operation(model.gang, actor=model.gang.owner) as op:
            return op.close_activity(
                model.gang.open_activity(Activity.Kind.HIRE_TIME, model)
            )

    def action_url(self, model):
        from django.urls import reverse

        return reverse("n26-fighter-hire-time-action", args=[model.pk])

    def _current(self, client, recruit):
        from django.urls import reverse

        edit = reverse("n26-edit-fighter", args=[recruit.pk])
        return fighter_edit_props(client.get(edit))["activity"]["hireTime"]

    def _send(self, client, state, **overrides):
        return client.post(
            state["url"],
            {
                "request_key": state["requestKey"],
                "act": state["act"],
                "activity": state["activityId"],
                "revision": state["revision"],
                **overrides,
            },
            HTTP_ACCEPT="application/json",
        )

    def test_editor_replays_the_reviewed_personal_activity(
        self, client, gang, recruit, post, player, endpoint_result
    ):
        from uuid import uuid4

        from n26.core.models import LedgerEvent

        client.force_login(player)
        opening = self._current(client, recruit)
        assert opening["remaining"] == 4
        result = endpoint_result(self._send(client, opening))
        assert result["outcome"] == "completed"
        assert result["requestKey"] == opening["requestKey"]
        assert [message["tone"] for message in result["messages"]] == ["success"]
        assert self._send(client, opening).json()["replayed"]
        assert self._send(client, opening, act="finish").status_code == 409
        assert self._send(client, opening, request_key=str(uuid4())).status_code == 409
        active = gang.open_activity(Activity.Kind.HIRE_TIME, recruit)
        before = self._current(client, recruit)
        assert before["act"] == "finish"
        assert before["equipHref"]
        buy(recruit, line_for(browse(post), "Flak plate"), activity=active)
        stale = self._send(client, before)
        assert stale.status_code == 409
        assert stale.json()["code"] == "activity_changed"
        close = self._current(client, recruit)
        assert close["remaining"] == 1
        assert self._send(client, close).json()["outcome"] == "completed"
        reopen = self._current(client, recruit)
        assert reopen["act"] == "reopen"
        assert reopen["remaining"] == 1
        assert self._send(client, reopen).status_code == 200
        assert self._send(client, reopen).json()["replayed"]
        assert self._send(client, close).json()["replayed"]
        assert self._send(client, close, request_key=str(uuid4())).status_code == 409
        current = self._current(client, recruit)
        assert current["activityId"] != before["activityId"]
        assert current["remaining"] == 1
        assert current["act"] == "finish"
        assert (
            LedgerEvent.objects.filter(
                gang=gang,
                request_key__in=[
                    opening["requestKey"],
                    close["requestKey"],
                    reopen["requestKey"],
                ],
            ).count()
            == 3
        )
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_personal_requests_are_bound_to_the_owner_and_recruit(
        self, client, gang, recruit, player, hire_into
    ):
        other = hire_into(gang, ("Venators", "Hunt Champion"), "Vale")
        client.force_login(player)
        opening = self._current(client, recruit)
        second = self._current(client, other)
        assert self._send(client, opening, revision="").status_code == 422
        assert self._send(client, opening, request_key="invalid").status_code == 422
        assert self._send(client, opening, act="remove").status_code == 422
        assert (
            self._send(client, second, revision=opening["revision"]).status_code == 409
        )
        assert self._send(client, opening).status_code == 200
        assert (
            self._send(client, second, request_key=opening["requestKey"]).status_code
            == 409
        )
        client.force_login(User.objects.create_user("different-player"))
        assert self._send(client, opening).status_code == 404
        client.logout()
        assert self._send(client, opening).status_code == 401
        gang.forget_open_activities()
        assert gang.open_activity(Activity.Kind.HIRE_TIME, other) is None

    def test_a_later_recruit_cannot_spend_a_reopened_founding_action(
        self, gang, leader, recruit
    ):
        boundary = gang.founding_completed_at()
        start_action(gang, FOUNDING_KIND)
        assert budget(leader).remaining == 5
        assert budget(recruit) is None
        complete_action(gang, FOUNDING_KIND)
        assert gang.founding_completed_at() == boundary
        self.open_personal(recruit)
        assert budget(recruit).remaining == 4

    def test_two_recruits_can_spend_independently(self, gang, recruit, hire_into, post):
        other = hire_into(gang, ("Venators", "Hunt Champion"), "Vex")
        first = self.open_personal(recruit)
        second = self.open_personal(other)
        assert first.pk != second.pk
        bought = buy(recruit, line_for(browse(post), "Flak plate"), activity=first)
        assert budget(recruit).remaining == 1
        assert budget(other).remaining == 4
        move(bought, other)
        refund(bought)
        assert budget(recruit).remaining == 4
        assert budget(other).remaining == 4
        self.finish_personal(recruit)
        assert budget(recruit) is None
        assert budget(other).remaining == 4
        assert_reconciled(gang)

    def test_activity_reads_hold_only_the_boundary_and_latest_personal_sessions(
        self, gang, recruit, hire_into, django_assert_num_queries
    ):
        from n26.core.models import Gang

        boundary = gang.founding_completed_at()
        for index in range(6):
            start_action(gang, FOUNDING_KIND)
            complete_action(gang, FOUNDING_KIND)
            latest = self.open_personal(recruit, reopen=index > 0)
            self.finish_personal(recruit)
        other = hire_into(gang, ("Venators", "Hunt Champion"), "Vex")
        open_now = self.open_personal(other)
        fresh = Gang.objects.get(pk=gang.pk)

        latest_founding = (
            Activity.objects.filter(gang=gang, kind=FOUNDING_KIND)
            .order_by("-created", "-pk")
            .first()
        )
        with django_assert_num_queries(1):
            assert fresh.founding_completed_at() == boundary
            assert fresh.hire_time_activities() == {
                recruit.pk: latest,
                other.pk: open_now,
            }
            assert fresh.open_activity(Activity.Kind.HIRE_TIME, other) == open_now
            assert fresh.latest_founding_activity() == latest_founding
            assert len(fresh._activity_history) == 4
        assert Activity.objects.filter(gang=gang).count() == 14

    def test_equip_action_opens_the_post_even_when_the_model_has_an_equipment_list(
        self, client, gang, recruit, player, legacy_list, post
    ):
        from django.urls import reverse

        assign(legacy_list, miniature=recruit)
        self.open_personal(recruit)
        client.force_login(player)
        edit = client.get(reverse("n26-edit-fighter", args=[recruit.pk]))
        hire_time = fighter_edit_props(edit)["activity"]["hireTime"]
        assert hire_time["act"] == "finish"
        assert hire_time["equipHref"] == (
            reverse("n26-equip", args=[recruit.pk]) + f"?list={post.pk}"
        )
        response = client.get(hire_time["equipHref"])
        from n26.tests.test_react_helpers import equip_props

        assert equip_props(response)["scope"] == str(post.pk)
        assert "Spend hire-time TP" in response.content.decode()

    def test_completion_requires_explicit_correction_and_keeps_previous_spend(
        self, gang, recruit, post
    ):
        from n26.core.operations import Refusal

        activity = self.open_personal(recruit)
        buy(recruit, line_for(browse(post), "Flak plate"), activity=activity)
        self.finish_personal(recruit)
        assert budget(recruit) is None
        with pytest.raises(Refusal, match="correction"):
            self.open_personal(recruit)
        corrected = self.open_personal(recruit, reopen=True)
        assert corrected.pk != activity.pk
        assert budget(recruit).spent == 3
        assert budget(recruit).remaining == 1
        assert_reconciled(gang)

    def test_historical_founding_purchases_count_towards_a_recruits_personal_balance(
        self, gang, recruit, post
    ):
        from n26.core.operations import operation

        start_action(gang, FOUNDING_KIND)
        line = line_for(browse(post), "Flak plate")
        # Reproduce a historical purchase charged to founding before personal actions
        # were available.
        with operation(gang, actor=gang.owner) as op:
            op.assign(
                line.thing,
                miniature=recruit,
                paid=line.credits,
                trade_points=line.trade_points,
                activity=gang.open_activity(FOUNDING_KIND),
                spent_by=recruit,
            )
        complete_action(gang, FOUNDING_KIND)
        self.open_personal(recruit)
        assert budget(recruit).remaining == 1
        assert_reconciled(gang)

    def test_departure_completes_the_open_personal_action(self, gang, recruit):
        from n26.core.operations import operation

        activity = self.open_personal(recruit)
        with operation(gang, actor=gang.owner) as op:
            op.remove(recruit.membership)
        activity.refresh_from_db()
        assert not activity.is_open
        assert_reconciled(gang)

    def test_cloning_a_model_does_not_grant_another_allowance(
        self, gang, leader, recruit
    ):
        from n26.core.operations import Refusal, operation

        with operation(gang, actor=gang.owner) as op:
            cloned = op.clone_miniature(recruit)
        assert budget(cloned) is None
        with pytest.raises(Refusal, match="no available"):
            self.open_personal(cloned)
        start_action(gang, FOUNDING_KIND)
        with operation(gang, actor=gang.owner) as op:
            founder_copy = op.clone_miniature(leader)
        assert budget(founder_copy) is None
        assert_reconciled(gang)

    def test_the_owner_gets_an_action_on_edit_and_a_roster_link(
        self, client, gang, recruit, player
    ):
        from django.urls import reverse

        client.force_login(player)
        edit = reverse("n26-edit-fighter", args=[recruit.pk])
        start = fighter_edit_props(client.get(edit))["activity"]["hireTime"]
        assert start["url"] == self.action_url(recruit)
        assert start["act"] == "start"
        assert start["label"] == "Spend hire-time TP"
        roster_page = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Spend hire-time TP" in roster_page
        answer = client.post(start["url"], {"act": start["act"]})
        assert answer.status_code == 302
        active = gang.open_activity(Activity.Kind.HIRE_TIME, recruit)
        assert active is not None
        finish = fighter_edit_props(client.get(edit))["activity"]["hireTime"]
        assert finish["label"] == "Complete action"
        assert finish["act"] == "finish"
        assert finish["activityId"] == str(active.pk)
        client.post(
            finish["url"], {"act": finish["act"], "activity": finish["activityId"]}
        )
        gang.forget_open_activities()
        assert budget(recruit) is None
        reopen = fighter_edit_props(client.get(edit))["activity"]["hireTime"]
        assert reopen["label"] == "Reopen for correction"
        assert reopen["act"] == "reopen"
        assert reopen["activityId"] == str(active.pk)

    def test_a_stale_completion_cannot_close_a_reopened_action(
        self, client, gang, recruit, player
    ):
        client.force_login(player)
        first = self.open_personal(recruit)
        self.finish_personal(recruit)
        current = self.open_personal(recruit, reopen=True)
        client.post(
            self.action_url(recruit), {"act": "finish", "activity": str(first.pk)}
        )
        assert gang.open_activity(Activity.Kind.HIRE_TIME, recruit).pk == current.pk

    def test_a_stale_purchase_cannot_spend_a_completed_action(
        self, client, gang, recruit, player, post
    ):
        from django.urls import reverse

        from n26.core.owned import thing_key

        client.force_login(player)
        activity = self.open_personal(recruit)
        self.finish_personal(recruit)
        line = line_for(browse(post), "Flak plate")
        at = reverse("n26-equip", args=[recruit.pk]) + f"?list={post.pk}"
        before = gang.rating
        answer = client.post(
            at, {"thing": thing_key(line.thing), "personal_activity": str(activity.pk)}
        )
        assert answer.status_code == 302
        from django.contrib.messages import get_messages

        assert any(
            "spending action has changed" in str(message)
            for message in get_messages(answer.wsgi_request)
        )
        gang.refresh_from_db()
        assert gang.rating == before
        assert not recruit.assignments.filter(wargear=line.thing).exists()
        assert_reconciled(gang)

    def test_another_player_cannot_open_it(self, client, recruit):
        stranger = User.objects.create_user("stranger")
        client.force_login(stranger)
        assert (
            client.post(self.action_url(recruit), {"act": "start"}).status_code == 404
        )
        assert not Activity.objects.filter(miniature=recruit).exists()

    def test_personal_purchases_leave_an_open_gang_visit_alone(
        self, client, gang, recruit, player, post
    ):
        from django.urls import reverse

        from n26.core.owned import thing_key

        client.force_login(player)
        activity = self.open_personal(recruit)
        visit_trading_post(gang, brought=5)
        line = line_for(browse(post), "Flak plate")
        at = reverse("n26-equip", args=[recruit.pk]) + f"?list={post.pk}"
        answer = client.post(
            at, {"thing": thing_key(line.thing), "personal_activity": str(activity.pk)}
        )
        assert answer.status_code == 302
        gang.refresh_from_db()
        assert budget(recruit).remaining == 1
        assert gang.trade_points_left == 5
        assert_reconciled(gang)

    def test_low_level_purchases_cannot_charge_another_models_action(
        self, gang, recruit, hire_into, post
    ):
        from n26.core.operations import Refusal

        activity = self.open_personal(recruit)
        other = hire_into(gang, ("Venators", "Hunt Champion"), "Vex")
        with pytest.raises(Refusal, match="spending action has changed"):
            buy(other, line_for(browse(post), "Flak plate"), activity=activity)
        assert budget(recruit).remaining == 4
        assert_reconciled(gang)

    def test_low_level_purchases_cannot_charge_founding_for_a_later_recruit(
        self, gang, recruit, post
    ):
        from n26.core.operations import Refusal

        activity = start_action(gang, FOUNDING_KIND)
        with pytest.raises(Refusal, match="spending action has changed"):
            buy(recruit, line_for(browse(post), "Flak plate"), activity=activity)
        assert_reconciled(gang)

    def test_low_level_purchases_cannot_charge_a_completed_founding_action(
        self, gang, leader, post
    ):
        from n26.core.operations import Refusal

        activity = gang.open_activity(FOUNDING_KIND)
        complete_action(gang, FOUNDING_KIND)
        with pytest.raises(Refusal, match="spending action has changed"):
            buy(leader, line_for(browse(post), "Flak plate"), activity=activity)
        assert_reconciled(gang)

    def test_founding_offers_start_once_and_explicit_correction_after_completion(
        self, client, venators, player, hire_into
    ):
        from bs4 import BeautifulSoup
        from django.urls import reverse

        gang = found_gang("Fresh hunters", venators, owner=player, budget=1000)
        hire_into(gang, ("Venators", "Hunt Champion"), "Kel")
        client.force_login(player)
        at = reverse("n26-gang", args=[gang.pk])
        action = reverse("n26-gang-founding-action", args=[gang.pk])
        page = BeautifulSoup(client.get(at).content, "html.parser")
        assert page.select_one('input[name="act"][value="start"]') is not None
        client.post(action, {"act": "start"})
        active = gang.open_activity(FOUNDING_KIND)
        client.post(action, {"act": "finish", "activity": str(active.pk)})
        page = BeautifulSoup(client.get(at).content, "html.parser")
        assert page.select_one('input[name="act"][value="start"]') is None
        assert page.select_one('input[name="act"][value="reopen"]') is None
        trade_points = reverse("n26-gang-trade-points", args=[gang.pk])
        panel = island_props(client.get(trade_points).content, "gang-edit")["founding"]
        assert panel["act"] == "reopen"
        client.post(action, {"act": "start"})
        gang.refresh_from_db()
        assert gang.open_activity(FOUNDING_KIND) is None
        answer = client.post(
            panel["href"], {"act": "reopen", "activity": panel["activity"]}
        )
        assert answer.url == trade_points
        gang.refresh_from_db()
        assert gang.open_activity(FOUNDING_KIND) is not None
        assert (
            island_props(client.get(trade_points).content, "gang-edit")["founding"][
                "act"
            ]
            == "finish"
        )

    def test_a_stale_founding_reopen_cannot_start_another_correction(
        self, client, gang, recruit, player
    ):
        from django.urls import reverse

        client.force_login(player)
        tab = reverse("n26-gang-trade-points", args=[gang.pk])
        panel = island_props(client.get(tab).content, "gang-edit")["founding"]
        assert panel["act"] == "reopen"
        previous = panel["activity"]
        payload = {"act": "reopen", "activity": previous}
        client.post(panel["href"], payload)
        gang.refresh_from_db()
        current = gang.open_activity(FOUNDING_KIND)
        client.post(panel["href"], {"act": "finish", "activity": str(current.pk)})
        before = Activity.objects.filter(gang=gang).count()

        answer = client.post(panel["href"], payload, follow=True)

        gang.refresh_from_db()
        assert gang.open_activity(FOUNDING_KIND) is None
        assert Activity.objects.filter(gang=gang).count() == before
        assert "Reload the page before reopening it." in answer.content.decode()
        client.post(panel["href"], {"act": "reopen"})
        gang.refresh_from_db()
        assert gang.open_activity(FOUNDING_KIND) is None
        fresh = island_props(client.get(tab).content, "gang-edit")["founding"]
        assert fresh["activity"] == str(current.pk)
        client.post(fresh["href"], {"act": "reopen", "activity": fresh["activity"]})
        gang.refresh_from_db()
        assert gang.open_activity(FOUNDING_KIND) is not None

    def test_an_open_action_can_finish_after_its_authored_grant_is_removed(
        self, client, gang, recruit, player
    ):
        from django.urls import reverse

        from n26.library.models import Modifier
        from n26.library.standard_content import founding_budget_counter

        activity = self.open_personal(recruit)
        Modifier.objects.filter(
            contributes_to_counter__counter=founding_budget_counter()
        ).delete()
        assert reading(recruit) == 0
        client.force_login(player)
        edit = reverse("n26-edit-fighter", args=[recruit.pk])
        response = client.get(edit)
        finish = fighter_edit_props(response)["activity"]["hireTime"]
        assert finish["activityId"] == str(activity.pk)
        assert finish["act"] == "finish"
        assert finish["label"] == "Complete action"
        answer = client.post(
            finish["url"], {"act": finish["act"], "activity": finish["activityId"]}
        )
        assert answer.url == edit + "#actions"
        gang.refresh_from_db()
        assert gang.open_activity(Activity.Kind.HIRE_TIME, recruit) is None
        assert fighter_edit_props(client.get(edit))["activity"]["hireTime"] is None
        client.post(
            self.action_url(recruit), {"act": "reopen", "activity": str(activity.pk)}
        )
        gang.refresh_from_db()
        assert gang.open_activity(Activity.Kind.HIRE_TIME, recruit) is None
        assert_reconciled(gang)

    def test_founding_return_targets_are_validated(self, client, gang, player):
        from django.urls import reverse

        client.force_login(player)
        action = reverse("n26-gang-founding-action", args=[gang.pk])
        answer = client.post(
            action, {"act": "reopen", "return_url": "https://example.com/"}
        )
        assert answer.url == reverse("n26-gang", args=[gang.pk])

    def test_the_history_names_whose_spending_action_was_opened_and_completed(
        self, gang, recruit
    ):
        from n26.core.history import build

        self.open_personal(recruit)
        self.finish_personal(recruit)
        acts = [
            act
            for act in build(gang)
            if "Spend hire-time TP" in "".join(span.text for span in act.spans)
        ]
        assert len(acts) == 2
        assert all(
            act.category == "model" and act.miniature_pk == str(recruit.pk)
            for act in acts
        )
        assert all(
            "for Kel" in "".join(span.text for span in act.spans) for act in acts
        )

    def test_personal_actions_add_no_query_per_recruit(self, gang, recruit, hire_into):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.models import Gang
        from n26.core.render import render_gang

        def measure():
            with CaptureQueriesContext(connection) as captured:
                sheet = render_gang(Gang.objects.get(pk=gang.pk), for_owner=True)
            assert any(model.hire_time_state for model in sheet.models)
            return len(captured)

        self.open_personal(recruit)
        few = measure()
        for name in ("Vex", "Nix", "Sura"):
            self.open_personal(hire_into(gang, ("Venators", "Hunt Champion"), name))
        assert measure() == few

    def test_reviewing_the_allowance_adds_no_query_per_correction(
        self, client, gang, recruit, player
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(player)
        self.open_personal(recruit)
        self._current(client, recruit)

        def measure():
            with CaptureQueriesContext(connection) as captured:
                card = self._current(client, recruit)
            assert card["act"] == "finish" and card["remaining"] == 4
            return len(captured)

        first = measure()
        for _ in range(3):
            self.finish_personal(recruit)
            self.open_personal(recruit, reopen=True)
        assert measure() == first

    def test_the_founding_control_adds_no_query_per_recruit(
        self, client, player, gang, recruit, hire_into
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        from django.urls import reverse

        client.force_login(player)
        at = reverse("n26-gang-trade-points", args=[gang.pk])
        client.get(at)

        def measure():
            with CaptureQueriesContext(connection) as captured:
                response = client.get(at)
            assert response.status_code == 200
            assert (
                island_props(response.content, "gang-edit")["founding"]["act"]
                == "reopen"
            )
            return len(captured)

        few = measure()
        for name in ("Vex", "Nix", "Sura"):
            hire_into(gang, ("Venators", "Hunt Champion"), name)
        assert measure() == few

    def test_purchase_rechecks_a_reduced_grant_under_the_lock(
        self, client, gang, recruit, player, post, monkeypatch
    ):
        from django.urls import reverse

        from n26.core.owned import thing_key

        extra = assign(grant_on_hidden("Extra hire allowance", 2), miniature=recruit)
        activity = self.open_personal(recruit)
        assert budget(recruit).remaining == 6
        item = create_wargear("Rare armour", price=40, trade_point_price=5)
        client.force_login(player)
        at = reverse("n26-equip", args=[recruit.pk]) + f"?list={post.pk}"
        change_before_lock(monkeypatch, lambda op: op.remove(extra))
        payload = {"thing": thing_key(item), "personal_activity": str(activity.pk)}

        response = client.post(at, payload)

        assert response.status_code == 200
        assert "Not enough trade points" in response.content.decode()
        assert "Kel has 4." in response.content.decode()
        assert not recruit.assignments.filter(wargear=item).exists()
        assert budget(recruit).remaining == 4

        from n26.core.confirm import CONFIRM_FIELD

        response = client.post(at, {**payload, CONFIRM_FIELD: "tp-overspend"})
        assert response.status_code == 302
        assert budget(recruit).remaining == -1
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_purchase_refuses_a_removed_grant_under_the_lock(
        self, client, gang, leader, hire_into, player, post, monkeypatch
    ):
        from django.contrib.messages import get_messages
        from django.urls import reverse

        from n26.core.owned import thing_key

        complete_action(gang, FOUNDING_KIND)
        recruit = hire_into(gang, ("Allies", "Bone Scrivener"), "Kel")
        extra = assign(grant_on_hidden("Only hire allowance", 2), miniature=recruit)
        activity = self.open_personal(recruit)
        line = line_for(browse(post), "Mesh armour")
        client.force_login(player)
        at = reverse("n26-equip", args=[recruit.pk]) + f"?list={post.pk}"
        change_before_lock(monkeypatch, lambda op: op.remove(extra))

        response = client.post(
            at, {"thing": thing_key(line.thing), "personal_activity": str(activity.pk)}
        )

        assert response.status_code == 302
        assert any(
            "spending action has changed" in str(message)
            for message in get_messages(response.wsgi_request)
        )
        assert not recruit.assignments.filter(wargear=line.thing).exists()
        assert budget(recruit) is None
        self.finish_personal(recruit)
        gang.refresh_from_db()
        assert gang.open_activity(Activity.Kind.HIRE_TIME, recruit) is None
        assert_reconciled(gang)

    @pytest.mark.parametrize("loss", ["grant", "model"])
    def test_founding_reopen_rechecks_original_model_eligibility(
        self, client, outcast, player, hire_into, monkeypatch, loss
    ):
        from django.urls import reverse

        gang = open_founding(
            found_gang("Original crew", outcast, owner=player, budget=1000)
        )
        original = hire_into(gang, ("Outcast", "Hive Scum"), "Wren")
        extra = assign(grant_on_hidden("Founding allowance", 3), miniature=original)
        complete_action(gang, FOUNDING_KIND)
        client.force_login(player)
        tab = reverse("n26-gang-trade-points", args=[gang.pk])
        panel = island_props(client.get(tab).content, "gang-edit")["founding"]
        assert panel["act"] == "reopen"
        previous = panel["activity"]
        change_before_lock(
            monkeypatch,
            lambda op: op.remove(extra if loss == "grant" else original.membership),
        )

        response = client.post(
            panel["href"], {"act": "reopen", "activity": previous}, follow=True
        )

        gang.refresh_from_db()
        assert gang.open_activity(FOUNDING_KIND) is None
        assert "Reload the page before reopening it." in response.content.decode()
        assert_reconciled(gang)

    @pytest.mark.parametrize("later", [False, True])
    def test_an_unusual_outcast_champions_option_grants_personal_tp(
        self, hire_into, library, player, outcast, later
    ):
        from n26.library.authoring import create_hidden, offer_option
        from n26.library.standard_content import STANDARD_CONTENT

        gang = open_founding(
            found_gang("Outcast crew", outcast, owner=player, budget=1000)
        )
        ordinary = hire_into(gang, ("Outcast", "Champion"), "Ordinary")
        assert reading(ordinary) == 3
        hidden = create_hidden("Outcast champions")
        profile = library[("Allies", "Bone Scrivener")]
        allied_option = offer_option(profile, "As allied Champion")
        option = offer_option(profile, "As Outcast Champion", thing=hidden)

        STANDARD_CONTENT["founding-budgets"].create()
        STANDARD_CONTENT["founding-budgets"].create()
        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert present == wanted
        if later:
            complete_action(gang, FOUNDING_KIND)
        unusual = hire_with_option(gang, profile, "Unusual", option=option.default_set)
        assert reading(unusual) == 3
        if later:
            self.open_personal(unusual)
        assert budget(unusual).remaining == 3
        assert budget(unusual).activity.kind == (
            Activity.Kind.HIRE_TIME if later else FOUNDING_KIND
        )
        # The same allied profile without the Outcast option receives no grant.
        ordinary_ally = hire_with_option(
            gang, profile, "Ally", option=allied_option.default_set
        )
        assert reading(ordinary_ally) == 0
        assert_reconciled(gang)

    def test_standard_setup_preserves_authored_bearer_grants(self, recruit):
        from n26.library.standard_content import STANDARD_CONTENT

        assign(grant_on_hidden("Custom hire allowance", 2), miniature=recruit)
        assert reading(recruit) == 6
        STANDARD_CONTENT["founding-budgets"].create()
        assert reading(recruit) == 6

    @pytest.mark.parametrize("item_name", ["Mesh armour", "Flak plate"])
    def test_purchase_rechecks_a_restored_grant_before_charging_a_visit(
        self, client, gang, leader, hire_into, player, post, monkeypatch, item_name
    ):
        from django.urls import reverse

        from n26.core.owned import thing_key
        from n26.tests.sandbox.actions import remove

        complete_action(gang, FOUNDING_KIND)
        recruit = hire_into(gang, ("Allies", "Bone Scrivener"), "Kel")
        hidden = grant_on_hidden("Restored hire allowance", 2)
        extra = assign(hidden, miniature=recruit)
        activity = self.open_personal(recruit)
        remove(extra)
        assert budget(recruit) is None
        visit_trading_post(gang, brought=5)
        client.force_login(player)
        line = line_for(browse(post), item_name)
        at = reverse("n26-equip", args=[recruit.pk]) + f"?list={post.pk}"
        change_before_lock(monkeypatch, lambda op: op.assign(hidden, miniature=recruit))
        payload = {"thing": thing_key(line.thing), "personal_activity": ""}

        response = client.post(at, payload)

        if item_name == "Flak plate":
            assert response.status_code == 200
            assert "Kel has 2." in response.content.decode()
            assert not recruit.assignments.filter(wargear=line.thing).exists()
            from n26.tests.test_react_helpers import island_props

            page = island_props(response, "confirm-action")
            confirmed = dict(page["hidden"])
            assert confirmed["personal_activity"] == str(activity.pk)
            response = client.post(page["action"], confirmed)
        assert response.status_code == 302
        gang.refresh_from_db()
        assert budget(recruit).remaining == 2 - line.trade_points
        assert gang.trade_points_left == 5
        assert_reconciled(gang)

    @pytest.mark.parametrize("when", ["before_request", "before_lock"])
    def test_rating_confirmation_does_not_accept_a_later_tp_overspend(
        self, client, gang, recruit, player, post, monkeypatch, when
    ):
        from django.urls import reverse

        from n26.core.confirm import CONFIRM_FIELD
        from n26.core.listing import price_field
        from n26.core.owned import thing_key
        from n26.tests.test_react_helpers import island_props

        extra = assign(grant_on_hidden("Extra hire allowance", 2), miniature=recruit)
        activity = self.open_personal(recruit)
        item = create_wargear("Rare armour", price=40, trade_point_price=5)
        client.force_login(player)
        at = reverse("n26-equip", args=[recruit.pk]) + f"?list={post.pk}"
        payload = {
            "thing": thing_key(item),
            "personal_activity": str(activity.pk),
            price_field(thing_key(item)): "20",
        }
        rating = client.post(at, payload)
        assert "Choose the rating" in rating.content.decode()

        def fields(response):
            return dict(island_props(response, "confirm-action")["hidden"])

        rating_fields = {**fields(rating), "rate": "paid"}
        if when == "before_request":
            from n26.tests.sandbox.actions import remove

            remove(extra)
        else:
            change_before_lock(monkeypatch, lambda op: op.remove(extra))
        overspend = client.post(at, rating_fields)

        assert overspend.status_code == 200
        assert "Not enough trade points" in overspend.content.decode()
        assert "Kel has 4." in overspend.content.decode()
        assert not recruit.assignments.filter(wargear=item).exists()
        overspend_fields = fields(overspend)
        assert overspend_fields[CONFIRM_FIELD] != rating_fields[CONFIRM_FIELD]
        assert overspend_fields["rate"] == "paid"
        completed = client.post(at, overspend_fields)
        assert completed.status_code == 302
        assert budget(recruit).remaining == -1
        from n26.core.models import LedgerEntry

        entry = LedgerEntry.objects.get(assignment__wargear=item)
        assert (entry.paid, entry.rating_contribution) == (20, 20)
        gang.refresh_from_db()
        assert_reconciled(gang)

    @pytest.mark.parametrize(
        "shape", ["profile", "shared", "broadcast", "subtype", "mixed"]
    )
    def test_standard_setup_preserves_incorrect_or_conflicting_champion_grants(
        self, gang, recruit, hire_into, library, shape
    ):
        from n26.library.authoring import (
            attach_modifiers_to,
            create_hidden,
            ef_contributes_to_counter,
            has_subtypes,
            is_profile,
            modifier,
            targets_every_model,
            targets_model,
        )
        from n26.library.models import Subtype
        from n26.library.standard_content import (
            STANDARD_CONTENT,
            founding_budget_counter,
        )

        profile = library[("Allies", "Bone Scrivener")]
        hidden = create_hidden("Outcast champions")
        conditions = [is_profile(profile)]
        if shape == "subtype":
            conditions.append(has_subtypes(Subtype.objects.get(name="Champion")))
        scope = (
            targets_every_model(*conditions)
            if shape == "broadcast"
            else targets_model(*conditions)
        )
        restricted = modifier(
            "Outcast champions may spend 3 Trade Points at hire",
            scope,
            ef_contributes_to_counter(founding_budget_counter(), 3),
            attach_to=hidden,
        )
        if shape == "shared":
            attach_modifiers_to(create_hidden("Other allowance carrier"), [restricted])
        if shape == "mixed":
            modifier(
                "Another champion allowance",
                targets_model(),
                ef_contributes_to_counter(founding_budget_counter(), 3),
                attach_to=hidden,
            )
        ally = hire_into(gang, ("Allies", "Bone Scrivener"), "Ally")
        assign(hidden, miniature=recruit)
        assign(hidden, miniature=ally)
        before = (reading(recruit), reading(ally))
        modifier_ids = set(hidden.modifiers.values_list("pk", flat=True))
        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert present < wanted

        STANDARD_CONTENT["founding-budgets"].create()
        STANDARD_CONTENT["founding-budgets"].create()

        assert (reading(recruit), reading(ally)) == before
        assert set(hidden.modifiers.values_list("pk", flat=True)) == modifier_ids
        restricted.refresh_from_db()
        assert restricted.targets_miniature_id == scope.pk
        assert restricted.targets_miniature.is_profile.exists()
        present, wanted = STANDARD_CONTENT["founding-budgets"].check()
        assert present < wanted
        assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
def test_simultaneous_personal_commands_open_and_close_one_activity(client, player):
    """Each thread needs its own connection and committed copies of the catalogue."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4

    from django.db import close_old_connections, connections
    from django.test import Client
    from django.urls import reverse

    from n26.core.models import LedgerEvent

    _seed_budget_catalogue()
    venators = GangType.objects.get(name="Venators")
    gang = open_founding(found_gang("Night Hunt", venators, owner=player, budget=1000))
    hire_with_option(gang, Profile.objects.get(name="Venators Hunt Leader"), "Rasp")
    complete_action(gang, FOUNDING_KIND)
    recruit = hire_with_option(
        gang, Profile.objects.get(name="Venators Hunt Champion"), "Vale"
    )
    client.force_login(player)
    edit = reverse("n26-edit-fighter", args=[recruit.pk])

    def race(act, same_key):
        card = fighter_edit_props(client.get(edit))["activity"]["hireTime"]
        assert card["act"] == act
        gate = Barrier(2, timeout=30)

        def send(key):
            close_old_connections()
            try:
                browser = Client()
                browser.cookies.update(client.cookies)
                gate.wait()
                response = browser.post(
                    card["url"],
                    {
                        "request_key": key,
                        "act": act,
                        "activity": card["activityId"],
                        "revision": card["revision"],
                    },
                    HTTP_ACCEPT="application/json",
                )
                return response.status_code, response.json().get("replayed", False)
            finally:
                connections.close_all()

        keys = [card["requestKey"], card["requestKey"] if same_key else str(uuid4())]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(send, keys))
        assert LedgerEvent.objects.filter(gang=gang, request_key__in=keys).count() == 1
        return results

    assert race("start", True) == [(200, False), (200, True)]
    assert race("finish", False) == [(200, False), (409, False)]
    assert not Activity.objects.get(gang=gang, miniature=recruit).is_open
    gang.refresh_from_db()
    assert_reconciled(gang)
