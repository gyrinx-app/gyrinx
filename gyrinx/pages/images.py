"""Add published image sizes to sanitised guide HTML without reading any files."""

import re
from dataclasses import dataclass

from bs4 import Tag
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import OuterRef, Subquery

from gyrinx.artwork import storage_bases
from gyrinx.pages.models import FlatPageImage, FlatPageRevision

# Guide uploads have immutable names at the root of the public media store.
UPLOAD = re.compile(
    r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.(?:jpe?g|png|webp|gif)", re.I
)
MOBILE_WIDTHS = {f"mobile-width-{n}": f"{n}%" for n in (25, 33, 50, 66, 75, 100)}
PREVIEW_SIZE = (1200, 630)
PIXELS = re.compile(r"[1-9][0-9]{0,4}")


@dataclass(frozen=True)
class Preview:
    url: str
    alt: str


def upload_name(address: str) -> str | None:
    for base in storage_bases():
        if address.startswith(base):
            name = address[len(base) :]
            if UPLOAD.fullmatch(name):
                return name
    return None


def source_name(tag: Tag) -> str | None:
    return upload_name(str(tag.get("src", "")))


def fits_preview(width: int, height: int) -> bool:
    return width >= 600 and height >= 315 and width > height


def validated_cover(value):
    if value is None:
        return None
    if not isinstance(value, dict) or value.keys() != {"src", "alt"}:
        raise ValidationError("Choose a cover image and describe it.")
    src, alt = value["src"], value["alt"]
    if not isinstance(src, str) or not upload_name(src) or src.lower().endswith(".gif"):
        raise ValidationError("Upload a JPEG, PNG or WebP cover image.")
    if (
        not isinstance(alt, str)
        or not alt.strip()
        or len(alt) > 512
        or "\x00" in alt
        or any(0xD800 <= ord(c) <= 0xDFFF for c in alt)
    ):
        raise ValidationError("Describe the cover image in up to 512 characters.")
    return {"src": src, "alt": alt.strip()}


def with_published_cover(pages):
    # A null cover on the latest revision means the author removed the previous one.
    latest = FlatPageRevision.objects.filter(document__page_id=OuterRef("pk")).order_by(
        "-number"
    )
    return pages.annotate(published_cover=Subquery(latest.values("cover")[:1]))


def rendition(source: str, filename: str) -> str:
    return f"flatpages/v1/{source}/{filename}"


def _address(source: str, filename: str) -> str:
    return f"{settings.MEDIA_URL.rstrip('/')}/{rendition(source, filename)}"


def _dimensions(tag: Tag, image: FlatPageImage, *, use_auto: bool) -> str:
    width = str(tag.get("width", "")).strip()
    height = str(tag.get("height", "")).strip()
    if not width and not height:
        tag["width"], tag["height"] = str(image.width), str(image.height)
    elif not (PIXELS.fullmatch(width) and PIXELS.fullmatch(height)):
        # With a percentage width or missing height, sizes="auto" can fix the
        # height at 150px. Reserve the original ratio without overriding the width.
        ratio = f"aspect-ratio: auto {image.width} / {image.height};"
        tag["style"] = ratio + str(tag.get("style", ""))
        use_auto = False

    # Estimate the guide's text column at 43rem and allow 1rem for each gutter.
    sizes = "43rem, 100vw - 2rem"
    if PIXELS.fullmatch(width):
        sizes += f", {width}px"
    sizes = f"min({sizes})"
    for name in tag.get("class") or ():
        if name in MOBILE_WIDTHS:
            percent = int(MOBILE_WIDTHS[name][:-1])
            mobile = f"calc({percent}vw - {percent / 50:g}rem)"
            sizes = f"(width < 40rem) {mobile}, {sizes}"
            break
    return f"{'auto, ' if use_auto else ''}{sizes}"


def prepare_markup(images: list[Tag], *, cover=None) -> Preview | None:
    """The introduction and body share one eager image and one preview."""
    sources = [source_name(tag) for tag in images]
    names = {name for name in sources if name}
    cover_name = upload_name(cover["src"]) if cover else None
    if cover_name:
        names.add(cover_name)
    ready = FlatPageImage.objects.filter(width__gt=0).in_bulk(
        names, field_name="source"
    )
    preferred = automatic = None
    for index, (tag, name) in enumerate(zip(images, sources, strict=True)):
        if index:
            tag["loading"] = "lazy"
        if not name or not (image := ready.get(name)):
            continue
        sizes = _dimensions(tag, image, use_auto=bool(index))
        if image.widths:
            candidates = [
                f"{_address(name, f'{width}.webp')} {width}w" for width in image.widths
            ]
            candidates.append(f"{tag['src']} {image.width}w")
            tag["srcset"] = ", ".join(candidates)
            tag["sizes"] = sizes

        classes = tag.get("class") or ()
        alt = " ".join(str(tag.get("alt", "")).split())
        if not alt or not image.has_preview or "no-preview" in classes:
            continue
        candidate = Preview(_address(name, "preview.jpg"), alt)
        if "link-preview" in classes:
            preferred = preferred or candidate
        else:
            automatic = automatic or candidate
    if cover and cover_name:
        image = ready.get(cover_name)
        if image and image.has_preview:
            return Preview(_address(cover_name, "preview.jpg"), cover["alt"])
        return None
    return preferred or automatic
