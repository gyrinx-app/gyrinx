"""Compact text uses ``fs-7``, not the ``small`` class.

Bootstrap ``.small`` is ``0.875em``. Screen ``fs-7`` is
``$font-size-base * 0.9`` (``0.7875rem`` when the base is ``0.875rem``).
``em`` follows the parent; ``fs-7`` does not. The class-attribute scan is
``scripts/rule_checks/html_class.py``. Prose, ``<code>``, ``{# #}``,
``{% comment %}``, and HTML comments are not that attribute.
``{% verbatim %}`` is rendered text, so a class there still fails.
A token inside ``{% %}`` is not a class token. ``{{ }}`` is output, so a
quoted literal there still fails. An unquoted name such as
``{{ small|yesno:'fs-7,fw-bold' }}`` is not that literal. ``<small>``, ``btn-sm``, ``form-control-sm``,
and ``small-text`` are not this token. ``small{{ extra }}`` stays one
token because the braces continue it.

Scan ``*.html`` where the Gyrinx Bootstrap sheet defines ``fs-7``:
``n23/``, ``gyrinx/templates/cotton/``,
``gyrinx/templates/platform/includes/``, and
``gyrinx/pages/templates/pages/``. ``n26/`` and the flatpage shell are
Tailwind (``text-xs``); ``fs-7`` is not a Tailwind utility. An
``{% extends %}`` of ``account/`` or ``admin/`` under ``n23/`` is that
shell or Django admin, so the file is not scanned. A commented
extends, or one inside ``{% verbatim %}``, is not the page.
``gyrinx/templates/500.html`` loads Bootstrap from a
CDN, which has no ``fs-7``.

``n23/core/templates/core/debug/design_system.html`` keeps ``class="small"``
on the struck-through comparison row. ``scripts/lint_templates.py`` skips
that file and stays unwired.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding
from rule_checks_html_class import in_template_block, iter_class_values

ID = "small-class"

# These trees render with the screen stylesheet that adds fs-7.
TEMPLATE_ROOTS = (
    Path("n23"),
    Path("gyrinx/templates/cotton"),
    Path("gyrinx/templates/platform/includes"),
    Path("gyrinx/pages/templates/pages"),
)
# The comparison row measures .small on purpose. The whole file is the
# specimen, same as scripts/lint_templates.py.
_SKIP = frozenset({"n23/core/templates/core/debug/design_system.html"})
# Same lexer as gallery-extends: a tag does not cross a line, and the
# leftmost delimiter wins. account/ is the N26 shell. admin/ is Django
# admin. Neither defines fs-7.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")
_EXTENDS_NAME = re.compile(r"""^extends\s+["']([^"']+)""")
WHY = "Compact text is fs-7."
# An exact class token. } closes a {% %} tag, so {% else %}small and
# {% if %}small{% endif %} still emit the class. small{{ extra }} is one
# token. A quote counts: {{ 'small' }} still emits the class.
_SMALL = re.compile(r"""(?:^|[\s"'\}])(small)(?![\w-])(?!\{\{)""")
_OUTPUT = re.compile(r"\{\{.*?\}\}")


def run(root: Path) -> list[Finding]:
    """Return one Finding per ``small`` class token in an HTML tag."""
    findings = []
    for directory in TEMPLATE_ROOTS:
        base = root / directory
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.html")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if rel in _SKIP:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if _other_shell(text):
                continue
            findings.extend(_findings(rel, text))
    return findings


def _other_shell(text: str) -> bool:
    """True when an active extends names the N26 account shell or Django admin."""
    in_comment = False
    verbatim_end: str | None = None
    for match in _TOKEN.finditer(text):
        token = match.group(0)
        if token.startswith(("{#", "{{")):
            continue
        content = token[2:-2].strip()
        if verbatim_end is not None:
            if content == verbatim_end:
                verbatim_end = None
            continue
        if content[:9] in ("verbatim", "verbatim "):
            verbatim_end = "end" + content
            continue
        word = content.split(None, 1)[0] if content else ""
        if in_comment:
            if content == "endcomment":
                in_comment = False
            continue
        if word == "comment":
            in_comment = True
            continue
        name = _EXTENDS_NAME.match(content)
        if name and name.group(1).startswith(("account/", "admin/")):
            return True
    return False


def _unquoted_in_output(value: str, index: int) -> bool:
    """True when ``index`` is an unquoted name inside ``{{ }}``."""
    for match in _OUTPUT.finditer(value):
        if not match.start() <= index < match.end():
            continue
        quote = ""
        cursor = match.start() + 2
        while cursor < index:
            char = value[cursor]
            if quote:
                if char == quote:
                    quote = ""
            elif char in "\"'":
                quote = char
            cursor += 1
        return quote == ""
    return False


def _findings(rel: str, text: str) -> list[Finding]:
    findings = []
    for value_at, value in iter_class_values(text):
        for match in _SMALL.finditer(value):
            if in_template_block(value, match.start(1)):
                continue
            # {{ small|yesno:'fs-7,fw-bold' }} names a variable. {{ 'small' }}
            # still emits the class.
            if _unquoted_in_output(value, match.start(1)):
                continue
            line = text.count("\n", 0, value_at + match.start(1)) + 1
            findings.append(
                Finding(
                    rule=ID,
                    path=rel,
                    line=line,
                    message=(f'class uses "small"; write "fs-7". {WHY}'),
                    severity="error",
                )
            )
    return findings
