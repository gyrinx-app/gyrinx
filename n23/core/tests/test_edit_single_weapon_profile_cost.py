"""What the weapon profile edit page offers to add.

The page lists paid profiles the weapon does not already carry, priced by
``ListFighterEquipmentAssignment.profile_cost_int`` (an equipment-list
override replaces the catalogue cost). Catalogue prices and that override
on an assignment are covered in ``test_models_core``. Free profiles staying
off the list when nothing is held yet is covered in
``test_edit_single_weapon_no_standard_profiles``.
"""

import pytest
from django.urls import reverse

from n23.content.models import (
    ContentEquipment,
    ContentFighterEquipmentListItem,
    ContentWeaponProfile,
)
from n23.core.models.list import ListFighterEquipmentAssignment


@pytest.mark.django_db
def test_edit_page_offers_unassigned_paid_profiles_at_list_price(
    logged_in_client, make_list, make_list_fighter, weapon_category
):
    lst = make_list("Gang")
    fighter = make_list_fighter(lst, "Grimjaw")
    weapon = ContentEquipment.objects.create(
        name="Lasgun",
        category=weapon_category,
        cost="30",
    )
    free = ContentWeaponProfile.objects.create(
        equipment=weapon, name="Standard", cost=0
    )
    held = ContentWeaponProfile.objects.create(
        equipment=weapon, name="Hot-shot", cost=15
    )
    offered = ContentWeaponProfile.objects.create(
        equipment=weapon, name="Krak", cost=20
    )
    ContentFighterEquipmentListItem.objects.create(
        fighter=fighter.content_fighter,
        equipment=weapon,
        weapon_profile=offered,
        cost=8,
    )
    assignment = ListFighterEquipmentAssignment.objects.create(
        list_fighter=fighter,
        content_equipment=weapon,
    )
    assignment.weapon_profiles_field.add(held)

    url = reverse(
        "core:list-fighter-weapon-edit",
        args=[lst.id, fighter.id, assignment.id],
    )
    response = logged_in_client.get(url)

    assert response.status_code == 200
    rows = {row["id"]: row for row in response.context["profiles"]}
    assert set(rows) == {offered.id}
    assert rows[offered.id]["cost_int"] == 8

    html = response.content.decode()
    assert f'name="profile_id" value="{offered.id}"' in html
    assert f'name="profile_id" value="{free.id}"' not in html
    assert f'name="profile_id" value="{held.id}"' not in html
