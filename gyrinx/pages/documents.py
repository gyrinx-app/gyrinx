"""Flat page document codec. Protected source belongs exclusively to the server."""

import hashlib
import json
import re
from html import escape
from urllib.parse import urlsplit

from bs4 import Tag
from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from gyrinx.colours import GANG_COLOURS
from gyrinx.pages.compatibility import Element, _Importer
from gyrinx.pages.images import MOBILE_WIDTHS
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
_HIGHLIGHTS = {"blue", "green", "orange", "pink", "violet"}
_SIZE_STYLES = {
    "large": "font-size: 24pt;",
    "largeTight": "font-size: 24pt; line-height: 107%;",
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


def _marks(leaf):
    _check(isinstance(leaf, dict))
    marks = []
    for key, value in leaf.items():
        if key not in _MARKS:
            continue
        if not isinstance(value, bool):
            _check(
                key == "highlight" and isinstance(value, str) and value in _HIGHLIGHTS
            )
        if value:
            marks.append((key, value))
    return marks


def _inline(children, *, links=True, inherited=()):
    # Plate stores formatting on text leaves. Keep a run open across a
    # link when its text still shares the surrounding formatting.
    output = []
    active = []

    def transition(marks):
        marks = [k for k in active if k in marks] + [
            k for k in marks if k not in active
        ]
        while active and active != marks[: len(active)]:
            key, _ = active.pop()
            output.append(f"</{_MARKS[key]}>")
        for key, value in marks[len(active) :]:
            active.append((key, value))
            colour = (
                f' class="highlight-{value}"'
                if key == "highlight" and value is not True
                else ""
            )
            output.append(f"<{_MARKS[key]}{colour}>")

    for leaf in children:
        _check(isinstance(leaf, dict))
        if links and leaf.get("type") == "inlineImage":
            _check(leaf.get("children") == _LEAF)
            _check(not leaf.keys() & {"wrapped", "heading", "imageMarks"})
            transition([])
            output.append(_image(leaf))
            continue
        if links and leaf.get("type") == "a":
            _attrs(
                leaf, {"href", "target", "title", "rel", "outerMarks", "legacyClass"}
            )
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
            attrs += _format_attrs(leaf)
            outer = leaf.get("outerMarks", [])
            _check(isinstance(outer, list) and len(outer) <= len(_MARKS))
            _check(all(isinstance(k, str) and k in _MARKS for k in outer))
            shared = [
                (key, value)
                for key, value in _marks(leaf["children"][0])
                if key in outer
                and all(
                    isinstance(child, dict) and child.get(key) == value
                    for child in leaf["children"]
                )
            ]
            transition(shared)
            body = _inline(leaf["children"], links=False, inherited=shared)
            output.append(f"<a{attrs}>{body}</a>")
            continue
        _check(not (leaf.keys() - _MARKS.keys() - {"text", "size"}))
        body = _text(leaf.get("text")).replace("\n", "<br>")
        marks = _marks(leaf)
        if "size" in leaf:
            size = _string(leaf["size"])
            _check(size in _SIZE_STYLES)
            body = f'<span style="{_SIZE_STYLES[size]}">{body}</span>'
        if body:
            transition([mark for mark in marks if mark not in inherited])
            output.append(body)
    transition([])
    return "".join(output)


def _prose_attrs(node):
    attrs = ""
    if "dir" in node:
        _check(node["dir"] in ("ltr", "rtl", "auto"))
        attrs += f' dir="{node["dir"]}"'
    if "dataHeading" in node:
        attrs += ' data-heading="' + escape(_string(node["dataHeading"], 1024)) + '"'
    if "anchor" in node:
        anchor = _string(node["anchor"], 128)
        _check(re.fullmatch(r"h_[0-9]+", anchor))
        attrs += f' id="{anchor}"'
    return attrs + _format_attrs(node)


# Only reproduce known pasted formatting. Never accept arbitrary CSS, class
# names or HTML from the document payload.
_FORMATS = {
    "p": {"right": "text-align: right;"},
    "li": {
        "bold": "font-weight: bold;",
        "italic": "font-style: italic;",
        "unmarked": "list-style-type: none;",
    },
}
_CLASSES = {
    "p": {"cookie-policy-p", "heading-element"},
    "h2": {"cky-audit-table-element"},
    "li": {"heading-element"},
    "a": {
        "anchor_edefb8 anchorUnderlineOnHover_edefb8",
        "link-underline link-underline-opacity-0 link-underline-opacity-75-hover text-reset",
    },
}


def _format_attrs(node):
    attrs = ""
    if "format" in node:
        style = _FORMATS.get(node["type"], {}).get(_string(node["format"]))
        _check(style)
        attrs += f' style="{style}"'
    if "legacyClass" in node:
        name = _string(node["legacyClass"])
        _check(name in _CLASSES.get(node["type"], set()))
        attrs += f' class="{escape(name)}"'
    return attrs


def _format_fields(root):
    fields = {}
    if "class" in root.attrs:
        fields["legacyClass"] = root.attrs["class"]
    if "style" in root.attrs:
        styles = _FORMATS.get(root.tag, {})
        fields["format"] = next(
            (k for k, v in styles.items() if v == root.attrs["style"]), ""
        )
    if "id" in root.attrs:
        fields["anchor"] = root.attrs["id"]
    return fields


def _image(node):
    _attrs(
        node,
        {
            "src",
            "alt",
            "title",
            "className",
            "width",
            "mobileWidth",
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
    preview = node.get("className", "")
    _check(preview in ("", "link-preview", "no-preview"))
    mobile = _string(node.get("mobileWidth", ""))
    _check(not mobile or mobile in MOBILE_WIDTHS.values())
    classes = [preview] if preview else []
    if mobile:
        classes.append(f"mobile-width-{mobile[:-1]}")
    if classes:
        attrs += f' class="{" ".join(classes)}"'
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


def _paragraphs(blocks):
    _check(isinstance(blocks, list) and blocks)
    _check(
        all(isinstance(b, dict) and b.get("type") in ("p", "ol", "ul") for b in blocks)
    )
    return "".join(_write(block, {}) for block in blocks)


def _feature_body(children, *, card=False):
    # Older blocks store one paragraph directly as inline leaves.
    if isinstance(children[0], dict) and children[0].get("type") in ("p", "ol", "ul"):
        body = _paragraphs(children)
        # Direct lists on a card are reserved for related links and slides.
        return f"<div>{body}</div>" if card else body
    return f"<p>{_inline(children)}</p>"


def _answer(value):
    if isinstance(value, str):
        text = _text(value, required=True).replace("\n", "<br>")
        return f"<p>{text}</p>"
    html = _paragraphs(value)
    _check(re.sub(r"<[^>]*>", "", html).strip(), "Enter some text for the answer.")
    return html


def _feature(node, kind):
    _attrs(node, _FEATURES[kind] | _COMMON)
    label = _text(node.get("label"), 256, required=True)
    eyebrow = _text(node.get("eyebrow", ""), 256)
    if eyebrow:
        eyebrow = f"<small>{eyebrow}</small> "
    icon = node.get("icon", "Info")
    colour = node.get("colour", "ink")
    _check(isinstance(icon, str) and icon in _ICONS and colour in GANG_COLOURS)
    # Earlier revisions stored these flags. Accept them without emitting decoration.
    _check(all(isinstance(node.get(k, False), bool) for k in ("stripe", "glow")))
    classes = f"feature hue-{colour} icon-{icon}"
    body = _feature_body(node["children"], card=True)
    extra = ""
    if kind in {"expand", "example"}:
        summary = "More information" if kind == "expand" else "Show worked example"
        detail = _answer(node.get("detail"))
        extra = f"<details><summary>{summary}</summary>{detail}</details>"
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
                rows.append(f"<li><strong>{title}</strong>{_answer(item[1])}</li>")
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
    return f'<aside class="{classes}"><header>{eyebrow}<strong>{label}</strong></header>{body}{extra}</aside>'


def _list(node, depth=0):
    _attrs(node, set())
    _check(depth < 12)
    rows = []
    for li in node["children"]:
        _attrs(li, {"dir", "level", "format", "legacyClass"})
        _check(li["type"] == "li")
        attrs = _prose_attrs(li)
        if "level" in li:
            _check(re.fullmatch("[1-9][0-9]?", _string(li["level"])))
            attrs += f' aria-level="{li["level"]}"'
        parts = []
        run = []
        for part in li["children"]:
            _check(isinstance(part, dict))
            kind = part.get("type")
            if kind in ("ul", "ol", "p"):
                parts.append(_inline(run))
                run = []
                if kind == "p":
                    _attrs(part, {"dir", "presentation"})
                    meta = _prose_attrs(part)
                    if "presentation" in part:
                        _check(part["presentation"] is True)
                        meta += ' role="presentation"'
                    parts.append(f"<p{meta}>" + _inline(part["children"]) + "</p>")
                else:
                    parts.append(_list(part, depth + 1))
            else:
                run.append(part)
        parts.append(_inline(run))
        rows.append(f"<li{attrs}>" + "".join(parts) + "</li>")
    tag = node["type"]
    return f"<{tag}>" + "".join(rows) + f"</{tag}>"


def _write(node, remaining, depth=0):
    kind = node.get("type")
    _check(isinstance(kind, str))
    if kind == "group":
        _check(depth < 8)
        _attrs(node, {"dir"})
        _check(
            all(
                isinstance(c, dict)
                and c.get("type") in (*_PROSE, "ul", "ol", "hr", "group")
                for c in node["children"]
            )
        )
        body = "".join(_write(c, remaining, depth + 1) for c in node["children"])
        return f'<div class="markdown-heading"{_prose_attrs(node)}>{body}</div>'
    if kind in _FEATURES:
        return _feature(node, kind)
    if kind in {"dice", "faq"}:
        _attrs(node, {"label"})
        title = _text(node.get("label"), 256, required=True)
        body = _feature_body(node["children"])
        if kind == "faq":
            return f"<details><summary>{title}</summary>{body}</details>"
        return f'<aside class="dice-roll"><strong>{title}</strong>{body}</aside>'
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
    _attrs(node, {"dir", "dataHeading", "anchor", "format", "legacyClass"})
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
            # Slate adds empty text nodes beside inline elements and can
            # merge adjacent leaves. Compare validated HTML in that case.
            if block == prior or (
                prior
                and prior["type"] != "protected"
                and block["type"] == prior["type"]
                and _write(prior, {}) == html[index]
            ):
                html[index] = raw
    return "\n".join(html)


class _Source(_Importer):
    """Reuse the audit's balance checks while retaining exact protected slices."""

    def __init__(self, source):
        super().__init__(source)
        self.units = []

    def _reason(self, node, parent):
        # A pasted sublist sometimes follows a closed item. Only attach it
        # when there is an actual preceding item at the same depth.
        if parent and parent.tag in {"ul", "ol"} and node.tag in {"ul", "ol"}:
            last = next(
                (
                    item
                    for item in reversed(parent.children)
                    if isinstance(item, Element)
                ),
                None,
            )
            if last and last.tag == "li":
                return super()._reason(node, last)
        return super()._reason(node, parent)

    def handle_comment(self, data):
        if self.stack and (
            data.strip() == "obsidian"
            or data.strip().startswith(
                (
                    "[if mso ",
                    "[if gte vml ",
                    "[if !vml]",
                    "[if !supportLists]",
                    "[endif]",
                )
            )
        ):
            return
        super().handle_comment(data)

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
        elif part.tag in _SIZE_STYLES:
            result.extend(_leaves(part.children, marks | {"size": part.tag}))
        elif part.tag in _TAGS:
            value = True
            if part.tag == "mark" and "class" in part.attrs:
                value = part.attrs["class"].removeprefix("highlight-")
                if value not in _HIGHLIGHTS:
                    raise ValueError
            result.extend(_leaves(part.children, marks | {_TAGS[part.tag]: value}))
        elif part.tag == "img" and not marks:
            result.append(_convert(part) | {"type": "inlineImage"})
        elif part.tag == "br":
            result.append({"text": "\n", **marks})
        elif part.tag == "a" and part.attrs.keys() <= {
            "href",
            "title",
            "target",
            "rel",
            "class",
        }:
            result.append(
                {
                    "type": "a",
                    **{k: v for k, v in part.attrs.items() if k != "class"},
                    **_format_fields(part),
                    **(
                        {"outerMarks": [k for k in marks if k in _MARKS]}
                        if marks
                        else {}
                    ),
                    "children": _leaves(part.children, marks),
                }
            )
        elif part.tag in {"ol", "ul", "p"}:
            result.append(_convert(part, nested=True))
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


def _prepare(root):
    """Discard inert Office wrappers and validate metadata before conversion."""
    attrs = root.attrs
    if root.tag in _PROSE | {"li"} and attrs.get("class") == "MsoNormal":
        del attrs["class"]
    if (
        root.tag == "img"
        and attrs.get("style", "").startswith("font-family:")
        and ";" not in attrs["style"].rstrip(";")
    ):
        del attrs["style"]
    if root.tag == "a" and attrs.get("role") == "link" and attrs.get("tabindex") == "0":
        del attrs["role"], attrs["tabindex"]
    if (
        root.tag == "p"
        and attrs.get("class") == "heading-element"
        and attrs.get("tabindex") == "-1"
    ):
        del attrs["tabindex"]
    if root.tag == "li" and re.fullmatch(
        r"mso-list: l[0-9]+ level[0-9]+ lfo[0-9]+; tab-stops: list [0-9.]+pt;",
        attrs.get("style", ""),
    ):
        del attrs["style"]
    if root.tag == "ul" and attrs in (
        {"style": "margin-top: 0cm;", "type": "disc"},
        {"style": "margin-top: 0cm;", "type": "circle"},
    ):
        attrs.clear()
    if root.tag == "span":
        if attrs == {"class": "Apple-converted-space"}:
            attrs.clear()
        if attrs.keys() - {"lang", "style"}:
            raise ValueError
        styles = [v.strip() for v in attrs.get("style", "").split(";") if v.strip()]
        styles = [v for v in styles if not v.startswith(("mso-", "font-family:"))]
        if styles == ["text-decoration: underline"]:
            root.tag = "u"
            attrs.clear()
        elif styles in (["font-size: 24pt"], ["font-size: 24pt", "line-height: 107%"]):
            root.tag = "large" if len(styles) == 1 else "largeTight"
            attrs.clear()
        elif styles:
            raise ValueError
        else:
            attrs.clear()
    allowed = {
        "div": {"dir", "class"},
        "mark": {"class"},
        "li": {"dir", "aria-level", "style", "class"},
        "a": {"href", "title", "target", "rel", "class"},
        "img": {"src", "alt", "width", "height", "class", "title"},
    }.get(root.tag, set())
    if root.tag in _PROSE:
        allowed = {"dir", "data-heading", "role", "style", "class", "id"}
    if attrs.keys() - allowed:
        raise ValueError
    children = []
    for child in root.children:
        if isinstance(child, Element):
            _prepare(child)
            if child.tag == "span":
                children.extend(child.children)
                continue
        children.append(child)
    root.children = children


def _convert(root: Element, *, nested=False):
    tag = root.tag
    # A list paragraph containing an image stays a paragraph with an inline image.
    if not nested and (tag == "p" or tag in _HEADINGS or tag in _TAGS):
        image = _standalone_image(root)
        if image:
            return image
    if tag == "img":
        if root.attrs.keys() - {"src", "alt", "width", "height", "class", "title"}:
            raise ValueError
        attrs = root.attrs.copy()
        for name in attrs.pop("class", "").split():
            if name in MOBILE_WIDTHS:
                attrs["mobileWidth"] = MOBILE_WIDTHS[name]
            elif name in ("link-preview", "no-preview"):
                attrs["className"] = name
            else:
                raise ValueError
        return {"type": "img", **attrs, "children": [{"text": ""}]}
    if tag == "div" and root.attrs.get("class") == "markdown-heading":
        if any(isinstance(c, str) and c.strip() for c in root.children):
            raise ValueError
        return {
            "type": "group",
            "children": [_convert(c) for c in root.children if isinstance(c, Element)],
            **({"dir": root.attrs["dir"]} if "dir" in root.attrs else {}),
        }
    if tag in {"ol", "ul"}:
        children = []
        for row in root.children:
            if isinstance(row, Element):
                if row.tag in {"ul", "ol"} and children:
                    children[-1]["children"].append(_convert(row))
                else:
                    children.append(_convert(row))
    elif tag in _PROSE | {"li", "hr"}:
        items = root.children
        if tag == "li":
            items = [
                c
                for i, c in enumerate(items)
                if not (
                    isinstance(c, str)
                    and not c.strip(" \n\r\t")
                    and (
                        i == 0
                        or i == len(items) - 1
                        or any(
                            isinstance(x, Element) and x.tag in {"p", "ul", "ol"}
                            for x in (items[i - 1], items[i + 1])
                        )
                    )
                )
            ]
        children = _leaves(items)
    else:
        raise ValueError
    result = {"type": tag, "children": children, **_format_fields(root)}
    if "aria-level" in root.attrs:
        result["level"] = root.attrs["aria-level"]
    if "role" in root.attrs:
        if root.attrs["role"] != "presentation":
            raise ValueError
        result["presentation"] = True
    if "dir" in root.attrs:
        result["dir"] = root.attrs["dir"]
    if "data-heading" in root.attrs:
        result["dataHeading"] = root.attrs["data-heading"]
    return result


def _presentation(html):
    soup = sanitised_soup(html)
    for tag in soup.find_all(True):
        if tag.get("class") == ["MsoNormal"]:
            del tag["class"]
        if tag.name == "ul" and tag.get("style") == "margin-top: 0cm;":
            del tag["style"]
        if tag.get("style") == "":
            del tag["style"]
        if tag.name == "span":
            if not tag.attrs or tag.attrs == {"class": ["Apple-converted-space"]}:
                tag.unwrap()
            elif tag.attrs == {"style": "text-decoration: underline;"}:
                tag.name = "u"
                tag.attrs.clear()
        elif tag.name in _TAGS and not tag.attrs:
            if not tag.contents:
                tag.decompose()
                continue
            prior = tag.previous_sibling
            if isinstance(prior, Tag) and prior.name == tag.name and not prior.attrs:
                prior.extend(list(tag.contents))
                tag.decompose()
    for text in soup.find_all(string=re.compile(r"[\r\n]")):
        if text.parent and text.parent.name == "li":
            text.replace_with(re.sub(r"[\r\n]+", " ", str(text)))
    for parent in [soup, *soup.find_all(["ul", "ol", "li", "div"])]:
        for child in list(parent.children):
            if isinstance(child, str) and not child.strip(" \r\n\t"):
                if parent.name == "li" and all(
                    sibling is not None
                    and not (
                        isinstance(sibling, Tag) and sibling.name in {"ul", "ol", "p"}
                    )
                    for sibling in (child.previous_sibling, child.next_sibling)
                ):
                    continue
                child.extract()
    for sublist in soup.find_all(["ul", "ol"]):
        if sublist.parent and sublist.parent.name in {"ul", "ol"}:
            prior = sublist.previous_sibling
            if isinstance(prior, Tag) and prior.name == "li":
                prior.append(sublist.extract())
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
                if reasons - {"class", "other-attribute", "wrapper", "style", "anchor"}:
                    raise ValueError
                _prepare(root)
                node = _convert(root)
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
