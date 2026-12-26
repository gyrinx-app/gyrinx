"""Profile type modifiers reach existing and newly hired models."""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.card import build_modifier_index
from n26.core.render import render_gang
from n26.library import authoring
from n26.tests.sandbox.actions import add_legacy_profile, create_skill, found_gang, hire

pytestmark = pytest.mark.django_db


@pytest.fixture
def grant(default_pack):
    return authoring.modifier(
        "Vehicle skill",
        authoring.targets_model(),
        authoring.ef_adds(create_skill("Juggernaut")),
    )


def test_type_grants(
    client, grant, gang_type, make_profile, make_statline, vehicle_type
):
    owner = User.objects.create_user("author", is_staff=True)
    gang = found_gang("Convoy", gang_type, owner=owner, budget=1000)

    def drawn(model):
        return next(
            card for card in render_gang(gang).models if card.name == model.name
        )

    truck = make_profile("Truck", price=0, profile_type=vehicle_type)
    driver = make_profile("Driver", price=0)
    for profile in (truck, driver):
        make_statline(profile, movement=5, weapon_skill=4, toughness=3)
    existing = hire(gang, truck, "First")
    page = reverse("authoring-detail", args=["profile-type", vehicle_type.pk])
    attach = {"act": "attach", "modifier": grant.pk}
    assert client.post(page, attach).status_code == 302
    assert not drawn(existing).skills
    client.force_login(owner)
    assert client.get(page).status_code == 200
    assert client.post(page, {"act": "edit", "name": "Fighter"}).status_code == 404
    for _ in range(2):
        assert client.post(page, attach).status_code == 302
    assert vehicle_type.modifiers.count() == 1
    assert (
        page
        in client.get(reverse("authoring-modifier", args=[grant.pk])).content.decode()
    )
    for model in (existing, hire(gang, truck, "Second")):
        assert [s.name for s in drawn(model).skills] == ["Juggernaut"]
    pilot = hire(gang, driver, "Pilot")
    assert not drawn(pilot).skills
    add_legacy_profile(pilot, truck)
    assert not drawn(pilot).skills
    authoring.attach_modifiers_to(truck, [grant])
    assert len(drawn(existing).skills) == 1
    authoring.detach_modifier(truck, grant)
    assert client.post(page, {**attach, "act": "detach"}).status_code == 302
    assert not drawn(existing).skills


def test_index_batches_types(
    grant, make_profile, vehicle_type, django_assert_num_queries
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    authoring.attach_modifiers_to(vehicle_type, [grant])
    trucks = [make_profile(f"Truck {i}", profile_type=vehicle_type) for i in range(10)]
    with CaptureQueriesContext(connection) as queries:
        build_modifier_index(trucks[:1])
    with django_assert_num_queries(len(queries)):
        index = build_modifier_index(trucks)
    assert [m for m, _ in index.for_thing(vehicle_type)] == [grant]


def test_compose_vehicle_skill(client, vehicle_type):
    client.force_login(User.objects.create_user("editor", is_staff=True))
    skill = create_skill("Juggernaut")
    response = client.post(
        reverse("authoring-modifier-create"),
        {
            "act": "compose",
            "for_kind": "profile-type",
            "for": str(vehicle_type.pk),
            "scope_kind": "targets_model",
            "effect_kind": "ef_adds",
            "what-thing_kind": "skill",
            "what-thing_skill": str(skill.pk),
            "conditions-TOTAL_FORMS": "0",
            "conditions-INITIAL_FORMS": "0",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse(
        "authoring-detail", args=["profile-type", vehicle_type.pk]
    )
    assert vehicle_type.modifiers.get().effect.skill == skill
