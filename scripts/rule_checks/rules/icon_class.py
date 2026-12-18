"""Bootstrap Icons classes are one hyphenated token.

``class="bi-pencil"`` is the icon. ``class="bi bi-pencil"`` is the old
two-class form. ``bi bi-`` in prose, ``<code>``, ``{# #}``,
``{% comment %}``, or an HTML comment is not a ``class`` attribute.
``{% verbatim %}`` is rendered text, so a class there still fails.
The comment closer is the exact tag ``{% endcomment %}``. A ``{# #}``
that contains ``{% comment %}`` does not open a block. A ``<!--`` inside
either of those comments does not open an HTML comment. A ``class=``
inside another attribute's quotes is not the element's class. A ``<``
inside ``{% %}`` or ``{{ }}`` is not a tag. A ``bi bi-`` inside ``{% %}``
is not emitted as a class. ``{{ }}`` is output, so a literal there still
fails.

Scan ``*.html`` under ``gyrinx/``, ``n23/``, and ``n26/``.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "icon-class"

TEMPLATE_ROOTS = (
    Path("gyrinx"),
    Path("n23"),
    Path("n26"),
)
WHY = "The icon is the hyphenated class."
# A tag, variable, or {# #} does not cross a newline. Same lexer as
# hash-comment: the leftmost delimiter wins, so {# {% comment %} #} is a
# comment and not the start of a block.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_CLASS = re.compile(r"(?<![\w-])class\s*=\s*([\"'])")
# A whole class token "bi" followed by a "bi-…" token. "bi-pencil" and
# "col-bi" do not match. A quote counts: {{ 'bi bi-pencil' }} still emits
# the two classes. A same-line {{ }} may finish the icon name.
_BAD = re.compile(r"""(?:^|[\s"'])(bi\s+bi-[\w-]*(?:\{\{.*?\}\})?)""")
_CLOSERS = {"{%": "%}", "{{": "}}", "{#": "#}"}


def run(root: Path) -> list[Finding]:
    """Return one Finding per ``bi bi-`` class in an HTML tag."""
    findings = []
    for directory in TEMPLATE_ROOTS:
        base = root / directory
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.html")):
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            rel = path.relative_to(root).as_posix()
            findings.extend(_findings(rel, text))
    return findings


def _findings(rel: str, text: str) -> list[Finding]:
    masked = _mask_comments(text)
    findings = []
    for start, end in _tags(masked):
        tag = masked[start:end]
        for value_at, value in _class_values(tag, start):
            for match in _BAD.finditer(value):
                # {% %} is logic. A "bi bi-…" string there is not a class token.
                # {{ }} is output, so a literal in the attribute still fails.
                if _in_block(value, match.start(1)):
                    continue
                snippet = re.sub(r"\s+", " ", match.group(1)).strip()
                hyphenated = re.sub(r"^bi\s+", "", snippet)
                line = masked.count("\n", 0, value_at + match.start(1)) + 1
                findings.append(
                    Finding(
                        rule=ID,
                        path=rel,
                        line=line,
                        message=(
                            f'class uses "{snippet}"; write "{hyphenated}". {WHY}'
                        ),
                        severity="error",
                    )
                )
    return findings


def _blank(chars: list[str], start: int, end: int) -> None:
    for index in range(start, end):
        if chars[index] != "\n":
            chars[index] = " "


def _mask_comments(text: str) -> str:
    """Spaces out comments. Length and newlines stay, so lines do too.

    Django comments are found first. A ``<!--`` inside one cannot pair
    with a later ``-->`` and hide a class the page still renders.
    """
    chars = list(text)
    django = _django_comment_spans(text)
    for start, end in django:
        _blank(chars, start, end)
    for match in _HTML_COMMENT.finditer(text):
        if _inside(django, match.start()):
            continue
        _blank(chars, match.start(), match.end())
    return "".join(chars)


def _django_comment_spans(text: str) -> list[tuple[int, int]]:
    """``{# #}`` and ``{% comment %}`` interiors, including their closers."""
    spans: list[tuple[int, int]] = []
    in_comment = False
    body_start = 0
    verbatim_end: str | None = None
    for match in _TOKEN.finditer(text):
        token = match.group(0)
        if token.startswith("{#"):
            if not in_comment and verbatim_end is None:
                spans.append((match.start(), match.end()))
            continue
        if token.startswith("{{"):
            continue
        content = token[2:-2].strip()
        if verbatim_end is not None:
            if content == verbatim_end:
                verbatim_end = None
            continue
        if content[:9] in ("verbatim", "verbatim "):
            verbatim_end = "end" + content
            continue
        if in_comment:
            if content == "endcomment":
                spans.append((body_start, match.end()))
                in_comment = False
            continue
        word = content.split(None, 1)[0] if content else ""
        if word == "comment":
            in_comment = True
            body_start = match.end()
    return spans


def _skip_token(text: str, index: int) -> int | None:
    """Index after a same-line Django token, or None when ``index`` is text."""
    opener = text[index : index + 2]
    closer = _CLOSERS.get(opener)
    if closer is None:
        return None
    end = text.find(closer, index + 2)
    if end < 0 or "\n" in text[index:end]:
        return None
    return end + len(closer)


def _tags(text: str):
    """``<...>`` spans. A ``<`` in a comparison or a Django token is not one."""
    index = 0
    limit = len(text)
    while index < limit:
        if not _opens_tag(text, index):
            index += 1
            continue
        start = index
        index += 1
        quote = ""
        while index < limit:
            if quote:
                skipped = _skip_token(text, index)
                if skipped is not None:
                    index = skipped
                    continue
                if text[index] == quote:
                    quote = ""
                index += 1
                continue
            skipped = _skip_token(text, index)
            if skipped is not None:
                index = skipped
                continue
            char = text[index]
            if char in "\"'":
                quote = char
                index += 1
                continue
            if char == ">":
                yield start, index + 1
                index += 1
                break
            index += 1
        else:
            return


def _opens_tag(text: str, index: int) -> bool:
    if text[index] != "<" or index + 1 >= len(text):
        return False
    nxt = text[index + 1]
    return nxt.isalpha() or nxt in "/!"


def _class_values(tag: str, tag_at: int):
    """``(file offset, value)`` for each closed ``class`` in one tag.

    A ``class=`` inside another attribute's quotes is that attribute's
    text, not the element's class.
    """
    quoted = _quoted_spans(tag)
    for match in _CLASS.finditer(tag):
        if _in_token(tag, match.start()) or _inside(quoted, match.start()):
            continue
        quote = match.group(1)
        parsed = _quoted(tag, match.end(), quote)
        if parsed is None:
            continue
        yield tag_at + match.end(), parsed[1]


def _quoted_spans(text: str) -> list[tuple[int, int]]:
    """Interiors of quotes. A quote inside a Django token does not count."""
    spans: list[tuple[int, int]] = []
    index = 0
    limit = len(text)
    quote = ""
    start = 0
    while index < limit:
        skipped = _skip_token(text, index)
        if skipped is not None:
            index = skipped
            continue
        char = text[index]
        if quote:
            if char == quote:
                spans.append((start, index))
                quote = ""
            index += 1
            continue
        if char in "\"'":
            quote = char
            start = index + 1
        index += 1
    return spans


def _inside(spans: list[tuple[int, int]], index: int) -> bool:
    return any(start <= index < end for start, end in spans)


def _in_token(text: str, index: int) -> bool:
    return _token_at(text, index) is not None


def _in_block(text: str, index: int) -> bool:
    token = _token_at(text, index)
    return token is not None and token.startswith("{%")


def _token_at(text: str, index: int) -> str | None:
    for match in _TOKEN.finditer(text):
        if match.start() <= index < match.end():
            return match.group(0)
        if match.start() > index:
            return None
    return None


def _quoted(text: str, start: int, quote: str):
    index = start
    limit = len(text)
    while index < limit:
        skipped = _skip_token(text, index)
        if skipped is not None:
            index = skipped
            continue
        if text[index] == quote:
            return index, text[start:index]
        index += 1
    return None
