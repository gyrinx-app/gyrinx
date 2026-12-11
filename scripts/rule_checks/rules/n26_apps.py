"""Pinned N26 app labels, and N26 core before Cotton UI.

Migrations and string model references use the labels. Django resolves app
templates in ``INSTALLED_APPS`` order, so a ``cotton/ui`` override loses when
``django_cotton_ui`` comes before ``n26.core``.

``gyrinx/settings_dev.py`` copies that list and keeps the order. This module
does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "n26-apps"

PINNED = (
    ("n26/core/apps.py", "n26.core", "n26"),
    ("n26/library/apps.py", "n26.library", "library"),
    ("n26/designsystem/apps.py", "n26.designsystem", "designsystem"),
)

SETTINGS = "gyrinx/settings.py"
CORE_APP = "n26.core"
COTTON_UI_APP = "django_cotton_ui"


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _appconfig(node: ast.ClassDef) -> bool:
    for base in node.bases:
        if isinstance(base, ast.Name) and base.id == "AppConfig":
            return True
        if isinstance(base, ast.Attribute) and base.attr == "AppConfig":
            return True
    return False


def _string_assignment(stmt: ast.stmt) -> tuple[str, str, int] | None:
    if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
        target = stmt.targets[0]
        value = stmt.value
    elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
        target = stmt.target
        value = stmt.value
    else:
        return None
    if not isinstance(target, ast.Name):
        return None
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return target.id, value.value, value.lineno
    return None


def _configs(tree: ast.AST) -> list[tuple[str | None, int, str | None, int]]:
    found = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef) or not _appconfig(node):
            continue
        name = None
        name_line = node.lineno
        label = None
        label_line = node.lineno
        for stmt in node.body:
            assigned = _string_assignment(stmt)
            if assigned is None:
                continue
            key, value, line = assigned
            if key == "name":
                name, name_line = value, line
            elif key == "label":
                label, label_line = value, line
        found.append((name, name_line, label, label_line))
    return found


def _check_labels(root: Path) -> list[Finding]:
    findings = []
    for rel, expected_name, expected_label in PINNED:
        path = root / rel
        if not path.is_file():
            findings.append(_finding(rel, None, "missing file"))
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        except (OSError, SyntaxError, UnicodeError) as exc:
            findings.append(_finding(rel, None, f"cannot read AppConfig: {exc}"))
            continue
        configs = _configs(tree)
        if len(configs) != 1:
            findings.append(
                _finding(
                    rel,
                    1,
                    f"expected one AppConfig with name {expected_name!r} "
                    f"and label {expected_label!r}, found {len(configs)}",
                )
            )
            continue
        name, name_line, label, label_line = configs[0]
        if name != expected_name:
            shown = "missing" if name is None else repr(name)
            findings.append(
                _finding(
                    rel,
                    name_line,
                    f"name is {shown}; pinned name is {expected_name!r}",
                )
            )
        if label != expected_label:
            shown = "missing" if label is None else repr(label)
            findings.append(
                _finding(
                    rel,
                    label_line,
                    f"label is {shown}; pinned label is {expected_label!r} "
                    "(migrations and string model references use it)",
                )
            )
    return findings


def _assigned_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    return None


def _installed_apps(
    tree: ast.AST,
) -> tuple[list[tuple[str, int]], int] | Finding:
    found: tuple[list[tuple[str, int]], int] | None = None
    bad: Finding | None = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            value = node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target = node.target
            value = node.value
        else:
            continue
        if _assigned_name(target) != "INSTALLED_APPS":
            continue
        if not isinstance(value, ast.List | ast.Tuple):
            bad = _finding(
                SETTINGS,
                node.lineno,
                "INSTALLED_APPS is not a list of string literals",
            )
            found = None
            continue
        items = [
            (elt.value, elt.lineno)
            for elt in value.elts
            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
        ]
        found = (items, node.lineno)
        bad = None
    if found is not None:
        return found
    if bad is not None:
        return bad
    return _finding(SETTINGS, None, "INSTALLED_APPS is missing")


def _first(items: list[tuple[str, int]], name: str) -> tuple[int, int] | None:
    for index, (value, line) in enumerate(items):
        if value == name:
            return index, line
    return None


def _check_order(root: Path) -> list[Finding]:
    path = root / SETTINGS
    if not path.is_file():
        return [_finding(SETTINGS, None, "missing file")]
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=SETTINGS)
    except (OSError, SyntaxError, UnicodeError) as exc:
        return [_finding(SETTINGS, None, f"cannot read INSTALLED_APPS: {exc}")]
    parsed = _installed_apps(tree)
    if isinstance(parsed, Finding):
        return [parsed]
    items, assign_line = parsed
    core = _first(items, CORE_APP)
    cotton_ui = _first(items, COTTON_UI_APP)
    findings = []
    if core is None:
        findings.append(
            _finding(SETTINGS, assign_line, f"INSTALLED_APPS has no {CORE_APP!r}")
        )
    if cotton_ui is None:
        findings.append(
            _finding(SETTINGS, assign_line, f"INSTALLED_APPS has no {COTTON_UI_APP!r}")
        )
    if core is not None and cotton_ui is not None and core[0] > cotton_ui[0]:
        findings.append(
            _finding(
                SETTINGS,
                core[1],
                f"{CORE_APP} is after {COTTON_UI_APP} in INSTALLED_APPS; "
                "cotton/ui overrides lose to the kit",
            )
        )
    return findings


def run(root: Path) -> list[Finding]:
    return _check_labels(root) + _check_order(root)
