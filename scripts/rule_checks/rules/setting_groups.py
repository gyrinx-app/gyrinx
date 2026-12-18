"""Each ``@setting_group`` model is imported from the models package.

The decorator registers the class in ``SETTING_GROUPS`` when the class
statement runs. Django loads ``n26.core.models``, so that happens when
``n26/core/models/__init__.py`` imports the class by name. ``__all__``
does not execute the class, and nothing star-imports the package.
Another name from the same module does execute it; the package still
imports each class, and that name is what this check requires.

A decorator counts when its name or attribute is ``setting_group``,
bare or called. This module does not import Django.
"""

import ast
from dataclasses import dataclass
from pathlib import Path

from rule_checks_finding import Finding

ID = "setting-groups"

MODELS = Path("n26/core/models")
INIT = MODELS / "__init__.py"
PACKAGE = "n26.core.models"
_DECORATOR = "setting_group"


@dataclass(frozen=True)
class _Group:
    name: str
    module: str
    path: str
    line: int


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _read(path: Path, root: Path) -> ast.AST | Finding:
    rel = path.relative_to(root).as_posix()
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=rel)
    except (OSError, SyntaxError, UnicodeError) as exc:
        return _finding(rel, None, f"cannot read: {exc}")


def _decorated(node: ast.expr) -> bool:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id == _DECORATOR
    if isinstance(target, ast.Attribute):
        return target.attr == _DECORATOR
    return False


def _module_name(rel: Path) -> str:
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join([PACKAGE, *parts]) if parts else PACKAGE


def _resolve_from(node: ast.ImportFrom) -> str | None:
    if node.level == 0:
        return node.module
    anchor = PACKAGE.split(".")
    drop = node.level - 1
    if drop > len(anchor):
        return None
    parts = anchor[: len(anchor) - drop]
    if node.module:
        parts.extend(node.module.split("."))
    return ".".join(parts)


def _imported(tree: ast.AST) -> set[tuple[str, str]]:
    found: set[tuple[str, str]] = set()
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom):
            continue
        module = _resolve_from(node)
        if module is None:
            continue
        for alias in node.names:
            if alias.name == "*":
                continue
            found.add((module, alias.name))
    return found


def _groups(root: Path) -> tuple[list[_Group], list[Finding]]:
    directory = root / MODELS
    groups: list[_Group] = []
    findings: list[Finding] = []
    for path in sorted(directory.rglob("*.py")):
        if not path.is_file() or path.relative_to(root) == INIT:
            continue
        parsed = _read(path, root)
        if isinstance(parsed, Finding):
            findings.append(parsed)
            continue
        module = _module_name(path.relative_to(directory))
        rel = path.relative_to(root).as_posix()
        for node in parsed.body:
            if isinstance(node, ast.ClassDef) and any(
                _decorated(item) for item in node.decorator_list
            ):
                groups.append(_Group(node.name, module, rel, node.lineno))
    return groups, findings


def _missing(group: _Group, *, init_missing: bool) -> Finding:
    init = INIT.as_posix()
    if init_missing:
        detail = f"{init} is missing"
        fix = f"Import it from {group.module}"
    else:
        detail = f"{init} does not import it from {group.module}"
        fix = "Add that import"
    return _finding(
        group.path,
        group.line,
        f"{group.name} is decorated with @setting_group but {detail}. "
        f"{fix} so the decorator runs when Django loads the models package "
        "and the group is registered in SETTING_GROUPS",
    )


def run(root: Path) -> list[Finding]:
    directory = root / MODELS
    if not directory.is_dir():
        return []
    groups, findings = _groups(root)
    if not groups:
        return findings
    init_path = root / INIT
    if not init_path.is_file():
        return [*findings, *[_missing(group, init_missing=True) for group in groups]]
    parsed = _read(init_path, root)
    if isinstance(parsed, Finding):
        return [*findings, parsed]
    imported = _imported(parsed)
    findings.extend(
        _missing(group, init_missing=False)
        for group in groups
        if (group.module, group.name) not in imported
    )
    return findings
