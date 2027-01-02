"""Changelog writes lock the live entry first, then its single working draft."""

from dataclasses import dataclass
from functools import partial
from uuid import UUID

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from gyrinx.pages.drafts.models import DRAFT_RETENTION
from gyrinx.pages.drafts.services import CHECKPOINT_INTERVAL, Version, history
from gyrinx.pages.revisions import Conflict, check_schema
from gyrinx.site.models import ChangelogEntry

from . import documents
from .models import ChangelogDraft, ChangelogDraftSnapshot, ChangelogRevision


def can_publish(user, *, new):
    return user.has_perm("gyrinxsite.change_changelogentry") and (
        not new or user.has_perm("gyrinxsite.add_changelogentry")
    )


def can_edit(user):
    return user.is_staff and (
        can_publish(user, new=False)
        or user.has_perm("changelog_drafts.change_changelogdraft")
    )


def can_start(user):
    return can_publish(user, new=True) or (
        can_edit(user) and user.has_perm("changelog_drafts.add_changelogdraft")
    )


def unpublished(user):
    rows = ChangelogDraft.objects.filter(entry=None).exclude(
        active=False, modified__lt=timezone.now() - DRAFT_RETENTION
    )
    if not can_start(user):
        return rows.none()
    return rows if can_publish(user, new=True) else rows.filter(created_by=user)


@dataclass(frozen=True)
class Target:
    entry_id: UUID | None = None
    draft_id: UUID | None = None

    def open(self, user, *, lock=False, start=False):
        if not settings.CHANGELOG_EDITOR_ENABLED or not can_edit(user):
            raise PermissionDenied
        if self.entry_id:
            entries = ChangelogEntry.live().prefetch_related("tags")
            if lock:
                entries = entries.select_for_update()
            entry = entries.get(pk=self.entry_id)
            drafts = ChangelogDraft.objects.filter(entry=entry)
            if lock:
                drafts = drafts.select_for_update()
            return entry, drafts.first() or ChangelogDraft(entry=entry, created_by=user)

        if not can_start(user):
            raise PermissionDenied
        if not self.draft_id:
            raise ChangelogDraft.DoesNotExist
        rows = unpublished(user)
        if lock:
            rows = rows.select_for_update()
        draft = rows.filter(pk=self.draft_id).first()
        if draft is None:
            if not start:
                raise ChangelogDraft.DoesNotExist
            if lock:
                # Simultaneous first saves race on the UUID. A losing tab must
                # never update a private draft or resurrect a published draft.
                draft, created = ChangelogDraft.objects.get_or_create(
                    pk=self.draft_id, defaults={"created_by": user}
                )
                if not created:
                    draft = rows.filter(pk=self.draft_id).first()
                    if draft is None:
                        raise Conflict
            else:
                draft = ChangelogDraft(pk=self.draft_id, created_by=user)
        return None, draft


def verify(version, entry, draft, *, review=False):
    if version.draft != draft.version or version.live != documents.live_version(entry):
        raise Conflict
    if draft.active and draft.base_version != version.live and not review:
        raise Conflict


def working_copy(entry, draft):
    if draft.active:
        check_schema(draft)
        return draft
    return documents.published(entry)


def _fields(source):
    return {
        "title": source.title,
        "details": source.details,
        "blocks": source.blocks,
        "schema_version": source.schema_version,
        "content": source.content,
        "protected": source.protected,
        "cover": source.cover,
    }


def _checkpoint(draft, now):
    ChangelogDraftSnapshot.objects.create(
        draft=draft,
        version=draft.version,
        saved_at=draft.modified,
        author_id=draft.updated_by_id,
        **_fields(draft),
    )
    draft.checkpoint_at = now


def _store(draft, user, base, candidate, *, digest=None):
    now = timezone.now()
    if not draft.active:
        draft.checkpoint_at = now
    elif (
        digest is None
        or draft.updated_by_id != user.pk
        or not draft.checkpoint_at
        or now - draft.checkpoint_at >= CHECKPOINT_INTERVAL
    ):
        _checkpoint(draft, now)
    for field, value in _fields(candidate).items():
        setattr(draft, field, value)
    draft.active = True
    draft.base_version = base
    draft.last_save_digest = digest
    draft.version += 1
    draft.updated_by = user
    draft.save()
    return draft


def _close(draft, user):
    draft.version += 1
    draft.updated_by = user
    draft.last_save_digest = None
    draft.active = False
    if draft.entry_id:
        draft.title = ""
        draft.details = {}
    draft.blocks = []
    draft.content = ""
    draft.protected = {}
    draft.cover = None
    draft.save()


@transaction.atomic
def copy_published(user, entry_id):
    if not can_start(user):
        raise PermissionDenied
    entry, _ = Target(entry_id=entry_id).open(user, lock=True)
    source = documents.published(entry)
    source.details = {**source.details, "date": timezone.localdate().isoformat()}
    draft = ChangelogDraft(created_by=user)
    return _store(draft, user, documents.live_version(None), source)


@transaction.atomic
def save(target, user, version, data):
    entry, draft = target.open(user, lock=True, start=version.draft == 0)
    digest = documents.digest(data)
    if version.retries_last_save(draft, user, digest):
        verify(Version(version.live, draft.version), entry, draft)
        return draft
    verify(version, entry, draft)
    candidate = documents.edited(working_copy(entry, draft), **data)
    if draft.active and _fields(candidate) == _fields(draft):
        return draft
    return _store(draft, user, version.live, candidate, digest=digest)


def past(entry, draft, *, revision=None, snapshot=None):
    item = None
    if entry and snapshot is None and type(revision) is int and 0 < revision < 2**63:
        item = entry.cms_revisions.filter(number=revision).first()
    if revision is None and type(snapshot) is int and 0 < snapshot <= draft.version:
        item = history(draft).filter(version=snapshot).first()
    if not item:
        raise ValidationError("Choose a version of this entry.")
    check_schema(item)
    return item


@transaction.atomic
def restore(target, user, version, data):
    entry, draft = target.open(user, lock=True)
    verify(version, entry, draft)
    item = past(entry, draft, **data)
    return _store(draft, user, version.live, item)


@transaction.atomic
def discard(target, user, version):
    entry, draft = target.open(user, lock=True)
    verify(version, entry, draft, review=True)
    if not draft.active:
        raise Conflict
    _checkpoint(draft, timezone.now())
    _close(draft, user)


@transaction.atomic
def review(target, user, version):
    if not target.entry_id or not can_publish(user, new=False):
        raise PermissionDenied
    entry, draft = target.open(user, lock=True)
    verify(version, entry, draft, review=True)
    if not draft.active or draft.base_version == version.live:
        raise Conflict
    draft.base_version = version.live
    draft.version += 1
    draft.last_save_digest = None
    draft.save(update_fields=["base_version", "version", "last_save_digest"])


@transaction.atomic
def publish(target, user, version):
    if not can_publish(user, new=not target.entry_id):
        raise PermissionDenied
    try:
        entry, draft = target.open(user, lock=True)
    except ChangelogDraft.DoesNotExist:
        return ChangelogEntry.live().get(
            cms_draft__pk=target.draft_id,
            cms_draft__updated_by=user,
            cms_draft__active=False,
            cms_draft__published_version=version.draft,
            cms_draft__base_version=version.live,
            cms_draft__version=version.draft + 1,
        )
    if not draft.active:
        if (
            draft.published_version == version.draft
            and draft.updated_by_id == user.pk
            and draft.base_version == version.live
            and draft.version == version.draft + 1
        ):
            return entry
        raise Conflict
    verify(version, entry, draft)
    check_schema(draft)
    if not draft.title.strip():
        raise ValidationError("Enter a title before publishing.")
    tags = documents.validate_details(draft.details, publishing=True)
    current = documents.published(entry)
    if entry is None:
        entry = ChangelogEntry()
    elif current._state.adding:
        current.save(force_insert=True)
    documents.apply(entry, draft)
    entry.save_with_user(user=user)
    entry.tags.set(tags)
    ChangelogRevision.objects.create(
        entry=entry, number=current.number + 1, author=user, **_fields(draft)
    )
    draft.entry = entry
    draft.published_version = draft.version
    if draft.cover:
        from gyrinx.pages.tasks import prepare_changelog_cover

        transaction.on_commit(
            partial(prepare_changelog_cover.enqueue, str(entry.pk)), robust=True
        )
    _close(draft, user)
    return entry
