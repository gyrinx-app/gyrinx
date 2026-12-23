"""Pet-granting assignments create stored models with their own XP, injuries and equipment.
The granting purchase carries the payment and rating; the pet membership records its
full list price with a full discount. Equipment bought for the pet contributes to its
own rating.
"""

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core import icons
from n26.core.capture import differences, gang_state
from n26.core.models import Miniature
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled, ledger_for_gang
from n26.core.render import build_model_card, render_gang
from n26.core.render_text import gang_to_text
from n26.core.status import Status
from n26.library.authoring import create_subtype, has_subtypes, targets_gang
from n26.library.authoring import targets_model as targets_model_where
from n26.library.models import Profile
from n26.tests.fixtures import island_props
from n26.tests.sandbox.actions import (
    assign,
    attach,
    buy_weapon_profile,
    create_counter,
    create_hidden,
    create_rule,
    create_wargear,
    create_weapon,
    create_weapon_accessory,
    found_gang,
    give_weapon,
    hire,
    modifier,
    move,
    op_adds_model,
    op_changes_counter,
    remove,
    targets_model,
)
from n26.tests.test_react_helpers import fighter_edit_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def player():
    return User.objects.create_user("tom")


@pytest.fixture
def mastiff_profile(person_type, gang_type, default_pack):
    return Profile.objects.create(
        name="Cyber-mastiff",
        profile_type=person_type,
        gang_type=gang_type,
        price=100,
    )


@pytest.fixture
def mastiff_wargear(mastiff_profile):
    """The purchased wargear grants a pet model."""
    wargear = create_wargear("Cyber-mastiff (pet)")
    modifier(
        "Cyber-mastiff wargear brings a pet",
        targets_model(),
        op_adds_model(mastiff_profile),
        carried_by=wargear,
    )
    return wargear


@pytest.fixture
def gang(gang_type, player):
    return found_gang("The Bad Girls", gang_type, owner=player, budget=1000)


@pytest.fixture
def yolanda(gang, make_profile):
    return hire(gang, make_profile("Escher Ganger"), "Yolanda", paid=55)


@pytest.fixture
def bought(yolanda, mastiff_wargear):

    return assign(mastiff_wargear, miniature=yolanda, paid=100)


def pet_of(gang):
    return Miniature.objects.get(name="Cyber-mastiff", membership__gang=gang)


class TestBuyingAPet:
    def test_the_pet_appears_on_the_roster(self, gang, bought):
        pet = pet_of(gang)
        assert pet.gang == gang
        assert pet.membership.profile.name == "Cyber-mastiff"

    def test_it_is_a_real_model_not_a_computed_one(self, gang, bought):

        pet = pet_of(gang)
        pet.xp = 3
        pet.save(update_fields=["xp"])
        assert Miniature.objects.get(pk=pet.pk).xp == 3

    def test_the_purchase_caused_the_membership(self, gang, bought):
        assert pet_of(gang).membership.caused_by == bought

    def test_the_owner_is_derived_from_that(self, gang, bought, yolanda):
        assert pet_of(gang).owned_by == yolanda
        assert yolanda.owned_by is None


class TestTheMoney:
    def test_the_wargear_carries_the_cost(self, gang, bought):
        assert bought.ledger_entry.paid == 100
        assert bought.ledger_entry.rating_contribution == 100

    def test_the_pet_costs_nothing_but_says_what_it_is_worth(self, gang, bought):
        entry = pet_of(gang).membership.ledger_entry
        assert entry.list_price == 100
        assert entry.discount == 100
        assert entry.paid == 0
        assert entry.rating_contribution == 0
        assert entry.reason == "granted"

    def test_nothing_is_counted_twice(self, gang, bought, yolanda):
        gang.refresh_from_db()
        assert gang.rating == 55 + 100
        assert gang.credits == 1000 - 155
        assert_reconciled(gang)

    def test_the_pet_s_own_rating_is_zero(self, gang, bought):
        pet = pet_of(gang)
        pet.refresh_from_db()
        assert pet.rating == 0

    def test_the_ledger_shows_both_lines(self, gang, bought):
        lines = {str(entry.assignable): entry.paid for entry in ledger_for_gang(gang)}
        assert lines["Cyber-mastiff (pet)"] == 100
        assert lines["Cyber-mastiff"] == 0


class TestThePetsOwnGear:
    def test_gear_bought_for_the_pet_counts_on_its_card(self, gang, bought):
        pet = pet_of(gang)
        assign(create_wargear("Spiked collar"), miniature=pet, paid=15)
        pet.refresh_from_db()
        gang.refresh_from_db()

        assert pet.rating == 15
        assert [e.name for e in build_model_card(pet).equipment] == ["Spiked collar"]
        assert gang.rating == 55 + 100 + 15
        assert_reconciled(gang)

    def test_the_pet_gets_its_own_card(self, gang, bought):
        pet = pet_of(gang)
        give_weapon(pet, create_weapon("Savage bite", profiles=[("Bite", 0)]), paid=0)
        card = build_model_card(pet)
        assert card.name == "Cyber-mastiff"
        assert [w.name for w in card.weapons] == ["Savage bite"]


class TestSellingTheWargear:
    def test_the_pet_leaves_with_it(self, gang, bought):
        pet = pet_of(gang)
        remove(bought)
        pet.refresh_from_db()

        assert pet.membership.archived is True
        assert pet.membership.caused_by == bought

    def test_the_gang_rating_drops_correctly(self, gang, bought, yolanda):
        pet = pet_of(gang)
        assign(create_wargear("Spiked collar"), miniature=pet, paid=15)
        gang.refresh_from_db()
        assert gang.rating == 170

        remove(bought)
        gang.refresh_from_db()

        assert gang.rating == 55
        assert_reconciled(gang)

    def test_the_ledger_remembers_everything(self, gang, bought):
        pet = pet_of(gang)
        assign(create_wargear("Spiked collar"), miniature=pet, paid=15)
        remove(bought, note="sold the mastiff")

        names = sorted(str(entry.assignable) for entry in ledger_for_gang(gang))
        assert "Cyber-mastiff" in names
        assert "Spiked collar" in names

    def test_the_pet_s_gear_is_left_in_limbo(self, gang, bought):
        """Low-level removal archives the caused membership but leaves independently bought
        equipment unarchived on the departed pet. That equipment contributes no active
        roster rating. The removal-page flow handles stashing separately.
        """
        pet = pet_of(gang)
        collar = assign(create_wargear("Spiked collar"), miniature=pet, paid=15)
        remove(bought)

        collar.refresh_from_db()
        assert collar.archived is False
        assert pet_of(gang).membership.archived is True
        gang.refresh_from_db()
        assert gang.rating == 55

    def test_the_money_stays_spent(self, gang, bought):
        remove(bought)
        gang.refresh_from_db()
        assert gang.credits == 1000 - 155


class TestRemovingThroughThePetsCard:
    """A pet leaves with the purchase that brought it into the gang."""

    @pytest.mark.parametrize("act, credits", [("delete", 845), ("refund", 945)])
    def test_the_purchase_leaves_with_the_pet(
        self, client, gang, bought, yolanda, act, credits
    ):
        client.force_login(gang.owner)
        pet = pet_of(gang)

        response = client.post(reverse(f"n26-{act}-fighter", args=[pet.pk]))

        assert response.status_code == 302
        bought.refresh_from_db()
        pet.refresh_from_db()
        gang.refresh_from_db()
        assert bought.archived is True
        assert pet.membership.archived is True
        assert yolanda.membership.archived is False
        assert gang.rating == 55
        assert gang.credits == credits
        assert_reconciled(gang)

    @pytest.mark.parametrize("act", ["delete", "refund"])
    def test_the_confirmation_names_the_purchase(self, client, gang, bought, act):
        client.force_login(gang.owner)
        pet = pet_of(gang)
        url = reverse("n26-gang", args=[gang.pk])

        response = client.get(f"{url}?{act}={pet.pk}")

        assert response.status_code == 200
        leaving = response.context["leaving"]
        assert leaving["purchase"] == "Cyber-mastiff (pet)"
        assert leaving["full_returned"] == "100¢"
        assert leaving["models"] == "Cyber-mastiff"
        body = response.content.decode()
        assert f"This also {act}s Cyber-mastiff (pet)." in body
        assert "Models leaving the roster: Cyber-mastiff." in body
        bought.refresh_from_db()
        assert bought.archived is False
        assert_reconciled(gang)

    @pytest.mark.parametrize("act", ["delete", "refund"])
    @pytest.mark.parametrize("stash", [False, True])
    def test_the_pets_bought_kit_is_removed_or_kept_in_the_stash(
        self, client, gang, bought, act, stash
    ):
        pet = pet_of(gang)
        collar = assign(create_wargear("Spiked collar"), miniature=pet, paid=15)
        client.force_login(gang.owner)
        url = reverse("n26-gang", args=[gang.pk])
        leaving = client.get(f"{url}?{act}={pet.pk}").context["leaving"]
        assert leaving["full_returned"] == "115¢"
        assert leaving["stashable"]
        if act == "refund":
            assert leaving["stash_label"] == "Stash kit, refund 100¢"

        response = client.post(
            reverse(f"n26-{act}-fighter", args=[pet.pk]),
            {"kit": "stash"} if stash else {},
        )

        assert response.status_code == 302
        collar.refresh_from_db()
        bought.refresh_from_db()
        gang.refresh_from_db()
        assert bought.archived is True
        assert collar.archived is not stash
        assert collar.stash_id == (gang.stash.pk if stash else None)
        assert gang.rating == 55
        assert gang.stash_rating == (15 if stash else 0)
        assert gang.credits == 830 + (
            100 + (0 if stash else 15) if act == "refund" else 0
        )
        assert_reconciled(gang)

    def test_a_hidden_part_resolves_to_the_paid_purchase(
        self, client, gang, yolanda, mastiff_profile
    ):
        tag = create_hidden("Mastiff tag")
        modifier(
            "The tag brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=tag,
        )
        collar = assign(create_wargear("Mastiff collar"), miniature=yolanda, paid=100)
        with operation(gang, actor=gang.owner) as op:
            hidden = op.assign(tag, parent=collar, caused_by=collar)
        client.force_login(gang.owner)
        pet = pet_of(gang)
        url = reverse("n26-gang", args=[gang.pk])
        leaving = client.get(f"{url}?refund={pet.pk}").context["leaving"]
        assert leaving["purchase"] == "Mastiff collar"
        assert leaving["full_returned"] == "100¢"

        client.post(reverse("n26-refund-fighter", args=[pet.pk]))

        collar.refresh_from_db()
        hidden.refresh_from_db()
        gang.refresh_from_db()
        assert collar.archived and hidden.archived
        assert gang.credits == 945
        assert gang.rating == 55
        assert_reconciled(gang)

    def test_a_shared_purchase_removes_both_pets_and_their_kit(
        self, client, gang, yolanda, mastiff_wargear, make_profile
    ):
        modifier(
            "The wargear also brings a rat",
            targets_model(),
            op_adds_model(make_profile("Giant rat", price=25)),
            carried_by=mastiff_wargear,
        )
        purchase = assign(mastiff_wargear, miniature=yolanda, paid=150)
        rat = Miniature.objects.get(name="Giant rat", membership__gang=gang)
        kit = assign(create_wargear("Rat collar"), miniature=rat, paid=15)
        client.force_login(gang.owner)
        pet = pet_of(gang)
        url = reverse("n26-gang", args=[gang.pk])
        leaving = client.get(f"{url}?refund={pet.pk}").context["leaving"]
        assert leaving["full_returned"] == "165¢"
        assert "Cyber-mastiff" in leaving["models"]
        assert "Giant rat" in leaving["models"]

        client.post(reverse("n26-refund-fighter", args=[pet.pk]))

        purchase.refresh_from_db()
        rat.refresh_from_db()
        kit.refresh_from_db()
        gang.refresh_from_db()
        assert purchase.archived and rat.membership.archived and kit.archived
        assert gang.rating == 55
        assert gang.credits == 945
        assert_reconciled(gang)

    def test_a_pet_bought_in_the_stash_refunds_only_its_own_purchase(
        self, client, gang, bought, mastiff_wargear
    ):
        purchase = assign(mastiff_wargear, stash=gang.stash, paid=90)
        pet = Miniature.objects.get(membership__caused_by=purchase)
        client.force_login(gang.owner)

        client.post(reverse("n26-refund-fighter", args=[pet.pk]))
        repeated = client.post(reverse("n26-refund-fighter", args=[pet.pk]))

        assert repeated.status_code == 404
        purchase.refresh_from_db()
        bought.refresh_from_db()
        gang.refresh_from_db()
        assert purchase.archived is True
        assert bought.archived is False
        assert gang.rating == 155
        assert gang.credits == 845
        assert_reconciled(gang)

    @pytest.mark.parametrize("act", ["delete", "refund"])
    def test_somebody_else_cannot_remove_the_pet_or_its_purchase(
        self, client, gang, bought, act
    ):
        client.force_login(User.objects.create_user("other-player"))
        pet = pet_of(gang)

        response = client.post(reverse(f"n26-{act}-fighter", args=[pet.pk]))

        assert response.status_code == 404
        bought.refresh_from_db()
        pet.refresh_from_db()
        assert bought.archived is False
        assert pet.membership.archived is False
        assert_reconciled(gang)

    def test_a_model_granted_directly_by_a_fighter_cannot_remove_its_owner(
        self, client, gang, make_profile, mastiff_profile
    ):
        profile = make_profile("Handler", price=55)
        modifier(
            "The handler brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=profile,
        )
        handler = hire(gang, profile, "Handler", paid=55)
        client.force_login(gang.owner)
        pet = pet_of(gang)

        response = client.post(
            reverse("n26-refund-fighter", args=[pet.pk]), follow=True
        )

        assert (
            "You cannot remove Cyber-mastiff on its own." in response.content.decode()
        )
        handler.refresh_from_db()
        pet.refresh_from_db()
        gang.refresh_from_db()
        assert handler.membership.archived is False
        assert pet.membership.archived is False
        assert gang.credits == 945
        assert_reconciled(gang)

    @pytest.mark.parametrize("growth", ["fighters", "kit"])
    def test_more_fighters_or_pet_kit_do_not_add_confirmation_queries(
        self, client, gang, bought, mastiff_wargear, make_profile, growth
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        client.force_login(gang.owner)
        pet = pet_of(gang)
        url = f"{reverse('n26-gang', args=[gang.pk])}?refund={pet.pk}"

        def measure(returned):
            client.get(url)
            with CaptureQueriesContext(connection) as queries:
                response = client.get(url)
            assert response.status_code == 200
            assert response.context["leaving"]["full_returned"] == returned
            return len(queries)

        before = measure("100¢")
        for number in range(3):
            if growth == "fighters":
                fighter = hire(
                    gang, make_profile(f"Ganger {number}"), f"Ganger {number}"
                )
                assign(mastiff_wargear, miniature=fighter, paid=100)
            else:
                assign(create_wargear(f"Pet gear {number}"), miniature=pet, paid=10)

        assert measure("100¢" if growth == "fighters" else "130¢") <= before
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_unlimited_roster_refunds_share_the_purchase_queries(
        self,
        gang_type,
        player,
        mastiff_wargear,
        make_profile,
        django_assert_num_queries,
    ):
        from n26.core.departure import trade_point_refund_ids

        gang = found_gang("Unlimited gang", gang_type, owner=player)
        profile = make_profile("Handler")
        for number in range(4):
            handler = hire(gang, profile, f"Handler {number}")
            assign(mastiff_wargear, miniature=handler, paid=0, trade_points=2)
            with django_assert_num_queries(3):
                eligible = trade_point_refund_ids(gang)
            # Either removing the handler with its kit or removing the pet
            # directly returns the points paid for the collar.
            assert len(eligible) == 2 * (number + 1)

    @pytest.mark.parametrize("points", [0, 2])
    @pytest.mark.parametrize("in_stash", [False, True])
    def test_an_unlimited_gang_can_remove_the_purchase_and_refund_its_trade_points(
        self, client, gang_type, player, mastiff_wargear, make_profile, points, in_stash
    ):
        gang = found_gang("Unlimited gang", gang_type, owner=player)
        fighter = hire(gang, make_profile("Handler"), "Handler")
        purchase = assign(
            mastiff_wargear,
            miniature=None if in_stash else fighter,
            stash=gang.stash if in_stash else None,
            paid=0,
            trade_points=points,
        )
        pet = pet_of(gang)
        client.force_login(player)
        url = reverse("n26-gang", args=[gang.pk])

        edit = client.get(reverse("n26-edit-fighter", args=[pet.pk]))
        assert edit.status_code == 200
        assert edit.context["may_refund"] is bool(points)
        links = {item["href"] for item in fighter_edit_props(edit)["menu"]}
        assert (f"{url}?refund={pet.pk}" in links) is bool(points)
        sheet = island_props(client.get(url).content.decode(), "gang-sheet")
        menu_links = {
            item["href"]
            for member in sheet["members"]
            for item in member["menu"]["items"]
        }
        assert (f"{url}?refund={pet.pk}" in menu_links) is bool(points)
        leaving = client.get(f"{url}?refund={pet.pk}").context["leaving"]
        assert leaving["kind"] == ("refund" if points else "delete")
        if points:
            assert leaving["full_returned"] == "2 trade points"
        client.post(reverse("n26-refund-fighter", args=[pet.pk]))

        purchase.refresh_from_db()
        pet.refresh_from_db()
        assert purchase.archived is True
        assert pet.membership.archived is True
        assert purchase.ledger_entry.trade_points == 0
        assert_reconciled(gang)

    @pytest.mark.parametrize("act, credits", [("delete", 830), ("refund", 1000)])
    def test_removing_the_owner_includes_the_pet_and_its_bought_kit(
        self, client, gang, bought, yolanda, act, credits
    ):
        pet = pet_of(gang)
        kit = assign(create_wargear("Spiked collar"), miniature=pet, paid=15)
        client.force_login(gang.owner)

        client.post(reverse(f"n26-{act}-fighter", args=[yolanda.pk]))

        bought.refresh_from_db()
        pet.refresh_from_db()
        kit.refresh_from_db()
        gang.refresh_from_db()
        assert bought.archived and pet.membership.archived and kit.archived
        assert gang.rating == 0
        assert gang.credits == credits
        assert_reconciled(gang)

    @pytest.mark.parametrize("act, credits", [("delete", 830), ("refund", 885)])
    def test_stashing_the_owners_pet_purchase_keeps_the_pet_in_the_stash(
        self, client, gang, bought, yolanda, act, credits
    ):
        pet = pet_of(gang)
        kit = assign(create_wargear("Spiked collar"), miniature=pet, paid=15)
        client.force_login(gang.owner)
        url = reverse("n26-gang", args=[gang.pk])
        leaving = client.get(f"{url}?{act}={yolanda.pk}").context["leaving"]
        if act == "refund":
            assert leaving["stash_label"] == "Stash kit, refund 55¢"

        client.post(reverse(f"n26-{act}-fighter", args=[yolanda.pk]), {"kit": "stash"})

        bought.refresh_from_db()
        pet.refresh_from_db()
        kit.refresh_from_db()
        yolanda.refresh_from_db()
        gang.refresh_from_db()
        assert yolanda.membership.archived is True
        assert bought.archived is False
        assert pet.membership.archived is False
        assert kit.archived is False
        assert bought.stash_id == kit.stash_id == gang.stash.pk
        assert build_model_card(pet).owner_line == "In the stash"
        assert gang.rating == 0
        assert gang.stash_rating == 115
        assert gang.credits == credits
        assert_reconciled(gang)

    def test_stashing_a_hidden_pet_grant_quotes_only_the_refund_that_returns(
        self, client, gang, yolanda, mastiff_profile
    ):
        tag = create_hidden("Mastiff tag")
        modifier(
            "The tag brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=tag,
        )
        purchase = assign(create_wargear("Mastiff collar"), miniature=yolanda, paid=100)
        with operation(gang, actor=gang.owner) as op:
            hidden = op.assign(tag, miniature=yolanda, caused_by=purchase)
        pet = pet_of(gang)
        kit = assign(create_wargear("Pet gear"), miniature=pet, paid=0, trade_points=2)
        client.force_login(gang.owner)
        url = reverse("n26-gang", args=[gang.pk])

        leaving = client.get(f"{url}?refund={yolanda.pk}").context["leaving"]
        assert leaving["full_returned"] == "155¢ and 2 trade points"
        assert leaving["stash_label"] == "Stash kit, refund 55¢"
        client.post(reverse("n26-refund-fighter", args=[yolanda.pk]), {"kit": "stash"})

        purchase.refresh_from_db()
        hidden.refresh_from_db()
        pet.refresh_from_db()
        kit.refresh_from_db()
        gang.refresh_from_db()
        assert purchase.stash_id == hidden.stash_id == gang.stash.pk
        assert pet.membership.archived is False
        assert kit.miniature_id == pet.pk
        assert kit.ledger_entry.trade_points == 2
        assert gang.credits == 900
        assert_reconciled(gang)


class TestGuards:
    def test_stored_effects_do_not_run_at_read_time(self, gang, bought):
        """Computation must not create additional pet models."""
        from n26.core.card import build_card, build_modifier_index
        from n26.core.effects import compute

        before = Miniature.objects.count()
        card = build_card(yolanda_of(gang), with_statlines=True)
        index = build_modifier_index([n.assignable for n in card.all_nodes()])
        compute(card, index)
        compute(card, index)
        assert Miniature.objects.count() == before

    def test_one_assignment_brings_exactly_one_model(
        self, gang, yolanda, mastiff_profile
    ):

        another = create_wargear("Second collar")
        modifier(
            "Second collar brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=another,
        )
        assign(another, miniature=yolanda, paid=50)
        assert Miniature.objects.filter(name="Cyber-mastiff").count() == 1


def yolanda_of(gang):
    return Miniature.objects.get(name="Yolanda", membership__gang=gang)


class TestRendering:
    def test_the_roster_shows_the_pet_and_its_owner(self, gang, bought):
        pet = pet_of(gang)
        assign(create_wargear("Spiked collar"), miniature=pet, paid=15)
        gang.refresh_from_db()

        sheet = render_gang(gang)
        by_name = {card.name: card for card in sheet.models}
        assert by_name["Cyber-mastiff"].owned_by == "Yolanda"
        assert by_name["Yolanda"].owned_by is None

        text = gang_to_text(gang)
        print("\n" + text)
        assert "Cyber-mastiff — 15cr  (Owned by Yolanda)" in text
        assert "Yolanda — 155cr" in text

    def test_the_owner_s_card_says_the_wargear_brought_a_model(self, gang, bought):

        sheet = render_gang(gang)
        yolanda = next(card for card in sheet.models if card.name == "Yolanda")

        (effect,) = yolanda.effects
        assert effect.description == "adds a Cyber-mastiff"
        assert effect.happened is True
        assert effect.provenance.source == "Cyber-mastiff (pet)"
        assert effect.provenance.source_kind == "wargear"

    def test_rendering_still_breeds_no_pets(self, gang, bought):
        from n26.core.models import Miniature

        before = Miniature.objects.count()
        render_gang(gang)
        render_gang(gang)
        assert Miniature.objects.count() == before


def rename(gang, miniature, name):
    with operation(gang, actor=gang.owner) as op:
        op.rename(miniature, name)


def card_of(sheet, name):
    return next(card for card in [*sheet.models, *sheet.dead] if card.name == name)


def pet_lines(card):
    return [line for line in card.equipment if line.name == "Cyber-mastiff (pet)"]


class TestThePetCardNamesItsOwner:
    """Derive a pet’s owner from its membership cause. Link to active owner cards on the
    roster; stash-held purchases display In the stash.
    """

    def test_the_card_carries_the_owner_and_the_owners_id(self, gang, bought, yolanda):
        sheet = render_gang(gang)
        pet = card_of(sheet, "Cyber-mastiff")
        assert (pet.owned_by, pet.owned_by_id, pet.in_stash) == (
            "Yolanda",
            str(yolanda.pk),
            False,
        )
        assert pet.owner_line == "Owned by Yolanda"
        owner = card_of(sheet, "Yolanda")
        assert (owner.owned_by, owner.owned_by_id, owner.owner_line) == (
            None,
            "",
            "",
        )

    def test_the_gang_sheet_links_the_owners_card(self, client, gang, bought, yolanda):
        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()

        assert f'id="model-{yolanda.pk}"' in body
        assert f'href="#model-{yolanda.pk}"' in body
        # The owner link has an accessible name alongside its icon.
        assert 'aria-label="Owned by Yolanda"' in body
        soup = BeautifulSoup(body, "html.parser")
        link = soup.find("a", attrs={"aria-label": "Owned by Yolanda"})
        icon = BeautifulSoup(str(icons.resolve("cat").body), "html.parser")
        assert [path["d"] for path in link.find_all("path")] == [
            path["d"] for path in icon.find_all("path")
        ]
        members = island_props(body, "gang-sheet")["members"]
        pet = next(member for member in members if member["ownedBy"] == "Yolanda")
        assert pet["ownerHref"] == f"#model-{yolanda.pk}"

    def test_a_reader_who_does_not_own_the_gang_gets_the_link_too(
        self, client, gang, bought, yolanda
    ):
        client.force_login(User.objects.create_user("reader"))
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert f'href="#model-{yolanda.pk}"' in body

    def test_edit_keeps_the_owner_icon_by_the_name(self, client, gang, bought):
        client.force_login(gang.owner)
        url = reverse("n26-edit-fighter", args=[pet_of(gang).pk])
        body = client.get(url).content.decode()

        card = island_props(body, "fighter-edit")["card"]
        assert card["stored"]["ownerLabel"] == "Owned by Yolanda"
        assert not card["ownerLine"]
        assert 'href="#model-' not in body

    def test_a_pet_bought_into_the_stash_says_so(self, gang, mastiff_wargear):
        assign(mastiff_wargear, stash=gang.stash, paid=100)
        sheet = render_gang(gang)
        pet = card_of(sheet, "Cyber-mastiff")
        assert (pet.owned_by, pet.owned_by_id, pet.in_stash) == (None, "", True)
        assert pet.owner_line == "In the stash"
        assert "Cyber-mastiff — 0cr  (In the stash)" in gang_to_text(gang)

    def test_an_owner_who_has_left_the_roster_is_named_in_words(
        self, client, gang, bought, yolanda
    ):
        """Retain the departed owner’s name without linking to an absent roster card."""
        remove(yolanda.membership)

        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Owned by" in body
        assert "Yolanda" in body
        assert f'href="#model-{yolanda.pk}"' not in body
        assert "Yolanda" not in [card.name for card in render_gang(gang).models]

    def test_a_pets_own_page_makes_the_same_queries_as_a_fighters(
        self, client, gang, bought, make_profile
    ):
        """Prefetch pet ownership provenance with the model so owner display adds no
        queries.
        """
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        plain = hire(gang, make_profile("Plain ganger"), "Plain")
        client.force_login(gang.owner)

        def measure(miniature):
            url = reverse("n26-edit-fighter", args=[miniature.pk])
            assert client.get(url).status_code == 200
            with CaptureQueriesContext(connection) as captured:
                assert client.get(url).status_code == 200
            return len(captured.captured_queries)

        assert measure(pet_of(gang)) == measure(plain)

    def test_the_print_page_and_the_text_card_say_the_same_words(
        self, client, gang, bought
    ):
        client.force_login(gang.owner)
        paper = client.get(reverse("n26-print", args=[gang.pk])).content.decode()
        assert "Cyber-mastiff · Owned by Yolanda" in paper
        assert "(Owned by Yolanda)" in gang_to_text(gang)


class TestTheWargearLineNamesThePet:
    """Append renamed, living pets to their granting equipment lines across screen, stash,
    print and text output. Omit names that duplicate the profile name.
    """

    def test_the_line_reads_bare_until_the_pet_is_named(self, gang, bought):
        (line,) = pet_lines(card_of(render_gang(gang), "Yolanda"))
        assert (line.brought_in, line.brought_mark) == ((), "")

    def test_the_line_names_the_pet_once_it_is_named(self, client, gang, bought):
        rename(gang, pet_of(gang), "Fang")

        (line,) = pet_lines(card_of(render_gang(gang), "Yolanda"))
        assert (line.brought_in, line.brought_mark) == (("Fang",), " (Fang)")

        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Cyber-mastiff (pet) (Fang)" in body
        assert "Gear: Cyber-mastiff (pet) (Fang)" in gang_to_text(gang)

    def test_the_stash_line_names_the_pet(self, client, gang, mastiff_wargear):
        assign(mastiff_wargear, stash=gang.stash, paid=100)
        rename(gang, pet_of(gang), "Fang")

        (line,) = render_gang(gang).stash
        assert (line.name, line.brought_in) == ("Cyber-mastiff (pet)", ("Fang",))

        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Cyber-mastiff (pet) (Fang)" in body
        assert 'aria-label="Actions for Cyber-mastiff (pet) (Fang)"' in body
        assert "  Cyber-mastiff (pet) (Fang) — 100cr" in gang_to_text(gang)

    def test_the_print_page_names_the_pet_on_the_card_and_in_the_stash(
        self, client, gang, bought, mastiff_wargear
    ):
        rename(gang, pet_of(gang), "Fang")
        assign(mastiff_wargear, stash=gang.stash, paid=100)
        rename(
            gang,
            Miniature.objects.get(
                membership__gang=gang,
                membership__caused_by__stash_root__isnull=False,
            ),
            "Claw",
        )

        client.force_login(gang.owner)
        paper = client.get(reverse("n26-print", args=[gang.pk])).content.decode()
        assert "Cyber-mastiff (pet) (Fang)" in paper
        assert "Cyber-mastiff (pet) (Claw)" in paper

    def test_a_pet_left_out_of_the_print_is_still_named_on_its_owner(
        self, client, gang, bought, yolanda
    ):
        rename(gang, pet_of(gang), "Fang")
        client.force_login(gang.owner)
        url = reverse("n26-print", args=[gang.pk]) + f"?pick=1&fighters={yolanda.pk}"
        paper = client.get(url).content.decode()
        assert "Cyber-mastiff (pet) (Fang)" in paper
        assert "Owned by" not in paper

    def test_a_dead_pet_comes_off_the_line(self, gang, bought):
        pet = pet_of(gang)
        rename(gang, pet, "Fang")
        with operation(gang, actor=gang.owner) as op:
            op.set_status(pet, Status.DEAD)

        sheet = render_gang(gang)
        (line,) = pet_lines(card_of(sheet, "Yolanda"))
        assert line.brought_in == ()
        # Retain owner provenance on the dead pet’s card.
        assert card_of(sheet, "Fang").owned_by == "Yolanda"

    def test_the_models_own_page_names_the_pet(self, client, gang, bought, yolanda):
        rename(gang, pet_of(gang), "Fang")
        client.force_login(gang.owner)
        url = reverse("n26-edit-fighter", args=[yolanda.pk])
        card = fighter_edit_props(client.get(url))["card"]
        line = next(
            line
            for row in card["details"]
            for part in row["parts"]
            for line in part.get("lines", [])
            if line["text"] == "Cyber-mastiff (pet) (Fang)"
        )
        assert line["actions"]

    def test_a_card_built_alone_looks_the_pet_up_once(self, gang, bought, yolanda):
        """An explicit brought_in mapping avoids the standalone card’s pet lookup."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        rename(gang, pet_of(gang), "Fang")
        owner = Miniature.objects.select_related("membership").get(pk=yolanda.pk)
        own = build_card(owner, with_statlines=True)
        computed = compute(own, build_modifier_index(carriers(own)))

        with CaptureQueriesContext(connection) as given:
            told = build_model_card(owner, card=own, computed=computed, brought_in={})
        with CaptureQueriesContext(connection) as alone:
            found = build_model_card(owner, card=own, computed=computed)

        assert pet_lines(told)[0].brought_in == ()
        assert pet_lines(found)[0].brought_in == ("Fang",)
        assert len(alone.captured_queries) == len(given.captured_queries) + 1

    def test_a_card_whose_kit_brings_nothing_looks_nothing_up(self, gang, yolanda):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        assign(create_wargear("Respirator"), miniature=yolanda, paid=15)
        owner = Miniature.objects.select_related("membership").get(pk=yolanda.pk)
        own = build_card(owner, with_statlines=True)
        computed = compute(own, build_modifier_index(carriers(own)))

        with CaptureQueriesContext(connection) as alone:
            build_model_card(owner, card=own, computed=computed)
        assert len(alone.captured_queries) == 0

    def test_two_collars_with_unnamed_pets_are_two_lines(
        self, gang, bought, yolanda, mastiff_wargear
    ):
        """Keep granting purchases separate even when their unnamed pets produce identical
        display text.
        """
        assign(mastiff_wargear, miniature=yolanda, paid=100)
        assign(mastiff_wargear, stash=gang.stash, paid=100)
        assign(mastiff_wargear, stash=gang.stash, paid=100)

        sheet = render_gang(gang)
        assert [line.count for line in pet_lines(card_of(sheet, "Yolanda"))] == [1, 1]
        assert [line.count for line in sheet.stash] == [1, 1]
        assert all(line.brought_in == () for line in sheet.stash)
        assert "(x2)" not in gang_to_text(gang)

    def test_two_collars_with_pets_of_one_name_are_two_lines(
        self, gang, bought, yolanda, mastiff_wargear
    ):
        assign(mastiff_wargear, miniature=yolanda, paid=100)
        assign(mastiff_wargear, stash=gang.stash, paid=100)
        assign(mastiff_wargear, stash=gang.stash, paid=100)
        for pet in Miniature.objects.filter(
            membership__gang=gang, membership__caused_by__isnull=False
        ):
            rename(gang, pet, "Fang")

        sheet = render_gang(gang)
        on_card = pet_lines(card_of(sheet, "Yolanda"))
        assert [(line.brought_mark, line.count) for line in on_card] == [
            (" (Fang)", 1),
            (" (Fang)", 1),
        ]
        assert [(line.brought_mark, line.count) for line in sheet.stash] == [
            (" (Fang)", 1),
            (" (Fang)", 1),
        ]

    def test_two_collars_whose_pets_have_died_are_two_lines_in_the_stash(
        self, gang, mastiff_wargear
    ):
        assign(mastiff_wargear, stash=gang.stash, paid=100)
        assign(mastiff_wargear, stash=gang.stash, paid=100)
        with operation(gang, actor=gang.owner) as op:
            for pet in Miniature.objects.filter(membership__gang=gang):
                op.set_status(pet, Status.DEAD)

        assert [line.count for line in render_gang(gang).stash] == [1, 1]

    def test_a_card_with_a_stored_effect_but_no_pet_looks_nothing_up(
        self, gang, yolanda, default_pack
    ):
        """Stored counter effects must not trigger pet lookups."""
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        kills = create_counter("Kill Count")
        trophy = create_wargear("Trophy rack", price=10)
        modifier(
            "The rack marks a kill",
            targets_model(),
            op_changes_counter(kills, "add", 1),
            carried_by=trophy,
        )
        assign(kills, miniature=yolanda)
        assign(trophy, miniature=yolanda, paid=10)
        owner = Miniature.objects.select_related("membership").get(pk=yolanda.pk)
        own = build_card(owner, with_statlines=True)
        computed = compute(own, build_modifier_index(carriers(own)))
        assert any(
            getattr(step.modifier.effect, "is_stored", False) for step in computed.plan
        )

        with CaptureQueriesContext(connection) as alone:
            build_model_card(owner, card=own, computed=computed)
        assert len(alone.captured_queries) == 0

    def test_two_named_pets_are_two_lines_on_the_card_and_in_the_stash(
        self, gang, bought, yolanda, mastiff_wargear
    ):
        assign(mastiff_wargear, miniature=yolanda, paid=100)
        for pet, name in zip(
            Miniature.objects.filter(
                membership__gang=gang, membership__caused_by__miniature_root=yolanda
            ).order_by("membership__created"),
            ("Fang", "Claw"),
            strict=True,
        ):
            rename(gang, pet, name)
        for name in ("Rust", "Sprocket"):
            assign(mastiff_wargear, stash=gang.stash, paid=100)
            rename(
                gang,
                Miniature.objects.get(
                    membership__gang=gang,
                    membership__caused_by__stash_root__isnull=False,
                    name="Cyber-mastiff",
                ),
                name,
            )

        sheet = render_gang(gang)
        on_card = pet_lines(card_of(sheet, "Yolanda"))
        assert sorted(line.brought_mark for line in on_card) == [" (Claw)", " (Fang)"]
        assert [line.count for line in on_card] == [1, 1]
        stashed = sheet.stash
        assert sorted(line.brought_mark for line in stashed) == [
            " (Rust)",
            " (Sprocket)",
        ]
        assert [line.count for line in stashed] == [1, 1]
        assert "(x2)" not in gang_to_text(gang)


class TestAPetBroughtByAHiddenPart:
    """Trace pet membership provenance through hidden child assignments to the visible
    equipment line.
    """

    def test_the_kit_line_names_the_pet(self, gang, yolanda, mastiff_profile):
        from n26.tests.sandbox.actions import create_hidden

        tag = create_hidden("The collar's tag brings a mastiff")
        modifier(
            "Collar tag brings a pet",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=tag,
        )
        collar = create_wargear("Mastiff collar", price=100)
        held = assign(collar, miniature=yolanda, paid=100)
        with operation(gang, actor=gang.owner) as op:
            op.assign(tag, parent=held, caused_by=held)
        rename(gang, pet_of(gang), "Fang")

        (line,) = [
            line
            for line in card_of(render_gang(gang), "Yolanda").equipment
            if line.name == "Mastiff collar"
        ]
        assert line.brought_in == ("Fang",)


class TestKitThatBringsTwoModels:
    """One equipment assignment can grant multiple models. Show all renamed pets in roster
    order and keep the equipment line separate.
    """

    @pytest.fixture
    def twin_collar(self, mastiff_profile, make_profile):
        collar = create_wargear("Twin collar", price=150)
        modifier(
            "The twin collar brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=collar,
        )
        modifier(
            "The twin collar brings a rat too",
            targets_model(),
            op_adds_model(make_profile("Giant rat", price=25)),
            carried_by=collar,
        )
        return collar

    def test_the_line_names_both_pets(self, gang, yolanda, twin_collar):
        assign(twin_collar, miniature=yolanda, paid=150)
        pets = Miniature.objects.filter(
            membership__gang=gang, membership__caused_by__isnull=False
        )
        assert pets.count() == 2
        rename(gang, pets.get(name="Cyber-mastiff"), "Fang")
        rename(gang, pets.get(name="Giant rat"), "Rex")

        (line,) = [
            line
            for line in card_of(render_gang(gang), "Yolanda").equipment
            if line.name == "Twin collar"
        ]
        assert line.brought_in == ("Fang", "Rex")
        assert line.brought_mark == " (Fang, Rex)"
        assert "Twin collar (Fang, Rex)" in gang_to_text(gang)

    def test_one_named_and_one_not_names_the_one(self, gang, yolanda, twin_collar):
        assign(twin_collar, miniature=yolanda, paid=150)
        rename(
            gang, Miniature.objects.get(membership__gang=gang, name="Giant rat"), "Rex"
        )
        (line,) = [
            line
            for line in card_of(render_gang(gang), "Yolanda").equipment
            if line.name == "Twin collar"
        ]
        assert line.brought_in == ("Rex",)

    def test_two_such_collars_in_the_stash_are_two_lines(self, gang, twin_collar):
        assign(twin_collar, stash=gang.stash, paid=150)
        assign(twin_collar, stash=gang.stash, paid=150)
        assert [line.count for line in render_gang(gang).stash] == [1, 1]

    def test_a_lone_card_finds_both_in_one_query(self, gang, yolanda, twin_collar):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        assign(twin_collar, miniature=yolanda, paid=150)
        for pet, name in (("Cyber-mastiff", "Fang"), ("Giant rat", "Rex")):
            rename(gang, Miniature.objects.get(membership__gang=gang, name=pet), name)
        owner = Miniature.objects.select_related("membership").get(pk=yolanda.pk)
        own = build_card(owner, with_statlines=True)
        computed = compute(own, build_modifier_index(carriers(own)))

        with CaptureQueriesContext(connection) as alone:
            found = build_model_card(owner, card=own, computed=computed)
        (line,) = [line for line in found.equipment if line.name == "Twin collar"]
        assert line.brought_in == ("Fang", "Rex")
        assert len(alone.captured_queries) == 1


class TestAModelTheGangBrings:
    """A gang-targeting grant creates a gang pet without making each member’s card perform
    a pet lookup.
    """

    def test_a_members_lone_card_looks_nothing_up(self, gang, yolanda, mastiff_profile):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        token = create_wargear("Beastmaster's token", price=100)
        modifier(
            "The token brings the gang a mastiff",
            targets_gang(),
            op_adds_model(mastiff_profile),
            carried_by=token,
        )
        assign(token, gang=gang, paid=100)
        assert Miniature.objects.filter(
            membership__gang=gang, name="Cyber-mastiff"
        ).exists()

        owner = Miniature.objects.select_related("membership").get(pk=yolanda.pk)
        own = build_card(owner, with_statlines=True)
        computed = compute(own, build_modifier_index(carriers(own)))
        assert any(
            isinstance(step.modifier.effect, type(token.modifiers.first().effect))
            for step in computed.plan
        )

        with CaptureQueriesContext(connection) as alone:
            build_model_card(owner, card=own, computed=computed)
        assert len(alone.captured_queries) == 0


class TestAnAccessoryThatBringsAModel:
    """Accessory lines show the pets they grant in screen, print and text output."""

    @pytest.fixture
    def fitted(self, gang, yolanda, mastiff_profile):
        gun = create_weapon("Lasgun", price=15, profiles=[("", 0)])
        leash = create_weapon_accessory("Leash mount", price=100)
        modifier(
            "The leash mount brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=leash,
        )
        held = give_weapon(yolanda, gun, paid=15)
        attach(held, leash, paid=100)
        rename(gang, pet_of(gang), "Fang")
        return held

    def test_the_accessory_line_names_the_pet(self, client, gang, yolanda, fitted):
        (weapon,) = card_of(render_gang(gang), "Yolanda").weapons
        (accessory,) = weapon.accessories
        assert (accessory.name, accessory.brought_in) == ("Leash mount", ("Fang",))

        assert "+ Leash mount (Fang)" in gang_to_text(gang)

        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Leash mount (Fang)" in body
        paper = client.get(reverse("n26-print", args=[gang.pk])).content.decode()
        assert "+ Leash mount (Fang)" in paper
        card = fighter_edit_props(
            client.get(reverse("n26-edit-fighter", args=[yolanda.pk]))
        )["card"]
        entries = [
            entry for weapon in card["weapons"] for entry in weapon["accessories"]
        ]
        line = next(entry for entry in entries if entry["text"] == "Leash mount (Fang)")
        assert line["actions"]


class TestAWeaponThatBringsAModel:
    """Weapon lines append their granted pets after the slot mark. Accessories name their
    own pets separately.
    """

    @pytest.fixture
    def lash(self, mastiff_profile):
        lash = create_weapon("Beast lash", price=60, profiles=[("", 0)], slots=2)
        modifier(
            "The lash brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=lash,
        )
        return lash

    @pytest.fixture
    def armed(self, gang, yolanda, lash):
        held = give_weapon(yolanda, lash, paid=60)
        rename(gang, pet_of(gang), "Fang")
        return held

    def test_the_weapon_line_names_the_pet_after_its_mark(self, gang, armed):
        (weapon,) = card_of(render_gang(gang), "Yolanda").weapons
        assert (weapon.name, weapon.slot_mark, weapon.brought_in) == (
            "Beast lash",
            "*",
            ("Fang",),
        )
        assert weapon.brought_mark == " (Fang)"
        assert "    Beast lash* (Fang) — 60cr" in gang_to_text(gang)

    def test_every_page_that_draws_the_weapons_name_draws_the_pet(
        self, client, gang, yolanda, armed
    ):
        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Beast lash* (Fang)" in body
        paper = client.get(reverse("n26-print", args=[gang.pk])).content.decode()
        assert "Beast lash* (Fang)" in paper
        setup = client.get(reverse("n26-print-setup", args=[gang.pk])).content.decode()
        assert "Beast lash* (Fang)" in setup
        card = fighter_edit_props(
            client.get(reverse("n26-edit-fighter", args=[yolanda.pk]))
        )["card"]
        entries = card["weapons"]
        line = next(entry for entry in entries if entry["name"] == "Beast lash* (Fang)")
        assert line["actions"]

    def test_the_line_reads_bare_until_the_pet_is_named(self, gang, yolanda, lash):
        give_weapon(yolanda, lash, paid=60)
        (weapon,) = card_of(render_gang(gang), "Yolanda").weapons
        assert weapon.brought_in == ()
        assert "Beast lash*" in gang_to_text(gang)
        assert "Beast lash* (" not in gang_to_text(gang)

    def test_a_fitting_names_its_own_pet_and_the_weapon_does_not(
        self, gang, yolanda, armed, make_profile
    ):
        leash = create_weapon_accessory("Leash mount", price=100)
        modifier(
            "The leash mount brings a rat",
            targets_model(),
            op_adds_model(make_profile("Giant rat", price=25)),
            carried_by=leash,
        )
        attach(armed, leash, paid=100)
        rename(
            gang, Miniature.objects.get(membership__gang=gang, name="Giant rat"), "Rex"
        )

        (weapon,) = card_of(render_gang(gang), "Yolanda").weapons
        (accessory,) = weapon.accessories
        assert (weapon.brought_in, accessory.brought_in) == (("Fang",), ("Rex",))
        text = gang_to_text(gang)
        assert "Beast lash* (Fang)" in text
        assert "+ Leash mount (Rex)" in text

    def test_a_lone_card_finds_the_pet_in_one_query(self, gang, yolanda, armed):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        owner = Miniature.objects.select_related("membership").get(pk=yolanda.pk)
        own = build_card(owner, with_statlines=True)
        computed = compute(own, build_modifier_index(carriers(own)))

        with CaptureQueriesContext(connection) as alone:
            (weapon,) = build_model_card(owner, card=own, computed=computed).weapons
        assert weapon.brought_in == ("Fang",)
        assert len(alone.captured_queries) == 1


class TestARuleThatBringsAModel:
    """Rules that grant models display the pet names in screen and text output."""

    def test_the_text_card_names_the_pet_as_the_sheet_does(
        self, client, gang, yolanda, mastiff_profile
    ):
        handler = create_rule("Beast handler")
        modifier(
            "A beast handler keeps a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=handler,
        )
        assign(handler, miniature=yolanda)
        rename(gang, pet_of(gang), "Fang")

        (rule,) = card_of(render_gang(gang), "Yolanda").rules
        assert (rule.name, rule.brought_in) == ("Beast handler", ("Fang",))
        assert "  Rules: Beast handler (Fang)" in gang_to_text(gang)

        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Beast handler (Fang)" in body


class TestANamedProfileThatBringsAModel:
    """Named weapon profiles display their granted pets on the profile line. Pets granted
    by an unnamed own profile appear on the weapon line.
    """

    @pytest.fixture
    def autogun(self, mastiff_profile):
        gun = create_weapon(
            "Autogun", price=15, profiles=[("", 0), ("Beast rounds", 10)]
        )
        modifier(
            "Beast rounds bring a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=gun.profiles.get(name="Beast rounds"),
        )
        return gun

    @pytest.fixture
    def loaded(self, gang, yolanda, autogun):
        held = give_weapon(yolanda, autogun, paid=15)
        buy_weapon_profile(held, autogun.profiles.get(name="Beast rounds"))
        rename(gang, pet_of(gang), "Fang")
        return held

    def test_the_profiles_line_names_the_pet_and_the_weapons_does_not(
        self, gang, loaded
    ):
        (weapon,) = card_of(render_gang(gang), "Yolanda").weapons
        (rounds,) = weapon.named_profiles
        assert (weapon.brought_in, rounds.name, rounds.brought_in) == (
            (),
            "Beast rounds",
            ("Fang",),
        )
        assert rounds.brought_mark == " (Fang)"
        text = gang_to_text(gang)
        assert "      - Beast rounds (Fang) (+10cr)" in text
        assert "Autogun (" not in text

    def test_every_page_that_draws_the_profile_draws_the_pet(
        self, client, gang, yolanda, loaded
    ):
        client.force_login(gang.owner)
        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert "Beast rounds (Fang)" in body
        assert "Autogun (Fang)" not in body
        paper = client.get(reverse("n26-print", args=[gang.pk])).content.decode()
        assert "Beast rounds (Fang)" in paper
        assert "Autogun (Fang)" not in paper
        card = fighter_edit_props(
            client.get(reverse("n26-edit-fighter", args=[yolanda.pk]))
        )["card"]
        entries = [entry for weapon in card["weapons"] for entry in weapon["profiles"]]
        line = next(
            entry for entry in entries if entry["name"] == "Beast rounds (Fang)"
        )
        assert line["actions"]
        assert "Autogun (Fang)" not in {weapon["name"] for weapon in card["weapons"]}
        # The print picker selects the whole weapon assignment, including profiles, so
        # its label combines pet names displayed on separate card lines.
        setup = client.get(reverse("n26-print-setup", args=[gang.pk])).content.decode()
        assert "Autogun (Fang)" in setup

    def test_what_the_unnamed_line_brought_is_written_on_the_weapon(
        self, gang, yolanda, mastiff_profile
    ):
        gun = create_weapon("Lasgun", price=15, profiles=[("", 0)])
        modifier(
            "The lasgun's own line brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=gun.profiles.get(name=""),
        )
        give_weapon(yolanda, gun, paid=15)
        rename(gang, pet_of(gang), "Fang")

        (weapon,) = card_of(render_gang(gang), "Yolanda").weapons
        assert (weapon.brought_in, weapon.own_line.brought_in) == (("Fang",), ())
        assert "    Lasgun (Fang) — 15cr" in gang_to_text(gang)

    def test_a_profile_assigned_straight_to_the_model_names_it_on_its_own_line(
        self, client, gang, yolanda, autogun
    ):
        rounds = autogun.profiles.get(name="Beast rounds")
        assign(rounds, miniature=yolanda, paid=10)
        rename(gang, pet_of(gang), "Fang")

        (weapon,) = card_of(render_gang(gang), "Yolanda").weapons
        (line,) = weapon.named_profiles
        assert (weapon.brought_in, line.brought_in) == ((), ("Fang",))
        assert weapon.total_brought_mark == " (Fang)"
        assert "- Beast rounds (Fang)" in gang_to_text(gang)

        client.force_login(gang.owner)
        setup = client.get(reverse("n26-print-setup", args=[gang.pk])).content.decode()
        assert f"{weapon.name} (Fang)" in setup

    def test_a_lone_card_finds_the_pet_in_one_query(self, gang, yolanda, loaded):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        owner = Miniature.objects.select_related("membership").get(pk=yolanda.pk)
        own = build_card(owner, with_statlines=True)
        computed = compute(own, build_modifier_index(carriers(own)))

        with CaptureQueriesContext(connection) as alone:
            (weapon,) = build_model_card(owner, card=own, computed=computed).weapons
        (rounds,) = weapon.named_profiles
        assert rounds.brought_in == ("Fang",)
        assert len(alone.captured_queries) == 1


class TestTheCaptureNamesThePet:
    """State captures include pet names on granting equipment lines and owner information
    on pet cards, so comparisons detect changes to either relationship.
    """

    def owner_state(self, gang):
        return next(
            model
            for model in gang_state(gang)["models"].values()
            if model["name"] == "Yolanda"
        )

    def test_a_gear_line_is_captured_with_the_pets_name(self, gang, bought):
        rename(gang, pet_of(gang), "Fang")
        assert ("Cyber-mastiff (pet) (Fang)", 100) in self.owner_state(gang)[
            "equipment"
        ]

    def test_losing_the_link_is_a_difference_on_the_owners_line(
        self, gang, yolanda, bought
    ):
        pet = pet_of(gang)
        rename(gang, pet, "Fang")
        before = gang_state(gang)
        rename(gang, pet, "Claw")
        after = gang_state(gang)

        found = differences(before, after)
        assert any(
            path.startswith(f"models.{yolanda.pk}.equipment") for path in found
        ), found

    def pet_state(self, gang):
        return next(
            model
            for model in gang_state(gang)["models"].values()
            if model["name"] == "Cyber-mastiff"
        )

    def test_the_pets_card_is_captured_with_its_owner(self, gang, bought):
        assert self.pet_state(gang)["owner"] == "Owned by Yolanda"

    def test_a_collar_moved_to_another_fighter_is_a_difference_on_the_pet(
        self, gang, bought, make_profile
    ):
        vesna = hire(gang, make_profile("Escher Juve"), "Vesna", paid=30)
        before = gang_state(gang)
        move(bought, to=vesna)
        after = gang_state(gang)

        assert self.pet_state(gang)["owner"] == "Owned by Vesna"
        pet = pet_of(gang)
        assert f"models.{pet.pk}.owner: 'Owned by Yolanda' -> 'Owned by Vesna'" in (
            differences(before, after)
        )

    def test_a_collar_moved_to_the_stash_is_a_difference_on_the_pet(self, gang, bought):
        before = gang_state(gang)
        move(bought, to=gang.stash)
        after = gang_state(gang)

        assert self.pet_state(gang)["owner"] == "In the stash"
        pet = pet_of(gang)
        assert f"models.{pet.pk}.owner: 'Owned by Yolanda' -> 'In the stash'" in (
            differences(before, after)
        )

    def test_a_weapon_its_fitting_and_its_profile_are_captured_with_theirs(
        self, gang, yolanda, mastiff_profile, make_profile
    ):
        gun = create_weapon("Beast lash", price=60, profiles=[("", 0), ("Barbs", 10)])
        modifier(
            "The lash brings a mastiff",
            targets_model(),
            op_adds_model(mastiff_profile),
            carried_by=gun,
        )
        modifier(
            "The barbs bring a rat",
            targets_model(),
            op_adds_model(make_profile("Giant rat", price=25)),
            carried_by=gun.profiles.get(name="Barbs"),
        )
        leash = create_weapon_accessory("Leash mount", price=100)
        modifier(
            "The leash mount brings a hound",
            targets_model(),
            op_adds_model(make_profile("Hound", price=30)),
            carried_by=leash,
        )
        held = give_weapon(yolanda, gun, paid=60)
        buy_weapon_profile(held, gun.profiles.get(name="Barbs"))
        attach(held, leash, paid=100)
        for pet, name in (
            ("Cyber-mastiff", "Fang"),
            ("Giant rat", "Rex"),
            ("Hound", "Bo"),
        ):
            rename(gang, Miniature.objects.get(membership__gang=gang, name=pet), name)

        (weapon,) = self.owner_state(gang)["weapons"]
        name, _, profiles, accessories, _ = weapon
        assert name == "Beast lash (Fang)"
        assert [profile[0] for profile in profiles] == ["", "Barbs (Rex)"]
        assert accessories == ("Leash mount (Bo)",)


class TestAStoredEffectWhoseScopeIsSkipped:
    """A pet already created by a stored effect remains linked to its purchase even when
    later computation skips that effect’s scope. Rendering must read membership
    provenance instead of inferring pet existence from the execution plan.
    """

    def test_a_lone_card_still_names_a_pet_its_skipped_collar_brought(
        self, gang, yolanda, mastiff_profile
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        handler = create_subtype("Beast handler")
        collar = create_wargear("Handler's collar", price=100)
        modifier(
            "A handler's collar brings a mastiff",
            targets_model_where(has_subtypes(handler)),
            op_adds_model(mastiff_profile),
            carried_by=collar,
        )
        assign(collar, miniature=yolanda, paid=100)
        rename(gang, pet_of(gang), "Fang")

        owner = Miniature.objects.select_related("membership").get(pk=yolanda.pk)
        own = build_card(owner, with_statlines=True)
        computed = compute(own, build_modifier_index(carriers(own)))
        (step,) = [
            step
            for step in computed.plan
            if isinstance(step.modifier.effect, type(collar.modifiers.first().effect))
        ]
        assert (step.outcome, step.echoed) == ("skipped", False)

        with CaptureQueriesContext(connection) as alone:
            card = build_model_card(owner, card=own, computed=computed)
        (line,) = [line for line in card.equipment if line.name == "Handler's collar"]
        assert line.brought_in == ("Fang",)
        assert len(alone.captured_queries) == 1


class TestPetsAreNamedInTheOrderTheirCardsDraw:
    """Sort granted pet names using the final roster order after computed category changes."""

    def test_a_refiled_pet_moves_in_the_collar_line_too(
        self, gang, make_profile, default_pack
    ):
        from n26.tests.sandbox.actions import create_category, ef_changes_category

        ranks = {
            name: create_category("Gang List", name, position)
            for position, name in enumerate(["Hound", "Vermin", "Refiled"])
        }
        collar = create_wargear("Twin collar", price=150)
        for beast, rank in (("Hound", "Hound"), ("Giant rat", "Vermin")):
            modifier(
                f"The twin collar brings a {beast.lower()}",
                targets_model(),
                op_adds_model(make_profile(beast, price=25, category=ranks[rank])),
                carried_by=collar,
            )
        assign(collar, stash=gang.stash, paid=150)
        for beast, name in (("Hound", "Fang"), ("Giant rat", "Rex")):
            rename(gang, Miniature.objects.get(membership__gang=gang, name=beast), name)

        def drawn(sheet):
            (line,) = sheet.stash
            cards = [card.name for card in sheet.models if card.name in ("Fang", "Rex")]
            return line.brought_in, tuple(cards)

        assert drawn(render_gang(gang)) == (("Fang", "Rex"), ("Fang", "Rex"))

        refiled = create_subtype("Refiled")
        modifier(
            "A refiled hound sorts last",
            targets_model_where(),
            ef_changes_category(ranks["Refiled"]),
            carried_by=refiled,
        )
        assign(
            refiled, miniature=Miniature.objects.get(membership__gang=gang, name="Fang")
        )

        assert drawn(render_gang(gang)) == (("Rex", "Fang"), ("Rex", "Fang"))


def test_confirming_a_companion_purchase_checks_every_model(
    client, gang, bought, yolanda
):
    pet = pet_of(gang)
    client.force_login(gang.owner)
    sheet = reverse("n26-gang", args=[gang.pk])

    def review(model):
        return client.get(sheet, {"refund": str(model.pk)}).context["leaving"][
            "workflow"
        ]

    linked = review(pet)["offer"]
    assert linked["purchase"] == "Cyber-mastiff (pet)"
    page = review(yolanda)
    assert page["offer"]["staying"] == [pet.name]
    assert page["offer"]["leaving"] == [yolanda.name]
    assert page["offer"]["full"] == "155¢"
    assert page["offer"]["partial"] == "55¢"
    with operation(gang, actor=gang.owner) as op:
        op.rename(pet, "Rex")
    changed = client.post(
        page["commandHref"],
        {"kit": "stash", "request_key": page["offer"]["requestKey"]},
    )
    assert changed.status_code == 409
    assert changed.json()["offer"]["staying"] == ["Rex"]
    assert (
        client.post(
            page["commandHref"],
            {"kit": "stash", "request_key": changed.json()["offer"]["requestKey"]},
        ).status_code
        == 200
    )
    gang.refresh_from_db()
    pet.refresh_from_db()
    bought.refresh_from_db()
    assert not pet.membership.archived and bought.stash_id == gang.stash.pk
    assert gang.credits == 900
    assert_reconciled(gang)
