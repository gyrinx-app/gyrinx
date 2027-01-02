"""Sanitise stored editor HTML whenever it is displayed.

Keep the authored value in storage. Rendering with the current allowlist
protects existing content when sanitisation rules change.
"""

import re

import bleach
import tinycss2
from bleach.css_sanitizer import CSSSanitizer
from bs4 import BeautifulSoup, NavigableString
from django import template
from django.utils.safestring import mark_safe

register = template.Library()

# What the editor can produce, and nothing else. Notably absent: script, style,
# iframe, object, embed, form and the input family.
ALLOWED_TAGS = {
    # Text
    "p",
    "br",
    "span",
    "div",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "s",
    "strike",
    "sub",
    "sup",
    "mark",
    # Headings
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    # Lists
    "ul",
    "ol",
    "li",
    # Quotes and code
    "blockquote",
    "pre",
    "code",
    "kbd",
    "samp",
    "var",
    # Links and media
    "a",
    "img",
    # Tables
    "table",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "caption",
    "colgroup",
    "col",
    # Semantics
    "article",
    "section",
    "nav",
    "aside",
    "header",
    "footer",
    "address",
    "time",
    # Misc
    "hr",
    "abbr",
    "acronym",
    "cite",
    "q",
    "del",
    "ins",
}

# No on* handlers anywhere: an allowlist means onclick and friends are dropped
# without having to name them.
ALLOWED_ATTRIBUTES = {
    "a": ["href", "title", "target", "rel"],
    "img": ["src", "alt", "title", "width", "height", "class"],
    "table": ["class", "border", "cellpadding", "cellspacing"],
    "td": ["class", "colspan", "rowspan", "align", "valign"],
    "th": ["class", "colspan", "rowspan", "align", "valign"],
    "*": ["class", "id", "style"],
}

# style is allowed, so its contents need their own allowlist — otherwise it is a
# way back in, through url() and expression().
ALLOWED_STYLES = [
    "color",
    "background-color",
    "font-size",
    "font-weight",
    "font-style",
    "text-decoration",
    "text-align",
    "vertical-align",
    "margin",
    "margin-top",
    "margin-bottom",
    "margin-left",
    "margin-right",
    "padding",
    "padding-top",
    "padding-bottom",
    "padding-left",
    "padding-right",
    "border",
    "border-width",
    "border-color",
    "border-style",
    "width",
    "height",
    "max-width",
    "max-height",
    "min-width",
    "min-height",
    "display",
    "float",
    "clear",
    "position",
    "top",
    "left",
    "right",
    "bottom",
    "line-height",
    "white-space",
    "list-style-type",
]

# Keeps javascript: and data: out of href and src.
ALLOWED_PROTOCOLS = ["http", "https", "mailto", "tel"]

_CSS_SANITIZER = CSSSanitizer(allowed_css_properties=ALLOWED_STYLES)

# bleach with strip=True drops a disallowed *tag* but keeps the text inside it,
# so "<script>alert(1)</script>" comes out as the visible words "alert(1)".
# Inert, but it spills source into the page, so these two are removed whole first.
#
# This is tidying, not the security boundary — bleach below is, and it still runs
# on everything. A regex over HTML is only safe to lean on in that order.
_DROP_WITH_CONTENT = re.compile(
    r"<\s*(script|style)\b[^>]*>.*?<\s*/\s*\1\s*>", re.IGNORECASE | re.DOTALL
)


@register.filter
def safe_rich_text(value):
    """Sanitise editor HTML and return a safe string.

    Usage::

        {{ page.body|safe_rich_text }}

    Do not mark the raw value safe; this filter performs the required sanitisation.
    """
    return _sanitise(value, ALLOWED_TAGS)


@register.filter
def safe_changelog_text(value):
    """Allow native disclosures and block labels only in changelog articles."""
    return _sanitise(value, ALLOWED_TAGS | {"details", "summary", "small"})


def _sanitise(value, tags):
    if not value:
        return ""

    return mark_safe(  # nosec B703 B308 - bleach.clean is the sanitiser
        bleach.clean(
            _DROP_WITH_CONTENT.sub("", str(value)),
            tags=tags,
            attributes=ALLOWED_ATTRIBUTES,
            protocols=ALLOWED_PROTOCOLS,
            css_sanitizer=_CSS_SANITIZER,
            # Drop disallowed tags and their contents, rather than escaping them
            # into visible angle brackets.
            strip=True,
            strip_comments=True,
        )
    )


_REACT_ATTRIBUTES = {
    "class": "className",
    "colspan": "colSpan",
    "rowspan": "rowSpan",
    "cellpadding": "cellPadding",
    "cellspacing": "cellSpacing",
    "valign": "vAlign",
}


def _rich_text_style(value):
    result = {}
    for declaration in tinycss2.parse_declaration_list(
        value, skip_comments=True, skip_whitespace=True
    ):
        if (
            declaration.type == "declaration"
            and declaration.lower_name in ALLOWED_STYLES
        ):
            first, *rest = declaration.lower_name.split("-")
            result[first + "".join(word.capitalize() for word in rest)] = (
                tinycss2.serialize(declaration.value).strip()
            )
    return result


def _rich_text_node(node):
    if isinstance(node, NavigableString):
        return str(node)
    attributes = {
        _REACT_ATTRIBUTES.get(name, name): (
            " ".join(value) if isinstance(value, list) else value
        )
        for name, value in node.attrs.items()
        if name != "style"
    }
    if "style" in node.attrs:
        attributes["style"] = _rich_text_style(node["style"])
    return {
        "tag": node.name,
        "attributes": attributes,
        "children": [_rich_text_node(child) for child in node.children],
    }


def rich_text_nodes(value):
    """Project sanitised editor content as React elements and text."""
    html = str(safe_rich_text(value)).strip()
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    return [_rich_text_node(node) for node in soup.children]


def _changelog_soup(value, summary):
    """Keep the two-line index preview free of galleries and clipped controls."""
    soup = BeautifulSoup(str(safe_changelog_text(value)).strip(), "html.parser")
    if summary:
        for image in soup.find_all("img"):
            image.replace_with(str(image.get("alt", "")))
        for block in soup.select("aside.feature, aside.dice-roll, details"):
            heading = block.find(["header", "summary", "strong"])
            if heading:
                label = soup.new_tag("p")
                label.string = heading.get_text(" ", strip=True)
                block.replace_with(label)
    return soup


@register.filter
def changelog_summary(value):
    return str(_changelog_soup(value, summary=True))


def changelog_nodes(value, *, summary=False):
    soup = _changelog_soup(value, summary)
    return [_rich_text_node(node) for node in soup.children]


@register.simple_tag
def rich_text_widget(field, description):
    """Connect the editor to the help text rendered by the Cotton component."""
    if description and field.auto_id:
        return field.as_widget(attrs={"aria-describedby": f"{field.auto_id}_helptext"})
    return field.as_widget()


TACTICS_NOTES_TAGS = {"p", "br", "strong", "b", "em", "i", "u", "ul", "ol", "li"}

#: The most a card's notes may hold, in characters of HTML. Far more than
#: fits on a card, and small enough that no save can bloat a row.
TACTICS_NOTES_MAX_LENGTH = 5000


def clean_tactics_notes(value):
    """Keep only card-sized formatting on save and display."""
    if not value:
        return ""
    return bleach.clean(
        _DROP_WITH_CONTENT.sub("", str(value)),
        tags=TACTICS_NOTES_TAGS,
        attributes={},
        strip=True,
        strip_comments=True,
    ).strip()
