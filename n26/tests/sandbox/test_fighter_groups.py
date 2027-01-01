"""Staff author a group independently of any recruitment source."""

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.flags import FIGHTER_GROUPS
from n26.library import authoring as a
from n26.library.models import FighterGroup

pytestmark = pytest.mark.django_db


@pytest.fixture
def groups():
    return FeatureFlag.objects.create(
        slug=FIGHTER_GROUPS, availability=Availability.EVERYONE
    )


@pytest.fixture
def author(client, owner):
    owner.is_staff = True
    owner.save()
    client.force_login(owner)
    return client


def test_group_writes_wait_for_rollout(author, default_pack):
    assert author.get("/n26/authoring/fighter-group/new/").status_code == 404
    with pytest.raises(ValidationError):
        a.create_fighter_group("Escort")


def test_withdrawing_groups_closes_shared_authoring_routes(
    author, groups, default_pack
):
    group = a.create_fighter_group("Escort")
    listing = reverse("authoring-leaf", args=["fighter-group"])
    delete = reverse("authoring-thing-delete", args=["fighter-group", group.pk])
    groups.availability = Availability.OFF
    groups.save()
    assert author.get(listing).status_code == 404
    assert author.get(delete).status_code == 404
    assert author.post(delete).status_code == 404
    assert listing not in author.get(reverse("authoring-index")).content.decode()
    assert str(group.pk) not in author.get(reverse("authoring-staged")).content.decode()
    assert author.post(reverse("authoring-staged-delete")).status_code == 302
    group.refresh_from_db()
    assert group.staged


def test_a_line_is_validated_in_the_group_owners_pack(
    author, owner, groups, person_type, gang_type
):
    pack = a.create_pack("House rules", owner=owner)
    group = a.create_fighter_group("Escort", pack=pack)
    profile = a.create_profile("Guard", person_type, gang_type, pack=pack)
    path = reverse("authoring-detail", args=["fighter-group", group.pk])
    data = {"profile": str(profile.pk), "quantity": "2", "position": "1"}
    assert author.post(path, data).status_code == 302
    line = group.lines.get()
    assert (line.pack, line.profile, line.quantity) == (pack, profile, 2)


def test_staff_can_compose_and_revise_an_escort(author, groups, make_profile):
    profile = make_profile("Guard", price=100)
    for name in ["Rifle", "Pistol"]:
        a.offer_option(profile, name, price=0, thing=a.create_weapon(name))
    response = author.post(
        "/n26/authoring/fighter-group/new/", {"name": "Escort", "staged": "on"}
    )
    assert response.status_code == 302
    group = FighterGroup.objects.get(name="Escort")
    assert group.staged
    path = reverse("authoring-detail", args=["fighter-group", group.pk])
    data = {"profile": str(profile.pk), "quantity": "2", "position": "1"}
    assert author.post(path, data).status_code == 302
    line = group.lines.get()
    assert line.quantity == 2 and line.profile == profile
    page = author.get(path).content.decode()
    assert "2 × Guard" in page and "Rifle" in page and "Pistol" in page
    assert (
        author.post(
            path,
            {
                "act": "edit-part",
                "part": str(line.pk),
                f"part-{line.pk}-quantity": "3",
                f"part-{line.pk}-position": "2",
            },
        ).status_code
        == 302
    )
    line.refresh_from_db()
    assert line.quantity == 3 and line.position == 2
    remove = reverse("authoring-fighter-group-line-remove", args=[line.pk])
    assert author.get(remove).status_code == 200
    assert author.post(remove).status_code == 302
    line.refresh_from_db()
    assert line.archived
    assert remove not in author.get(path).content.decode()


def test_no_empty_line_or_unprivileged_edit(groups, client, owner, make_profile):
    profile = make_profile("Scout", price=75)
    group = a.create_fighter_group("Patrol")
    with pytest.raises(ValidationError):
        a.add_fighter_group_line(group, profile, quantity=0)
    client.force_login(owner)
    path = reverse("authoring-detail", args=["fighter-group", group.pk])
    assert (
        client.post(
            path, {"profile": str(profile.pk), "quantity": "1", "position": "1"}
        ).status_code
        == 302
    )
    assert not group.lines.exists()


def test_group_editor_batches_repeated_profiles(author, groups, make_profile):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    group = a.create_fighter_group("Patrol")
    path = reverse("authoring-detail", args=["fighter-group", group.pk])

    def add(name):
        profile = make_profile(name, price=50)
        a.offer_option(
            profile, "Carbine", price=0, thing=a.create_weapon(name + " carbine")
        )
        a.add_fighter_group_line(group, profile, quantity=2)

    def measure():
        with CaptureQueriesContext(connection) as captured:
            assert author.get(path).status_code == 200
        return len(captured)

    add("Scout")
    measure()
    alone = measure()
    for name in ("Guard", "Officer", "Driver"):
        add(name)
    assert measure() == alone


def test_publish_requires_a_complete_group_and_preserves_the_last_live_line(
    groups, make_profile
):
    group = a.create_fighter_group("Escort")
    selection = [f"fightergroup:{group.pk}"]
    for publish in (lambda: a.put_selected_live(selection), lambda: a.put_live(group)):
        with pytest.raises(ValidationError, match="Add a fighter"):
            publish()
        group.refresh_from_db()
        assert group.staged
    profile = make_profile("Guard", price=100)
    a.stage(profile)
    line = a.add_fighter_group_line(group, profile, quantity=2)
    with pytest.raises(ValidationError, match="live profile"):
        a.put_selected_live(selection)
    a.put_live(profile)
    assert a.put_selected_live(selection) == 1
    with pytest.raises(ValidationError, match="last fighter"):
        a.remove_fighter_group_line(line)
    line.refresh_from_db()
    assert not line.archived
    a.stage(group)
    a.remove_fighter_group_line(line)
    assert line.archived


def test_empty_publish_returns_to_the_editor_with_a_reason(
    author, groups, default_pack
):
    group = a.create_fighter_group("Escort")
    path = reverse("authoring-detail", args=["fighter-group", group.pk])
    response = author.post(path, {"act": "put_live"}, follow=True)
    assert response.status_code == 200
    assert "Add a fighter before putting the group live." in response.content.decode()
    group.refresh_from_db()
    assert group.staged
