"""Django ``{# #}`` comments stay on one line in Cotton component files.

The template lexer matches ``{#.*?#}`` without crossing a newline. A
``{#`` whose next ``#}`` is on a later line is not a comment: the
delimiters and the text between them render into the page. Longer notes
use ``{% comment %}``.

A span inside ``{% comment %}`` does not render, so it is not a match.
``{# #}`` does not open that block, even when it contains the words
``{% comment %}``. Neither does ``{{ "{% comment %}" }}``: that is a
variable, so the quoted tag is text. ``{% verbatim %}`` is text, so a
span there still fails. A ``{#`` with no ``#}`` later in the file is
not a match.

djlint D058 reports the live span in the templates it lints. These two
directories are excluded from djlint, because a trailing newline there
is emitted as a space, so this rule reads them.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "hash-comment"

# djlint's extend_exclude. A multiline comment here still renders.
COTTON_DIRS = (
    Path("gyrinx") / "templates" / "cotton",
    Path("n26") / "core" / "templates" / "cotton",
)
WHY = "{# #} crosses a newline, so Django renders it as page text. Use {% comment %}."
# Same lexer as the safe rule: a tag, variable, or {# #} does not cross
# a newline. The variable alternative comes before a search could treat
# {% comment %} inside {{ }} as a tag.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")


def run(root: Path) -> list[Finding]:
    """Return one Finding per ``{#`` whose closer is on a later line."""
    findings = []
    for directory in COTTON_DIRS:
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


def _tag_body(token: str) -> str:
    """Inside of a ``{% %}`` tag, without whitespace-control dashes."""
    return token[2:-2].strip().strip("-").strip()


def _comment_bodies(text: str) -> list[tuple[int, int]]:
    """Interiors of ``{% comment %}`` blocks. Offsets stay in ``text``.

    ``{% verbatim %}`` is raw text until its closer, so a comment tag
    inside it does not open a block. A ``{# #}`` comment and a ``{{ }}``
    variable are skipped, so ``{% comment %}`` inside either does not
    open a block.
    """
    bodies: list[tuple[int, int]] = []
    in_comment = False
    body_start = 0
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
        body = _tag_body(token)
        word = body.split(None, 1)[0] if body else ""
        if in_comment:
            if word == "endcomment":
                bodies.append((body_start, match.start()))
                in_comment = False
            continue
        if word == "comment":
            in_comment = True
            body_start = match.end()
    return bodies


def _inside(bodies: list[tuple[int, int]], index: int) -> bool:
    return any(start <= index < end for start, end in bodies)


def _findings(rel: str, text: str) -> list[Finding]:
    bodies = _comment_bodies(text)
    findings = []
    start = 0
    while True:
        open_at = text.find("{#", start)
        if open_at < 0:
            return findings
        close_at = text.find("#}", open_at + 2)
        if (
            close_at >= 0
            and "\n" in text[open_at + 2 : close_at]
            and not _inside(bodies, open_at)
        ):
            line = text.count("\n", 0, open_at) + 1
            findings.append(
                Finding(
                    rule=ID,
                    path=rel,
                    line=line,
                    message=WHY,
                    severity="error",
                )
            )
        start = open_at + 2
