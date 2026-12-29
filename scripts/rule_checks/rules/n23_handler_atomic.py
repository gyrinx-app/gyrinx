"""N23 write handlers take keyword-only arguments and run atomically.

``.agents/skills/gyrinx-conventions/SKILL.md`` says handlers use
keyword-only arguments and the decorator stack ``@traced`` then
``@transaction.atomic``. A positional call can swap ``user`` and the
list. A write without ``atomic`` can leave a partial credit spend,
action, or cost pin.

This check reads module-level ``handle_*`` functions under
``n23/core/handlers``. Helper functions in that package stay outside
the check. ``@traced`` stays guidance: it records a span and does not
keep the write atomic. An aliased ``atomic`` import stays allowed.
``transaction.atomic`` used only as a context manager inside the
function is outside the check. A ``*args`` parameter still accepts
positional call-site arguments, so it fails the keyword-only check.
Test modules are ignored. This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "n23-handler-atomic"

SCAN_ROOT = Path("n23/core/handlers")
SKIP_PARTS = {
    "node_modules",
    ".venv",
    "venv",
    "staticfiles",
    "__pycache__",
    ".git",
    "migrations",
    "tests",
}

ATOMIC_MESSAGE = (
    "N23 handlers run inside a transaction. Decorate the function with "
    "transaction.atomic"
)
KWONLY_MESSAGE = "N23 handlers take keyword-only arguments. Put * before the parameters"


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


def _decorator_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return _decorator_name(node.func)
    return None


def _atomic_names(tree: ast.AST) -> set[str]:
    names = {"atomic"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "atomic":
                    names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "atomic":
                    names.add(alias.asname or alias.name)
    return names


def _has_atomic(node: ast.FunctionDef | ast.AsyncFunctionDef, names: set[str]) -> bool:
    return any(_decorator_name(decorator) in names for decorator in node.decorator_list)


def _has_positional(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return bool(node.args.posonlyargs or node.args.args or node.args.vararg)


def _scan_function(
    rel: str,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    atomic_names: set[str],
) -> list[Finding]:
    if not node.name.startswith("handle_"):
        return []
    findings: list[Finding] = []
    if _has_positional(node):
        findings.append(_finding(rel, node.lineno, f"{KWONLY_MESSAGE}: {node.name}"))
    if not _has_atomic(node, atomic_names):
        findings.append(_finding(rel, node.lineno, f"{ATOMIC_MESSAGE}: {node.name}"))
    return findings


def _scan_file(root: Path, path: Path) -> list[Finding]:
    rel = path.relative_to(root).as_posix()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeError) as exc:
        return [_finding(rel, None, f"cannot read {rel}: {exc}")]
    atomic_names = _atomic_names(tree)
    findings: list[Finding] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            findings.extend(_scan_function(rel, node, atomic_names))
    return findings


def run(root: Path) -> list[Finding]:
    directory = root / SCAN_ROOT
    if not directory.is_dir():
        return []
    findings: list[Finding] = []
    for path in sorted(directory.rglob("*.py")):
        if any(part in SKIP_PARTS for part in path.parts) or _is_test(path):
            continue
        findings.extend(_scan_file(root, path))
    return findings
