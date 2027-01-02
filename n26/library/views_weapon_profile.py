"""Display props for the weapon-profile create and edit pages.

The pages keep their Cotton chrome. These helpers turn the bound Django
forms into JSON the React island can draw and post back unchanged.
"""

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

EXTRAS = ("qualifier", "library_author_help")
EXTRAS_LABEL = "Qualifier and author help — only if you need them"


def _kind(field):
    widget = field.field.widget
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


def _selected(field):
    value = field.value()
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return [str(value)]


def _text(value):
    if value is None:
        return ""
    return str(value)


def _options(field):
    kind = _kind(field)
    if kind not in ("select", "selectmultiple"):
        return []
    selected = set(_selected(field))
    options = []
    for value, label in field.field.choices:
        if hasattr(label, "__iter__") and not isinstance(label, str):
            for nested_value, nested_label in label:
                options.append(
                    {
                        "value": str(nested_value),
                        "label": str(nested_label),
                        "selected": str(nested_value) in selected,
                    }
                )
            continue
        options.append(
            {
                "value": str(value),
                "label": str(label),
                "selected": str(value) in selected,
            }
        )
    return options


def field_props(field):
    """One bound field as the island draws it."""
    kind = _kind(field)
    widget = field.field.widget
    value = field.value()
    checked = False
    text = ""
    selected = []
    if kind == "checkbox":
        checked = bool(value) and value != "False"
    elif kind in ("select", "selectmultiple"):
        selected = _selected(field)
        text = selected[0] if selected else ""
    else:
        text = _text(value)
    return {
        "name": field.html_name,
        "id": field.auto_id,
        "label": capfirst(field.label or field.name),
        "required": bool(field.field.required) and kind != "checkbox",
        "help": _text(field.help_text),
        "kind": kind,
        "value": text,
        "checked": checked,
        "selected": selected,
        "errors": [str(error) for error in field.errors],
        "options": _options(field),
        "placeholder": _text(widget.attrs.get("placeholder", "")),
        "maxLength": field.field.max_length
        if getattr(field.field, "max_length", None)
        else None,
        "min": field.field.min_value
        if getattr(field.field, "min_value", None) is not None
        else None,
        "max": field.field.max_value
        if getattr(field.field, "max_value", None) is not None
        else None,
    }


def form_props(form):
    """Visible fields, collapsed extras, hidden inputs and non-field errors."""
    extras = []
    fields = []
    extras_open = False
    for bound in form.visible_fields():
        props = field_props(bound)
        if bound.name in EXTRAS:
            extras.append(props)
            if bound.errors:
                extras_open = True
        else:
            fields.append(props)
    return {
        "hidden": [
            {"name": hidden.html_name, "value": _text(hidden.value())}
            for hidden in form.hidden_fields()
        ],
        "fields": fields,
        "extras": extras,
        "extrasOpen": extras_open,
        "extrasLabel": EXTRAS_LABEL,
        "errors": [str(error) for error in form.non_field_errors()],
        "multipart": form.is_multipart(),
    }


def statline_props(cells, title, verbose_name):
    if not cells:
        return None
    return {
        "title": str(title),
        "description": (
            f"An empty box is a characteristic this {verbose_name} does not "
            "have; a card prints it as a dash."
        ),
        "cells": [
            {
                "name": cell.name,
                "shortName": cell.short_name,
                "fullName": cell.full_name,
                "value": cell.value,
                "placeholder": cell.placeholder,
                "error": cell.error,
            }
            for cell in cells
        ],
    }


def missing_statline_message(weapon, verbose_name_plural):
    return (
        f"{weapon} has no statline shape set, so its {verbose_name_plural} "
        "carry no stats."
    )


def edit_page_props(request, profile, edit_form, statline_edit):
    verbose_name = str(profile._meta.verbose_name)
    verbose_name_plural = str(profile._meta.verbose_name_plural)
    cells = statline_edit.cells() if statline_edit else None
    weapon = profile.weapon
    return {
        "csrfToken": get_token(request),
        "mode": "edit",
        **form_props(edit_form),
        "sectionTitle": f"This {verbose_name}",
        "fieldsTitle": "",
        "staged": None,
        "stagedTitle": "",
        "statline": statline_props(cells, profile.statline_type, verbose_name)
        if cells
        else None,
        "statlineMissing": ""
        if cells
        else missing_statline_message(weapon, verbose_name_plural),
        "submitLabel": "Save changes",
        "cancelUrl": "",
        "backUrl": reverse("authoring-detail", args=["weapon", weapon.pk]),
        "backLabel": f"Back to {weapon}",
    }


def add_page_props(request, weapon, form, staged_form, statline_form):
    from n26.library.models import WeaponProfile

    verbose_name = str(WeaponProfile._meta.verbose_name)
    verbose_name_plural = str(WeaponProfile._meta.verbose_name_plural)
    cells = statline_form.cells() if statline_form else None
    staged = field_props(staged_form["staged"])
    return {
        "csrfToken": get_token(request),
        "mode": "add",
        **form_props(form),
        "sectionTitle": "",
        "fieldsTitle": "",
        "staged": staged,
        "stagedTitle": "Who can see it",
        "statline": statline_props(cells, weapon.statline_type, verbose_name)
        if cells
        else None,
        "statlineMissing": ""
        if cells
        else missing_statline_message(weapon, verbose_name_plural),
        "submitLabel": f"Add {verbose_name}",
        "cancelUrl": reverse("authoring-detail", args=["weapon", weapon.pk]),
        "backUrl": "",
        "backLabel": "",
    }
