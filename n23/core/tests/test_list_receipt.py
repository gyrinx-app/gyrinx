"""User-facing gang and fighter rating receipt.

The page is the balance sheet with the staff reconciliation columns left off.
Its lines have to add up to each fighter's live cost and to the list total.
"""

import uuid

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n23.content.models import ContentFighterEquipmentListItem
from n23.content.models.roll_table import ContentRollTable, ContentRollTableRow
from n23.core.cost.balance_sheet import (
    KIND_ACCESSORIES,
    KIND_BASE,
    PRICING_LIVE,
    PRICING_USER_OVERRIDE,
    AssignmentBalance,
    ComponentLine,
    FighterBalance,
)
from n23.core.handlers.equipment.cost_override import handle_equipment_cost_override
from n23.core.handlers.equipment.purchase import (
    handle_equipment_upgrade,
    handle_weapon_profile_purchase,
)
from n23.core.handlers.fighter.advancement import handle_fighter_advancement
from n23.core.handlers.fighter.edit import handle_fighter_edit
from n23.core.models.list import (
    ListFighter,
    ListFighterAdvancement,
    ListFighterRollResult,
)
from n23.core.models.list.assignment import PinState
from n23.core.tests.test_balance_sheet import (
    buy_accessory,
    buy_equipment,
    force_recompute,
    fresh,
    hire_fighter,
)
from n23.models import FighterCategoryChoices

pytestmark = pytest.mark.django_db


def _receipt_url(lst):
    return reverse("core:list-receipt", args=[lst.id])


def _gang(
    user,
    make_list,
    make_content_fighter,
    content_house,
    make_equipment,
    make_weapon_profile,
    make_weapon_accessory,
    make_equipment_upgrade,
    stash_fighter_type,
):
    """One gang with an override, upgraded weapon, advancement and a linked fighter.

    Built through the same handlers as the app, then recomputed, so the cached
    rating on the list page and the live cost_int() the receipt uses agree.
    """
    lst = make_list("Iron Crown")
    digger = make_content_fighter(
        type="Prospector Digger",
        category=FighterCategoryChoices.JUVE,
        house=content_house,
        base_cost=100,
    )
    bob = hire_fighter(user, lst, digger, name="Bob")

    lasgun = make_equipment("Lasgun", cost=15)
    lasgun_assignment = buy_equipment(user, lst, bob, lasgun)
    profile = make_weapon_profile(lasgun, name="Hotshot", cost=10)
    handle_weapon_profile_purchase(
        user=user,
        lst=fresh(lst),
        fighter=fresh(bob),
        assignment=fresh(lasgun_assignment),
        profile=profile,
    )
    buy_accessory(
        user, lst, bob, lasgun_assignment, make_weapon_accessory("Scope", cost=8)
    )
    upgrade = make_equipment_upgrade(lasgun, "Extended mag", 12)
    handle_equipment_upgrade(
        user=user,
        lst=fresh(lst),
        fighter=fresh(bob),
        assignment=fresh(lasgun_assignment),
        new_upgrades=[upgrade],
    )

    knife = make_equipment("Knife", cost=10)
    knife_assignment = buy_equipment(user, lst, bob, knife)
    handle_equipment_cost_override(
        user=user,
        lst=fresh(lst),
        fighter=fresh(bob),
        assignment=fresh(knife_assignment),
        old_total_cost_override=None,
        new_total_cost_override=4,
    )

    bob = fresh(bob)
    bob.cost_override = 80
    handle_fighter_edit(user=user, fighter=bob, old_cost_override=None)

    ListFighter.objects.filter(pk=bob.pk).update(xp_current=10)
    handle_fighter_advancement(
        user=user,
        fighter=fresh(bob),
        advancement_type=ListFighterAdvancement.ADVANCEMENT_STAT,
        xp_cost=5,
        cost_increase=20,
        advancement_choice="stat_weapon_skill",
        stat_increased="weapon_skill",
    )

    table = ContentRollTable.objects.create(name="Power Boost")
    row = ContentRollTableRow.objects.create(
        table=table, roll_value="1", name="Speed Boost", rating_increase=7
    )
    ListFighterRollResult.objects.create(
        fighter_id=bob.pk, row=row, owner=user, rating_increase=7
    )

    beast_type = make_content_fighter(
        type="Sump Kroc",
        category=FighterCategoryChoices.EXOTIC_BEAST,
        house=content_house,
        base_cost=40,
    )
    beast = hire_fighter(user, lst, beast_type, name="Ripper")
    harness = make_equipment("Beast harness", cost=25)
    harness_assignment = buy_equipment(user, lst, bob, harness)
    harness_assignment.child_fighter = beast
    harness_assignment.save(update_fields=["child_fighter"])

    stash = hire_fighter(user, lst, stash_fighter_type, name="Stash")
    ammo = make_equipment("Ammo cache", cost=5)
    buy_equipment(user, lst, stash, ammo)

    force_recompute(lst)
    lst.refresh_from_db()
    return lst


@pytest.fixture
def gang(
    user,
    make_list,
    make_content_fighter,
    content_house,
    make_equipment,
    make_weapon_profile,
    make_weapon_accessory,
    make_equipment_upgrade,
    stash_fighter_type,
):
    return _gang(
        user,
        make_list,
        make_content_fighter,
        content_house,
        make_equipment,
        make_weapon_profile,
        make_weapon_accessory,
        make_equipment_upgrade,
        stash_fighter_type,
    )


def _row(fighter_balance, label):
    matches = [row for row in fighter_balance.receipt_rows() if row.label == label]
    assert matches, (
        f"no {label!r} row on {fighter_balance.name}: {fighter_balance.receipt_rows()}"
    )
    return matches[0]


def test_receipt_sums_match_fighter_and_list_totals(client, user, gang):
    """Receipt lines add up to cost_int() for every fighter and to the list total."""
    client.force_login(user)
    response = client.get(_receipt_url(gang))
    assert response.status_code == 200

    sheet = response.context["sheet"]
    by_id = {f.pk: f for f in gang.fighters()}

    assert sheet.fighters
    assert sheet.stash is not None
    for balance in sheet.all_fighters:
        fighter = by_id[balance.fighter_id]
        assert balance.computed == fighter.cost_int()
        assert sum(row.amount for row in balance.receipt_rows()) == balance.computed

    bob = next(f for f in sheet.fighters if f.name == "Bob")
    assert bob.base_is_override
    assert _row(bob, "Base cost override").amount == 80
    assert _row(bob, "Lasgun").amount == 15
    assert _row(bob, "Weapon profiles").amount == 10
    assert _row(bob, "Accessories").amount == 8
    assert _row(bob, "Upgrades").amount == 12
    knife = _row(bob, "Knife")
    assert knife.amount == 4
    assert knife.note == "Cost override"
    assert _row(bob, "Advancements").amount == 20
    assert _row(bob, "Roll results").amount == 7

    lasgun = next(a for a in bob.assignments if a.equipment_name == "Lasgun")
    base_line = next(line for line in lasgun.lines if line.kind == "base")
    assert base_line.pricing == "pinned"

    ripper = next(f for f in sheet.fighters if f.name == "Ripper")
    assert ripper.computed == 0
    assert _row(ripper, "Linked to Bob").amount == 0

    assert sheet.stash.computed == by_id[sheet.stash.fighter_id].cost_int()
    assert sheet.computed_rating == sum(
        f.cost_int() for f in by_id.values() if not f.is_stash
    )
    assert sheet.computed_wealth == gang.cost_int()

    body = response.content.decode()
    assert "Gang rating" in body
    assert "Wealth" in body
    assert "Base cost override" in body
    assert "Linked to Bob" in body
    assert "Roll results" in body


def test_receipt_permissions_follow_the_list(client, user, make_user, gang):
    """Whoever can open the list can open the receipt. A missing list is a 404."""
    url = _receipt_url(gang)
    assert client.get(url).status_code == 200

    client.force_login(user)
    assert client.get(url).status_code == 200

    stranger = make_user("stranger", "password")
    client.force_login(stranger)
    assert client.get(url).status_code == 200

    missing = reverse("core:list-receipt", args=[uuid.uuid4()])
    assert client.get(missing).status_code == 404


def test_zero_weapon_base_keeps_the_accessory_line():
    """A free overridden weapon still labels the accessory that adds rating."""
    assignment = AssignmentBalance(
        assignment_id=None,
        equipment_name="Lasgun",
        kind="assigned",
        lines=(
            ComponentLine(KIND_BASE, 0, PRICING_USER_OVERRIDE),
            ComponentLine(KIND_ACCESSORIES, 8, PRICING_LIVE),
        ),
        total_cost_override=None,
        computed=8,
        cached_rating=8,
        dirty=False,
    )
    fighter = FighterBalance(
        fighter_id=uuid.uuid4(),
        name="Bob",
        is_stash=False,
        zero_costed=False,
        base=50,
        advancements=0,
        assignments=(assignment,),
        computed=58,
        cached_rating=58,
        dirty=False,
    )
    rows = {row.label: row for row in fighter.receipt_rows()}
    assert rows["Lasgun"].amount == 0
    assert rows["Lasgun"].note == "Cost override"
    assert rows["Accessories"].amount == 8
    assert sum(row.amount for row in fighter.receipt_rows()) == fighter.computed


def test_receipt_does_not_load_the_action_history(client, user, gang):
    """The receipt does not read every recorded action. That list only grows."""
    client.force_login(user)
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(_receipt_url(gang))
    assert response.status_code == 200
    assert response.context["sheet"].actions == ()
    history = [
        query["sql"]
        for query in ctx.captured_queries
        if "listaction" in query["sql"].lower() and "DISTINCT" not in query["sql"]
    ]
    assert history == []


def test_list_actions_menu_links_to_the_receipt(client, user, gang):
    """The gang actions menu links to the receipt. The rating figure does not."""
    client.force_login(user)
    response = client.get(reverse("core:list", args=[gang.id]))
    assert response.status_code == 200
    content = response.content.decode()
    url = _receipt_url(gang)
    assert content.count(url) == 1
    assert f'href="{url}"' in content
    assert "bi-receipt" in content
    assert "Rating breakdown" not in content


def _stable_query_count(render):
    prev = render()
    for _ in range(3):
        cur = render()
        if cur == prev:
            return cur
        prev = cur
    return prev


def test_receipt_query_count_does_not_grow_per_fighter(
    client, user, make_list, make_content_fighter, content_house, make_equipment
):
    """A second fighter with a source-pinned weapon does not add a query."""
    lst = make_list("Query Gang")
    fighter_type = make_content_fighter(
        type="Ganger",
        category=FighterCategoryChoices.GANGER,
        house=content_house,
        base_cost=50,
    )
    weapon = make_equipment("Autogun", cost=10)
    ContentFighterEquipmentListItem.objects.create(
        fighter=fighter_type, equipment=weapon, cost=10
    )

    def arm(name):
        fighter = hire_fighter(user, lst, fighter_type, name=name)
        buy_equipment(user, lst, fighter, weapon)

    arm("One")
    force_recompute(lst)
    client.force_login(user)
    url = _receipt_url(lst)

    def render():
        with CaptureQueriesContext(connection) as ctx:
            response = client.get(url)
        assert response.status_code == 200
        return len(ctx.captured_queries)

    sheet = client.get(url).context["sheet"]
    base = next(
        line for line in sheet.fighters[0].assignments[0].lines if line.kind == "base"
    )
    assert base.detail == PinState.SOURCE
    assert base.source_repr == ""

    before = _stable_query_count(render)
    arm("Two")
    force_recompute(lst)
    after = _stable_query_count(render)
    assert after == before, f"receipt queries grew from {before} to {after}"
