"""Display props for the staff authoring home and documentation pages.

The views stay responsible for staff access and rendering. This module
turns the same registries and Markdown files into JSON-safe island props.
"""

from pathlib import Path

from django.http import Http404
from django.template.defaultfilters import capfirst
from django.urls import reverse

from n26.library.templatetags.authoring_nav import kinds_switcher

#: Cotton authoring links use icons the React Icon set does not yet carry.
#: Keep the destination and use the nearest existing mark.
_REACT_ICONS = {
    "workflow": "layout-grid",
    "list-checks": "check-check",
    "sliders-horizontal": "cog",
    "blocks": "layout-grid",
    "store": "map-pin",
    "import": "arrow-down",
}


def index_props(request):
    """Quick links, content-type families and the kinds switcher."""
    from n26.core.navigation import authoring_links, switcher_props
    from n26.core.templatetags.richtext import rich_text_nodes
    from n26.library import alliance_views
    from n26.library.models.assignable import Family
    from n26.library.specs import specs
    from n26.library.staged import staged_count
    from n26.library.views import (
        LEAF_KINDS,
        NESTED_KINDS,
        RETIRED_KINDS,
        _listed_beneath,
        _model_for,
        _rows,
        hidden_kinds,
        kind_summary,
    )

    grouped = {family: [] for family in Family}
    hidden = hidden_kinds(request)
    for kind, verb_name in LEAF_KINDS.items():
        if kind in hidden:
            continue
        if kind in RETIRED_KINDS or kind in NESTED_KINDS:
            continue
        model = _model_for(specs()[verb_name])
        grouped[model.family].append(
            {
                "kind": kind,
                "label": capfirst(model._meta.verbose_name),
                "href": reverse("authoring-leaf", args=[kind]),
                "summary": rich_text_nodes(kind_summary(model)),
                "count": _rows(model, kind).count(),
                "rows": [
                    {
                        "label": row["label"],
                        "href": row["url"],
                        "notes": row["notes"],
                    }
                    for row in _listed_beneath(kind, model)
                ],
            }
        )
    families = [
        {
            "id": "types-" + family.value,
            "label": family.label,
            "kinds": sorted(kinds, key=lambda item: item["label"]),
        }
        for family, kinds in grouped.items()
        if kinds
    ]
    destinations = [
        {
            "key": link.key,
            "label": link.label,
            "href": link.href,
            "icon": _REACT_ICONS.get(link.icon, link.icon),
            "featured": link.key in {"pages", "changelog", "builder"},
        }
        for link in authoring_links(request.user)
        if link.key != "library"
    ]
    staged = staged_count(exclude=alliance_views.hidden_models(request))
    switcher = kinds_switcher({"request": request}, menu_label="Find a content type")
    return {
        "title": "Content management",
        "destinations": destinations,
        "stagedCount": staged,
        "families": families,
        "switcher": switcher_props(switcher, align="end", trigger_words="Find a type"),
    }


def docs_props():
    """The documentation index: each page's title, address and summary."""
    from n26.library.views import DOCS

    return {
        "title": "Documentation",
        "indexHref": reverse("authoring-index"),
        "pages": [
            {
                "slug": slug,
                "title": title,
                "description": description,
                "href": reverse("authoring-doc", args=[slug]),
            }
            for slug, (title, _, description) in DOCS.items()
        ],
    }


def doc_props(slug):
    """One documentation page: heading, contents and sanitised body."""
    from n26.core.templatetags.richtext import rich_text_nodes
    from n26.library.views import DOCS, _recipe_page

    if slug not in DOCS:
        raise Http404(f"No documentation page for {slug!r}")
    title, filename, _ = DOCS[slug]
    source = (Path(__file__).parent / filename).read_text(encoding="utf-8")
    rendered, contents = _recipe_page(source)
    return {
        "title": title,
        "indexHref": reverse("authoring-index"),
        "docsHref": reverse("authoring-docs"),
        "contents": contents,
        "document": rich_text_nodes(rendered),
    }
