#!/usr/bin/env python3
"""Reject a ModelForm under n26/core.

A ModelForm saves the model it is bound to. Player-data writes belong in
operation(); ModelForm.save() skips the ledger entry, the event and the
repin. n26/library admin forms are outside this tree and may stay ModelForms.

The check reports an import of ModelForm (including an alias), a class
that subclasses it, a simple assignment from that name, and a call to
modelform_factory, modelformset_factory, or inlineformset_factory.
Statements are walked in source order, so an assignment in an earlier
if, loop, or try is visible to a later class in the same scope. A name
assigned inside a function or class stays there. The check does not
import Django, and it does not follow a helper class defined outside
n26/core.

    python scripts/check_n26_modelform.py
    python scripts/check_n26_modelform.py path/to/file.py
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = ROOT / "n26" / "core"
WATCHED = frozenset(
    {
        "ModelForm",
        "modelform_factory",
        "modelformset_factory",
        "inlineformset_factory",
    }
)
FACTORIES = frozenset(
    {"modelform_factory", "modelformset_factory", "inlineformset_factory"}
)


def python_files(path: Path) -> list[Path]:
    """Return the Python files under path, or path itself when it is a file."""
    if path.is_file():
        return [path]
    return sorted(
        item
        for item in path.rglob("*.py")
        if "__pycache__" not in item.parts and item.is_file()
    )


def display(path: Path) -> str:
    """Return a repo-relative path when path sits inside the checkout."""
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def _leaf(name: str) -> str:
    return name.rsplit(".", 1)[-1]


def _called_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _resolves_model_form(node: ast.expr, bound: dict[str, str]) -> bool:
    name = _called_name(node)
    if name is None:
        return False
    return bound.get(name, name) == "ModelForm"


def _bind_model_form(node: ast.AST, bound: dict[str, str]) -> None:
    """Record a simple assignment whose value is ModelForm."""
    targets: list[ast.expr] = []
    value: ast.expr | None
    if isinstance(node, ast.Assign):
        targets = list(node.targets)
        value = node.value
    elif isinstance(node, ast.AnnAssign):
        targets = [node.target]
        value = node.value
    else:
        return
    if value is None or not _resolves_model_form(value, bound):
        return
    for target in targets:
        if isinstance(target, ast.Name):
            bound[target.id] = "ModelForm"


def _record_calls(
    node: ast.AST, bound: dict[str, str], found: list[str], label: str
) -> None:
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        name = _called_name(child.func)
        if name is None:
            continue
        watched = bound.get(name, name)
        if watched in FACTORIES:
            found.append(f"{label}:{child.lineno}: {watched} builds a ModelForm")


def _record_import(
    node: ast.Import | ast.ImportFrom,
    bound: dict[str, str],
    found: list[str],
    label: str,
) -> None:
    for alias in node.names:
        leaf = _leaf(alias.name)
        if leaf not in WATCHED:
            continue
        local = alias.asname or leaf
        bound[local] = leaf
        if leaf == "ModelForm":
            found.append(f"{label}:{node.lineno}: imports ModelForm as {local}")


def _scan_block(
    stmts: list[ast.stmt], bound: dict[str, str], found: list[str], label: str
) -> None:
    for stmt in stmts:
        _scan_stmt(stmt, bound, found, label)


def _scan_stmt(
    stmt: ast.stmt, bound: dict[str, str], found: list[str], label: str
) -> None:
    """Walk one statement, then the statements nested inside it.

    ast.walk is breadth-first, so a later class in the same block is visited
    before an assignment nested in an earlier if. Source order keeps that
    assignment visible to the class. Function and class bodies get their own
    binding map.
    """
    if isinstance(stmt, ast.Import | ast.ImportFrom):
        _record_import(stmt, bound, found, label)
        return
    if isinstance(stmt, ast.Assign | ast.AnnAssign):
        if stmt.value is not None:
            _record_calls(stmt.value, bound, found, label)
        _bind_model_form(stmt, bound)
        return
    if isinstance(stmt, ast.ClassDef):
        for node in (*stmt.decorator_list, *stmt.bases):
            _record_calls(node, bound, found, label)
        for base in stmt.bases:
            if _resolves_model_form(base, bound):
                found.append(
                    f"{label}:{stmt.lineno}: class {stmt.name} subclasses ModelForm"
                )
                break
        _scan_block(stmt.body, dict(bound), found, label)
        return
    if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
        for node in stmt.decorator_list:
            _record_calls(node, bound, found, label)
        _record_calls(stmt.args, bound, found, label)
        _scan_block(stmt.body, dict(bound), found, label)
        return
    if isinstance(stmt, ast.If):
        _record_calls(stmt.test, bound, found, label)
        _scan_block(stmt.body, bound, found, label)
        _scan_block(stmt.orelse, bound, found, label)
        return
    if isinstance(stmt, ast.For | ast.AsyncFor):
        _record_calls(stmt.iter, bound, found, label)
        _scan_block(stmt.body, bound, found, label)
        _scan_block(stmt.orelse, bound, found, label)
        return
    if isinstance(stmt, ast.While):
        _record_calls(stmt.test, bound, found, label)
        _scan_block(stmt.body, bound, found, label)
        _scan_block(stmt.orelse, bound, found, label)
        return
    if isinstance(stmt, ast.With | ast.AsyncWith):
        for item in stmt.items:
            _record_calls(item.context_expr, bound, found, label)
        _scan_block(stmt.body, bound, found, label)
        return
    if isinstance(stmt, ast.Try):
        _scan_block(stmt.body, bound, found, label)
        for handler in stmt.handlers:
            if handler.type is not None:
                _record_calls(handler.type, bound, found, label)
            _scan_block(handler.body, bound, found, label)
        _scan_block(stmt.orelse, bound, found, label)
        _scan_block(stmt.finalbody, bound, found, label)
        return
    if isinstance(stmt, ast.Match):
        _record_calls(stmt.subject, bound, found, label)
        for case in stmt.cases:
            _scan_block(case.body, bound, found, label)
        return
    if isinstance(stmt, ast.Expr):
        _record_calls(stmt.value, bound, found, label)


def findings_in(path: Path) -> list[str]:
    """Return one message per ModelForm import, class, or factory call in path."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError as exc:
        return [f"{display(path)}:{exc.lineno}: cannot parse ({exc.msg})"]
    except UnicodeError as exc:
        return [f"{display(path)}: cannot read ({exc})"]

    found: list[str] = []
    _scan_block(tree.body, {}, found, display(path))
    return found


def scan(paths: list[Path]) -> list[str]:
    """Return findings for every Python file under paths."""
    found: list[str] = []
    for path in paths:
        for item in python_files(path):
            found.extend(findings_in(item))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="files or directories to scan (default: n26/core)",
    )
    args = parser.parse_args(argv)
    roots = args.paths or [DEFAULT_ROOT]
    files = [item for root in roots for item in python_files(root)]
    if not files:
        print("No Python files to scan.")
        return 1
    found = scan(roots)
    if found:
        print("\n".join(found))
        print(
            "A ModelForm saves its model directly. Under n26/core, validate a "
            "forms.Form and write through operation(). See n26/core/AGENTS.md."
        )
        return 1
    print(f"No ModelForm in {len(files)} Python files.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
