"""Dry-run conversion of FlatPage bodies. Never use the candidate as trusted HTML."""

from dataclasses import dataclass, field
from html import escape
from html.parser import HTMLParser
from urllib.parse import urlsplit

from django.contrib.flatpages.models import FlatPage

from gyrinx.pages.presentation import sanitise_flatpage_html

_HEADINGS = {f"h{n}" for n in range(1, 7)}
_BLOCK = _HEADINGS | {"p", "blockquote", "ul", "ol", "hr"}
_INLINE = {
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
    "code",
    "a",
    "img",
    "br",
}
_VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_ATTRIBUTES = {
    "a": {"href", "title", "target", "rel"},
    "img": {"src", "alt", "title", "width", "height"},
}


@dataclass
class Element:
    tag: str
    attrs: dict[str, str]
    children: list[Element | str] = field(default_factory=list)

    def render(self) -> str:
        attrs = "".join(f' {k}="{escape(v)}"' for k, v in self.attrs.items())
        start = f"<{self.tag}{attrs}>"
        if self.tag in _VOID:
            return start
        return start + _render(self.children) + f"</{self.tag}>"


def _render(nodes: list[Element | str]) -> str:
    return "".join(
        escape(node, quote=False) if isinstance(node, str) else node.render()
        for node in nodes
    )


class AmbiguousMarkup(ValueError):
    """Cannot isolate a complete top-level block without repairing the HTML."""


def _reason(tag: str, attrs: dict[str, str], parent: str | None) -> str | None:
    if tag in {"script", "style", "template", "object"}:
        raise AmbiguousMarkup
    if tag == "iframe":
        return "embed"
    if tag not in _BLOCK | _INLINE | {"li"}:
        return "wrapper" if tag in {"span", "div"} else "unsupported-element"
    if parent in {"ol", "ul"} and tag != "li":
        raise AmbiguousMarkup
    if tag == "li" and parent not in {"ol", "ul"}:
        raise AmbiguousMarkup
    if tag in _BLOCK and parent in _INLINE | _HEADINGS | {"p"}:
        raise AmbiguousMarkup
    if tag in {"a", "img"}:
        url = attrs.get("href" if tag == "a" else "src", "").strip()
        if url.lower().startswith("data:"):
            return "inline-data"
        schemes = {"", "http", "https"}
        if tag == "a":
            schemes.update({"mailto", "tel"})
        if (
            not url
            or url.startswith("//")
            or "\\" in url
            or urlsplit(url).scheme not in schemes
        ):
            return "url"
    if "style" in attrs:
        return "style"
    if "class" in attrs:
        return "class"
    if "id" in attrs:
        return "anchor"
    if attrs.keys() - _ATTRIBUTES.get(tag, set()):
        return "other-attribute"
    return None


class _Importer(HTMLParser):
    """Rebuild supported blocks, copying unsupported ones only at balanced boundaries."""

    def __init__(self, source: str):
        super().__init__()
        self.source = source
        self.lines = [0] + [i + 1 for i, c in enumerate(source) if c == "\n"]
        self.stack: list[Element] = []
        self.blocks: list[Element | str] = []
        self.start = 0
        self.reasons: set[str] = set()
        self.protected: set[str] = set()
        self.protected_count = 0

    def _offset(self) -> int:
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def _reason(self, node: Element, parent: Element | None):
        return _reason(node.tag, node.attrs, parent.tag if parent else None)

    def handle_starttag(self, tag, attrs):
        if len(self.stack) >= 80 or len(attrs) != len(dict(attrs)):
            raise AmbiguousMarkup
        if not self.stack:
            self.start = self._offset()
        if any(k.startswith("on") for k, v in attrs):
            raise AmbiguousMarkup
        if tag == "a" and any(node.tag == "a" for node in self.stack):
            raise AmbiguousMarkup
        node = Element(tag, {k: v or "" for k, v in attrs})
        parent = self.stack[-1] if self.stack else None
        reason = self._reason(node, parent)
        if reason:
            self.reasons.add(reason)
        if parent:
            parent.children.append(node)
        self.stack.append(node)
        if tag in _VOID:
            self._close(self._offset() + len(self.get_starttag_text() or ""))

    def handle_startendtag(self, tag, attrs):
        if tag not in _VOID:
            raise AmbiguousMarkup
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1].tag != tag:
            raise AmbiguousMarkup
        self._close(self.source.index(">", self._offset()) + 1)

    def _close(self, end: int):
        block = self.stack.pop()
        if self.stack:
            return
        if self.reasons:
            self.blocks.append(self.source[self.start : end])
            self.protected.update(self.reasons)
            self.protected_count += 1
            self.reasons.clear()
        else:
            self.blocks.append(block)

    def handle_data(self, data):
        if self.stack:
            if self.stack[-1].tag in {"ul", "ol"} and data.strip():
                raise AmbiguousMarkup
            self.stack[-1].children.append(data)
        else:
            self.blocks.append(escape(data, quote=False))

    def handle_comment(self, data):
        if not self.stack:
            raise AmbiguousMarkup
        self.reasons.add("comment")

    def handle_decl(self, decl):
        raise AmbiguousMarkup

    def handle_pi(self, data):
        raise AmbiguousMarkup

    def unknown_decl(self, data):
        raise AmbiguousMarkup

    def candidate(self) -> str:
        self.feed(self.source)
        self.close()
        if self.stack:
            raise AmbiguousMarkup
        return "".join(b if isinstance(b, str) else b.render() for b in self.blocks)


@dataclass(frozen=True)
class Result:
    status: str
    protected_blocks: int = 0
    reasons: tuple[str, ...] = ()


def assess(source: str) -> Result:
    importer = _Importer(source)
    try:
        candidate = importer.candidate()
        # Both the heading/contents builder and Markdown export consume this
        # sanitised tree. Compare before adding permalinks or image renditions.
        if sanitise_flatpage_html(source) != sanitise_flatpage_html(candidate):
            return Result("legacy", reasons=("presentation-changed",))
    except ValueError, RecursionError, AssertionError:
        return Result("legacy", reasons=("ambiguous-markup",))
    if importer.protected_count:
        return Result(
            "protected", importer.protected_count, tuple(sorted(importer.protected))
        )
    return Result("editable")


def _conversion(source):
    from django.core.exceptions import ValidationError

    from gyrinx.pages.documents import import_body

    try:
        _, protected = import_body(source)
    except ValidationError:
        return Result("legacy", reasons=assess(source).reasons or ("unsupported-body",))
    if not protected:
        return Result("editable")
    reasons = set()
    for fragment in protected.values():
        reasons.update(assess(fragment).reasons or ("existing-formatting",))
    return Result("protected", len(protected), tuple(sorted(reasons)))


def report() -> dict:
    """Audit pending conversions only. Published documents use their stored blocks."""
    counts = dict.fromkeys(["editable", "protected", "legacy"], 0)
    pages = []
    for pk, template, body in (
        FlatPage.objects.filter(document__isnull=True)
        .order_by("pk")
        .values_list("pk", "template_name", "content")
        .iterator(chunk_size=50)
    ):
        result = (
            Result("legacy", reasons=("custom-template",))
            if template
            else _conversion(body)
        )
        counts[result.status] += 1
        pages.append(
            {
                "id": pk,
                "status": result.status,
                "protected_blocks": result.protected_blocks,
                "reasons": result.reasons,
            }
        )
    return {"counts": counts, "pages": pages}
