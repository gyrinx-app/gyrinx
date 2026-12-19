"""Campaign asset-table rolls, table availability and territory setup. Pool rolls create
unclaimed assets; starting rolls assign assets to a member gang or allocate existing
pool assets when configured. Campaign-held tables supply pool options; gang-held tables
supply starting options.

Cover die validation, gaps, table opening and closure, campaign-owned tables, idempotent
batches, duplicate avoidance, manual previews, permissions and query growth. Roll pages
use the asset type’s labels.
"""

import json
import random
import re

import pytest
from bs4 import BeautifulSoup
from django.apps import apps
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core.campaigns import tables_held_by, tables_in_play
from n26.core.history import campaign_history
from n26.core.models import (
    CampaignAsset,
    CampaignEvent,
    LedgerEvent,
    TableCommandReceipt,
)
from n26.core.operations import ROLL_ENTERED, Refusal
from n26.core.reconcile import assert_reconciled
from n26.core.render import render_campaign, render_gang
from n26.core.views.campaigns import _holding_assets
from n26.flags import BUILT_IN_PROPAGATION
from n26.library.authoring import (
    add_asset_table_entry,
    create_asset,
    create_asset_table,
    create_campaign_type,
    create_pack,
)
from n26.library.core_campaign import CAMPAIGN_TYPE, seed_core_campaign
from n26.library.models import AssetTable, AssetTableEntry, CampaignType
from n26.library.territory_table import TABLE, seed_territory_table
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import (
    add_built_in,
    close_table,
    create_campaign_table,
    create_gang_type,
    create_pickable,
    create_picklist,
    create_slot,
    create_slot_type,
    ef_adds,
    found_campaign,
    found_gang,
    join_campaign,
    modifier,
    open_table,
    roll_asset,
    targets_gang_alone,
)
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


def sentences(acts):
    return ["".join(span.text for span in act.spans) for act in acts]


def _roll_props(body):
    """Read props for the starting dialog’s campaign-roll island."""
    document = BeautifulSoup(body, "html.parser")
    host = document.select_one('[data-react-name="campaign-roll"]')
    return json.loads(document.find(id=host["data-react-props"]).string)["prompt"]


def _pool_key(client, campaign, territory):
    """Submit the UUID issued by the pool form, including for plain HTML tests."""
    page = client.get(
        reverse("n26-campaign", args=[campaign.pk]), {"roll": str(territory.pk)}
    )
    return _roll_props(page.content.decode())["requestKey"]


@pytest.fixture
def arbitrator(db):
    return User.objects.create_user("arbitrator")


@pytest.fixture
def propagating(db):
    return FeatureFlag.objects.create(
        slug=BUILT_IN_PROPAGATION,
        name="Built-in propagation",
        availability=Availability.EVERYONE,
    )


@pytest.fixture
def core(default_pack):
    """Seed the Territory campaign with its complete D66 table of eighteen territories."""
    seed_territory_table(apps)
    return CampaignType.objects.get(name=CAMPAIGN_TYPE)


@pytest.fixture
def territory(core):
    return core.asset_types.get(label_singular="Territory")


@pytest.fixture
def selection_table(core):
    return AssetTable.objects.get(name=TABLE)


@pytest.fixture
@library_setup
def supertype(default_pack):
    """A hidden Gang supertype slot with Goliath and Escher choices."""
    slot_type = create_slot_type(
        "Gang supertype", plural_name="Gang supertypes", allows_repeats=False
    )
    houses = {name: create_pickable(name, slot_type) for name in ("Goliath", "Escher")}
    picklist = create_picklist(
        "Gang supertypes", slot_type, members=list(houses.values())
    )
    slot = create_slot(
        "Gang supertype", slot_type, picklist, assigned_to="gang", hidden=True
    )
    return slot, houses


@pytest.fixture
@library_setup
def journal(territory, supertype, default_pack):
    """Six Goliath territories on a D6 table in a separate pack. The Goliath choice grants
    access; opening the table also adds its assets to the campaign’s catalogue.
    """
    _, houses = supertype
    pack = create_pack("House of Chains", slug="house-of-chains")
    # Keep the table in its own pack without given_by; the House choice grants it.
    table = AssetTable.objects.create(
        name="Goliath Territories", asset_type=territory, dice="d6", pack=pack
    )
    names = [
        "Amneo-vats",
        "Slag Furnace",
        "Meat Locker",
        "Iron Forge",
        "Pit Fights",
        "Chem Pit",
    ]
    for roll, name in enumerate(names, start=1):
        asset = create_asset(name, territory, pack=pack)
        add_asset_table_entry(table, asset, roll_low=roll)
    modifier(
        "Goliath: the House table",
        targets_gang_alone(),
        ef_adds(table),
        carried_by=houses["Goliath"],
    )
    return table


@pytest.fixture
@library_setup
def goliath(supertype):
    slot, houses = supertype
    gang_type = create_gang_type("Goliath")
    add_built_in(gang_type, slot, default_pickable=houses["Goliath"])
    return gang_type


@pytest.fixture
@library_setup
def escher(supertype):
    slot, houses = supertype
    gang_type = create_gang_type("Escher")
    add_built_in(gang_type, slot, default_pickable=houses["Escher"])
    return gang_type


@pytest.fixture
def page_catalogue(default_pack):
    """Use one territory with full D66 coverage for route and form tests that do not
    inspect the seeded table.
    """
    seed_core_campaign(apps)
    core = CampaignType.objects.get(name=CAMPAIGN_TYPE)
    territory = core.asset_types.get(label_singular="Territory")
    table = create_asset_table(TABLE, territory, dice="d66")
    add_asset_table_entry(
        table, create_asset("Old Ruins", territory), roll_low=11, roll_high=66
    )
    return core, territory, table


@pytest.fixture
def page_campaign(page_catalogue, arbitrator):
    core, _, _ = page_catalogue
    return found_campaign("Dust Falls", core, owner=arbitrator)


@pytest.fixture
def page_member(page_campaign, goliath, owner):
    gang = found_gang("Slag Kings", goliath, owner=owner, budget=1000)
    join_campaign(gang, page_campaign)
    return gang


@pytest.fixture
def campaign(core, arbitrator):
    return found_campaign("Dust Falls", core, owner=arbitrator)


@pytest.fixture
def slag_kings(campaign, goliath, owner):
    gang = found_gang("Slag Kings", goliath, owner=owner, budget=1000)
    join_campaign(gang, campaign)
    return gang


@pytest.fixture
def wild_cats(campaign, escher):
    gang = found_gang(
        "Wild Cats", escher, owner=User.objects.create_user("cats"), budget=1000
    )
    join_campaign(gang, campaign)
    return gang


def rolled_events(campaign):
    return list(campaign.events.filter(kind=CampaignEvent.Kind.ASSET_ROLLED))


class TestThePoolRoll:
    """A pool roll creates one unclaimed campaign asset and one roll-history entry."""

    def test_a_roll_adds_one_unheld_copy_and_one_line(
        self, campaign, selection_table, arbitrator
    ):
        roll = roll_asset(campaign, selection_table, rng=random.Random(7))

        (kept,) = CampaignAsset.objects.filter(campaign=campaign)
        assert kept == roll.campaign_asset
        assert kept.holder is None
        assert kept.asset.name == selection_table.landing(roll.roll).asset.name
        assert roll.dice.label == "D66"
        (event,) = rolled_events(campaign)
        assert event.note == (
            f"Rolled {roll.roll} from the Territory Selection Table: {kept.asset.name}."
        )
        assert not campaign.events.filter(kind=CampaignEvent.Kind.ASSET_ADDED).exists()
        assert sentences(campaign_history(campaign))[-1] == (
            f"rolled {roll.roll} from the Territory Selection Table: {kept.asset.name}"
        )
        assert campaign_history(campaign)[-1].actor == "arbitrator"

    def test_an_entered_roll_lands_where_the_book_says_and_is_marked(
        self, campaign, selection_table
    ):
        roll = roll_asset(campaign, selection_table, rolled=34)

        assert roll.roll == 34
        assert roll.campaign_asset.asset.name == "Corpse Farm"
        (event,) = rolled_events(campaign)
        assert ROLL_ENTERED == "Manual roll."
        assert event.note == (
            f"Rolled 34 from the Territory Selection Table: Corpse Farm. {ROLL_ENTERED}"
        )
        assert sentences(campaign_history(campaign))[-1] == (
            "rolled 34 from the Territory Selection Table: Corpse Farm (manual roll)"
        )

    def test_a_stop_inside_a_name_does_not_cut_the_log_line(
        self, campaign, territory, goliath, owner
    ):
        """Remove the manual-roll marker without splitting full stops inside table or gang
        names.
        """
        # Create the table before joining so the gang receives it on acquisition.
        table = create_campaign_table(campaign, territory, "No. 2 Turf", dice="d3")
        ruins = _holding_assets(campaign).get(name="Old Ruins")
        add_asset_table_entry(table, ruins, roll_low=1, roll_high=3)
        doc = found_gang("Dr. Skabb's Crew", goliath, owner=owner, budget=1000)
        join_campaign(doc, campaign)

        roll_asset(campaign, table, gang=doc, rolled=2)
        roll_asset(campaign, table, gang=doc)
        lines = sentences(campaign_history(campaign))
        assert (
            "rolled 2 from No. 2 Turf for Dr. Skabb's Crew: Old Ruins (manual roll)"
            in lines
        )
        assert any(
            line.startswith("rolled ")
            and line.endswith("from No. 2 Turf for Dr. Skabb's Crew: Old Ruins")
            for line in lines
        )

    def test_a_staged_entry_is_a_gap_for_a_reader_who_may_not_see_it(
        self, campaign, selection_table, arbitrator
    ):
        """Staged assets act as table gaps unless the actor can see staged content."""
        from n26.library.models import Asset

        farm = Asset.objects.get(name="Corpse Farm")
        farm.staged = True
        farm.save(update_fields=["staged"])

        with pytest.raises(Refusal, match="covers a roll of 34"):
            roll_asset(campaign, selection_table, rolled=34, actor=arbitrator)
        staff = User.objects.create_user("staff", is_staff=True)
        roll = roll_asset(campaign, selection_table, rolled=34, actor=staff)
        assert roll.campaign_asset.asset == farm

    def test_the_same_roll_twice_adds_two_copies(self, campaign, selection_table):
        roll_asset(campaign, selection_table, rolled=34)
        roll_asset(campaign, selection_table, rolled=34)

        assert (
            CampaignAsset.objects.filter(
                campaign=campaign, asset__name="Corpse Farm"
            ).count()
            == 2
        )
        assert len(rolled_events(campaign)) == 2

    def test_a_roll_the_die_cannot_make_is_refused(self, campaign, selection_table):
        with pytest.raises(Refusal, match="You cannot roll 37 on a D66."):
            roll_asset(campaign, selection_table, rolled=37)
        with pytest.raises(Refusal, match="You cannot roll 7 on a D66."):
            roll_asset(campaign, selection_table, rolled=7)
        assert not CampaignAsset.objects.filter(campaign=campaign).exists()
        assert rolled_events(campaign) == []

    def test_a_gap_in_the_table_refuses_the_roll_landing_in_it(
        self, campaign, territory
    ):
        holed = create_campaign_table(campaign, territory, "Holed", dice="d6")
        add_asset_table_entry(
            holed,
            create_asset("Sump", territory, pack=campaign.pack),
            roll_low=1,
            roll_high=3,
        )

        with pytest.raises(Refusal, match="Nothing on Holed covers a roll of 5"):
            roll_asset(campaign, holed, rolled=5)
        assert roll_asset(campaign, holed, rolled=2).campaign_asset.asset.name == "Sump"

    def test_a_list_without_dice_is_refused(self, campaign, territory):
        listed = create_campaign_table(campaign, territory, "Listed")
        with pytest.raises(
            Refusal, match="Listed cannot be rolled. It is a list with no dice."
        ):
            roll_asset(campaign, listed)

    def test_a_table_the_campaign_does_not_hold_is_refused(
        self, campaign, territory, default_pack
    ):
        other = create_campaign_type("Other")
        from n26.library.authoring import add_asset_type

        turf = add_asset_type(other, "Turf", "pooled")
        elsewhere = create_asset_table("Elsewhere", turf, dice="d6")
        add_asset_table_entry(
            elsewhere, create_asset("Yard", turf), roll_low=1, roll_high=6
        )

        with pytest.raises(Refusal, match="Elsewhere is not available to Dust Falls."):
            roll_asset(campaign, elsewhere, rolled=3)
        assert list(tables_in_play(campaign)) == [AssetTable.objects.get(name=TABLE)]


class TestTheStartingRoll:
    """Starting rolls use the gang’s available tables. House choices grant their table;
    opening a table makes it available to other gangs.
    """

    def test_a_goliath_gang_rolls_on_its_house_table(
        self, campaign, journal, slag_kings, owner
    ):
        assert journal in tables_held_by(slag_kings, campaign)
        roll = roll_asset(campaign, journal, gang=slag_kings, rolled=1)

        kept = roll.campaign_asset
        kept.refresh_from_db()
        assert kept.asset.name == "Amneo-vats"
        assert kept.holder.gang == slag_kings
        (gained,) = LedgerEvent.objects.filter(
            gang=slag_kings, kind=LedgerEvent.Kind.GAINED
        )
        assert gained.campaign_asset == kept
        (event,) = rolled_events(campaign)
        assert event.note == (
            f"Rolled 1 from Goliath Territories for Slag Kings: Amneo-vats. {ROLL_ENTERED}"
        )
        slag_kings.refresh_from_db()
        assert slag_kings.rating == 0
        assert_reconciled(slag_kings)

    def test_an_escher_gang_is_refused_until_the_table_is_opened(
        self, campaign, journal, wild_cats, arbitrator, propagating, task_queue
    ):
        assert journal not in tables_held_by(wild_cats, campaign)
        with pytest.raises(
            Refusal,
            match="Wild Cats cannot roll for a territory from Goliath Territories. "
            "That table is not available to Wild Cats.",
        ):
            roll_asset(campaign, journal, gang=wild_cats, rolled=2)

        # Opening adds a built-in membership; deliver its propagation task to existing
        # campaign gangs.
        with task_queue.capture():
            open_table(campaign, journal)
        task_queue.deliver_all()

        assert journal in tables_held_by(wild_cats, campaign)
        roll = roll_asset(campaign, journal, gang=wild_cats, rolled=2)
        assert roll.campaign_asset.asset.name == "Slag Furnace"
        assert sentences(campaign_history(campaign))[-3:] == [
            "made the table Goliath Territories available to every gang",
            "rolled 2 from Goliath Territories for Wild Cats: Slag Furnace (manual roll)",
            "Slag Furnace went to Wild Cats",
        ]

        close_table(campaign, journal)

        assert journal not in tables_held_by(wild_cats, campaign)
        with pytest.raises(Refusal, match="Wild Cats cannot roll for"):
            roll_asset(campaign, journal, gang=wild_cats, rolled=3)
        # Closing the table preserves already rolled holdings.
        roll.campaign_asset.refresh_from_db()
        assert roll.campaign_asset.holder.gang == wild_cats
        assert sentences(campaign_history(campaign))[-1] == (
            "withdrew the table Goliath Territories"
        )
        wild_cats.refresh_from_db()
        assert_reconciled(wild_cats)

    def test_the_starting_roll_is_independent_of_the_pool(
        self, campaign, selection_table, slag_kings
    ):
        roll_asset(campaign, selection_table, rolled=63)
        roll = roll_asset(campaign, selection_table, gang=slag_kings, rolled=63)

        ruins = CampaignAsset.objects.filter(campaign=campaign, asset__name="Old Ruins")
        assert ruins.count() == 2
        assert [kept.holder is not None for kept in ruins.order_by("created")] == [
            False,
            True,
        ]
        assert roll.campaign_asset.holder.gang == slag_kings

    def test_a_gang_outside_the_campaign_is_a_callers_mistake(
        self, campaign, selection_table, goliath, owner, core, arbitrator
    ):
        from n26.core.campaigns import campaign_operation
        from n26.core.models import CampaignMembership

        elsewhere = found_campaign("Elsewhere", core, owner=arbitrator)
        stranger = found_gang("Stranger", goliath, owner=owner, budget=1000)
        join_campaign(stranger, elsewhere)
        membership = CampaignMembership.objects.get(gang=stranger)
        with pytest.raises(ValueError, match="is not playing"):
            with campaign_operation(campaign, actor=arbitrator) as act:
                act.roll_asset(selection_table, membership=membership, rolled=11)


class TestTheCatalogue:
    """The Add picker combines campaign-type assets, campaign-owned assets and entries from
    available tables.
    """

    def test_opening_a_table_makes_its_entries_addable_and_closing_narrows(
        self, campaign, journal, territory
    ):
        before = [asset.name for asset in _holding_assets(campaign)]
        assert "Old Ruins" in before
        assert "Amneo-vats" not in before

        open_table(campaign, journal)
        during = [asset.name for asset in _holding_assets(campaign)]
        assert "Old Ruins" in during
        assert "Amneo-vats" in during
        assert during.count("Amneo-vats") == 1

        close_table(campaign, journal)
        after = [asset.name for asset in _holding_assets(campaign)]
        assert after == before

    def test_an_opened_tables_entry_can_be_added_by_hand(
        self, client, campaign, journal, arbitrator
    ):
        """The Add view accepts assets exposed by an opened table even when they belong to
        another pack.
        """
        open_table(campaign, journal)
        vats = _holding_assets(campaign).get(name="Amneo-vats")
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-add-asset", args=[campaign.pk]),
            {"asset": str(vats.pk), "name": ""},
        )
        assert response.status_code == 302
        assert CampaignAsset.objects.filter(campaign=campaign, asset=vats).exists()

        close_table(campaign, journal)
        response = client.post(
            reverse("n26-campaign-add-asset", args=[campaign.pk]),
            {"asset": str(vats.pk), "name": ""},
        )
        assert response.status_code == 200
        assert "not one this campaign deals in" in response.content.decode()
        assert CampaignAsset.objects.filter(campaign=campaign, asset=vats).count() == 1

    def test_opening_a_table_of_another_campaigns_type_is_refused(
        self, campaign, default_pack
    ):
        from n26.library.authoring import add_asset_type

        other = create_campaign_type("Other")
        turf = add_asset_type(other, "Turf", "pooled")
        elsewhere = create_asset_table("Elsewhere", turf, dice="d6")
        with pytest.raises(Refusal, match="does not deal in"):
            open_table(campaign, elsewhere)

    def test_the_types_own_table_is_not_the_arbitrators_to_close(
        self, campaign, selection_table
    ):
        assert open_table(campaign, selection_table) is None
        with pytest.raises(Refusal, match="It is included with Territory campaign"):
            close_table(campaign, selection_table)
        assert list(tables_in_play(campaign)) == [selection_table]

    def test_closing_keeps_the_member_a_gang_was_given_through_and_reopening_revives_it(
        self, campaign, journal, wild_cats, propagating, task_queue
    ):
        from n26.library.models import DefaultAssignment

        with task_queue.capture():
            first = open_table(campaign, journal)
        task_queue.deliver_all()
        assert journal in tables_held_by(wild_cats, campaign)

        # Materialised copies retain this built-in membership as provenance, so closure
        # archives it and reopening reuses it.
        close_table(campaign, journal)
        first.refresh_from_db()
        assert first.archived
        assert journal not in tables_in_play(campaign)
        again = open_table(campaign, journal)
        assert again.pk == first.pk
        assert DefaultAssignment.objects.filter(asset_table=journal).count() == 1
        assert journal in tables_in_play(campaign)

    def test_closing_a_member_nothing_came_from_deletes_it(self, campaign, journal):
        from n26.library.models import DefaultAssignment

        first = open_table(campaign, journal)
        close_table(campaign, journal)
        assert not DefaultAssignment.objects.filter(asset_table=journal).exists()
        assert open_table(campaign, journal).pk != first.pk


class TestCreatingATable:
    """Campaign-created tables belong to its pack and additions, reaching its member gangs
    without appearing in other campaigns.
    """

    def test_it_lands_in_the_campaigns_pack_built_in_and_held_by_every_gang(
        self, campaign, territory, slag_kings, wild_cats, propagating, task_queue
    ):
        with task_queue.capture():
            table = create_campaign_table(
                campaign, territory, "Dust Falls Turf", dice="d6"
            )
        task_queue.deliver_all()

        assert table.pack == campaign.pack
        assert [m.assignable for m in campaign.additions.built_in_members] == [table]
        assert table in tables_in_play(campaign)
        for gang in (slag_kings, wild_cats):
            assert table in tables_held_by(gang, campaign)
            assert gang.assignments.filter(asset_table=table, archived=False).exists()
            gang.refresh_from_db()
            assert_reconciled(gang)
        assert sentences(campaign_history(campaign))[-1] == (
            "created the table Dust Falls Turf"
        )

    def test_it_never_reaches_another_campaign(
        self, campaign, territory, core, arbitrator, goliath, owner
    ):
        table = create_campaign_table(campaign, territory, "Dust Falls Turf", dice="d6")
        elsewhere = found_campaign("Elsewhere", core, owner=arbitrator)
        stranger = found_gang("Stranger", goliath, owner=owner, budget=1000)
        join_campaign(stranger, elsewhere)

        assert table not in tables_in_play(elsewhere)
        assert table not in tables_held_by(stranger, elsewhere)
        assert core.built_in_members.filter(asset_table=table).count() == 0

    def test_a_table_from_a_former_campaign_is_not_offered_in_the_next(
        self, campaign, territory, core, arbitrator, goliath, owner
    ):
        """A stored table from a previous campaign remains unavailable in the next
        campaign.
        """
        from n26.core.operations import operation

        turf = create_campaign_table(campaign, territory, "Dust Falls Turf", dice="d6")
        ruins = _holding_assets(campaign).get(name="Old Ruins")
        add_asset_table_entry(turf, ruins, roll_low=1, roll_high=6)
        rover = found_gang("Rover", goliath, owner=owner, budget=1000)
        join_campaign(rover, campaign)
        assert turf in tables_held_by(rover, campaign)

        with operation(rover, actor=owner) as op:
            op.leave_campaign()
        elsewhere = found_campaign("Elsewhere", core, owner=arbitrator)
        join_campaign(rover, elsewhere)

        assert turf not in tables_held_by(rover, elsewhere)
        assert "Dust Falls Turf" not in str(
            render_campaign(elsewhere, viewer=arbitrator)
        )
        with pytest.raises(Refusal, match="cannot roll"):
            roll_asset(elsewhere, turf, gang=rover, rolled=1)

    def test_a_name_the_campaign_already_uses_is_refused(self, campaign, territory):
        create_campaign_table(campaign, territory, "Turf", dice="d6")
        with pytest.raises(Refusal, match="already has a table called"):
            create_campaign_table(campaign, territory, "turf")

    def test_a_possession_type_has_nothing_to_roll_for(self, campaign, core):
        settlement = core.asset_types.get(label_singular="Settlement")
        with pytest.raises(Refusal, match="nothing to roll for"):
            create_campaign_table(campaign, settlement, "Homes", dice="d6")

    def test_entries_come_from_the_catalogue_and_a_roll_lands_on_them(
        self, campaign, territory, journal
    ):
        from n26.core.campaigns import campaign_operation

        table = create_campaign_table(campaign, territory, "Turf", dice="d3")
        ruins = _holding_assets(campaign).get(name="Old Ruins")
        with campaign_operation(campaign, actor=campaign.owner) as act:
            act.add_table_entry(table, ruins, roll_low=1, roll_high=3)
        assert roll_asset(campaign, table, rolled=2).campaign_asset.asset == ruins

        # Only campaign-owned tables accept entry edits through this operation.
        with pytest.raises(ValueError, match="not one of"):
            with campaign_operation(campaign, actor=campaign.owner) as act:
                act.add_table_entry(journal, ruins, roll_low=1)


class TestThePages:
    """Arbitrator controls use asset-type labels and available tables. Roll controls remain
    on campaign pages.
    """

    def test_the_roll_control_appears_only_where_a_rolled_table_is_held(
        self, client, arbitrator, default_pack
    ):
        from n26.library.authoring import add_asset_type

        bare = create_campaign_type("Bare")
        racket = add_asset_type(bare, "Racket", "pooled")
        quiet = found_campaign("Quiet", bare, owner=arbitrator)
        client.force_login(arbitrator)
        page = client.get(reverse("n26-campaign", args=[quiet.pk])).content.decode()
        assert "Roll racket" not in page
        add_href = (
            reverse("n26-campaign-add-asset", args=[quiet.pk]) + f"?type={racket.pk}"
        )
        add = BeautifulSoup(page, "html.parser").find("a", href=add_href)
        assert add.get_text(strip=True) == "Add rackets"
        assert client.get(add_href + "&source=custom").status_code == 200

        # Use the Racket label for its control without applying the Territory-specific
        # three-per-gang suggestion.
        rackets = create_asset_table("Rackets", racket, dice="d6")
        add_asset_table_entry(
            rackets, create_asset("Toll", racket), roll_low=1, roll_high=6
        )
        page = client.get(
            reverse("n26-campaign", args=[quiet.pk]) + f"?roll={racket.pk}"
        ).content.decode()
        assert "Roll racket" in page
        assert "Add unclaimed rackets to the campaign pool." in page
        assert "three per gang" not in page

    def test_a_malformed_gang_key_is_a_bad_link(
        self, client, page_campaign, page_catalogue, arbitrator
    ):
        campaign = page_campaign
        _, territory, _ = page_catalogue
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-roll-starting", args=[campaign.pk, "not-a-key"]),
            {"type": str(territory.pk)},
        )
        assert response.status_code == 404

    def test_the_controls_take_the_types_word_and_are_the_arbitrators(
        self, client, campaign, journal, slag_kings, wild_cats, arbitrator, owner
    ):
        client.force_login(arbitrator)
        page = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        assert "Roll territories" in page
        assert page.count("Roll starting territory") == 2
        tables_href = reverse("n26-campaign-tables", args=[campaign.pk])
        tables = BeautifulSoup(page, "html.parser").find("a", href=tables_href)
        assert tables.get_text(" ", strip=True) == "Asset selection tables"
        assert "Add territories" in page

        client.force_login(owner)
        page = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        assert "Roll territories" not in page
        assert "Roll starting territory" not in page
        assert "?roll=" not in page
        assert BeautifulSoup(page, "html.parser").find("a", href=tables_href) is None

    def test_the_pool_dialog_counts_three_per_gang(
        self,
        client,
        campaign,
        territory,
        selection_table,
        arbitrator,
        slag_kings,
        wild_cats,
    ):
        from n26.core.campaigns import campaign_operation

        third = found_gang("Third gang", slag_kings.gang_type, owner=slag_kings.owner)
        join_campaign(third, campaign, actor=arbitrator)
        for name in ("one", "two"):
            with campaign_operation(campaign, actor=arbitrator) as act:
                player = act.invite(User.objects.create_user(name))
            with campaign_operation(campaign, actor=arbitrator) as act:
                act.answer_invitation(player.user, accepted=True)
        client.force_login(arbitrator)
        address = reverse("n26-campaign", args=[campaign.pk]) + f"?roll={territory.pk}"
        page = client.get(address).content.decode()
        assert "Three per gang: 9 unclaimed territories for this campaign." in page
        assert "Roll territories" in page
        assert f'name="table" value="{selection_table.pk}"' in page

        partial = client.get(address, HTTP_HX_REQUEST="true")
        body = partial.content.decode()
        assert 'id="n26-roll-dialog-host"' in body
        assert "hx-swap-oob" in body
        assert "<c-n26.view" not in body and "Gangs" not in body
        assert partial["HX-Replace-Url"] == address
        # Submit a single available table as a hidden value while displaying its name
        # and die.
        assert 'type="radio"' not in body
        assert "Territory Selection Table · D66" in BeautifulSoup(
            body, "html.parser"
        ).get_text(" ", strip=True)
        assert f'type="hidden" name="table" value="{selection_table.pk}"' in body
        assert "Add unclaimed territories to the campaign pool." in body

    def test_pool_roll_keeps_explicit_table_preferences_through_the_dialog(
        self, client, campaign, territory, selection_table, arbitrator
    ):
        from uuid import uuid4

        from n26.core.campaigns import campaign_operation

        with campaign_operation(campaign, actor=arbitrator) as op:
            label = op.add_label("Division", ["Upper"])
            op.set_gang_grouping(str(label.pk), {})
        client.force_login(arbitrator)
        page = reverse("n26-campaign", args=[campaign.pk])
        current = page + "?sort=-rating&group="
        sheet = client.get(current).context["sheet"]
        link = next(
            table.roll_href
            for table in sheet.assets
            if table.asset_type_id == str(territory.pk)
        )
        opened = client.get(
            link,
            HTTP_HX_REQUEST="true",
            HTTP_HX_CURRENT_URL="http://testserver" + current,
        )
        assert opened.context["cancel_url"] == current
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {
                "type": str(territory.pk),
                "table": str(selection_table.pk),
                "count": 1,
                "rolled": 11,
                "request_key": str(uuid4()),
            },
            HTTP_HX_REQUEST="true",
            HTTP_HX_CURRENT_URL="http://testserver" + opened["HX-Replace-Url"],
        )
        assert response.status_code == 200
        assert response["HX-Replace-Url"] == current
        assert response.context["sheet"].table_sort == "-rating"
        assert response.context["sheet"].table_group == ""
        assert (
            CampaignAsset.objects.filter(campaign=campaign, holder__isnull=True).count()
            == 1
        )

    @pytest.mark.parametrize("allocation", ["roll", "assign"])
    def test_a_starting_roll_disappears_after_use_and_stays_gone_after_loss(
        self,
        client,
        campaign,
        territory,
        journal,
        slag_kings,
        wild_cats,
        arbitrator,
        allocation,
        selection_table,
    ):
        from n26.core.campaigns import campaign_operation

        client.force_login(arbitrator)
        page = reverse("n26-campaign", args=[campaign.pk])
        action = reverse(
            "n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]
        )
        payload = {"type": str(territory.pk), "table": str(journal.pk), "rolled": 1}
        if allocation == "roll":
            response = client.post(action, payload, HTTP_HX_REQUEST="true")
        else:
            with campaign_operation(campaign, actor=arbitrator) as act:
                holding = act.add_asset(selection_table.entries.first().asset)
                act.assign(holding, campaign.memberships.get(gang=slag_kings))
            response = client.get(page)
        assert response.status_code == 200
        sheet = render_campaign(campaign)
        kings = next(line for line in sheet.gangs if line.gang_id == str(slag_kings.pk))
        cats = next(line for line in sheet.gangs if line.gang_id == str(wild_cats.pk))
        assert kings.starting_rolls == []
        assert cats.starting_rolls
        assert f"?starting={slag_kings.pk}" not in response.content.decode()
        assert "Roll territories" in client.get(page).content.decode()

        holding = CampaignAsset.objects.get(campaign=campaign, holder__gang=slag_kings)
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.unassign(holding)
            act.remove_asset(holding)
        gained = LedgerEvent.objects.get(gang=slag_kings, kind=LedgerEvent.Kind.GAINED)
        assert gained.campaign_asset_id is None
        assert gained.received_asset_type == territory.pk
        assert not next(
            line
            for line in render_campaign(campaign).gangs
            if line.gang_id == str(slag_kings.pk)
        ).starting_rolls
        assert client.post(action, payload).status_code == 302
        assert CampaignAsset.objects.filter(campaign=campaign).count() == 0
        assert (
            "Roll starting territory for Slag Kings"
            not in client.get(
                page, {"starting": str(slag_kings.pk), "type": str(territory.pk)}
            ).content.decode()
        )

    def test_the_starting_dialog_offers_only_the_tables_the_gang_holds(
        self, client, campaign, territory, journal, slag_kings, wild_cats, arbitrator
    ):
        client.force_login(arbitrator)
        page = reverse("n26-campaign", args=[campaign.pk])
        kings = client.get(
            f"{page}?starting={slag_kings.pk}&type={territory.pk}"
        ).content.decode()
        assert "Roll starting territory for Slag Kings" in kings
        assert "Goliath Territories" in kings
        assert "Territory Selection Table" in kings

        cats = client.get(
            f"{page}?starting={wild_cats.pk}&type={territory.pk}"
        ).content.decode()
        assert "Roll starting territory for Wild Cats" in cats
        assert "Goliath Territories" not in cats
        assert "Territory Selection Table · D66" in BeautifulSoup(
            cats, "html.parser"
        ).get_text(" ", strip=True)
        assert 'type="radio"' not in cats.split('id="n26-roll-dialog-host"')[1]
        assert (
            "Roll an additional territory for this gang, separate from the unclaimed pool."
            in cats
        )
        assert "The tables Wild Cats holds" not in cats

        # Offer multiple tables as radio cards and provide the selected die’s range.
        assert kings.count('type="radio"') == 2
        assert "A D6 roll is 1 to 6." in kings
        assert "A D66 roll is 11 to 66." in kings
        assert (
            "Roll an additional territory for this gang, separate from the unclaimed pool."
            in kings
        )

    def test_starting_roll_cancel_keeps_the_table_view_after_a_refusal(
        self, client, campaign, territory, journal, slag_kings, arbitrator
    ):
        client.force_login(arbitrator)
        page = reverse("n26-campaign", args=[campaign.pk])
        current = page + "?sort=-rating&group="
        opened = client.get(
            page,
            {
                "starting": str(slag_kings.pk),
                "type": str(territory.pk),
                "sort": "-rating",
                "group": "",
            },
            HTTP_HX_REQUEST="true",
            HTTP_HX_CURRENT_URL="http://testserver" + current,
        )
        assert _roll_props(opened.content.decode())["cancelUrl"] == current
        response = client.post(
            reverse("n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]),
            {"type": str(territory.pk), "table": str(journal.pk), "rolled": 99},
            HTTP_HX_REQUEST="true",
            HTTP_HX_CURRENT_URL="http://testserver"
            + current
            + f"&starting={slag_kings.pk}&type={territory.pk}",
        )
        assert response.status_code == 200
        assert _roll_props(response.content.decode())["cancelUrl"] == current
        assert not CampaignAsset.objects.filter(campaign=campaign).exists()

    def test_the_starting_dialog_draws_its_roll_and_buttons_in_one_island(
        self, client, campaign, territory, journal, slag_kings, wild_cats, arbitrator
    ):
        """The island owns table selection, the entered-roll field and both footer
        controls. The dialog must not add a second footer.
        """
        client.force_login(arbitrator)
        page = reverse("n26-campaign", args=[campaign.pk])
        body = client.get(
            f"{page}?starting={slag_kings.pk}&type={territory.pk}",
            HTTP_HX_REQUEST="true",
        ).content.decode()
        props = _roll_props(body)
        assert props["inputId"] == "starting-roll"
        assert props["cancelUrl"] == page
        assert props["action"] == reverse(
            "n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]
        )
        assert props["rolled"] == {
            "label": "Your own roll",
            "helpText": "Optional. Leave blank and the roll is made for you.",
            "value": "",
            "errors": [],
        }
        assert props["tableErrors"] == []
        assert {(t["die"], t["lowest"], t["highest"]) for t in props["tables"]} == {
            ("D6", 1, 6),
            ("D66", 11, 66),
        }
        assert props["table"] == props["tables"][0]["value"]

        # The button component emits the supplied type first; this parser matches the
        # browser’s first-attribute handling.
        document = BeautifulSoup(body, "html.parser", on_duplicate_attribute="ignore")
        dialog = document.find("dialog")
        host = document.select_one('[data-react-name="campaign-roll"]')
        assert host in dialog.parents
        # The unmounted fallback submits Roll.
        assert [b.get_text(strip=True) for b in dialog.select("[type=submit]")] == [
            "Roll"
        ]
        cancels = [
            a for a in dialog.find_all("a") if a.get_text(strip=True) == "Cancel"
        ]
        assert [a["href"] for a in cancels] == [page]
        assert host in cancels[0].parents
        assert not host.select(
            "[data-react-name], [x-data], [x-model], [x-show], [x-text]"
        )

        cats = client.get(
            f"{page}?starting={wild_cats.pk}&type={territory.pk}",
            HTTP_HX_REQUEST="true",
        ).content.decode()
        (only,) = _roll_props(cats)["tables"]
        assert only["value"] == _roll_props(cats)["table"]

    def test_the_own_roll_field_is_a_number_input_for_the_players_roll(
        self, client, campaign, territory, selection_table, arbitrator
    ):
        client.force_login(arbitrator)
        address = reverse("n26-campaign", args=[campaign.pk]) + f"?roll={territory.pk}"
        body = client.get(address, HTTP_HX_REQUEST="true").content.decode()
        (widget,) = re.findall(r"<input[^>]*name=\"rolled\"[^>]*>", body)
        assert 'type="number"' in widget and 'id="pool-roll"' in widget
        assert "Your own roll" in body
        assert "Optional. Enter a dice roll you have already made." in body
        document = BeautifulSoup(body, "html.parser")
        props = _roll_props(str(document))
        assert props["count"]["value"] == "1"
        assert props["rolled"]["value"] == ""
        assert props["tables"][0]["die"] == "D66"
        assert props["tables"][0]["lowest"] == 11
        assert props["tables"][0]["highest"] == 66
        assert "A D66 roll is 11 to 66." in body
        assert "Add to pool" in body
        assert "at the table" not in body

    def test_posting_the_rolls(
        self,
        client,
        campaign,
        territory,
        journal,
        selection_table,
        slag_kings,
        arbitrator,
    ):
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {
                "request_key": _pool_key(client, campaign, territory),
                "type": str(territory.pk),
                "table": str(selection_table.pk),
                "rolled": "63",
            },
        )
        # Plain requests redirect to the campaign page without an anchor so the message
        # stays visible.
        assert response.status_code == 302
        assert response["Location"] == reverse("n26-campaign", args=[campaign.pk])
        (kept,) = CampaignAsset.objects.filter(campaign=campaign)
        assert kept.asset.name == "Old Ruins" and kept.holder is None
        page = client.get(response["Location"]).content.decode()
        assert "Rolled 63: Old Ruins added to the campaign, unclaimed." in page

        response = client.post(
            reverse("n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]),
            {"type": str(territory.pk), "table": str(journal.pk), "rolled": "4"},
        )
        assert response.status_code == 302
        assert response["Location"] == reverse("n26-campaign", args=[campaign.pk])
        held = CampaignAsset.objects.get(campaign=campaign, holder__gang=slag_kings)
        assert held.asset.name == "Iron Forge"
        page = client.get(response["Location"]).content.decode()
        assert "Rolled 4: Iron Forge assigned to Slag Kings." in page

        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {
                "request_key": _pool_key(client, campaign, territory),
                "type": str(territory.pk),
                "table": str(selection_table.pk),
                "rolled": "7",
            },
            follow=True,
        )
        assert "You cannot roll 7 on a D66." in response.content.decode()
        assert CampaignAsset.objects.filter(campaign=campaign).count() == 2

    def test_a_band_the_die_cannot_make_is_refused_on_the_tables_page(
        self, client, page_campaign, page_catalogue, arbitrator
    ):
        """Reject unreachable roll bounds on the form before writing table entries."""
        campaign = page_campaign
        _, territory, _ = page_catalogue
        turf = create_campaign_table(campaign, territory, "Turf", dice="d6")
        ruins = _holding_assets(campaign).get(name="Old Ruins")
        client.force_login(arbitrator)

        response = client.post(
            reverse("n26-campaign-table", args=[campaign.pk, turf.pk]),
            {"asset": str(ruins.pk), "roll_low": "99999", "roll_high": "99999"},
        )

        assert response.status_code == 200
        assert "You cannot roll 99999 on a D6." in response.content.decode()
        assert not AssetTableEntry.objects.filter(table=turf).exists()

    def test_a_roll_over_htmx_redraws_the_page_in_place_with_a_toast(
        self,
        client,
        campaign,
        territory,
        journal,
        selection_table,
        slag_kings,
        arbitrator,
    ):
        """Return updated campaign sections out of band, clear the dialog host, restore the
        campaign URL and send a success toast.
        """
        client.force_login(arbitrator)
        initial = BeautifulSoup(
            client.get(reverse("n26-campaign", args=[campaign.pk])).content,
            "html.parser",
        )
        initial_host = initial.select_one('[data-react-name="campaign-setup"]')
        initial_setup = json.loads(
            initial.find(id=initial_host["data-react-props"]).string
        )
        assert (
            next(
                item
                for item in initial_setup["items"]
                if item["label"] == "Roll territories"
            )["complete"]
            is False
        )
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {
                "request_key": _pool_key(client, campaign, territory),
                "type": str(territory.pk),
                "table": str(selection_table.pk),
                "rolled": "63",
            },
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        assert "Location" not in response
        body = response.content.decode()
        soup = BeautifulSoup(body, "html.parser")
        for host in (
            "n26-campaign-figures",
            "n26-campaign-gangs",
            "n26-campaign-assets",
            "n26-campaign-log",
            "n26-campaign-log-count",
            "n26-campaign-setup",
        ):
            element = soup.find(id=host)
            assert element is not None, host
            assert element.get("hx-swap-oob") == "true", host
        updated_host = soup.select_one(
            '#n26-campaign-setup [data-react-name="campaign-setup"]'
        )
        updated_setup = json.loads(
            soup.find(id=updated_host["data-react-props"]).string
        )
        assert updated_setup["storageKey"] == initial_setup["storageKey"]
        assert (
            next(
                item
                for item in updated_setup["items"]
                if item["label"] == "Roll territories"
            )["complete"]
            is True
        )
        assert '<div id="n26-roll-dialog-host" hx-swap-oob="true"></div>' in body
        assert "<dialog" not in body

        assert "Old Ruins" in body
        assert (
            "rolled 63 from the Territory Selection Table: Old Ruins (manual roll)"
            in body
        )
        assert "1 unclaimed" in body
        assert response["HX-Replace-Url"] == reverse("n26-campaign", args=[campaign.pk])
        toasts = json.loads(response["HX-Trigger"])["n26-toasts"]
        assert [(t["variant"], t["message"]) for t in toasts] == [
            ("success", "Rolled 63: Old Ruins added to the campaign, unclaimed.")
        ]

        response = client.post(
            reverse("n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]),
            {"type": str(territory.pk), "table": str(journal.pk), "rolled": "4"},
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        body = response.content.decode()
        assert 'id="n26-campaign-gangs" hx-swap-oob="true"' in body
        assert "Iron Forge" in body
        toasts = json.loads(response["HX-Trigger"])["n26-toasts"]
        assert [t["message"] for t in toasts] == [
            "Rolled 4: Iron Forge assigned to Slag Kings."
        ]

    def test_a_roll_over_htmx_redraws_each_gangs_menu_host(
        self,
        client,
        campaign,
        territory,
        selection_table,
        slag_kings,
        wild_cats,
        arbitrator,
    ):
        """The refreshed campaign-gangs island receives each gang’s Remove from campaign
        URL.
        """
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {
                "request_key": _pool_key(client, campaign, territory),
                "type": str(territory.pk),
                "table": str(selection_table.pk),
                "rolled": "63",
            },
            HTTP_HX_REQUEST="true",
        )

        soup = BeautifulSoup(response.content, "html.parser")
        region = soup.find(id="n26-campaign-gangs")
        assert region["hx-swap-oob"] == "true"
        from n26.tests.fixtures import island_props

        props = island_props(response.content, "campaign-gangs")
        assert not region.select('[data-react-name="action-menu"]')
        assert {gang["name"]: gang["removeHref"] for gang in props["gangs"]} == {
            gang.name: reverse("n26-campaign-remove-gang", args=[campaign.pk, gang.pk])
            for gang in (slag_kings, wild_cats)
        }

    def test_a_roll_for_a_type_that_has_gone_sends_the_page_over_htmx(
        self, client, page_campaign, arbitrator
    ):
        """An invalid asset type returns HX-Redirect for HTMX requests because hx-swap=none
        would discard an ordinary response body. Plain requests use a redirect.
        """
        campaign = page_campaign
        client.force_login(arbitrator)
        address = reverse("n26-campaign-roll-asset", args=[campaign.pk])

        response = client.post(address, {"type": "nonsense"}, HTTP_HX_REQUEST="true")
        assert response.status_code == 204
        assert response["HX-Redirect"] == reverse("n26-campaign", args=[campaign.pk])

        response = client.post(address, {"type": "nonsense"})
        assert response.status_code == 302

    def test_a_refusal_over_htmx_comes_back_in_the_dialog_without_a_toast(
        self, client, campaign, territory, journal, selection_table, arbitrator
    ):
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {
                "request_key": _pool_key(client, campaign, territory),
                "type": str(territory.pk),
                "table": str(selection_table.pk),
                "rolled": "7",
            },
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        assert "Location" not in response
        assert "HX-Trigger" not in response
        assert "HX-Replace-Url" not in response
        body = response.content.decode()
        host = body.split('id="n26-roll-dialog-host"')[1]
        assert host.lstrip().startswith('hx-swap-oob="true"')
        # Delete the existing same-ID dialog before HTMX settles the replacement’s
        # attributes.
        assert body.index(
            '<div id="n26-dialog" hx-swap-oob="delete"></div>'
        ) < body.index('id="n26-roll-dialog-host"')
        assert "<dialog" in body and "You cannot roll 7 on a D66." in body

        assert 'value="7"' in body
        assert "n26-campaign-assets" not in body
        assert not CampaignAsset.objects.filter(campaign=campaign).exists()

        # Unavailable-table errors return through the bound form.
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {"type": str(territory.pk), "table": str(journal.pk)},
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        assert "That table is not available here." in response.content.decode()

    def test_the_cards_show_the_first_table_chosen_and_keep_the_posted_one(
        self, client, campaign, territory, journal, slag_kings, arbitrator
    ):
        """Select the first available table initially, then preserve a valid submitted
        table after refusal.
        """
        client.force_login(arbitrator)
        address = reverse("n26-campaign", args=[campaign.pk])
        body = client.get(
            f"{address}?starting={slag_kings.pk}&type={territory.pk}",
            HTTP_HX_REQUEST="true",
        ).content.decode()
        radios = re.findall(r'<input type="radio"[^>]*>', body)
        assert len(radios) == 2
        assert [("checked" in radio) for radio in radios] == [True, False]
        first = re.search(r'value="([^"]+)"', radios[0]).group(1)
        props = _roll_props(body)
        assert props["table"] == first and props["rolled"]["value"] == ""

        response = client.post(
            reverse("n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]),
            {"type": str(territory.pk), "table": str(journal.pk), "rolled": "9"},
            HTTP_HX_REQUEST="true",
        )
        body = response.content.decode()
        assert "You cannot roll 9 on a D6." in body
        radios = re.findall(r'<input type="radio"[^>]*>', body)
        assert [("checked" in radio) for radio in radios].count(True) == 1
        assert re.search(
            rf'value="{journal.pk}"[^>]*\s+checked', radios[0]
        ) or re.search(rf'value="{journal.pk}"[^>]*\s+checked', radios[1])
        props = _roll_props(body)
        assert props["table"] == str(journal.pk)
        assert props["rolled"]["value"] == "9"

        # An unavailable table falls back to the first option while preserving the
        # entered roll as text.
        response = client.post(
            reverse("n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]),
            {"type": str(territory.pk), "table": "nonsense", "rolled": "1'+x"},
            HTTP_HX_REQUEST="true",
        )
        body = response.content.decode()
        radios = re.findall(r'<input type="radio"[^>]*>', body)
        assert [("checked" in radio) for radio in radios] == [True, False]
        props = _roll_props(body)
        assert props["table"] == first and props["rolled"]["value"] == "1'+x"

    def test_the_gang_owner_cannot_roll_or_open_and_a_stranger_finds_nothing(
        self, client, page_campaign, page_catalogue, page_member, owner
    ):
        campaign, slag_kings = page_campaign, page_member
        _, territory, selection_table = page_catalogue
        client.force_login(owner)
        for address in (
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            reverse("n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]),
            reverse("n26-campaign-tables", args=[campaign.pk]),
            reverse("n26-campaign-new-table", args=[campaign.pk]),
        ):
            assert client.post(address, {"type": str(territory.pk)}).status_code == 404
            assert client.get(address).status_code == 404
        client.force_login(User.objects.create_user("stranger"))
        assert (
            client.get(reverse("n26-campaign-tables", args=[campaign.pk])).status_code
            == 404
        )
        assert not CampaignAsset.objects.filter(campaign=campaign).exists()
        assert list(tables_in_play(campaign)) == [selection_table]

    def test_manage_tables_lists_only_this_campaigns_tables_even_when_closed(
        self, client, page_campaign, page_catalogue, arbitrator, owner
    ):
        core, territory, _ = page_catalogue
        client.force_login(arbitrator)
        available = client.get(reverse("n26-campaign-tables", args=[page_campaign.pk]))
        address = island_props(available, "campaign-tables")["manageHref"]
        assert island_props(client.get(address), "manage-tables")["tables"] == []

        other = found_campaign("Elsewhere", core, owner=arbitrator)
        create_campaign_table(other, territory, "Other turf")
        closed = create_campaign_table(
            page_campaign, territory, "Ash Wastes", dice="d6"
        )
        close_table(page_campaign, closed)
        opened = create_campaign_table(page_campaign, territory, "Dust Falls Turf")
        page = island_props(client.get(address), "manage-tables")
        assert [row["name"] for row in page["tables"]] == [closed.name, opened.name]
        assert page["tablesHref"] == available.wsgi_request.path
        for row, table in zip(page["tables"], (closed, opened), strict=True):
            assert row["href"] == reverse(
                "n26-campaign-table", args=[page_campaign.pk, table.pk]
            )
            editor = island_props(client.get(row["href"]), "campaign-table")
            assert editor["cancelUrl"] == address

        client.force_login(owner)
        assert client.get(address).status_code == 404

    def test_the_tables_page_ticks_a_table_open_and_closed(
        self,
        client,
        campaign,
        journal,
        selection_table,
        wild_cats,
        arbitrator,
        propagating,
        task_queue,
    ):
        client.force_login(arbitrator)
        address = reverse("n26-campaign-tables", args=[campaign.pk])
        response = client.get(address)
        page = response.content.decode()
        props = island_props(response, "campaign-tables")
        offered = [row for section in props["sections"] for row in section["offered"]]
        given = [row for section in props["sections"] for row in section["given"]]
        assert str(journal.pk) in [row["value"] for row in offered]
        assert 'data-react-name="checkbox-card"' not in page
        assert any(row["name"] == "Territory Selection Table" for row in given)
        assert any(row["detail"] == "D66 · 18 territories" for row in given), given
        assert any(row["detail"] == "D6 · 6 territories" for row in offered)
        assert "Included with Territory campaign. Available to every gang." in page
        assert "Goliath Territories" in page
        assert any(
            section["legend"] == "Optional territory tables"
            and section["manageLabel"] == "Manage territory tables"
            for section in props["sections"]
        )
        assert "Available to every gang</legend>" not in page
        assert (
            "These are roll options. Generate the unclaimed pool separately with Roll territories."
            in page
        )
        assert (
            "Use these tables for starting rolls or to generate unclaimed territories."
        ) in page
        assert "Territories already rolled stay in the campaign." in page
        for banned in ("roll on", "holds", "Entries", "Given by", "opened"):
            assert banned not in page, banned

        with task_queue.capture():
            response = client.post(address, {"open": [str(journal.pk)]}, follow=True)
        task_queue.deliver_all()
        assert (
            "Made Goliath Territories available to every gang."
            in response.content.decode()
        )
        assert journal in tables_in_play(campaign)
        assert journal in tables_held_by(wild_cats, campaign)

        response = client.post(address, {}, follow=True)
        assert "Withdrew Goliath Territories." in response.content.decode()
        assert journal not in tables_in_play(campaign)

        response = client.post(address, {}, follow=True)
        assert "Nothing changed." in response.content.decode()

    def test_creating_and_filling_a_table_on_the_pages(
        self, client, campaign, territory, arbitrator
    ):
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Dust Falls Turf", "dice": "d3"},
        )
        table = AssetTable.objects.get(name="Dust Falls Turf")
        assert table.pack == campaign.pack and table.dice == "d3"
        assert response["Location"] == reverse(
            "n26-campaign-table", args=[campaign.pk, table.pk]
        )

        page = client.get(response["Location"]).content.decode()
        assert "Created the table Dust Falls Turf. Add territories to it next." in page
        assert "Rolled with a D3" in page
        assert "0 of 3 rolls covered" in page
        assert "Old Ruins" in page
        assert "No territories yet. Add the territories a roll can land on." in page
        assert "Add a territory" in page and "Add territory" in page
        assert "Entries" not in page and "entries" not in page

        ruins = _holding_assets(campaign).get(name="Old Ruins")
        client.post(
            response["Location"],
            {"asset": str(ruins.pk), "roll_low": "1", "roll_high": "3"},
        )
        (entry,) = table.entries.all()
        assert (entry.roll_low, entry.roll_high) == (1, 3)
        page = client.get(response["Location"]).content.decode()
        assert "3 of 3 rolls covered" in page

        # Reject reversed roll bounds on the form.
        page = client.post(
            response["Location"],
            {"asset": str(ruins.pk), "roll_low": "3", "roll_high": "1"},
        ).content.decode()
        assert table.entries.count() == 1
        assert "roll" in page.lower()

        client.post(
            reverse(
                "n26-campaign-table-entry-remove",
                args=[campaign.pk, table.pk, entry.pk],
            )
        )
        assert not AssetTableEntry.objects.filter(pk=entry.pk).exists()

    def test_nothing_new_on_the_gang_sheet(self, client, campaign, journal, slag_kings):
        client.force_login(slag_kings.owner)
        sheet = client.get(reverse("n26-gang", args=[slag_kings.pk])).content.decode()
        assert "Roll starting" not in sheet
        assert "Goliath Territories" not in sheet
        assert "Goliath Territories" not in str(render_gang(slag_kings).rows)

    def test_the_page_costs_the_same_however_many_gangs_and_tables(
        self, client, campaign, territory, journal, slag_kings, goliath, arbitrator
    ):
        """Include each table source in the baseline so growth measures additional rows
        rather than the first query for a new source.
        """
        client.force_login(arbitrator)
        address = reverse("n26-campaign", args=[campaign.pk])
        roll_asset(campaign, journal, gang=slag_kings, rolled=6)
        open_table(campaign, journal)
        create_campaign_table(campaign, territory, "Turf", dice="d6")
        client.get(address)
        with CaptureQueriesContext(connection) as few:
            body = client.get(address).content.decode()
        assert body.count("Roll starting territory") == 0

        for index in range(3):
            more = found_gang(
                f"More {index}", goliath, owner=User.objects.create_user(f"u{index}")
            )
            join_campaign(more, campaign)
            roll_asset(campaign, journal, gang=more, rolled=index + 1)
            create_campaign_table(campaign, territory, f"Turf {index}", dice="d6")

        with CaptureQueriesContext(connection) as more_queries:
            body = client.get(address).content.decode()

        assert body.count("Roll starting territory") == 0

        assert len(more_queries.captured_queries) <= len(few.captured_queries)
        sheet = render_campaign(campaign)
        (table,) = sheet.assets
        assert [t.name for t in table.tables] == [
            "Goliath Territories",
            "Territory Selection Table",
            "Turf",
            "Turf 0",
            "Turf 1",
            "Turf 2",
        ]

    def test_a_dialog_on_its_own_reads_nobodys_badge(
        self, client, campaign, territory, selection_table, arbitrator
    ):
        """Roll-dialog responses omit user badge lookups, including after refused
        submissions.
        """

        def badge_reads(captured):
            """Find standalone user-profile and badge-grant reads, excluding one
            request-level lookup of the reader’s profile for timezone settings. A
            profile joined into the campaign fetch does not count.
            """
            reads = [
                q["sql"]
                for q in captured.captured_queries
                if 'FROM "core_userprofile"' in q["sql"]
                or 'FROM "accounts_badgegrant"' in q["sql"]
            ]
            own = f'"core_userprofile"."user_id" = {arbitrator.pk} LIMIT'
            for index, sql in enumerate(reads):
                if own in sql:
                    del reads[index]
                    break
            return reads

        client.force_login(arbitrator)
        address = reverse("n26-campaign", args=[campaign.pk])
        client.get(address)

        with CaptureQueriesContext(connection) as asked:
            response = client.get(
                f"{address}?roll={territory.pk}", HTTP_HX_REQUEST="true"
            )
        assert response.status_code == 200
        assert "<dialog" in response.content.decode()
        assert not badge_reads(asked)

        refused_key = _pool_key(client, campaign, territory)
        with CaptureQueriesContext(connection) as refused:
            response = client.post(
                reverse("n26-campaign-roll-asset", args=[campaign.pk]),
                {
                    "type": str(territory.pk),
                    "table": str(selection_table.pk),
                    "rolled": "7",
                    "request_key": refused_key,
                },
                HTTP_HX_REQUEST="true",
            )
        assert response.status_code == 200
        assert "You cannot roll 7 on a D66." in response.content.decode()
        assert not badge_reads(refused)


class TestBatchPool:
    def test_partial_checklist_query_count_stays_flat_as_invited_players_grow(
        self, client, campaign, territory, selection_table, arbitrator
    ):
        from uuid import uuid4

        from n26.core.campaigns import campaign_operation

        client.force_login(arbitrator)
        address = reverse("n26-campaign-roll-asset", args=[campaign.pk])
        data = {
            "type": str(territory.pk),
            "table": str(selection_table.pk),
            "rolled": "63",
            "count": "1",
            "request_key": str(uuid4()),
        }

        def read():
            response = client.post(address, data, HTTP_HX_REQUEST="true")
            assert response.status_code == 200
            assert 'id="n26-campaign-setup"' in response.content.decode()

        def query_count():
            read()
            with CaptureQueriesContext(connection) as captured:
                read()
            return len(captured)

        with campaign_operation(campaign, actor=arbitrator) as act:
            act.invite(User.objects.create_user("first-invitee"))
        small = query_count()
        with campaign_operation(campaign, actor=arbitrator) as act:
            for index in range(6):
                act.invite(User.objects.create_user(f"more-invitee-{index}"))
        assert query_count() <= small
        assert campaign.campaign_assets.count() == 1

    def test_quantity_generates_unclaimed_results_and_records_each_roll(
        self, client, campaign, territory, selection_table, arbitrator, monkeypatch
    ):
        from uuid import uuid4

        from n26.library.models import Dice

        monkeypatch.setattr(Dice, "roll", lambda dice, rng=None: 34)
        client.force_login(arbitrator)
        key = str(uuid4())
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {"type": str(territory.pk), "count": "3", "request_key": key},
        )
        assert response.status_code == 302
        holdings = campaign.campaign_assets.all()
        assert holdings.count() == 3
        assert all(holding.holder_id is None for holding in holdings)
        events = campaign.events.filter(kind=CampaignEvent.Kind.ASSET_ROLLED)
        assert events.count() == 3
        assert {str(event.batch) for event in events} == {key}
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {"type": str(territory.pk), "count": "3", "request_key": key},
        )
        assert response.status_code == 302
        assert campaign.campaign_assets.count() == 3
        assert events.count() == 3

    def test_manual_roll_cannot_silently_repeat_across_a_batch(
        self, client, campaign, territory, selection_table, arbitrator
    ):
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {"type": str(territory.pk), "count": "3", "rolled": "34"},
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        assert "Set the number to 1 to use your own roll." in response.content.decode()
        document = BeautifulSoup(response.content, "html.parser")
        props = _roll_props(str(document))
        assert props["count"]["value"] == "3"
        assert props["rolled"]["value"] == "34"
        assert props["rolled"]["errors"] == [
            "Set the number to 1 to use your own roll."
        ]
        assert not campaign.campaign_assets.exists()

    def test_invalid_quantity_is_refused_without_a_partial_pool(
        self, client, campaign, territory, selection_table, arbitrator
    ):
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {"type": str(territory.pk), "count": "0"},
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        assert "greater than or equal to 1" in response.content.decode()
        assert not campaign.campaign_assets.exists()

    def test_a_table_gap_does_not_leave_half_the_requested_pool(
        self, client, campaign, territory, selection_table, arbitrator, monkeypatch
    ):
        from n26.library.models import Dice

        rolls = iter([34, 99])
        monkeypatch.setattr(Dice, "roll", lambda dice, rng=None: next(rolls))
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {
                "type": str(territory.pk),
                "count": "2",
                "request_key": _pool_key(client, campaign, territory),
            },
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        assert "covers a roll of 99" in response.content.decode()
        assert not campaign.campaign_assets.exists()
        assert not campaign.events.filter(kind=CampaignEvent.Kind.ASSET_ROLLED).exists()

    def test_the_dialog_suggests_three_per_active_gang(
        self,
        client,
        campaign,
        territory,
        selection_table,
        arbitrator,
        slag_kings,
        wild_cats,
    ):
        client.force_login(arbitrator)
        page = client.get(
            reverse("n26-campaign", args=[campaign.pk]) + f"?roll={territory.pk}",
            HTTP_HX_REQUEST="true",
        ).content.decode()
        (widget,) = re.findall(r'<input[^>]*name="count"[^>]*>', page)
        assert 'value="6"' in widget
        assert "Roll territories" in page
        assert "Add to pool" in page


class TestPoolReads:
    def test_larger_batches_reuse_the_available_table_and_entries(
        self, campaign, selection_table, arbitrator
    ):
        from uuid import uuid4

        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.campaigns import campaign_operation

        def reads(count):
            with CaptureQueriesContext(connection) as captured:
                with campaign_operation(campaign, actor=arbitrator) as op:
                    op.roll_assets(
                        selection_table,
                        count=count,
                        request_key=uuid4(),
                        rolled=None,
                        rng=random.Random(7),
                    )
            return sum(query["sql"].lstrip().startswith("SELECT") for query in captured)

        reads(1)
        assert reads(10) == reads(2)

    def test_a_cleared_quantity_is_required_instead_of_generating_one_asset(
        self, client, campaign, territory, selection_table, arbitrator
    ):
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-campaign-roll-asset", args=[campaign.pk]),
            {"type": str(territory.pk), "count": ""},
            HTTP_HX_REQUEST="true",
        )
        assert response.status_code == 200
        assert "This field is required." in response.content.decode()
        assert not campaign.campaign_assets.exists()


class TestManualPoolPreview:
    def preview(self, client, campaign, selected_table, rolled, **changes):
        return client.get(
            reverse("n26-campaign-preview-pool-roll", args=[campaign.pk]),
            {
                "type": selected_table.asset_type_id,
                "table": selected_table.pk,
                "rolled": rolled,
                **changes,
            },
        )

    def test_preview_matches_the_saved_result_without_creating_assets_or_events(
        self, client, campaign, selection_table, arbitrator
    ):
        client.force_login(arbitrator)
        response = self.preview(client, campaign, selection_table, 34)
        assert response.status_code == 200
        assert response.json() == {"status": "valid", "message": "Corpse Farm"}
        assert not CampaignAsset.objects.filter(campaign=campaign).exists()
        assert not rolled_events(campaign)
        result = roll_asset(campaign, selection_table, rolled=34)
        assert response.json()["message"] == str(result.campaign_asset.asset)

    @pytest.mark.parametrize("value", ["17", "20", "0", "67", "2.5", "e", ""])
    def test_preview_rejects_numbers_the_die_cannot_make(
        self, client, campaign, selection_table, arbitrator, value
    ):
        client.force_login(arbitrator)
        response = self.preview(client, campaign, selection_table, value)
        assert response.json()["status"] == "invalid"
        assert not rolled_events(campaign)

    def test_a_valid_roll_in_a_live_table_gap_creates_no_assets_or_events(
        self, client, campaign, territory, arbitrator
    ):
        table = create_campaign_table(campaign, territory, "Holed", dice="d6")
        add_asset_table_entry(
            table,
            create_asset("Sump", territory, pack=campaign.pack),
            roll_low=1,
            roll_high=3,
        )
        client.force_login(arbitrator)
        before = (campaign.campaign_assets.count(), campaign.events.count())
        response = self.preview(client, campaign, table, 5)
        assert response.status_code == 200
        assert response.json() == {
            "status": "invalid",
            "message": "No result on this table covers a roll of 5.",
        }
        assert (campaign.campaign_assets.count(), campaign.events.count()) == before

    def test_preview_respects_staged_entry_visibility(
        self, client, campaign, selection_table, arbitrator
    ):
        from n26.library.models import Asset

        asset = Asset.objects.get(name="Corpse Farm")
        asset.staged = True
        asset.save(update_fields=["staged"])
        client.force_login(arbitrator)
        assert (
            self.preview(client, campaign, selection_table, 34).json()["status"]
            == "invalid"
        )
        arbitrator.is_staff = True
        arbitrator.save(update_fields=["is_staff"])
        assert (
            self.preview(client, campaign, selection_table, 34).json()["message"]
            == "Corpse Farm"
        )

    def test_preview_requires_the_arbitrator_and_a_table_held_by_the_campaign(
        self, client, campaign, selection_table, arbitrator, territory
    ):
        client.force_login(User.objects.create_user("outsider-preview"))
        assert self.preview(client, campaign, selection_table, 34).status_code == 404
        client.force_login(arbitrator)
        other = create_asset_table(
            "Other", territory, dice="d6", given_by=create_campaign_type("Elsewhere")
        )
        assert self.preview(client, campaign, other, 1).status_code == 404
        assert (
            self.preview(
                client, campaign, selection_table, 34, table="bad-id"
            ).status_code
            == 404
        )
        url = reverse("n26-campaign-preview-pool-roll", args=[campaign.pk])
        assert client.post(url, {}).status_code == 405


class TestTerritorySetupOptions:
    def test_duplicate_avoidance_excludes_held_assets_and_results_in_the_same_batch(
        self, campaign, selection_table, arbitrator, slag_kings
    ):
        from uuid import uuid4

        from n26.core.campaigns import campaign_operation

        membership = campaign.memberships.get(gang=slag_kings)
        with campaign_operation(campaign, actor=arbitrator) as op:
            first = op.roll_asset(selection_table, membership=membership, rolled=34)
        with campaign_operation(campaign, actor=arbitrator) as op:
            results = op.roll_assets(
                selection_table,
                count=17,
                request_key=uuid4(),
                avoid_duplicates=True,
                rng=random.Random(7),
            )
        ids = [result.campaign_asset.asset_id for result in results]
        assert len(ids) == len(set(ids)) == 17
        assert first.campaign_asset.asset_id not in ids
        before = campaign.campaign_assets.count()
        with pytest.raises(Refusal, match="Only 0 different"):
            with campaign_operation(campaign, actor=arbitrator) as op:
                op.roll_assets(
                    selection_table, count=1, request_key=uuid4(), avoid_duplicates=True
                )
        assert campaign.campaign_assets.count() == before

    def test_oversized_duplicate_free_batches_write_nothing_and_can_be_retried(
        self, campaign, selection_table, arbitrator
    ):
        from uuid import uuid4

        from n26.core.campaigns import campaign_operation

        key = uuid4()
        with pytest.raises(Refusal, match="Only 18 different"):
            with campaign_operation(campaign, actor=arbitrator) as op:
                op.roll_assets(
                    selection_table, count=19, request_key=key, avoid_duplicates=True
                )
        assert not campaign.campaign_assets.exists()
        assert not campaign.events.filter(batch=key).exists()
        with campaign_operation(campaign, actor=arbitrator) as op:
            assert (
                len(
                    op.roll_assets(
                        selection_table, count=2, request_key=key, avoid_duplicates=True
                    )
                )
                == 2
            )
        with campaign_operation(campaign, actor=arbitrator) as op:
            assert (
                op.roll_assets(
                    selection_table, count=2, request_key=key, avoid_duplicates=True
                )
                == []
            )

    def test_manual_rolls_are_recorded_without_replacing_duplicate_results(
        self, campaign, selection_table, arbitrator
    ):
        from uuid import uuid4

        from n26.core.campaigns import campaign_operation

        with campaign_operation(campaign, actor=arbitrator) as op:
            first = op.roll_asset(selection_table, rolled=34)
            result = op.roll_assets(
                selection_table,
                count=1,
                request_key=uuid4(),
                rolled=34,
                avoid_duplicates=True,
            )[0]
        assert result.roll == 34
        assert result.campaign_asset.asset_id == first.campaign_asset.asset_id
        assert result.campaign_asset.pk != first.campaign_asset.pk

    def test_pool_allocation_claims_an_existing_asset_and_records_the_starting_receipt(
        self, client, campaign, selection_table, arbitrator, slag_kings, territory
    ):
        from n26.core.campaigns import campaign_operation, starting_asset_types_received

        with campaign_operation(campaign, actor=arbitrator) as op:
            asset = op.roll_asset(selection_table, rolled=34).campaign_asset
            op.set_starting_from_pool(True)
        client.force_login(arbitrator)
        data = {
            "type": str(territory.pk),
            "table": str(selection_table.pk),
            "rolled": "34",
        }
        url = reverse("n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk])
        assert client.post(url, data).status_code == 302
        asset.refresh_from_db()
        membership = campaign.memberships.get(gang=slag_kings)
        assert asset.holder_id == membership.pk
        assert campaign.campaign_assets.count() == 1
        assert (
            territory.pk
            in starting_asset_types_received(campaign, [membership])[membership.pk]
        )
        assert client.post(url, data).status_code == 302
        assert campaign.campaign_assets.count() == 1
        assert_reconciled(slag_kings)

    def test_a_house_table_without_pool_matches_stays_available_but_refuses_allocation(
        self,
        client,
        campaign,
        selection_table,
        arbitrator,
        slag_kings,
        territory,
        journal,
    ):
        from n26.core.campaigns import campaign_operation

        with campaign_operation(campaign, actor=arbitrator) as op:
            op.roll_asset(selection_table, rolled=34)
            op.set_starting_from_pool(True)
        client.force_login(arbitrator)
        url = reverse("n26-campaign", args=[campaign.pk])
        body = client.get(
            url, {"starting": str(slag_kings.pk), "type": str(territory.pk)}
        ).content.decode()
        props = _roll_props(body)
        counts = {table["value"]: table["availableCount"] for table in props["tables"]}
        assert counts[str(journal.pk)] == 0
        assert counts[str(selection_table.pk)] == 1
        assert props["allocating"] is True
        response = client.post(
            reverse("n26-campaign-roll-starting", args=[campaign.pk, slag_kings.pk]),
            {"type": str(territory.pk), "table": str(journal.pk)},
            HTTP_HX_REQUEST="true",
        )
        assert "from this table are available in the pool" in response.content.decode()
        assert campaign.campaign_assets.count() == 1
        assert not campaign.campaign_assets.filter(holder__isnull=False).exists()

    def test_manual_allocation_cannot_create_a_missing_pool_result(
        self, campaign, selection_table, arbitrator, slag_kings
    ):
        from n26.core.campaigns import campaign_operation

        with campaign_operation(campaign, actor=arbitrator) as op:
            op.roll_asset(selection_table, rolled=34)
            op.set_starting_from_pool(True)
        with pytest.raises(Refusal, match="No unclaimed"):
            with campaign_operation(campaign, actor=arbitrator) as op:
                op.roll_asset(
                    selection_table,
                    membership=campaign.memberships.get(gang=slag_kings),
                    rolled=11,
                )
        assert campaign.campaign_assets.count() == 1

    def test_editing_the_campaign_persists_the_pool_setting_and_logs_the_change(
        self, client, campaign, arbitrator
    ):
        client.force_login(arbitrator)
        response = client.post(
            reverse("n26-edit-campaign", args=[campaign.pk]),
            {
                "name": campaign.name,
                "budget": "1000",
                "summary": "",
                "starting_from_pool": "on",
            },
        )
        assert response.status_code == 302
        campaign.refresh_from_db()
        assert campaign.starting_from_pool is True
        assert any(
            "starting territories: from the unclaimed pool" in line
            for line in sentences(campaign_history(campaign))
        )

    def test_the_setup_hint_counts_active_gangs_and_outstanding_starting_rolls(
        self,
        client,
        campaign,
        arbitrator,
        slag_kings,
        wild_cats,
        territory,
        selection_table,
    ):
        from n26.core.campaigns import campaign_operation

        client.force_login(arbitrator)
        url = reverse("n26-campaign", args=[campaign.pk])
        assert (
            "Setup: 6 unclaimed + 2 starting territories. 2 still to roll."
            in client.get(url).content.decode()
        )
        with campaign_operation(campaign, actor=arbitrator) as op:
            op.roll_asset(
                selection_table,
                membership=campaign.memberships.get(gang=slag_kings),
                rolled=34,
            )
        assert (
            "Setup: 6 unclaimed + 2 starting territories. 1 still to roll."
            in client.get(url).content.decode()
        )


def test_allocation_dialog_reads_stay_flat_as_the_unclaimed_pool_grows(
    client, campaign, arbitrator, slag_kings, selection_table, territory
):
    from n26.core.campaigns import campaign_operation

    client.force_login(arbitrator)
    url = reverse("n26-campaign", args=[campaign.pk])
    query = {"starting": str(slag_kings.pk), "type": str(territory.pk)}
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.set_starting_from_pool(True)
        op.roll_asset(selection_table, rolled=34)
    client.get(url, query, HTTP_HX_REQUEST="true")
    with CaptureQueriesContext(connection) as few:
        first = client.get(url, query, HTTP_HX_REQUEST="true")
    with campaign_operation(campaign, actor=arbitrator) as op:
        for _ in range(9):
            op.roll_asset(selection_table, rolled=34)
    client.get(url, query, HTTP_HX_REQUEST="true")
    with CaptureQueriesContext(connection) as many:
        second = client.get(url, query, HTTP_HX_REQUEST="true")
    assert first.status_code == second.status_code == 200
    assert _roll_props(second.content.decode())["tables"][0]["availableCount"] == 10
    assert len(many) <= len(few)


@pytest.mark.parametrize("label", ["territory", "TERRITORY"])
def test_custom_asset_labels_keep_their_additional_starting_roll(
    client, arbitrator, goliath, label
):
    from n26.core.campaigns import campaign_operation
    from n26.library.authoring import add_asset_type

    campaign_type = create_campaign_type("Custom campaign")
    asset_type = add_asset_type(campaign_type, label, "pooled")
    table = create_asset_table("Custom territory table", asset_type, dice="d6")
    asset = create_asset("Outpost", asset_type)
    add_asset_table_entry(table, asset, roll_low=1, roll_high=6)
    campaign = found_campaign("Custom starting rolls", campaign_type, owner=arbitrator)
    gang = found_gang("Slag Kings", goliath, owner=arbitrator)
    join_campaign(gang, campaign)
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.set_starting_from_pool(True)
    client.force_login(arbitrator)
    body = client.get(
        reverse("n26-campaign", args=[campaign.pk]),
        {"starting": str(gang.pk), "type": str(asset_type.pk)},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    assert _roll_props(body)["allocating"] is False
    assert "Roll starting territory for Slag Kings" in body
    response = client.post(
        reverse("n26-campaign-roll-starting", args=[campaign.pk, gang.pk]),
        {"type": str(asset_type.pk), "table": str(table.pk), "rolled": "1"},
    )
    assert response.status_code == 302
    holding = campaign.campaign_assets.get()
    assert holding.asset_id == asset.pk
    assert holding.holder.gang_id == gang.pk


def test_multiple_table_bands_count_each_matching_pool_holding_once(
    client, campaign, arbitrator, goliath, territory
):
    from n26.core.campaigns import campaign_operation

    table = create_asset_table("Repeated territory bands", territory, dice="d6")
    asset = create_asset("Outpost", territory)
    add_asset_table_entry(table, asset, position=0, roll_low=1, roll_high=3)
    add_asset_table_entry(table, asset, position=1, roll_low=4, roll_high=6)
    gang = found_gang("Slag Kings", goliath, owner=arbitrator)
    join_campaign(gang, campaign)
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.roll_asset(table, rolled=1)
        op.roll_asset(table, rolled=4)
        op.set_starting_from_pool(True)
    client.force_login(arbitrator)
    body = client.get(
        reverse("n26-campaign", args=[campaign.pk]),
        {"starting": str(gang.pk), "type": str(territory.pk)},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    props = _roll_props(body)
    counts = {option["value"]: option["availableCount"] for option in props["tables"]}
    assert counts[str(table.pk)] == 2


def test_the_pool_allocation_hint_labels_the_target_instead_of_claiming_inventory(
    client, campaign, arbitrator, slag_kings, wild_cats, selection_table
):
    from n26.core.campaigns import campaign_operation

    with campaign_operation(campaign, actor=arbitrator) as op:
        op.set_starting_from_pool(True)
    client.force_login(arbitrator)
    page = reverse("n26-campaign", args=[campaign.pk])
    body = client.get(page).content.decode()
    assert (
        "Suggested pool: 6 territories. 2 starting territories still to allocate."
        in body
    )
    assert not campaign.campaign_assets.exists()
    with campaign_operation(campaign, actor=arbitrator) as op:
        asset = op.roll_asset(selection_table, rolled=34).campaign_asset
        op.assign(asset, campaign.memberships.get(gang=slag_kings))
    body = client.get(page).content.decode()
    assert (
        "Suggested pool: 6 territories. 1 starting territory still to allocate." in body
    )


@pytest.mark.parametrize("band", [None, (11, 16)])
def test_allocation_counts_only_pool_assets_a_table_roll_can_reach(
    client, campaign, arbitrator, goliath, territory, band
):
    from n26.core.campaigns import campaign_operation

    table = create_asset_table("Unreachable pool matches", territory, dice="d6")
    asset = create_asset("Outpost", territory)
    if band is None:
        add_asset_table_entry(table, asset)
    else:
        add_asset_table_entry(table, asset, roll_low=band[0], roll_high=band[1])
    gang = found_gang("Slag Kings", goliath, owner=arbitrator)
    join_campaign(gang, campaign)
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.add_asset(asset)
        op.set_starting_from_pool(True)
    client.force_login(arbitrator)
    body = client.get(
        reverse("n26-campaign", args=[campaign.pk]),
        {"starting": str(gang.pk), "type": str(territory.pk)},
        HTTP_HX_REQUEST="true",
    ).content.decode()
    counts = {
        option["value"]: option["availableCount"]
        for option in _roll_props(body)["tables"]
    }
    assert counts[str(table.pk)] == 0
    response = client.post(
        reverse("n26-campaign-roll-starting", args=[campaign.pk, gang.pk]),
        {"type": str(territory.pk), "table": str(table.pk)},
        HTTP_HX_REQUEST="true",
    )
    assert (
        "No unclaimed territories from this table are available in the pool."
        in response.content.decode()
    )
    assert campaign.campaign_assets.count() == 1
    assert not campaign.campaign_assets.filter(holder__isnull=False).exists()


KEY = "46ebdbaa-4618-45b6-8d27-e25ca7c2b200"


def json_post(client, url, data):
    return client.post(url, data, HTTP_ACCEPT="application/json")


class TestTableCommands:
    def test_json_open_tables_saves_once_and_replays(
        self, client, campaign, journal, arbitrator, endpoint_result
    ):
        client.force_login(arbitrator)
        address = reverse("n26-campaign-tables", args=[campaign.pk])
        data = {"open": [str(journal.pk)], "request_key": KEY}
        saved = endpoint_result(json_post(client, address, data))
        assert saved["nextUrl"] == address
        assert journal in tables_in_play(campaign)
        assert campaign.events.filter(kind=CampaignEvent.Kind.TABLE_OPENED).count() == 1
        replay = endpoint_result(json_post(client, address, data))
        assert replay["nextUrl"] == address
        assert campaign.events.filter(kind=CampaignEvent.Kind.TABLE_OPENED).count() == 1
        assert TableCommandReceipt.objects.filter(campaign=campaign).count() == 1

    def test_json_create_table_saves_once_and_replays(
        self, client, campaign, territory, arbitrator, endpoint_result
    ):
        client.force_login(arbitrator)
        address = reverse("n26-campaign-new-table", args=[campaign.pk])
        data = {
            "asset_type": str(territory.pk),
            "name": "Dust Falls Turf",
            "dice": "d3",
            "request_key": KEY,
        }
        saved = endpoint_result(json_post(client, address, data))
        table = AssetTable.objects.get(name="Dust Falls Turf")
        assert saved["nextUrl"] == reverse(
            "n26-campaign-table", args=[campaign.pk, table.pk]
        )
        replay = endpoint_result(json_post(client, address, data))
        assert replay["nextUrl"] == saved["nextUrl"]
        assert AssetTable.objects.filter(name="Dust Falls Turf").count() == 1

    def test_a_changed_create_does_not_replace_the_saved_table(
        self, client, campaign, territory, arbitrator
    ):
        client.force_login(arbitrator)
        address = reverse("n26-campaign-new-table", args=[campaign.pk])
        data = {
            "asset_type": str(territory.pk),
            "name": "Dust Falls Turf",
            "dice": "d3",
            "request_key": KEY,
        }
        assert json_post(client, address, data).status_code == 200
        changed = json_post(client, address, {**data, "name": "Other Turf"})
        assert changed.status_code == 409
        assert not AssetTable.objects.filter(name="Other Turf").exists()
        assert AssetTable.objects.filter(name="Dust Falls Turf").count() == 1

    def test_json_add_table_entry_saves_once_and_replays(
        self, client, campaign, territory, arbitrator, endpoint_result
    ):
        client.force_login(arbitrator)
        created = client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Dust Falls Turf", "dice": "d3"},
        )
        table = AssetTable.objects.get(name="Dust Falls Turf")
        assert created["Location"].endswith(
            reverse("n26-campaign-table", args=[campaign.pk, table.pk])
        )
        ruins = _holding_assets(campaign).get(name="Old Ruins")
        data = {
            "asset": str(ruins.pk),
            "roll_low": "1",
            "roll_high": "3",
            "request_key": KEY,
        }
        before = island_props(client.get(created["Location"]), "campaign-table")
        data["revision"] = before["values"]["revision"]
        saved = endpoint_result(json_post(client, created["Location"], data))
        assert saved["page"]["rows"][0]["label"] == "Old Ruins"
        assert saved["page"]["coverage"]["tone"] == "success"
        assert saved["requestKey"] == KEY
        assert table.entries.count() == 1
        endpoint_result(json_post(client, created["Location"], data))
        assert table.entries.count() == 1

    def test_a_retry_returns_the_saved_row_after_the_asset_is_archived(
        self, client, campaign, territory, arbitrator
    ):
        client.force_login(arbitrator)
        created = client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Dust Falls Turf", "dice": "d3"},
        )
        table = AssetTable.objects.get(name="Dust Falls Turf")
        ruins = _holding_assets(campaign).get(name="Old Ruins")
        data = {
            "asset": str(ruins.pk),
            "roll_low": "1",
            "roll_high": "3",
            "request_key": KEY,
        }
        assert json_post(client, created["Location"], data).status_code == 200
        ruins.archived = True
        ruins.save(update_fields=["archived"])
        replay = json_post(client, created["Location"], data)
        assert replay.status_code == 200
        assert replay.json()["nextUrl"] == created["Location"]
        assert table.entries.count() == 1

    def test_the_same_add_key_on_another_table_is_refused(
        self, client, campaign, territory, arbitrator
    ):
        client.force_login(arbitrator)
        first = client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Dust Falls Turf", "dice": "d3"},
        )
        second = client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Other Turf", "dice": "d3"},
        )
        ruins = _holding_assets(campaign).get(name="Old Ruins")
        data = {
            "asset": str(ruins.pk),
            "roll_low": "1",
            "roll_high": "3",
            "request_key": KEY,
        }
        assert json_post(client, first["Location"], data).status_code == 200
        refused = json_post(client, second["Location"], data)
        assert refused.status_code == 409
        other = AssetTable.objects.get(name="Other Turf")
        assert other.entries.count() == 0
        assert AssetTable.objects.get(name="Dust Falls Turf").entries.count() == 1

    def test_each_table_keeps_its_own_recovery_key(
        self, client, campaign, territory, arbitrator
    ):
        client.force_login(arbitrator)
        client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Dust Falls Turf", "dice": "d3"},
        )
        client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Other Turf", "dice": "d3"},
        )
        first = AssetTable.objects.get(name="Dust Falls Turf")
        second = AssetTable.objects.get(name="Other Turf")
        first_props = island_props(
            client.get(reverse("n26-campaign-table", args=[campaign.pk, first.pk])),
            "campaign-table",
        )
        second_props = island_props(
            client.get(reverse("n26-campaign-table", args=[campaign.pk, second.pk])),
            "campaign-table",
        )
        assert str(first.pk) in first_props["recoveryKey"]
        assert str(second.pk) in second_props["recoveryKey"]
        assert first_props["recoveryKey"] != second_props["recoveryKey"]

    def test_a_retry_returns_the_saved_open_after_the_table_is_archived(
        self, client, campaign, journal, arbitrator
    ):
        client.force_login(arbitrator)
        address = reverse("n26-campaign-tables", args=[campaign.pk])
        data = {"open": [str(journal.pk)], "request_key": KEY}
        assert json_post(client, address, data).status_code == 200
        journal.archived = True
        journal.save(update_fields=["archived"])
        replay = json_post(client, address, data)
        assert replay.status_code == 200
        assert replay.json()["nextUrl"] == address
        assert campaign.events.filter(kind=CampaignEvent.Kind.TABLE_OPENED).count() == 1

    def test_json_remove_table_entry_saves_once_and_replays(
        self, client, campaign, territory, arbitrator, endpoint_result
    ):
        client.force_login(arbitrator)
        client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Dust Falls Turf", "dice": "d3"},
        )
        table = AssetTable.objects.get(name="Dust Falls Turf")
        ruins = _holding_assets(campaign).get(name="Old Ruins")
        client.post(
            reverse("n26-campaign-table", args=[campaign.pk, table.pk]),
            {"asset": str(ruins.pk), "roll_low": "1", "roll_high": "3"},
        )
        entry = table.entries.get()
        address = reverse(
            "n26-campaign-table-entry-remove",
            args=[campaign.pk, table.pk, entry.pk],
        )
        before = island_props(
            client.get(reverse("n26-campaign-table", args=[campaign.pk, table.pk])),
            "campaign-table",
        )
        data = {"request_key": KEY, "revision": before["values"]["revision"]}
        saved = endpoint_result(json_post(client, address, data))
        assert saved["requestKey"] == KEY
        assert saved["page"]["rows"] == []
        assert saved["page"]["coverage"]["nextRoll"] == 1
        assert not AssetTableEntry.objects.filter(pk=entry.pk).exists()
        endpoint_result(json_post(client, address, data))
        assert TableCommandReceipt.objects.filter(campaign=campaign).count() == 1

    def test_a_json_save_without_a_request_key_writes_nothing(
        self, client, campaign, territory, arbitrator
    ):
        client.force_login(arbitrator)
        response = json_post(
            client,
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {
                "asset_type": str(territory.pk),
                "name": "Dust Falls Turf",
                "dice": "d3",
            },
        )
        assert response.status_code == 422
        assert not AssetTable.objects.filter(name="Dust Falls Turf").exists()

    def test_an_empty_json_post_is_not_reported_as_saved(
        self, client, campaign, territory, arbitrator
    ):
        client.force_login(arbitrator)
        created = client.post(
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            {"asset_type": str(territory.pk), "name": "Dust Falls Turf", "dice": "d3"},
        )
        for address in (
            reverse("n26-campaign-new-table", args=[campaign.pk]),
            created["Location"],
        ):
            response = json_post(client, address, {})
            assert response.status_code == 422
            body = response.json()
            assert body["errors"]
            assert "nextUrl" not in body
        assert AssetTable.objects.filter(name="Dust Falls Turf").count() == 1

    def test_a_signed_out_json_post_asks_for_sign_in(self, client, campaign):
        response = json_post(
            client, reverse("n26-campaign-tables", args=[campaign.pk]), {}
        )
        assert response.status_code == 401
        assert response.json()["error"] == "Sign in again to save this change."
        assert (
            client.get(reverse("n26-campaign-tables", args=[campaign.pk])).status_code
            == 302
        )


@pytest.fixture
def editor(client, campaign, territory, arbitrator):
    client.force_login(arbitrator)
    table = create_campaign_table(campaign, territory, "South docks", dice="d6")
    url = reverse("n26-campaign-table", args=[campaign.pk, table.pk])
    page = island_props(client.get(url), "campaign-table")
    return table, url, page


def table_add(page, low, high="", *, index=0):
    return {
        **page["values"],
        "asset": page["assets"][index]["value"],
        "roll_low": str(low),
        "roll_high": str(high),
    }


def table_remove(page, index=0):
    row = page["rows"][index]
    return row["removeHref"], {
        "request_key": row["requestKey"],
        "revision": page["values"]["revision"],
    }


def test_live_entries_show_gaps_overlaps_and_fresh_retries(client, editor, campaign):
    from django.contrib.messages import get_messages

    table, url, page = editor
    response = client.get(url, HTTP_ACCEPT="application/json")
    assert "Accept" in response["Vary"] and "no-store" in response["Cache-Control"]
    assert response.json()["values"]["revision"] == page["values"]["revision"]
    assert page["coverage"]["nextRoll"] == 1
    first = table_add(page, 1, 3)
    added = json_post(client, url, first)
    assert added.status_code == 200 and not list(get_messages(added.wsgi_request))
    assert "nextUrl" not in added.json()
    page = added.json()["page"]
    assert page["values"]["request_key"] != first["request_key"]
    assert page["coverage"]["nextRoll"] == 4
    assert page["coverage"]["summary"] == "3 of 6 rolls covered. No result for 4, 5, 6."
    assert page["rows"][0]["band"] == "1-3"

    second = table_add(page, 3, 6, index=1)
    page = json_post(client, url, second).json()["page"]
    assert len(page["rows"]) == 2
    assert page["coverage"]["tone"] == "warning"
    assert "3 is claimed" in page["coverage"]["lines"][0]
    replay = json_post(client, url, first).json()
    assert replay["requestKey"] == first["request_key"]
    assert len(replay["page"]["rows"]) == 2
    assert table.entries.count() == 2

    remove = table_remove(page, 1)
    page = json_post(client, *remove).json()["page"]
    assert len(page["rows"]) == 1
    assert page["coverage"]["nextRoll"] == 4
    page = json_post(client, url, table_add(page, 4, 6, index=1)).json()["page"]
    assert page["coverage"]["tone"] == "success"
    assert page["coverage"]["nextRoll"] is None
    replay = json_post(client, *remove)
    assert len(replay.json()["page"]["rows"]) == 2
    assert replay.json()["page"]["coverage"]["tone"] == "success"
    assert TableCommandReceipt.objects.filter(campaign=campaign).count() == 4


def test_latest_table_is_returned_for_both_stale_commands(client, editor):
    table, url, page = editor
    older = json_post(client, url, table_add(page, 1)).json()["page"]
    remove = table_remove(older)
    competing = client.get(url, HTTP_ACCEPT="application/json").json()
    current = json_post(client, url, table_add(competing, 2)).json()["page"]
    for address, data in [(url, table_add(older, 3)), remove]:
        result = json_post(client, address, data)
        assert result.status_code == 409
        assert result.json()["errors"]["__all__"]
        assert (
            result.json()["page"]["values"]["revision"] == current["values"]["revision"]
        )
    assert table.entries.count() == 2
    assert json_post(client, *table_remove(current)).status_code == 200
    gone = json_post(client, *remove)
    assert gone.status_code == 409 and len(gone.json()["page"]["rows"]) == 1


@pytest.mark.parametrize(
    "fields,expected",
    [
        ({"asset": ""}, "asset"),
        ({"roll_low": "7"}, "roll_low"),
        ({"roll_low": "", "roll_high": "4"}, "roll_low"),
        ({"roll_low": "3", "roll_high": "2"}, "roll_high"),
        ({"roll_high": "9"}, "roll_high"),
    ],
)
def test_roll_validation_is_attached_to_the_repairable_field(
    client, editor, fields, expected
):
    table, url, page = editor
    data = table_add(page, 1)
    failed = json_post(client, url, {**data, **fields})
    assert failed.status_code == 422 and list(failed.json()["errors"]) == [expected]
    assert failed.json()["requestKey"] == data["request_key"]
    assert failed.json()["recorded"] is True
    assert (
        json_post(client, url, {**data, **fields}).json()["errors"]
        == failed.json()["errors"]
    )
    assert json_post(client, url, data).status_code == 409
    current = failed.json()["page"]["values"]
    assert current["revision"] == page["values"]["revision"]
    assert current["request_key"] != data["request_key"]
    assert not table.entries.exists()
    data["request_key"] = current["request_key"]
    assert json_post(client, url, data).status_code == 200
    changed = json_post(client, url, {**data, "roll_low": "2"})
    assert changed.status_code == 409
    assert table.entries.get().roll_low == 1


def test_table_ownership_is_required_to_read_write_and_replay(client, editor, owner):
    table, url, page = editor
    data = table_add(page, 1)
    saved = json_post(client, url, data).json()["page"]
    client.force_login(owner)
    assert client.get(url, HTTP_ACCEPT="application/json").status_code == 404
    assert json_post(client, url, data).status_code == 404
    assert json_post(client, *table_remove(saved)).status_code == 404
    client.logout()
    assert json_post(client, url, data).status_code == 401
    assert json_post(client, *table_remove(saved)).status_code == 401
    assert table.entries.count() == 1


def test_a_plain_list_stays_unrolled_and_offers_repeated_assets(
    client, campaign, territory, arbitrator
):
    client.force_login(arbitrator)
    table = create_campaign_table(campaign, territory, "Plain list")
    url = reverse("n26-campaign-table", args=[campaign.pk, table.pk])
    page = client.get(url, HTTP_ACCEPT="application/json").json()
    for amount in [1, 2]:
        assert not page["rolled"] and "roll_low" not in page["values"]
        data = {**page["values"], "asset": page["assets"][0]["value"]}
        page = json_post(client, url, data).json()["page"]
        assert page["coverage"] is None and len(page["rows"]) == amount
    assert table.entries.count() == 2


def test_live_table_query_count_does_not_grow_per_row(client, editor):
    table, url, page = editor

    def add(page, low):
        with CaptureQueriesContext(connection) as queries:
            result = json_post(client, url, table_add(page, low))
            assert result.status_code == 200
        return len(queries), result.json()["page"]

    _, page = add(page, 1)
    small, page = add(page, 2)
    for roll in [3, 4, 5]:
        _, page = add(page, roll)
    large, page = add(page, 6)
    assert table.entries.count() == 6 and len(page["rows"]) == 6
    assert large <= small


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("duplicate", [False, True])
def test_simultaneous_table_adds_replay_or_show_a_conflict(
    client, editor, arbitrator, duplicate
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections
    from django.test import Client

    table, url, page = editor
    first = table_add(page, 2)
    second = (
        first
        if duplicate
        else table_add(client.get(url, HTTP_ACCEPT="application/json").json(), 4)
    )
    ready = Barrier(2, timeout=15)

    def save(data):
        close_old_connections()
        try:
            browser = Client()
            browser.force_login(User.objects.get(pk=arbitrator.pk))
            ready.wait()
            return json_post(browser, url, data).status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(save, [first, second]))
    assert sorted(statuses) == ([200, 200] if duplicate else [200, 409])
    assert table.entries.count() == 1
    assert TableCommandReceipt.objects.count() == (1 if duplicate else 2)


def test_a_stale_add_stays_rejected_when_another_editor_undoes_the_change(
    client, editor
):
    table, url, page = editor
    old = table_add(page, 2)
    other = client.get(url, HTTP_ACCEPT="application/json").json()
    changed = json_post(client, url, table_add(other, 1)).json()["page"]
    refused = json_post(client, url, old)
    assert refused.status_code == 409 and refused.json()["recorded"]
    restored = json_post(client, *table_remove(changed)).json()["page"]
    assert restored["values"]["revision"] == page["values"]["revision"]
    assert json_post(client, url, old).status_code == 409
    assert not table.entries.exists()
    assert json_post(client, url, table_add(restored, 2)).status_code == 200
    assert table.entries.get().roll_low == 2
