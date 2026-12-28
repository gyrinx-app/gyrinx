"""Display helpers that build HTML."""

from django.utils.html import format_html
from django.utils.safestring import mark_safe


def badge(name):
    return format_html("<span>{}</span>", name)


def trusted(name):
    return mark_safe(f"<strong>{name}</strong>")


LABEL = "<em>Leader</em>"
