"""Merge-page props for the authoring duplicate merge island.

The GET chooser and POST confirmation stay native forms. Django still
plans the merge, refuses a blocked plan, and runs the write.
"""

from django.middleware.csrf import get_token
from django.shortcuts import render
from django.template.defaultfilters import capfirst
from django.urls import reverse

TEMPLATE = "authoring/thing_merge.html"


def merge_response(request, *, head_title, page, kind):
    return render(
        request,
        TEMPLATE,
        {"page": page, "head_title": head_title, "kind": kind},
    )


def _said(words):
    return f"{capfirst(words)}."


def merge_page(
    request,
    *,
    kind,
    thing,
    label,
    verbose_name,
    back,
    others,
    into,
    survivor,
    plan,
    gangs,
    refusals,
    preview,
    submit_label,
):
    action = reverse("authoring-thing-merge", args=[kind, thing.pk])
    return {
        "title": f"Merge {label} into another {verbose_name}?",
        "lead": (
            f"Everything that names {label} — fighters' kit, list lines, "
            f"built-ins, modifiers — is pointed at the {verbose_name} you "
            f"choose, and {label} is deleted. Nobody's money moves. You "
            "cannot undo this."
        ),
        "action": action,
        "csrfToken": get_token(request),
        "into": into,
        "placeholder": f"Choose a {verbose_name}",
        "others": [
            {"pk": str(other["pk"]), "label": other["label"]} for other in others
        ],
        "chooseTitle": "Merge into",
        "chooseDescription": (
            f"The {verbose_name} that stays. Choose it, then read what "
            "merging would do before you confirm."
        ),
        "keepLabel": "Keep",
        "readPlanLabel": "Read the plan",
        "plan": bool(plan),
        "refusals": [_said(words) for words in refusals] if plan else [],
        "refusalTitle": "Something stands in the way" if plan else "",
        "refusalNote": "Nothing is merged while any of these stands." if plan else "",
        "previewTitle": "What merging does" if plan else "",
        "preview": [_said(line) for line in preview] if plan else [],
        "gangsTitle": "Gangs whose fighters have it" if plan else "",
        "gangsDescription": (
            f"Each is pointed at {survivor} on its own, and its books are "
            "checked before and after. Nothing is bought, sold or refunded."
            if plan and survivor is not None
            else ""
        ),
        "gangs": [
            {
                "name": gang["name"],
                "owner": gang["owner"],
                "assignments": str(gang["assignments"]),
                "archived": bool(gang.get("archived")),
            }
            for gang in gangs
        ]
        if plan
        else [],
        "submitLabel": submit_label,
        "cancelUrl": back,
        "cancelLabel": "Cancel",
        "breadcrumbs": [
            {"label": "Content management", "href": reverse("authoring-index")},
            {"label": label, "href": back},
            {"label": "Merge"},
        ],
    }
