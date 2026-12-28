"""N26 fixtures stay out of the platform and N23 conftest files.

``n26/tests/AGENTS.md`` keeps shared N26 fixtures in
``n26/tests/fixtures.py``. The root conftest already defines fixtures
with the same names, including ``make_statline``. A nearer conftest
wins silently, so registering those N26 fixtures from the root or from
an N23 conftest would swap the platform fixtures under N23 tests.

``lint-imports`` does not see the repository-root ``conftest.py``,
because that file is not in a ``root_packages`` tree. N26 conftest
files may import ``n26.tests.fixtures``. This module does not import
Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "n26-root-fixtures"
SKIP_PARTS = {"node_modules", ".venv", "venv", "staticfiles", "__pycache__", ".git"}

MESSAGE = (
    "Keep N26 fixtures in n26/tests/fixtures.py. "
    "Do not import n26 from a platform or N23 conftest"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _is_n26_module(name: str | None) -> bool:
    return name == "n26" or (name is not None and name.startswith("n26."))


def _plugin_names(node: ast.AST) -> list[tuple[str, int]]:
    names: list[tuple[str, int]] = []
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        names.append((node.value, node.lineno))
    elif isinstance(node, (ast.List, ast.Tuple)):
        for elt in node.elts:
            names.extend(_plugin_names(elt))
    return names


def _scan_file(path: Path, rel: str) -> list[Finding]:
    findings: list[Finding] = []
    try:
        tree = ast.parse(path.read_text(), filename=rel)
    except SyntaxError as exc:
        findings.append(_finding(rel, exc.lineno, f"could not parse: {exc.msg}"))
        return findings
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_n26_module(alias.name):
                    findings.append(
                        _finding(rel, node.lineno, f"{MESSAGE}: {alias.name}")
                    )
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and _is_n26_module(node.module):
                findings.append(_finding(rel, node.lineno, f"{MESSAGE}: {node.module}"))
        elif isinstance(node, ast.Assign):
            targets = [
                target.id for target in node.targets if isinstance(target, ast.Name)
            ]
            if "pytest_plugins" not in targets:
                continue
            for name, line in _plugin_names(node.value):
                if _is_n26_module(name):
                    findings.append(_finding(rel, line, f"{MESSAGE}: {name}"))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id != "pytest_plugins" or node.value is None:
                continue
            for name, line in _plugin_names(node.value):
                if _is_n26_module(name):
                    findings.append(_finding(rel, line, f"{MESSAGE}: {name}"))
    return findings


def run(root: Path) -> list[Finding]:
    """Return one finding per N26 import in a conftest outside n26/."""
    findings: list[Finding] = []
    # Self-test copies examples to a temp root. Those files are named
    # example_conftest.py so pytest and find_conftests() do not treat
    # them as real fixture registrations.
    names = ("conftest.py", "example_conftest.py")
    paths = [path for name in names for path in root.rglob(name)]
    for path in sorted(paths):
        rel = path.relative_to(root).as_posix()
        if rel == "n26" or rel.startswith("n26/"):
            continue
        # The checkout scan must skip the committed examples tree.
        if rel.startswith("scripts/rule_checks/examples/"):
            continue
        # CI installs .venv and node_modules before this check. A
        # dependency conftest is not a platform fixture file.
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        findings.extend(_scan_file(path, rel))
    return findings
