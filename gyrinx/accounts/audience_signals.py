"""Re-evaluate account changes after their transaction commits."""

from functools import partial

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.db import transaction
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from gyrinx.accounts.audiences import refresh_audiences
from gyrinx.accounts.models import Audience, AudienceAward, AudienceBadge, UserProfile
from gyrinx.accounts.tasks import publish_audiences


@receiver(post_delete, sender=Audience)
@receiver(post_delete, sender=AudienceBadge)
@receiver(post_save, sender=Audience)
@receiver(post_save, sender=AudienceBadge)
def publish_rules(sender, raw=False, **kwargs):
    if settings.AUDIENCE_WRITES_ENABLED and not raw:
        transaction.on_commit(publish_audiences.enqueue, robust=True)


@receiver(post_save, sender=AudienceAward)
@receiver(post_save, sender=UserProfile)
def refresh_profile(sender, instance, raw=False, update_fields=None, **kwargs):
    if (
        not settings.AUDIENCE_WRITES_ENABLED
        or raw
        or (
            sender is UserProfile
            and update_fields is not None
            and not {"patreon_status", "patreon_tier"}.intersection(update_fields)
        )
    ):
        return
    transaction.on_commit(
        partial(refresh_audiences, user_ids=[instance.user_id]), robust=True
    )


@receiver(m2m_changed, sender=User.groups.through)
def refresh_groups(sender, instance, action, reverse, pk_set, **kwargs):
    if not settings.AUDIENCE_WRITES_ENABLED or action not in (
        "post_add",
        "post_remove",
        "post_clear",
    ):
        return
    if reverse and pk_set is None:
        transaction.on_commit(publish_audiences.enqueue, robust=True)
    else:
        ids = list(pk_set) if reverse else [instance.pk]
        if ids:
            transaction.on_commit(partial(refresh_audiences, user_ids=ids), robust=True)


@receiver(post_delete, sender=Group)
def refresh_deleted_group(sender, **kwargs):
    if settings.AUDIENCE_WRITES_ENABLED:
        transaction.on_commit(publish_audiences.enqueue, robust=True)
