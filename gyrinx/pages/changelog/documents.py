"""Translate changelog metadata and Pages blocks to and from published entries."""

import hashlib
import json
from datetime import date
from uuid import UUID

from django.core.exceptions import ValidationError
from django.utils import timezone

from gyrinx.pages import revisions
from gyrinx.pages.documents import import_body, render_body
from gyrinx.pages.images import validated_cover
from gyrinx.site.models import ChangelogEntryTag

from .models import ChangelogRevision

FLAIRS = ("flair_", "second_flair_")
FLAIR_FIELDS = ("text", "colour", "active", "pulse")


def digest(value):
    try:
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
    except (TypeError, ValueError, RecursionError) as exc:
        raise ValidationError("Check the entry format.") from exc


def _text(value, limit):
    return (
        isinstance(value, str)
        and len(value) <= limit
        and "\x00" not in value
        and not any(0xD800 <= ord(c) <= 0xDFFF for c in value)
    )


def validate_details(data, *, publishing=False):
    if not isinstance(data, dict) or data.keys() != {"date", "tags", "flairs"}:
        raise ValidationError("Check the entry details.")
    day = data["date"]
    if day != "" or publishing:
        try:
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError
        except TypeError, ValueError:
            raise ValidationError("Enter the date the change shipped.") from None
    ids = data["tags"]
    if not isinstance(ids, list) or len(ids) > 1000:
        raise ValidationError("Check the selected tags.")
    try:
        if any(not isinstance(pk, str) or str(UUID(pk)) != pk for pk in ids):
            raise ValueError
    except ValueError:
        raise ValidationError("Check the selected tags.") from None
    tags = ChangelogEntryTag.objects.filter(pk__in=ids).order_by("pk")
    if publishing:
        tags = tags.select_for_update()
    selected = list(tags)
    if len(selected) != len(ids):
        raise ValidationError("A tag changed. Check the selected tags.")
    flairs = data["flairs"]
    if not isinstance(flairs, list) or len(flairs) != len(FLAIRS):
        raise ValidationError("Check both flairs.")
    for flair in flairs:
        if (
            not isinstance(flair, dict)
            or flair.keys() != set(FLAIR_FIELDS)
            or not _text(flair["text"], 20)
            or flair["colour"] not in ChangelogEntryTag.Colour.values
            or not isinstance(flair["active"], bool)
            or not isinstance(flair["pulse"], bool)
        ):
            raise ValidationError("Check the flair text and colour.")
    return selected


def entry_details(entry):
    return {
        "date": entry.date.isoformat(),
        "tags": sorted(str(t.pk) for t in entry.tags.all()),
        "flairs": [
            {key: getattr(entry, prefix + key) for key in FLAIR_FIELDS}
            for prefix in FLAIRS
        ],
    }


def live_version(entry):
    if entry is None:
        return digest(None)
    return digest(
        [
            str(entry.pk),
            entry.modified.isoformat(),
            entry.title,
            entry.body,
            entry_details(entry),
        ]
    )


def published(entry):
    if entry is None:
        return ChangelogRevision(
            number=0,
            blocks=import_body("")[0],
            details={
                "date": timezone.localdate().isoformat(),
                "tags": [],
                "flairs": [
                    {"text": "", "colour": "default", "active": False, "pulse": False}
                    for _ in FLAIRS
                ],
            },
        )
    last = entry.cms_revisions.order_by("-number").first()
    details = entry_details(entry)
    if last and last.content == entry.body:
        revisions.check_schema(last)
        if last.title == entry.title and last.details == details:
            return last
        blocks, protected = last.blocks, last.protected
    else:
        blocks, protected = import_body(entry.body)
    # Preserve edits made through Django admin as a separate baseline on publish.
    return ChangelogRevision(
        entry=entry,
        number=last.number + 1 if last else 1,
        title=entry.title,
        content=entry.body,
        details=details,
        blocks=blocks,
        protected=protected,
        cover=last.cover if last else None,
    )


def edited(
    current, *, title=None, blocks=None, details=None, cover=revisions.KEEP_COVER
):
    if not _text(title, 255):
        raise ValidationError("Enter a title of up to 255 characters.")
    if not isinstance(blocks, list) or not isinstance(details, dict):
        raise ValidationError("Check the entry format.")
    validate_details(details)
    content = render_body(blocks, current.protected, previous=current)
    blocks = [
        {**node, "reason": "Existing formatting"}
        if node["type"] == "protected"
        else node
        for node in blocks
    ]
    return ChangelogRevision(
        title=title,
        details={**details, "tags": sorted(details["tags"])},
        cover=current.cover
        if cover is revisions.KEEP_COVER
        else validated_cover(cover),
        content=current.content if blocks == current.blocks else content,
        blocks=blocks,
        protected=current.protected,
    )


def apply(entry, draft):
    entry.title = draft.title
    entry.date = date.fromisoformat(draft.details["date"])
    entry.body = draft.content
    for prefix, flair in zip(FLAIRS, draft.details["flairs"], strict=True):
        for field in FLAIR_FIELDS:
            setattr(entry, prefix + field, flair[field])
