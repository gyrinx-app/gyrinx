"""Colour alerts use ``alert-icon``.

``.alert-icon`` is the flex layout that pins the icon and lets the body
wrap beside it (``n23/core/static/core/scss/styles.scss``). The class
attribute scan is ``scripts/rule_checks/html_class.py``. Prose, ``<code>``,
``{# #}``, ``{% comment %}``, and HTML comments are not that attribute.
``{% verbatim %}`` is rendered text, so a class there still fails.
A token inside ``{% %}`` is not a class token. ``{{ }}`` is output, so a
quoted literal there still fails.

A finding needs the exact token ``alert`` and a colour variant:
``alert-success``, ``alert-danger``, ``alert-warning``, ``alert-info``,
``alert-secondary``, ``alert-primary``, ``alert-light``, ``alert-dark``,
``alert-{{ … }}``, or ``alert-{% … %}``. ``alert-dismissible`` and
``alert-heading`` are not colour variants. The class must also carry
the exact token ``alert-icon``. ``alert-icon-extra`` is another token.
``alert-icon{{ extra }}`` stays one token because the braces continue it.

Scan ``*.html`` where ``core/css/screen.css`` defines ``.alert-icon``:
``n23/``, ``gyrinx/templates/cotton/``,
``gyrinx/templates/platform/includes/``, and
``gyrinx/pages/templates/pages/``. ``n26/`` uses ``c-ui.alert`` and is
not scanned. An ``{% extends %}`` of ``account/`` or ``admin/`` under
``n23/`` is the N26 account shell or Django admin, so the file is not
scanned. A commented extends, or one inside ``{% verbatim %}``, is not
the page. ``gyrinx/templates/500.html`` loads Bootstrap from a CDN,
which has no ``.alert-icon``.

``gyrinx/templates/platform/includes/site_banner.html`` is a dismissible
top banner with its own ``hstack`` layout, an optional icon, a CTA, and
a custom close control. ``.alert-icon`` would pin ``align-items:
flex-start`` against that row, so the file is not scanned.
``gyrinx/templates/cotton/callout.html`` writes ``alert-icon`` unless
``icon="none"``; the source still contains the token.
``scripts/lint_templates.py`` matches a double-quoted warning and stays
unwired.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding
from rule_checks_html_class import in_template_block, iter_class_values

ID = "alert-icon"

# These trees render with the screen stylesheet that adds .alert-icon.
TEMPLATE_ROOTS = (
    Path("n23"),
    Path("gyrinx/templates/cotton"),
    Path("gyrinx/templates/platform/includes"),
    Path("gyrinx/pages/templates/pages"),
)
# Custom hstack banner: optional icon, CTA, and a close button that is
# not Bootstrap's btn-close. .alert-icon is the wrong layout.
_SKIP = frozenset({"gyrinx/templates/platform/includes/site_banner.html"})
# Same lexer as gallery-extends: a tag does not cross a line, and the
# leftmost delimiter wins. account/ is the N26 shell. admin/ is Django
# admin. Neither defines .alert-icon.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")
_EXTENDS_NAME = re.compile(r"""^extends\s+["']([^"']+)""")
WHY = "Colour alerts use alert-icon."
# Exact class tokens. } closes a {% %} tag, so {% else %}alert and
# {% if %}alert-danger{% endif %} still emit the class. A comma splits a
# yesno list. alert-icon{{ extra }} is one token. A quote counts:
# {{ 'alert-danger' }} still emits the class.
_ALERT = re.compile(r"""(?:^|[\s"'\},])(alert)(?![\w-])(?!\{\{)""")
_COLOUR = re.compile(
    r"""(?:^|[\s"'\},])("""
    r"""alert-(?:success|danger|warning|info|secondary|primary|light|dark)(?![\w-])"""
    r"""|alert-\{\{|alert-\{%)"""
)
_ICON = re.compile(r"""(?:^|[\s"'\},])(alert-icon)(?![\w-])(?!\{\{)""")
_OUTPUT = re.compile(r"\{\{.*?\}\}")


def run(root: Path) -> list[Finding]:
    """Return one Finding per colour alert class that omits ``alert-icon``."""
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


def _token_hits(pattern: re.Pattern[str], value: str) -> list[re.Match[str]]:
    hits = []
    for match in pattern.finditer(value):
        if in_template_block(value, match.start(1)):
            continue
        if _unquoted_in_output(value, match.start(1)):
            continue
        hits.append(match)
    return hits


def _findings(rel: str, text: str) -> list[Finding]:
    findings = []
    for value_at, value in iter_class_values(text):
        alerts = _token_hits(_ALERT, value)
        colours = _token_hits(_COLOUR, value)
        if not alerts or not colours:
            continue
        if _token_hits(_ICON, value):
            continue
        line = text.count("\n", 0, value_at + colours[0].start(1)) + 1
        findings.append(
            Finding(
                rule=ID,
                path=rel,
                line=line,
                message=('class uses a colour "alert-*" without "alert-icon". ' + WHY),
                severity="error",
            )
        )
    return findings
