"""Suppressions shared by runner rules.

A path-wide exclusion has an empty snippet and an empty violation. Snippet
entries name one call. A rule that does not apply snippet entries must fail
when one is present, rather than ignore it. Stale snippet matching belongs
to the rule that owns those calls.
"""

import json
from dataclasses import dataclass
from pathlib import Path

_FIELDS = ("path", "snippet", "violation", "reason")


@dataclass(frozen=True)
class Allow:
    """One suppression entry."""

    path: str
    snippet: str
    violation: str
    reason: str


def allow_file(root: Path, rule_id: str) -> Path:
    return root / "scripts" / "rule_checks" / "allow" / f"{rule_id}.json"


def baseline_file(root: Path, rule_id: str) -> Path:
    return root / "scripts" / "rule_checks" / "baseline" / f"{rule_id}.json"


def load_allow(root: Path, rule_id: str) -> list[Allow]:
    """Return suppressions for rule_id. A missing file means none."""
    path = allow_file(root, rule_id)
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{_rel(root, path)} must be a list")
    entries: list[Allow] = []
    for index, item in enumerate(data, 1):
        if not isinstance(item, dict) or any(field not in item for field in _FIELDS):
            fields = ", ".join(_FIELDS)
            raise ValueError(f"{_rel(root, path)} entry {index} needs {fields}")
        prefix = item["path"]
        reason = item["reason"]
        if not isinstance(prefix, str) or not prefix.strip():
            raise ValueError(f"{_rel(root, path)} entry {index} needs a path")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{_rel(root, path)} entry {index} needs a reason")
        entries.append(
            Allow(
                path=prefix,
                snippet="" if item["snippet"] is None else str(item["snippet"]),
                violation="" if item["violation"] is None else str(item["violation"]),
                reason=reason,
            )
        )
    return entries


def path_excluded(rel: str, entries: list[Allow]) -> bool:
    """Whether a path-wide exclusion covers rel.

    The match is the historical one: the path is a prefix, or it equals the
    entry with one trailing slash removed. Snippet entries are not prefixes.
    """
    for entry in entries:
        if entry.snippet or entry.violation:
            continue
        prefix = entry.path
        if rel.startswith(prefix) or rel == prefix.rstrip("/"):
            return True
    return False


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()
