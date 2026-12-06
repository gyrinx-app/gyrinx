"""Account-owned pins preserve each edition's visible record set."""

import json

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from gyrinx.accounts.models import ProfilePin, UserProfile

pytestmark = pytest.mark.django_db


def pin(client, user, key, *, edition="n23", pinned=True):
    return client.post(
        reverse("profile-pin", args=[user.username]) + "?sort=wealth&page=3",
        {
            "edition": edition,
            "record_key": key,
            "pinned": str(pinned).lower(),
        },
    )


@pytest.mark.parametrize("kind", ["gang", "campaign"])
def test_owner_pins_eligible_records_idempotently_and_can_unpin(
    client, user, make_list, make_campaign, kind
):
    record = make_list("Zebra") if kind == "gang" else make_campaign("Zebra")
    key = f"{kind}:{record.pk}"
    client.force_login(user)
    for _ in range(2):
        response = pin(client, user, key)
        assert response.status_code == 302
        assert "sort=wealth" in response.url and "page=" not in response.url
    assert ProfilePin.objects.filter(profile__user=user, record_key=key).count() == 1
    page = client.get(response.url)
    entries = page.context["page"].object_list
    assert entries[0].name == "Zebra" and entries[0].pinned
    assert entries[0].pin_control["pinned"]
    for _ in range(2):
        assert pin(client, user, key, pinned=False).status_code == 302
    assert not ProfilePin.objects.filter(profile__user=user).exists()


def test_visitors_see_pins_but_never_controls_and_cannot_edit_them(
    client, user, make_list, make_user
):
    gang = make_list("Pinned gang")
    profile, _ = UserProfile.objects.get_or_create(user=user)
    ProfilePin.objects.create(
        profile=profile, edition="n23", record_key=f"gang:{gang.pk}"
    )
    for viewer in (None, make_user("stranger-pins", "password")):
        if viewer:
            client.force_login(viewer)
        else:
            client.logout()
        page = client.get(
            reverse("user-profile", args=[user.username]),
            {"tab": "n23", "category": "lists"},
        )
        soup = BeautifulSoup(page.content, "html.parser")
        assert soup.select_one("[data-profile-pin]")
        assert not soup.select('[data-react-name="profile-pin"]')
        assert pin(client, user, f"gang:{gang.pk}").status_code == 403


@pytest.mark.parametrize("sort", ["name", "modified", "wealth"])
def test_pins_precede_sorting_and_pagination_without_bypassing_visibility(
    client, user, make_list, sort
):
    for i in range(8):
        make_list(f"A gang {i}")
    pinned = make_list("Z pinned gang")
    hidden = make_list("Private pinned gang", public=False)
    archived = make_list("Archived pinned gang", archived=True)
    profile, _ = UserProfile.objects.get_or_create(user=user)
    for gang in (pinned, hidden, archived):
        ProfilePin.objects.create(
            profile=profile, edition="n23", record_key=f"gang:{gang.pk}"
        )
    page = client.get(
        reverse("user-profile", args=[user.username]),
        {"tab": "n23", "category": "lists", "sort": sort},
    )
    entries = page.context["page"].object_list
    assert len(entries) == 7 and entries[0].name == pinned.name
    assert page.context["page"].paginator.count == 9
    assert (
        hidden.name not in page.content.decode()
        and archived.name not in page.content.decode()
    )


def test_pins_refuse_other_owners_archives_packs_and_unknown_editions(
    client, user, make_user, make_list
):
    stranger = make_user("pin-owner", "password")
    other = make_list("Another owner's gang", owner=stranger)
    archived = make_list("Archive", archived=True)
    client.force_login(user)
    for key in (
        f"gang:{other.pk}",
        f"gang:{archived.pk}",
        "pack:abc",
        "campaign:missing",
    ):
        assert pin(client, user, key).status_code == 404
    assert pin(client, user, "gang:any", edition="unknown").status_code == 302
    assert not ProfilePin.objects.exists()


def test_share_uses_the_canonical_profile_and_selected_edition(client, user):
    response = client.get(
        reverse("user-profile", args=[user.username]), {"tab": "n26", "page": 4}
    )
    soup = BeautifulSoup(response.content, "html.parser")
    host = soup.select_one('[data-react-name="share"]')
    props = json.loads(soup.find(id=host["data-react-props"]).string)
    assert props["url"] == reverse("user-profile", args=[user.username]) + "?tab=n26"
    assert props["label"] == "Share"


def test_a_pin_requires_csrf_and_post(client, user, make_list):
    from django.test import Client

    gang = make_list("CSRF gang")
    secure = Client(enforce_csrf_checks=True)
    secure.force_login(user)
    rejected = pin(secure, user, f"gang:{gang.pk}")
    assert rejected.status_code == 302 and rejected.url == "/"
    assert secure.get(reverse("profile-pin", args=[user.username])).status_code == 405
    assert not ProfilePin.objects.exists()


def test_private_homepage_pins_do_not_become_public_profile_pins(
    client, user, make_list, make_campaign
):
    for record in (
        make_list("Private pin gang"),
        make_campaign("Private pin campaign"),
    ):
        record.pinned_by.add(user)
    response = client.get(reverse("user-profile", args=[user.username]))
    assert not any(
        entry.pinned
        for section in response.context["sections"]
        for entry in section.entries
    )
    assert not ProfilePin.objects.exists()
