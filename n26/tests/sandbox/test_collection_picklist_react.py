"""Collection and picklist table pages mount their React islands."""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.library.authoring import (
    add_picklist_member,
    create_collection,
    create_pickable,
    create_picklist,
    create_slot_type,
    create_wargear,
)
from n26.tests.fixtures import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(client):
    person = User.objects.create_user("author", is_staff=True)
    client.force_login(person)
    return person


class TestCollectionPageIsland:
    def test_staff_see_the_collection_forms_as_props(
        self, author, client, default_pack
    ):
        collection = create_collection("House List")
        response = client.get(
            reverse("authoring-detail", args=["collection", collection.pk])
        )
        props = island_props(response.content, "authoring-collection")
        assert props["edit"]["submitLabel"] == "Save changes"
        assert props["entry"]["act"] == "entry"
        assert props["schema"]["submitLabel"] == "Add section"
        names = [field["name"] for field in props["edit"]["form"]["fields"]]
        extras = [field["name"] for field in props["edit"]["form"]["extras"]]
        assert "edit-name" in names
        assert "edit-qualifier" in extras
        kind = next(
            field
            for field in props["entry"]["form"]["fields"]
            if field["name"] == "thing_kind"
        )
        assert kind["value"] == kind["choices"][0]["value"]
        assert all("&#" not in paragraph for paragraph in props["entry"]["help"])
        assert all("&quot;" not in paragraph for paragraph in props["entry"]["help"])

    def test_a_player_cannot_open_the_collection_page(self, client, default_pack):
        collection = create_collection("House List")
        client.force_login(User.objects.create_user("player"))
        response = client.get(
            reverse("authoring-detail", args=["collection", collection.pk])
        )
        assert response.status_code == 302

    def test_an_invalid_section_returns_the_form_error(
        self, author, client, default_pack
    ):
        collection = create_collection("Affiliations")
        page = reverse("authoring-detail", args=["collection", collection.pk])
        first = client.post(
            page, {"act": "section", "name": "Affiliations", "is_default": "on"}
        )
        assert first.status_code == 302
        again = client.post(
            page, {"act": "section", "name": "Another", "is_default": "on"}
        )
        assert again.status_code == 200
        props = island_props(again.content, "authoring-collection")
        assert props["schema"]["form"]["errors"]
        assert collection.sections.count() == 1

    def test_adding_an_entry_still_writes_through_the_page(
        self, author, client, default_pack
    ):
        blade = create_wargear("Escher blade", price=15)
        collection = create_collection("House List")
        page = reverse("authoring-detail", args=["collection", collection.pk])
        response = client.post(
            page,
            {
                "act": "entry",
                "thing_kind": "wargear",
                "thing_wargear": str(blade.pk),
                "price_override": "10",
            },
        )
        assert response.status_code == 302
        props = island_props(client.get(page).content, "authoring-collection")
        assert props["definition"]["entries"][0]["notes"] == ["10cr here"]


class TestPicklistTableIsland:
    def test_staff_see_bands_coverage_and_the_add_form(
        self, author, client, default_pack
    ):
        slot_type = create_slot_type("Lasting Injury")
        table = create_picklist("Injuries", slot_type, dice="d66", roll_selects="band")
        add_picklist_member(
            table,
            create_pickable("Out Cold", slot_type),
            roll_low=21,
            roll_high=26,
        )
        response = client.get(reverse("authoring-picklist-table", args=[table.pk]))
        props = island_props(response.content, "authoring-picklist-table")
        assert props["members"][0]["band"] == "21-26"
        assert props["members"][0]["label"] == "Out Cold"
        assert "rolls covered" in props["coverage"]["said"]
        assert props["submitLabel"] == "Add result"
        assert any(field["name"] == "pickable" for field in props["form"]["fields"])

    def test_a_player_cannot_open_the_table_page(self, client, default_pack):
        slot_type = create_slot_type("Lasting Injury")
        table = create_picklist("Injuries", slot_type, dice="d6", roll_selects="band")
        client.force_login(User.objects.create_user("player"))
        response = client.get(reverse("authoring-picklist-table", args=[table.pk]))
        assert response.status_code == 302

    def test_adding_a_result_still_writes_through_the_page(
        self, author, client, default_pack
    ):
        slot_type = create_slot_type("Lasting Injury")
        table = create_picklist("Injuries", slot_type, dice="d6", roll_selects="band")
        pickable = create_pickable("Eye Injury", slot_type)
        response = client.post(
            reverse("authoring-picklist-table", args=[table.pk]),
            {
                "pickable": str(pickable.pk),
                "label_override": "",
                "position": "0",
                "roll_low": "1",
                "roll_high": "1",
            },
        )
        assert response.status_code == 302
        props = island_props(
            client.get(reverse("authoring-picklist-table", args=[table.pk])).content,
            "authoring-picklist-table",
        )
        assert props["members"][0]["label"] == "Eye Injury"
        assert props["members"][0]["band"] == "1"
