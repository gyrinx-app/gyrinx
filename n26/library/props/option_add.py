"""JSON-safe display props for the add-to-option authoring page."""

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.library.form_props import form_props


def _form_with_displayed_selects(form):
    """Match Django's unbound select, which shows the first choice when empty."""
    props = form_props(form)
    for field in props["fields"]:
        if field["kind"] != "select" or field["value"]:
            continue
        choices = field.get("choices") or []
        if choices and choices[0]["value"]:
            field["value"] = choices[0]["value"]
    return props


def option_add_page_props(
    request, *, option, brings, reach_said, form, back, profiles_url
):
    """Project the add-to-option form and the sentences around it."""
    if brings:
        brings_said = "Already brings: " + ", ".join(brings) + "."
    else:
        brings_said = "Brings nothing yet."
    return {
        "csrfToken": get_token(request),
        "action": reverse("authoring-option-add", args=[option.pk]),
        "bringsSaid": brings_said,
        "reachSaid": reach_said or "",
        "form": _form_with_displayed_selects(form),
        "profilesUrl": profiles_url,
        "profilesLabel": "Add a weapon profile…",
        "submitLabel": "Add it",
        "cancelUrl": back,
    }
