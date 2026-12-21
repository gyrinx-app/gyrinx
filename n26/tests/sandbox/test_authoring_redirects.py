"""Regression tests for authoring redirect destinations.

Verify that validation-error and condition-removal redirects use server-reversed
URLs instead of echoing ``request.path``.
"""

import pytest
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.contrib.messages.storage.fallback import FallbackStorage
from django.contrib.sessions.backends.db import SessionStore
from django.test import RequestFactory
from django.urls import reverse

from n26.library import views
from n26.library.authoring import (
    add_asset_type,
    add_built_in,
    create_asset,
    create_campaign_type,
    create_rule,
    create_subtype,
    ef_adds,
    has_subtypes,
    targets_model,
)
from n26.library.authoring import modifier as create_modifier
from n26.library.models import AssetType, WeaponProfile
from n26.tests.sandbox.actions import create_profile, create_weapon

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_user():
    return User.objects.create_user("redirect-author", is_staff=True)


def _post_with_tainted_path(path, data, user):
    request = RequestFactory().post("/placeholder/", data)
    request.path = path
    request.user = user
    request.session = SessionStore()
    request._messages = FallbackStorage(request)
    return request


def _chips(count):
    return {
        "conditions-TOTAL_FORMS": str(count),
        "conditions-INITIAL_FORMS": "0",
        "conditions-MIN_NUM_FORMS": "0",
        "conditions-MAX_NUM_FORMS": "1000",
    }


def test_asset_type_remove_refusal_ignores_request_path(staff_user, default_pack):
    campaign_type = create_campaign_type("Dominion")
    asset_type = add_asset_type(campaign_type, "Territory", AssetType.Ownership.HOLDING)
    create_asset("Old Ruins", asset_type)
    expected = reverse("authoring-asset-type-remove", args=[asset_type.pk])
    request = _post_with_tainted_path("//evil.com/asset-types/remove/", {}, staff_user)

    response = views.asset_type_remove(request, pk=asset_type.pk)

    assert response.status_code == 302
    assert response.url == expected
    assert AssetType.objects.filter(pk=asset_type.pk).exists()


def test_asset_type_remove_refusal_shows_error_message(
    client, staff_user, default_pack
):
    client.force_login(staff_user)
    campaign_type = create_campaign_type("Dominion")
    asset_type = add_asset_type(campaign_type, "Territory", AssetType.Ownership.HOLDING)
    create_asset("Old Ruins", asset_type)
    url = reverse("authoring-asset-type-remove", args=[asset_type.pk])

    response = client.post(url)

    assert response.status_code == 302
    assert response.url == url
    said = [str(message) for message in get_messages(response.wsgi_request)]
    assert any("Territory" in text or "asset" in text.lower() for text in said)


def test_set_profiles_refusal_ignores_request_path(
    staff_user, person_type, gang_type, default_pack
):
    weapon = create_weapon("Launcher", profiles=[("Frag", 0)])
    smoke = WeaponProfile.objects.create(
        name="Smoke", weapon=weapon, price=10, position=1
    )
    profile = create_profile("Twin gunner", person_type, gang_type, price=50)
    add_built_in(profile, weapon)
    add_built_in(profile, weapon)
    expected = f"{reverse('authoring-set-profiles', args=[profile.built_ins_id])}?weapon={weapon.pk}"
    request = _post_with_tainted_path(
        "//evil.com/sets/profiles/",
        {"weapon": str(weapon.pk), "weapon_profile": str(smoke.pk)},
        staff_user,
    )

    response = views.set_profiles(request, pk=profile.built_ins_id)

    assert response.status_code == 302
    assert response.url == expected


def test_modifier_create_drop_condition_ignores_request_path(staff_user, default_pack):
    rule = create_rule("Berserker")
    champion = create_subtype("Champion")
    leader = create_subtype("Leader")
    expected_base = reverse("authoring-modifier-create")
    request = _post_with_tainted_path(
        "//evil.com/modifiers/new/",
        {
            "act": "compose",
            "for_kind": "rule",
            "for": str(rule.pk),
            "scope_kind": "targets_model",
            "effect_kind": "ef_adds",
            **_chips(2),
            "conditions-0-kind": "has_subtypes",
            "conditions-0-subtypes": [str(champion.pk)],
            "conditions-1-kind": "has_subtypes",
            "conditions-1-subtypes": [str(leader.pk)],
            "drop_condition": "1",
        },
        staff_user,
    )

    response = views.modifier_create(request)

    assert response.status_code == 302
    assert response.url.startswith(f"{expected_base}?")
    assert "conditions-TOTAL_FORMS=1" in response.url


def test_modifier_page_drop_condition_ignores_request_path(staff_user, default_pack):
    champion = create_subtype("Champion")
    leader = create_subtype("Leader")
    mounted = create_subtype("Mounted")
    made = create_modifier(
        "Sample modifier",
        targets_model(has_subtypes(champion)),
        ef_adds(mounted),
    )
    expected_base = reverse("authoring-modifier", args=[made.pk])
    request = _post_with_tainted_path(
        "//evil.com/modifiers/edit/",
        {
            "name": "Sample modifier",
            **_chips(2),
            "conditions-0-kind": "has_subtypes",
            "conditions-0-subtypes": [str(champion.pk)],
            "conditions-1-kind": "has_subtypes",
            "conditions-1-subtypes": [str(leader.pk)],
            "drop_condition": "0",
        },
        staff_user,
    )

    response = views.modifier_page(request, pk=made.pk)

    assert response.status_code == 302
    assert response.url.startswith(f"{expected_base}?")
    assert "conditions-TOTAL_FORMS=1" in response.url


def test_modifier_action_drop_condition_ignores_request_path(staff_user, default_pack):
    rule = create_rule("Berserker")
    champion = create_subtype("Champion")
    leader = create_subtype("Leader")
    expected_base = reverse("authoring-detail", args=["rule", rule.pk])
    request = _post_with_tainted_path(
        "//evil.com/detail/rule/",
        {
            "act": "compose",
            "scope_kind": "targets_model",
            "effect_kind": "ef_adds",
            **_chips(2),
            "conditions-0-kind": "has_subtypes",
            "conditions-0-subtypes": [str(champion.pk)],
            "conditions-1-kind": "has_subtypes",
            "conditions-1-subtypes": [str(leader.pk)],
            "drop_condition": "1",
        },
        staff_user,
    )

    response, form = views._modifier_action(request, "rule", rule, "compose")

    assert form is None
    assert response.status_code == 302
    assert response.url.startswith(f"{expected_base}?")
    assert "conditions-TOTAL_FORMS=1" in response.url
