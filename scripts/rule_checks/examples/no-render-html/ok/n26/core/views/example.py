"""Views still build HTML."""

from django.utils.html import format_html


def badge(name):
    return format_html("<span>{}</span>", name)
