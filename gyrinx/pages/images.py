"""Add published image sizes to sanitised guide HTML without reading any files."""

import re
from dataclasses import dataclass

from bs4 import Tag
from django.conf import settings

from gyrinx.artwork import storage_bases
from gyrinx.pages.models import FlatPageImage

# TinyMCE uploads have immutable names at the root of the public media store.
UPLOAD = re.compile(
    r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.(?:jpe?g|png|webp|gif)", re.I
)
PREVIEW_SIZE = (1200, 630)
SIZES = "(min-width: 64rem) 64rem, calc(100vw - 2rem)"


@dataclass(frozen=True)
class Preview:
    url: str
    alt: str


def source_name(tag: Tag) -> str | None:
    address = str(tag.get("src", ""))
    for base in storage_bases():
        if address.startswith(base):
            name = address[len(base) :]
            if UPLOAD.fullmatch(name):
                return name
    return None


def rendition(source: str, filename: str) -> str:
    return f"flatpages/v1/{source}/{filename}"


def _address(source: str, filename: str) -> str:
    return f"{settings.MEDIA_URL.rstrip('/')}/{rendition(source, filename)}"


def prepare_markup(images: list[Tag]) -> Preview | None:
    """The introduction and body share one eager image and one preview."""
    sources = [source_name(tag) for tag in images]
    ready = FlatPageImage.objects.filter(width__gt=0).in_bulk(
        {name for name in sources if name}, field_name="source"
    )
    preferred = automatic = None
    for index, (tag, name) in enumerate(zip(images, sources, strict=True)):
        if index:
            tag["loading"] = "lazy"
        if not name or not (image := ready.get(name)):
            continue
        if not tag.has_attr("width") and not tag.has_attr("height"):
            tag["width"], tag["height"] = str(image.width), str(image.height)
        if image.widths:
            candidates = [
                f"{_address(name, f'{width}.webp')} {width}w" for width in image.widths
            ]
            candidates.append(f"{tag['src']} {image.width}w")
            tag["srcset"] = ", ".join(candidates)
            tag["sizes"] = f"auto, {SIZES}" if index else SIZES

        classes = tag.get("class") or ()
        alt = " ".join(str(tag.get("alt", "")).split())
        if not alt or not image.has_preview or "no-preview" in classes:
            continue
        candidate = Preview(_address(name, "preview.jpg"), alt)
        if "link-preview" in classes:
            preferred = preferred or candidate
        else:
            automatic = automatic or candidate
    return preferred or automatic
