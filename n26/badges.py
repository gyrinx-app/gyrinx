"""Expose shared SVG trees and badge data to N26."""

from gyrinx.svg_tree import SVG_PROPS as SVG_PROPS
from gyrinx.svg_tree import SVG_TAGS as SVG_TAGS
from gyrinx.svg_tree import svg_tree as svg_tree


def shown_badge(user):
    """The badge ``user`` shows beside their name, or ``None``.

    Reads the profile and the user's badge grants, so prefetch those when
    asking for many users.
    """
    from gyrinx.site.templatetags.badge_tags import badge_for

    return badge_for(user)


def badge_mark(badge):
    """Return a badge's accessible label and SVG tree, or None if its artwork has no root
    SVG.
    """
    tree = svg_tree(badge.inline_svg())
    if tree is None:
        return None
    return {"label": badge.description, "svg": tree}
