"""Known-set for the Django ``|safe`` filter.

A call that is not in scripts/rule_checks/baseline/safe.json fails. A
baseline entry whose call is gone does not fail. Retiring a call may
leave the file larger until ``--update``. An allowlist suppression would
fail when it matched nothing; this rule does not, so removing ``|safe``
stays green. Snippet entries in scripts/rule_checks/allow/safe.json are
rejected so they are not silently ignored. Path exclusions there skip
pytest scratch templates.

``| safe`` is the same filter. ``safe_rich_text`` is not, unless ``|safe``
follows it. ``{# ... #}`` and ``{% comment %}`` are not calls. ``{% filter
safe %}`` is the same filter in tag form.

Scan roots are ``gyrinx``, ``n23``, and ``n26``. ``scripts/rule_checks/examples/``
is outside those roots.
"""

import json
import re
from collections import Counter
from pathlib import Path

from rule_checks_allow import baseline_file, load_allow, path_excluded
from rule_checks_finding import Finding

ID = "safe"

TEMPLATE_ROOTS = ("gyrinx", "n23", "n26")
EXAMPLE_PREFIX = "scripts/rule_checks/examples/"
SKIP_PARTS = {"node_modules", ".venv", "staticfiles", "__pycache__", ".git"}
# Throwaway names the cotton harness writes beside real templates. The
# directories themselves are path exclusions in allow/safe.json.
SCRATCH_PREFIXES = ("_cotton_test", "_probe")

WHY = (
    "|safe marks output as trusted HTML and skips auto-escaping. "
    "Use safe_rich_text, which returns a safe string, leave the value "
    "auto-escaped, or add the call to "
    f"scripts/rule_checks/baseline/{ID}.json."
)

_COMMENT_BLOCK = re.compile(
    r"\{%\s*comment\s*%\}.*?\{%\s*endcomment\s*%\}",
    re.DOTALL,
)
# Django's {# #} is single-line. A newline makes it text, not a comment.
_HASH_COMMENT = re.compile(r"\{#.*?#\}")
_PIPE = re.compile(r"\|\s*safe\b")
_FILTER_TAG = re.compile(r"\{%-?\s*filter\s+safe\b.*?-?%\}", re.DOTALL)


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _blank(match: re.Match) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def _visible(text: str) -> str:
    """Comments become spaces so line numbers stay aligned with the file."""
    text = _COMMENT_BLOCK.sub(_blank, text)
    return _HASH_COMMENT.sub(_blank, text)


def _normalize(expr: str) -> str:
    collapsed = re.sub(r"\s+", " ", expr).strip()
    return re.sub(r"\s*\|\s*", "|", collapsed)


def _enclosing(text: str, start: int, end: int) -> str | None:
    """The ``{{ }}`` or ``{% %}`` that contains the match, if it is a filter."""
    var = text.rfind("{{", 0, start)
    tag = text.rfind("{%", 0, start)
    open_at = max(var, tag)
    if open_at < 0:
        return None
    if var >= tag:
        close = text.find("}}", open_at + 2)
        closer = 2
    else:
        close = text.find("%}", open_at + 2)
        closer = 2
    if close < end:
        return None
    return _normalize(text[open_at : close + closer])


def _expressions(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for match in _PIPE.finditer(text):
        expr = _enclosing(text, match.start(), match.end())
        if expr is not None:
            found.append((match.start(), expr))
    for match in _FILTER_TAG.finditer(text):
        found.append((match.start(), _normalize(match.group(0))))
    found.sort()
    return found


def _load_entries(root: Path):
    try:
        entries = load_allow(root, ID)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [], [_finding(f"scripts/rule_checks/allow/{ID}.json", None, str(exc))]
    findings = [
        _finding(
            f"scripts/rule_checks/allow/{ID}.json",
            None,
            (
                f"snippet suppression for {entry.path} is not applied; "
                "known-set calls belong in the baseline"
            ),
        )
        for entry in entries
        if entry.snippet or entry.violation
    ]
    return entries, findings


def _scratch(path: Path) -> bool:
    return path.name.startswith(SCRATCH_PREFIXES)


def _templates(root: Path, entries):
    for name in TEMPLATE_ROOTS:
        base = root / name
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.html")):
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            rel = _rel(root, path)
            if rel.startswith(EXAMPLE_PREFIX) or path_excluded(rel, entries):
                continue
            if _scratch(path):
                continue
            yield rel, path


def _collect(root: Path, entries) -> list[tuple[str, str, int, str]]:
    sites = []
    for rel, path in _templates(root, entries):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            # A cotton test deleted its scratch template between the glob
            # and this read. Named scratch is skipped; this covers the rest.
            continue
        visible = _visible(text)
        for index, expr in _expressions(visible):
            line = visible.count("\n", 0, index) + 1
            sites.append((f"{rel} {expr}", rel, line, expr))
    return sites


def _load_baseline(root: Path):
    path = baseline_file(root, ID)
    rel = _rel(root, path)
    if not path.is_file():
        return Counter(), [
            _finding(rel, None, "missing baseline; pass --update to create it")
        ]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return Counter(), [_finding(rel, None, str(exc))]
    if not isinstance(data, dict) or data.get("policy") != "known-set":
        return Counter(), [
            _finding(
                rel,
                None,
                'baseline must be an object with "policy": "known-set"',
            )
        ]
    sites = data.get("sites")
    if not isinstance(sites, list) or any(
        not isinstance(item, str) or not item.strip() for item in sites
    ):
        return Counter(), [
            _finding(rel, None, '"sites" must be a list of non-empty strings')
        ]
    return Counter(sites), []


def _write_baseline(root: Path, sites: list[tuple[str, str, int, str]]) -> None:
    path = baseline_file(root, ID)
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = sorted(site[0] for site in sites)
    payload = {"policy": "known-set", "sites": keys}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"baseline written: {_rel(root, path)} ({len(keys)} sites)")


def _new_findings(sites, recorded: Counter) -> list[Finding]:
    seen: Counter = Counter()
    findings = []
    for key, rel, line, expr in sites:
        seen[key] += 1
        if seen[key] <= recorded.get(key, 0):
            continue
        findings.append(_finding(rel, line, f"{expr}: {WHY}"))
    return findings


def run(root: Path, *, update: bool = False) -> list[Finding]:
    """Return one Finding per ``|safe`` call the known-set does not allow."""
    run.site_count = None
    entries, findings = _load_entries(root)
    if findings:
        return findings
    sites = _collect(root, entries)
    run.site_count = len(sites)
    if update:
        _write_baseline(root, sites)
        return []
    recorded, findings = _load_baseline(root)
    if findings:
        return findings
    return _new_findings(sites, recorded)
