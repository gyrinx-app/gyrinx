"""JSON-safe display props for the slot-type authoring page."""

from html import unescape

from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.html import strip_tags

from n26.library.form_props import form_props


def _plain_paragraphs(paragraphs):
    return [unescape(strip_tags(str(paragraph))) for paragraph in paragraphs]


def _form_with_act(form, act):
    props = form_props(form)
    props["hidden"] = [*props["hidden"], {"name": "act", "value": act}]
    # Several part forms share field names such as ``name``. Distinct ids keep
    # each label tied to the control on its own form.
    for field in [*props["fields"], *props["extras"]]:
        field["id"] = f"id_{act}_{field['name']}"
    return props


def _row_detail(row):
    notes = row["notes"]
    help_text = row["help"]
    joined = " · ".join(notes)
    if notes and help_text:
        return f"{joined} · {help_text}"
    return joined or help_text


def slot_type_page_props(request, slot_type, edit_form, sections):
    """Project the slot-type page forms, listings and part rows."""
    return {
        "csrfToken": get_token(request),
        "action": reverse("authoring-detail", args=["slot-type", slot_type.pk]),
        "edit": {
            "title": "This slot type",
            "form": _form_with_act(edit_form, "edit"),
            "submitLabel": "Save changes",
            "deleteUrl": reverse(
                "authoring-thing-delete", args=["slot-type", slot_type.pk]
            ),
            "deleteLabel": "Delete this slot type…",
        },
        "sections": [
            {
                "title": section["title"],
                "description": section["description"],
                "nothingYet": section["nothing_yet"],
                "rows": [
                    {
                        "label": row["label"],
                        "qualifier": row["qualifier"],
                        "url": row["url"],
                        "staged": row["staged"],
                        "detail": _row_detail(row),
                    }
                    for row in section["rows"]
                ],
                "addTitle": (f"Add {section['part_article']} {section['part_name']}"),
                "partHelp": _plain_paragraphs(section["part_help"]),
                "form": _form_with_act(section["form"], section["act"]),
                "submitLabel": f"Add {section['part_name']}",
            }
            for section in sections
        ],
    }
