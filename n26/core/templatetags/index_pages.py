"""Campaigns-index island props from the list view's existing context."""

from django import template

from n26.core.listing_display import campaign_index as campaign_index_props

register = template.Library()


@register.simple_tag
def campaign_index(campaigns, query, total, pages):
    return campaign_index_props(campaigns, query, total, pages)
