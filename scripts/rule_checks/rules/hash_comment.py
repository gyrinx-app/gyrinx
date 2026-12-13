"""Django ``{# #}`` comments stay on one line in Cotton component files.

The template lexer matches ``{#.*?#}`` without crossing a newline. A
``{#`` whose next ``#}`` is on a later line is not a comment: the
delimiters and the text between them render into the page. Longer notes
use ``{% comment %}``.

djlint D058 reports that span in the templates it lints. These two
directories are excluded from djlint, because a trailing newline there
is emitted as a space, so this rule reads them. A ``{#`` with no ``#}``
later in the file is not a match.
"""

from pathlib import Path

from rule_checks_finding import Finding

ID = "hash-comment"

# djlint's extend_exclude. A multiline comment here still renders.
COTTON_DIRS = (
    Path("gyrinx") / "templates" / "cotton",
    Path("n26") / "core" / "templates" / "cotton",
)
WHY = "{# #} crosses a newline, so Django renders it as page text. Use {% comment %}."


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


def _findings(rel: str, text: str) -> list[Finding]:
    findings = []
    start = 0
    while True:
        open_at = text.find("{#", start)
        if open_at < 0:
            return findings
        close_at = text.find("#}", open_at + 2)
        if close_at >= 0 and "\n" in text[open_at + 2 : close_at]:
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
