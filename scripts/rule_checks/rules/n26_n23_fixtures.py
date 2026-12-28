"""N26 tests do not request the other edition's fixtures.

``n26/tests/AGENTS.md`` keeps N23 model fixtures such as
``content_fighter`` and ``make_list`` out of N26 tests. Pytest injects
a fixture by parameter name, so a copied N23 test still runs and
builds the other edition's rows. ``lint-imports`` does not see that
request: the test never imports ``n23``.

The repository-root ``conftest.py`` is visible to every test. The
scan includes ``n26/tests/fixtures.py``, which every N26 conftest
star-imports. N26 shared fixtures, a fixture defined in the same
file or class, and a fixture imported or assigned in that file stay
allowed. ``make_statline``
is defined in both editions; the nearer N26 fixture wins. Platform
identity fixtures ``user``, ``make_user``, ``site``, and ``cc_user``
are not N23 models. ``n23/core/tests/conftest.py`` is not visible to
N26 tests. A helper parameter, a ``parametrize`` argument, and
``request.getfixturevalue`` are outside the check. Self-test trees
name fixture files ``example_conftest.py`` so pytest does not load
them. This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "n26-n23-fixtures"
SCAN_ROOT = Path("n26")
SKIP_PARTS = {
    "node_modules",
    ".venv",
    "venv",
    "staticfiles",
    "__pycache__",
    ".git",
    "migrations",
    "frontend",
}
CONFTEST_NAMES = ("conftest.py", "example_conftest.py")
# Platform identity fixtures, not the other edition's models.
ALLOWED = frozenset({"user", "make_user", "site", "cc_user"})

MESSAGE = (
    "N26 tests use N26 fixtures and the authoring verbs. Do not request an N23 fixture"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _skip(path: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.parts)


def _is_scanned(path: Path) -> bool:
    name = path.name
    # Self-test fixtures are example_*.py so pytest does not collect them.
    return (
        name.startswith("test_")
        or name.endswith("_tests.py")
        or name == "tests.py"
        or name in CONFTEST_NAMES
        or name == "fixtures.py"
        or name.startswith("example_")
    )


def _decorator_name(node: ast.AST) -> str | None:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _is_fixture(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(_decorator_name(dec) == "fixture" for dec in node.decorator_list)


def _parse(path: Path, rel: str) -> ast.AST | Finding:
    try:
        return ast.parse(path.read_text(), filename=rel)
    except SyntaxError as exc:
        return _finding(rel, exc.lineno, f"could not parse: {exc.msg}")


def _fixture_names_from_tree(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_fixture(
            node
        ):
            names.add(node.name)
    return names


def _fixture_names(path: Path) -> set[str]:
    parsed = _parse(path, path.as_posix())
    if isinstance(parsed, Finding):
        return set()
    return _fixture_names_from_tree(parsed)


def _collect_named_fixtures(paths: list[Path]) -> set[str]:
    names: set[str] = set()
    for path in paths:
        if path.is_file() and not _skip(path):
            names.update(_fixture_names(path))
    return names


def _platform_fixtures(root: Path) -> set[str]:
    return _collect_named_fixtures([root / name for name in CONFTEST_NAMES])


def _n26_shared_fixtures(root: Path) -> set[str]:
    paths = [root / "n26" / "tests" / "fixtures.py"]
    n26 = root / "n26"
    if n26.is_dir():
        for name in CONFTEST_NAMES:
            paths.extend(sorted(n26.rglob(name)))
    return _collect_named_fixtures(paths)


def _split_argnames(node: ast.AST) -> set[str]:
    names: set[str] = set()
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        names.update(part.strip() for part in node.value.split(",") if part.strip())
    elif isinstance(node, (ast.List, ast.Tuple)):
        for elt in node.elts:
            if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                names.add(elt.value)
    return names


def _parametrize_names(nodes: list[ast.AST]) -> set[str]:
    names: set[str] = set()
    for node in nodes:
        for child in ast.walk(node):
            if (
                not isinstance(child, ast.Call)
                or _decorator_name(child) != "parametrize"
            ):
                continue
            if child.args:
                names.update(_split_argnames(child.args[0]))
            for keyword in child.keywords:
                if keyword.arg == "argnames":
                    names.update(_split_argnames(keyword.value))
    return names


def _usefixtures_names(nodes: list[ast.AST]) -> list[tuple[str, int]]:
    found: list[tuple[str, int]] = []
    for node in nodes:
        for child in ast.walk(node):
            if (
                not isinstance(child, ast.Call)
                or _decorator_name(child) != "usefixtures"
            ):
                continue
            for arg in child.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.append((arg.value, arg.lineno))
    return found


def _assigned_values(tree: ast.Module) -> list[ast.AST]:
    values: list[ast.AST] = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "pytestmark"
            for target in node.targets
        ):
            values.append(node.value)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "pytestmark"
            and node.value is not None
        ):
            values.append(node.value)
    return values


def _local_bindings(tree: ast.Module) -> set[str]:
    names = _fixture_names_from_tree(tree)
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name != "*":
                    names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _function_args(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.arg]:
    args = (
        list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
    )
    return [arg for arg in args if arg.arg not in {"self", "cls"}]


def _scan_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    rel: str,
    banned: set[str],
    visible: set[str],
    parametrized: set[str],
) -> list[Finding]:
    findings: list[Finding] = []
    if not (node.name.startswith("test_") or _is_fixture(node)):
        return findings
    skip = visible | parametrized | ALLOWED
    for arg in _function_args(node):
        if arg.arg in banned and arg.arg not in skip:
            findings.append(_finding(rel, arg.lineno, f"{MESSAGE}: {arg.arg}"))
    for name, line in _usefixtures_names(list(node.decorator_list)):
        if name in banned and name not in skip:
            findings.append(_finding(rel, line, f"{MESSAGE}: {name}"))
    return findings


def _class_pytestmark(node: ast.ClassDef) -> list[ast.AST]:
    values: list[ast.AST] = []
    for item in node.body:
        if isinstance(item, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "pytestmark"
            for target in item.targets
        ):
            values.append(item.value)
        elif (
            isinstance(item, ast.AnnAssign)
            and isinstance(item.target, ast.Name)
            and item.target.id == "pytestmark"
            and item.value is not None
        ):
            values.append(item.value)
    return values


def _scan_file(
    path: Path, rel: str, banned: set[str], shared: set[str]
) -> list[Finding]:
    parsed = _parse(path, rel)
    if isinstance(parsed, Finding):
        return [parsed]
    if not isinstance(parsed, ast.Module):
        return []
    tree = parsed
    visible = set(shared) | _local_bindings(tree)
    module_marks = _assigned_values(tree)
    module_params = _parametrize_names(module_marks)
    findings: list[Finding] = []
    skip = visible | ALLOWED
    for name, line in _usefixtures_names(module_marks):
        if name in banned and name not in skip:
            findings.append(_finding(rel, line, f"{MESSAGE}: {name}"))

    def scan_body(
        body: list[ast.stmt], extra_visible: set[str], extra_params: set[str]
    ) -> None:
        local_visible = set(extra_visible)
        for node in body:
            if isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) and _is_fixture(node):
                local_visible.add(node.name)
            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(
                        item, (ast.FunctionDef, ast.AsyncFunctionDef)
                    ) and _is_fixture(item):
                        local_visible.add(item.name)
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                findings.extend(
                    _scan_function(
                        node,
                        rel,
                        banned,
                        local_visible,
                        extra_params | _parametrize_names(list(node.decorator_list)),
                    )
                )
            elif isinstance(node, ast.ClassDef):
                class_marks = list(node.decorator_list) + _class_pytestmark(node)
                class_params = extra_params | _parametrize_names(class_marks)
                class_visible = set(local_visible)
                for item in node.body:
                    if isinstance(
                        item, (ast.FunctionDef, ast.AsyncFunctionDef)
                    ) and _is_fixture(item):
                        class_visible.add(item.name)
                for name, line in _usefixtures_names(class_marks):
                    if name in banned and name not in class_visible | ALLOWED:
                        findings.append(_finding(rel, line, f"{MESSAGE}: {name}"))
                scan_body(node.body, class_visible, class_params)

    scan_body(tree.body, visible, module_params)
    return findings


def run(root: Path) -> list[Finding]:
    """Return one finding per N23 fixture requested by an N26 test."""
    findings: list[Finding] = []
    platform = _platform_fixtures(root)
    shared = _n26_shared_fixtures(root)
    banned = platform - shared - ALLOWED
    scan_root = root / SCAN_ROOT
    if not scan_root.is_dir():
        return findings
    for path in sorted(scan_root.rglob("*.py")):
        if _skip(path) or not _is_scanned(path):
            continue
        rel = path.relative_to(root).as_posix()
        # The checkout scan must skip the committed examples tree.
        if rel.startswith("scripts/rule_checks/examples/"):
            continue
        findings.extend(_scan_file(path, rel, banned, shared))
    return findings
