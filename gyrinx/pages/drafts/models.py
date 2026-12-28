from datetime import timedelta

from django.contrib.flatpages.models import FlatPage
from django.db import models

from gyrinx.models import Base

DRAFT_RETENTION = timedelta(days=30)


class DraftContent(Base):
    title = models.CharField(max_length=200, blank=True)
    schema_version = models.PositiveIntegerField(default=1)
    blocks = models.JSONField(default=list)
    cover = models.JSONField(null=True, blank=True)
    protected = models.JSONField(default=dict)
    content = models.TextField(blank=True)
    path = models.CharField(max_length=100, blank=True)
    audience = models.CharField(max_length=12, blank=True)
    group_ids = models.JSONField(default=list)

    class Meta:
        abstract = True


class FlatPageDraft(DraftContent):
    site = models.ForeignKey("sites.Site", on_delete=models.DB_CASCADE)
    page = models.OneToOneField(
        FlatPage, on_delete=models.DB_CASCADE, null=True, related_name="draft"
    )
    created_by = models.ForeignKey(
        "auth.User", on_delete=models.DB_SET_NULL, null=True, related_name="+"
    )
    updated_by = models.ForeignKey(
        "auth.User", on_delete=models.DB_SET_NULL, null=True, related_name="+"
    )
    base_version = models.CharField(max_length=64)
    version = models.PositiveBigIntegerField(default=0)
    active = models.BooleanField(default=False)
    published_version = models.PositiveBigIntegerField(null=True)
    last_save_digest = models.CharField(max_length=64, null=True, editable=False)
    checkpoint_at = models.DateTimeField(null=True)

    class Meta:
        default_permissions = ("add", "change")


class FlatPageDraftSnapshot(DraftContent):
    draft = models.ForeignKey(
        FlatPageDraft, on_delete=models.DB_CASCADE, related_name="snapshots"
    )
    version = models.PositiveBigIntegerField()
    author = models.ForeignKey(
        "auth.User", on_delete=models.DB_SET_NULL, null=True, related_name="+"
    )
    saved_at = models.DateTimeField()

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(
                fields=("draft", "version"), name="unique_flatpage_draft_snapshot"
            )
        ]
