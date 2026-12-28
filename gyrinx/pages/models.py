from django.contrib.auth.models import Group
from django.contrib.flatpages.models import FlatPage
from django.db import models
from simple_history.models import HistoricalRecords

from gyrinx.models import Base


class PublicPageSnapshot(Base):
    """Disposable, signed HTML for one anonymous view, shared by all workers."""

    view_name = models.CharField(max_length=64)
    object_id = models.UUIDField()
    signed_html = models.TextField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("view_name", "object_id"), name="unique_public_page_snapshot"
            )
        ]


class FlatPageVisibility(Base):
    page = models.ForeignKey(FlatPage, on_delete=models.CASCADE)
    groups = models.ManyToManyField(
        Group,
        verbose_name="Visible to Groups",
        help_text="Select the groups allowed by this rule. A rule with no groups grants no access. Other rules can still allow access to the page.",
    )

    history = HistoricalRecords()

    help_text = "Select the groups allowed by this rule. A rule with no groups grants no access. Other rules can still allow access to the page."

    class Meta:
        verbose_name = "flat page visibility rule"
        verbose_name_plural = "flat page visibility rules"


class FlatPageOptions(Base):
    """
    Per-page display options for a FlatPage.

    A sidecar rather than a field on FlatPage, which is Django's own model:
    the same pattern as FlatPageVisibility.
    """

    page = models.OneToOneField(
        FlatPage, on_delete=models.CASCADE, related_name="options"
    )
    introduction = models.TextField(
        blank=True,
        default="",
        verbose_name="Introduction",
        help_text="Shown at the top of the page, above the contents list and the page content. Optional.",
    )
    show_contents = models.BooleanField(
        default=False,
        verbose_name="Show contents",
        help_text="Show a list of the page's headings above the content.",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "flat page options"
        verbose_name_plural = "flat page options"


class FlatPageImage(Base):
    """Shared renditions of an immutable upload. Alt text belongs to each use."""

    source = models.CharField(max_length=48, unique=True)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    widths = models.JSONField(default=list)
    has_preview = models.BooleanField(default=False)
    rejected = models.BooleanField(default=False)

    def can_retry(self, before):
        return not self.width and not self.rejected and self.modified < before


class FlatPageDocument(Base):
    """A page moves from TinyMCE to Plate on its first changed publication."""

    page = models.OneToOneField(
        FlatPage, on_delete=models.CASCADE, related_name="document"
    )


class FlatPageRevision(Base):
    """The highest numbered snapshot is the published document."""

    document = models.ForeignKey(
        FlatPageDocument, on_delete=models.CASCADE, related_name="revisions"
    )
    number = models.PositiveIntegerField()
    schema_version = models.PositiveIntegerField(default=1)
    title = models.CharField(max_length=200)
    content = models.TextField()
    blocks = models.JSONField()
    protected = models.JSONField()
    author = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("document", "number"), name="unique_flatpage_revision"
            )
        ]
