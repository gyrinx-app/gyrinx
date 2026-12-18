"""Gallery demo bodies are fragments the component page includes.

``designsystem/_demo.html`` renders ``{% include demo.template_name %}``.
``{% extends %}`` in that file replaces the include with the extended
page, so the body is not a fragment a call site can paste. The same
include renders ``demos/refinement/``.

The scan follows Django's lexer. A tag does not cross a line.
``{% verbatim %}`` (including a name) turns the inside into text until
the matching closer. ``{# #}`` and ``{{ }}`` are not block tags. A
``{# #}`` that contains ``{% comment %}`` does not open a block.
``{% comment %}`` through the exact tag ``{% endcomment %}`` is text,
including a note on the comment tag. ``{% endcomment example %}`` does
not close it. The first word of the tag is the command, so
``{% extends %}`` inside a quoted argument belongs to the outer tag
when the lexer stops at the first ``%}``.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "gallery-extends"

DEMOS = Path("n26/designsystem/templates/designsystem/demos")

# Django's lexer, without DOTALL: a tag or {# #} comment does not cross a
# newline, and the leftmost delimiter wins. That keeps {# {% comment %} #}
# a comment instead of the start of a block.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _finding(path: str, line: int, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _command(content: str) -> str:
    return content.split(None, 1)[0] if content else ""


def _extends_lines(text: str) -> list[int]:
    lines: list[int] = []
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
        word = _command(content)
        if in_comment:
            # skip_past("endcomment") compares the whole tag contents.
            if content == "endcomment":
                in_comment = False
            continue
        if word == "comment":
            in_comment = True
            continue
        if word != "extends":
            continue
        lines.append(text.count("\n", 0, match.start()) + 1)
    return lines


def run(root: Path) -> list[Finding]:
    demos = root / DEMOS
    if not demos.is_dir():
        return []
    findings: list[Finding] = []
    for path in sorted(demos.rglob("*.html")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        rel = _rel(root, path)
        for line in _extends_lines(text):
            findings.append(
                _finding(
                    rel,
                    line,
                    "{% extends %} replaces the gallery include with a full page",
                )
            )
    return findings
