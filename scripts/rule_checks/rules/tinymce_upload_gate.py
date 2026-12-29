"""TinyMCE upload requires login and POST.

``docs/security/data-flows/media.md`` says TinyMCE requires login, POST
and CSRF. The wired view is ``tinymce_upload`` at ``tinymce/upload/``.
A missing ``@login_required`` lets an anonymous caller store a public
media object. A missing ``@require_POST`` lets a GET write. CSRF stays
on Django middleware; ``no-csrf-exempt`` already rejects
``csrf_exempt`` on this view. ``@csrf_protect`` is the current
decorator and is not required: middleware already covers a POST.
An aliased decorator import stays allowed. A package re-export of
``tinymce_upload`` must import that name from ``views.upload``.
Pages editor uploads use the editor gate and are outside this check.
This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "tinymce-upload-gate"

URLS = Path("n23/core/urls/misc.py")
VIEWS_INIT = Path("n23/core/views/__init__.py")
UPLOAD_VIEW = Path("n23/core/views/upload.py")
ROUTE = "tinymce/upload/"
VIEW_NAME = "tinymce_upload"

LOGIN_MESSAGE = "TinyMCE upload requires login. Decorate the view with login_required"
POST_MESSAGE = "TinyMCE upload requires POST. Decorate the view with require_POST"
CSRF_MESSAGE = (
    "TinyMCE upload keeps Django CSRF. Do not decorate the view with csrf_exempt"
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


def _imported_names(tree: ast.AST, original: str) -> set[str]:
    names = {original}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == original:
                    names.add(alias.asname or alias.name)
    return names


def _route_and_view(call: ast.Call) -> tuple[str, ast.AST, int] | None:
    if not isinstance(call.func, ast.Name) or call.func.id != "path":
        return None
    if len(call.args) < 2:
        return None
    route = call.args[0]
    if not isinstance(route, ast.Constant) or not isinstance(route.value, str):
        return None
    return route.value, call.args[1], call.lineno


def _view_attr(view: ast.AST) -> str | None:
    if isinstance(view, ast.Name):
        return view.id
    if isinstance(view, ast.Attribute):
        return view.attr
    return None


def _reexport_module(tree: ast.AST, name: str) -> Path | None:
    """Return the upload module when ``name`` is imported from it unchanged."""
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom) or node.module is None:
            continue
        for alias in node.names:
            local = alias.asname or alias.name
            if local != name:
                continue
            from_upload = (node.level and node.module == "upload") or (
                node.module.endswith(".upload") or node.module == "upload"
            )
            if from_upload and alias.name == VIEW_NAME:
                return UPLOAD_VIEW
            return None
    return None


def _load_view(root: Path, module: Path) -> tuple[int, set[str]] | Finding:
    path = root / module
    if not path.is_file():
        return _finding(str(module), None, f"missing file {module}")
    tree = _parse(path)
    if isinstance(tree, Finding):
        return _finding(str(module), tree.line, tree.message)
    login = _imported_names(tree, "login_required")
    post = _imported_names(tree, "require_POST")
    exempt = _imported_names(tree, "csrf_exempt")
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == VIEW_NAME:
            found = {_decorator_name(decorator) for decorator in node.decorator_list}
            flags = set()
            if found & login:
                flags.add("login")
            if found & post:
                flags.add("post")
            if found & exempt:
                flags.add("exempt")
            return node.lineno, flags
    return _finding(
        str(module), None, f"{VIEW_NAME} is not a module-level view in {module}"
    )


def run(root: Path) -> list[Finding]:
    url_path = root / URLS
    if not url_path.is_file():
        return [_finding(str(URLS), None, f"missing file {URLS}")]
    tree = _parse(url_path)
    if isinstance(tree, Finding):
        return [_finding(str(URLS), tree.line, tree.message)]

    wired: tuple[ast.AST, int] | None = None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        parsed = _route_and_view(node)
        if parsed is None:
            continue
        route, view, line = parsed
        if route == ROUTE:
            wired = (view, line)
            break
    if wired is None:
        return [_finding(str(URLS), None, f"missing route {ROUTE}")]

    view, line = wired
    name = _view_attr(view)
    if name != VIEW_NAME:
        return [
            _finding(
                str(URLS),
                line,
                f"{ROUTE} must wire {VIEW_NAME}",
            )
        ]

    module = UPLOAD_VIEW
    init_path = root / VIEWS_INIT
    if isinstance(view, ast.Attribute) and init_path.is_file():
        init_tree = _parse(init_path)
        if isinstance(init_tree, Finding):
            return [_finding(str(VIEWS_INIT), init_tree.line, init_tree.message)]
        reexported = _reexport_module(init_tree, VIEW_NAME)
        if reexported is None:
            return [
                _finding(
                    str(VIEWS_INIT),
                    None,
                    f"{VIEW_NAME} must be imported from n23.core.views.upload",
                )
            ]
        module = reexported

    loaded = _load_view(root, module)
    if isinstance(loaded, Finding):
        return [loaded]
    func_line, flags = loaded
    findings: list[Finding] = []
    if "login" not in flags:
        findings.append(
            _finding(str(module), func_line, f"{LOGIN_MESSAGE}: {VIEW_NAME}")
        )
    if "post" not in flags:
        findings.append(
            _finding(str(module), func_line, f"{POST_MESSAGE}: {VIEW_NAME}")
        )
    if "exempt" in flags:
        findings.append(
            _finding(str(module), func_line, f"{CSRF_MESSAGE}: {VIEW_NAME}")
        )
    return findings
