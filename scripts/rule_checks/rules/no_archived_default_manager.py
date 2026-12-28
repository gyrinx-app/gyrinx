"""N26 model managers do not hide archived or staged rows by default.

``n26/core/models/AGENTS.md`` says readers opt into ``archived=False``;
it is never a default manager filter. ``n26/library/models/AGENTS.md``
says managers do not filter implicitly: ``Profile.objects.all()``
returns every pack's content, including archived rows. A default
``get_queryset`` that drops archived, staged, or out-of-pack rows makes
foreign keys and history lookups miss content a gang already holds.

Discovery surfaces call ``selectable()`` or filter ``archived=False``
themselves. A narrowing helper on the manager stays allowed. Admin
``get_queryset`` methods live outside the models packages and are not
scanned. This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "no-archived-default-manager"

SCAN_ROOTS = (
    Path("n26/core/models"),
    Path("n26/library/models"),
)
SKIP_PARTS = {
    "node_modules",
    ".venv",
    "venv",
    "staticfiles",
    "__pycache__",
    ".git",
    "migrations",
}

NARROWING = frozenset(
    {
        "unarchived",
        "live",
        "selectable",
        "in_packs",
        "in_default_pack",
        "outside_campaign_packs",
    }
)
FILTER_CALLS = frozenset({"filter", "exclude", "get"})
IMPLICIT_KEYS = frozenset({"archived", "staged"})

MESSAGE = (
    "Readers opt into archived=False. A default manager must not hide "
    "archived, staged, or out-of-pack rows"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _base_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _base_name(node.value)
    return None


def _is_manager(node: ast.ClassDef) -> bool:
    if node.name.endswith("Manager"):
        return True
    for base in node.bases:
        name = _base_name(base)
        if name == "Manager" or (name is not None and name.endswith("Manager")):
            return True
    return False


def _call_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _queryset_findings(path: str, method: ast.FunctionDef) -> list[Finding]:
    findings: list[Finding] = []
    seen: set[tuple[int, str]] = set()

    def add(line: int, detail: str) -> None:
        key = (line, detail)
        if key in seen:
            return
        seen.add(key)
        findings.append(_finding(path, line, f"{MESSAGE}: {detail}"))

    for child in ast.walk(method):
        if not isinstance(child, ast.Call):
            continue
        name = _call_name(child)
        if name in NARROWING:
            add(child.lineno, f"{method.name} calls {name}()")
            continue
        if name not in FILTER_CALLS and name != "Q":
            continue
        for keyword in child.keywords:
            if keyword.arg in IMPLICIT_KEYS:
                add(child.lineno, f"{method.name} passes {keyword.arg}=")
    return findings


def _scan_file(root: Path, path: Path) -> list[Finding]:
    rel = path.relative_to(root).as_posix()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeError) as exc:
        return [_finding(rel, None, f"cannot read {rel}: {exc}")]
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or not _is_manager(node):
            continue
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == "get_queryset":
                findings.extend(_queryset_findings(rel, item))
    return findings


def run(root: Path) -> list[Finding]:
    findings: list[Finding] = []
    for scan_root in SCAN_ROOTS:
        directory = root / scan_root
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*.py")):
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            findings.extend(_scan_file(root, path))
    return findings
