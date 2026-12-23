"""Discovery is limited to editorial content that a signed-out reader can open."""

import re
from fnmatch import fnmatchcase
from urllib.parse import quote, urljoin

from bs4 import BeautifulSoup
from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import resolve, reverse
from django.views.decorators.http import require_safe
from markdownify import MarkdownConverter

from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.presentation import sanitise_flatpage_html
from gyrinx.site.models import ChangelogEntry

HOME_TITLE = "Free Necromunda gang builder and campaign manager"
HOME_DESCRIPTION = (
    "Build Necromunda gangs, equip fighters and run campaigns for free with Gyrinx. "
    "Track battles and customise your campaign with house rules."
)
CHANGELOG_DESCRIPTION = (
    "Read about new features, rule updates and fixes for Gyrinx’s Necromunda tools."
)

FLATPAGE_TEMPLATES = ("", "flatpages/default.html")
DISALLOWED = (
    "/n23/list/*/fighter/",
    "/n23/list/*/print",
    "/n23/list/*/print/",
    "/n26/gangs/",
    "/accounts/",
    "/admin/",
)


def absolute_url(request, path):
    origin = getattr(settings, "BASE_URL", None) or request.build_absolute_uri("/")
    return origin.rstrip("/") + quote(path, safe="/-._~")


def robots_txt(request):
    rules = [
        "User-agent: Amazonbot\nDisallow: /",
        "User-agent: Bytespider\nDisallow: /",
        "User-agent: *\n" + "\n".join(f"Disallow: {path}" for path in DISALLOWED),
        f"Sitemap: {absolute_url(request, reverse('sitemap'))}",
    ]
    return HttpResponse("\n\n".join(rules) + "\n", content_type="text/plain")


def discoverable_path(path):
    # Stored URLs can be shadowed by a newer application route (e.g. /changelog/).
    # Only publish paths that round-trip through the flatpage fallback.
    return (
        bool(re.fullmatch(r"/(?:[\w.~-]+/)+", path))
        and not {".", ".."}.intersection(path.split("/"))
        and not any(fnmatchcase(path, rule + "*") for rule in DISALLOWED)
        and resolve(path).url_name == "flatpage"
    )


def public_flatpages():
    # A custom template can render something entirely different from the stored body.
    return accessible_flatpages(
        site_id=settings.SITE_ID, user=None, include_registration_required=False
    ).filter(template_name__in=FLATPAGE_TEMPLATES)


def listed_pages(parent=None):
    pages = public_flatpages().only("url", "title").order_by("url")
    if parent:
        pages = pages.filter(url__startswith=parent)
    for page in pages:
        if parent and page.url.count("/") != parent.count("/") + 1:
            continue
        if discoverable_path(page.url):
            yield page


@require_safe
def sitemap(request):
    urls = [
        {"loc": absolute_url(request, reverse("core:index"))},
        {"loc": absolute_url(request, reverse("changelog"))},
    ]
    urls.extend({"loc": absolute_url(request, page.url)} for page in listed_pages())
    urls.extend(
        {
            "loc": absolute_url(request, reverse("changelog-entry", args=[pk])),
            "lastmod": modified.isoformat(),
        }
        for pk, modified in ChangelogEntry.live().values_list("pk", "modified")
    )
    return render(
        request, "pages/sitemap.xml", {"urls": urls}, content_type="application/xml"
    )


def markdown_label(title):
    label = " ".join(title.split())
    return re.sub(r"([\\[\]<>*_`])", r"\\\1", label)


def markdown_link(request, title, path):
    return f"- [{markdown_label(title)}]({absolute_url(request, path)})"


def markdown_path(path):
    # A legacy route such as /user/<username> can own the alternate URL.
    candidate = path + "index.md"
    return candidate if resolve(candidate).url_name == "flatpage-markdown" else None


def guide_link(request, page):
    return markdown_link(request, page.title, markdown_path(page.url) or page.url)


@require_safe
def llms_txt(request):
    """A short Markdown directory. Older releases remain linked from the changelog."""
    lines = [
        "# Gyrinx",
        "",
        f"> {HOME_DESCRIPTION}",
        "",
        "N23 covers Necromunda 2023. N26 covers Necromunda Skirmish. Check the edition in each guide’s URL.",
        "",
        "## Guides and information",
        "",
        markdown_link(request, HOME_TITLE, reverse("core:index")),
    ]
    lines.extend(guide_link(request, page) for page in listed_pages())
    lines.extend(
        [
            "",
            "## Recent changes",
            "",
            markdown_link(request, "Changelog", reverse("changelog")),
        ]
    )
    for entry in ChangelogEntry.live().only("title", "date")[:10]:
        link = markdown_link(
            request, entry.title, reverse("changelog-entry", args=[entry.pk])
        )
        lines.append(f"{link} ({entry.date.isoformat()})")
    return HttpResponse(
        "\n".join(lines) + "\n", content_type="text/plain; charset=utf-8"
    )


@require_safe
def flatpage_markdown(request, url):
    """Export only the public article, without account controls or site navigation."""
    path = f"/{url}/"
    if len(path) > 100 or not discoverable_path(path):
        raise Http404
    page = get_object_or_404(public_flatpages().select_related("options"), url=path)
    canonical = absolute_url(request, path)
    options = getattr(page, "options", None)
    introduction = options.introduction if options else ""
    soup = BeautifulSoup(
        f"{sanitise_flatpage_html(introduction)}\n{sanitise_flatpage_html(page.content)}",
        "html.parser",
    )
    for embed in soup.select("iframe"):
        embed.decompose()
    for link in soup.select("a[href], img[src]"):
        attr = "href" if link.name == "a" else "src"
        try:
            # Preserve URL delimiters and existing escapes, but escape Markdown parentheses.
            link[attr] = quote(
                urljoin(canonical, str(link[attr])), safe=":/?#[]@!$&'*+,;=%"
            )
        except ValueError:
            del link[attr]
    # Reserve the top-level heading for the page title.
    for heading in soup.find_all("h1"):
        heading.name = "h2"
    body = MarkdownConverter(heading_style="ATX", bullets="-").convert_soup(soup)
    lines = [f"# {markdown_label(page.title)}", f"[View on Gyrinx]({canonical})", body]
    links = [guide_link(request, child) for child in listed_pages(parent=path)]
    if links:
        lines.append("\n".join(links))
    directory = absolute_url(request, reverse("llms_txt"))
    return HttpResponse(
        "\n\n".join(lines).strip() + "\n",
        content_type="text/markdown; charset=utf-8",
        headers={
            "Link": f'<{canonical}>; rel="canonical", <{directory}>; rel="describedby"',
            "X-Robots-Tag": "noindex",
        },
    )
