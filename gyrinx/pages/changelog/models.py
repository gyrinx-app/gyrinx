from django.db import models

from gyrinx.models import Base
from gyrinx.site.models import ChangelogEntry


class DraftContent(Base):
    title = models.CharField(max_length=255, blank=True)
    schema_version = models.PositiveIntegerField(default=2)
    blocks = models.JSONField(default=list)
    cover = models.JSONField(null=True, blank=True)
    protected = models.JSONField(default=dict)
    content = models.TextField(blank=True)
    details = models.JSONField(default=dict)

    class Meta:
        abstract = True


class ChangelogDraft(DraftContent):
    entry = models.OneToOneField(
        ChangelogEntry, on_delete=models.CASCADE, null=True, related_name="cms_draft"
    )
    created_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    updated_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    base_version = models.CharField(max_length=64)
    version = models.PositiveBigIntegerField(default=0)
    active = models.BooleanField(default=False)
    published_version = models.PositiveBigIntegerField(null=True)
    last_save_digest = models.CharField(max_length=64, null=True, editable=False)
    checkpoint_at = models.DateTimeField(null=True)

    class Meta:
        default_permissions = ("add", "change")


class ChangelogDraftSnapshot(DraftContent):
    draft = models.ForeignKey(
        ChangelogDraft, on_delete=models.CASCADE, related_name="snapshots"
    )
    version = models.PositiveBigIntegerField()
    author = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    saved_at = models.DateTimeField()

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(
                fields=("draft", "version"), name="unique_changelog_draft_snapshot"
            )
        ]


class ChangelogRevision(DraftContent):
    entry = models.ForeignKey(
        ChangelogEntry, on_delete=models.CASCADE, related_name="cms_revisions"
    )
    number = models.PositiveBigIntegerField()
    author = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        default_permissions = ()
        constraints = [
            models.UniqueConstraint(
                fields=("entry", "number"), name="unique_changelog_revision"
            )
        ]
