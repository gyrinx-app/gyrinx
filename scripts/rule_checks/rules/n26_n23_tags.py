"""N26 loads an N23 tag library only by mistake.

``n26/AGENTS.md`` lets N26 templates load a platform tag library for
account or site concerns. ``custom_tags`` and ``color_tags`` are N23
libraries. ``custom_tags`` re-exports the platform tags, so a copied
N23 ``{% load custom_tags %}`` still renders and couples the editions.
``lint-imports`` does not see template loads. Test modules are ignored.
This module does not import Django.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "n26-n23-tags"

SCAN_ROOT = Path("n26")
SKIP_PARTS = {"migrations", "tests", "__pycache__", "static", "frontend"}
LOAD = re.compile(r"\{%-?\s*load\s+([^%]*?)-?%\}")
N23_LIBRARIES = frozenset({"custom_tags", "color_tags"})

MESSAGE = (
    "N26 may load a platform tag library only for account or site concerns. "
    "Do not load an N23 library"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _is_test(path: Path) -> bool:
    name = path.name
    return (
        "tests" in path.parts
        or name.startswith("test_")
        or name.endswith("_tests.py")
        or name == "tests.py"
    )


def _libraries(payload: str) -> list[str]:
    tokens = payload.split()
    if "from" in tokens:
        index = tokens.index("from")
        if index + 1 < len(tokens):
            return [tokens[index + 1]]
        return []
    return tokens


def _scan_file(path: Path, rel: str) -> list[Finding]:
    findings = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        for match in LOAD.finditer(line):
            for name in _libraries(match.group(1)):
                if name in N23_LIBRARIES:
                    findings.append(_finding(rel, number, f"{MESSAGE}: {name}"))
    return findings


def run(root: Path) -> list[Finding]:
    """Return one finding per N23 tag library loaded under n26/."""
    findings: list[Finding] = []
    base = root / SCAN_ROOT
    if not base.is_dir():
        return findings
    for path in sorted(base.rglob("*.html")):
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        if _is_test(path):
            continue
        rel = path.relative_to(root).as_posix()
        findings.extend(_scan_file(path, rel))
    return findings
