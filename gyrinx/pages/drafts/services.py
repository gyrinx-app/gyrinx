import hashlib
import json
from dataclasses import astuple, dataclass
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.contrib.flatpages.models import FlatPage
from django.contrib.sites.models import Site
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from gyrinx.pages import revisions
from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.drafts.models import (
    DRAFT_RETENTION,
    FlatPageDraft,
    FlatPageDraftSnapshot,
)

CHECKPOINT_INTERVAL = timedelta(minutes=15)


def can_edit(user):
    return user.has_perm("flatpages.change_flatpage") or user.has_perm(
        "page_drafts.change_flatpagedraft"
    )


def can_publish(user, *, new):
    return user.has_perm("flatpages.change_flatpage") and (
        not new or user.has_perm("flatpages.add_flatpage")
    )


def can_start(user):
    return can_publish(user, new=True) or (
        can_edit(user) and user.has_perm("page_drafts.add_flatpagedraft")
    )


def unpublished(user) -> QuerySet[FlatPageDraft]:
    rows = FlatPageDraft.objects.filter(site_id=settings.SITE_ID, page=None)
    if not user.is_staff or not can_start(user):
        return rows.none()
    if not can_publish(user, new=True):
        return rows.filter(created_by=user)
    return rows


@dataclass(frozen=True)
class Target:
    page_id: int | None = None
    draft_id: UUID | None = None

    def open(self, user, *, lock=False, start=False):
        if (
            not settings.FLATPAGE_EDITOR_ENABLED
            or not user.is_staff
            or not can_edit(user)
        ):
            raise PermissionDenied
        site_id = settings.SITE_ID
        if self.page_id is not None:
            if lock:
                page = revisions.lock_page(self.page_id, user)
            else:
                page = accessible_flatpages(site_id=site_id, user=user).get(
                    pk=self.page_id
                )
            if page.template_name:
                raise ValidationError(
                    "Use the original editor for pages with custom templates."
                )
            rows = FlatPageDraft.objects.filter(page=page)
            draft = (rows.select_for_update() if lock else rows).first()
            if draft and draft.site_id != site_id:
                raise PermissionDenied
            return page, draft or FlatPageDraft(
                site_id=site_id, page=page, created_by=user
            )

        if not can_start(user):
            raise PermissionDenied
        if not self.draft_id:
            raise FlatPageDraft.DoesNotExist
        if lock and start:
            Site.objects.select_for_update().get(pk=site_id)
        rows = unpublished(user)
        if lock:
            # Publication locks the draft before the site. Avoid waiting in reverse order.
            rows = rows.select_for_update(skip_locked=start)
        draft = rows.filter(pk=self.draft_id).first()
        if not draft:
            if not start:
                raise FlatPageDraft.DoesNotExist
            if lock and FlatPageDraft.objects.filter(pk=self.draft_id).exists():
                raise revisions.Conflict
            draft = FlatPageDraft(pk=self.draft_id, site_id=site_id, created_by=user)
        return FlatPage(url="/", title="", content=""), draft


@dataclass(frozen=True)
class Version:
    live: str
    draft: int

    def __post_init__(self):
        if (
            not isinstance(self.live, str)
            or len(self.live) != 64
            or type(self.draft) is not int
            or not 0 <= self.draft < 2**63 - 1
        ):
            raise ValidationError("Reload the page before editing.")

    def retries_last_save(self, draft, user, digest):
        return (
            draft.active
            and draft.version == self.draft + 1
            and draft.updated_by_id == user.pk
            and draft.last_save_digest == digest
        )

    def check(self, page, draft, *, review=False):
        if self.draft != draft.version or self.live != revisions.page_version(page):
            raise revisions.Conflict
        if draft.active and draft.base_version != self.live and not review:
            raise revisions.Conflict


@dataclass(frozen=True)
class Proposal:
    path: str = ""
    audience: str = ""
    groups: list[int] | tuple[int, ...] = ()

    @classmethod
    def from_draft(cls, draft):
        return cls(draft.path, draft.audience, draft.group_ids)

    def validate(self, user, page):
        if page.pk and (self.path or self.audience or self.groups):
            raise ValidationError("Change the path or audience in page settings.")
        if (
            not isinstance(self.path, str)
            or len(self.path) > 100
            or "\x00" in self.path
            or any(0xD800 <= ord(c) <= 0xDFFF for c in self.path)
        ):
            raise ValidationError("Use a page path of up to 100 characters.")
        if self.audience not in ("", "public", "signed-in", "groups"):
            raise ValidationError("Choose who can read the page.")
        if self.audience == "groups" and not user.has_perm(
            "pages.add_flatpagevisibility"
        ):
            raise PermissionDenied
        if (
            not isinstance(self.groups, (list, tuple))
            or (self.audience != "groups" and self.groups)
            or not all(
                type(pk) is int and 0 < pk <= 2_147_483_647 for pk in self.groups
            )
        ):
            raise ValidationError("Check the selected groups.")


def history(draft):
    return draft.snapshots.filter(
        created__gte=timezone.now() - DRAFT_RETENTION
    ).order_by("-version")


def _checkpoint(draft, now):
    FlatPageDraftSnapshot.objects.create(
        draft=draft,
        version=draft.version,
        saved_at=draft.modified,
        author_id=draft.updated_by_id,
        title=draft.title,
        blocks=draft.blocks,
        protected=draft.protected,
        content=draft.content,
        cover=draft.cover,
        schema_version=draft.schema_version,
        path=draft.path,
        audience=draft.audience,
        group_ids=draft.group_ids,
    )
    draft.checkpoint_at = now


def _store(
    draft, *, user, base, candidate, proposal, save_digest=None, replacing=False
):
    now = timezone.now()
    if not draft.active:
        draft.checkpoint_at = now
    elif (
        replacing
        or draft.updated_by_id != user.pk
        or draft.checkpoint_at is None
        or now - draft.checkpoint_at >= CHECKPOINT_INTERVAL
    ):
        _checkpoint(draft, now)
    draft.active = True
    draft.base_version = base
    draft.last_save_digest = save_digest
    draft.version += 1
    draft.updated_by = user
    draft.title = candidate.title
    draft.blocks = candidate.blocks
    draft.protected = candidate.protected
    draft.content = candidate.content
    draft.cover = candidate.cover
    draft.schema_version = candidate.schema_version
    draft.path = proposal.path
    draft.audience = proposal.audience
    draft.group_ids = list(proposal.groups)
    draft.save()
    return draft


def _close_and_advance_version(draft, user):
    draft.version += 1
    draft.last_save_digest = None
    draft.active = False
    draft.updated_by = user
    draft.title = "" if draft.page_id else draft.title
    draft.blocks = []
    draft.content = ""
    draft.cover = None
    draft.protected = {}
    draft.path = ""
    draft.audience = ""
    draft.group_ids = []
    draft.save()


def working_copy(page, draft):
    if draft.active:
        revisions.check_schema(draft)
        return draft
    return revisions.current_revision(page)


def _save_digest(title, blocks, proposal, cover):
    settings_sent = astuple(proposal) if proposal is not None else None
    try:
        # Omission keeps the previous cover and the digest used by earlier editors.
        fields = [title, blocks, settings_sent]
        if cover is not revisions.KEEP_COVER:
            fields.append(cover)
        payload = json.dumps(fields, sort_keys=True)
    except TypeError, ValueError, RecursionError:
        raise ValidationError("Check the page format.") from None
    return hashlib.sha256(payload.encode()).hexdigest()


@transaction.atomic
def save(
    target, *, user, version, title, blocks, proposal=None, cover=revisions.KEEP_COVER
):
    page, draft = target.open(user, lock=True, start=version.draft == 0)
    if proposal is not None:
        proposal.validate(user, page)
    digest = _save_digest(title, blocks, proposal, cover)
    if version.retries_last_save(draft, user, digest):
        Version(version.live, draft.version).check(page, draft)
        return draft
    version.check(page, draft)
    if proposal is None:
        proposal = Proposal.from_draft(draft)
    candidate = revisions.edit_revision(
        working_copy(page, draft), title, blocks, allow_untitled=True, cover=cover
    )
    if draft.active and (
        candidate.title == draft.title
        and candidate.blocks == draft.blocks
        and candidate.cover == draft.cover
        and proposal.path == draft.path
        and proposal.audience == draft.audience
        and list(proposal.groups) == draft.group_ids
    ):
        return draft
    return _store(
        draft,
        user=user,
        base=version.live,
        candidate=candidate,
        proposal=proposal,
        save_digest=digest,
    )


def past(page, draft, *, revision=None, snapshot=None):
    if snapshot is None and revision is not None and page.pk:
        return revisions.past_revision(revisions.current_revision(page), revision)
    if revision is None and type(snapshot) is int and 0 < snapshot <= draft.version:
        item = history(draft).filter(version=snapshot).first()
        if item:
            revisions.check_schema(item)
            return item
    raise ValidationError("Choose a version of this page.")


@transaction.atomic
def restore(target, *, user, version, revision=None, snapshot=None):
    page, draft = target.open(user, lock=True)
    version.check(page, draft)
    item = past(page, draft, revision=revision, snapshot=snapshot)
    proposal = Proposal() if page.pk else Proposal.from_draft(item)
    return _store(
        draft,
        user=user,
        base=version.live,
        candidate=item,
        proposal=proposal,
        replacing=True,
    )


@transaction.atomic
def discard(target, *, user, version):
    page, draft = target.open(user, lock=True)
    version.check(page, draft, review=True)
    if not draft.active:
        raise revisions.Conflict
    _checkpoint(draft, timezone.now())
    _close_and_advance_version(draft, user)


@transaction.atomic
def accept_live_change(target, *, user, version):
    if not target.page_id or not can_publish(user, new=False):
        raise PermissionDenied
    page, draft = target.open(user, lock=True)
    version.check(page, draft, review=True)
    if not draft.active or draft.base_version == version.live:
        raise revisions.Conflict
    draft.base_version = version.live
    draft.version += 1
    draft.last_save_digest = None
    draft.save(update_fields=["base_version", "version", "last_save_digest"])


@transaction.atomic
def publish(target, *, user, version):
    if not can_publish(user, new=target.page_id is None):
        raise PermissionDenied
    try:
        page, draft = target.open(user, lock=True)
    except FlatPageDraft.DoesNotExist:
        return FlatPage.objects.get(
            draft__pk=target.draft_id,
            draft__site_id=settings.SITE_ID,
            draft__updated_by=user,
            draft__active=False,
            draft__published_version=version.draft,
            draft__base_version=version.live,
            draft__version=version.draft + 1,
        )
    if (
        not draft.active
        and draft.published_version == version.draft
        and draft.updated_by_id == user.pk
        and draft.base_version == version.live
        and draft.version == version.draft + 1
    ):
        return page
    version.check(page, draft)
    if not draft.active:
        raise revisions.Conflict
    revisions.check_schema(draft)
    if page.pk:
        current = revisions.current_revision(page)
        candidate = revisions.edit_revision(draft, draft.title, draft.blocks)
        revisions.publish_revision(page, current, candidate, user)
    else:
        page = revisions.create(
            page,
            user=user,
            path=draft.path,
            audience=draft.audience,
            group_ids=draft.group_ids,
            title=draft.title,
            blocks=draft.blocks,
            cover=draft.cover,
        )
        draft.page = page
    draft.published_version = draft.version
    _close_and_advance_version(draft, user)
    return page
