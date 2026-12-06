"""Properties for a stored card's three tab panels."""

from django import template
from django.middleware.csrf import get_token

from n26.core.model_card_display import model_card_body_props
from n26.core.templatetags.react import cotton_text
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


@register.simple_tag
def model_picture_props(card):
    return {"kind": "picture", "href": card.image_url}


@register.simple_tag
def model_status_props(card, href, sheet_dialog):
    return {
        "kind": "status",
        "href": cotton_text(href),
        "label": card.status_label,
        "colour": card.status_colour,
        "sheetDialog": bool(sheet_dialog),
    }
