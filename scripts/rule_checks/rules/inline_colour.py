"""Hardcoded colours are never used. Inline ``color``, ``background``,
and ``background-color`` follow that rule.

``docs/DESIGN-SYSTEM.md`` says hardcoded colours are never used: SCSS
vars or Bootstrap classes. A gang, campaign, or palette colour that
arrives as a Django template variable is data, not a hardcoded colour,
so a declaration whose value contains ``{{`` stays. ``{% %}`` is not a
variable: a hex inside a branch is still a hardcoded colour.

The style-attribute scan is ``scripts/rule_checks/html_class.py``.
Prose, ``<code>``, ``{# #}``, ``{% comment %}``, and HTML comments are
not that attribute. ``{% verbatim %}`` is rendered text, so a style
there still fails. ``background-image``, ``border-color``, ``font-size``,
``margin``, and ``padding`` are other properties. The unwired
``scripts/lint_templates.py`` warning matches those too, and a scan of
the screen-sheet trees finds widths, progress bars, ``display: none``,
and layout that would make that broader check noisy.

Scan ``*.html`` where ``core/css/screen.css`` is the sheet: ``n23/``,
``gyrinx/templates/cotton/``, ``gyrinx/templates/platform/includes/``,
and ``gyrinx/pages/templates/pages/``. ``n26/`` is Tailwind and is not
scanned. An ``{% extends %}`` of ``account/`` or ``admin/`` under
``n23/`` is the N26 account shell or Django admin, so the file is not
scanned. A commented extends, or one inside ``{% verbatim %}``, is not
the page. ``gyrinx/templates/500.html`` loads stock Bootstrap from a
CDN and is not scanned.

``n23/core/templates/core/debug/print_lab.html`` paints the classic
print-sheet paper ``#565257``. ``print_lab_sheet.html`` paints the
print-sheet error ink ``#f4ece7``. Those debug previews are the print
theme, not the product UI, so those two files are not scanned.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding
from rule_checks_html_class import iter_style_values

ID = "inline-colour"

# These trees render with the screen stylesheet. Hardcoded colours
# there belong in SCSS or a Bootstrap class.
TEMPLATE_ROOTS = (
    Path("n23"),
    Path("gyrinx/templates/cotton"),
    Path("gyrinx/templates/platform/includes"),
    Path("gyrinx/pages/templates/pages"),
)
# Debug print previews. The hex values are the classic sheet paper and
# ink, not a Bootstrap UI colour.
_SKIP = frozenset(
    {
        "n23/core/templates/core/debug/print_lab.html",
        "n23/core/templates/core/debug/print_lab_sheet.html",
    }
)
# Same lexer as gallery-extends: a tag does not cross a line, and the
# leftmost delimiter wins. account/ is the N26 shell. admin/ is Django
# admin. Neither is the screen sheet.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")
_EXTENDS_NAME = re.compile(r"""^extends\s+["']([^"']+)""")
WHY = "Hardcoded colours are never used."
# Longer names first so background-color is not read as background.
# %} closes a {% %} tag, so {% if pale %}color: #666 still declares it.
_DECL = re.compile(
    r"(?:^|;|%\})\s*(background-color|background|color)\s*:\s*([^;]*)",
    re.IGNORECASE,
)
_OUTPUT = re.compile(r"\{\{.*?\}\}")
_KEYWORDS = frozenset(
    {
        "inherit",
        "initial",
        "unset",
        "revert",
        "revert-layer",
        "transparent",
        "currentcolor",
        "none",
    }
)
_VAR = re.compile(r"^var\(\s*--[\w-]+\s*\)$", re.IGNORECASE)


def run(root: Path) -> list[Finding]:
    """Return one Finding per hardcoded inline colour declaration."""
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


def _allowed(value: str) -> bool:
    """True when the declaration is data, a token, or a non-colour keyword."""
    stripped = " ".join(value.split())
    if not stripped:
        return True
    if _OUTPUT.search(stripped):
        return True
    lowered = stripped.lower()
    if lowered.endswith("!important"):
        lowered = lowered[: -len("!important")].strip()
        stripped = stripped[: -len("!important")].strip()
    if lowered in _KEYWORDS:
        return True
    return bool(_VAR.match(stripped))


def _findings(rel: str, text: str) -> list[Finding]:
    findings = []
    for value_at, value in iter_style_values(text):
        for match in _DECL.finditer(value):
            prop = match.group(1)
            declared = match.group(2)
            if _allowed(declared):
                continue
            line = text.count("\n", 0, value_at + match.start(1)) + 1
            findings.append(
                Finding(
                    rule=ID,
                    path=rel,
                    line=line,
                    message=(
                        f'style uses hardcoded "{prop.lower()}"; '
                        "use a Bootstrap class or a template variable. "
                        f"{WHY}"
                    ),
                    severity="error",
                )
            )
    return findings
