"""Bootstrap Icons classes are one hyphenated token.

``class="bi-pencil"`` is the icon. ``class="bi bi-pencil"`` is the old
two-class form. The class-attribute scan is
``scripts/rule_checks/html_class.py``: prose, ``<code>``, ``{# #}``,
``{% comment %}``, and HTML comments are not a ``class`` attribute.
``{% verbatim %}`` is rendered text, so a class there still fails.
A ``bi bi-`` inside ``{% %}`` is not a class token. ``{{ }}`` is output,
so a literal there still fails.

Scan ``*.html`` under ``gyrinx/``, ``n23/``, and ``n26/``.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding
from rule_checks_html_class import in_template_block, iter_class_values

ID = "icon-class"

TEMPLATE_ROOTS = (
    Path("gyrinx"),
    Path("n23"),
    Path("n26"),
)
WHY = "The icon is the hyphenated class."
# A whole class token "bi" followed by a "bi-…" token. "bi-pencil" and
# "col-bi" do not match. A quote counts: {{ 'bi bi-pencil' }} still emits
# the two classes. A same-line {{ }} may finish the icon name.
_BAD = re.compile(r"""(?:^|[\s"'])(bi\s+bi-[\w-]*(?:\{\{.*?\}\})?)""")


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
    findings = []
    for value_at, value in iter_class_values(text):
        for match in _BAD.finditer(value):
            # {% %} is logic. A "bi bi-…" string there is not a class token.
            # {{ }} is output, so a literal in the attribute still fails.
            if in_template_block(value, match.start(1)):
                continue
            snippet = re.sub(r"\s+", " ", match.group(1)).strip()
            hyphenated = re.sub(r"^bi\s+", "", snippet)
            line = text.count("\n", 0, value_at + match.start(1)) + 1
            findings.append(
                Finding(
                    rule=ID,
                    path=rel,
                    line=line,
                    message=(f'class uses "{snippet}"; write "{hyphenated}". {WHY}'),
                    severity="error",
                )
            )
    return findings
