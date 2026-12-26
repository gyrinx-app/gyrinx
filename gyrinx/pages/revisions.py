"""Versioned editing for flat pages. Callers authorise access to the page."""

import hashlib
import json
from copy import copy
from dataclasses import dataclass
from functools import partial

from django.conf import settings
from django.contrib.flatpages.models import FlatPage
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.documents import import_body, render_body
from gyrinx.pages.models import FlatPageDocument, FlatPageRevision
from gyrinx.pages.presentation import sanitised_soup
from gyrinx.pages.tasks import prepare_flatpage_images


class Conflict(Exception):
    """Another writer changed the published page."""


@dataclass(frozen=True)
class Document:
    title: str
    blocks: list[dict]
    version: str
    history: list[dict]


def _version(page, number):
    # Include the revision number so restoring an earlier body also invalidates tabs.
    data = [page.pk, page.url, page.title, page.content, page.template_name, number]
    return hashlib.sha256(json.dumps(data).encode()).hexdigest()


def _check_schema(revision):
    if revision.schema_version != 1:
        raise ValidationError("This editor cannot open that revision.")


def _editable_images(revision):
    """Reinterpret old protected images in memory, without rewriting history."""
    if not revision.protected:
        return revision
    for index, block in enumerate(revision.blocks):
        if block["type"] != "protected":
            continue
        raw = revision.protected[block["ref"]]
        if "<img" not in raw.lower():
            continue
        try:
            imported, _ = import_body(raw)
        except ValidationError:
            continue
        if len(imported) == 1 and imported[0]["type"] == "img":
            revision.blocks[index] = {**imported[0], "id": block["id"]}
            del revision.protected[block["ref"]]
    return revision


def _current(page):
    if page.template_name:
        raise ValidationError(
            "Use the original editor for pages with custom templates."
        )
    revision = (
        FlatPageRevision.objects.filter(document__page=page).order_by("-number").first()
    )
    if revision is None:
        blocks, protected = import_body(page.content)
        revision = FlatPageRevision(
            number=0,
            title=page.title,
            content=page.content,
            blocks=blocks,
            protected=protected,
        )
    elif (revision.title, revision.content) != (page.title, page.content):
        raise Conflict(
            "The published page differs from its latest revision. Check the page before editing."
        )
    _check_schema(revision)
    return _editable_images(revision) if revision.number else revision


def _checked(page, version):
    revision = _current(page)
    if version != _version(page, revision.number):
        raise Conflict("Someone changed this page. Copy your edits before reloading.")
    return revision


def _with_excerpt(block, protected):
    if block["type"] != "protected":
        return block
    fragment = sanitised_soup(protected[block["ref"]])
    text = " ".join(fragment.stripped_strings)
    if not text:
        media = fragment.find(["img", "iframe"])
        if media:
            text = str(media.get("alt") or media.get("title") or "")
    return {**block, "reason": text[:160] or "Existing formatting"}


def _document(page, revision):
    history = []
    if revision.number:
        rows = (
            FlatPageRevision.objects.filter(
                document_id=revision.document_id, number__lte=revision.number
            )
            .order_by("-number")
            .values("number", "title", "created", "author__username")
        )
        history = [
            dict(
                number=row["number"],
                title=row["title"],
                created=row["created"].isoformat(),
                author=row["author__username"]
                or ("Original page" if row["number"] == 1 else "Deleted user"),
            )
            for row in rows
        ]
    return Document(
        revision.title,
        [_with_excerpt(block, revision.protected) for block in revision.blocks],
        _version(page, revision.number),
        history,
    )


def load(page) -> Document:
    return _document(page, _current(page))


def _edited(current, title, blocks):
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 200
        or "\x00" in title
        or any(0xD800 <= ord(c) <= 0xDFFF for c in title)
    ):
        raise ValidationError("Enter a page title of up to 200 characters.")
    content = render_body(blocks, current.protected, previous=current)
    blocks = [
        {**block, "reason": "Existing formatting"}
        if block["type"] == "protected"
        else block
        for block in blocks
    ]
    # A title edit must leave the original HTML byte for byte intact.
    return FlatPageRevision(
        title=title,
        blocks=blocks,
        protected=current.protected,
        content=current.content if blocks == current.blocks else content,
    )


def _past(current, number):
    if type(number) is not int or not 1 <= number <= current.number:
        raise ValidationError("Choose a revision of this page.")
    revision = FlatPageRevision.objects.get(
        document_id=current.document_id, number=number
    )
    _check_schema(revision)
    return _editable_images(revision)


def _apply(page, revision):
    page.title, page.content = revision.title, revision.content
    return page


def preview(page, *, version, title, blocks):
    current = _checked(page, version)
    return _apply(copy(page), _edited(current, title, blocks))


def preview_revision(page, *, number):
    return _apply(copy(page), _past(_current(page), number))


def _publish(page, current, candidate, user):
    if (current.title, current.blocks, current.content) == (
        candidate.title,
        candidate.blocks,
        candidate.content,
    ):
        return _document(page, current)
    if not current.number:
        # Keep the exact pre-import HTML, including whitespace and protected sections.
        current.document = FlatPageDocument.objects.create(page=page)
        current.number = 1
        current.save(force_insert=True)
    published = FlatPageRevision.objects.create(
        document_id=current.document_id,
        number=current.number + 1,
        author=user,
        title=candidate.title,
        content=candidate.content,
        blocks=candidate.blocks,
        protected=candidate.protected,
    )
    _apply(page, published).save(update_fields=["title", "content"])
    transaction.on_commit(
        partial(prepare_flatpage_images.enqueue, page.pk), robust=True
    )
    return _document(page, published)


@transaction.atomic
def save(page, *, version, title, blocks, user) -> Document:
    page = _lock_page(page, user)
    current = _checked(page, version)
    return _publish(page, current, _edited(current, title, blocks), user)


@transaction.atomic
def restore(page, *, version, number, user) -> Document:
    page = _lock_page(page, user)
    current = _checked(page, version)
    return _publish(page, current, _past(current, number), user)


def _lock_page(page, user):
    if not settings.FLATPAGE_EDITOR_ENABLED:
        raise PermissionDenied
    # While waiting for the admin transaction, the page may have moved to a
    # different site or group. Recheck the published access rules under lock.
    try:
        locked = FlatPage.objects.select_for_update().get(pk=page.pk)
    except FlatPage.DoesNotExist as exc:
        raise Conflict("This page has been deleted.") from exc
    if (
        not accessible_flatpages(site_id=settings.SITE_ID, user=user)
        .filter(pk=locked.pk)
        .exists()
    ):
        raise PermissionDenied
    return locked
