"""Gallery demo metadata is a leading run of ``{# key: value #}`` comments.

``n26/designsystem/demos.py`` reads ``title``, ``note``, and ``layout``,
skipping blank lines, and stops on the first line that does not match.
A typo drops that key and any later metadata, and the comment is shown
as the demo source.

The scan keeps going through a ``{# ... #}`` line, including one that is
not ``key: value``. The first line that is not a ``{# ... #}`` comment
ends the run, so ``{# djlint:off #}`` in the body is not a key. A
``{# key: value #}`` whose key is not ``title``, ``note``, or ``layout``
fails.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "gallery-meta"

DEMOS = Path("n26/designsystem/templates/designsystem/demos")

# Same pattern as n26/designsystem/demos.py _META.
_KNOWN = re.compile(r"^\{#\s*(title|note|layout)\s*:\s*(.*?)\s*#\}\s*$")
_KEYED = re.compile(r"^\{#\s*(.+?)\s*:\s*(.*?)\s*#\}\s*$")
_HASH = re.compile(r"^\{#.*?#\}$")


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _finding(path: str, line: int, key: str) -> Finding:
    return Finding(
        rule=ID,
        path=path,
        line=line,
        message=(
            f"unknown metadata key {key!r}; demos.py stops the run here "
            "and drops later title, note, and layout"
        ),
        severity="error",
    )


def _unknown_keys(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or _KNOWN.fullmatch(stripped):
            continue
        keyed = _KEYED.fullmatch(stripped)
        if keyed:
            found.append((number, keyed.group(1).strip()))
            continue
        if _HASH.fullmatch(stripped):
            continue
        break
    return found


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
        findings.extend(_finding(rel, line, key) for line, key in _unknown_keys(text))
    return findings
