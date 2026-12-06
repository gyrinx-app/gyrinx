"""Build action-menu island props from server-authorised links.

The server selects destinations, ordering and separators. React renders
those props and handles keyboard interaction.
"""

from django import template

from n26.core.listing import DANGER, LINK, Action
from n26.core.templatetags.react import cotton_text

register = template.Library()

TRIGGERS = ("ellipsis", "inline-ellipsis", "chevron", "inline-chevron")
VARIANTS = ("default", "ghost")
ALIGNS = ("start", "end")


def _entry(item):
    if isinstance(item, Action):
        if item.kind != LINK:
            raise ValueError(f"An action menu draws links only, not {item.kind!r}")
        return {
            "label": cotton_text(item.label),
            "href": cotton_text(item.target),
            "tone": "danger" if item.tone == DANGER else "default",
            "separatorBefore": item.separator_before,
        }
    return {
        "label": cotton_text(item["label"]),
        "href": cotton_text(item.get("href", "")),
        "tone": "danger" if item.get("tone") == "danger" else "default",
        "separatorBefore": bool(item.get("separator_before")),
    }


def _choice(value, allowed, name):
    value = str(value)
    if value not in allowed:
        raise ValueError(
            f"An action menu's {name} must be one of {allowed}, not {value!r}"
        )
    return value


@register.filter
def is_inline_menu_trigger(trigger):
    return trigger in ("inline-ellipsis", "inline-chevron")


@register.simple_tag
def action_menu_props(
    items,
    label,
    trigger="ellipsis",
    variant="default",
    align="start",
    min_width="12rem",
    sheet_dialog=False,
):
    """Build island props from ordered Action links or link_actions entries.

    Omit items without URLs. Use ``label`` for trigger text because the fallback
    button already supplies aria-label.
    """
    props = {
        "label": cotton_text(label),
        "trigger": _choice(trigger, TRIGGERS, "trigger"),
        "variant": _choice(variant, VARIANTS, "variant"),
        "align": _choice(align, ALIGNS, "align"),
        "minWidth": str(min_width),
        "items": [entry for entry in map(_entry, items or ()) if entry["href"]],
    }
    if sheet_dialog:
        props["sheetDialog"] = True
    return props


@register.simple_tag
def owned_action_links(more, sell=None, add=None):
    """Order the equipment menu with additions first and dangerous links last."""
    items = []
    if add:
        items.append({"label": add.label, "href": add.target})
    if sell:
        items.append(
            {"label": sell.label, "href": sell.target, "separator_before": bool(add)}
        )
    ordinary = [action for action in more or () if action.tone != DANGER]
    dangerous = [action for action in more or () if action.tone == DANGER]
    for action in ordinary:
        items.append(
            {
                "label": action.label,
                "href": action.target,
                "separator_before": bool(add) and len(items) == 1,
            }
        )
    for action in dangerous:
        items.append(
            {
                "label": action.label,
                "href": action.target,
                "tone": "danger",
                "separator_before": bool(items) or len(dangerous) > 1,
            }
        )
    return items


@register.simple_tag
def link_actions(*pairs, danger_label="", danger_href="", danger_separator=False):
    """``{% link_actions "View gang" href "Edit gang settings" edit_href as menu_ %}``

    Label and address pairs, in the order they are drawn. An empty address
    drops its link later, in :func:`action_menu_props`. The danger link, when
    it has an address, goes last, with a separator above it only when
    ``danger_separator`` is set.
    """
    if len(pairs) % 2:
        raise template.TemplateSyntaxError("link_actions takes label and href pairs")
    entries = [
        {"label": label, "href": href, "tone": "default", "separator_before": False}
        for label, href in zip(pairs[::2], pairs[1::2], strict=True)
    ]
    if danger_label and danger_href:
        entries.append(
            {
                "label": danger_label,
                "href": danger_href,
                "tone": "danger",
                "separator_before": bool(danger_separator),
            }
        )
    return entries
