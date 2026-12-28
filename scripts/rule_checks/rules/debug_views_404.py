"""Platform ``/_debug/`` views 404 when ``DEBUG`` is false.

``.agents/skills/dev-server/SKILL.md`` says ``/_debug/login/`` works only
with ``DEBUG=True``; production gets a 404. The same guard covers the
other platform debug routes in ``gyrinx/urls.py``: test plans and the
design-system page. A new ``_debug/`` route that forgets the guard still
runs in production. ``/_debug/login/`` creates a staff user and starts
that session.

N23 ``_debug/`` routes under ``n23/core/urls/`` are staff production
support tools and are outside this check. A ``DEBUG`` test inside a
helper the view calls is outside the check. This module does not import
Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "debug-views-404"

URLS = Path("gyrinx/urls.py")

MESSAGE = (
    "Platform debug views 404 when DEBUG is false. "
    "Raise Http404 when settings.DEBUG is false"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _parse(path: Path) -> ast.AST | Finding:
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeError) as exc:
        return _finding(str(path), None, f"cannot read {path}: {exc}")


def _module_file(module: str) -> Path:
    return Path(*module.split(".")).with_suffix(".py")


def _imports(
    tree: ast.AST, root: Path
) -> tuple[dict[str, Path], dict[str, tuple[Path, str]]]:
    modules: dict[str, Path] = {}
    functions: dict[str, tuple[Path, str]] = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    modules[alias.asname] = _module_file(alias.name)
                else:
                    bound = alias.name.split(".")[0]
                    modules[bound] = _module_file(bound)
                    if "." in alias.name:
                        modules[alias.name] = _module_file(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                local = alias.asname or alias.name
                submodule = Path(*node.module.split(".")) / f"{alias.name}.py"
                if (root / submodule).is_file():
                    modules[local] = submodule
                else:
                    functions[local] = (_module_file(node.module), alias.name)
    return modules, functions


def _route_and_view(call: ast.Call) -> tuple[str, ast.AST, int] | None:
    if not isinstance(call.func, ast.Name) or call.func.id != "path":
        return None
    if len(call.args) < 2:
        return None
    route = call.args[0]
    if not isinstance(route, ast.Constant) or not isinstance(route.value, str):
        return None
    return route.value, call.args[1], call.lineno


def _is_include(view: ast.AST) -> bool:
    if isinstance(view, ast.Call):
        func = view.func
        if isinstance(func, ast.Name) and func.id == "include":
            return True
        if isinstance(func, ast.Attribute) and func.attr == "include":
            return True
    return False


def _view_ref(
    view: ast.AST,
    modules: dict[str, Path],
    functions: dict[str, tuple[Path, str]],
) -> tuple[Path, str] | None:
    if isinstance(view, ast.Attribute) and isinstance(view.value, ast.Name):
        module = modules.get(view.value.id)
        if module is None:
            return None
        return module, view.attr
    if isinstance(view, ast.Name):
        found = functions.get(view.id)
        if found is not None:
            return found
    return None


def _is_debug_flag(node: ast.AST) -> bool:
    if isinstance(node, ast.Name) and node.id == "DEBUG":
        return True
    return isinstance(node, ast.Attribute) and node.attr == "DEBUG"


def _raises_http404(stmts: list[ast.stmt]) -> bool:
    for stmt in stmts:
        if not isinstance(stmt, ast.Raise) or stmt.exc is None:
            continue
        exc = stmt.exc
        if isinstance(exc, ast.Call):
            exc = exc.func
        if isinstance(exc, ast.Name) and exc.id == "Http404":
            return True
        if isinstance(exc, ast.Attribute) and exc.attr == "Http404":
            return True
    return False


def _has_debug_404(func: ast.FunctionDef) -> bool:
    for node in ast.walk(func):
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if (
            isinstance(test, ast.UnaryOp)
            and isinstance(test.op, ast.Not)
            and _is_debug_flag(test.operand)
            and _raises_http404(node.body)
        ):
            return True
        if _is_debug_flag(test) and _raises_http404(node.orelse):
            return True
    return False


def _load_function(root: Path, module: Path, name: str) -> tuple[int, bool] | Finding:
    path = root / module
    if not path.is_file():
        return _finding(str(module), None, f"missing file {module}")
    tree = _parse(path)
    if isinstance(tree, Finding):
        return _finding(str(module), tree.line, tree.message)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node.lineno, _has_debug_404(node)
    return _finding(str(module), None, f"{name} is not a module-level view in {module}")


def run(root: Path) -> list[Finding]:
    path = root / URLS
    if not path.is_file():
        return [_finding(str(URLS), None, f"missing file {URLS}")]
    tree = _parse(path)
    if isinstance(tree, Finding):
        return [_finding(str(URLS), tree.line, tree.message)]

    modules, functions = _imports(tree, root)
    findings: list[Finding] = []
    cache: dict[tuple[Path, str], tuple[int, bool] | Finding] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        parsed = _route_and_view(node)
        if parsed is None:
            continue
        route, view, line = parsed
        if not route.startswith("_debug/"):
            continue
        if _is_include(view):
            findings.append(
                _finding(str(URLS), line, f"{route} must wire a view function")
            )
            continue
        ref = _view_ref(view, modules, functions)
        if ref is None:
            findings.append(
                _finding(str(URLS), line, f"{route} does not name a view function")
            )
            continue
        module, name = ref
        loaded = cache.get((module, name))
        if loaded is None:
            loaded = _load_function(root, module, name)
            cache[(module, name)] = loaded
        if isinstance(loaded, Finding):
            findings.append(loaded)
            continue
        func_line, guarded = loaded
        if not guarded:
            findings.append(_finding(str(module), func_line, f"{MESSAGE}: {name}"))
    return findings
