from django import template
from django.utils.safestring import mark_safe
from pygments import highlight as pygments_highlight
from pygments.formatters.html import HtmlFormatter
from pygments.lexers import get_lexer_by_name

from n26.designsystem.pages import PAGES

register = template.Library()

_LEXER = get_lexer_by_name("html+django", stripnl=False)
_FORMATTER = HtmlFormatter(nowrap=True)


@register.filter
def highlight(source):
    return mark_safe(pygments_highlight(source, _LEXER, _FORMATTER))  # nosec B703 B308


@register.filter
def split(value, separator=","):
    return value.split(separator)


@register.filter
def get(mapping, key):
    return mapping.get(key)


@register.filter
def prop_row_class(prop):
    return "opacity-55" if prop.dynamic and prop.default.startswith("{") else ""


@register.simple_tag(takes_context=True)
def gallery_nav(context):
    from django.urls import reverse

    from n26.designsystem import catalog

    match = getattr(context.get("request"), "resolver_match", None)
    here = match.url_name if match else None
    component = context.get("component")
    index = reverse("designsystem:index")
    return {
        "pages": [
            {
                "label": page.label,
                "href": reverse(f"designsystem:{name}"),
                "current": here == name,
            }
            for name, page in PAGES.items()
        ],
        "shell": {"label": "App shell", "href": reverse("designsystem:shell_home")},
        "levels": [
            {
                "name": level.name,
                "href": f"{index}#{level.anchor}",
                "count": level.count,
                "current": component is not None and component.family.level == level,
                "families": [
                    {
                        "name": family.name,
                        "scope": family.scope,
                        "href": f"{index}#{family.anchor}",
                        "components": [
                            {
                                "slug": c.slug,
                                "href": reverse(
                                    "designsystem:component", args=[c.slug]
                                ),
                                "current": component is not None
                                and component.slug == c.slug,
                                "usesReact": c.uses_react,
                                "parts": len(c.parts),
                                "term": c.search_term,
                            }
                            for c in family.components
                        ],
                    }
                    for family in level.families
                ],
            }
            for level in catalog.LEVELS
        ],
    }
