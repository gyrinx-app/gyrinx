"""Adapters for choice-only detail-list consumers."""

from django import template

from n26.core.printing import detail_columns
from n26.core.rows import PartKind, choice_rows, part_text, row_text, visible_parts

register = template.Library()


@register.simple_tag
def composed_choices(choices):
    return choice_rows(choices or (), owner="detail-list")


@register.filter
def read_row(row):
    return row_text(row)


@register.simple_tag
def campaign_columns(campaign):
    return detail_columns(campaign)


@register.filter
def read_part(part):
    return part_text(part)


@register.simple_tag
def visible_row_parts(parts, mode="", *, card=False):
    displayed = visible_parts(parts, mode=mode)
    last = displayed[-1]
    ends_in_button = (
        card and mode != "readonly" and last.kind == PartKind.CHOICE and last.value.href
    )
    for index, part in enumerate(displayed):
        before_button = ends_in_button and index == len(displayed) - 2
        yield part, "" if before_button else ","
