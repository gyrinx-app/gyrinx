from django import template
from django.core.exceptions import ObjectDoesNotExist
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from gyrinx.badges import badge_by_slug

register = template.Library()


def _badge_svg(badge) -> str:
    return badge.inline_svg()


@register.simple_tag
def badge_for(profile_user):
    if profile_user is None:
        return None

    try:
        profile = profile_user.profile
    except AttributeError, ObjectDoesNotExist:
        return None
    if profile is None:
        return None

    return profile.display_badge


@register.simple_tag
def badge_image_url(badge):
    if badge is None:
        return ""
    return badge.image_url()


@register.simple_tag
def badge_svg(badge):
    if isinstance(badge, str):
        badge = badge_by_slug(badge)
    if badge is None:
        return ""

    return mark_safe(_badge_svg(badge))  # nosec B308 B703


@register.simple_tag
def badge_icon(badge, extra_classes=""):
    if isinstance(badge, str):
        badge = badge_by_slug(badge)
    if badge is None:
        return ""

    svg = _badge_svg(badge)
    if not svg:
        return ""

    classes = f"badge-icon {extra_classes}".strip()
    return format_html(
        '<span class="{}" role="img" aria-label="{}">{}</span>',
        classes,
        badge.title,
        mark_safe(svg),  # nosec B308 B703
    )


@register.simple_tag
def user_badge(profile_user, extra_classes=""):
    badge = badge_for(profile_user)
    if badge is None:
        return ""

    svg = _badge_svg(badge)
    if not svg:
        return ""

    classes = f"user-badge {extra_classes}".strip()
    return format_html(
        '<span class="{}" data-bs-toggle="tooltip" data-bs-title="{}" '
        'role="img" aria-label="{}">{}</span>',
        classes,
        badge.description,
        badge.description,
        mark_safe(svg),  # nosec B308 B703
    )
