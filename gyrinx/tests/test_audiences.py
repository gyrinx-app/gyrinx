"""A saved audience drives membership and badges across both editions."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from gyrinx.accounts.audiences import preview_audience, refresh_audiences
from gyrinx.accounts.models import (
    Audience,
    AudienceAward,
    AudienceBadge,
    AudienceMembership,
    AudienceRefresh,
    Badge,
    BadgeGrant,
    CreationFact,
    UserProfile,
)
from gyrinx.accounts.tasks import publish_audiences, refresh_audience_statistics
from gyrinx.badges import everyone_badge_ids, granted_badges_by_id

pytestmark = pytest.mark.django_db


def group_rules(group, op="in"):
    return {
        "match": "all",
        "conditions": [{"field": "group", "op": op, "value": group.pk}],
    }


def create_badge(slug="veteran"):
    return Badge.objects.create(
        title=slug, slug=slug, description=slug, auto_display=True
    )


def eligibility(user):
    return UserProfile.objects.get(user=user).eligible_badge_slugs


def test_preview_and_refresh_share_counts_and_deltas():
    user = User.objects.create_user("Pilot")
    for metric in [
        "gangs_n23",
        "gangs_n26",
        "fighters_n23",
        "fighters_n26",
        "fighters_n26",
    ]:
        CreationFact.objects.create(user=user, metric=metric, object_id=uuid4())
    rules = {
        "match": "all",
        "conditions": [
            {"field": "gangs", "edition": "combined", "op": "gte", "value": 2},
            {
                "match": "any",
                "conditions": [
                    {"field": "fighters", "edition": "n23", "op": "eq", "value": 2},
                    {"field": "fighters", "edition": "n26", "op": "gte", "value": 2},
                ],
            },
        ],
    }
    audience = Audience.objects.create(name="Both", rules=rules)
    badge = create_badge()
    AudienceBadge.objects.create(audience=audience, badge=badge)
    refresh_audience_statistics.func()
    membership = audience.memberships.get()
    with patch("gyrinx.accounts.creation_counts.import_historical_creations") as seed:
        refresh_audience_statistics.func()
        seed.assert_not_called()
    assert membership.pk == audience.memberships.get().pk
    assert eligibility(user) == {"veteran"}
    report = preview_audience(rules, audience.pk, search="pil", username="Pilot")
    assert report["total"] == 1 and report["sample"] == ["Pilot"]
    assert report["gained"] == report["lost"] == 0
    assert report["explanation"]["matched"]
    assert report["refreshed_at"]
    rules["conditions"][0]["value"] = 3
    assert preview_audience(rules, audience.pk)["lost"] == 1
    assert preview_audience(rules, audience.pk, search="none")["sample"] == []
    assert eligibility(user) == {"veteran"}
    audience.rules = rules
    audience.save()
    publish_audiences.func()
    assert not audience.memberships.exists()
    assert not eligibility(user)


def test_leave_rejoin_and_revoke(django_capture_on_commit_callbacks):
    group = Group.objects.create(name="Testers")
    user = User.objects.create_user("A")
    UserProfile.objects.create(user=user)
    audience = Audience.objects.create(name="Testers", rules=group_rules(group))
    badge = create_badge()
    AudienceBadge.objects.create(audience=audience, badge=badge)
    permanent = create_badge("beta")
    AudienceBadge.objects.create(audience=audience, badge=permanent, mode="permanent")
    with django_capture_on_commit_callbacks(execute=True):
        user.groups.add(group)
    assert eligibility(user) == {"veteran", "beta"}
    with django_capture_on_commit_callbacks(execute=True):
        group.user_set.clear()
    assert eligibility(user) == {"beta"}
    award = AudienceAward.objects.get(user=user)
    award.revoked = True
    with django_capture_on_commit_callbacks(execute=True):
        award.save()
        user.groups.add(group)
    assert eligibility(user) == {"veteran"}
    BadgeGrant.objects.create(badge=permanent, user=user)
    audience.enabled = False
    with django_capture_on_commit_callbacks(execute=True):
        audience.save()
    assert eligibility(user) == {"beta"}


def test_deleted_group_does_not_grant_a_negative_rule():
    group = Group.objects.create(name="Excluded")
    user = User.objects.create_user("A")
    audience = Audience.objects.create(
        name="Outside", rules=group_rules(group, "not_in")
    )
    refresh_audiences()
    assert audience.memberships.get().user == user
    group.delete()
    refresh_audiences()
    assert not audience.memberships.exists()


def test_patreon_and_overlapping_grants(django_capture_on_commit_callbacks):
    user = User.objects.create_user("A")
    profile = UserProfile.objects.create(
        user=user, patreon_status="active", patreon_tier="Guilder"
    )
    audience = Audience.objects.create(
        name="Supporters",
        rules={
            "match": "all",
            "conditions": [{"field": "patreon_tier", "op": "gte", "value": "guilder"}],
        },
    )
    badge = create_badge()
    AudienceBadge.objects.create(audience=audience, badge=badge)
    refresh_audiences()
    assert "veteran" in eligibility(user)
    profile.bio = "An old form"
    profile.save()
    assert "veteran" in eligibility(user)
    profile.patreon_status = "former"
    with django_capture_on_commit_callbacks(execute=True):
        profile.save(update_fields=["patreon_status"])
    assert not eligibility(user)
    profile.patreon_status = "active"
    profile.save()
    group = Group.objects.create(name="Testers")
    user.groups.add(group)
    other = Audience.objects.create(name="Testers", rules=group_rules(group))
    AudienceBadge.objects.create(audience=other, badge=badge)
    refresh_audiences()
    assert [b.slug for b in UserProfile.objects.get(user=user).granted_badges] == [
        "veteran"
    ]
    audience.delete()
    refresh_audiences()
    assert eligibility(user) >= {"veteran"}
    other.delete()
    refresh_audiences()
    assert "veteran" not in eligibility(user)


def test_refresh_failure_preserves_the_previous_snapshot():
    user = User.objects.create_user("A", is_staff=True)
    audience = Audience.objects.create(
        name="Team",
        rules={
            "match": "all",
            "conditions": [{"field": "is_staff", "op": "eq", "value": True}],
        },
    )
    AudienceBadge.objects.create(audience=audience, badge=create_badge())
    refresh_audiences(update_stats=True)
    last = AudienceRefresh.objects.get().refreshed_at
    audience.enabled = False
    audience.save()
    with patch(
        "gyrinx.accounts.audiences.UserProfile.objects.bulk_update",
        side_effect=RuntimeError,
    ):
        with pytest.raises(RuntimeError):
            refresh_audiences(update_stats=True)
    assert AudienceRefresh.objects.get().refreshed_at == last
    assert AudienceMembership.objects.get().user == user
    assert "veteran" in eligibility(user)


def test_repeated_badges_do_not_query_audiences_or_statistics():
    audience = Audience.objects.create(
        name="Players",
        rules={
            "match": "all",
            "conditions": [{"field": "is_staff", "op": "eq", "value": False}],
        },
    )
    AudienceBadge.objects.create(audience=audience, badge=create_badge())
    User.objects.bulk_create([User(username=f"member-{i}") for i in range(100)])
    refresh_audiences()
    granted_badges_by_id()
    everyone_badge_ids()
    for count in (1, 100):
        with CaptureQueriesContext(connection) as queries:
            people = (
                User.objects.filter(username__startswith="member-")
                .select_related("profile")
                .prefetch_related("badge_grants")[:count]
            )
            assert [u.profile.display_badge.slug for u in people] == ["veteran"] * count
        assert len(queries) == 2


def test_disabled_rollout_blocks_writes(
    settings, client, django_capture_on_commit_callbacks
):
    from django.urls import reverse

    from gyrinx.accounts.creation_counts import record_creation

    settings.AUDIENCE_WRITES_ENABLED = False
    user = User.objects.create_superuser("editor")
    client.force_login(user)
    record_creation(user, "gangs_n23", uuid4())
    with django_capture_on_commit_callbacks(execute=True):
        group = Group.objects.create(name="test")
        user.groups.add(group)
        UserProfile.objects.create(user=user)
    refresh_audience_statistics.func()
    publish_audiences.func()
    for model in ("audience", "audiencebadge"):
        assert client.get(reverse(f"admin:accounts_{model}_add")).status_code == 403
    assert not CreationFact.objects.exists()
    assert not AudienceRefresh.objects.exists()


def test_missing_first_refresh_cannot_award_a_zero_count():
    from django.core.exceptions import ValidationError

    user = User.objects.create_user("Member")
    CreationFact.objects.create(user=user, metric="gangs_n23", object_id=uuid4())
    rules = {
        "match": "all",
        "conditions": [
            {"field": "gangs", "op": "eq", "value": 0, "edition": "combined"}
        ],
    }
    audience = Audience.objects.create(name="Beginners", rules=rules)
    AudienceBadge.objects.create(
        audience=audience, badge=create_badge(), mode="permanent"
    )
    with pytest.raises(ValidationError, match="first hourly refresh"):
        preview_audience(rules)
    publish_audiences.func()
    assert not AudienceAward.objects.exists()
    refresh_audience_statistics.func()
    assert not AudienceAward.objects.filter(user=user).exists()
