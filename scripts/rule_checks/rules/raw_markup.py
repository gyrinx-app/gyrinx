"""Raw-markup ceiling.

A count above scripts/rule_checks/baseline/raw-markup.json fails. A count
below it fails until ``--update`` rewrites the file. The hook and CI do not
pass ``--update``.

Scan roots are ``gyrinx`` and ``n23``. ``scripts/rule_checks/examples/`` is
outside those roots; the walk skips it anyway so a wider root cannot count
fixtures. Path exclusions live in scripts/rule_checks/allow/raw-markup.json.
"""

import json
import re
from pathlib import Path

from rule_checks_allow import Allow, baseline_file, load_allow, path_excluded
from rule_checks_finding import Finding

ID = "raw-markup"

# Hand-written Bootstrap. The cotton component is the replacement.
PATTERNS = {
    "btn": r'class="[^"]*\bbtn btn-',
    "badge": r'class="[^"]*\bbadge[^"]*\btext-bg-',
    "alert": r'class="[^"]*\balert alert-',
    "border-rounded": r'class="[^"]*\bborder rounded',
    "invalid-feedback": r"invalid-feedback",
    "include-form_field": r"includes/form_field\.html",
    "include-back": r"includes/back\.html",
    "include-cancel": r"includes/cancel\.html",
}

TEMPLATE_ROOTS = ("gyrinx", "n23")
EXAMPLE_PREFIX = "scripts/rule_checks/examples/"


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _finding(path: str, message: str) -> Finding:
    return Finding(
        rule=ID,
        path=path,
        line=None,
        message=message,
        severity="error",
    )


def _load_entries(root: Path) -> tuple[list[Allow], list[Finding]]:
    try:
        entries = load_allow(root, ID)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [], [_finding(f"scripts/rule_checks/allow/{ID}.json", str(exc))]
    findings = [
        _finding(
            f"scripts/rule_checks/allow/{ID}.json",
            f"snippet suppression for {entry.path} is not applied by this ceiling",
        )
        for entry in entries
        if entry.snippet or entry.violation
    ]
    return entries, findings


def templates(root: Path, entries: list[Allow]):
    for name in TEMPLATE_ROOTS:
        base = root / name
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.html")):
            rel = _rel(root, path)
            if rel.startswith(EXAMPLE_PREFIX) or path_excluded(rel, entries):
                continue
            yield rel, path


def scan(root: Path, entries: list[Allow]):
    counts = {key: 0 for key in PATTERNS}
    sites = {key: [] for key in PATTERNS}
    compiled = {key: re.compile(pattern) for key, pattern in PATTERNS.items()}
    for rel, path in templates(root, entries):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            # A concurrent test deleted its scratch template between the glob
            # and this read. Known harnesses are excluded; this keeps the walk
            # from crashing on any future one.
            continue
        for line_number, line in enumerate(text.splitlines(), 1):
            for key, pattern in compiled.items():
                found = len(pattern.findall(line))
                if found:
                    counts[key] += found
                    sites[key].append(f"{rel}:{line_number}")
    return counts, sites


def list_sites(root: Path, pattern: str) -> list[str]:
    if pattern not in PATTERNS:
        known = ", ".join(sorted(PATTERNS))
        raise ValueError(f"unknown pattern {pattern} (known: {known})")
    entries, findings = _load_entries(root)
    if findings:
        raise ValueError(findings[0].message)
    _counts, sites = scan(root, entries)
    return sites[pattern]


def run(root: Path, *, update: bool = False) -> list[Finding]:
    """Return one Finding per pattern whose count differs from the ceiling."""
    run.site_count = None
    entries, findings = _load_entries(root)
    if findings:
        return findings
    counts, _sites = scan(root, entries)
    # The runner prints this when the ceiling holds.
    run.site_count = sum(counts.values())
    baseline = baseline_file(root, ID)

    if update:
        baseline.parent.mkdir(parents=True, exist_ok=True)
        baseline.write_text(json.dumps(counts, indent=2, sort_keys=True) + "\n")
        print(f"baseline written: {_rel(root, baseline)}")
        for key in sorted(counts):
            print(f"  {key:<20} {counts[key]}")
        return []

    if not baseline.is_file():
        return [
            _finding(
                _rel(root, baseline),
                "missing baseline; pass --update to create it",
            )
        ]
    try:
        recorded = json.loads(baseline.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [_finding(_rel(root, baseline), str(exc))]
    if not isinstance(recorded, dict):
        return [_finding(_rel(root, baseline), "baseline must be an object")]

    differed: list[Finding] = []
    for key in sorted(PATTERNS):
        now = counts[key]
        was = recorded.get(key, 0)
        if isinstance(was, bool) or not isinstance(was, int):
            differed.append(
                _finding(_rel(root, baseline), f"{key} baseline is not an integer")
            )
            continue
        if now == was:
            continue
        if now > was:
            message = (
                f"{key} {was} -> {now} (+{now - was}); "
                f"python scripts/rule_checks.py {ID} --list {key}"
            )
        else:
            message = (
                f"{key} {was} -> {now} (-{was - now}); "
                f"python scripts/rule_checks.py {ID} --update"
            )
        differed.append(_finding(_rel(root, baseline), message))
    return differed
