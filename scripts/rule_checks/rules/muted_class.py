"""De-emphasised text uses ``text-secondary``, not Bootstrap ``text-muted``.

Bootstrap 5.3 marks ``.text-muted`` deprecated. The utility is
``color: var(--bs-secondary-color)``. On the Gyrinx screen sheet that
variable is ``lighten($secondary, 15%)`` in light mode and
``lighten($secondary, 10%)`` in dark mode
(``n23/core/static/core/scss/styles.scss``). ``.text-secondary`` is the
theme secondary colour. Dark mode restyles ``.text-secondary`` to that
same lightened value. The class-attribute scan is
``scripts/rule_checks/html_class.py``. Prose, ``<code>``, ``{# #}``,
``{% comment %}``, and HTML comments are not that attribute.
``{% verbatim %}`` is rendered text, so a class there still fails.
A token inside ``{% %}`` is not a class token. ``{{ }}`` is output, so a
quoted literal there still fails. An unquoted name such as
``{{ text_muted|yesno:'text-secondary,fw-bold' }}`` is not that literal.
A comma in a ``yesno`` list is a boundary, so
``{{ quiet|yesno:'text-secondary,text-muted' }}`` and a third
alternative still fail.
``text-muted-extra`` and ``not-text-muted`` are not this token.
``text-muted{{ extra }}`` stays one token because the braces continue it.

Scan ``*.html`` where ``core/css/screen.css`` is the sheet: ``n23/``,
``gyrinx/templates/cotton/``, ``gyrinx/templates/platform/includes/``,
and ``gyrinx/pages/templates/pages/``. ``n26/`` generates ``text-muted``
from ``--color-muted`` in
``n26/designsystem/assets/cotton-ui.sources.css``. That is a Tailwind
colour, not the Bootstrap utility, and the tree is not scanned. The
flatpage shell (``gyrinx/pages/templates/flatpages/shell.html``) loads
``designsystem/app.css``; ``!text-muted`` there is Tailwind's important
modifier. ``gyrinx/templates/platform/layouts/base.html`` extends
``n26/layouts/base.html``, so ``gyrinx/templates/platform/`` outside
``includes/``, ``gyrinx/templates/errors/``, ``gyrinx/templates/404.html``,
``gyrinx/templates/allauth/``, and ``gyrinx/templates/account/`` render
with that Tailwind sheet. ``includes/`` is pulled into the N23 shell.
An ``{% extends %}`` of ``account/`` or ``admin/`` under ``n23/`` is the
N26 account shell or Django admin, so the file is not scanned. A
commented extends, or one inside ``{% verbatim %}``, is not the page.
``gyrinx/templates/500.html`` loads stock Bootstrap from a CDN. There
``.text-muted`` is the deprecated body-secondary colour and
``.text-secondary`` is the theme colour; the screen sheet's dark-mode
restyle is not on that page.

``n23/core/templates/core/debug/design_system.html`` writes the word
``text-muted`` inside ``<del class="text-secondary">``. That is prose,
not a class token. ``scripts/lint_templates.py`` matches a double-quoted
``text-muted`` and stays unwired.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding
from rule_checks_html_class import in_template_block, iter_class_values

ID = "muted-class"

# These trees render with the screen stylesheet. text-secondary there is
# the de-emphasis utility the design system names.
TEMPLATE_ROOTS = (
    Path("n23"),
    Path("gyrinx/templates/cotton"),
    Path("gyrinx/templates/platform/includes"),
    Path("gyrinx/pages/templates/pages"),
)
# Same lexer as gallery-extends: a tag does not cross a line, and the
# leftmost delimiter wins. account/ is the N26 shell. admin/ is Django
# admin. Neither is the screen sheet.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")
_EXTENDS_NAME = re.compile(r"""^extends\s+["']([^"']+)""")
WHY = "De-emphasised text is text-secondary."
# An exact class token. } closes a {% %} tag, so {% else %}text-muted and
# {% if %}text-muted{% endif %} still emit the class. A comma splits a
# yesno list, so {{ q|yesno:'text-secondary,text-muted' }} and a third
# alternative still emit the class. text-muted{{ extra }} is one token.
# A quote counts: {{ 'text-muted' }} still emits the class.
_MUTED = re.compile(r"""(?:^|[\s"'\},])(text-muted)(?![\w-])(?!\{\{)""")
_OUTPUT = re.compile(r"\{\{.*?\}\}")


def run(root: Path) -> list[Finding]:
    """Return one Finding per ``text-muted`` class token in an HTML tag."""
    findings = []
    for directory in TEMPLATE_ROOTS:
        base = root / directory
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.html")):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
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
        for match in _MUTED.finditer(value):
            if in_template_block(value, match.start(1)):
                continue
            # {{ text_muted|yesno:'text-secondary,fw-bold' }} names a
            # variable. {{ 'text-muted' }} still emits the class.
            if _unquoted_in_output(value, match.start(1)):
                continue
            line = text.count("\n", 0, value_at + match.start(1)) + 1
            findings.append(
                Finding(
                    rule=ID,
                    path=rel,
                    line=line,
                    message=(f'class uses "text-muted"; write "text-secondary". {WHY}'),
                    severity="error",
                )
            )
    return findings
