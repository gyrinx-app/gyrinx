"""Django ``{# #}`` comments stay on one line and close.

The template lexer matches ``{#.*?#}`` without crossing a newline. A
``{#`` with no ``#}`` later in the file, or whose next ``#}`` is on a
later line, is not a comment: Django renders that text into the page.
Longer notes use ``{% comment %}``.

A ``{#`` inside ``{% comment %}`` does not render, so it is not a match.
The closer is the exact tag ``{% endcomment %}``. ``{% endcomment extra %}``
does not close the block. ``{# #}`` does not open it, even when it
contains the words ``{% comment %}``. Neither does ``{{ "{% comment %}" }}``.
A ``{#`` inside ``{{ }}`` or ``{% %}`` is not an opener. ``{% verbatim %}``
is text, so a ``{#`` there still fails.

djlint D058 reports a cross-line span in the templates it lints, and
skips a ``{#`` with no ``#}``. This rule reports that unclosed opener in
``*.html`` under ``gyrinx/``, ``n23/``, and ``n26/``. The cross-line span
is reported only under ``gyrinx/templates/cotton/`` and
``n26/core/templates/cotton/``, which djlint excludes.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "hash-comment"

# D058 skips a {# with no #}, including in the templates it lints.
TEMPLATE_ROOTS = (
    Path("gyrinx"),
    Path("n23"),
    Path("n26"),
)
# djlint's extend_exclude. A cross-line comment here still renders, and
# D058 does not see these files.
COTTON_PREFIXES = (
    "gyrinx/templates/cotton/",
    "n26/core/templates/cotton/",
)
WHY_SPAN = (
    "{# #} crosses a newline, so Django renders it as page text. Use {% comment %}."
)
WHY_OPEN = "{# has no closing #}, so Django renders it as page text. Use {% comment %}."
# Same lexer as the safe rule: a tag, variable, or {# #} does not cross
# a newline. The variable alternative comes before a search could treat
# {% comment %} inside {{ }} as a tag.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")


def run(root: Path) -> list[Finding]:
    """Return one Finding per live ``{#`` that Django will not hide."""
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


def _command(content: str) -> str:
    return content.split(None, 1)[0] if content else ""


def _blocks(text: str) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Comment interiors and verbatim interiors. Offsets stay in ``text``.

    ``{% verbatim %}`` is raw text until its closer, so a comment tag
    inside it does not open a block, and a ``{{ }}`` or ``{% %}`` there
    does not cover a ``{#``. A ``{# #}`` comment and a ``{{ }}`` variable
    are skipped, so ``{% comment %}`` inside either does not open a
    block. The closer is the exact tag ``{% endcomment %}``. An unclosed
    verbatim block runs to the end of the file.
    """
    bodies: list[tuple[int, int]] = []
    verbatim_bodies: list[tuple[int, int]] = []
    in_comment = False
    body_start = 0
    verbatim_end: str | None = None
    verbatim_start = 0
    for match in _TOKEN.finditer(text):
        token = match.group(0)
        if token.startswith(("{#", "{{")):
            continue
        content = token[2:-2].strip()
        if verbatim_end is not None:
            if content == verbatim_end:
                verbatim_bodies.append((verbatim_start, match.start()))
                verbatim_end = None
            continue
        if content[:9] in ("verbatim", "verbatim "):
            verbatim_end = "end" + content
            verbatim_start = match.end()
            continue
        if in_comment:
            # skip_past("endcomment") compares the whole tag contents.
            if content == "endcomment":
                bodies.append((body_start, match.start()))
                in_comment = False
            continue
        if _command(content) == "comment":
            in_comment = True
            body_start = match.end()
    if verbatim_end is not None:
        verbatim_bodies.append((verbatim_start, len(text)))
    return bodies, verbatim_bodies


def _inside(bodies: list[tuple[int, int]], index: int) -> bool:
    return any(start <= index < end for start, end in bodies)


def _covered(spans: list[tuple[int, int]], index: int) -> bool:
    """True when ``index`` sits inside a tag, not on its opener."""
    return any(start < index < end for start, end in spans)


def _findings(rel: str, text: str) -> list[Finding]:
    bodies, verbatim_bodies = _blocks(text)
    spans = [(match.start(), match.end()) for match in _TOKEN.finditer(text)]
    cotton = rel.startswith(COTTON_PREFIXES)
    findings = []
    start = 0
    while True:
        open_at = text.find("{#", start)
        if open_at < 0:
            return findings
        start = open_at + 2
        # A tag inside verbatim is text, so it does not hide the opener.
        if _inside(bodies, open_at) or (
            not _inside(verbatim_bodies, open_at) and _covered(spans, open_at)
        ):
            continue
        close_at = text.find("#}", open_at + 2)
        if close_at < 0:
            message = WHY_OPEN
        elif cotton and "\n" in text[open_at + 2 : close_at]:
            message = WHY_SPAN
        else:
            continue
        line = text.count("\n", 0, open_at) + 1
        findings.append(
            Finding(
                rule=ID,
                path=rel,
                line=line,
                message=message,
                severity="error",
            )
        )
