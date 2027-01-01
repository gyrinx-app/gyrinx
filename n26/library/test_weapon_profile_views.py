"""Weapon-profile authoring pages pass island props and keep staff-only writes."""

import json

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User

from n26.library.authoring import add_weapon_profile, create_weapon
from n26.library.models import WeaponProfile

pytestmark = pytest.mark.django_db


def island_props(response):
    soup = BeautifulSoup(response.content, "html.parser")
    host = soup.select_one('[data-react-name="weapon-profile"]')
    assert host is not None
    return json.loads(soup.find(id=host["data-react-props"]).string)


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


class TestWeaponProfileIslandProps:
    def test_the_edit_page_exposes_prefixed_fields_and_the_native_save(
        self, author, client, default_pack
    ):
        profile = add_weapon_profile(create_weapon("Autogun", price=20), "Warp round")
        response = client.get(f"/n26/authoring/weapon-profiles/{profile.pk}/")
        props = island_props(response)

        assert response.status_code == 200
        assert props["mode"] == "edit"
        assert props["submitLabel"] == "Save changes"
        assert props["sectionTitle"] == "This weapon profile"
        names = [field["name"] for field in props["fields"]]
        assert "edit-name" in names
        assert "edit-price" in names
        assert props["csrfToken"]
        assert b'data-react-name="weapon-profile"' in response.content

    def test_the_add_page_exposes_unprefixed_fields_and_staging(
        self, author, client, default_pack
    ):
        weapon = create_weapon("Autogun", price=20)
        props = island_props(
            client.get(f"/n26/authoring/weapons/{weapon.pk}/add-profile/")
        )

        assert props["mode"] == "add"
        assert props["submitLabel"] == "Add weapon profile"
        assert props["staged"]["name"] == "staged"
        assert props["stagedTitle"] == "Who can see it"
        names = [field["name"] for field in props["fields"]]
        assert "name" in names
        assert "price" in names

    def test_a_plain_user_cannot_read_the_island_props(self, client, default_pack):
        profile = add_weapon_profile(create_weapon("Autogun", price=20))
        client.force_login(User.objects.create_user("player"))
        response = client.get(f"/n26/authoring/weapon-profiles/{profile.pk}/")
        assert response.status_code == 302
        assert "login" in response["Location"]

    def test_a_native_post_still_saves_the_profile(self, author, client, default_pack):
        profile = add_weapon_profile(
            create_weapon("Autogun", price=20), "Warp round", price=10
        )
        response = client.post(
            f"/n26/authoring/weapon-profiles/{profile.pk}/",
            {"edit-name": "Warp shell", "edit-price": "12"},
        )
        assert response.status_code == 302
        profile.refresh_from_db()
        assert (profile.name, profile.price) == ("Warp shell", 12)
        assert WeaponProfile.objects.filter(pk=profile.pk).exists()
