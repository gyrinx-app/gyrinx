"""Display props for the authoring ingest pages.

The views keep upload, removal, planning, import and permission checks. These
builders turn the held sheets, the upload form and a prepared preview into
JSON-safe island props.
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


def ingest_preview_page_props(request, held, preview):
    """Props for the import preview: held sheets, plan summary and the import form."""
    missing = [label for name, label, _holds in INGEST_SHEETS if name not in held]
    create = preview["actions"].get("create", 0)
    update = preview["actions"].get("update", 0)
    unchanged = preview["actions"].get("unchanged", 0)
    return {
        "csrfToken": get_token(request),
        "action": reverse("authoring-ingest-preview"),
        "indexUrl": reverse("authoring-index"),
        "ingestUrl": reverse("authoring-ingest"),
        "title": "Import preview",
        "lead": (
            "Review the changes before importing. The preview uses your "
            "uploaded files and the current library content."
        ),
        "sheetsTitle": "Uploaded sheets",
        "held": [
            {
                "label": SHEET_LABELS[name],
                "filename": held[name].filename,
                "lines": held[name].lines,
            }
            for name, _label, _holds in INGEST_SHEETS
            if name in held
        ],
        "missingSaid": (
            (
                f"Not uploaded: {', '.join(missing)}. Referenced content from "
                "these sheets must already exist in the library."
            )
            if missing
            else ""
        ),
        "summaryTitle": "Import summary",
        "ok": preview["ok"],
        "statusLabel": (
            "No blocking problems"
            if preview["ok"]
            else f"Blocking: {preview['errors']}"
        ),
        "notesLabel": f"Notes: {preview['notes']}",
        "actionsSaid": (
            f"{create} to create, {update} to change, {unchanged} unchanged"
        ),
        "counts": [
            {"kind": kind, "count": count} for kind, count in preview["counts"].items()
        ],
        "reachSaid": preview["reach_said"],
        "staged": {
            "htmlName": "staged",
            "id": "id_staged",
            "label": "Stage new content",
            "description": (
                "Publish new content from the Staged content page when it is "
                "ready for players. Updates to existing content apply immediately."
            ),
            "checked": True,
        },
        "submitLabel": "Import",
        "cancelUrl": reverse("authoring-ingest"),
        "cancelLabel": "Back to the sheets",
        "blockedTitle": "Import blocked",
        "blockedText": "Fix the problems below, then upload the corrected sheet.",
        "diffsTitle": "Changes to existing content",
        "diffsDescription": (
            "Library content that this import will update, grouped by content "
            "type and changed fields."
        ),
        "mostlyChanged": preview["mostly_changed"],
        "mostlyChangedTitle": ("More than half of the matching records would change"),
        "mostlyChangedText": (
            "Check that you uploaded the correct files before importing."
        ),
        "diffs": [
            {
                "count": diff["count"],
                "shape": diff["shape"],
                "examples": [
                    {"name": example["name"], "said": example["said"]}
                    for example in diff["examples"]
                ],
                "moreSaid": (
                    f"…and {diff['count'] - len(diff['examples'])} more"
                    if diff["count"] > len(diff["examples"])
                    else ""
                ),
            }
            for diff in preview["diffs"]
        ],
        "problemsTitle": "Problems",
        "problemsDescription": (
            "Fix blocking problems before importing. Notes do not stop the import."
        ),
        "shapes": [
            {
                "severity": shape["severity"],
                "severityLabel": (
                    "blocking" if shape["severity"] == "error" else "note"
                ),
                "count": shape["count"],
                "shape": shape["shape"],
                "examples": [
                    {"where": example["where"], "message": example["message"]}
                    for example in shape["examples"]
                ],
            }
            for shape in preview["shapes"]
        ],
        "examplesTitle": "Examples",
        "examplesDescription": (
            "Sample spreadsheet lines and the resulting library content."
        ),
        "examples": [
            {
                "sourceSaid": (
                    f"{example['source']['sheet']}:{example['source']['line']}"
                ),
                "creates": [
                    {
                        "kind": created["kind"],
                        "name": created["name"] or "",
                        "action": created["action"],
                    }
                    for created in example["creates"]
                ],
            }
            for example in preview["examples"]
        ],
    }
