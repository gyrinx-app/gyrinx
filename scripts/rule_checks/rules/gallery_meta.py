"""Gallery demo metadata is a leading run of ``{# key: value #}`` comments.

``n26/designsystem/demos.py`` reads ``title``, ``note``, and ``layout``,
skipping blank lines, and stops on the first line that does not match.
A comment that is not ``key: value``, or a key other than those three,
drops that line and any later metadata, and the comment is shown as the
demo source.

The scan keeps going through a ``{# ... #}`` line, and one that is not
``key: value`` fails. The first line that is not a ``{# ... #}`` comment
ends the run, so ``{# djlint:off #}`` in the body is not a key. A
``{# key: value #}`` whose key is not ``title``, ``note``, or ``layout``
fails. A ``layout`` value other than ``row``, ``col``, or ``full`` fails
in that same run: ``_demo.html`` applies the flex classes and the plain
canvas only for those. Omitting ``layout`` is the row default.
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
_LAYOUTS = frozenset({"row", "col", "full"})


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _key_finding(path: str, line: int, key: str) -> Finding:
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


def _layout_finding(path: str, line: int, value: str) -> Finding:
    return Finding(
        rule=ID,
        path=path,
        line=line,
        message=(
            f"layout {value!r} is not row, col, or full, so the demo canvas "
            "gets neither the flex classes nor the plain full canvas"
        ),
        severity="error",
    )


def _comment_finding(path: str, line: int) -> Finding:
    return Finding(
        rule=ID,
        path=path,
        line=line,
        message=(
            "metadata comment is not key: value; demos.py stops the run "
            "here, drops later title, note, and layout, and shows the "
            "comment in the demo source"
        ),
        severity="error",
    )


def _problems(text: str) -> list[tuple[str, int, str]]:
    found: list[tuple[str, int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        known = _KNOWN.fullmatch(stripped)
        if known:
            if known.group(1) == "layout" and known.group(2) not in _LAYOUTS:
                found.append(("layout", number, known.group(2)))
            continue
        keyed = _KEYED.fullmatch(stripped)
        if keyed:
            found.append(("key", number, keyed.group(1).strip()))
            continue
        if _HASH.fullmatch(stripped):
            found.append(("comment", number, ""))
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
        for kind, line, value in _problems(text):
            if kind == "key":
                findings.append(_key_finding(rel, line, value))
            elif kind == "layout":
                findings.append(_layout_finding(rel, line, value))
            else:
                findings.append(_comment_finding(rel, line))
    return findings
