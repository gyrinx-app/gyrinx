"""Django tests stay pytest functions, or N26 narrative classes.

``n23/core/AGENTS.md`` and ``.github/copilot-instructions.md`` say tests
are module-level pytest functions and do not use ``TestCase``.
``n26/tests/AGENTS.md`` groups N26 tests in bare classes used as
narrative headings. A ``TestCase`` subclass is collected by Django's
unittest runner and by pytest, and it builds setup through
``setUp`` rather than the shared fixtures.

A class nested in a function is not collected. The helper in
``gyrinx/tests/test_pytest_database.py`` uses that shape to ask whether
a Django ``TestCase`` item creates a database. Bare N26 heading classes
stay allowed. This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "no-testcase"
SCAN_ROOTS = (Path("gyrinx"), Path("n23"), Path("n26"))
SKIP_PARTS = {
    "node_modules",
    ".venv",
    "venv",
    "staticfiles",
    "__pycache__",
    ".git",
    "migrations",
}
TESTCASE_NAMES = frozenset(
    {
        "TestCase",
        "SimpleTestCase",
        "TransactionTestCase",
        "LiveServerTestCase",
        "StaticLiveServerTestCase",
    }
)
DJANGO_TEST_MODULES = frozenset(
    {
        "django.test",
        "django.test.testcases",
        "django.contrib.staticfiles.testing",
    }
)

MESSAGE = (
    "Write a pytest function, or an N26 narrative class with no TestCase base. "
    "Do not subclass Django TestCase"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _is_scanned(path: Path) -> bool:
    name = path.name
    # Self-test fixtures are example_*.py so pytest does not collect them.
    return (
        name.startswith("test_")
        or name.endswith("_tests.py")
        or name == "tests.py"
        or name.startswith("example_")
    )


def _testcase_bindings(tree: ast.AST) -> tuple[set[str], set[str]]:
    """Return local names bound to a Django TestCase class or module."""
    class_names: set[str] = set()
    module_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module in DJANGO_TEST_MODULES:
                for alias in node.names:
                    if alias.name in TESTCASE_NAMES:
                        class_names.add(alias.asname or alias.name)
                    elif alias.name == "testcases":
                        module_names.add(alias.asname or alias.name)
            elif node.module == "django":
                for alias in node.names:
                    if alias.name == "test":
                        module_names.add(alias.asname or alias.name)
            elif node.module == "django.contrib.staticfiles":
                for alias in node.names:
                    if alias.name == "testing":
                        module_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "django" or alias.name.startswith("django."):
                    module_names.add(alias.asname or alias.name.split(".")[0])
                    if alias.asname:
                        module_names.add(alias.asname)
                    elif alias.name in DJANGO_TEST_MODULES:
                        module_names.add(alias.name)
    return class_names, module_names


def _base_name(base: ast.AST) -> str | None:
    if isinstance(base, ast.Name):
        return base.id
    if isinstance(base, ast.Attribute):
        return base.attr
    return None


def _root_name(node: ast.AST) -> str | None:
    while isinstance(node, ast.Attribute):
        node = node.value
    if isinstance(node, ast.Name):
        return node.id
    return None


def _is_testcase_base(
    base: ast.AST, class_names: set[str], module_names: set[str]
) -> bool:
    if isinstance(base, ast.Name):
        return base.id in class_names
    if isinstance(base, ast.Attribute) and base.attr in TESTCASE_NAMES:
        root = _root_name(base)
        return root in module_names
    return False


def _scan_class(
    node: ast.ClassDef,
    rel: str,
    class_names: set[str],
    module_names: set[str],
) -> list[Finding]:
    findings: list[Finding] = []
    for base in node.bases:
        if _is_testcase_base(base, class_names, module_names):
            name = _base_name(base) or "TestCase"
            findings.append(
                _finding(rel, node.lineno, f"{MESSAGE}: {node.name}({name})")
            )
            break
    return findings


def _scan_body(
    body: list[ast.stmt],
    rel: str,
    class_names: set[str],
    module_names: set[str],
    *,
    in_function: bool,
) -> list[Finding]:
    findings: list[Finding] = []
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            findings.extend(
                _scan_body(
                    node.body,
                    rel,
                    class_names,
                    module_names,
                    in_function=True,
                )
            )
        elif isinstance(node, ast.ClassDef):
            if not in_function:
                findings.extend(_scan_class(node, rel, class_names, module_names))
            findings.extend(
                _scan_body(
                    node.body,
                    rel,
                    class_names,
                    module_names,
                    in_function=in_function,
                )
            )
        elif isinstance(node, (ast.If, ast.With, ast.AsyncWith, ast.For, ast.AsyncFor)):
            nested = list(node.body) + list(getattr(node, "orelse", []))
            findings.extend(
                _scan_body(
                    nested,
                    rel,
                    class_names,
                    module_names,
                    in_function=in_function,
                )
            )
        elif isinstance(node, ast.Try):
            nested = list(node.body) + list(node.orelse) + list(node.finalbody)
            for handler in node.handlers:
                nested.extend(handler.body)
            findings.extend(
                _scan_body(
                    nested,
                    rel,
                    class_names,
                    module_names,
                    in_function=in_function,
                )
            )
    return findings


def _scan_file(path: Path, rel: str) -> list[Finding]:
    try:
        tree = ast.parse(path.read_text(), filename=rel)
    except SyntaxError as exc:
        return [_finding(rel, exc.lineno, f"could not parse: {exc.msg}")]
    class_names, module_names = _testcase_bindings(tree)
    return _scan_body(tree.body, rel, class_names, module_names, in_function=False)


def run(root: Path) -> list[Finding]:
    """Return one finding per collected Django TestCase subclass."""
    findings: list[Finding] = []
    for scan_root in SCAN_ROOTS:
        base = root / scan_root
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*.py")):
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            if not _is_scanned(path):
                continue
            rel = path.relative_to(root).as_posix()
            # The checkout scan must skip the committed examples tree.
            if rel.startswith("scripts/rule_checks/examples/"):
                continue
            findings.extend(_scan_file(path, rel))
    return findings
