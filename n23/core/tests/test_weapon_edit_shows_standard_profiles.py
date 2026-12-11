"""The weapon edit page shows a free profile as the weapon's own statline.

Which paid profiles can be added, and at what price, is covered in
``test_edit_single_weapon_no_standard_profiles`` and
``test_edit_single_weapon_profile_cost``.
"""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from n23.content.models import (
    ContentEquipment,
    ContentFighterEquipmentListItem,
    ContentWeaponProfile,
)
from n23.core.models.list import ListFighterEquipmentAssignment

FREE_STATLINE = ["12", "24", "-", "-", "4", "-1", "1", "4+"]


@pytest.mark.django_db
def test_weapon_edit_shows_the_free_profile_statline(
    logged_in_client, make_list, make_list_fighter, weapon_category
):
    lst = make_list("Gang")
    fighter = make_list_fighter(lst, "Grimjaw")
    weapon = ContentEquipment.objects.create(
        name="Boltgun",
        category=weapon_category,
        rarity="C",
        cost="50",
    )
    ContentWeaponProfile.objects.create(
        equipment=weapon,
        name="",
        cost=0,
        rarity="C",
        range_short="12",
        range_long="24",
        strength="4",
        armour_piercing="-1",
        damage="1",
        ammo="4+",
    )
    ContentFighterEquipmentListItem.objects.create(
        fighter=fighter.content_fighter,
        equipment=weapon,
    )
    assignment = ListFighterEquipmentAssignment.objects.create(
        list_fighter=fighter,
        content_equipment=weapon,
    )

    url = reverse(
        "core:list-fighter-weapon-edit",
        args=[lst.id, fighter.id, assignment.id],
    )
    response = logged_in_client.get(url)

    assert response.status_code == 200
    rows = [
        [cell.get_text(" ", strip=True) for cell in row.find_all("td")]
        for row in BeautifulSoup(response.content, "html.parser").select("tr")
    ]
    statlines = [cells for cells in rows if len(cells) > 8 and weapon.name in cells[0]]
    assert statlines, "free profile statline is not on the weapon edit page"
    assert statlines[0][1:] == FREE_STATLINE
