import ast
import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "gallery-demos"

CATALOG = Path("n26/designsystem/catalog.py")
DEMOS = Path("n26/designsystem/templates/designsystem/demos")

REACT_DEMOS = Path("n26/frontend/islands/gallery-examples")

LOADED_OUTSIDE_CATALOG = frozenset({"refinement"})

# demos.py sorts filenames and strips ^(\d+)[-_] for the slug. Two digits
# keep that sort numeric through 99. The separator is a hyphen and the
# slug is lowercase, including under demos/refinement/. Two stems that
# strip to one slug share id demo-{slug}.
_FILENAME = re.compile(r"\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*\.html")
_REACT_FILENAME = re.compile(r"\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*\.tsx")
_ORDER = re.compile(r"^(\d+)[-_]")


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


def _slugs(catalog: Path) -> dict[str, tuple[int, bool]]:
    tree = ast.parse(catalog.read_text(encoding="utf-8"), filename=str(catalog))
    found: dict[str, tuple[int, bool]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or _call_name(node) != "Component":
            continue
        react_only = any(keyword.arg == "react_only" for keyword in node.keywords)
        for keyword in node.keywords:
            if keyword.arg != "slug":
                continue
            value = keyword.value
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                found.setdefault(value.value, (keyword.lineno, react_only))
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


def _bad_filenames(root: Path, demos: Path) -> list[Finding]:
    if not demos.is_dir():
        return []
    findings: list[Finding] = []
    for path in sorted(demos.rglob("*.html")):
        if _FILENAME.fullmatch(path.name):
            continue
        findings.append(
            _finding(
                _rel(root, path),
                None,
                "rename to NN-name.html (two digits, a hyphen, then a lowercase "
                "slug); demos.py sorts these names and strips the leading digits "
                "for the slug",
            )
        )
    return findings


def _slug_collisions(root: Path, demos: Path) -> list[Finding]:
    if not demos.is_dir():
        return []
    grouped: dict[tuple[Path, str], list[Path]] = {}
    for path in sorted(demos.rglob("*.html")):
        slug = _ORDER.sub("", path.stem)
        grouped.setdefault((path.parent, slug), []).append(path)
    findings: list[Finding] = []
    for (directory, slug), paths in sorted(
        grouped.items(), key=lambda item: (_rel(root, item[0][0]), item[0][1])
    ):
        if len(paths) < 2:
            continue
        names = ", ".join(path.name for path in paths)
        findings.append(
            _finding(
                _rel(root, directory),
                None,
                f'{names} strip to the same slug {slug!r}, so each is id="demo-{slug}"',
            )
        )
    return findings


def run(root: Path) -> list[Finding]:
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
        if name in LOADED_OUTSIDE_CATALOG:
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
    for slug, (line, react_only) in sorted(slugs.items(), key=lambda item: item[1]):
        if react_only:
            examples = root / REACT_DEMOS / slug
            if not any(
                path.is_file() and _REACT_FILENAME.fullmatch(path.name)
                for path in examples.glob("*.tsx")
            ):
                findings.append(
                    _finding(
                        rel_catalog,
                        line,
                        f"React-only component {slug!r} needs a numbered demo "
                        f"at {REACT_DEMOS}/{slug}/NN-name.tsx",
                    )
                )
            continue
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
    demos = root / DEMOS
    findings.extend(_bad_filenames(root, demos))
    findings.extend(_slug_collisions(root, demos))
    return findings
