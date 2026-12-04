#!/usr/bin/env python3
"""Reject a ModelForm under n26/core.

A ModelForm saves the model it is bound to. Player-data writes belong in
operation(); ModelForm.save() skips the ledger entry, the event and the
repin. n26/library admin forms are outside this tree and may stay ModelForms.

The check matches a base or import named ModelForm, including an alias, and
a call to modelform_factory or inlineformset_factory. It does not import
Django, and it does not follow a helper class defined outside n26/core.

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
WATCHED = frozenset({"ModelForm", "modelform_factory", "inlineformset_factory"})
FACTORIES = frozenset({"modelform_factory", "inlineformset_factory"})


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


def bound_names(tree: ast.AST) -> dict[str, str]:
    """Map a local name to the watched ModelForm name it imports."""
    bound: dict[str, str] = {}
    for node in ast.walk(tree):
        aliases: list[ast.alias] = []
        if isinstance(node, ast.ImportFrom):
            aliases = list(node.names)
        elif isinstance(node, ast.Import):
            aliases = list(node.names)
        else:
            continue
        for alias in aliases:
            leaf = _leaf(alias.name)
            if leaf in WATCHED:
                bound[alias.asname or leaf] = leaf
    return bound


def _called_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def findings_in(path: Path) -> list[str]:
    """Return one message per ModelForm class or factory call in path."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError as exc:
        return [f"{display(path)}:{exc.lineno}: cannot parse ({exc.msg})"]
    except UnicodeError as exc:
        return [f"{display(path)}: cannot read ({exc})"]

    bound = bound_names(tree)
    found: list[str] = []
    label = display(path)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            for base in node.bases:
                name = _called_name(base)
                if name is None:
                    continue
                watched = bound.get(name, name)
                if watched == "ModelForm" or name == "ModelForm":
                    found.append(
                        f"{label}:{node.lineno}: class {node.name} subclasses ModelForm"
                    )
                    break
        elif isinstance(node, ast.Call):
            name = _called_name(node.func)
            if name is None:
                continue
            watched = bound.get(name, name)
            if watched in FACTORIES or name in FACTORIES:
                found.append(f"{label}:{node.lineno}: {watched} builds a ModelForm")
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
