"""Display helpers that build HTML."""

from django.utils.html import format_html
from django.utils.safestring import mark_safe


def badge(name):
    return format_html("<span>{}</span>", name)


def trusted(name):
    return mark_safe(f"<strong>{name}</strong>")  # nosec B308 B703 - fail fixture for no-render-html


LABEL = "<em>Leader</em>"
