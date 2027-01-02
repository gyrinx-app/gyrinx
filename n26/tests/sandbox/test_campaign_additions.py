"""Campaign additions and holding transfers remain local to one campaign.

A transfer writes LOST and GAINED journal events for the two gangs with one
batch identifier. The campaign history groups them into a single transfer.

Arbitrator-created asset types, assets, counters and labels belong to the
campaign's pack and additions type. Built-in propagation delivers new counters,
labels and possessions to existing member gangs. New members receive them
on joining. Display additions in the campaign's asset tables and gang columns.
See design/campaign-assets.md.
"""

import json
from uuid import uuid4

import pytest
from bs4 import BeautifulSoup
from django.apps import apps
from django.contrib.auth.models import User
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core.history import build, campaign_history
from n26.core.models import CampaignAsset, CampaignEvent, LedgerEvent
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.core.render import render_campaign, render_gang
from n26.flags import BUILT_IN_PROPAGATION
from n26.library.authoring import (
    add_asset_type,
    add_built_in,
    create_asset,
    create_campaign_type,
    create_counter,
    create_pack,
    create_pickable,
    create_picklist,
    create_slot,
    create_slot_type,
)
from n26.library.core_campaign import seed_core_campaign
from n26.library.forms import cross_pack_refusal
from n26.library.models import (
    Asset,
    AssetType,
    CampaignType,
    Counter,
    Modifier,
    Pickable,
    Slot,
    SlotType,
)
from n26.library.staged import staged_count, staged_rows
from n26.tests.sandbox.actions import (
    add_asset,
    add_campaign_asset_type,
    add_campaign_counter,
    add_campaign_label,
    assign_asset,
    choose,
    create_campaign_asset,
    found_campaign,
    found_gang,
    join_campaign,
    transfer_asset,
    unassign_asset,
)
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def arbitrator():
    return User.objects.create_user("arbitrator")


@pytest.fixture
def player():
    return User.objects.create_user("player")


@pytest.fixture
def core(default_pack):
    seed_core_campaign(apps)
    return CampaignType.objects.get(name="Territory campaign")


@pytest.fixture
def old_ruins(core):
    territory = core.asset_types.get(label_singular="Territory")
    return create_asset("Old Ruins", territory, income=30)


@pytest.fixture
def campaign(arbitrator, core):
    return found_campaign("Dust Falls", core, owner=arbitrator, budget=1000)


@pytest.fixture
def gang(gang_type, player, campaign):
    gang = found_gang("The Ashen Choir", gang_type, owner=player)
    join_campaign(gang, campaign)
    return gang


@pytest.fixture
def rival(gang_type, campaign):
    gang = found_gang("The Rust Kings", gang_type, owner=User.objects.create_user("r"))
    join_campaign(gang, campaign)
    return gang


@pytest.fixture
def campaign_asset(campaign, old_ruins, gang):
    """Old Ruins in the campaign, held by the player's gang."""
    return assign_asset(add_asset(campaign, old_ruins), gang)


@pytest.fixture
def propagating(db):
    """Enable delivery of built-in propagation tasks."""
    return FeatureFlag.objects.create(
        slug=BUILT_IN_PROPAGATION,
        name="Built-in propagation",
        availability=Availability.EVERYONE,
    )


def sentences(acts):
    return ["".join(span.text for span in act.spans) for act in acts]


def holding_events(gang):
    return list(
        LedgerEvent.objects.filter(gang=gang, campaign_asset__isnull=False).order_by(
            "created"
        )
    )


def readings(gang):
    """Read the gang sheet's campaign counters by name."""
    return {line.name: line.value for line in render_gang(gang).campaign.counters}


class TestTransfer:
    """Change a campaign asset's holder and journal the loss and gain on the two gangs."""

    def test_the_holder_changes(self, campaign_asset, gang, rival):
        moved = transfer_asset(campaign_asset, rival)
        assert moved.holder.gang == rival
        assert not gang.assignments.filter(asset=campaign_asset.asset).exists()
        assert not rival.assignments.filter(asset=campaign_asset.asset).exists()

    def test_each_gang_gets_its_record(self, campaign_asset, gang, rival, campaign):
        transfer_asset(campaign_asset, rival)
        (gained, lost) = holding_events(gang)
        assert (gained.kind, lost.kind) == (
            LedgerEvent.Kind.GAINED,
            LedgerEvent.Kind.LOST,
        )
        (received,) = holding_events(rival)
        assert received.kind == LedgerEvent.Kind.GAINED
        # Use the same batch identifier for both sides of the transfer.
        assert lost.batch == received.batch
        for event in (lost, received):
            assert event.campaign == campaign
            assert event.campaign_asset == campaign_asset
            assert event.assignment is None
            assert (event.credits_delta, event.rating_delta) == (0, 0)
        assert_reconciled(gang)
        assert_reconciled(rival)

    def test_both_histories_and_the_log_read_plainly(
        self, campaign_asset, gang, rival, campaign
    ):
        """Record each gang's loss or gain and count their paired events once in the campaign history."""
        from n26.core.history import campaign_history_size

        before = campaign_history_size(campaign)
        transfer_asset(campaign_asset, rival)
        assert sentences(build(gang))[-1] == "lost the territory Old Ruins"
        assert sentences(build(rival))[-1] == "gained the territory Old Ruins"
        acts = campaign_history(campaign)
        assert sentences(acts)[-1] == (
            "Old Ruins went from The Ashen Choir to The Rust Kings"
        )
        assert acts[-1].gang_name == ""
        assert acts[-1].actor == ""
        assert len(acts) == before + 1
        assert campaign_history_size(campaign) == before + 1

    def test_the_holding_moves_with_the_asset(self, campaign_asset, gang, rival):
        assert [line.name for line in render_gang(gang).campaign.holdings] == [
            "Old Ruins"
        ]
        transfer_asset(campaign_asset, rival)
        assert render_gang(gang).campaign.holdings == []
        assert [line.name for line in render_gang(rival).campaign.holdings] == [
            "Old Ruins"
        ]

    def test_an_asset_nobody_holds_cannot_be_handed_over(
        self, campaign, old_ruins, rival
    ):
        unclaimed = add_asset(campaign, old_ruins)
        with pytest.raises(Refusal, match="not held by any gang"):
            transfer_asset(unclaimed, rival)

    def test_handing_an_asset_to_the_gang_holding_it_is_refused(
        self, campaign_asset, gang
    ):
        with pytest.raises(Refusal, match="already holds"):
            transfer_asset(campaign_asset, gang)
        assert holding_events(gang)[-1].kind == LedgerEvent.Kind.GAINED

    def test_a_gang_outside_the_campaign_is_a_callers_mistake(
        self, campaign_asset, gang_type, arbitrator, core
    ):
        other = found_campaign("Elsewhere", core, owner=arbitrator)
        stranger = found_gang("Strangers", gang_type, owner=arbitrator)
        membership = join_campaign(stranger, other)
        from n26.core.campaigns import campaign_operation

        with pytest.raises(ValueError):
            with campaign_operation(campaign_asset.campaign, actor=arbitrator) as act:
                act.transfer(campaign_asset, membership)


class TestActingForAHolderThatChanged:
    """Reject holder-owner commands if the asset changed hands after the page loaded.

    Arbitrator commands can operate on the current holder without the former
    holder check. An owner who no longer holds the asset cannot open its command page.
    """

    def test_the_owners_hand_over_is_refused(self, campaign_asset, gang, rival):
        from n26.core.campaigns import campaign_operation

        was_held_by = campaign_asset.holder_id
        transfer_asset(campaign_asset, rival)
        third = found_gang(
            "Third", gang.gang_type, owner=User.objects.create_user("third")
        )
        third_membership = join_campaign(third, campaign_asset.campaign)
        with pytest.raises(Refusal, match="is now held by The Rust Kings"):
            with campaign_operation(campaign_asset.campaign, actor=gang.owner) as act:
                act.transfer(campaign_asset, third_membership, by_holder=was_held_by)
        with pytest.raises(Refusal, match="is now held by The Rust Kings"):
            with campaign_operation(campaign_asset.campaign, actor=gang.owner) as act:
                act.unassign(campaign_asset, by_holder=was_held_by)
        campaign_asset.refresh_from_db()
        assert campaign_asset.holder.gang == rival

    def test_the_arbitrator_is_not_held_to_the_holder_they_read(
        self, campaign_asset, gang, rival
    ):
        transfer_asset(campaign_asset, rival)
        assert unassign_asset(campaign_asset).holder is None

    def test_the_page_refuses_the_owners_stale_post(
        self, client, campaign_asset, gang, rival
    ):
        client.force_login(gang.owner)
        address = reverse(
            "n26-campaign-asset-unassign",
            args=[campaign_asset.campaign_id, campaign_asset.pk],
        )
        assert client.get(address).status_code == 200
        transfer_asset(campaign_asset, rival)
        # The former holder's owner no longer has access to the command page.
        assert client.post(address, follow=True).status_code == 404
        campaign_asset.refresh_from_db()
        assert campaign_asset.holder.gang == rival


class TestTransferOnThePage:
    """Offer Transfer to the arbitrator and Hand over to the holding gang's owner."""

    def address(self, campaign_asset):
        return reverse(
            "n26-campaign-asset-transfer",
            args=[campaign_asset.campaign_id, campaign_asset.pk],
        )

    def test_the_arbitrator_sees_transfer(
        self, client, campaign_asset, campaign, rival
    ):
        client.force_login(campaign.owner)
        body = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        assert self.address(campaign_asset) in body
        assert "Transfer" in body
        assert "Hand over" not in body

    def test_the_holding_gangs_owner_sees_hand_over(
        self, client, campaign_asset, gang, campaign
    ):
        client.force_login(gang.owner)
        body = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        assert self.address(campaign_asset) in body
        assert "Hand over" in body

    def test_another_player_sees_neither(self, client, campaign_asset, rival, campaign):
        client.force_login(rival.owner)
        body = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        assert self.address(campaign_asset) not in body
        assert client.get(self.address(campaign_asset)).status_code == 404

    def test_the_form_offers_every_other_gang(
        self, client, campaign_asset, gang, rival
    ):
        from n26.tests.fixtures import island_props

        client.force_login(gang.owner)
        response = client.get(self.address(campaign_asset))
        props = island_props(response.content, "asset-gang")
        assert props["presentation"] == "page"
        assert props["title"] == "Hand over Old Ruins"
        assert props["heldBy"] == gang.name
        assert props["legend"] == "Receiving gang"
        labels = {card["label"] for card in props["gangs"]}
        assert "The Rust Kings" in labels
        assert gang.name not in labels
        assert str(campaign_asset.holder_id) not in {
            card["value"] for card in props["gangs"]
        }

    def test_hand_over_still_opens_when_the_campaign_has_no_owner(
        self, client, campaign_asset, gang, campaign
    ):
        from n26.tests.fixtures import island_props

        campaign.owner = None
        campaign.save(update_fields=["owner"])
        client.force_login(gang.owner)
        response = client.get(self.address(campaign_asset))
        assert response.status_code == 200
        props = island_props(response.content, "asset-gang")
        assert props["breadcrumbs"][0]["person"] is None
        assert props["title"] == "Hand over Old Ruins"

    def test_the_owner_hands_the_asset_over(
        self, client, campaign_asset, gang, rival, campaign
    ):
        client.force_login(gang.owner)
        membership = rival.campaign_memberships.get(left__isnull=True)

        response = client.post(
            self.address(campaign_asset),
            {"membership": str(membership.pk)},
            follow=True,
        )

        campaign_asset.refresh_from_db()
        assert campaign_asset.holder == membership
        assert "Old Ruins went from The Ashen Choir to The Rust Kings." in (
            response.content.decode()
        )
        assert holding_events(rival)[-1].actor == gang.owner

    def test_a_stale_link_to_an_unclaimed_asset_says_so(
        self, client, campaign, old_ruins
    ):
        unclaimed = add_asset(campaign, old_ruins)
        client.force_login(campaign.owner)
        response = client.get(self.address(unclaimed), follow=True)
        assert "Old Ruins is not held by any gang." in response.content.decode()


class TestAnAssetType:
    def test_it_lands_on_the_campaigns_own_type_in_its_pack(self, campaign):
        racket = add_campaign_asset_type(campaign, "Racket", plural="Rackets")
        assert racket.campaign_type == campaign.additions
        assert racket.pack == campaign.pack
        assert racket.is_holding
        assert campaign.events.last().kind == CampaignEvent.Kind.ASSET_TYPE_ADDED
        assert sentences(campaign_history(campaign))[-1] == (
            "added the asset type Racket"
        )

    def test_a_label_the_campaign_already_uses_is_refused(self, campaign):
        with pytest.raises(Refusal, match="already has an asset type called"):
            add_campaign_asset_type(campaign, "territory")
        add_campaign_asset_type(campaign, "Racket")
        with pytest.raises(Refusal, match="Racket"):
            add_campaign_asset_type(campaign, "Racket")

    def test_the_sheet_gains_a_column_and_a_table(self, campaign, gang):
        add_campaign_asset_type(campaign, "Racket", plural="Rackets")
        sheet = render_campaign(campaign)
        assert [asset_type.plural for asset_type in sheet.asset_types] == [
            "Settlements",
            "Territories",
            "Rackets",
        ]
        assert [table.plural for table in sheet.assets] == ["Territories", "Rackets"]


class TestAnAsset:
    def test_it_lands_in_the_campaigns_pack_under_a_shared_asset_type(
        self, campaign, core, gang
    ):
        territory = core.asset_types.get(label_singular="Territory")
        made = create_campaign_asset(
            campaign, territory, "Sump Hole", annotation="flooded", income=15
        )
        assert made.pack == campaign.pack
        assert made.asset_type == territory
        assert made.income == 15
        assert str(made) == "Sump Hole (flooded)"
        # Its income is its one modifier, in the campaign's pack with it.
        assert [(m.name, m.pack) for m in made.modifiers.all()] == [
            ("Sump Hole: income", campaign.pack)
        ]
        assert sentences(campaign_history(campaign))[-1] == (
            "created the asset Sump Hole (flooded)"
        )

    def test_it_can_be_added_to_the_campaign_and_assigned(self, campaign, core, gang):
        territory = core.asset_types.get(label_singular="Territory")
        made = create_campaign_asset(campaign, territory, "Sump Hole", income=15)
        entry = assign_asset(add_asset(campaign, made), gang)
        table = next(
            t for t in render_campaign(campaign).assets if t.label == "Territory"
        )
        assert [(c.name, c.income, c.holder) for c in table.entries] == [
            ("Sump Hole", 15, "The Ashen Choir")
        ]
        assert entry.held

    @pytest.mark.parametrize("name", ["", "The drowned sump"])
    def test_annotated_holdings_keep_their_display_name_on_the_gang_and_history(
        self, campaign, core, gang, name
    ):
        territory = core.asset_types.get(label_singular="Territory")
        made = create_campaign_asset(
            campaign, territory, "Sump Hole", annotation="flooded"
        )
        assign_asset(add_asset(campaign, made, name=name), gang)
        expected = name or "Sump Hole (flooded)"

        assert [line.name for line in render_gang(gang).campaign.holdings] == [expected]
        assert expected in sentences(campaign_history(campaign))[-1]
        assert expected in sentences(build(gang))[-1]
        assert_reconciled(gang)

    def test_it_can_be_under_the_arbitrators_own_asset_type(self, campaign):
        racket = add_campaign_asset_type(campaign, "Racket")
        made = create_campaign_asset(campaign, racket, "Protection", income=10)
        assert made.asset_type == racket
        assert made.pack == campaign.pack
        # Offered where the campaign's Rackets are added, and nowhere else.
        table = next(t for t in render_campaign(campaign).assets if t.label == "Racket")
        assert table.entries == []
        assert made in campaign.additions.holding_assets()

    def test_a_name_the_pack_already_uses_is_refused(self, campaign, core):
        territory = core.asset_types.get(label_singular="Territory")
        create_campaign_asset(campaign, territory, "Sump Hole")
        with pytest.raises(Refusal, match="already has an asset called"):
            create_campaign_asset(campaign, territory, "sump hole")

    def test_another_campaign_on_the_same_type_never_sees_it(
        self, client, campaign, core
    ):
        """Exclude another campaign's owned asset from both the add form and direct add operations."""
        territory = core.asset_types.get(label_singular="Territory")
        private = create_campaign_asset(campaign, territory, "Sump Hole")
        other_arbitrator = User.objects.create_user("other")
        other = found_campaign("Elsewhere", core, owner=other_arbitrator)
        client.force_login(other_arbitrator)

        address = reverse("n26-campaign-add-asset", args=[other.pk])
        assert "Sump Hole" not in client.get(address).content.decode()
        response = client.post(address, {"asset": str(private.pk)})
        assert response.status_code == 200
        assert "not one this campaign deals in" in str(response.context["form"].errors)
        assert not other.campaign_assets.exists()

        with pytest.raises(ValueError):
            add_asset(other, private)
        # The campaign it belongs to still deals in it.
        client.force_login(campaign.owner)
        assert (
            "Sump Hole"
            in client.get(
                reverse("n26-campaign-add-asset", args=[campaign.pk])
            ).content.decode()
        )

    def test_another_campaign_types_asset_type_is_a_callers_mistake(
        self, campaign, default_pack
    ):
        dominion = create_campaign_type("Dominion")
        relic = add_asset_type(dominion, "Relic", "pooled")
        with pytest.raises(ValueError):
            create_campaign_asset(campaign, relic, "The Skull")


class TestSystemContentNeverPointsAtAnArbitratorsAsset:
    """Reject form references from system content to campaign-owned assets; permit references within the campaign pack."""

    def test_the_rule_refuses_it(self, campaign, core, default_pack):
        territory = core.asset_types.get(label_singular="Territory")
        made = create_campaign_asset(campaign, territory, "Sump Hole")
        assert "has an owner" in cross_pack_refusal(default_pack, made)
        assert cross_pack_refusal(campaign.pack, made) is None

    def test_the_system_types_page_offers_no_asset_as_a_built_in(
        self, client, campaign, core
    ):
        """Exclude assets from manual built-in selection and reject a direct asset submission.

        Creating a possession asset manages its built-in membership automatically.
        """
        territory = core.asset_types.get(label_singular="Territory")
        made = create_campaign_asset(campaign, territory, "Sump Hole")
        staff = User.objects.create_user("staff", is_staff=True)
        client.force_login(staff)

        page = f"/n26/authoring/campaign-type/{core.pk}/"
        assert 'value="asset"' not in client.get(page).content.decode()
        response = client.post(
            page,
            {
                "act": "built_in",
                "thing_kind": "asset",
                "thing_asset": str(made.pk),
                "amount": "0",
            },
        )

        assert response.status_code == 200
        assert not core.built_in_members.filter(asset=made).exists()


class TestAPossession:
    """Build campaign possessions into the additions type automatically.

    Joining gangs receive them directly; existing gangs receive them through propagation.
    """

    def test_it_is_built_into_the_campaigns_own_type(self, campaign, core):
        hideout = add_campaign_asset_type(
            campaign, "Hideout", ownership="held-one-each"
        )
        made = create_campaign_asset(campaign, hideout, "Bolthole")

        (member,) = campaign.additions.built_in_members.all()
        assert member.asset == made
        assert member.pack == campaign.pack
        assert campaign.additions.built_ins.pack == campaign.pack
        assert not core.built_in_members.filter(asset=made).exists()

    def test_one_under_the_shared_settlement_type_is_this_campaigns_alone(
        self, campaign, core, gang_type
    ):
        """Build campaign-owned assets under a shared Possession type into this campaign's additions only."""
        settlement = core.asset_types.get(label_singular="Settlement")
        made = create_campaign_asset(campaign, settlement, "Sump Home")

        assert [m.assignable for m in campaign.additions.built_in_members] == [made]
        assert not core.built_in_members.filter(asset=made).exists()

        other = found_campaign(
            "Elsewhere", core, owner=User.objects.create_user("other")
        )
        stranger = found_gang(
            "Strangers", gang_type, owner=User.objects.create_user("s")
        )
        join_campaign(stranger, other)
        names = [line.name for line in render_gang(stranger).campaign.lines]
        assert names == ["Settlement"]

    def test_a_gang_joining_afterwards_has_it(self, campaign, gang_type):
        hideout = add_campaign_asset_type(
            campaign, "Hideout", ownership="held-one-each"
        )
        create_campaign_asset(campaign, hideout, "Bolthole")
        late = found_gang("Late", gang_type, owner=User.objects.create_user("late"))
        join_campaign(late, campaign)

        block = render_gang(late).campaign
        assert [(line.type_label, line.name) for line in block.lines] == [
            ("Settlement", "Settlement"),
            ("Hideout", "Bolthole"),
        ]
        membership = late.campaign_memberships.get(left__isnull=True)
        bolthole = next(line for line in block.lines if line.name == "Bolthole")
        assert bolthole.provenance.source == str(campaign.additions)
        assert membership.additions_carrier is not None

    def test_gangs_already_playing_catch_up(
        self, campaign, gang, rival, propagating, task_queue
    ):
        with task_queue.capture():
            hideout = add_campaign_asset_type(
                campaign, "Hideout", ownership="held-one-each"
            )
            create_campaign_asset(campaign, hideout, "Bolthole")
        task_queue.deliver_all()

        for member in (gang, rival):
            names = [line.name for line in render_gang(member).campaign.lines]
            assert names == ["Settlement", "Bolthole"]
            caught_up = LedgerEvent.objects.filter(
                gang=member, kind=LedgerEvent.Kind.CAUGHT_UP
            )
            assert [e.assignment.assignable.name for e in caught_up] == ["Bolthole"]
            membership = member.campaign_memberships.get(left__isnull=True)
            assert caught_up.get().assignment.caused_by == membership.additions_carrier
            assert_reconciled(member)

    def test_the_sheet_gains_a_column_for_it(
        self, campaign, gang, propagating, task_queue
    ):
        with task_queue.capture():
            hideout = add_campaign_asset_type(
                campaign, "Hideout", ownership="held-one-each"
            )
            create_campaign_asset(campaign, hideout, "Bolthole")
        task_queue.deliver_all()

        sheet = render_campaign(campaign)
        assert [column.label for column in sheet.asset_types] == [
            "Settlement",
            "Territory",
            "Hideout",
        ]
        (line,) = sheet.gangs
        assert line.assets == [["Settlement"], [], ["Bolthole"]]


class TestACounter:
    """Create a campaign-owned counter with its opening value as an additions built-in and propagate it to existing gangs."""

    def test_it_is_built_into_the_campaigns_own_type_at_its_opening_value(
        self, campaign
    ):
        meat = add_campaign_counter(campaign, "Meat", opening=3)
        assert meat.pack == campaign.pack
        (member,) = campaign.additions.built_in_members.all()
        assert member.counter == meat
        assert member.amount == 3
        assert member.pack == campaign.pack
        assert campaign.additions.built_ins.pack == campaign.pack
        assert sentences(campaign_history(campaign))[-1] == (
            "added the counter Meat, opening at 3"
        )

    def test_a_gang_joining_afterwards_starts_at_the_opening_value(
        self, campaign, gang_type
    ):
        add_campaign_counter(campaign, "Meat", opening=3)
        late = found_gang("Late", gang_type, owner=User.objects.create_user("late"))
        join_campaign(late, campaign)
        assert readings(late) == {"Reputation": 1, "Income": 10, "Meat": 3}

    def test_gangs_already_playing_catch_up(
        self, campaign, gang, rival, propagating, task_queue
    ):
        with task_queue.capture():
            add_campaign_counter(campaign, "Meat", opening=3)
        task_queue.deliver_all()

        assert readings(gang) == {"Reputation": 1, "Income": 10, "Meat": 3}
        assert readings(rival) == {"Reputation": 1, "Income": 10, "Meat": 3}
        caught_up = LedgerEvent.objects.filter(
            gang=gang, kind=LedgerEvent.Kind.CAUGHT_UP
        )
        assert [event.assignment.assignable.name for event in caught_up] == ["Meat"]
        membership = gang.campaign_memberships.get(left__isnull=True)
        assert caught_up.get().assignment.caused_by == membership.additions_carrier
        assert_reconciled(gang)

    def test_the_sheet_shows_the_column_before_the_pass_and_the_values_after(
        self, campaign, gang, propagating, task_queue
    ):
        with task_queue.capture():
            add_campaign_counter(campaign, "Meat", opening=3)
        sheet = render_campaign(campaign)
        assert sheet.counter_columns == ["Reputation", "Income", "Meat"]
        (line,) = sheet.gangs
        assert [c.value if c else None for c in line.counters] == [1, 10, None]

        task_queue.deliver_all()

        (line,) = render_campaign(campaign).gangs
        assert [c.value if c else None for c in line.counters] == [1, 10, 3]

    def test_a_name_the_pack_already_uses_is_refused(self, campaign):
        add_campaign_counter(campaign, "Meat")
        with pytest.raises(Refusal, match="already has a counter called"):
            add_campaign_counter(campaign, "meat")
        assert Counter.objects.filter(pack=campaign.pack).count() == 1

    def test_a_counter_the_shared_type_already_gives_is_refused(self, campaign):
        """Reject a counter name already supplied by the shared campaign type to avoid ambiguous gang-table columns."""
        with pytest.raises(Refusal, match="already has a counter called"):
            add_campaign_counter(campaign, "reputation")
        assert not Counter.objects.filter(pack=campaign.pack).exists()


class TestALabel:
    """Build a campaign-owned label from a slot type, options, picklist and gang-hosted slot."""

    @pytest.fixture
    def gang_faction(self, gang_type):
        kind = create_slot_type("Faction")
        option = create_pickable("Guild", kind)
        options = create_picklist("House factions", kind, members=[option])
        slot = create_slot(
            "House faction", kind, options, label="Faction", position=100
        )
        add_built_in(gang_type, slot)
        return slot, option

    def test_a_gang_choice_with_the_same_name_does_not_answer_the_label(
        self, campaign, gang_type, player, gang_faction
    ):
        house_slot, house_option = gang_faction
        label = add_campaign_label(campaign, "Faction", ["Nomads"])
        gang = found_gang("The Ashen Choir", gang_type, owner=player)
        join_campaign(gang, campaign)
        choose(gang.assignments.get(slot=house_slot, archived=False), house_option)

        sheet = render_campaign(campaign)
        assert sheet.label_columns == ["Faction"]
        assert sheet.gangs[0].labels == [""]

        option = Pickable.objects.get(pack=campaign.pack, name="Nomads")
        choose(gang.assignments.get(slot=label, archived=False), option)
        assert render_campaign(campaign).gangs[0].labels == ["Nomads"]
        gang_sheet = render_gang(gang)
        assert [line.chosen for line in gang_sheet.choices] == ["Guild"]
        assert [line.chosen for line in gang_sheet.campaign.choices] == ["Nomads"]
        assert [line.chosen for line in gang_sheet.questions] == ["Guild", "Nomads"]
        from n26.core.capture import gang_state
        from n26.core.render_text import render_gang_sheet

        captured = gang_state(gang)
        assert captured["choices"] == [("Faction", "Guild")]
        assert captured["campaign"]["choices"] == [("Faction", "Nomads")]
        text = render_gang_sheet(gang_sheet)
        assert "Faction: Guild" in text and "Faction: Nomads" in text
        assert_reconciled(gang)

    @pytest.mark.parametrize("owner", (True, False))
    @pytest.mark.parametrize("answered", (True, False))
    def test_the_gang_page_groups_campaign_questions_and_preserves_controls(
        self, client, campaign, gang_type, player, gang_faction, owner, answered
    ):
        house_slot, house_option = gang_faction
        label = add_campaign_label(campaign, "Faction", ["Nomads"])
        gang = found_gang("The Ashen Choir", gang_type, owner=player)
        join_campaign(gang, campaign)
        choose(gang.assignments.get(slot=house_slot, archived=False), house_option)
        if answered:
            choose(
                gang.assignments.get(slot=label, archived=False),
                Pickable.objects.get(pack=campaign.pack, name="Nomads"),
            )
        if owner:
            client.force_login(player)
        response = client.get(reverse("n26-gang", args=[gang.pk]))
        assert response.status_code == 200
        sheet = response.context["sheet"]
        (house,) = sheet.choices
        (question,) = sheet.campaign.choices
        assert bool(house.href) == bool(question.href) == owner
        page = BeautifulSoup(response.content, "html.parser")
        campaign_state = page.find(id="n26-campaign-state")
        assert campaign.name in campaign_state.find("h2").get_text()
        assert len(page.find_all("dt", string="Faction")) == 2
        details = page.find("section", attrs={"aria-label": "Gang info"})
        personal_row = details.find("dt", string="Faction").parent
        campaign_row = campaign_state.find("dt", string="Faction").parent
        assert "Guild" in personal_row.get_text()
        assert not personal_row.find_parent(id="n26-campaign-state")
        assert ("Nomads" if answered else "—") in campaign_row.get_text()
        assert (
            bool(campaign_row.find("a", attrs={"aria-label": "Edit Faction"})) == owner
        )
        dismiss = reverse("n26-dismiss-offer", args=[gang.pk, question.key])
        assert bool(
            campaign_row.find(
                "form", action=lambda url: url and url.split("?", 1)[0] == dismiss
            )
        ) == (owner and not answered)

    def test_a_campaign_question_can_be_dismissed_and_restored(
        self, client, campaign, gang_type, player
    ):
        add_campaign_label(campaign, "Faction", ["Nomads"])
        gang = found_gang("The Ashen Choir", gang_type, owner=player)
        join_campaign(gang, campaign)
        (question,) = render_gang(gang).campaign.choices
        page = reverse("n26-gang", args=[gang.pk])
        client.force_login(player)
        assert (
            client.post(
                reverse("n26-dismiss-offer", args=[gang.pk, question.key]),
                {"request_key": str(uuid4())},
            ).status_code
            == 302
        )
        response = client.get(page)
        assert response.context["sheet"].campaign.choices == []
        assert (
            BeautifulSoup(response.content, "html.parser").find("dt", string="Faction")
            is None
        )
        assert (
            client.post(
                reverse("n26-restore-offer", args=[gang.pk, question.key]),
                {"request_key": str(uuid4())},
            ).status_code
            == 302
        )
        (restored,) = client.get(page).context["sheet"].campaign.choices
        assert restored.key == question.key
        assert restored.href

    def test_a_label_awaiting_propagation_never_reads_a_gang_choice(
        self, campaign, gang_type, player, gang_faction
    ):
        house_slot, house_option = gang_faction
        gang = found_gang("The Ashen Choir", gang_type, owner=player)
        join_campaign(gang, campaign)
        choose(gang.assignments.get(slot=house_slot, archived=False), house_option)
        label = add_campaign_label(campaign, "Faction", ["Nomads"])

        assert not gang.assignments.filter(slot=label, archived=False).exists()
        assert render_campaign(campaign).gangs[0].labels == [""]
        assert_reconciled(gang)

    def test_a_previous_campaigns_same_named_label_does_not_answer_the_new_one(
        self, campaign, core, arbitrator, gang_type, player, propagating, task_queue
    ):
        other = found_campaign("The Long Descent", core, owner=arbitrator)
        other_label = add_campaign_label(other, "Faction", ["Guild"])
        gang = found_gang("The Ashen Choir", gang_type, owner=player)
        join_campaign(gang, other)
        choose(
            gang.assignments.get(slot=other_label, archived=False),
            Pickable.objects.get(pack=other.pack, name="Guild"),
        )
        assert render_campaign(other).gangs[0].labels == ["Guild"]
        with operation(gang, actor=player) as op:
            op.leave_campaign()
        join_campaign(gang, campaign)
        with task_queue.capture():
            own_label = add_campaign_label(campaign, "Faction", ["Nomads"])

        assert render_campaign(campaign).gangs[0].labels == [""]
        task_queue.deliver_all()

        choose(
            gang.assignments.get(slot=own_label, archived=False),
            Pickable.objects.get(pack=campaign.pack, name="Nomads"),
        )
        assert render_campaign(campaign).gangs[0].labels == ["Nomads"]
        # Leaving the first campaign took its label and the pick with it.
        gang_sheet = render_gang(gang)
        assert [line.chosen for line in gang_sheet.choices] == []
        assert [line.chosen for line in gang_sheet.campaign.choices] == ["Nomads"]
        assert [line.chosen for line in gang_sheet.questions] == ["Nomads"]
        assert_reconciled(gang)

    def test_it_writes_the_four_rows_into_the_pack(self, campaign):
        slot = add_campaign_label(campaign, "Alignment", ["Law Abiding", "Outlaw"])
        pack = campaign.pack
        assert slot.pack == pack and slot.choice_label == "Alignment"
        assert slot.slot_type == SlotType.objects.get(pack=pack, name="Alignment")
        assert slot.picklist.pack == pack
        assert [
            str(m.pickable) for m in slot.picklist.members.order_by("position")
        ] == [
            "Law Abiding",
            "Outlaw",
        ]
        assert Pickable.objects.filter(pack=pack).count() == 2
        (member,) = campaign.additions.built_in_members.all()
        assert member.slot == slot
        assert sentences(campaign_history(campaign))[-1] == (
            "added the label Alignment, with the options Law Abiding, Outlaw"
        )

    def test_two_labels_may_share_an_option(self, campaign):
        add_campaign_label(campaign, "Alignment", ["None", "Outlaw"])
        add_campaign_label(campaign, "Allegiance", ["None", "Guild"])
        assert Pickable.objects.filter(pack=campaign.pack, name="None").count() == 2

    def test_a_question_already_asked_is_refused(self, campaign):
        add_campaign_label(campaign, "Alignment", ["Outlaw"])
        with pytest.raises(Refusal, match="already has a label called"):
            add_campaign_label(campaign, "alignment", ["Law Abiding"])
        assert Slot.objects.filter(pack=campaign.pack).count() == 1

    def test_every_gang_gains_the_question_and_its_owner_picks(
        self, campaign, gang, gang_type, propagating, task_queue
    ):
        with task_queue.capture():
            slot = add_campaign_label(campaign, "Alignment", ["Law Abiding", "Outlaw"])
        task_queue.deliver_all()
        late = found_gang("Late", gang_type, owner=User.objects.create_user("late"))
        join_campaign(late, campaign)

        for member in (gang, late):
            gang_sheet = render_gang(member)
            assert gang_sheet.choices == []
            (choice,) = gang_sheet.campaign.choices
            assert choice.kind_label == "Alignment"
            assert not choice.chosen

        asked = gang.assignments.get(slot=slot, archived=False)
        outlaw = Pickable.objects.get(pack=campaign.pack, name="Outlaw")
        choose(asked, outlaw)

        (choice,) = render_gang(gang).campaign.choices
        assert choice.chosen == "Outlaw"
        # The label is a column of the gangs table, filled with each
        # gang's pick and a dash where a gang has not picked yet.
        sheet = render_campaign(campaign)
        assert sheet.label_columns == ["Alignment"]
        assert {line.name: line.labels for line in sheet.gangs} == {
            gang.name: ["Outlaw"],
            late.name: [""],
        }
        assert_reconciled(gang)


class TestTheArbitratorsControlsOnThePage:
    """Restrict additions forms to the arbitrator and return commands to the relevant campaign section."""

    def test_the_arbitrator_sees_the_controls_and_a_player_does_not(
        self, client, campaign, gang
    ):
        """Counters stay on the gang table; their management opens from Edit."""
        add_campaign_counter(campaign, "Meat", opening=3)
        page = reverse("n26-campaign", args=[campaign.pk])

        client.force_login(campaign.owner)
        body = client.get(page).content.decode()
        assert 'id="additions"' not in body
        assert "Meat" in body
        assert reverse("n26-campaign-add-asset-type", args=[campaign.pk]) in body
        settings = (
            reverse("n26-edit-campaign", args=[campaign.pk])
            + "?tab=counters-and-labels"
        )
        assert settings in body
        for name in ("n26-campaign-add-counter", "n26-campaign-add-label"):
            assert reverse(name, args=[campaign.pk]) not in body
        settings_body = client.get(settings).content.decode()
        for name in ("n26-campaign-add-counter", "n26-campaign-add-label"):
            assert reverse(name, args=[campaign.pk]) in settings_body
        assert reverse("n26-campaign-add-asset", args=[campaign.pk]) + "?type=" in body

        client.force_login(gang.owner)
        body = client.get(page).content.decode()
        assert "Meat" in body
        assert settings not in body
        assert client.get(settings).status_code == 404
        for name in (
            "n26-campaign-add-asset-type",
            "n26-campaign-add-counter",
            "n26-campaign-add-label",
            "n26-campaign-new-asset",
        ):
            assert reverse(name, args=[campaign.pk]) not in body

    def test_the_pages_are_the_arbitrators_alone(self, client, campaign, gang):
        client.force_login(gang.owner)
        for name in (
            "n26-campaign-add-asset-type",
            "n26-campaign-new-asset",
            "n26-campaign-add-counter",
            "n26-campaign-add-label",
        ):
            address = reverse(name, args=[campaign.pk])
            assert client.get(address).status_code == 404
            assert client.post(address, {"name": "Meat"}).status_code == 404

    def test_custom_asset_command_keeps_duplicate_writes_out_of_the_pool(
        self, client, campaign, core, endpoint_result
    ):
        client.force_login(campaign.owner)
        kind = core.asset_types.get(label_singular="Territory")
        data = {
            "name": "Exchange",
            "income": "20",
            "asset_type": str(kind.pk),
            "request_key": str(uuid4()),
        }
        direct = reverse("n26-campaign-new-asset", args=[campaign.pk])
        saved = endpoint_result(
            client.post(direct, data, HTTP_ACCEPT="application/json")
        )
        assert (
            saved["nextUrl"] == reverse("n26-campaign", args=[campaign.pk]) + "#assets"
        )
        picker = (
            reverse("n26-campaign-add-asset", args=[campaign.pk])
            + f"?source=custom&type={kind.pk}"
        )
        replay = endpoint_result(
            client.post(direct, data, HTTP_ACCEPT="application/json")
        )
        assert replay == saved
        assert (
            campaign.events.filter(
                batch=data["request_key"], kind=CampaignEvent.Kind.ASSET_CREATED
            ).count()
            == 1
        )
        for change in [
            {"asset_type": ""},
            {"name": "Depot"},
            {"annotation": "Restored"},
            {"income": "31"},
        ]:
            conflict = client.post(
                direct, {**data, **change}, HTTP_ACCEPT="application/json"
            )
            assert (
                conflict.status_code == 409
                and "earlier save" in conflict.json()["errors"]["__all__"][0]
            )

        from django.contrib.messages import get_messages
        from django.contrib.messages.storage.cookie import CookieStorage

        client.cookies.pop(CookieStorage.cookie_name, None)
        recovered = client.post(direct, data, HTTP_ACCEPT="application/json")
        assert recovered.status_code == 200
        assert [str(msg) for msg in get_messages(recovered.wsgi_request)] == [
            "This change was already saved."
        ]
        rejected = client.post(
            picker,
            {**data, "request_key": str(uuid4())},
            HTTP_ACCEPT="application/json",
        )
        assert rejected.status_code == 422
        assert "already" in rejected.json()["errors"]["name"][0]
        assert (
            CampaignAsset.objects.filter(
                campaign=campaign, asset__name="Exchange"
            ).count()
            == 1
        )

    def test_asset_type_command_preserves_ownership_and_validates_duplicate_labels(
        self, client, campaign, endpoint_result
    ):
        client.force_login(campaign.owner)
        url = reverse("n26-campaign-add-asset-type", args=[campaign.pk])
        values = {
            "request_key": str(uuid4()),
            "label_singular": "Salvage",
            "label_plural": "Salvages",
            "ownership": "pooled",
        }
        saved = endpoint_result(
            client.post(url, values, HTTP_ACCEPT="application/json")
        )
        assert (
            saved["nextUrl"] == reverse("n26-campaign", args=[campaign.pk]) + "#assets"
        )
        assert (
            endpoint_result(client.post(url, values, HTTP_ACCEPT="application/json"))
            == saved
        )
        assert (
            campaign.events.filter(
                batch=values["request_key"], kind=CampaignEvent.Kind.ASSET_TYPE_ADDED
            ).count()
            == 1
        )
        for changed in [
            {"label_singular": "Cache"},
            {"ownership": "held-one-each"},
            {"display_group": "Salvage yards"},
            {"label_plural": "Caches"},
        ]:
            conflict = client.post(
                url, {**values, **changed}, HTTP_ACCEPT="application/json"
            )
            assert conflict.status_code == 409
            assert "earlier save" in conflict.json()["errors"]["__all__"][0]
        from django.contrib.messages import get_messages
        from django.contrib.messages.storage.cookie import CookieStorage

        unread = list(get_messages(conflict.wsgi_request))
        tag = f"asset-creation-{values['request_key']}"
        assert sum(tag in (msg.extra_tags or "") for msg in unread) == 1
        client.cookies.pop(CookieStorage.cookie_name, None)
        replayed = client.post(url, values, HTTP_ACCEPT="application/json")
        assert [str(message) for message in get_messages(replayed.wsgi_request)] == [
            "This change was already saved."
        ]
        refused = client.post(
            url, {**values, "request_key": str(uuid4())}, HTTP_ACCEPT="application/json"
        )
        assert (
            refused.status_code == 422
            and "already" in refused.json()["errors"]["label_singular"][0]
        )
        kind = AssetType.objects.get(
            campaign_type=campaign.additions, label_singular="Salvage"
        )
        assert kind.ownership == "pooled" and kind.plural == "Salvages"

    def test_adding_an_asset_type(self, client, campaign):
        client.force_login(campaign.owner)
        response = client.post(
            reverse("n26-campaign-add-asset-type", args=[campaign.pk]),
            {
                "label_singular": "Racket",
                "label_plural": "Rackets",
                "ownership": "pooled",
            },
        )
        assert response.status_code == 302
        assert response["Location"].endswith("#assets")
        assert (
            AssetType.objects.get(campaign_type=campaign.additions).plural == "Rackets"
        )

    def test_creating_an_asset_under_an_asset_type_picked_in_the_address(
        self, client, campaign, core
    ):
        territory = core.asset_types.get(label_singular="Territory")
        client.force_login(campaign.owner)
        address = reverse("n26-campaign-new-asset", args=[campaign.pk])

        page = client.get(f"{address}?type={territory.pk}").context["addition"]
        assert [
            option["value"] for option in page["radios"]["options"] if option["checked"]
        ] == [str(territory.pk)]

        response = client.post(
            address,
            {
                "asset_type": str(territory.pk),
                "name": "Sump Hole",
                "annotation": "flooded",
                "income": "15",
            },
        )
        assert response.status_code == 302
        made = Asset.objects.get(name="Sump Hole")
        assert made.pack == campaign.pack and made.income == 15
        holding = CampaignAsset.objects.get(campaign=campaign, asset=made)
        assert holding.holder is None
        sheet = render_campaign(campaign)
        (entry,) = next(
            table for table in sheet.assets if table.asset_type_id == str(territory.pk)
        ).entries
        assert entry.name == "Sump Hole (flooded)"
        assert entry.income == 15
        html = client.get(response["Location"]).content.decode()
        assert "Sump Hole (flooded)" in html
        from n26.tests.fixtures import island_props

        drawn = next(
            entry
            for entry in island_props(html, "campaign-assets")["entries"]
            if entry["name"] == "Sump Hole (flooded)"
        )
        assert drawn["income"]["value"] == 15
        assert drawn["income"]["currency"] is True

    def test_add_remains_available_for_custom_holdings_when_catalogue_is_empty(
        self, client, arbitrator
    ):
        basic = create_campaign_type("Empty holdings")
        kind = add_asset_type(basic, "Cache", AssetType.Ownership.HOLDING)
        campaign = found_campaign("New table", basic, owner=arbitrator)
        client.force_login(arbitrator)
        url = reverse("n26-campaign", args=[campaign.pk])
        add = reverse("n26-campaign-add-asset", args=[campaign.pk]) + f"?type={kind.pk}"
        assert add in client.get(url).content.decode()
        from n26.core.campaigns import campaign_operation

        with campaign_operation(campaign, actor=arbitrator) as act:
            act.create_asset(kind, "Sump cache")
        assert add in client.get(url).content.decode()

    def test_an_empty_asset_catalogue_offers_a_next_step_instead_of_a_submit(
        self, client, arbitrator
    ):
        basic = create_campaign_type("Empty campaign")
        campaign = found_campaign("New table", basic, owner=arbitrator)
        client.force_login(arbitrator)
        response = client.get(reverse("n26-campaign-add-asset", args=[campaign.pk]))
        props = response.context["asset_form"]
        assert props["empty"] == "This campaign has no assets to add."
        assert props["submitLabel"] == ""
        assert props["selection"]["options"] == []
        assert props["emptyNext"] == {
            "label": "Add an asset type",
            "href": reverse("n26-campaign-add-asset-type", args=[campaign.pk]),
        }

    def test_a_refusal_lands_on_the_form(self, client, campaign):
        add_campaign_counter(campaign, "Meat")
        client.force_login(campaign.owner)
        response = client.post(
            reverse("n26-campaign-add-counter", args=[campaign.pk]),
            {"name": "Meat", "opening": "3"},
        )
        assert response.status_code == 200
        assert "already has a counter called Meat" in response.content.decode()
        from n26.tests.fixtures import island_props

        assert (
            "already has a counter called Meat"
            in island_props(response.content, "campaign-addition")["name"]["errors"][0]
        )
        assert Counter.objects.filter(pack=campaign.pack).count() == 1

    def test_adding_a_counter_and_a_label(self, client, campaign):
        client.force_login(campaign.owner)
        client.post(
            reverse("n26-campaign-add-counter", args=[campaign.pk]),
            {"name": "Meat", "opening": "3"},
        )
        response = client.post(
            reverse("n26-campaign-add-label", args=[campaign.pk]),
            {"name": "Alignment", "options": "Law Abiding\n\n Outlaw \n"},
        )
        assert response.status_code == 302
        # Refresh the caller's instance after the pages created the additions built-in set.
        campaign.refresh_from_db()
        members = campaign.additions.built_in_members.order_by("position")
        assert [str(m.assignable) for m in members] == ["Meat", "Alignment"]
        assert [str(p) for p in Pickable.objects.filter(pack=campaign.pack)] == [
            "Law Abiding",
            "Outlaw",
        ]

    def test_options_listed_twice_are_refused(self, client, campaign):
        client.force_login(campaign.owner)
        response = client.post(
            reverse("n26-campaign-add-label", args=[campaign.pk]),
            {"name": "Alignment", "options": "Outlaw\noutlaw"},
        )
        assert response.status_code == 200
        assert "outlaw is listed twice." in response.content.decode()
        from n26.tests.fixtures import island_props

        assert island_props(response.content, "campaign-addition")["options"][
            "errors"
        ] == ["outlaw is listed twice."]
        assert not Slot.objects.filter(pack=campaign.pack).exists()


class TestTheCampaignsOwnTypeIsInvisible:
    """Exclude the campaign's additions type from authoring listings, sibling links and campaign founding choices."""

    def test_the_authoring_listing_and_menu_leave_it_out(self, client, campaign, core):
        staff = User.objects.create_user("staff", is_staff=True)
        client.force_login(staff)

        listing = client.get("/n26/authoring/campaign-type/").content.decode()
        assert "Territory campaign" in listing
        assert f"/n26/authoring/campaign-type/{core.pk}/" in listing
        assert f"/n26/authoring/campaign-type/{campaign.additions.pk}/" not in listing

        menu = client.get("/n26/authoring/").content.decode()
        # The count beside the kind is of the shared types alone.
        assert CampaignType.objects.count() == 2
        assert "Dust Falls" not in menu

    def test_a_sibling_switcher_leaves_it_out(self, client, campaign, core):
        staff = User.objects.create_user("staff", is_staff=True)
        client.force_login(staff)
        page = client.get(f"/n26/authoring/campaign-type/{core.pk}/").content.decode()
        assert f"/n26/authoring/campaign-type/{campaign.additions.pk}/" not in page

    def test_the_founding_form_never_offers_it(self, client, campaign, arbitrator):
        client.force_login(arbitrator)
        body = client.get("/n26/campaigns/new/").content.decode()
        assert f'value="{campaign.additions.pk}"' not in body


class TestCampaignContentIsOutsideAuthoring:
    """Exclude campaign-pack content from staff listings and staging tools while permitting direct detail access."""

    def test_a_labels_four_kinds_are_absent_from_their_listings(
        self, admin_client, campaign
    ):
        campaign_slot = add_campaign_label(
            campaign, "Alignment", ["Law Abiding", "Outlaw"]
        )
        campaign_rows = {
            "slot-type": campaign_slot.slot_type,
            "pickable": Pickable.objects.get(pack=campaign.pack, name="Law Abiding"),
            "picklist": campaign_slot.picklist,
            "slot": campaign_slot,
        }

        book_type = create_slot_type("Book label")
        book_pick = create_pickable("Book option", book_type)
        book_list = create_picklist("Book options", book_type, members=[book_pick])
        book_rows = {
            "slot-type": book_type,
            "pickable": book_pick,
            "picklist": book_list,
            "slot": create_slot("Book label", book_type, book_list),
        }

        for kind, campaign_row in campaign_rows.items():
            body = admin_client.get(
                reverse("authoring-leaf", args=[kind])
            ).content.decode()
            assert reverse("authoring-detail", args=[kind, book_rows[kind].pk]) in body
            assert reverse("authoring-detail", args=[kind, campaign_row.pk]) not in body

        menu = admin_client.get(reverse("authoring-index")).content.decode()
        assert "Book label" in menu
        assert "Alignment" not in menu

    def test_a_campaign_row_still_opens_directly_but_is_not_a_sibling(
        self, admin_client, campaign
    ):
        campaign_type = add_campaign_label(campaign, "Alignment", ["Outlaw"]).slot_type
        first = create_slot_type("First book label")
        second = create_slot_type("Second book label")

        body = admin_client.get(
            reverse("authoring-detail", args=["slot-type", first.pk])
        ).content.decode()
        assert reverse("authoring-detail", args=["slot-type", second.pk]) in body
        assert (
            reverse("authoring-detail", args=["slot-type", campaign_type.pk])
            not in body
        )
        assert (
            admin_client.get(
                reverse("authoring-detail", args=["slot-type", campaign_type.pk])
            ).status_code
            == 200
        )

    def test_an_owned_non_campaign_pack_stays_in_authoring(
        self, admin_client, arbitrator
    ):
        pack = create_pack("House rules", owner=arbitrator)
        slot_type = create_slot_type("House label", pack=pack)

        body = admin_client.get(
            reverse("authoring-leaf", args=["slot-type"])
        ).content.decode()

        assert reverse("authoring-detail", args=["slot-type", slot_type.pk]) in body

    def test_campaign_counters_and_income_modifiers_are_absent(
        self, admin_client, campaign, core, old_ruins
    ):
        campaign_counter = add_campaign_counter(campaign, "Meat", opening=3)
        book_counter = create_counter("Book counter")
        territory = core.asset_types.get(label_singular="Territory")
        create_campaign_asset(campaign, territory, "Campaign mine", income=15)
        campaign_modifier = Modifier.objects.get(pack=campaign.pack)
        book_modifier = old_ruins.modifiers.get()

        body = admin_client.get(
            reverse("authoring-leaf", args=["counter"])
        ).content.decode()
        assert reverse("authoring-detail", args=["counter", book_counter.pk]) in body
        assert (
            reverse("authoring-detail", args=["counter", campaign_counter.pk])
            not in body
        )

        body = admin_client.get(reverse("authoring-modifiers")).content.decode()
        assert reverse("authoring-modifier", args=[book_modifier.pk]) in body
        assert reverse("authoring-modifier", args=[campaign_modifier.pk]) not in body

        owned_pack = create_pack("House rules", owner=campaign.owner)
        owned_counter = create_counter("House counter", pack=owned_pack)
        response = admin_client.post(
            reverse("authoring-detail", args=["counter", owned_counter.pk]),
            {"act": "attach", "modifier": str(campaign_modifier.pk)},
        )
        assert response.status_code == 404
        assert not owned_counter.modifiers.exists()

    def test_admin_defaults_to_authoring_packs_and_can_show_campaign_packs(
        self, admin_client, campaign
    ):
        campaign_type = add_campaign_label(campaign, "Alignment", ["Outlaw"]).slot_type
        book_type = create_slot_type("Book label")
        campaign_url = reverse("admin:library_slottype_change", args=[campaign_type.pk])
        book_url = reverse("admin:library_slottype_change", args=[book_type.pk])

        body = admin_client.get("/admin/library/slottype/").content.decode()
        assert book_url in body
        assert campaign_url not in body
        assert "Authoring packs" in body

        body = admin_client.get(
            "/admin/library/slottype/", {"pack": "campaign"}
        ).content.decode()
        assert campaign_url in body
        assert book_url not in body
        assert admin_client.get(campaign_url).status_code == 200

    def test_staged_authoring_leaves_campaign_content_alone(
        self, admin_client, campaign
    ):
        add_campaign_label(campaign, "Alignment", ["Outlaw"])
        campaign_pick = Pickable.objects.get(pack=campaign.pack, name="Outlaw")
        book_type = create_slot_type("Book label")
        book_pick = create_pickable("Book option", book_type)
        campaign_url = reverse("authoring-detail", args=["pickable", campaign_pick.pk])
        book_url = reverse("authoring-detail", args=["pickable", book_pick.pk])

        assert admin_client.post(campaign_url, {"act": "stage"}).status_code == 302
        assert admin_client.post(book_url, {"act": "stage"}).status_code == 302
        assert staged_count() == 1
        assert staged_rows() == [(Pickable, [book_pick])]

        body = admin_client.get(reverse("authoring-staged")).content.decode()
        assert book_url in body
        assert campaign_url not in body
        delete_page = admin_client.get(reverse("authoring-staged-delete"))
        props = island_props(delete_page, "confirm-action")
        assert props["empty"] == ""
        assert props["submitLabel"]

        response = admin_client.post(
            reverse("authoring-staged"),
            {
                "act": "put_live",
                "model": "pickable",
                "pk": str(campaign_pick.pk),
            },
        )
        assert response.status_code == 404

        response = admin_client.post(
            reverse("authoring-staged-put-live"),
            {
                "selection": json.dumps(
                    [f"pickable:{book_pick.pk}", f"pickable:{campaign_pick.pk}"]
                )
            },
        )
        assert response.status_code == 400
        book_pick.refresh_from_db()
        assert book_pick.staged is True

        response = admin_client.post(
            reverse("authoring-staged-put-live"),
            {"selection": json.dumps([f"pickable:{book_pick.pk}"])},
        )
        assert response.status_code == 302
        campaign_pick.refresh_from_db()
        book_pick.refresh_from_db()
        assert campaign_pick.staged is True
        assert book_pick.staged is False

        response = admin_client.post(reverse("authoring-staged-delete"))
        assert response.status_code == 302
        campaign_pick.refresh_from_db()
        assert campaign_pick.staged is True


class TestTheArbitratorTallies:
    """Allow the arbitrator to adjust campaign counters on member gangs without permitting edits to their other counters."""

    def reputation_of(self, gang):
        (line,) = [
            line
            for line in render_gang(gang).campaign.counters
            if line.name == "Reputation"
        ]
        return line

    def test_the_arbitrator_moves_a_campaign_counter(self, client, campaign, gang):
        client.force_login(campaign.owner)
        page = reverse("n26-campaign", args=[campaign.pk])
        body = client.get(page).content.decode()
        from n26.tests.fixtures import island_props

        counters = island_props(body, "campaign-gangs")["gangs"][0]["counters"]
        assert any(
            counter and counter["name"] == "Reputation" and counter["adjustHref"]
            for counter in counters
        )

        response = client.post(
            reverse("n26-tally", args=[self.reputation_of(gang).assignment_id]),
            {"change": "1", "back": page + "#gangs"},
        )

        assert response.status_code == 302
        assert response["Location"] == page + "#gangs"
        assert self.reputation_of(gang).value == 2
        tallied = LedgerEvent.objects.get(gang=gang, kind=LedgerEvent.Kind.TALLIED)
        assert tallied.actor == campaign.owner
        assert tallied.campaign == campaign
        assert_reconciled(gang)

    def test_a_player_gets_no_control_on_another_gang(
        self, client, campaign, gang, rival
    ):
        client.force_login(rival.owner)
        body = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        # Their own row carries the control; the other gang's does not.
        from n26.tests.fixtures import island_props

        rows = island_props(body, "campaign-gangs")["gangs"]
        assert {
            row["id"]
            for row in rows
            if any(
                counter and counter["name"] == "Reputation" and counter["adjustHref"]
                for counter in row["counters"]
            )
        } == {str(rival.pk)}
        response = client.post(
            reverse("n26-tally", args=[self.reputation_of(gang).assignment_id]),
            {"change": "1"},
        )
        assert response.status_code == 404
        assert self.reputation_of(gang).value == 1

    def test_the_arbitrator_may_not_move_a_gangs_own_counter(
        self, client, campaign, gang, default_pack
    ):
        from n26.library.authoring import create_counter
        from n26.tests.sandbox.actions import assign

        kills = assign(create_counter("Kill Count"), gang=gang)
        client.force_login(campaign.owner)
        response = client.post(reverse("n26-tally", args=[kills.pk]), {"change": "1"})
        assert response.status_code == 404

    def test_another_arbitrator_has_no_say(self, client, campaign, gang, core):
        other = User.objects.create_user("other")
        found_campaign("Elsewhere", core, owner=other)
        client.force_login(other)
        response = client.post(
            reverse("n26-tally", args=[self.reputation_of(gang).assignment_id]),
            {"change": "1"},
        )
        assert response.status_code == 404
