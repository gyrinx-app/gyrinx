"""Head tags for public editorial pages."""

from bs4 import BeautifulSoup
from django import template
from django.urls import reverse
from django.utils.html import json_script
from django.utils.safestring import mark_safe
from django.utils.text import Truncator

from gyrinx.pages.discovery import (
    CHANGELOG_DESCRIPTION,
    FLATPAGE_TEMPLATES,
    HOME_DESCRIPTION,
    HOME_TITLE,
    absolute_url,
    discoverable_path,
    markdown_path,
    public_flatpages,
)
from gyrinx.pages.images import PREVIEW_SIZE, prepare_markup

register = template.Library()


def summary(html):
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select("script, style, iframe, .flatpage-heading-link"):
        tag.decompose()
    for br in soup.find_all("br"):
        br.append(" ")
    # Older guides often start with a heading and a short image caption.
    paragraphs = (" ".join(p.get_text().split()) for p in soup.find_all("p"))
    text = next((p for p in paragraphs if len(p) >= 40), None)
    if not text:
        for tag in soup.find_all(
            ["p", "li", "div", "h1", "h2", "h3", "h4", "h5", "h6"]
        ):
            tag.append(" ")
        text = " ".join(soup.get_text().split())
    return Truncator(text).chars(160)


def metadata(request, path, title, description, kind="WebPage", **fields):
    url = absolute_url(request, path)
    data = {
        "@context": "https://schema.org",
        "@type": kind,
        "url": url,
        "name": title,
        "description": description,
        **fields,
    }
    if kind != "WebSite":
        data["isPartOf"] = {
            "@type": "WebSite",
            "name": "Gyrinx",
            "url": absolute_url(request, reverse("core:index")),
        }
    # Keep Django's script-safe JSON escaping. Only the fixed MIME type changes.
    script = json_script(data).replace(
        'type="application/json"', 'type="application/ld+json"', 1
    )
    return {
        "url": url,
        "directory": absolute_url(request, reverse("llms_txt")),
        "title": title,
        "description": description,
        "og_type": "article" if kind == "Article" else "website",
        "structured_data": mark_safe(script),  # nosec B703 B308
    }


@register.simple_tag
def home_title():
    return HOME_TITLE


@register.inclusion_tag("pages/metadata.html")
def home_metadata(request):
    return metadata(
        request,
        reverse("core:index"),
        HOME_TITLE,
        HOME_DESCRIPTION,
        "WebSite",
        name="Gyrinx",
    )


def _image(request, preview):
    url = preview.url
    if url.startswith("/"):
        url = absolute_url(request, url)
    return {
        "@type": "ImageObject",
        "url": url,
        "width": PREVIEW_SIZE[0],
        "height": PREVIEW_SIZE[1],
        "description": preview.alt,
    }


@register.inclusion_tag("pages/metadata.html")
def flatpage_metadata(request, page, presentation):
    # Signed-in readers can open additional pages. Never use their access for discovery.
    if (
        page.template_name not in FLATPAGE_TEMPLATES
        or not discoverable_path(page.url)
        or (
            request.user.is_authenticated
            and not public_flatpages().filter(pk=page.pk).exists()
        )
    ):
        return {}
    description = (
        summary(presentation.introduction_html)
        or summary(presentation.content_html)
        or f"{page.title} on Gyrinx."
    )
    # The signed-in navigation can include private ancestors.
    ancestors = presentation.ancestors if request.user.is_anonymous else ()
    fields = {}
    if (
        presentation.parent
        and ancestors
        and all(discoverable_path(item.url) for item in ancestors)
    ):
        fields["breadcrumb"] = {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": position,
                    "name": item.title,
                    "item": absolute_url(request, item.url),
                }
                for position, item in enumerate((*ancestors, page), 1)
            ],
        }
    if preview := presentation.preview:
        fields["primaryImageOfPage"] = _image(request, preview)
    result = metadata(request, page.url, page.title, description, **fields)
    result["image"] = fields.get("primaryImageOfPage")
    if alternate := markdown_path(page.url):
        result["markdown"] = absolute_url(request, alternate)
    return result


@register.inclusion_tag("pages/metadata.html")
def changelog_metadata(request, entry=None):
    if not entry:
        return metadata(
            request,
            reverse("changelog"),
            "Changelog",
            CHANGELOG_DESCRIPTION,
            "CollectionPage",
        )
    fields = {}
    cover = (
        entry.cms_revisions.order_by("-number").values_list("cover", flat=True).first()
    )
    if cover and (preview := prepare_markup([], cover=cover)):
        fields["primaryImageOfPage"] = _image(request, preview)
    result = metadata(
        request,
        reverse("changelog-entry", args=[entry.pk]),
        entry.title,
        summary(entry.body) or f"{entry.title} in the Gyrinx changelog.",
        "Article",
        headline=entry.title,
        datePublished=entry.date.isoformat(),
        dateModified=entry.modified.isoformat(),
        **fields,
    )
    result["image"] = fields.get("primaryImageOfPage")
    return result
