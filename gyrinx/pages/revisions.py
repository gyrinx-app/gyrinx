"""Versioned editing for flat pages. Callers authorise access to the page."""

import hashlib
import json
import re
from copy import copy
from dataclasses import dataclass
from functools import partial

from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.flatpages.models import FlatPage
from django.contrib.sites.models import Site
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.urls import resolve

from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.documents import import_body, render_body
from gyrinx.pages.images import validated_cover
from gyrinx.pages.models import FlatPageDocument, FlatPageRevision, FlatPageVisibility
from gyrinx.pages.presentation import sanitised_soup
from gyrinx.pages.tasks import prepare_flatpage_images

SCHEMA_VERSION = 2
KEEP_COVER = object()


class Conflict(Exception):
    """Another writer changed the published page."""


@dataclass(frozen=True)
class Document:
    title: str
    blocks: list[dict]
    version: str
    history: list[dict]


def page_version(page, number=None):
    if number is None:
        number = (
            FlatPageRevision.objects.filter(document__page=page)
            .order_by("-number")
            .values_list("number", flat=True)
            .first()
            if page.pk
            else 0
        ) or 0
    # Include the revision number so restoring an earlier body also invalidates tabs.
    data = [page.pk, page.url, page.title, page.content, page.template_name, number]
    if page.pk:
        data.extend(
            [
                page.registration_required,
                list(page.sites.order_by("pk").values_list("pk", flat=True)),
                list(
                    FlatPageVisibility.objects.filter(page=page)
                    .order_by("pk", "groups__pk")
                    .values_list("pk", "groups__pk")
                ),
            ]
        )
    return hashlib.sha256(json.dumps(data, default=str).encode()).hexdigest()


def check_schema(revision):
    if revision.schema_version not in (1, SCHEMA_VERSION):
        raise ValidationError("This editor cannot open that revision.")


def _upgrade_protected(revision):
    """Reinterpret newly supported blocks in memory, without rewriting history."""
    if not revision.protected:
        return revision
    for index, block in enumerate(revision.blocks):
        if block["type"] != "protected":
            continue
        raw = revision.protected[block["ref"]]
        try:
            imported, _ = import_body(raw)
        except ValidationError:
            continue
        if len(imported) == 1 and imported[0]["type"] != "protected":
            revision.blocks[index] = {**imported[0], "id": block["id"]}
            del revision.protected[block["ref"]]
    return revision


def current_revision(page):
    if page.template_name:
        raise ValidationError(
            "Use the original editor for pages with custom templates."
        )
    revision = None
    if page.pk:
        revision = (
            FlatPageRevision.objects.filter(document__page=page)
            .order_by("-number")
            .first()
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
    check_schema(revision)
    return _upgrade_protected(revision) if revision.number else revision


def checked_revision(page, version):
    revision = current_revision(page)
    if version != page_version(page, revision.number):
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


def display_blocks(revision):
    return [_with_excerpt(block, revision.protected) for block in revision.blocks]


def published_history(page, through=None):
    rows = FlatPageRevision.objects.filter(document__page=page)
    if through is not None:
        rows = rows.filter(number__lte=through)
    return [
        dict(
            number=row["number"],
            title=row["title"],
            created=row["created"].isoformat(),
            author=row["author__username"]
            or ("Original page" if row["number"] == 1 else "Deleted user"),
        )
        for row in rows.order_by("-number").values(
            "number", "title", "created", "author__username"
        )
    ]


def _document(page, revision):
    history = published_history(page, revision.number) if revision.number else []
    return Document(
        revision.title,
        display_blocks(revision),
        page_version(page, revision.number),
        history,
    )


def load(page) -> Document:
    return _document(page, current_revision(page))


def edit_revision(current, title, blocks, *, allow_untitled=False, cover=KEEP_COVER):
    if (
        not isinstance(title, str)
        or (not allow_untitled and not title.strip())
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
        schema_version=SCHEMA_VERSION,
        cover=current.cover if cover is KEEP_COVER else validated_cover(cover),
        content=current.content if blocks == current.blocks else content,
    )


def past_revision(current, number):
    if type(number) is not int or not 1 <= number <= current.number:
        raise ValidationError("Choose a revision of this page.")
    revision = FlatPageRevision.objects.get(
        document_id=current.document_id, number=number
    )
    check_schema(revision)
    return _upgrade_protected(revision)


def apply_revision(page, revision):
    page.title, page.content = revision.title, revision.content
    return page


def preview(page, *, version, title, blocks):
    current = checked_revision(page, version)
    return apply_revision(copy(page), edit_revision(current, title, blocks))


def preview_revision(page, *, number):
    return apply_revision(copy(page), past_revision(current_revision(page), number))


def publish_revision(page, current, candidate, user):
    if (current.title, current.blocks, current.content, current.cover) == (
        candidate.title,
        candidate.blocks,
        candidate.content,
        candidate.cover,
    ):
        return current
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
        schema_version=candidate.schema_version,
        cover=candidate.cover,
    )
    apply_revision(page, published).save(update_fields=["title", "content"])
    transaction.on_commit(
        partial(prepare_flatpage_images.enqueue, page.pk), robust=True
    )
    return published


def _publication_groups(user, audience, group_ids):
    if audience != "groups":
        if audience not in ("public", "signed-in") or group_ids != []:
            raise ValidationError("Choose who can read the page.")
        return []
    if not user.has_perm("pages.add_flatpagevisibility"):
        raise PermissionDenied
    if (
        not isinstance(group_ids, list)
        or not group_ids
        or not all(type(pk) is int and 0 < pk <= 2_147_483_647 for pk in group_ids)
    ):
        raise ValidationError("Choose at least one group.")
    groups = list(
        Group.objects.select_for_update().filter(pk__in=group_ids).order_by("pk")
    )
    if len(groups) != len(set(group_ids)):
        raise ValidationError(
            "A selected group no longer exists. Check your selection."
        )
    return groups


def _check_ancestors(site, path, audience, groups):
    # Use the submitted path even when the editor cannot see a parent in Pages.
    prefixes = {"/"}
    for i, char in enumerate(path[:-1]):
        if i and char == "/":
            prefixes.update((path[:i], path[: i + 1]))
    parents = FlatPage.objects.filter(sites=site, url__in=prefixes).values_list(
        "pk",
        "registration_required",
        "flatpagevisibility__pk",
        "flatpagevisibility__groups__pk",
    )
    allowed = {}
    for pk, signed_in, rule, group in parents:
        if signed_in and audience == "public":
            raise ValidationError(
                "A parent page requires sign-in. Choose signed-in users or selected groups, or change the path."
            )
        if rule is not None:
            allowed.setdefault(pk, set()).add(group)
    selected = {group.pk for group in groups}
    if any(not selected or not selected <= readers for readers in allowed.values()):
        raise ValidationError(
            "A parent page limits access to groups. Choose groups that can read the parent page or change the path."
        )


@transaction.atomic
def create(page, *, user, path, audience, group_ids, title, blocks, cover=None):
    if (
        not isinstance(path, str)
        or len(path) > 100
        or not re.fullmatch(r"/(?:[a-z0-9][a-z0-9_-]*/)+", path)
    ):
        raise ValidationError(
            "Use a path like /guides/first-game/ with lowercase letters, numbers, hyphens or underscores."
        )
    candidate = edit_revision(current_revision(page), title, blocks, cover=cover)
    body = sanitised_soup(candidate.content)
    if not body.get_text(strip=True) and not body.find("img"):
        raise ValidationError("Add content before publishing.")
    # FlatPage has no per-site uniqueness constraint. Serialise first publishes
    # on this site so simultaneous submissions cannot claim the same path.
    site = Site.objects.select_for_update().get(pk=settings.SITE_ID)
    if (
        resolve(path).url_name != "flatpage"
        or FlatPage.objects.filter(sites=site, url=path).exists()
    ):
        raise ValidationError("This path is already in use. Choose another path.")
    groups = _publication_groups(user, audience, group_ids)
    _check_ancestors(site, path, audience, groups)
    page.url = path
    page.registration_required = audience != "public"
    apply_revision(page, candidate).save(force_insert=True)
    page.sites.add(site)
    if groups:
        FlatPageVisibility.objects.create(page=page).groups.add(*groups)
    candidate.document = FlatPageDocument.objects.create(page=page)
    candidate.number = 1
    candidate.author = user
    candidate.save(force_insert=True)
    transaction.on_commit(
        partial(prepare_flatpage_images.enqueue, page.pk), robust=True
    )
    return page


@transaction.atomic
def save(page, *, version, title, blocks, user) -> Document:
    page = lock_page(page.pk, user)
    current = checked_revision(page, version)
    return _document(
        page,
        publish_revision(page, current, edit_revision(current, title, blocks), user),
    )


@transaction.atomic
def restore(page, *, version, number, user) -> Document:
    page = lock_page(page.pk, user)
    current = checked_revision(page, version)
    return _document(
        page, publish_revision(page, current, past_revision(current, number), user)
    )


def lock_page(page_id, user):
    if not settings.FLATPAGE_EDITOR_ENABLED:
        raise PermissionDenied
    # While waiting for the admin transaction, the page may have moved to a
    # different site or group. Recheck the published access rules under lock.
    try:
        locked = FlatPage.objects.select_for_update().get(pk=page_id)
    except FlatPage.DoesNotExist as exc:
        raise Conflict("This page has been deleted.") from exc
    if (
        not accessible_flatpages(site_id=settings.SITE_ID, user=user)
        .filter(pk=locked.pk)
        .exists()
    ):
        raise PermissionDenied
    return locked
