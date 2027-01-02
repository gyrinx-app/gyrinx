"""Show public release notes shared by every edition.

The tag query filters case-insensitively. N26 dashboard links supply tag=N26;
untagged links show all live entries. Deduplicate entries because one entry
can have multiple case variants of a tag.
"""

from urllib.parse import urlencode

from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.formats import date_format

#: Tag supplied by N26 dashboard and home links.
CHANGELOG_TAG = "N26"

#: Queries exceeding the tag field limit must remain intact rather than match a truncated prefix.
TAG_NAME_MAX = 100


def changelog_href(tag=None, pk=None):
    """The shared changelog, optionally narrowed to one tag or one entry."""
    if pk is None:
        url = reverse("changelog")
    else:
        url = reverse("changelog-entry", args=[pk])
    if not tag:
        return url
    return f"{url}?{urlencode({'tag': tag})}"


def changelog_entries():
    """Live entries tagged for the n26 dashboard, newest first.

    Tag names are unique case-sensitively, so matching both ``N26`` and
    ``n26`` can join one entry twice when it carries both spellings.
    """
    return (
        _live_entries()
        .filter(tags__name__iexact=CHANGELOG_TAG)
        .distinct()
        .order_by("-date", "-created")
    )


def changelog(request):
    """List live changelog entries under the optional tag filter."""
    tag = _requested_tag(request)
    entries = list(_page_entries(tag))
    return render(
        request,
        "n26/changelog.html",
        {"changelog": _index_page(tag, entries)},
    )


def changelog_entry(request, pk):
    """One complete entry. The tag query only narrows the menu beside it."""
    tag = _requested_tag(request)
    entry = get_object_or_404(_live_entries().prefetch_related("tags"), pk=pk)
    return render(
        request,
        "n26/changelog.html",
        {"changelog": _entry_page(tag, entry), "entry": entry},
    )


def n26_changelog(request):
    """Permanently redirect to the shared changelog filtered by the N26 tag."""
    return redirect(changelog_href(CHANGELOG_TAG), permanent=True)


def n26_changelog_entry(request, pk):
    """Permanently redirect an N26-tagged entry; return 404 for other entries."""
    get_object_or_404(changelog_entries(), pk=pk)
    return redirect(changelog_href(CHANGELOG_TAG, pk), permanent=True)


def _live_entries():
    from gyrinx.site.models import ChangelogEntry

    return ChangelogEntry.live()


def _page_entries(tag):
    """Live entries for the shared page, newest first, tags already loaded."""
    return _matching_entries(tag).prefetch_related("tags")


def _menu_entries(tag):
    """The same entries, without their bodies, for the menu beside a page.

    ``created`` is in the ordering, so it has to be loaded with the row.
    Leaving it deferred makes Django fetch it again per entry.
    """
    return _matching_entries(tag).defer("body")


def _matching_entries(tag):
    entries = _live_entries()
    if tag:
        entries = entries.filter(tags__name__iexact=tag).distinct()
    return entries.order_by("-date", "-created")


def _requested_tag(request):
    """Read the requested tag, preferring a matching stored spelling.

    Preserve overlong queries intact. Truncation could accidentally select a real
    tag sharing that prefix.
    """
    raw = request.GET.get("tag", "").strip()
    if not raw:
        return None
    if len(raw) > TAG_NAME_MAX:
        return raw
    from gyrinx.site.models import ChangelogEntryTag

    stored = (
        ChangelogEntryTag.objects.filter(name__iexact=raw)
        .order_by("name")
        .values_list("name", flat=True)
        .first()
    )
    return stored or raw


def _filter_tags(active):
    """Build case-insensitive filter chips from tags used by live entries.

    Keep the alphabetically first stored spelling among case variants.
    """
    from gyrinx.site.models import ChangelogEntryTag

    tags = (
        ChangelogEntryTag.objects.filter(entries__archived=False)
        .only("name", "colour")
        .distinct()
    )
    chosen = {}
    for tag in sorted(tags, key=lambda item: (item.name.casefold(), item.name)):
        chosen.setdefault(tag.name.casefold(), tag)
    active_key = active.casefold() if active else None
    return [
        {
            "name": tag.name,
            "color": _color(tag.colour),
            "href": changelog_href(tag.name),
            "current": active_key is not None and tag.name.casefold() == active_key,
        }
        for tag in chosen.values()
    ]


def _filters(active):
    return [
        {
            "name": "All",
            "color": "ink",
            "href": changelog_href(),
            "current": active is None,
        },
        *_filter_tags(active),
    ]


def _color(colour):
    return "ink" if colour == "default" else colour


def _badges(entry):
    return [
        {
            "name": tag.name,
            "color": _color(tag.colour),
            "href": changelog_href(tag.name),
        }
        for tag in entry.tags.all()
    ]


def _rich(value, *, summary=False):
    from n26.core.templatetags.richtext import changelog_nodes

    return changelog_nodes(value, summary=summary)


def _summary(entry, tag):
    return {
        "id": str(entry.pk),
        "title": entry.title,
        "date": date_format(entry.date, "j M Y"),
        "href": changelog_href(tag, entry.pk),
        "tags": _badges(entry),
        "body": _rich(entry.body, summary=True),
    }


def _sidebar(entries, current=None, tag=None):
    """Links shared by the index and every entry page."""
    return [
        {
            "title": item.title,
            "flairs": item.flairs,
            "date": date_format(item.date, "j M Y"),
            "href": changelog_href(tag, item.pk),
            "current": current is not None and item.pk == current.pk,
        }
        for item in entries
    ]


def _index_page(tag, entries):
    return {
        "kind": "index",
        "title": "Changelog",
        "lead": _lead(tag),
        "leadDate": "",
        "breadcrumb": None,
        "filters": _filters(tag),
        "empty": "" if entries else _empty(tag),
        "entries": [_summary(entry, tag) for entry in entries],
        "body": [],
        "tags": [],
        "sidebar": _sidebar(entries, tag=tag),
    }


def _entry_page(tag, entry):
    return {
        "kind": "entry",
        "title": entry.title,
        "lead": date_format(entry.date, "j F Y"),
        "leadDate": date_format(entry.date, "Y-m-d"),
        "breadcrumb": [
            {"label": "Changelog", "href": changelog_href(tag)},
            {"label": entry.title},
        ],
        "filters": [],
        "empty": "",
        "entries": [],
        "body": _rich(entry.body),
        "tags": _badges(entry),
        "sidebar": _sidebar(_menu_entries(tag), current=entry, tag=tag),
    }


def _lead(tag):
    if not tag:
        return "Changes on Gyrinx."
    if len(tag) > TAG_NAME_MAX:
        return "No changes match that tag."
    return f"Changes tagged {tag}."


def _empty(tag):
    if not tag:
        return "Nothing yet."
    if len(tag) > TAG_NAME_MAX:
        return "Nothing matches that tag."
    return f"Nothing tagged {tag} yet."
