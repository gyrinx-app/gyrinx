"""Pages editor routes and ``/admin/doc/`` use the admin MFA gate.

``docs/security/data-flows/staff-authoring.md`` says the Pages editor
routes use ``admin_gated_patterns``, so current-session MFA applies.
``docs/security-baseline.md`` says the same requirement covers
``/admin/doc/``. ``n26-staff-views`` skips the ``authoring/pages/``
include. A new editor or draft route that is not wrapped still accepts
a password-only staff session. Admindocs checks only staff membership,
so an ungated ``/admin/doc/`` mount does the same.
``admin_gated_patterns`` wraps ``URLPattern`` callbacks, so an
``include()`` of the already-gated draft API stays outside that wrap.
The admindocs mount wraps the included patterns, because that helper
does not walk nested includes. This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "pages-admin-gate"

EDITOR_URLS = Path("gyrinx/pages/editor_urls.py")
DRAFT_API = Path("gyrinx/pages/drafts/api.py")
URLS = Path("gyrinx/urls.py")

MESSAGE = (
    "Pages editor routes use the admin MFA gate. "
    "Wrap the route with admin_gated_patterns"
)
ADMINDOCS_MESSAGE = (
    "/admin/doc/ uses the admin MFA gate. "
    "Wrap the admindocs include with admin_gated_patterns"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _parse(path: Path) -> ast.AST | Finding:
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeError) as exc:
        return _finding(str(path), None, f"cannot read {path}: {exc}")


def _call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _gate_names(tree: ast.AST) -> set[str]:
    names = {"admin_gated_patterns"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "admin_gated_patterns":
                    names.add(alias.asname or alias.name)
    return names


def _is_include(view: ast.AST) -> bool:
    return isinstance(view, ast.Call) and _call_name(view.func) == "include"


def _api_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "drafts" or module.endswith(".drafts"):
                for alias in node.names:
                    if alias.name == "api":
                        names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.endswith("drafts.api"):
                    names.add(alias.asname or "api")
    return names


def _includes_draft_api(view: ast.Call, api_names: set[str]) -> bool:
    if not view.args:
        return False
    target = view.args[0]
    return (
        isinstance(target, ast.Attribute)
        and target.attr == "urlpatterns"
        and isinstance(target.value, ast.Name)
        and target.value.id in api_names
    )


def _route_label(route: ast.AST) -> str:
    if isinstance(route, ast.Constant) and isinstance(route.value, str):
        return route.value or '""'
    return ast.unparse(route)


def _route_and_view(call: ast.Call) -> tuple[str, ast.AST, int] | None:
    if _call_name(call.func) != "path":
        return None
    if len(call.args) < 2:
        return None
    return _route_label(call.args[0]), call.args[1], call.lineno


def _docs_route_and_view(call: ast.Call) -> tuple[str, ast.AST, int] | None:
    if _call_name(call.func) not in {"path", "re_path"}:
        return None
    if len(call.args) < 2:
        return None
    return _route_label(call.args[0]), call.args[1], call.lineno


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _inside_gate(
    node: ast.AST, parents: dict[ast.AST, ast.AST], gates: set[str]
) -> bool:
    current = parents.get(node)
    while current is not None:
        if isinstance(current, ast.Call) and _call_name(current.func) in gates:
            return True
        current = parents.get(current)
    return False


def _scan(root: Path, rel: Path, *, allow_gated_include: bool) -> list[Finding]:
    path = root / rel
    if not path.is_file():
        return [_finding(str(rel), None, f"missing file {rel}")]
    tree = _parse(path)
    if isinstance(tree, Finding):
        return [_finding(str(rel), tree.line, tree.message)]

    gates = _gate_names(tree)
    api_names = _api_names(tree)
    parents = _parents(tree)
    findings: list[Finding] = []
    saw_route = False
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        parsed = _route_and_view(node)
        if parsed is None:
            continue
        saw_route = True
        route, view, line = parsed
        if allow_gated_include and _is_include(view):
            if not isinstance(view, ast.Call) or not _includes_draft_api(
                view, api_names
            ):
                findings.append(
                    _finding(
                        str(rel),
                        line,
                        f"{route} must include the gated draft API urlpatterns",
                    )
                )
            continue
        if _inside_gate(node, parents, gates):
            continue
        findings.append(_finding(str(rel), line, f"{MESSAGE}: {route}"))
    if not saw_route:
        findings.append(_finding(str(rel), None, f"{rel} wires no Pages editor routes"))
    return findings


def _admindocs_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "django.contrib.admindocs":
                for alias in node.names:
                    if alias.name == "urls":
                        names.add(alias.asname or alias.name)
            elif module == "django.contrib":
                for alias in node.names:
                    if alias.name == "admindocs":
                        names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in {
                    "django.contrib.admindocs",
                    "django.contrib.admindocs.urls",
                }:
                    names.add(alias.asname or alias.name)
    return names


def _is_admindocs_target(node: ast.AST, names: set[str]) -> bool:
    if isinstance(node, ast.Constant) and node.value == "django.contrib.admindocs.urls":
        return True
    if isinstance(node, ast.Name):
        return node.id in names
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        if node.value.id not in names:
            return False
        return node.attr in {"urlpatterns", "urls"}
    if (
        isinstance(node, ast.Attribute)
        and node.attr == "urlpatterns"
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "urls"
        and isinstance(node.value.value, ast.Name)
        and node.value.value.id in names
    ):
        return True
    return False


def _gated_include_arg(view: ast.AST, gates: set[str]) -> ast.AST | None:
    if not _is_include(view) or not isinstance(view, ast.Call) or not view.args:
        return None
    arg = view.args[0]
    if isinstance(arg, ast.Call) and _call_name(arg.func) in gates:
        return arg
    return None


def _is_admindocs_route(route: str) -> bool:
    stripped = route.lstrip("^").rstrip("$")
    return stripped in {"admin/doc", "admin/doc/"} or stripped.startswith("admin/doc/")


def _scan_admindocs(root: Path) -> list[Finding]:
    path = root / URLS
    if not path.is_file():
        return [_finding(str(URLS), None, f"missing file {URLS}")]
    tree = _parse(path)
    if isinstance(tree, Finding):
        return [_finding(str(URLS), tree.line, tree.message)]

    gates = _gate_names(tree)
    docs_names = _admindocs_names(tree)
    parents = _parents(tree)
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        parsed = _docs_route_and_view(node)
        if parsed is None:
            continue
        route, view, line = parsed
        gated_arg = _gated_include_arg(view, gates)
        include_target = None
        if _is_include(view) and isinstance(view, ast.Call) and view.args:
            include_target = view.args[0]
            if gated_arg is not None and gated_arg.args:
                include_target = gated_arg.args[0]
        docs_target = include_target is not None and _is_admindocs_target(
            include_target, docs_names
        )
        if not _is_admindocs_route(route) and not docs_target:
            continue
        if _inside_gate(node, parents, gates) or gated_arg is not None:
            continue
        findings.append(_finding(str(URLS), line, f"{ADMINDOCS_MESSAGE}: {route}"))
    return findings


def run(root: Path) -> list[Finding]:
    return (
        _scan(root, EDITOR_URLS, allow_gated_include=True)
        + _scan(root, DRAFT_API, allow_gated_include=False)
        + _scan_admindocs(root)
    )
