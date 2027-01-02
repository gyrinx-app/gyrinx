"""Slot-type and add-to-option pages embed React island props."""

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.library.authoring import (
    create_pickable,
    create_picklist,
    create_profile,
    create_slot,
    create_slot_type,
    create_weapon,
    offer_option,
)
from n26.library.models import Pickable
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


@pytest.fixture
def legacy(default_pack):
    slot_type = create_slot_type(
        "Gang Legacy", plural_name="Gang Legacies", allows_repeats=False
    )
    cawdor = create_pickable("Cawdor", slot_type)
    houses = create_picklist("House Legacies", slot_type, members=[cawdor])
    create_slot("House legacy", slot_type, houses, label="Gang Legacy")
    return slot_type


def test_slot_type_page_embeds_edit_and_part_forms(author, client, legacy):
    response = client.get(f"/n26/authoring/slot-type/{legacy.pk}/")
    props = island_props(response, "authoring-slot-type")
    assert props["edit"]["submitLabel"] == "Save changes"
    assert props["edit"]["form"]["hidden"][-1] == {"name": "act", "value": "edit"}
    titles = [section["title"] for section in props["sections"]]
    assert titles == ["Pickables", "Picklists", "Slots"]
    pickable_labels = [row["label"] for row in props["sections"][0]["rows"]]
    assert pickable_labels == ["Cawdor"]
    picklist_choices = next(
        field["choices"]
        for field in props["sections"][2]["form"]["fields"]
        if field["name"] == "picklist"
    )
    assert any(choice["label"] == "House Legacies" for choice in picklist_choices)
    ids = [
        field["id"]
        for section in props["sections"]
        for field in section["form"]["fields"]
        if field["name"] == "name"
    ]
    assert ids == ["id_pickable_name", "id_picklist_name", "id_slot_name"]


def test_a_player_cannot_read_slot_type_island_props(client, legacy):
    client.force_login(User.objects.create_user("player"))
    response = client.get(f"/n26/authoring/slot-type/{legacy.pk}/")
    assert response.status_code == 302
    assert "login" in response["Location"]


def test_slot_type_native_posts_still_save_and_create(author, client, legacy):
    saved = client.post(
        f"/n26/authoring/slot-type/{legacy.pk}/",
        {"act": "edit", "edit-name": "Gang Legacy", "edit-plural_name": "Legacies"},
    )
    assert saved.status_code == 302
    legacy.refresh_from_db()
    assert legacy.plural == "Legacies"

    made = client.post(
        f"/n26/authoring/slot-type/{legacy.pk}/",
        {"act": "pickable", "name": "Escher", "qualifier": ""},
    )
    assert made.status_code == 302
    assert Pickable.objects.get(name="Escher").slot_type == legacy


def test_a_refused_slot_type_part_returns_field_errors(author, client, legacy):
    response = client.post(
        f"/n26/authoring/slot-type/{legacy.pk}/",
        {"act": "pickable", "name": "Cawdor"},
    )
    assert response.status_code == 200
    props = island_props(response, "authoring-slot-type")
    name = next(
        field
        for field in props["sections"][0]["form"]["fields"]
        if field["name"] == "name"
    )
    assert name["errors"]
    assert Pickable.objects.filter(name="Cawdor").count() == 1


def test_slot_type_listing_queries_stay_flat_as_parts_grow(author, client, legacy):
    def grow(indices):
        for index in indices:
            create_pickable(f"House {index}", legacy)

    grow(range(2))
    with CaptureQueriesContext(connection) as few:
        assert client.get(f"/n26/authoring/slot-type/{legacy.pk}/").status_code == 200
    grow(range(2, 8))
    with CaptureQueriesContext(connection) as more:
        assert client.get(f"/n26/authoring/slot-type/{legacy.pk}/").status_code == 200
    assert len(more) <= len(few)


def test_option_add_embeds_union_fields_and_existing_members(
    author, client, default_pack, person_type, gang_type
):
    profile = create_profile("Ganger", person_type, gang_type, price=50)
    claw = create_weapon("Assault claw", profiles=[("Standard", 0)])
    option = offer_option(profile, "Claw and baton", price=20, thing=claw)
    response = client.get(reverse("authoring-option-add", args=[option.pk]))
    props = island_props(response, "authoring-option-add")
    assert props["submitLabel"] == "Add it"
    assert props["bringsSaid"] == "Already brings: Assault claw."
    names = [field["name"] for field in props["form"]["fields"]]
    assert "thing_kind" in names
    kind = next(
        field for field in props["form"]["fields"] if field["name"] == "thing_kind"
    )
    assert kind["value"] == "weapon"
    assert props["profilesUrl"] == reverse(
        "authoring-set-profiles", args=[option.default_set_id]
    )


def test_a_player_cannot_open_the_option_add_page(
    client, default_pack, person_type, gang_type
):
    profile = create_profile("Ganger", person_type, gang_type, price=50)
    option = offer_option(
        profile, "Plain", thing=create_weapon("Stub gun", profiles=[("Standard", 0)])
    )
    client.force_login(User.objects.create_user("player"))
    response = client.get(reverse("authoring-option-add", args=[option.pk]))
    assert response.status_code == 302
    assert "login" in response["Location"]


def test_option_add_native_post_still_adds_a_member(
    author, client, default_pack, person_type, gang_type
):
    profile = create_profile("Ganger", person_type, gang_type, price=50)
    claw = create_weapon("Assault claw", profiles=[("Standard", 0)])
    baton = create_weapon("Shock baton", profiles=[("Standard", 0)])
    option = offer_option(profile, "Claw and baton", price=20, thing=claw)
    response = client.post(
        reverse("authoring-option-add", args=[option.pk]),
        {"thing_kind": "weapon", "thing_weapon": str(baton.pk)},
    )
    assert response.status_code == 302
    assert [member.assignable.name for member in option.default_set.members.all()] == [
        "Assault claw",
        "Shock baton",
    ]
