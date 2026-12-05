import pytest
from django.test import Client
from django.urls import reverse

from n23.core.models.pack import CustomContentPack


@pytest.mark.django_db
def test_homepage_hides_featured_packs_for_anonymous(make_user):
    """The logged-out landing page no longer renders the featured packs bar."""
    owner = make_user("packowner", "password")
    CustomContentPack.objects.create(
        name="Prototype Weapons",
        summary="A pack of experimental weapon traits.",
        listed=True,
        featured=True,
        owner=owner,
    )

    client = Client()
    response = client.get(reverse("core:index"))

    assert response.status_code == 200
    assert b"Featured Content Packs" not in response.content
    assert b"Prototype Weapons" not in response.content


@pytest.mark.django_db
def test_homepage_shows_featured_packs_for_authenticated(client, user, make_user):
    """Featured + listed packs appear on the front page for authenticated users."""
    owner = make_user("packowner", "password")
    CustomContentPack.objects.create(
        name="Nasherhound Rules",
        summary="Custom rules for Nasherhounds.",
        listed=True,
        featured=True,
        owner=owner,
    )

    client.force_login(user)
    response = client.get(reverse("core:index"))

    assert response.status_code == 200
    assert b"Featured Content Packs" in response.content
    assert b"Nasherhound Rules" in response.content


@pytest.mark.django_db
def test_homepage_hides_featured_section_when_none(client, user):
    """The featured section is not rendered when there are no featured packs."""
    client.force_login(user)
    response = client.get(reverse("core:index"))

    assert response.status_code == 200
    assert b"Featured Content Packs" not in response.content


@pytest.mark.django_db
def test_homepage_shows_only_listed_active_featured_packs(client, user, make_user):
    """A signed-in front page keeps listed, unarchived featured packs only."""
    owner = make_user("packowner", "password")
    CustomContentPack.objects.create(
        name="Public Pack",
        summary="Shown.",
        listed=True,
        featured=True,
        owner=owner,
    )
    CustomContentPack.objects.create(
        name="Secret Sauce",
        summary="Unlisted.",
        listed=False,
        featured=True,
        owner=owner,
    )
    CustomContentPack.objects.create(
        name="Old Pack",
        summary="Archived.",
        listed=True,
        featured=True,
        archived=True,
        owner=owner,
    )
    CustomContentPack.objects.create(
        name="Ordinary Pack",
        summary="Not featured.",
        listed=True,
        featured=False,
        owner=owner,
    )

    client.force_login(user)
    response = client.get(reverse("core:index"))

    assert response.status_code == 200
    names = {pack.name for pack in response.context["featured_packs"]}
    assert names == {"Public Pack"}
    content = response.content.decode()
    assert "Public Pack" in content
    assert "Secret Sauce" not in content
    assert "Old Pack" not in content
    assert "Ordinary Pack" not in content


@pytest.mark.django_db
def test_homepage_caps_featured_packs_at_three(make_user):
    """Only up to 3 featured packs are shown on the front page."""
    owner = make_user("packowner", "password")
    for i in range(5):
        CustomContentPack.objects.create(
            name=f"Featured Pack {i}",
            summary=f"Pack number {i}.",
            listed=True,
            featured=True,
            owner=owner,
        )

    client = Client()
    response = client.get(reverse("core:index"))

    assert response.status_code == 200
    featured_packs = response.context["featured_packs"]
    assert len(list(featured_packs)) == 3
