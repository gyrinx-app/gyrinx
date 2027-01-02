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
    create_interstitial,
    create_option_group,
    create_pickable,
    create_picklist,
    create_profile,
    create_slot,
    create_slot_type,
    create_wargear,
    create_weapon,
    offer_option,
)
from n26.library.models import (
    AssetTableEntry,
    AssetType,
    CollectionEntry,
    FighterGroupLine,
    InterstitialSlot,
    OptionGroup,
    PicklistMember,
    Weapon,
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


def test_option_set_removal_confirms_then_takes_the_options(
    client, author, default_pack, person_type, gang_type
):
    profile = create_profile("Ganger", person_type, gang_type, price=50)
    group = create_option_group(profile, "Grenades", choose="any")
    offer_option(profile, "Choke gas", price=50, group=group)
    url = reverse("authoring-option-set-remove", args=[group.pk])

    props = _confirm(client.get(url), url)
    assert props["title"] == "Stop offering these options?"
    assert props["sections"][0]["lines"][0]["label"] == "Choke gas"

    assert client.post(url).status_code == 302
    assert not OptionGroup.objects.filter(pk=group.pk).exists()


def test_asset_type_removal_lists_blocking_assets_then_refuses_the_write(
    client, author, default_pack
):
    campaign_type = create_campaign_type("Dominion")
    asset_type = add_asset_type(campaign_type, "Territory", "pooled")
    create_asset("Old Ruins", asset_type)
    url = reverse("authoring-asset-type-remove", args=[asset_type.pk])

    props = _confirm(client.get(url), url)
    assert props["title"] == "Remove the Territory asset type?"
    assert props["sections"][0]["links"][0]["label"] == "Old Ruins"

    response = client.post(url)
    assert response.status_code == 302
    assert response["Location"] == url
    assert AssetType.objects.filter(pk=asset_type.pk).exists()


def test_interstitial_detach_confirms_then_stops_showing_the_slot(
    client, author, default_pack
):
    slot_type = create_slot_type("Legacy")
    slot = create_slot(
        "House legacy", slot_type, create_picklist("House Legacies", slot_type)
    )
    shown = create_interstitial("Outcast archetype", slots=[slot])
    attachment = InterstitialSlot.objects.get()
    url = reverse("authoring-interstitial-detach", args=[attachment.pk])

    props = _confirm(client.get(url), url)
    assert props["title"] == "Stop showing Outcast archetype when House legacy arrives?"
    assert props["submitLabel"] == "Stop showing it"

    assert client.post(url).status_code == 302
    assert not InterstitialSlot.objects.filter(pk=attachment.pk).exists()
    assert shown.pk


def test_merge_asks_for_the_survivor_then_shows_the_plan(client, author, default_pack):
    survivor = create_weapon("Shotgun", price=35, profiles=[("Standard", 0)])
    duplicate = create_weapon(
        "Shotgun", price=35, qualifier="deprecated", profiles=[("Standard", 0)]
    )
    url = reverse("authoring-thing-merge", args=["weapon", duplicate.pk])

    asked_page = client.get(url)
    assert asked_page.context["kind"] == "weapon"
    asked = island_props(asked_page, "thing-merge")
    assert asked["title"] == f"Merge {duplicate.authoring_label} into another weapon?"
    assert asked["readPlanLabel"] == "Read the plan"
    assert asked["plan"] is False

    shown = island_props(client.get(f"{url}?into={survivor.pk}"), "thing-merge")
    assert shown["plan"] is True
    assert shown["into"] == str(survivor.pk)
    assert shown["submitLabel"] == (
        f"Merge {duplicate.authoring_label} into {survivor.authoring_label}"
    )
    assert any("Delete" in line for line in shown["preview"])

    response = client.post(url, {"into": str(survivor.pk)})
    assert response.status_code == 302
    assert not Weapon.objects.filter(pk=duplicate.pk).exists()
    assert Weapon.objects.filter(pk=survivor.pk).exists()


def test_a_player_cannot_open_the_merge_page(client, default_pack):
    client.force_login(User.objects.create_user("player"))
    weapon = create_weapon("Knife", price=10)

    response = client.get(reverse("authoring-thing-merge", args=["weapon", weapon.pk]))

    assert response.status_code == 302
    assert Weapon.objects.filter(pk=weapon.pk).exists()
