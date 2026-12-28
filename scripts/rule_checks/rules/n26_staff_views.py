"""N26 authoring and gallery views require staff.

``n26/AGENTS.md`` says authoring and the component gallery require staff.
A new ``authoring/`` or ``design/`` route that forgets
``@staff_member_required`` still renders for a signed-in player. The
Pages editor under ``authoring/pages/`` uses ``admin_gated_patterns``
and is outside this check. ``authoring_views.recipes`` is the named
exception: it permanently redirects to the staff-gated cookbook page.
Helper functions that take ``request`` but are not wired in
``urls.py`` stay outside the check. This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "n26-staff-views"

N26_URLS = Path("n26/urls.py")
GALLERY_URLS = Path("n26/designsystem/urls.py")

# Import alias in n26/urls.py -> view module.
N26_VIEW_MODULES = {
    "authoring_views": Path("n26/library/views.py"),
    "action_builder_views": Path("n26/library/action_builder_views.py"),
}
PREVIEW_MODULE = Path("n26/core/views/api.py")
GALLERY_VIEW_MODULE = Path("n26/designsystem/views.py")

# Permanent redirect to the staff-gated cookbook page.
EXCEPTIONS = frozenset({("authoring_views", "recipes")})

MESSAGE = (
    "Authoring and the component gallery require staff. "
    "Decorate the view with staff_member_required"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _parse(path: Path) -> ast.AST | Finding:
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError, UnicodeError) as exc:
        return _finding(str(path), None, f"cannot read {path}: {exc}")


def _decorator_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return _decorator_name(node.func)
    return None


def _staff_names(tree: ast.AST) -> set[str]:
    names = {"staff_member_required"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "staff_member_required":
                    names.add(alias.asname or alias.name)
    return names


def _module_views(tree: ast.AST) -> dict[str, tuple[int, bool]]:
    staff = _staff_names(tree)
    found: dict[str, tuple[int, bool]] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            decorated = any(
                _decorator_name(decorator) in staff for decorator in node.decorator_list
            )
            found[node.name] = (node.lineno, decorated)
    return found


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


def _view_ref(view: ast.AST) -> tuple[str, str] | None:
    if isinstance(view, ast.Attribute) and isinstance(view.value, ast.Name):
        return view.value.id, view.attr
    if isinstance(view, ast.Name):
        return "", view.id
    return None


def _load_views(root: Path, rel: Path) -> dict[str, tuple[int, bool]] | Finding:
    path = root / rel
    if not path.is_file():
        return _finding(str(rel), None, f"missing file {rel}")
    tree = _parse(path)
    if isinstance(tree, Finding):
        return _finding(str(rel), tree.line, tree.message)
    return _module_views(tree)


def _check_view(
    views: dict[str, tuple[int, bool]],
    module: Path,
    name: str,
    route: str,
    url_path: Path,
    url_line: int,
) -> Finding | None:
    found = views.get(name)
    if found is None:
        return _finding(
            str(url_path),
            url_line,
            f"{route} wires {name}, which is not a module-level view in {module}",
        )
    line, staff = found
    if staff:
        return None
    return _finding(str(module), line, f"{MESSAGE}: {name}")


def _scan_urls(root: Path, url_rel: Path, *, gallery: bool) -> list[Finding]:
    path = root / url_rel
    if not path.is_file():
        return [_finding(str(url_rel), None, f"missing file {url_rel}")]
    tree = _parse(path)
    if isinstance(tree, Finding):
        return [_finding(str(url_rel), tree.line, tree.message)]

    cache: dict[Path, dict[str, tuple[int, bool]] | Finding] = {}
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        parsed = _route_and_view(node)
        if parsed is None:
            continue
        route, view, line = parsed
        if _is_include(view):
            continue
        ref = _view_ref(view)
        if gallery:
            module = GALLERY_VIEW_MODULE
            if ref is None:
                findings.append(
                    _finding(
                        str(url_rel), line, f"{route} does not name a view function"
                    )
                )
                continue
            alias, name = ref
            if alias not in {"", "views"}:
                findings.append(
                    _finding(
                        str(url_rel),
                        line,
                        f"{route} wires {alias}.{name}; gallery urls use views",
                    )
                )
                continue
        else:
            if not (route.startswith("authoring/") or route == "preview/"):
                continue
            if ref is None:
                findings.append(
                    _finding(
                        str(url_rel), line, f"{route} does not name a view function"
                    )
                )
                continue
            alias, name = ref
            if (alias, name) in EXCEPTIONS:
                continue
            if route == "preview/":
                if alias != "views" or name != "preview_view":
                    findings.append(
                        _finding(
                            str(url_rel),
                            line,
                            "preview/ must wire views.preview_view",
                        )
                    )
                    continue
                module = PREVIEW_MODULE
            elif alias in N26_VIEW_MODULES:
                module = N26_VIEW_MODULES[alias]
            else:
                findings.append(
                    _finding(
                        str(url_rel),
                        line,
                        f"{route} wires {alias}.{name}; authoring urls use "
                        "authoring_views or action_builder_views",
                    )
                )
                continue

        loaded = cache.get(module)
        if loaded is None:
            loaded = _load_views(root, module)
            cache[module] = loaded
        if isinstance(loaded, Finding):
            findings.append(loaded)
            continue
        finding = _check_view(loaded, module, name, route, url_rel, line)
        if finding is not None:
            findings.append(finding)
    return findings


def run(root: Path) -> list[Finding]:
    return _scan_urls(root, N26_URLS, gallery=False) + _scan_urls(
        root, GALLERY_URLS, gallery=True
    )
