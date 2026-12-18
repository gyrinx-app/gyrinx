"""Bootstrap Icons classes are one hyphenated token.

``class="bi-pencil"`` is the icon. ``class="bi bi-pencil"`` is the old
two-class form. ``bi-check-circle`` and ``bi-plus-circle`` are removed;
the icons are ``bi-check-lg`` and ``bi-plus-lg``. A longer name such as
``bi-check-circle-fill`` is a different icon. The class-attribute scan is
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
REMOVED = {
    "bi-check-circle": "bi-check-lg",
    "bi-plus-circle": "bi-plus-lg",
}
# A whole class token "bi" followed by a "bi-…" token. "bi-pencil" and
# "col-bi" do not match. A quote counts: {{ 'bi bi-pencil' }} still emits
# the two classes. } closes a {% %} tag, so {% else %}bi bi-plus-circle
# is the same pair. A same-line {{ }} may finish the icon name.
_BAD = re.compile(r"""(?:^|[\s"'\}])(bi\s+bi-[\w-]*(?:\{\{.*?\}\})?)""")
# Exact removed names. } closes a {% %} tag, so {% else %}bi-plus-circle
# still emits the class. A same-line {{ }} may finish the token.
_REMOVED = re.compile(
    r"""(?:^|[\s"'\}])"""
    r"((?:bi-check-circle|bi-plus-circle)(?![\w-])(?:\{\{.*?\}\})?)"
)


def run(root: Path) -> list[Finding]:
    """Return one Finding per old or removed icon class in an HTML tag."""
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
        hits: list[tuple[int, str]] = []
        covered: list[tuple[int, int]] = []
        for match in _BAD.finditer(value):
            # {% %} is logic. A "bi bi-…" string there is not a class token.
            # {{ }} is output, so a literal in the attribute still fails.
            if in_template_block(value, match.start(1)):
                continue
            snippet = re.sub(r"\s+", " ", match.group(1)).strip()
            hyphenated = re.sub(r"^bi\s+", "", snippet)
            hits.append((match.start(1), _message(snippet, hyphenated)))
            covered.append((match.start(1), match.end(1)))
        for match in _REMOVED.finditer(value):
            start = match.start(1)
            if in_template_block(value, start):
                continue
            # bi bi-plus-circle is already one finding. The inner token
            # would only repeat it, and would name the removed class as
            # the thing to write.
            if any(lo <= start < hi for lo, hi in covered):
                continue
            token = re.sub(r"\s+", " ", match.group(1)).strip()
            hits.append((start, _message(token, token)))
        for start, message in sorted(hits):
            line = text.count("\n", 0, value_at + start) + 1
            findings.append(
                Finding(
                    rule=ID,
                    path=rel,
                    line=line,
                    message=message,
                    severity="error",
                )
            )
    return findings


def _removed_target(token: str) -> tuple[str, str] | None:
    """(removed name, replacement plus any ``{{ }}`` suffix)."""
    for name, replacement in REMOVED.items():
        if token == name or token.startswith(name + "{{"):
            return name, replacement + token[len(name) :]
    return None


def _message(snippet: str, hyphenated: str) -> str:
    removed = _removed_target(hyphenated)
    if removed is None:
        return f'class uses "{snippet}"; write "{hyphenated}". {WHY}'
    name, replacement = removed
    if snippet == hyphenated:
        return f'class uses "{snippet}"; write "{replacement}". {name} is removed.'
    return f'class uses "{snippet}"; write "{replacement}". {WHY} {name} is removed.'
