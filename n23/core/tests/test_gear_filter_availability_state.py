"""Tests for the server-rendered availability-dropdown state on the fighter
gear/weapons filter.

This state used to be mirrored client-side in ``core/static/core/js/index.js``
(the "Equipment list filter toggle functionality" block). That JS was removed
(issue #1867) because the server already renders the complete disabled state
in ``core/includes/fighter_gear_filter.html``. These tests pin that
server-rendered behaviour so the deletion stays safe.
"""

import pytest
from bs4 import BeautifulSoup
from django.db import connection
from django.http import QueryDict
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n23.content.models import (
    ContentAvailabilityPreset,
    ContentEquipmentCategory,
    ContentFighterEquipmentListItem,
    ContentFighterEquipmentListUpgrade,
)


def _availability_button(html):
    """The availability control, addressed by its stable id."""
    return BeautifulSoup(html, "html.parser").find(
        "button", id="availability-dropdown-button"
    )


def _form_query(html, form_id):
    query = QueryDict(mutable=True)
    for field in html.select(f'#{form_id} input[name], input[form="{form_id}"][name]'):
        if field["type"] != "checkbox" or field.has_attr("checked"):
            query.appendlist(field["name"], field.get("value", ""))
    return query


@pytest.mark.django_db
def test_availability_disabled_when_equipment_list_filter_on(
    make_list, make_list_fighter, user
):
    """With ?filter=equipment-list the availability dropdown renders disabled,
    drops its dropdown trigger, and the parent group carries the tooltip."""
    lst = make_list("Test List")
    fighter = make_list_fighter(lst, "Test Fighter")

    client = Client()
    client.force_login(user)

    url = reverse("core:list-fighter-gear-edit", args=[lst.id, fighter.id])
    response = client.get(url, {"filter": "equipment-list"})
    assert response.status_code == 200
    html = response.content.decode()
    button = _availability_button(html)
    assert button is not None

    # The native disabled attribute is the behaviour browsers enforce.
    assert button.has_attr("disabled")
    # The dropdown trigger is dropped while disabled.
    assert button.get("data-bs-toggle") is None
    # The parent group carries the explanatory tooltip.
    assert 'data-bs-toggle="tooltip"' in html
    assert "Availability filters are disabled" in html


@pytest.mark.django_db
def test_availability_enabled_when_equipment_list_filter_off(
    make_list, make_list_fighter, user
):
    """With ?filter=all the availability dropdown renders enabled with its
    dropdown trigger and no disabled tooltip."""
    lst = make_list("Test List")
    fighter = make_list_fighter(lst, "Test Fighter")

    client = Client()
    client.force_login(user)

    url = reverse("core:list-fighter-gear-edit", args=[lst.id, fighter.id])
    response = client.get(url, {"filter": "all"})
    assert response.status_code == 200
    html = response.content.decode()
    button = _availability_button(html)
    assert button is not None

    # Dropdown trigger is present and the button is enabled.
    assert button.get("data-bs-toggle") == "dropdown"
    assert not button.has_attr("disabled")
    assert "Availability filters are disabled" not in html


@pytest.mark.django_db
def test_filter_switch_pairs_checkbox_with_hidden_default(
    make_list, make_list_fighter, user
):
    """The equipment-list filter switch renders a checkbox paired with a hidden
    ``filter`` default. index.js disables the hidden input when the checkbox is
    checked so only one value submits; this pins the markup that pairing relies
    on (issue #1867)."""
    lst = make_list("Test List")
    fighter = make_list_fighter(lst, "Test Fighter")

    client = Client()
    client.force_login(user)

    url = reverse("core:list-fighter-gear-edit", args=[lst.id, fighter.id])
    response = client.get(url, {"filter": "all"})
    assert response.status_code == 200
    html = response.content.decode()

    # Hidden default + the toggle checkbox share the name "filter".
    assert '<input type="hidden" name="filter" value="all"' in html
    assert 'id="filter-switch"' in html
    assert 'name="filter"' in html
    assert 'value="equipment-list"' in html
    # The switch auto-submits the search form on change.
    assert 'data-gy-toggle-submit="search"' in html


@pytest.mark.django_db
@pytest.mark.parametrize("can_buy_any", [False, True])
def test_stash_gear_shows_other_gangs_exclusives_only_when_requested(
    client,
    user,
    make_list,
    make_content_house,
    make_equipment,
    make_equipment_upgrade,
    can_buy_any,
):
    gang = make_list(
        "First gang",
        content_house=make_content_house("First house", can_buy_any=can_buy_any),
    )
    stash = gang.ensure_stash()
    other_stash = make_list(
        "Second gang", content_house=make_content_house("Second house")
    ).ensure_stash()
    category = ContentEquipmentCategory.objects.create(name="Terrain", group="Gear")
    common = make_equipment("Barricades", category=category, rarity="C", cost="10")
    own = make_equipment("First gang terrain", category=category, rarity="E", cost="20")
    other = make_equipment(
        "Second gang terrain", category=category, rarity="E", cost="30"
    )
    ContentFighterEquipmentListItem.objects.create(
        fighter=stash.content_fighter, equipment=common, cost=10
    )
    ContentFighterEquipmentListItem.objects.create(
        fighter=stash.content_fighter, equipment=own, cost=20
    )
    ContentFighterEquipmentListItem.objects.create(
        fighter=other_stash.content_fighter, equipment=other, cost=30
    )
    upgrade = make_equipment_upgrade(own, "Reinforcement", 15)
    ContentFighterEquipmentListUpgrade.objects.create(
        fighter=stash.content_fighter, upgrade=upgrade, cost=5
    )
    client.force_login(user)
    url = reverse("core:list-fighter-gear-edit", args=[gang.id, stash.id])

    with CaptureQueriesContext(connection) as default_queries:
        response = client.get(url)
    assert response.status_code == 200
    assert {item.id for item in response.context["equipment"]} == {common.id, own.id}
    html = BeautifulSoup(response.content, "html.parser")
    assert not html.find(id="availability-dropdown-button").has_attr("disabled")
    assert not html.find(id="other-exclusives").has_attr("checked")
    upgrade_label = html.find("label", attrs={"for": f"upgrade-{upgrade.id}"})
    assert upgrade_label.get_text().split() == ["Reinforcement", "(+5¢)"]

    with CaptureQueriesContext(connection) as opt_in_queries:
        response = client.get(url, {"other_exclusives": "1"})
    assert response.status_code == 200
    assert {item.id for item in response.context["equipment"]} == {
        common.id,
        own.id,
        other.id,
    }
    html = BeautifulSoup(response.content, "html.parser")
    assert html.find(id="other-exclusives").has_attr("checked")
    assert len(opt_in_queries) <= len(default_queries)

    # Choosing Exclusive in Availability still respects which gangs are in scope.
    response = client.get(url, {"al": "E", "mal": "10"})
    assert {item.id for item in response.context["equipment"]} == {own.id}
    response = client.get(url, {"other_exclusives": "1", "al": "E", "q": "Second"})
    assert {item.id for item in response.context["equipment"]} == {other.id}
    response = client.get(url, {"al": ""})
    assert not response.context["equipment"]


@pytest.mark.django_db
def test_stash_gear_purchase_preserves_cleared_availability_limit(
    client, user, make_list, make_equipment
):
    gang = make_list("First gang")
    stash = gang.ensure_stash()
    ContentAvailabilityPreset.objects.create(
        fighter=stash.content_fighter,
        availability_types=["C", "R"],
        max_availability_level=10,
    )
    category = ContentEquipmentCategory.objects.create(name="Terrain", group="Gear")
    gear = make_equipment(
        "Defence tower", category=category, rarity="R", rarity_roll=12, cost="20"
    )
    client.force_login(user)
    url = reverse("core:list-fighter-gear-edit", args=[gang.id, stash.id])

    response = client.get(url)
    assert gear not in response.context["equipment"]

    response = client.get(url, {"mal": "", "other_exclusives": "1"})
    assert gear in response.context["equipment"]
    html = BeautifulSoup(response.content, "html.parser")
    purchase_url = html.find("form", id=f"gear-{gear.id}")["action"]
    response = client.post(purchase_url, {"content_equipment": gear.id}, follow=True)

    assert response.status_code == 200
    assert response.wsgi_request.GET["mal"] == ""
    assert response.wsgi_request.GET["other_exclusives"] == "1"
    assert gear in response.context["equipment"]


@pytest.mark.django_db
def test_stash_gear_search_form_preserves_implicit_availability(
    client, user, make_list, make_content_house, make_equipment
):
    house = make_content_house("First house", can_buy_any=True)
    gang = make_list("First gang", content_house=house)
    stash = gang.ensure_stash()
    ContentAvailabilityPreset.objects.create(
        fighter=stash.content_fighter,
        availability_types=["C", "R"],
        max_availability_level=10,
    )
    category = ContentEquipmentCategory.objects.create(name="Terrain", group="Gear")
    tower = make_equipment(
        "Defence tower", category=category, rarity="R", rarity_roll=12, cost="20"
    )
    ContentFighterEquipmentListItem.objects.create(
        fighter=stash.content_fighter, equipment=tower, cost=20
    )
    client.force_login(user)
    url = reverse("core:list-fighter-gear-edit", args=[gang.id, stash.id])

    response = client.get(url)
    assert tower in response.context["equipment"]
    html = BeautifulSoup(response.content, "html.parser")
    assert html.find(id="mal-value")["form"] == "stash-availability"
    assert html.select_one('button[form="stash-availability"]') is not None
    assert html.find(id="update-filters") is None

    filters = _form_query(html, "search")
    assert "al" not in filters and "mal" not in filters
    filters["q"] = "tower"
    filters["other_exclusives"] = html.find(id="other-exclusives")["value"]
    response = client.get(url, filters)
    assert tower in response.context["equipment"]

    html = BeautifulSoup(response.content, "html.parser")
    filters = _form_query(html, "stash-availability")
    assert filters["other_exclusives"] == "1"
    assert filters["mal"] == "10"
    response = client.get(url, filters)
    assert tower not in response.context["equipment"]
