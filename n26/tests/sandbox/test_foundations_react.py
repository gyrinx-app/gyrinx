"""Foundations and built-in profile pages embed React island props."""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.library.models import ProfileType
from n26.library.standard_content import STANDARD_CONTENT
from n26.tests.sandbox.actions import add_built_in, create_profile, create_weapon
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


def test_foundations_embeds_setup_and_standard_content_props(
    client, author, default_pack
):
    props = island_props(
        client.get(reverse("authoring-foundations")), "authoring-foundations"
    )
    assert props["action"] == reverse("authoring-foundations")
    assert props["progression"]["review"] is False
    assert any(entry["key"] == "model-characteristics" for entry in props["entries"])
    assert props["territoryBoons"] is None
    assert {kind["url"] for kind in props["kinds"]} >= {
        reverse("authoring-leaf", args=["stat"]),
        reverse("authoring-leaf", args=["statline-type"]),
    }


def test_foundations_live_review_embeds_the_signed_plan(client, author, default_pack):
    props = island_props(
        client.get(reverse("authoring-foundations") + "?progression=live"),
        "authoring-foundations",
    )
    assert props["progression"]["review"] is True
    assert props["progression"]["token"]
    assert isinstance(props["progression"]["plan"], list)


def test_foundations_lists_seeded_profile_types(client, author, default_pack):
    STANDARD_CONTENT["model-characteristics"].create()
    props = island_props(
        client.get(reverse("authoring-foundations")), "authoring-foundations"
    )
    names = {row["name"] for row in props["profileTypes"]}
    assert names == {"Fighter", "Vehicle"}
    for profile_type in ProfileType.objects.in_default_pack():
        assert any(
            row["url"]
            == reverse("authoring-detail", args=["profile-type", profile_type.pk])
            for row in props["profileTypes"]
        )


def test_foundations_hides_admin_boon_links_from_staff(client, author, default_pack):
    props = island_props(
        client.get(reverse("authoring-foundations")), "authoring-foundations"
    )
    assert props["territoryBoons"] is None


def test_built_in_profiles_lists_priced_lines_only(
    client, author, default_pack, person_type, gang_type
):
    weapon = create_weapon("Launcher", profiles=[("Frag", 0)])
    from n26.library.models import WeaponProfile

    WeaponProfile.objects.create(name="Smoke", weapon=weapon, price=10, position=1)
    profile = create_profile("Gunner", person_type, gang_type, price=50)
    add_built_in(profile, weapon)
    gun = profile.built_ins.members.get(weapon__isnull=False)
    props = island_props(
        client.get(reverse("authoring-built-in-profiles", args=[gun.pk])),
        "authoring-built-in-profiles",
    )
    labels = [row["label"] for row in props["rows"]]
    assert "Smoke" in labels
    assert "Frag" not in labels
    assert props["picker"] is None
    assert "Free profiles are not listed" not in props["weaponLabel"]
    assert props["weaponLabel"] == "Launcher"


def test_set_profiles_asks_for_a_weapon(
    client, author, default_pack, person_type, gang_type
):
    from n26.library.authoring import create_default_set, offer_option

    weapon = create_weapon("Launcher", profiles=[("Frag", 0), ("Smoke", 10)])
    profile = create_profile("Chooser", person_type, gang_type, price=50)
    add_built_in(profile, weapon)
    rounds = create_default_set("Smoke rounds", price=10)
    offer_option(profile, "Smoke rounds", default_set=rounds)
    props = island_props(
        client.get(reverse("authoring-set-profiles", args=[rounds.pk])),
        "authoring-built-in-profiles",
    )
    assert props["picker"]
    assert any(gun["label"] == "Launcher" for gun in props["picker"])
    assert props["rows"] == []
