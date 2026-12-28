"""N26 reverses an N23 URL only for account or site concerns.

``n26/AGENTS.md`` lets N26 templates reverse a platform URL for supporter
badges, account home, notifications, dice, banners and impersonation. An
N23 gang, list, campaign or content route would couple the editions.
``lint-imports`` does not see URL names. Test modules are ignored. This
module does not import Django.
"""

import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "n26-n23-routes"

SCAN_ROOT = Path("n26")
SKIP_PARTS = {"migrations", "tests", "__pycache__", "static", "frontend"}
NAME = re.compile(r"""['"]((?:core|content):[A-Za-z0-9_.:-]+)['"]""")

# Account and site destinations named in n26/AGENTS.md, plus the matching
# banner click, landing page, and rich-text upload routes those screens use.
ALLOWED = frozenset(
    {
        "core:account_home",
        "core:dice",
        "core:dismiss-banner",
        "core:impersonate-start",
        "core:impersonate-stop",
        "core:index",
        "core:notifications",
        "core:tinymce-upload",
        "core:track-banner-click",
    }
)

MESSAGE = (
    "N26 may reverse an N23 URL only for account or site concerns. "
    "Use an N26 route for edition pages"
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


def _scan_file(path: Path, rel: str) -> list[Finding]:
    findings = []
    for number, line in enumerate(path.read_text().splitlines(), start=1):
        for match in NAME.finditer(line):
            name = match.group(1)
            if name not in ALLOWED:
                findings.append(_finding(rel, number, f"{MESSAGE}: {name}"))
    return findings


def run(root: Path) -> list[Finding]:
    """Return one finding per disallowed N23 URL name under n26/."""
    findings: list[Finding] = []
    base = root / SCAN_ROOT
    if not base.is_dir():
        return findings
    for path in sorted(base.rglob("*")):
        if path.suffix not in {".py", ".html"}:
            continue
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        if _is_test(path):
            continue
        rel = path.relative_to(root).as_posix()
        findings.extend(_scan_file(path, rel))
    return findings
