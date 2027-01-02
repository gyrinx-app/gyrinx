"""Display props for creating a modifier on its own authoring page."""

from django.forms.widgets import (
    CheckboxInput,
    NumberInput,
    Select,
    SelectMultiple,
    Textarea,
)
from django.middleware.csrf import get_token
from django.template.defaultfilters import capfirst
from django.urls import reverse

_SKIP_FIELDS = {"qualifier", "library_author_help"}


def page_props(
    request,
    *,
    carrier,
    carrier_kind,
    composer,
    composer_scope,
    composer_effect,
    composer_submit_label,
    composer_cancel_url,
    modifier_kind_picker,
    modifier_naming,
    add_condition_href,
):
    """Build the modifier-create island props from the view's composer state."""
    if carrier is not None:
        title = f"New modifier for {carrier}"
        breadcrumbs = [
            {"label": "Content management", "href": reverse("authoring-index")},
            {
                "label": str(carrier),
                "href": reverse(
                    "authoring-detail", kwargs={"kind": carrier_kind, "pk": carrier.pk}
                ),
            },
            {"label": "New modifier"},
        ]
        intro = ""
    else:
        title = "New modifier"
        breadcrumbs = [
            {"label": "Content management", "href": reverse("authoring-index")},
            {"label": "Modifiers", "href": reverse("authoring-modifiers")},
            {"label": "New"},
        ]
        intro = (
            "What this makes is reusable: it does nothing until you attach it "
            "to something. Until then it waits in the attach picker on every "
            "page that can take a modifier. To give just one thing this "
            "modifier, compose the modifier on that thing's own page instead."
        )

    compose = None
    if composer is not None:
        compose = {
            "scopeKind": composer_scope,
            "effectKind": composer_effect,
            "errors": [str(error) for error in composer.non_field_errors()],
            "whoTitle": "Who it reaches",
            "whatTitle": "What it does",
            "whoFields": form_fields(composer.who_form),
            "whatFields": form_fields(composer.what_form),
            "conditions": conditions_props(composer),
            "addConditionHref": add_condition_href,
            "addConditionLabel": "Add a condition",
            "removeConditionLabel": "Remove this condition",
            "name": None if modifier_naming else field_props(composer["name"]),
            "naming": modifier_naming,
            "submitLabel": composer_submit_label,
            "cancelUrl": composer_cancel_url,
        }

    return {
        "title": title,
        "lead": "Pick who it reaches and what it does; the fields for both follow.",
        "intro": intro,
        "breadcrumbs": breadcrumbs,
        "action": reverse("authoring-modifier-create"),
        "csrfToken": get_token(request),
        "carrier": (
            None if carrier is None else {"kind": carrier_kind, "pk": str(carrier.pk)}
        ),
        "kindPicker": modifier_kind_picker,
        "composer": compose,
    }


def conditions_props(composer):
    formset = composer.condition_formset
    if formset is None:
        return None
    return {
        "management": [
            {
                "htmlName": field.html_name,
                "value": "" if field.value() is None else str(field.value()),
            }
            for field in formset.management_form
        ],
        "chips": [
            {"index": index, "fields": form_fields(chip)}
            for index, chip in enumerate(formset)
        ],
    }


def form_fields(form):
    if form is None:
        return {"hidden": [], "fields": []}
    fields = [
        {
            "htmlName": hidden.html_name,
            "value": "" if hidden.value() is None else str(hidden.value()),
        }
        for hidden in form.hidden_fields()
    ]
    visible = [
        field_props(field)
        for field in form.visible_fields()
        if field.name not in _SKIP_FIELDS
    ]
    return {"hidden": fields, "fields": visible}


def field_props(field):
    widget = field.field.widget
    kind = _widget_kind(widget)
    value = field.value()
    if kind == "checkbox":
        rendered = bool(value)
    elif kind == "selectmultiple":
        rendered = [] if value in (None, "") else [str(item) for item in value]
    else:
        rendered = "" if value is None else str(value)
    attrs = {
        key: str(widget.attrs[key])
        for key in ("data-union-kind", "data-union-of", "data-union-member")
        if widget.attrs.get(key)
    }
    props = {
        "kind": kind,
        "htmlName": field.html_name,
        "id": field.auto_id,
        "label": capfirst(field.label or ""),
        "helpText": str(field.help_text or ""),
        "required": bool(field.field.required),
        "value": rendered,
        "errors": [str(error) for error in field.errors],
        "attrs": attrs,
        "placeholder": str(widget.attrs.get("placeholder", "")),
    }
    if kind in {"select", "selectmultiple"}:
        props["options"] = [
            {"value": str(option_value), "label": str(option_label)}
            for option_value, option_label in field.field.choices
        ]
    max_length = getattr(field.field, "max_length", None)
    if max_length:
        props["maxLength"] = max_length
    return props


def _widget_kind(widget):
    if isinstance(widget, SelectMultiple):
        return "selectmultiple"
    if isinstance(widget, Select):
        return "select"
    if isinstance(widget, CheckboxInput):
        return "checkbox"
    if isinstance(widget, Textarea):
        return "textarea"
    if isinstance(widget, NumberInput):
        return "number"
    return "text"
