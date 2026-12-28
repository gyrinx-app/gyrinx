"""Subscriber ``with_packs()`` calls keep archived pack items visible.

Archiving a pack item is the owner's soft-delete. A list or campaign that
already subscribed must still see that item. ``with_packs()`` hides archived
items unless the caller passes ``include_archived_items=True``.

A call is a subscriber read when its packs argument is a ``.packs``
expression, a name bound from one in this function, or a ``packs``
parameter. The ``with_packs`` wrappers forward that parameter and the
flag, so they are not subscriber reads. Owner paths pass ``[pack]``.
A packs queryset stored on another attribute is outside the check.
Test modules are ignored. This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "pack-archive"

SCAN_ROOT = Path("n23")
SKIP_PARTS = {"migrations", "tests", "__pycache__"}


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


def _contains_packs_attr(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute) and child.attr == "packs":
            return True
    return False


def _names_in(node: ast.AST) -> set[str]:
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)}


def _packs_arg(call: ast.Call) -> ast.AST | None:
    if call.args:
        return call.args[0]
    for keyword in call.keywords:
        if keyword.arg == "packs":
            return keyword.value
    return None


def _include_arg(call: ast.Call) -> ast.AST | None:
    if len(call.args) >= 2:
        return call.args[1]
    for keyword in call.keywords:
        if keyword.arg == "include_archived_items":
            return keyword.value
    return None


def _is_true(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is True


def _forwards_flag(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Name) and node.id == "include_archived_items"


class _Visitor(ast.NodeVisitor):
    def __init__(self, rel: str):
        self.rel = rel
        self.findings: list[Finding] = []
        self.scopes: list[dict[str, bool]] = [{}]
        self.functions: list[str] = []

    def _bound(self, name: str) -> bool:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return False

    def _mark(self, target: ast.AST, subscriber: bool) -> None:
        if isinstance(target, ast.Name):
            self.scopes[-1][target.id] = subscriber
        elif isinstance(target, (ast.Tuple, ast.List)):
            for elt in target.elts:
                self._mark(elt, subscriber)

    def _subscriber_expr(self, node: ast.AST) -> bool:
        if _contains_packs_attr(node):
            return True
        return any(self._bound(name) for name in _names_in(node))

    def _subscriber_packs(self, node: ast.AST) -> bool:
        if self._subscriber_expr(node):
            return True
        if not isinstance(node, ast.Name) or node.id != "packs":
            return False
        if not self.functions or self.functions[-1] == "with_packs":
            return False
        return True

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.scopes.append({})
        self.functions.append(node.name)
        for arg in (
            *node.args.posonlyargs,
            *node.args.args,
            *node.args.kwonlyargs,
        ):
            self.scopes[-1][arg.arg] = False
        if node.args.vararg:
            self.scopes[-1][node.args.vararg.arg] = False
        if node.args.kwarg:
            self.scopes[-1][node.args.kwarg.arg] = False
        self.generic_visit(node)
        self.functions.pop()
        self.scopes.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Assign(self, node: ast.Assign) -> None:
        subscriber = self._subscriber_expr(node.value)
        for target in node.targets:
            self._mark(target, subscriber)
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self._mark(node.target, self._subscriber_expr(node.value))
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "with_packs":
            packs = _packs_arg(node)
            include = _include_arg(node)
            wrapper = (
                self.functions
                and self.functions[-1] == "with_packs"
                and _forwards_flag(include)
            )
            if (
                packs is not None
                and self._subscriber_packs(packs)
                and not _is_true(include)
                and not wrapper
            ):
                self.findings.append(
                    _finding(
                        self.rel,
                        node.lineno,
                        "with_packs() on a list or campaign subscription "
                        "must pass include_archived_items=True. Archiving "
                        "is the pack owner's soft-delete and must not hide "
                        "content from existing subscribers",
                    )
                )
        self.generic_visit(node)


def run(root: Path) -> list[Finding]:
    directory = root / SCAN_ROOT
    if not directory.is_dir():
        return []
    findings: list[Finding] = []
    for path in sorted(directory.rglob("*.py")):
        if _is_test(path) or any(part in SKIP_PARTS for part in path.parts):
            continue
        rel = path.relative_to(root).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        except (OSError, SyntaxError, UnicodeError) as exc:
            findings.append(_finding(rel, None, f"cannot read: {exc}"))
            continue
        visitor = _Visitor(rel)
        visitor.visit(tree)
        findings.extend(visitor.findings)
    return findings
