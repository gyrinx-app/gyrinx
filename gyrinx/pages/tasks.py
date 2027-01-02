"""Build public guide images on publication and catch up imported pages."""

import logging
from datetime import timedelta
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.tasks import task
from django.utils import timezone
from PIL import Image, ImageOps

from gyrinx.images import flattened
from gyrinx.pages.discovery import discoverable_path, public_flatpages
from gyrinx.pages.images import (
    PREVIEW_SIZE,
    fits_preview,
    rendition,
    source_name,
    upload_name,
    with_published_cover,
)
from gyrinx.pages.models import FlatPageImage
from gyrinx.pages.presentation import sanitised_soup
from gyrinx.tasks import TaskRoute

logger = logging.getLogger(__name__)
BATCH_SIZE = 24
MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 16_000_000
WEBP_MAX_DIMENSION = 16_383


def _store(name, image, kind, *, smaller_than=None):
    buffer = BytesIO()
    image.save(buffer, format=kind, quality=88)
    size = buffer.tell()
    if smaller_than is not None and size >= smaller_than:
        return False
    # An interrupted delivery can leave complete renditions and a partial file.
    if default_storage.exists(name):
        if default_storage.size(name) == size:
            return True
        default_storage.delete(name)
    if default_storage.save(name, ContentFile(buffer.getvalue())) != name:
        raise OSError("Unexpected name for public image")
    return True


def _render(source):
    with default_storage.open(source, "rb") as stored:
        # A bounded read can still download the entire object.
        if stored.size > MAX_BYTES:
            logger.warning("Skipping oversized flatpage image %s", source)
            return None
        raw = stored.read(MAX_BYTES + 1)
    # Only validation of the immutable bytes is permanent. Storage errors can retry.
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError("Image exceeds upload limit")
        with Image.open(
            BytesIO(raw), formats=("JPEG", "PNG", "GIF", "WEBP")
        ) as original:
            if original.width * original.height > MAX_PIXELS:
                raise ValueError("Image exceeds pixel limit")
            # Keep all frames and their timing in the original animation.
            if getattr(original, "is_animated", False):
                return original.size, [], False
            image = ImageOps.exif_transpose(original)
            # Expand palette colours and colour-key transparency before resizing.
            mode = "RGBA" if image.has_transparency_data else "RGB"
            if image.mode != mode:
                image = image.convert(mode)
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        logger.warning("Skipping flatpage image %s: %s", source, error)
        return None
    widths = []
    for width in (480, 800, 1200, 1600):
        if width >= image.width:
            break
        height = max(1, round(image.height * width / image.width))
        if height > WEBP_MAX_DIMENSION:
            break
        small = image.resize((width, height), Image.Resampling.LANCZOS)
        if _store(
            rendition(source, f"{width}.webp"), small, "WEBP", smaller_than=len(raw)
        ):
            widths.append(width)
    preview = fits_preview(*image.size)
    if preview:
        card = ImageOps.pad(
            flattened(image),
            PREVIEW_SIZE,
            color="white",
            method=Image.Resampling.LANCZOS,
        )
        _store(rendition(source, "preview.jpg"), card, "JPEG")
    return image.size, widths, preview


@transaction.atomic
def _prepare(source, retry_before):
    # The unique source serialises concurrent deliveries without locking a page.
    image, created = FlatPageImage.objects.select_for_update().get_or_create(
        source=source
    )
    if not created and not image.can_retry(retry_before):
        return
    try:
        result = _render(source)
    except Exception:
        logger.exception("Could not prepare flatpage image %s", source)
    else:
        if result is None:
            image.rejected = True
        else:
            (image.width, image.height), image.widths, image.has_preview = result
    image.save()


@task
def prepare_flatpage_images(page_id: int | None = None):
    pages = with_published_cover(public_flatpages()).select_related("options")
    if page_id is not None:
        pages = pages.filter(pk=page_id)
    sources = set()
    if page_id is None:
        from gyrinx.pages.changelog.models import ChangelogRevision

        # Select the latest revision before skipping removed covers.
        covers = (
            ChangelogRevision.objects.filter(entry__archived=False)
            .order_by("entry_id", "-number")
            .distinct("entry_id")
            .values_list("cover", flat=True)
        )
        for cover in covers.iterator():
            if cover and (name := upload_name(cover["src"])):
                sources.add(name)
    for page in pages.iterator():
        if not discoverable_path(page.url):
            continue
        if page.published_cover and (name := upload_name(page.published_cover["src"])):
            sources.add(name)
        options = getattr(page, "options", None)
        for html in (options.introduction if options else "", page.content):
            if "<img" in html.lower():
                for tag in sanitised_soup(html).select("img[src]"):
                    if name := source_name(tag):
                        sources.add(name)
    retry_before = timezone.now() - timedelta(hours=1)
    known = (
        FlatPageImage.objects.filter(source__in=sources)
        .only("source", "width", "rejected", "modified")
        .order_by("modified")
    )
    retries = []
    for image in known.iterator():
        sources.discard(image.source)
        if image.can_retry(retry_before):
            retries.append(image.source)
    # New uploads take precedence over retries of unavailable files.
    for source in (sorted(sources) + retries)[:BATCH_SIZE]:
        _prepare(source, retry_before)


@task
def prepare_changelog_cover(entry_id: str):
    from gyrinx.pages.changelog.models import ChangelogRevision

    cover = (
        ChangelogRevision.objects.filter(entry_id=entry_id, entry__archived=False)
        .order_by("-number")
        .values_list("cover", flat=True)
        .first()
    )
    if cover and (name := upload_name(cover["src"])):
        _prepare(name, timezone.now() - timedelta(hours=1))


task_routes = [
    TaskRoute(prepare_flatpage_images, schedule="9,24,39,54 * * * *"),
    TaskRoute(prepare_changelog_cover),
]
