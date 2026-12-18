"""Badges use ``text-bg-*``.

``bg-*`` alone sets a background and leaves the text colour, so the
badge fails dark-mode contrast. ``text-bg-*`` sets both. A colour
``bg-*`` token beside ``badge`` in the same ``class`` attribute fails.
``bg-opacity-*``, ``bg-transparent``, ``bg-body*``, and ``bg-gradient``
are not colour utilities.

The class-attribute scan is ``scripts/rule_checks/html_class.py``.
Prose, ``<code>``, ``{# #}``, ``{% comment %}``, and HTML comments are
not that attribute. ``{% verbatim %}`` is rendered text, so a class
there still fails. A token inside ``{% %}`` is not a class token.
``{{ }}`` is output, so a literal there still fails.

Scan ``*.html`` under ``gyrinx/``, ``n23/``, and ``n26/``.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding
from rule_checks_html_class import in_template_block, iter_class_values

ID = "badge-class"

TEMPLATE_ROOTS = (
    Path("gyrinx"),
    Path("n23"),
    Path("n26"),
)
WHY = "bg-* alone fails dark-mode contrast."
# A class token that starts with bg-. text-bg-* is a different token:
# the character before bg- is a hyphen. A quote counts:
# {{ 'badge bg-warning' }} still emits both classes. } counts too:
# {% else %}bg-warning has no space after the tag. A same-line {{ }}
# may finish the name, as in bg-{{ color }}.
_BG = re.compile(r"""(?:^|[\s"'\}])(bg-[\w-]*(?:\{\{.*?\}\})?[\w-]*)""")
# Group 1 is the word. The } before it may close a {% %} tag. That brace
# is inside the tag; the word after it is output.
_BADGE = re.compile(r"""(?:^|[\s"'\}])(badge)(?![\w-])""")
# Opacity, a clear fill, a theme surface, or a gradient modifier.
# The suffix may be a static word, a same-line {{ }} expression, or the
# hyphen left when a {% %} suffix is cut before the tag.
# bg-opacity-{{ level }}, bg-body-{{ tone }}, and bg-opacity-{% if %}10
# stay plain. bg- does not: that is a colour name inside the tag.
_TAIL = r"(?:-[\w-]*|-\{\{.*?\}\}[\w-]*)?"
_PLAIN = re.compile(rf"^bg-(?:opacity{_TAIL}|transparent|body{_TAIL}|gradient)$")
# Bootstrap pairs these with text-bg-*. white, black, and *-subtle have
# no text-bg-* class, so the message names the pattern instead.
_THEME = re.compile(
    r"^bg-(?:primary|secondary|success|danger|warning|info|light|dark)$"
)
_DYNAMIC = re.compile(r"^bg-\{\{.*?\}\}$")


def run(root: Path) -> list[Finding]:
    """Return one Finding per colour ``bg-*`` token on a badge class."""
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
    findings = []
    for value_at, value in iter_class_values(text):
        if not _has_badge(value):
            continue
        for match in _BG.finditer(value):
            if in_template_block(value, match.start(1)):
                continue
            snippet = re.sub(r"\s+", " ", match.group(1)).strip()
            if _PLAIN.fullmatch(snippet):
                continue
            line = text.count("\n", 0, value_at + match.start(1)) + 1
            findings.append(
                Finding(
                    rule=ID,
                    path=rel,
                    line=line,
                    message=(
                        f'class uses "{snippet}" on a badge; '
                        f'write "{_replacement(snippet)}". {WHY}'
                    ),
                    severity="error",
                )
            )
    return findings


def _replacement(snippet: str) -> str:
    if _THEME.fullmatch(snippet) or _DYNAMIC.fullmatch(snippet):
        return "text-" + snippet
    return "text-bg-*"


def _has_badge(value: str) -> bool:
    return any(
        not in_template_block(value, match.start(1)) for match in _BADGE.finditer(value)
    )
