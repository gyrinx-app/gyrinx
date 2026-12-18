"""N26 Cotton components open with the comment block the gallery reads.

``n26/designsystem/introspect.py`` uses the first
``{% comment %}...{% endcomment %}`` in the file as the documentation
panel. ``{% comment "name" %}`` and ``{%- comment %}`` do not match
that pattern, so a file that opens with either has no docs. ``{% load %}``
before the block still leaves the comment first. Leading whitespace is
ignored. "This renders inline" stays with ``cotton-newline``.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "cotton-comment"

COTTON = Path("n26/core/templates/cotton")
WHY = (
    "open with {% comment %} so the gallery can read the component docs. "
    "{% load %} may come first."
)
UNCLOSED = (
    "close the opening {% comment %} with {% endcomment %} "
    "so the gallery can read the docs."
)
# Same comment the gallery reads. A name or a whitespace-control dash
# does not match introspect._COMMENT.
_OPEN = re.compile(r"\{%\s*comment\s*%\}")
_CLOSE = re.compile(r"\{%\s*endcomment\s*%\}")
# One line, like Django's lexer. {%- load %} is the same tag.
_LOAD = re.compile(r"\{%-?\s*load\b.*?%\}")


def _line(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _problem(text: str) -> tuple[int, str] | None:
    """Line and message when the file does not open with a doc comment."""
    i = 0
    n = len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        load = _LOAD.match(text, i)
        if load is None:
            break
        i = load.end()
    if i >= n:
        return 1, WHY
    opener = _OPEN.match(text, i)
    if opener is None:
        return _line(text, i), WHY
    if _CLOSE.search(text, opener.end()) is None:
        return _line(text, opener.start()), UNCLOSED
    return None


def run(root: Path) -> list[Finding]:
    """Return one Finding per component that does not open with the doc block."""
    base = root / COTTON
    if not base.is_dir():
        return []
    findings: list[Finding] = []
    for path in sorted(base.rglob("*.html")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        problem = _problem(text)
        if problem is None:
            continue
        line, message = problem
        findings.append(
            Finding(
                rule=ID,
                path=path.relative_to(root).as_posix(),
                line=line,
                message=message,
                severity="error",
            )
        )
    return findings
