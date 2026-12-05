"""ContentEquipment lists follow the manager order: category name, then name.

Meta.ordering is name only. The manager orders by category name, then
equipment name, then id. weapons() and non_weapons() filter that list;
they do not set an order of their own.
"""

import uuid

import pytest

from n23.content.models import (
    ContentEquipment,
    ContentEquipmentCategory,
    ContentWeaponProfile,
)


def _equipment(category, name, id_int, *, weapon=False):
    # id is the reverse of name order inside the category, so a missing
    # name key cannot pass by falling through to the uuid tie-break.
    item = ContentEquipment.objects.create(
        id=uuid.UUID(int=id_int),
        name=name,
        category=category,
        cost="10",
    )
    if weapon:
        ContentWeaponProfile.objects.create(equipment=item, name="", cost=0)
    return item


def _names(queryset):
    return list(queryset.values_list("name", flat=True))


@pytest.mark.django_db
def test_equipment_is_listed_by_category_then_name():
    """Name-only order would list Aaa before Ccc. Category order does not."""
    later = ContentEquipmentCategory.objects.create(name="Z Category")
    earlier = ContentEquipmentCategory.objects.create(name="A Category")
    created = [
        _equipment(earlier, "Ddd Item", 1),
        _equipment(later, "Bbb Item", 3),
        _equipment(earlier, "Ccc Item", 2),
        _equipment(later, "Aaa Item", 4),
    ]

    assert _names(
        ContentEquipment.objects.filter(id__in=[item.id for item in created])
    ) == [
        "Ccc Item",
        "Ddd Item",
        "Aaa Item",
        "Bbb Item",
    ]


@pytest.mark.django_db
def test_weapons_and_non_weapons_keep_category_then_name():
    """A gun and a pack in the earlier category stay ahead of the later one."""
    guns = ContentEquipmentCategory.objects.create(name="Guns")
    gear = ContentEquipmentCategory.objects.create(name="Gear")
    created = [
        _equipment(guns, "Rifle", 1, weapon=True),
        _equipment(gear, "Zap", 2, weapon=True),
        _equipment(guns, "Blade", 3, weapon=True),
        _equipment(gear, "Tool", 4),
        _equipment(guns, "Armour", 5),
        _equipment(gear, "Pack", 6),
    ]
    listed = ContentEquipment.objects.filter(id__in=[item.id for item in created])

    assert _names(listed.weapons()) == ["Zap", "Blade", "Rifle"]
    assert _names(listed.non_weapons()) == ["Pack", "Tool", "Armour"]
