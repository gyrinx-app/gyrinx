"""Default equipment can name the upgrade that comes with it.

A default assignment is free kit. The chosen upgrade is shown on the virtual
assignment, copied when the fighter converts or is cloned, and stays at 0.
SINGLE equipment keeps one upgrade whose live price is the cumulative stack.
MULTI equipment prices each extra upgrade on its own.
"""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n23.content.admin import ContentFighterDefaultAssignmentAdminForm
from n23.content.models import (
    ContentEquipment,
    ContentEquipmentUpgrade,
    ContentFighterDefaultAssignment,
    ContentModFighterStat,
)
from n23.core.models.list import ListFighter, PinState
from n23.core.models.pack import CustomContentPackItem


def _upgrade(equipment, name, cost, position=0):
    return ContentEquipmentUpgrade.objects.create(
        equipment=equipment, name=name, cost=cost, position=position
    )


def _default(fighter, equipment, *upgrades):
    assignment = ContentFighterDefaultAssignment.objects.create(
        fighter=fighter, equipment=equipment
    )
    if upgrades:
        assignment.upgrades_field.set(upgrades)
    return assignment


def _hire(make_list, make_list_fighter, content_fighter, name="Gang"):
    lst = make_list(name)
    fighter = make_list_fighter(lst, "Hired", content_fighter=content_fighter)
    return lst, fighter


@pytest.mark.django_db
def test_virtual_assignment_shows_default_upgrade_at_zero_cost(
    content_house,
    make_content_fighter,
    make_equipment,
    make_list,
    make_list_fighter,
    content_equipment_categories,
):
    """SINGLE default kit shows the chosen upgrade and does not charge for it."""
    armour = make_equipment(
        "Mesh Armour",
        category=content_equipment_categories[0],
        cost=40,
        upgrade_mode=ContentEquipment.UpgradeMode.SINGLE,
    )
    tier = _upgrade(armour, "Light", 25, position=0)
    mod = ContentModFighterStat.objects.create(
        stat="movement", mode="improve", value="1"
    )
    tier.modifiers.add(mod)
    fighter_type = make_content_fighter("Ganger", "GANGER", content_house, 100)
    default = _default(fighter_type, armour, tier)
    _, fighter = _hire(make_list, make_list_fighter, fighter_type)

    assert fighter.cost_int() == 100
    virtual = fighter.assignments()[0]
    assert virtual.kind() == "default"
    assert virtual._assignment == default
    assert virtual.active_upgrade().name == "Light"
    assert virtual.active_upgrade_cost_int == 0
    assert virtual.active_upgrades_display == [
        {"name": "Light", "cost_display": "+0¢", "cost_int": 0, "upgrade": tier},
    ]
    assert virtual.cost_int() == 0
    assert mod in virtual.mods


@pytest.mark.django_db
def test_virtual_assignment_lists_each_multi_upgrade_at_zero_cost(
    content_house,
    make_content_fighter,
    make_equipment,
    make_list,
    make_list_fighter,
    content_equipment_categories,
):
    """MULTI default kit lists every chosen upgrade. None of them adds a price."""
    rig = make_equipment(
        "Gene Rig",
        category=content_equipment_categories[0],
        cost=30,
        upgrade_mode=ContentEquipment.UpgradeMode.MULTI,
    )
    alpha = _upgrade(rig, "Alpha", 20)
    beta = _upgrade(rig, "Beta", 30)
    fighter_type = make_content_fighter("Ganger", "GANGER", content_house, 80)
    _default(fighter_type, rig, alpha, beta)
    _, fighter = _hire(make_list, make_list_fighter, fighter_type, name="Multi Gang")

    virtual = fighter.assignments()[0]
    assert virtual.active_upgrade() is None
    assert [row["name"] for row in virtual.active_upgrades_display] == [
        "Alpha",
        "Beta",
    ]
    assert {row["cost_int"] for row in virtual.active_upgrades_display} == {0}
    assert fighter.cost_int() == 80


@pytest.mark.django_db
def test_convert_copies_default_upgrade_and_keeps_it_free(
    content_house,
    make_content_fighter,
    make_equipment,
    make_list,
    make_list_fighter,
    content_equipment_categories,
):
    """Converting default kit copies the upgrade and leaves its price at 0."""
    armour = make_equipment(
        "Carapace",
        category=content_equipment_categories[0],
        cost=50,
        upgrade_mode=ContentEquipment.UpgradeMode.SINGLE,
    )
    _upgrade(armour, "Tier 1", 20, position=0)
    tier_2 = _upgrade(armour, "Tier 2", 30, position=1)
    fighter_type = make_content_fighter("Champion", "CHAMPION", content_house, 120)
    default = _default(fighter_type, armour, tier_2)
    _, fighter = _hire(make_list, make_list_fighter, fighter_type, name="Convert Gang")

    fighter.convert_default_assignment(default)
    fighter = ListFighter.objects.get(pk=fighter.pk)

    direct = fighter._direct_assignments().get()
    assert list(direct.upgrades_field.all()) == [tier_2]
    assert direct.from_default_assignment == default
    assert direct.cost_override == 0
    assert direct.upgrade_cost_int() == 0
    assert direct.cost_int() == 0
    assert fighter.cost_int() == 120
    row = direct.upgrade_rows.get()
    assert (row.pinned_amount, row.pin_state) == (None, PinState.UNPINNED)

    virtual = fighter.assignments()[0]
    assert virtual.kind() == "assigned"
    assert virtual.active_upgrade_cost_int == 0
    assert virtual.active_upgrades_display[0]["name"] == "Tier 2"


@pytest.mark.django_db
def test_converted_single_and_multi_upgrades_follow_live_pricing(
    content_house,
    make_content_fighter,
    make_equipment,
    make_list,
    make_list_fighter,
    content_equipment_categories,
):
    """A later upgrade uses live SINGLE cumulative or MULTI per-upgrade pricing.

    The upgrade that came with the default stays free. One that did not is
    priced the same way as a purchase.
    """
    stack = make_equipment(
        "Stack Gun",
        category=content_equipment_categories[0],
        cost=10,
        upgrade_mode=ContentEquipment.UpgradeMode.SINGLE,
    )
    low = _upgrade(stack, "Low", 20, position=0)
    high = _upgrade(stack, "High", 30, position=1)
    stack_fighter = make_content_fighter("Stack", "GANGER", content_house, 50)
    stack_default = _default(stack_fighter, stack, low)
    _, hired = _hire(make_list, make_list_fighter, stack_fighter, name="Stack Gang")
    hired.convert_default_assignment(stack_default)
    hired = ListFighter.objects.get(pk=hired.pk)
    direct = hired._direct_assignments().get()
    direct.upgrades_field.set([high])
    direct = type(direct).objects.get(pk=direct.pk)
    # High is not the default rung, so the price is the whole stack: 20 + 30.
    assert direct.upgrade_cost_int() == 50

    options = make_equipment(
        "Option Rig",
        category=content_equipment_categories[0],
        cost=10,
        upgrade_mode=ContentEquipment.UpgradeMode.MULTI,
    )
    kept = _upgrade(options, "Kept", 15)
    extra = _upgrade(options, "Extra", 40)
    options_fighter = make_content_fighter("Options", "GANGER", content_house, 50)
    options_default = _default(options_fighter, options, kept)
    _, hired_options = _hire(
        make_list, make_list_fighter, options_fighter, name="Options Gang"
    )
    hired_options.convert_default_assignment(options_default)
    hired_options = ListFighter.objects.get(pk=hired_options.pk)
    direct_options = hired_options._direct_assignments().get()
    direct_options.upgrades_field.add(extra)
    direct_options = type(direct_options).objects.get(pk=direct_options.pk)
    # Kept is free kit. Extra is priced on its own, not added to Kept.
    assert direct_options.upgrade_cost_int() == 40
    assert hired_options.cost_int() == 50 + 40


@pytest.mark.django_db
def test_clone_keeps_a_converted_default_upgrade(
    content_house,
    make_content_fighter,
    make_equipment,
    make_list,
    make_list_fighter,
    content_equipment_categories,
):
    armour = make_equipment(
        "Clone Armour",
        category=content_equipment_categories[0],
        cost=20,
    )
    upgrade = _upgrade(armour, "Plated", 35)
    fighter_type = make_content_fighter("Clone", "GANGER", content_house, 60)
    default = _default(fighter_type, armour, upgrade)
    _, fighter = _hire(make_list, make_list_fighter, fighter_type, name="Clone Gang")
    fighter.convert_default_assignment(default)

    cloned = fighter.clone(name="Cloned")
    cloned_direct = cloned._direct_assignments().get()
    assert upgrade in cloned_direct.upgrades_field.all()
    assert cloned_direct.from_default_assignment == default
    assert cloned_direct.upgrade_cost_int() == 0
    assert default in cloned.disabled_default_assignments.all()


@pytest.mark.django_db
def test_copy_to_house_copies_default_upgrades(
    content_house,
    make_content_house,
    make_content_fighter,
    make_equipment,
    content_equipment_categories,
):
    armour = make_equipment(
        "House Armour",
        category=content_equipment_categories[0],
        cost=15,
    )
    upgrade = _upgrade(armour, "House Plate", 12)
    fighter_type = make_content_fighter("House Ganger", "GANGER", content_house, 40)
    _default(fighter_type, armour, upgrade)

    copied = fighter_type.copy_to_house(make_content_house("Other House"))
    copied_default = ContentFighterDefaultAssignment.objects.get(
        fighter=copied, equipment=armour
    )
    assert upgrade in copied_default.upgrades_field.all()


@pytest.mark.django_db
def test_pack_scoped_default_upgrade_shows_on_the_list(
    client,
    user,
    pack,
    content_house,
    make_content_fighter,
    make_equipment,
    make_list,
    make_list_fighter,
    content_equipment_categories,
):
    """A pack-only upgrade on a default assignment is visible to a subscriber."""
    armour = make_equipment(
        "Pack Armour",
        category=content_equipment_categories[0],
        cost=20,
    )
    upgrade = _upgrade(armour, "Pack Plate", 45)
    CustomContentPackItem.objects.create(
        pack=pack,
        content_type=ContentType.objects.get_for_model(upgrade),
        object_id=upgrade.pk,
        owner=pack.owner,
    )
    assert not ContentEquipmentUpgrade.objects.filter(pk=upgrade.pk).exists()

    fighter_type = make_content_fighter("Pack Ganger", "GANGER", content_house, 70)
    default = _default(fighter_type, armour, upgrade)
    lst, fighter = _hire(make_list, make_list_fighter, fighter_type, name="Pack Gang")
    lst.packs.add(pack)

    plain = ListFighter.objects.get(pk=fighter.pk)
    assert plain.assignments()[0].active_upgrade() is None

    prefetched = ListFighter.objects.with_related_data().get(pk=fighter.pk)
    shown = prefetched.assignments()[0]
    assert shown.active_upgrade().pk == upgrade.pk
    assert shown.active_upgrade_cost_int == 0
    assert shown.cost_int() == 0

    client.force_login(user)
    response = client.get(reverse("core:list", args=(lst.id,)))
    assert response.status_code == 200
    assert b"Pack Plate" in response.content
    assert b"+45" not in response.content

    fighter.convert_default_assignment(default)
    from n23.core.models.list import ListFighterEquipmentAssignment

    converted = ListFighterEquipmentAssignment.objects.with_related_data().get(
        list_fighter=fighter, from_default_assignment=default
    )
    # The default manager hides the pack row. The prefetched relation does not.
    assert [row.pk for row in converted.upgrades_field.all()] == [upgrade.pk]
    assert converted.upgrade_cost_int() == 0
    row = converted.upgrade_rows.get()
    assert (row.pinned_amount, row.pin_state) == (None, PinState.UNPINNED)


@pytest.mark.django_db
def test_list_page_upgrade_queries_do_not_grow_with_fighters(
    client,
    user,
    content_house,
    make_content_fighter,
    make_equipment,
    make_list,
    make_list_fighter,
    content_equipment_categories,
):
    """Showing default upgrades is one prefetch, not a query per fighter."""
    armour = make_equipment(
        "Query Armour",
        category=content_equipment_categories[0],
        cost=10,
    )
    upgrade = _upgrade(armour, "Query Plate", 8)
    fighter_type = make_content_fighter("Query Ganger", "GANGER", content_house, 40)
    _default(fighter_type, armour, upgrade)

    def upgrade_queries(fighter_count, gang_name):
        lst = make_list(gang_name)
        for index in range(fighter_count):
            make_list_fighter(lst, f"Fighter {index}", content_fighter=fighter_type)
        client.force_login(user)
        with CaptureQueriesContext(connection) as ctx:
            response = client.get(reverse("core:list", args=(lst.id,)))
        assert response.status_code == 200
        assert b"Query Plate" in response.content
        return sum(
            1
            for query in ctx.captured_queries
            if "contentequipmentupgrade" in query["sql"]
        )

    one = upgrade_queries(1, "One Gang")
    three = upgrade_queries(3, "Three Gang")
    assert one == three
    assert one > 0


@pytest.mark.django_db
def test_default_assignment_upgrade_rules(
    content_house,
    make_content_fighter,
    make_equipment,
    content_equipment_categories,
):
    """The upgrade has to belong to the equipment, and SINGLE takes one."""
    armour = make_equipment(
        "Rule Armour",
        category=content_equipment_categories[0],
        cost=10,
        upgrade_mode=ContentEquipment.UpgradeMode.SINGLE,
    )
    other = make_equipment(
        "Other Armour",
        category=content_equipment_categories[0],
        cost=10,
    )
    first = _upgrade(armour, "First", 5, position=0)
    second = _upgrade(armour, "Second", 5, position=1)
    foreign = _upgrade(other, "Foreign", 5)
    fighter_type = make_content_fighter("Rules", "GANGER", content_house, 30)
    default = _default(fighter_type, armour, first)
    default.full_clean()

    default.upgrades_field.set([first, second])
    with pytest.raises(ValidationError, match="one upgrade"):
        default.full_clean()

    default.upgrades_field.set([foreign])
    with pytest.raises(ValidationError, match="same equipment"):
        default.full_clean()

    form = ContentFighterDefaultAssignmentAdminForm(instance=default)
    assert set(form.fields["upgrades_field"].queryset) == {first, second}

    rejected = ContentFighterDefaultAssignmentAdminForm(
        data={
            "fighter": fighter_type.pk,
            "equipment": armour.pk,
            "cost": 0,
            "upgrades_field": [str(first.pk), str(second.pk)],
        },
        instance=default,
    )
    assert not rejected.is_valid()
    assert "one upgrade" in rejected.errors["upgrades_field"][0]
