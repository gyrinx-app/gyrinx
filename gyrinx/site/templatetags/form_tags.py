import logging

from django import template
from django.conf import settings
from django.utils.html import format_html
from django.utils.safestring import SafeData, mark_safe

logger = logging.getLogger(__name__)

register = template.Library()


SUBMIT_INTENTS = {
    "save": "success",
    "create": "success",
    "confirm": "success",
    "apply": "success",
    "add": "success",
    "update": "success",
    "send": "success",
    "generate": "success",
    "restore": "success",
    "unarchive": "success",
    "resurrect": "success",
    "delete": "danger",
    "archive": "danger",
    "remove": "danger",
    "discard": "danger",
    "destroy": "danger",
    "reset": "danger",
    "clear": "danger",
    "revert": "danger",
    "kill": "danger",
    "sell": "danger",
    "deactivate": "danger",
    "next": "primary",
    "continue": "primary",
    "search": "primary",
    "filter": "primary",
    "select": "primary",
    "go": "primary",
    "capture": "warning",
    "warn": "warning",
    "secondary": "secondary",
}


def _loud(message):
    if getattr(settings, "COTTON_STRICT_COMPONENTS", settings.DEBUG):
        raise template.TemplateSyntaxError(message)
    logger.error("cotton form component: %s", message)


@register.simple_tag(name="require_bound_field")
def require_bound_field(field, component):
    if not hasattr(field, "label_tag"):
        _loud(
            f"<c-{component}> needs a BoundField. Got "
            f"{type(field).__name__!r}"
            + (" (empty — the prop was never passed)" if not field else "")
            + '. Use the colon form: :field="form.name". The quoted form '
            'field="{{ form.name }}" stringifies the widget, and the label, '
            "help text and ERRORS are then all silently dropped (#2001)."
        )
    return ""


@register.simple_tag(name="field_label")
def field_label(field, text="", css_class="", suffix="", tag="label", note=""):
    if not hasattr(field, "label_tag"):
        return ""
    contents = text or field.label
    if note:
        contents = format_html(
            '{} <span class="text-secondary">{}</span>', contents, note
        )
    render = field.legend_tag if tag == "legend" else field.label_tag
    return render(
        contents=contents or None,
        attrs={"class": css_class} if css_class else None,
        label_suffix=suffix,
    )


@register.simple_tag(name="submit_variant")
def submit_variant(intent):
    key = str(intent or "").strip().lower()
    if key in SUBMIT_INTENTS:
        return SUBMIT_INTENTS[key]
    _loud(
        f"submit intent {intent!r} is not in the design-system vocabulary. "
        f"Known intents: {', '.join(sorted(SUBMIT_INTENTS))}. Add the verb to "
        "SUBMIT_INTENTS in gyrinx/site/templatetags/form_tags.py with a "
        "deliberate colour — do not let it default."
    )
    return "secondary"


@register.filter(name="space_before")
def space_before(value):
    if value is None or value is False:
        return ""
    rendered = value if isinstance(value, str) else str(value)
    text = rendered.strip()
    if not text:
        return ""
    out = f" {text}"
    return mark_safe(out) if isinstance(rendered, SafeData) else out  # nosec
