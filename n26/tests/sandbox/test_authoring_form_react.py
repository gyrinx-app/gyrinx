"""Authoring create and simple forms mount the shared React form island."""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.library.authoring import (
    add_entry,
    create_collection,
    create_picklist,
    create_slot_type,
    create_weapon,
)
from n26.library.models import Rule
from n26.tests.fixtures import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(client):
    person = User.objects.create_user("author", is_staff=True)
    client.force_login(person)
    return person


def form_fields(props):
    names = []
    for section in props["sections"]:
        names.extend(field["name"] for field in section["form"]["fields"])
        names.extend(field["name"] for field in section["form"]["extras"])
    return names


class TestCreatePage:
    def test_staff_see_the_generated_fields_as_props(
        self, author, client, default_pack
    ):
        response = client.get("/n26/authoring/rule/new/")
        props = island_props(response.content, "authoring-form")
        assert "name" in form_fields(props)
        assert props["submitLabel"] == "Create special rule"
        assert any(
            section["title"] == "Who can see it" for section in props["sections"]
        )

    def test_a_player_cannot_open_the_create_page(self, client, default_pack):
        client.force_login(User.objects.create_user("player"))
        assert client.get("/n26/authoring/rule/new/").status_code == 302

    def test_an_invalid_submit_returns_field_errors(self, author, client, default_pack):
        response = client.post("/n26/authoring/rule/new/", {"name": ""})
        assert response.status_code == 200
        props = island_props(response.content, "authoring-form")
        name = next(
            field
            for field in props["sections"][0]["form"]["fields"]
            if field["name"] == "name"
        )
        assert name["errors"]
        assert not Rule.objects.filter(name="").exists()

    def test_a_valid_submit_still_creates_the_row(self, author, client, default_pack):
        response = client.post("/n26/authoring/rule/new/", {"name": "Nerves"})
        assert response.status_code == 302
        assert Rule.objects.filter(name="Nerves").exists()


class TestSimpleForms:
    def test_entry_edit_mounts_the_same_island(self, author, client, default_pack):
        collection = create_collection("House list")
        weapon = create_weapon("Stub gun")
        entry = add_entry(collection, weapon)
        response = client.get(reverse("authoring-entry-edit", args=[entry.pk]))
        assert response.status_code == 200
        props = island_props(response.content, "authoring-form")
        assert props["submitLabel"] == "Save changes"

    def test_trading_post_visit_mounts_the_same_island(
        self, author, client, default_pack
    ):
        response = client.get(reverse("authoring-trading-post-visit"))
        props = island_props(response.content, "authoring-form")
        assert "excluded_gang_types" in form_fields(props)

    def test_picklist_clone_mounts_the_same_island(self, author, client, default_pack):
        picklist = create_picklist("Standard", create_slot_type("Advancement"))
        response = client.get(reverse("authoring-picklist-clone", args=[picklist.pk]))
        props = island_props(response.content, "authoring-form")
        assert "name" in form_fields(props)
        assert props["submitLabel"] == "Clone"
