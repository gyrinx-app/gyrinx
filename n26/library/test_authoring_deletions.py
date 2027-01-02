"""Authoring deletion pages keep staff gates, the plan props and the writes."""

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.library.authoring import create_weapon
from n26.library.models import Weapon
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


def _confirm(response, action):
    props = island_props(response, "confirm-action")
    assert props["action"] == action
    assert props["submitVariant"] == "danger"
    assert props["cancelLabel"] == "Cancel"
    assert props["csrfToken"]
    return props


def test_a_player_cannot_open_a_thing_delete_page(client, default_pack):
    client.force_login(User.objects.create_user("player"))
    weapon = create_weapon("Knife", price=10)

    response = client.get(reverse("authoring-thing-delete", args=["weapon", weapon.pk]))

    assert response.status_code == 302
    assert Weapon.objects.filter(pk=weapon.pk).exists()


def test_an_unused_weapon_delete_page_names_the_row_and_then_deletes_it(
    client, author, default_pack
):
    weapon = create_weapon("Knife", price=10)
    url = reverse("authoring-thing-delete", args=["weapon", weapon.pk])

    props = _confirm(client.get(url), url)
    assert props["title"] == "Delete Knife?"
    assert props["submitLabel"] == "Delete it"
    assert any(alert["title"] == "Nothing else holds it" for alert in props["alerts"])

    response = client.post(url)
    assert response.status_code == 302
    assert response["Location"] == reverse("authoring-leaf", args=["weapon"])
    assert not Weapon.objects.filter(pk=weapon.pk).exists()


def test_the_unused_delete_page_query_count_does_not_grow_with_another_weapon(
    client, author, default_pack
):
    first = create_weapon("Knife", price=10)
    url = reverse("authoring-thing-delete", args=["weapon", first.pk])
    client.get(url)

    with CaptureQueriesContext(connection) as before:
        assert client.get(url).status_code == 200
    create_weapon("Stub gun", price=5)
    with CaptureQueriesContext(connection) as after:
        assert client.get(url).status_code == 200

    assert len(after) == len(before)


def test_staged_delete_with_nothing_staged_offers_no_submit(client, author):
    create_weapon("Lasgun")
    url = reverse("authoring-staged-delete")

    props = _confirm(client.get(url), url)
    assert props["title"] == "Delete everything staged?"
    assert props["submitLabel"] == ""
    assert props["empty"] == "Nothing is staged, so there is nothing to delete."
