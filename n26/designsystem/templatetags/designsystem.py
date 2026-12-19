from django import template
from django.utils.safestring import mark_safe
from pygments import highlight as pygments_highlight
from pygments.formatters.html import HtmlFormatter
from pygments.lexers import get_lexer_by_name

from n26.designsystem.pages import PAGES

register = template.Library()

# The Django lexer over HTML, so both the Cotton tags and any {% %} in a demo
# come out sensibly. Token colours are mapped onto theme tokens in app.css, which
# is why no Pygments stylesheet is pulled in here.
_LEXER = get_lexer_by_name("html+django", stripnl=False)
_FORMATTER = HtmlFormatter(nowrap=True)


@register.filter
def highlight(source):
    # nosec B703 B308 - pygments escapes its input; nothing user-supplied.
    return mark_safe(pygments_highlight(source, _LEXER, _FORMATTER))  # nosec B703 B308


@register.filter
def split(value, separator=","):
    return value.split(separator)


@register.filter
def get(mapping, key):
    """Dict lookup by a variable key, which the template language otherwise can't do."""
    return mapping.get(key)


@register.filter
def prop_row_class(prop):
    """Dim the internal lookup tables so the props people actually set stand out."""
    return "opacity-55" if prop.dynamic and prop.default.startswith("{") else ""


@register.simple_tag(takes_context=True)
def gallery_nav(context):
    """The sidebar's links and filter terms, as the gallery-nav island's props.

    The Cotton fallback draws from the same structure, so the links match
    before and after the island mounts.
    """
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
        # The only link that leaves the gallery, so it is never the current page.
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
