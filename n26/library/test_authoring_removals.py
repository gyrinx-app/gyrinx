"""Authoring removal confirmations keep their copy, staff gate and POST writes."""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.flags import ALLIANCES
from n26.library.authoring import (
    add_asset_table_entry,
    add_asset_type,
    add_entry,
    add_fighter_group_line,
    add_picklist_member,
    create_asset,
    create_asset_table,
    create_campaign_type,
    create_collection,
    create_fighter_group,
    create_pickable,
    create_picklist,
    create_profile,
    create_slot_type,
    create_wargear,
)
from n26.library.models import (
    AssetTableEntry,
    CollectionEntry,
    FighterGroupLine,
    PicklistMember,
)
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


def test_a_player_cannot_open_an_entry_removal(client, default_pack):
    client.force_login(User.objects.create_user("player"))
    collection = create_collection("House List")
    add_entry(collection, create_wargear("Knife", price=10))
    entry = CollectionEntry.objects.get(collection=collection)

    response = client.get(reverse("authoring-entry-remove", args=[entry.pk]))

    assert response.status_code == 302
    assert CollectionEntry.objects.filter(pk=entry.pk).exists()


def test_entry_removal_confirms_then_stops_listing(client, author, default_pack):
    collection = create_collection("House List")
    add_entry(collection, create_wargear("Knife", price=10))
    entry = CollectionEntry.objects.get(collection=collection)
    url = reverse("authoring-entry-remove", args=[entry.pk])

    props = _confirm(client.get(url), url)
    assert props["title"] == "Stop listing Knife?"
    assert props["submitLabel"] == "Stop listing it"

    assert client.post(url).status_code == 302
    assert not CollectionEntry.objects.filter(pk=entry.pk).exists()


def test_picklist_member_removal_confirms_then_stops_offering(
    client, author, default_pack
):
    slot_type = create_slot_type("Gang Legacy")
    picklist = create_picklist("House Legacies", slot_type)
    member = add_picklist_member(picklist, create_pickable("Cawdor", slot_type))
    url = reverse("authoring-picklist-member-remove", args=[member.pk])

    props = _confirm(client.get(url), url)
    assert props["title"] == "Stop offering Cawdor?"

    assert client.post(url).status_code == 302
    assert not PicklistMember.objects.filter(pk=member.pk).exists()


def test_asset_table_entry_removal_confirms_then_takes_it_off(
    client, author, default_pack
):
    campaign_type = create_campaign_type("Dominion")
    territory = add_asset_type(campaign_type, "Territory", "pooled")
    table = create_asset_table("Dominion Territories", territory, dice="d6")
    entry = add_asset_table_entry(
        table, create_asset("Old Ruins", territory), roll_low=1
    )
    url = reverse("authoring-asset-table-entry-remove", args=[entry.pk])

    props = _confirm(client.get(url), url)
    assert props["title"] == "Take Old Ruins off Dominion Territories?"

    assert client.post(url).status_code == 302
    assert not AssetTableEntry.objects.filter(pk=entry.pk).exists()


def test_fighter_group_line_removal_confirms_then_archives_the_line(
    client, author, default_pack, person_type, gang_type
):
    FeatureFlag.objects.create(slug=ALLIANCES, availability=Availability.EVERYONE)
    group = create_fighter_group("Escort")
    add_fighter_group_line(
        group, create_profile("Guard", person_type, gang_type, price=75), quantity=2
    )
    line = FighterGroupLine.objects.get(group=group)
    url = reverse("authoring-fighter-group-line-remove", args=[line.pk])

    props = _confirm(client.get(url), url)
    assert props["submitLabel"] == "Remove from group"

    assert client.post(url).status_code == 302
    line.refresh_from_db()
    assert line.archived is True
