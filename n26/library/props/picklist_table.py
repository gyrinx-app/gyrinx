"""JSON-safe display props for the picklist roll-table authoring page."""

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.library.form_props import form_props


def _coverage_said(coverage, unclaimed_said, doubled_said, bandless_said):
    """The coverage alert as the Cotton include already words it."""
    if coverage["whole"]:
        return {
            "whole": True,
            "said": f"{coverage['covered']} of {coverage['total']} rolls covered.",
            "details": [],
        }
    said = f"{coverage['covered']} of {coverage['total']} rolls covered"
    if unclaimed_said:
        said += f" — {unclaimed_said} unclaimed"
    said += "."
    details = [
        f"{roll} is claimed by more than one result — {rows}."
        for roll, rows in doubled_said
    ]
    details.extend(
        f"{name} has no band, so no roll lands on it." for name in bandless_said
    )
    return {"whole": False, "said": said, "details": details}


def picklist_table_page_props(request, context):
    """Project the roll table, coverage alert and add-result form."""
    picklist = context["picklist"]
    coverage = context.get("coverage")
    pick = (
        "every row at or below it."
        if picklist.roll_selects == "threshold"
        else "the one row it lands in."
    )
    return {
        "csrfToken": get_token(request),
        "action": reverse("authoring-picklist-table", args=[picklist.pk]),
        "rollSaid": (
            f"Rolled on a {picklist.get_dice_display()} — a roll picks {pick}"
            if coverage
            else ""
        ),
        "coverage": (
            _coverage_said(
                {
                    "whole": coverage.whole,
                    "covered": coverage.covered,
                    "total": coverage.total,
                },
                context["unclaimed_said"],
                context["doubled_said"],
                context["bandless_said"],
            )
            if coverage
            else None
        ),
        "resultsTitle": "Results",
        "emptyResults": "Nothing on this list yet.",
        "members": [
            {
                "band": member.band,
                "label": member.label,
                "url": reverse(
                    "authoring-detail", args=["pickable", member.pickable.pk]
                ),
                "removeUrl": reverse(
                    "authoring-picklist-member-remove", args=[member.pk]
                ),
            }
            for member in context["members"]
        ],
        "addTitle": "Add a result",
        "submitLabel": "Add result",
        "form": form_props(context["form"]),
    }
