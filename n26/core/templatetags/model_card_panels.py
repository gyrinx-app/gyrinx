"""Properties for a stored card's three tab panels."""

from django import template

from n26.core.templatetags.react import cotton_text

register = template.Library()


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
