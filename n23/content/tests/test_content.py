import pytest
from django.core.exceptions import ValidationError

from n23.content.models import (
    ContentEquipment,
    ContentEquipmentUpgrade,
    ContentFighter,
    ContentFighterHouseOverride,
    ContentHouse,
    ContentWeaponProfile,
)
from n23.models import FighterCategoryChoices


@pytest.mark.django_db
def test_fighter_cost_for_house():
    category = FighterCategoryChoices.JUVE
    house = ContentHouse.objects.create(
        name="Squat Prospectors",
    )
    generic_house = ContentHouse.objects.create(
        name="Hangers-on",
        generic=True,
    )
    fighter = ContentFighter.objects.create(
        type="Random Guy",
        category=category,
        house=generic_house,
        base_cost=50,
    )

    assert fighter.cost_for_house(house) == 50

    ContentFighterHouseOverride.objects.create(
        fighter=fighter,
        house=house,
        cost=40,
    )
    assert fighter.cost_for_house(house) == 40
    assert fighter.cost_for_house(generic_house) == 50


@pytest.mark.django_db
def test_content_weapon_profile_validation():
    equipment = ContentEquipment.objects.create(name="Laser Gun")

    # Test valid profile
    profile = ContentWeaponProfile(
        equipment=equipment,
        name="Standard",
        cost=0,
        rarity="C",
        range_short='12"',
        range_long='24"',
        accuracy_short="+1",
        accuracy_long="0",
        strength="4",
        armour_piercing="-1",
        damage="1",
        ammo="4+",
    )
    profile.clean()  # Should not raise any exception

    # Test invalid profile with negative cost
    profile.cost = -10
    with pytest.raises(ValidationError, match="Cost cannot be negative."):
        profile.clean()

    # Test invalid profile with empty name and non-zero cost
    profile.name = ""
    profile.cost = 10
    with pytest.raises(
        ValidationError,
    ):
        profile.clean()

    # Test invalid profile with hyphen in name
    profile.name = "-Special"
    with pytest.raises(ValidationError):
        profile.clean()

    # Test invalid profile with "(Standard)" in name
    profile.name = "(Standard)"
    with pytest.raises(ValidationError):
        profile.clean()

    # Test invalid profile with hyphen in specific fields
    profile.name = "Special"
    profile.range_short = "-"
    profile.clean()
    assert profile.range_short == ""

    profile.range_short = "4"
    profile.clean()
    assert profile.range_short == '4"'


@pytest.mark.django_db
def test_multi_mode_upgrade_cost_keeps_its_own_negative_cost():
    """MULTI mode returns this upgrade's cost, sign included.

    A stack sum of the rung below would be 0. abs() would be 10.
    """
    equipment = ContentEquipment.objects.create(
        name="Laser Gun",
        upgrade_mode=ContentEquipment.UpgradeMode.MULTI,
    )
    ContentEquipmentUpgrade.objects.create(
        equipment=equipment,
        name="Base",
        cost=10,
        position=0,
    )
    discount = ContentEquipmentUpgrade.objects.create(
        equipment=equipment,
        name="Discount",
        cost=-10,
        position=1,
    )

    assert discount.cost_int() == -10
