import pytest
from django.apps import apps as current_apps
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from gyrinx.accounts.models import ProfilePin, UserProfile
from gyrinx.accounts.validators import social_link_href, validate_social_links
from gyrinx.historical_state import historical_state


@pytest.mark.django_db
def test_previous_account_models_can_insert_profile_and_history(user):
    apps = historical_state([("accounts", "0004_userprofile_timezone")]).apps
    old = apps.get_model("accounts", "UserProfile")
    history = apps.get_model("accounts", "HistoricalUserProfile")
    UserProfile.objects.filter(user=user).delete()
    profile = old.objects.create(user_id=user.pk)
    history.objects.create(
        id=profile.pk,
        user_id=user.pk,
        created=profile.created,
        modified=profile.modified,
        history_type="+",
        history_date=timezone.now(),
    )
    current = UserProfile.objects.get(pk=profile.pk)
    for row in (
        current,
        current_apps.get_model("accounts", "HistoricalUserProfile").objects.get(
            id=current.pk
        ),
    ):
        assert row.social_links == []
        assert row.bio == row.location == row.colour == ""
        assert not row.picture


@pytest.mark.django_db
def test_pins_are_unique_within_a_profile_and_edition(user):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    for edition in ("n23", "n26"):
        ProfilePin.objects.create(profile=profile, edition=edition, record_key="gang:1")
    with pytest.raises(IntegrityError), transaction.atomic():
        ProfilePin.objects.create(profile=profile, edition="n26", record_key="gang:1")
    profile.delete()
    assert not ProfilePin.objects.filter(record_key="gang:1").exists()


def test_public_contact_destinations():
    assert social_link_href("crew@example.com") == "mailto:crew@example.com"
    validate_social_links(
        ["https://example.com", "http://example.com", "crew@example.com"]
    )
    for links in (
        ["https://example.com"] * 4,
        ["file:///tmp/example"],
        ["bad address"],
    ):
        with pytest.raises(ValidationError):
            validate_social_links(links)
