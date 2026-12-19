"""HTML ``class`` and ``style`` attributes, skipping comments the browser does not see.

``{# #}``, ``{% comment %}``, and ``<!-- -->`` are not those attributes.
``{% verbatim %}`` is rendered text, so a class or style there still counts.
The comment closer is the exact tag ``{% endcomment %}``. A ``{# #}``
that contains ``{% comment %}`` does not open a block. A ``<!--`` inside
either of those comments does not open an HTML comment. A ``class=`` or
``style=`` inside another attribute's quotes is not the element's
attribute. A ``<`` inside ``{% %}`` or ``{{ }}`` is not a tag. A ``<``
followed by a same-line ``{% %}`` or ``{{ }}`` and then a tag name is a
tag. ``gyrinx/templates/cotton/badge.html`` is that shape. A token inside
``{% %}`` is not a class token. ``{{ }}`` is output, so a literal there
still counts.
"""

import re

# A tag, variable, or {# #} does not cross a newline. The leftmost
# delimiter wins, so {# {% comment %} #} is a comment and not the start
# of a block.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_CLASS = re.compile(r"(?<![\w-])class\s*=\s*([\"'])")
_STYLE = re.compile(r"(?<![\w-])style\s*=\s*([\"'])")
_CLOSERS = {"{%": "%}", "{{": "}}", "{#": "#}"}


def iter_class_values(text: str):
    """Yield ``(offset, value)`` for each closed ``class`` on an HTML tag.

    ``offset`` is the index of the value in the original text. Newlines
    are kept, so the line number is one more than the newlines before it.
    """
    yield from _iter_attr_values(text, _CLASS)


def iter_style_values(text: str):
    """Yield ``(offset, value)`` for each closed ``style`` on an HTML tag.

    Same comment, tag, and quote rules as ``iter_class_values``.
    """
    yield from _iter_attr_values(text, _STYLE)


def _iter_attr_values(text: str, pattern: re.Pattern[str]):
    masked = _mask_comments(text)
    for start, end in _tags(masked):
        tag = masked[start:end]
        yield from _attr_values(tag, start, pattern)


def in_template_block(text: str, index: int) -> bool:
    """True when ``index`` sits inside a ``{% %}`` tag, not ``{{ }}``."""
    token = _token_at(text, index)
    return token is not None and token.startswith("{%")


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
    """True when ``text[index]`` starts a tag, including ``<{% if %}a``."""
    if text[index] != "<" or index + 1 >= len(text):
        return False
    nxt = text[index + 1]
    if nxt.isalpha() or nxt in "/!":
        return True
    if nxt != "{":
        return False
    skipped = _skip_token(text, index + 1)
    if skipped is None or skipped >= len(text):
        return False
    rest = text[skipped:].lstrip()
    return bool(rest) and (rest[0].isalpha() or rest[0] in "/{!")


def _attr_values(tag: str, tag_at: int, pattern: re.Pattern[str]):
    """``(file offset, value)`` for each closed match of ``pattern`` in one tag.

    An attribute name inside another attribute's quotes is that
    attribute's text, not the element's attribute.
    """
    quoted = _quoted_spans(tag)
    for match in pattern.finditer(tag):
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
