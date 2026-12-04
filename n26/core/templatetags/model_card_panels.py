"""Properties for a stored card's three tab panels."""

from bs4 import BeautifulSoup
from django import template
from django.middleware.csrf import get_token
from django.utils.safestring import mark_safe

from n26.core.model_card_display import model_card_body_props
from n26.core.templatetags.richtext import rich_text_nodes

register = template.Library()


@register.simple_tag(takes_context=True)
def model_card_panel_props(context, card, mode, notes_href, lore_href):
    return {
        "card": model_card_body_props(card, mode=mode),
        "notes": {
            "written": bool(card.notes),
            "content": rich_text_nodes(card.notes),
            "editHref": notes_href,
        },
        "lore": {
            "written": bool(card.lore),
            "content": rich_text_nodes(card.lore),
            "editHref": lore_href,
        },
        "csrfToken": get_token(context["request"]) if notes_href else "",
    }


@register.simple_tag
def model_card_fallback_labels(card):
    return (
        {"id": "card", "label": "Card"},
        {"id": "lore", "label": "Lore", "written": bool(card.lore)},
        {"id": "notes", "label": "Notes", "written": bool(card.notes)},
    )


@register.simple_block_tag
def static_card_body(content):
    """Keep the rendered card values and native controls while React loads."""
    # Cotton lists a call-site button type before its default. Browsers keep the first.
    html = BeautifulSoup(content, "html.parser", on_duplicate_attribute="ignore")
    for disclosure in html.select("template, [x-cloak][x-show]"):
        disclosure.decompose()
    for element in html.find_all(True):
        for name in tuple(element.attrs):
            if name.startswith(("x-", "hx-", ":", "@")):
                del element.attrs[name]
    # The block already passed through Django's template escaping.
    return mark_safe(html.decode_contents())  # nosec B703 B308
