"""Build the campaign log island from the context the log view already prepared."""

from django import template

from n26.core.campaign_records import log_page

register = template.Library()


@register.simple_tag(takes_context=True)
def campaign_log_page(context):
    return log_page(
        campaign=context["campaign"],
        may_record=context["may_record"],
        days=context["days"],
        filters=context["filters"],
        narrowed=context["narrowed"],
        matched=context["matched"],
        total=context["total"],
        pages=context["pages"],
    )
