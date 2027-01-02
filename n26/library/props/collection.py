"""JSON-safe display props for the collection authoring page."""

from html import unescape

from django.middleware.csrf import get_token
from django.template.defaultfilters import pluralize
from django.urls import reverse
from django.utils.html import strip_tags

from n26.library.form_props import form_props


def _plain(text):
    """Turn Cotton-escaped help into the plain string React will escape once."""
    return unescape(strip_tags(str(text)))


def _union_kind_value(form):
    """Match the browser: an empty kind select still shows its first choice."""
    for field in form["fields"]:
        if field["unionKind"] and not field["value"] and field.get("choices"):
            field["value"] = field["choices"][0]["value"]
    return form


def collection_page_props(request, context):
    """Project the collection page's forms, definition and preview."""
    collection = context["thing"]
    line_count = context["line_count"]
    return {
        "csrfToken": get_token(request),
        "action": reverse("authoring-detail", args=["collection", collection.pk]),
        "edit": {
            "title": "This collection",
            "act": "edit",
            "submitLabel": "Save changes",
            "form": form_props(context["edit_form"]),
            "deleteUrl": reverse(
                "authoring-thing-delete", args=["collection", collection.pk]
            ),
            "deleteLabel": "Delete this collection…",
        },
        "definition": {
            "title": "Definition",
            "sweeps": list(context["sweeps"]),
            "empty": "Nothing defined yet — no sweeps, no entries.",
            "entries": [
                {
                    "label": entry["label"],
                    "notes": list(entry["notes"]),
                    "itemRestriction": (
                        {
                            "words": entry["item_restriction"]["words"],
                            "url": entry["item_restriction"]["url"],
                            "said": (
                                "The item itself is usable by "
                                f"{entry['item_restriction']['words']} only, "
                                "on every list."
                            ),
                            "linkLabel": "Change this on the item's page",
                        }
                        if entry["item_restriction"]
                        else None
                    ),
                    "editUrl": entry["edit_url"],
                    "removeUrl": entry["remove_url"],
                }
                for entry in context["entries"]
            ],
        },
        "entry": {
            "title": "Add an entry",
            "description": context["entry_description"],
            "help": [_plain(paragraph) for paragraph in (context["entry_help"] or [])],
            "act": "entry",
            "submitLabel": "Add entry",
            "form": _union_kind_value(form_props(context["entry_form"])),
        },
        "schema": {
            "title": "Sections",
            "description": (
                "The collection's schema: the tiers placements point at, "
                "and where a pick-list's options live. Most collections "
                "need none."
            ),
            "empty": "No sections — the whole collection is one flat listing.",
            "defaultNote": "default — unplaced categories fall here",
            "rows": [
                {"name": section.name, "isDefault": bool(section.is_default)}
                for section in context["schema_sections"]
            ],
            "act": "section",
            "submitLabel": "Add section",
            "form": form_props(context["section_form"]),
        },
        "preview": {
            "title": f"Preview ({line_count} line{pluralize(line_count)})",
            "description": context["preview_description"],
            "priced": bool(context["priced"]),
            "empty": "Empty — nothing matches the definition yet.",
            "noSection": "(no section)",
            "sections": [
                {
                    "name": section["name"] or "",
                    "categories": [
                        {
                            "name": category["name"] or "",
                            "rows": [
                                {
                                    "name": row["name"],
                                    "credits": row["credits"],
                                    "tp": row["tp"],
                                    "nested": bool(row["nested"]),
                                    "notes": list(row["notes"]),
                                }
                                for row in category["rows"]
                            ],
                        }
                        for category in section["categories"]
                    ],
                }
                for section in context["sections"]
            ],
        },
    }
