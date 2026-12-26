"""Flat page document codec. Protected source belongs exclusively to the server."""

import hashlib
import json
import re
from html import escape
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from gyrinx.colours import GANG_COLOURS
from gyrinx.pages.compatibility import Element, _Importer
from gyrinx.pages.presentation import sanitised_soup

_MARKS = dict(
    bold="strong",
    italic="em",
    underline="u",
    code="code",
    highlight="mark",
    strikethrough="s",
    subscript="sub",
    superscript="sup",
)
_TAGS = {v: k for k, v in _MARKS.items()} | {
    "b": "bold",
    "i": "italic",
    "strike": "strikethrough",
}
_HEADINGS = {f"h{i}" for i in range(1, 7)}
_PROSE = {"p", "blockquote", *_HEADINGS}
_ICONS = {
    "Info",
    "Lightbulb",
    "Alert",
    "Book",
    "Questions",
    "Links",
    "Download",
    "Mail",
    "Dice",
    "Expand",
}
_FEATURES = {
    "note": set(),
    "expand": {"detail"},
    "example": {"detail"},
    "links": {"items"},
    "carousel": {"items"},
    "email": {"recipient", "action"},
    "download": {"href", "action"},
}
_COMMON = {"label", "eyebrow", "colour", "icon", "stripe", "glow"}
_LEAF = [{"text": ""}]


def _check(ok, message="Check the block format."):
    if not ok:
        raise ValidationError(message)


def _string(value, limit=100_000, *, required=False):
    _check(isinstance(value, str) and len(value) <= limit and "\x00" not in value)
    if required:
        _check(value.strip(), "Fill in the required block fields.")
    return value


def _text(value, limit=100_000, *, required=False):
    return escape(_string(value, limit, required=required), quote=False)


def _url(value, *, contact=False):
    url = _string(value, 4096, required=True)
    message = "Use a valid web address or local link."
    _check(not re.search(r"[\s\x00-\x1f\\]", url) and not url.startswith("//"), message)
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        raise ValidationError(message) from exc
    if parsed.scheme in {"http", "https"}:
        _check(parsed.hostname and not parsed.username and not parsed.password, message)
    elif parsed.scheme:
        _check(contact and parsed.scheme in {"mailto", "tel"} and parsed.path, message)
    else:
        _check(":" not in url.split("/")[0], message)
    return escape(url)


def _attrs(node, allowed):
    _check(
        isinstance(node, dict)
        and not (node.keys() - allowed - {"id", "children", "type"})
    )
    if "id" in node:
        _string(node["id"], 128, required=True)
    _check(isinstance(node.get("type"), str))
    _check(isinstance(node.get("children"), list) and node["children"])


def _inline(children, *, links=True):
    output = []
    for leaf in children:
        _check(isinstance(leaf, dict))
        if links and leaf.get("type") == "a":
            _attrs(leaf, {"href", "target", "title", "rel"})
            attrs = ' href="' + _url(leaf.get("href"), contact=True) + '"'
            if "title" in leaf:
                attrs += ' title="' + escape(_string(leaf["title"], 1024)) + '"'
            if "target" in leaf:
                _check(leaf["target"] in ("_blank", "_self"))
                attrs += f' target="{leaf["target"]}"'
            if "rel" in leaf:
                rel = _string(leaf["rel"], 128)
                _check(
                    set(rel.split())
                    <= {
                        "nofollow",
                        "noopener",
                        "noreferrer",
                        "external",
                        "ugc",
                        "sponsored",
                    }
                )
                attrs += f' rel="{escape(rel)}"'
            output.append(f"<a{attrs}>{_inline(leaf['children'], links=False)}</a>")
            continue
        _check(not (leaf.keys() - _MARKS.keys() - {"text"}))
        body = _text(leaf.get("text")).replace("\n", "<br>")
        for key, tag in _MARKS.items():
            _check(isinstance(leaf.get(key, False), bool))
            if leaf.get(key):
                body = f"<{tag}>{body}</{tag}>"
        output.append(body)
    return "".join(output)


def _prose_attrs(node):
    attrs = ""
    if "dir" in node:
        _check(node["dir"] in ("ltr", "rtl", "auto"))
        attrs += f' dir="{node["dir"]}"'
    if "dataHeading" in node:
        attrs += ' data-heading="' + escape(_string(node["dataHeading"], 1024)) + '"'
    return attrs


def _image(node):
    _attrs(
        node,
        {
            "src",
            "alt",
            "title",
            "className",
            "width",
            "height",
            "wrapped",
            "imageMarks",
            "dir",
            "dataHeading",
            "heading",
            "caption",
            "captionBreak",
        },
    )
    attrs = ' src="' + _url(node.get("src")) + '"'
    for key in ("alt", "title"):
        if key in node:
            attrs += f' {key}="{escape(_string(node[key], 2048))}"'
    for key in ("width", "height"):
        if key in node:
            # TinyMCE writes height="" alongside percentage widths.
            _check(
                node[key] == ""
                or re.fullmatch("[1-9][0-9]{0,4}|(?:[1-9][0-9]?|100)%", str(node[key]))
            )
            attrs += f' {key}="{node[key]}"'
    if "className" in node:
        _check(node["className"] in ("", "link-preview", "no-preview"))
        if node["className"]:
            attrs += f' class="{node["className"]}"'
    _check(isinstance(node.get("wrapped", False), bool))
    marks = node.get("imageMarks", [])
    _check(isinstance(marks, list) and len(marks) <= 16)
    image = f"<img{attrs}>"
    for tag in reversed(marks):
        _check(isinstance(tag, str) and tag in _TAGS)
        image = f"<{tag}>{image}</{tag}>"
    wrapper = node.get("heading")
    if "heading" in node:
        _check(
            isinstance(wrapper, str)
            and wrapper in _HEADINGS
            and not node.get("wrapped")
        )
        _check(isinstance(node.get("captionBreak", False), bool))
        caption = _text(node.get("caption", ""), 2048)
        if caption and node.get("captionBreak"):
            image += "<br>"
        image += caption
    else:
        _check("caption" not in node and "captionBreak" not in node)
        if node.get("wrapped"):
            wrapper = "p"
    metadata = _prose_attrs(node)
    _check(wrapper or not metadata)
    return f"<{wrapper}{metadata}>{image}</{wrapper}>" if wrapper else image


def _feature(node, kind):
    _attrs(node, _FEATURES[kind] | _COMMON)
    label = _text(node.get("label"), 256, required=True)
    eyebrow = _text(node.get("eyebrow", ""), 256)
    if eyebrow:
        eyebrow = f"<small>{eyebrow}</small> "
    icon = node.get("icon", "Info")
    colour = node.get("colour", "ink")
    _check(isinstance(icon, str) and icon in _ICONS and colour in GANG_COLOURS)
    _check(all(isinstance(node.get(k, False), bool) for k in ("stripe", "glow")))
    classes = f"feature hue-{colour} icon-{icon}"
    if node.get("stripe"):
        classes += " striped"
    if node.get("glow"):
        classes += " glow"
    body = _inline(node["children"])
    extra = ""
    if kind in {"expand", "example"}:
        summary = "More information" if kind == "expand" else "Show worked example"
        detail = _text(node.get("detail"), required=True).replace("\n", "<br>")
        extra = f"<details><summary>{summary}</summary><p>{detail}</p></details>"
    elif kind in {"links", "carousel"}:
        items = node.get("items")
        _check(isinstance(items, list) and 1 <= len(items) <= 100)
        rows = []
        for item in items:
            _check(isinstance(item, list) and len(item) == 2)
            title = _text(item[0], 1024, required=True)
            if kind == "links":
                rows.append(f'<li><a href="{_url(item[1])}">{title}</a></li>')
            else:
                answer = _text(item[1], required=True).replace("\n", "<br>")
                rows.append(f"<li><strong>{title}</strong><p>{answer}</p></li>")
        content = "".join(rows)
        extra = (
            f"<ul>{content}</ul>"
            if kind == "links"
            else f'<ol class="slides">{content}</ol>'
        )
    elif kind in {"email", "download"}:
        if kind == "email":
            recipient = _string(node.get("recipient"), 254)
            validate_email(recipient)
            href = _url("mailto:" + recipient, contact=True)
        else:
            href = _url(node.get("href"))
        action = _text(node.get("action"), 256, required=True)
        extra = f'<a class="action" href="{href}">{action}</a>'
    return f'<aside class="{classes}"><header>{eyebrow}<strong>{label}</strong></header><p>{body}</p>{extra}</aside>'


def _list(node, depth=0):
    _attrs(node, set())
    _check(depth < 12)
    rows = []
    for li in node["children"]:
        _attrs(li, set())
        _check(li["type"] == "li")
        parts = []
        for part in li["children"]:
            _check(isinstance(part, dict))
            if part.get("type") in ("ul", "ol"):
                parts.append(_list(part, depth + 1))
            else:
                parts.append(_inline([part]))
        rows.append("<li>" + "".join(parts) + "</li>")
    tag = node["type"]
    return f"<{tag}>" + "".join(rows) + f"</{tag}>"


def _write(node, remaining):
    kind = node.get("type")
    _check(isinstance(kind, str))
    if kind in _FEATURES:
        return _feature(node, kind)
    if kind in {"dice", "faq"}:
        _attrs(node, {"label"})
        title = _text(node.get("label"), 256, required=True)
        body = _inline(node["children"])
        if kind == "faq":
            return f"<details><summary>{title}</summary><p>{body}</p></details>"
        return f'<aside class="dice-roll"><strong>{title}</strong><p>{body}</p></aside>'
    if kind in {"img", "hr", "protected"}:
        _check(node.get("children") == _LEAF)
        if kind == "img":
            return _image(node)
        if kind == "protected":
            _attrs(node, {"ref", "reason"})
            ref = _string(node.get("ref"), 128)
            _string(node.get("reason", ""), 256)
            _check(
                ref in remaining,
                "This page contains an unknown or repeated protected section.",
            )
            return remaining.pop(ref)
        _attrs(node, set())
        return "<hr>"
    if kind in {"ol", "ul"}:
        return _list(node)
    _check(kind in _PROSE)
    _attrs(node, {"dir", "dataHeading"})
    attrs = _prose_attrs(node)
    return f"<{kind}{attrs}>" + _inline(node["children"]) + f"</{kind}>"


def render_body(blocks: list[dict], protected: dict[str, str], *, previous=None) -> str:
    """Validate the submitted document. Only the trusted revision supplies protected HTML."""
    _check(isinstance(blocks, list) and 1 <= len(blocks) <= 5000)
    try:
        _check(
            len(json.dumps(blocks, ensure_ascii=False, allow_nan=False).encode())
            <= 2_000_000,
            "The document is too large.",
        )
    except (ValueError, RecursionError, TypeError) as exc:
        raise ValidationError("Check the document format.") from exc
    remaining = protected.copy()
    ids = set()
    html = []
    for node in blocks:
        _check(isinstance(node, dict))
        key = _string(node.get("id"), 128, required=True)
        _check(key not in ids, "Each block needs a unique ID.")
        ids.add(key)
        html.append(_write(node, remaining))
    _check(not remaining, "Keep every protected section on this page.")
    if previous and previous.content.strip():
        # Source offsets belong to the server's current revision. Never trust
        # client-supplied HTML, offsets or a block ID on its own.
        parser = _Source(previous.content)
        parser.candidate()
        if len(parser.units) != len(previous.blocks):
            raise ValidationError("This page needs a formatting review.")
        original = {
            block["id"]: (block, raw)
            for block, (_, raw, _) in zip(previous.blocks, parser.units, strict=True)
        }
        for index, block in enumerate(blocks):
            prior, raw = original.get(block["id"], (None, None))
            if block == prior:
                html[index] = raw
    return "\n".join(html)


class _Source(_Importer):
    """Reuse the audit's balance checks while retaining exact protected slices."""

    def __init__(self, source):
        super().__init__(source)
        self.units = []

    def handle_starttag(self, tag, attrs):
        # Retain TinyMCE heading metadata, even though the reader removes it.
        super().handle_starttag(tag, attrs)
        if (
            len(self.stack) == 1
            and tag in _PROSE
            and attrs
            and all(k in {"dir", "data-heading"} for k, _ in attrs)
        ):
            self.reasons.discard("other-attribute")

    def _close(self, end):
        if len(self.stack) == 1:
            self.units.append(
                (self.stack[-1], self.source[self.start : end], self.reasons.copy())
            )
        super()._close(end)

    def handle_data(self, data):
        if not self.stack and data.strip():
            raise ValueError
        super().handle_data(data)


def _leaves(children, marks=None):
    marks = marks or {}
    result = []
    for part in children:
        if isinstance(part, str):
            result.append({"text": re.sub(r"[\r\n]+", " ", part), **marks})
        elif part.tag in _TAGS:
            result.extend(_leaves(part.children, marks | {_TAGS[part.tag]: True}))
        elif part.tag == "br":
            result.append({"text": "\n", **marks})
        elif part.tag == "a" and part.attrs.keys() <= {
            "href",
            "title",
            "target",
            "rel",
        }:
            result.append(
                {"type": "a", **part.attrs, "children": _leaves(part.children, marks)}
            )
        elif part.tag in {"ol", "ul"}:
            result.append(_convert(part))
        else:
            raise ValueError
    return result or [{"text": ""}]


def _standalone_image(root: Element):
    """Recognise a single marked image and the legacy heading/caption layout."""
    image = root
    options = {}
    if root.tag == "p" or root.tag in _HEADINGS:
        if not root.children:
            return None
        image, *tail = root.children
        if not isinstance(image, Element):
            return None
        if root.tag == "p":
            if tail:
                return None
            options["wrapped"] = True
        else:
            options["heading"] = root.tag
            if (
                tail
                and isinstance(tail[0], Element)
                and tail[0].tag == "br"
                and not tail[0].attrs
            ):
                options["captionBreak"] = True
                tail = tail[1:]
            if tail:
                if len(tail) != 1 or not isinstance(tail[0], str):
                    return None
                options["caption"] = tail[0]
        if "dir" in root.attrs:
            options["dir"] = root.attrs["dir"]
        if "data-heading" in root.attrs:
            options["dataHeading"] = root.attrs["data-heading"]
    marks = []
    while image.tag in _TAGS:
        if (
            image.attrs
            or len(image.children) != 1
            or not isinstance(image.children[0], Element)
        ):
            return None
        marks.append(image.tag)
        image = image.children[0]
    if image.tag != "img":
        return None
    if marks:
        options["imageMarks"] = marks
    return _convert(image) | options


def _convert(root: Element):
    tag = root.tag
    if tag == "p" or tag in _HEADINGS or tag in _TAGS:
        image = _standalone_image(root)
        if image:
            return image
    if tag == "img":
        if root.attrs.keys() - {"src", "alt", "width", "height", "class", "title"}:
            raise ValueError
        attrs = root.attrs.copy()
        if "class" in attrs:
            attrs["className"] = attrs.pop("class")
        return {"type": "img", **attrs, "children": [{"text": ""}]}
    if tag in {"ol", "ul"}:
        children = [_convert(li) for li in root.children if isinstance(li, Element)]
    elif tag in _PROSE | {"li", "hr"}:
        children = _leaves(root.children)
    else:
        raise ValueError
    result = {"type": tag, "children": children}
    if "dir" in root.attrs:
        result["dir"] = root.attrs["dir"]
    if "data-heading" in root.attrs:
        result["dataHeading"] = root.attrs["data-heading"]
    return result


def _presentation(html):
    soup = sanitised_soup(html)
    for parent in [soup, *soup.find_all(["ul", "ol"])]:
        for child in list(parent.children):
            if isinstance(child, str) and not child.strip():
                child.extract()
    return str(soup)


def import_body(source: str) -> tuple[list[dict], dict[str, str]]:
    """Load legacy HTML without guessing at unbalanced or ambiguous boundaries."""
    _string(source, 2_000_000)
    if not source.strip():
        return [{"type": "p", "id": "block-1", "children": [{"text": ""}]}], {}
    message = "Use the original editor for this page."
    parser = _Source(source)
    try:
        parser.candidate()
        blocks = []
        protected = {}
        for index, (root, raw, reasons) in enumerate(parser.units, 1):
            key = f"block-{index}"
            try:
                if reasons - {"class"}:
                    raise ValueError
                node = _convert(root)
                if "class" in reasons and node["type"] != "img":
                    raise ValueError
                candidate = _write(node, {})
                if candidate != raw and _presentation(candidate) != _presentation(raw):
                    raise ValueError
            except ValueError, ValidationError:
                ref = f"{index}-{hashlib.sha256(raw.encode()).hexdigest()}"
                protected[ref] = raw
                node = {
                    "type": "protected",
                    "ref": ref,
                    "reason": "Existing formatting",
                    "children": [{"text": ""}],
                }
            blocks.append({"id": key, **node})
        html = render_body(blocks, protected)
        _check(_presentation(source) == _presentation(html), message)
        return blocks, protected
    except (ValueError, RecursionError, AssertionError) as exc:
        raise ValidationError(message) from exc
