"""Template adapters for print documents built outside the view."""

from django import template

from n26.core.print_document import scenario_print_document

register = template.Library()


@register.simple_tag
def scenario_document(scenario, back_url):
    return scenario_print_document(scenario, back_url)
