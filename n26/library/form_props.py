"""Project Django authoring forms into JSON-safe React props.

Scenario authoring already sends ``{fields, errors}`` lists. Authoring forms
reuse that shape and add the extra widget kinds those pages need: selects,
switches, files, hidden inputs, union markers, and the collapsed qualifier
fields.
"""

from django.forms import widgets
from django.template.defaultfilters import capfirst

EXTRAS = ("qualifier", "library_author_help")


def widget_kind(field):
    """One word naming the control this bound field wants."""
    widget = field.field.widget
    if isinstance(widget, widgets.SelectMultiple):
        return "selectmultiple"
    if isinstance(widget, widgets.Select):
        return "select"
    if isinstance(widget, widgets.CheckboxInput):
        return "checkbox"
    if isinstance(widget, widgets.Textarea):
        return "textarea"
    if isinstance(widget, widgets.NumberInput):
        return "number"
    if isinstance(widget, (widgets.FileInput, widgets.ClearableFileInput)):
        return "file"
    if isinstance(widget, widgets.HiddenInput):
        return "hidden"
    return "text"


def _choice_list(field):
    choices = []
    for value, label in field.field.choices:
        # Django optgroups are ``(group, [(value, label), ...])``.
        if isinstance(label, (list, tuple)):
            for nested_value, nested_label in label:
                choices.append({"value": str(nested_value), "label": str(nested_label)})
        else:
            choices.append(
                {
                    "value": "" if value is None else str(value),
                    "label": str(label),
                }
            )
    return choices


def _selected_values(bound):
    value = bound.value()
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    return [str(value)]


def _scalar_value(bound):
    value = bound.value()
    if value is None:
        return ""
    return str(value)


def _checked(bound):
    value = bound.value()
    return value in (True, "True", "true", "on", "1", 1)


def field_props(bound):
    """Project one bound field, matching the scenario authoring field keys."""
    field = bound.field
    kind = widget_kind(bound)
    widget = field.widget
    attrs = widget.attrs
    label = capfirst(str(bound.label or ""))
    required = bool(field.required) and kind != "checkbox"
    props = {
        "name": bound.html_name,
        "id": bound.auto_id or "",
        "label": label,
        "help": str(field.help_text or ""),
        "required": required,
        "kind": kind,
        "errors": [str(error) for error in bound.errors],
        "min": getattr(field, "min_value", None),
        "max": getattr(field, "max_value", None),
        "maxLength": getattr(field, "max_length", None),
        "placeholder": str(attrs.get("placeholder", "")),
        "accept": str(attrs.get("accept", "")),
        "unionKind": str(attrs.get("data-union-kind", "")),
        "unionOf": str(attrs.get("data-union-of", "")),
        "unionMember": str(attrs.get("data-union-member", "")),
        "extras": bound.name in EXTRAS,
    }
    if kind == "checkbox":
        props["checked"] = _checked(bound)
        props["value"] = "on"
    elif kind == "selectmultiple":
        props["choices"] = _choice_list(bound)
        props["values"] = _selected_values(bound)
        props["value"] = ""
    elif kind == "select":
        props["choices"] = _choice_list(bound)
        props["value"] = _selected_values(bound)[0] if _selected_values(bound) else ""
    elif kind == "file":
        props["value"] = ""
    else:
        props["value"] = _scalar_value(bound)
    return props


def form_props(form):
    """Project a bound or unbound Django form for the authoring-form island.

    Hidden fields stay in ``hidden`` so a native POST still submits them.
    Qualifier and author-help fields stay in ``extras`` so the island can
    keep them behind the existing disclosure.
    """
    fields = []
    extras = []
    hidden = []
    for bound in form.hidden_fields():
        hidden.append({"name": bound.html_name, "value": _scalar_value(bound)})
    for bound in form.visible_fields():
        projected = field_props(bound)
        if projected["extras"]:
            extras.append(projected)
        else:
            fields.append(projected)
    extras_open = any(field["errors"] for field in extras)
    return {
        "fields": fields,
        "extras": extras,
        "extrasOpen": extras_open,
        "hidden": hidden,
        "errors": [str(error) for error in form.non_field_errors()],
        "multipart": form.is_multipart(),
    }


def section_props(form, *, title="", description="", boxed=False):
    """One boxed or plain group of fields from a single Django form."""
    return {
        "title": title,
        "description": description,
        "boxed": boxed,
        "form": form_props(form),
    }
