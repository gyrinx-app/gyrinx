"""What the weapon accessory edit page offers.

Cost arithmetic lives in
``n23/content/tests/test_weapon_accessory_cost_expression.py``. Pack
accessories that are already fitted stay out of the available list in
``test_pack_weapon_accessories.py``. This file checks the default
equipment-list offer: the view's ``accessories`` context.
"""

import pytest
from django.urls import reverse

from n23.content.models import ContentFighterEquipmentListWeaponAccessory

# 25% of the weapon cost, rounded up to the nearest 5. On a 10¢ weapon that is 5.
MASTER_CRAFTED = "ceil(cost_int * 0.25 / 5) * 5"


@pytest.mark.django_db
def test_default_offer_prices_the_expression_and_skips_fitted_and_off_list(
    client,
    user,
    make_list,
    make_list_fighter,
    make_equipment,
    make_weapon_accessory,
):
    lst = make_list("Sump Rats")
    fighter = make_list_fighter(lst, "Vex")
    weapon = make_equipment("Lasgun", category="Weapons", cost="10")
    assignment = fighter.assign(weapon)

    fitted = make_weapon_accessory("Extended Magazine", cost=5)
    offered = make_weapon_accessory(
        "Master Crafted", cost=0, cost_expression=MASTER_CRAFTED
    )
    make_weapon_accessory("Telescopic Sight", cost=15)
    for accessory in (fitted, offered):
        ContentFighterEquipmentListWeaponAccessory.objects.create(
            fighter=fighter.content_fighter,
            weapon_accessory=accessory,
            cost=accessory.cost,
        )
    assignment.weapon_accessories_field.add(fitted)

    client.force_login(user)
    response = client.get(
        reverse(
            "core:list-fighter-weapon-accessories-edit",
            args=[lst.id, fighter.id, assignment.id],
        )
    )

    assert response.status_code == 200
    by_name = {row["name"]: row for row in response.context["accessories"]}
    assert set(by_name) == {"Master Crafted"}
    assert by_name["Master Crafted"]["cost_int"] == 5
    assert by_name["Master Crafted"]["cost_display"] == "5¢"
