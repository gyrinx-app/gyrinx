"""Display props for the authoring ingest pages.

The views keep upload, removal and permission checks. These builders turn the
held sheets and the upload form into JSON-safe island props.
"""

from django.contrib.humanize.templatetags.humanize import naturaltime
from django.middleware.csrf import get_token
from django.template.defaultfilters import pluralize
from django.urls import reverse

from n26.library.sheets import INGEST_SHEETS, SHEET_LABELS

#: What each sheet holds, by the planner's name for it — the sentence a
#: sheet's own upload page leads with.
SHEET_HOLDS = {name: holds for name, _label, holds in INGEST_SHEETS}


def sheets_standing(user):
    """List all sheet types and this author's uploaded files in planning order."""
    from n26.library.ingest import held_sheets

    held = held_sheets(user)
    return [
        {
            "sheet": name,
            "label": label,
            "holds": holds,
            "upload": held.get(name),
        }
        for name, label, holds in INGEST_SHEETS
    ]


def _upload_facts(upload):
    if upload is None:
        return None
    return {
        "filename": upload.filename,
        "lines": upload.lines,
        "uploaded": str(naturaltime(upload.modified)),
    }


def ingest_page_props(request):
    """Props for the ingest index: held sheets, preview and removal actions."""
    standing = sheets_standing(request.user)
    held_count = sum(1 for entry in standing if entry["upload"])
    return {
        "csrfToken": get_token(request),
        "action": reverse("authoring-ingest"),
        "indexUrl": reverse("authoring-index"),
        "previewUrl": reverse("authoring-ingest-preview"),
        "title": "Ingest",
        "lead": (
            "Import library content from CSV spreadsheets. Upload the sheets "
            "you need, review the changes, then import."
        ),
        "sheetsTitle": "Sheets",
        "sheetsDescription": (
            "Upload any sheets you need. A new upload replaces that sheet's "
            "previous file. Missing references are listed in the preview."
        ),
        "nextTitle": "What happens next",
        "nextDescription": "Preview the new content and updates before importing.",
        "emptyNext": "No sheets uploaded yet. Upload a CSV file to preview it.",
        "heldCount": held_count,
        "previewLabel": f"Preview {held_count} sheet{pluralize(held_count)}",
        "rows": [
            {
                "sheet": entry["sheet"],
                "label": entry["label"],
                "holds": entry["holds"],
                "uploadUrl": reverse("authoring-ingest-sheet", args=[entry["sheet"]]),
                "uploadLabel": "Replace" if entry["upload"] else "Upload",
                "upload": _upload_facts(entry["upload"]),
            }
            for entry in standing
        ],
    }


def ingest_sheet_page_props(request, sheet, form, upload):
    """Props for one sheet's upload page, including field errors after a refusal."""
    field = form["file"]
    label = SHEET_LABELS[sheet]
    held = _upload_facts(upload)
    if held is not None:
        held["linesLabel"] = f"{held['lines']} line{pluralize(held['lines'])}"
    return {
        "csrfToken": get_token(request),
        "action": reverse("authoring-ingest-sheet", args=[sheet]),
        "cancelUrl": reverse("authoring-ingest"),
        "indexUrl": reverse("authoring-index"),
        "ingestUrl": reverse("authoring-ingest"),
        "title": label,
        "lead": SHEET_HOLDS[sheet],
        "upload": held,
        "file": {
            "htmlName": field.html_name,
            "id": field.auto_id,
            "accept": str(field.field.widget.attrs.get("accept", "")),
            "label": f"{field.label} *" if field.field.required else str(field.label),
            "help": str(field.help_text),
            "errors": [str(error) for error in field.errors],
            "required": field.field.required,
        },
        "formErrors": [str(error) for error in form.non_field_errors()],
    }
