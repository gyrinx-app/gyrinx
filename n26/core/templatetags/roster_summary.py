"""React roster breakdown props for Cotton callers."""

from django import template

from n26.core.render import roster_summary_data

register = template.Library()


@register.simple_tag
def roster_summary_props(summary):
    return {"roster": roster_summary_data(summary)}
