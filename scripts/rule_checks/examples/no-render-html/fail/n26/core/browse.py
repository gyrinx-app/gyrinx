"""A collection row that builds HTML."""

from django.utils.html import format_html_join


def names(rows):
    return format_html_join("", "<li>{}</li>", ((row,) for row in rows))
