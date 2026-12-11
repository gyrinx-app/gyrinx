"""Gallery demo directories must match a catalog component slug.

The component page loads
``n26/designsystem/templates/designsystem/demos/<slug>/`` using the
``slug`` keyword on ``Component`` in ``n26/designsystem/catalog.py``.
A directory with another name is never rendered, and the page says
"No examples yet". A slug with no directory, or a directory with no
``.html`` file, does the same.

Slugs are string literals. A computed ``slug=`` is not read.

``demos/refinement/`` is the refinement lab. ``refinement.py`` loads it
with ``demos_for("refinement")``. It is not a catalog component.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "gallery-demos"

CATALOG = Path("n26/designsystem/catalog.py")
DEMOS = Path("n26/designsystem/templates/designsystem/demos")

# refinement.py calls demos_for("refinement") for the lab's before/after
# pairs. That directory is not a Component slug.
EXCEPTIONS = frozenset({"refinement"})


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


def _slugs(catalog: Path) -> dict[str, int]:
    """First ``Component(slug="...")`` literal for each slug, with its line."""
    tree = ast.parse(catalog.read_text(encoding="utf-8"), filename=str(catalog))
    found: dict[str, int] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) != "Component":
            continue
        for keyword in node.keywords:
            if keyword.arg != "slug":
                continue
            value = keyword.value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                found.setdefault(value.value, keyword.lineno)
            break
    return found


def _html(directory: Path) -> bool:
    return any(
        child.is_file() and child.suffix == ".html" for child in directory.iterdir()
    )


def _directories(demos: Path) -> dict[str, Path]:
    if not demos.is_dir():
        return {}
    return {path.name: path for path in sorted(demos.iterdir()) if path.is_dir()}


def run(root: Path) -> list[Finding]:
    """Return a Finding for a mismatched, missing, or empty demo directory."""
    catalog = root / CATALOG
    rel_catalog = _rel(root, catalog)
    if not catalog.is_file():
        return [
            _finding(
                rel_catalog,
                None,
                "missing catalog; demo directories are checked against Component.slug",
            )
        ]
    try:
        slugs = _slugs(catalog)
    except (OSError, SyntaxError, UnicodeError) as exc:
        return [_finding(rel_catalog, None, f"cannot read catalog slugs: {exc}")]

    directories = _directories(root / DEMOS)
    findings: list[Finding] = []
    for name, path in directories.items():
        rel = _rel(root, path)
        if name in slugs:
            if not _html(path):
                findings.append(
                    _finding(
                        rel,
                        None,
                        'no .html demo, so the gallery page says "No examples yet"',
                    )
                )
            continue
        if name in EXCEPTIONS:
            continue
        findings.append(
            _finding(
                rel,
                None,
                "not a catalog slug; the gallery loads demos/<slug>/ and "
                'otherwise says "No examples yet"',
            )
        )
    demos_rel = _rel(root, root / DEMOS)
    for slug, line in sorted(slugs.items(), key=lambda item: (item[1], item[0])):
        if slug in directories:
            continue
        findings.append(
            _finding(
                rel_catalog,
                line,
                f"slug {slug!r} has no {demos_rel}/{slug}/ directory, so the "
                'gallery page says "No examples yet"',
            )
        )
    return findings
