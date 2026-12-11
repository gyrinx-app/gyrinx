"""A non-empty catalog template path must name a file.

``designsystem.introspect.api_for`` returns None when the relative path is
missing, and the props table then says the template could not be read.
The file check uses that function's roots: ``n26/core/templates/cotton/ui/``,
``n26/core/templates/cotton/``, and the installed django-cotton-ui
``templates/cotton/ui/`` directory.

Only string literals are read. An empty string or None is not a path.
"""

import ast
import importlib.util
from pathlib import Path

from rule_checks_finding import Finding

ID = "gallery-template"

CATALOG = Path("n26/designsystem/catalog.py")
LOCAL = Path("n26/core/templates/cotton")

# Field order on the dataclass: Component(slug, tag, template), Part(tag, template).
_POSITIONAL = {"Component": 2, "Part": 1}


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _call_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _template_expr(node: ast.Call, positional: int) -> ast.expr | None:
    for keyword in node.keywords:
        if keyword.arg == "template":
            return keyword.value
    if len(node.args) > positional:
        return node.args[positional]
    return None


def _declarations(catalog: Path) -> list[tuple[int, str]]:
    tree = ast.parse(catalog.read_text(encoding="utf-8"), filename=str(catalog))
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        index = _POSITIONAL.get(_call_name(node) or "")
        if index is None:
            continue
        expr = _template_expr(node, index)
        if not isinstance(expr, ast.Constant) or not isinstance(expr.value, str):
            continue
        if expr.value == "":
            continue
        found.append((expr.lineno, expr.value))
    return found


def _kit_ui_root() -> Path | None:
    spec = importlib.util.find_spec("django_cotton_ui")
    origin = getattr(spec, "origin", None) if spec is not None else None
    if not origin:
        return None
    root = Path(origin).resolve().parent / "templates" / "cotton" / "ui"
    if root.is_dir():
        return root
    return None


def _roots(root: Path) -> tuple[Path, ...]:
    local = root / LOCAL
    roots = [local / "ui", local]
    kit = _kit_ui_root()
    if kit is not None:
        roots.append(kit)
    return tuple(roots)


def _is_template_file(relative: str, roots: tuple[Path, ...]) -> bool:
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        return False
    return any((base / path).is_file() for base in roots)


def run(root: Path) -> list[Finding]:
    """Return one Finding per template path that is not a file."""
    catalog = root / CATALOG
    rel_catalog = _rel(root, catalog)
    if not catalog.is_file():
        return [
            _finding(
                rel_catalog,
                None,
                "missing catalog; template paths are checked against component files",
            )
        ]
    try:
        declared = _declarations(catalog)
    except (OSError, SyntaxError, UnicodeError) as exc:
        return [_finding(rel_catalog, None, f"cannot read catalog templates: {exc}")]

    roots = _roots(root)
    findings: list[Finding] = []
    for line, relative in sorted(declared, key=lambda item: (item[0], item[1])):
        if _is_template_file(relative, roots):
            continue
        findings.append(
            _finding(
                rel_catalog,
                line,
                f"template {relative!r} does not resolve, so the gallery "
                "cannot read its props",
            )
        )
    return findings
