"""Evaluate saved audiences off the badge display path."""

from collections import defaultdict
from itertools import batched

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from gyrinx.accounts.audience_rules import explain, matches, validate_rules
from gyrinx.accounts.models import (
    Audience,
    AudienceAward,
    AudienceBadge,
    AudienceMembership,
    AudienceRefresh,
    AudienceStats,
    UserProfile,
)

COUNTS = ("gangs_n23", "gangs_n26", "fighters_n23", "fighters_n26")
BATCH = 2000


def _accounts(user_ids=None):
    """Load current account facts and saved activity counts without joining two collections."""
    users = User.objects.order_by("pk")
    groups = User.groups.through.objects.all()
    if user_ids is not None:
        users = users.filter(pk__in=user_ids)
        groups = groups.filter(user_id__in=user_ids)
    memberships = defaultdict(set)
    for uid, group in groups.values_list("user_id", "group_id").iterator():
        memberships[uid].add(group)

    rows = users.values(
        "id",
        "username",
        "date_joined",
        "last_login",
        "is_staff",
        "is_active",
        "profile__patreon_status",
        "profile__patreon_tier",
        "profile__audience_badges",
        "profile__pk",
        *(f"audiencestats__{key}" for key in COUNTS),
    )
    for row in rows.iterator(chunk_size=BATCH):
        row["groups"] = memberships[row["id"]]
        row["patreon_status"] = row.pop("profile__patreon_status") or ""
        row["patreon_tier"] = row.pop("profile__patreon_tier") or ""
        for key in COUNTS:
            row[key] = row.pop(f"audiencestats__{key}") or 0
        yield row


def _requires_counts(group):
    return any(
        _requires_counts(rule)
        if "conditions" in rule
        else rule["field"] in ("gangs", "fighters")
        for rule in group["conditions"]
    )


def preview_audience(rules, audience_id=None, search="", username=""):
    """Count the whole proposed audience. Search only narrows the sample."""
    names = dict(Group.objects.values_list("pk", "name"))
    validate_rules(rules, group_ids=set(names))
    existing = set(
        AudienceMembership.objects.filter(audience_id=audience_id).values_list(
            "user_id", flat=True
        )
    )
    last = (
        AudienceRefresh.objects.filter(pk=1)
        .values_list("refreshed_at", flat=True)
        .first()
    )
    if last is None and _requires_counts(rules):
        raise ValidationError(
            "Creation counts are unavailable until the first hourly refresh finishes."
        )
    sample = []
    explanation = None
    total = gained = 0
    today = timezone.now().date()
    for row in _accounts():
        if not row["is_active"]:
            continue
        if username and username == row["username"]:
            explanation = explain(rules, row, group_names=names, today=today)
        if matches(rules, row, today=today):
            total += 1
            if row["id"] in existing:
                existing.remove(row["id"])
            else:
                gained += 1
            if len(sample) < 20 and search.casefold() in row["username"].casefold():
                sample.append(row["username"])
    return dict(
        total=total,
        gained=gained,
        lost=len(existing),
        sample=sample,
        refreshed_at=last.isoformat() if last else None,
        explanation=explanation,
        found=explanation is not None,
    )


def _update_stats(checkpoint, now):
    from gyrinx.accounts.creation_counts import (
        creation_counts,
        import_historical_creations,
    )

    if checkpoint.refreshed_at is None:
        import_historical_creations()
    counts = creation_counts()
    # Sparse rows: an account without creations reads as four zeros.
    saved = AudienceStats.objects.values_list("user_id", *COUNTS)
    for uid, *values in saved.iterator():
        if values == [counts.get(uid, {}).get(key, 0) for key in COUNTS]:
            counts.pop(uid, None)
        elif uid not in counts:
            counts[uid] = {}
    AudienceStats.objects.bulk_create(
        [
            AudienceStats(user_id=uid, refreshed_at=now, **values)
            for uid, values in counts.items()
        ],
        update_conflicts=True,
        unique_fields=["user"],
        update_fields=[*COUNTS, "refreshed_at"],
        batch_size=BATCH,
    )
    checkpoint.refreshed_at = now
    checkpoint.save(update_fields=["refreshed_at"])


def _apply_batch(rows, audiences, grants, today):
    users = [row["id"] for row in rows]
    existing = dict(
        ((uid, aid), pk)
        for uid, aid, pk in AudienceMembership.objects.filter(
            user_id__in=users
        ).values_list("user_id", "audience_id", "pk")
    )
    awards = {
        (uid, badge): revoked
        for uid, badge, revoked in AudienceAward.objects.filter(
            user_id__in=users
        ).values_list("user_id", "badge_id", "revoked")
    }
    held = defaultdict(set)
    for (uid, badge), revoked in awards.items():
        if not revoked:
            held[uid].add(str(badge))

    joining = []
    earned = []
    new_profiles = []
    changed = []
    for row in rows:
        uid = row["id"]
        if row["is_active"]:
            for audience in audiences:
                if not matches(audience.rules, row, today=today):
                    continue
                if existing.pop((uid, audience.pk), None) is None:
                    joining.append(AudienceMembership(user_id=uid, audience=audience))
                for grant in grants[audience.pk]:
                    badge = grant.badge_id
                    if grant.mode == AudienceBadge.Mode.PERMANENT:
                        if (uid, badge) in awards:
                            continue
                        earned.append(AudienceAward(user_id=uid, badge_id=badge))
                        awards[uid, badge] = False
                    held[uid].add(str(badge))
        badges = sorted(held[uid]) if row["is_active"] else []
        if badges != (row["profile__audience_badges"] or []):
            if row["profile__pk"] is None:
                new_profiles.append(UserProfile(user_id=uid, audience_badges=badges))
            else:
                changed.append(
                    UserProfile(pk=row["profile__pk"], audience_badges=badges)
                )

    if existing:
        AudienceMembership.objects.filter(pk__in=existing.values()).delete()
    AudienceMembership.objects.bulk_create(joining, batch_size=BATCH)
    AudienceAward.objects.bulk_create(earned, batch_size=BATCH)
    UserProfile.objects.bulk_create(
        new_profiles,
        update_conflicts=True,
        unique_fields=["user"],
        update_fields=["audience_badges"],
        batch_size=BATCH,
    )
    UserProfile.objects.bulk_update(changed, ["audience_badges"], batch_size=500)


@transaction.atomic
def refresh_audiences(*, user_ids=None, update_stats=False):
    """Publish membership changes and the display snapshot together, including on retries."""
    if not settings.AUDIENCE_WRITES_ENABLED:
        return
    if user_ids is not None and not (
        Audience.objects.exists()
        or AudienceAward.objects.filter(user_id__in=user_ids).exists()
    ):
        return
    checkpoint, _ = AudienceRefresh.objects.select_for_update().get_or_create(pk=1)
    now = timezone.now()
    if update_stats:
        _update_stats(checkpoint, now)
    groups = set(Group.objects.values_list("pk", flat=True))
    audiences = []
    deferred_awards = set()
    for audience in Audience.objects.filter(enabled=True):
        try:
            validate_rules(audience.rules, group_ids=groups)
        except ValidationError:
            # A deleted group must never turn a negative condition into a grant to everyone.
            continue
        # A missing first import is not evidence of zero creations, especially
        # for permanent awards that cannot be taken back by the next refresh.
        if not update_stats and _requires_counts(audience.rules):
            if checkpoint.refreshed_at is None:
                continue
            # A new creation can invalidate an exact or maximum count before
            # the next refresh. Only freshly aggregated counts can earn an award.
            deferred_awards.add(audience.pk)
        audiences.append(audience)
    grants = defaultdict(list)
    for grant in AudienceBadge.objects.filter(badge__archived=False):
        if (
            grant.mode == AudienceBadge.Mode.PERMANENT
            and grant.audience_id in deferred_awards
        ):
            continue
        grants[grant.audience_id].append(grant)
    for rows in batched(_accounts(user_ids), BATCH, strict=False):
        _apply_batch(rows, audiences, grants, now.date())
    if user_ids is None:
        Audience.objects.filter(pk__in=[a.pk for a in audiences]).update(
            refreshed_at=now
        )
