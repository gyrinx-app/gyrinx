from django import template
from django.utils.safestring import mark_safe
from pygments import highlight as pygments_highlight
from pygments.formatters.html import HtmlFormatter
from pygments.lexers import get_lexer_by_name

from n26.designsystem.pages import PAGES

register = template.Library()

_LEXER = get_lexer_by_name("html+django", stripnl=False)
_TSX_LEXER = get_lexer_by_name("tsx", stripnl=False)
_FORMATTER = HtmlFormatter(nowrap=True)


@register.filter
def highlight(source, language="django"):
    lexer = _TSX_LEXER if language == "tsx" else _LEXER
    return mark_safe(pygments_highlight(source, lexer, _FORMATTER))  # nosec B703 B308


@register.filter
def split(value, separator=","):
    return value.split(separator)


@register.simple_tag
def render_in_react(demo, cotton_demo):
    """Choose React when a matching example exists unless the reader chose Cotton."""
    return bool(demo.react_example) and demo.slug != cotton_demo


@register.simple_tag
def source_controls(component, demo, cotton_demo, source):
    """The same links work before the React controls mount and after a load failure."""
    opened = source == demo.slug
    props = {"panelId": f"{demo.dom_id}-source", "title": demo.title}
    tools = {
        "props": props,
        "open": opened,
        "toggle_href": demo.detail_url(
            component.slug, cotton_demo=cotton_demo, code=not opened
        ),
    }
    if demo.react_example and demo.template_name:
        switch_to_cotton = demo.slug != cotton_demo
        target = demo.slug if switch_to_cotton else None
        alternate = {
            "label": "Cotton" if switch_to_cotton else "React",
            "href": demo.detail_url(component.slug, cotton_demo=target),
            "sourceHref": demo.detail_url(
                component.slug, cotton_demo=target, code=True
            ),
        }
        props["alternate"] = alternate
        tools["alternate_href"] = alternate["sourceHref" if opened else "href"]
    return tools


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
    # Open the parent level when comparing one component. Only the gallery
    # link represents the current page, the component link opens its docs.
    selected = context.get("selected") if here == "gallery" else component
    index = reverse("designsystem:index")
    react_ui = reverse("designsystem:react_ui")
    return {
        "standalone": [
            {"label": name, "href": f"{react_ui}#{name}"}
            for name in catalog.standalone_react_names()
        ],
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
                "current": selected is not None and selected.family.level == level,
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
                                "reactLabel": c.react_label,
                                "reactNames": c.react_names,
                                "parts": len(c.parts),
                                "term": c.search_term,
                                "examples": [
                                    {
                                        "title": demo.title,
                                        "href": demo.detail_url(c.slug, code=True),
                                        "react": bool(demo.react_example),
                                    }
                                    for demo in c.demos
                                ],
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
