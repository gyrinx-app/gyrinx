"""N26 display modules build plain dataclasses, not HTML.

``n26/core/AGENTS.md`` says renderers get plain dataclasses and nothing
in ``render.py`` builds HTML. ``n26/AGENTS.md`` says each display
surface is a plain dataclass before rendering. Web templates and
``n26.core.render_text`` consume the same structures, so markup built
in Python shows up as tags on the text and print paths and can skip
template escaping.

The scan reads the display modules that assemble those structures:
``render.py``, ``browse.py``, ``hire.py``, ``card.py``, ``effects.py``,
``rows.py``, ``notes.py``, ``listing.py``, ``owned.py``, ``preview.py``,
``access.py``, and ``render_text.py``. Views and template tags still
build HTML. ``format_html``, ``mark_safe``, ``django.utils.html``,
``django.utils.safestring``, and a string that contains an HTML tag
fail. A stored lore or notes field may still hold untrusted HTML; the
check looks at the Python source, not at that data. Concatenating
``"<"`` with a tag name is outside the check. This module does not
import Django.
"""

import ast
import re
from pathlib import Path

from rule_checks_finding import Finding

ID = "no-render-html"
DISPLAY_FILES = (
    Path("n26/core/render.py"),
    Path("n26/core/browse.py"),
    Path("n26/core/hire.py"),
    Path("n26/core/card.py"),
    Path("n26/core/effects.py"),
    Path("n26/core/rows.py"),
    Path("n26/core/notes.py"),
    Path("n26/core/listing.py"),
    Path("n26/core/owned.py"),
    Path("n26/core/preview.py"),
    Path("n26/core/access.py"),
    Path("n26/core/render_text.py"),
)
SKIP_PARTS = {
    "node_modules",
    ".venv",
    "venv",
    "staticfiles",
    "__pycache__",
    ".git",
}
BANNED_NAMES = frozenset(
    {
        "format_html",
        "format_html_join",
        "mark_safe",
        "SafeString",
        "SafeText",
    }
)
BANNED_MODULES = frozenset(
    {
        "django.utils.html",
        "django.utils.safestring",
    }
)
HTML_TAG = re.compile(r"</?[A-Za-z!]")

MESSAGE = "N26 display modules return plain dataclasses. Do not build HTML there"


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _banned_module(name: str | None) -> bool:
    if not name:
        return False
    return name in BANNED_MODULES or any(
        name.startswith(module + ".") for module in BANNED_MODULES
    )


def _joined_text(node: ast.JoinedStr) -> str:
    parts = []
    for value in node.values:
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            parts.append(value.value)
    return "".join(parts)


def _scan_tree(tree: ast.AST, rel: str) -> list[Finding]:
    findings: list[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _banned_module(alias.name):
                    findings.append(
                        _finding(rel, node.lineno, f"{MESSAGE}: import {alias.name}")
                    )
        elif isinstance(node, ast.ImportFrom):
            if _banned_module(node.module):
                findings.append(
                    _finding(
                        rel,
                        node.lineno,
                        f"{MESSAGE}: import {node.module}",
                    )
                )
            for alias in node.names:
                if alias.name in BANNED_NAMES:
                    findings.append(
                        _finding(
                            rel,
                            node.lineno,
                            f"{MESSAGE}: import {alias.name}",
                        )
                    )
        elif isinstance(node, ast.Name) and node.id in BANNED_NAMES:
            findings.append(_finding(rel, node.lineno, f"{MESSAGE}: {node.id}"))
        elif isinstance(node, ast.Attribute) and node.attr in BANNED_NAMES:
            findings.append(_finding(rel, node.lineno, f"{MESSAGE}: {node.attr}"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if HTML_TAG.search(node.value):
                findings.append(
                    _finding(rel, node.lineno, f"{MESSAGE}: HTML tag in a string")
                )
        elif isinstance(node, ast.JoinedStr) and HTML_TAG.search(_joined_text(node)):
            findings.append(
                _finding(rel, node.lineno, f"{MESSAGE}: HTML tag in a string")
            )
    return findings


def _scan_file(path: Path, rel: str) -> list[Finding]:
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [_finding(rel, None, f"{MESSAGE}: {exc}")]
    try:
        tree = ast.parse(source, filename=rel)
    except SyntaxError as exc:
        return [_finding(rel, exc.lineno, f"{MESSAGE}: {exc.msg}")]
    return _scan_tree(tree, rel)


def run(root: Path) -> list[Finding]:
    """Return one finding per HTML construction in an N26 display module."""
    findings: list[Finding] = []
    for relative in DISPLAY_FILES:
        path = root / relative
        if not path.is_file():
            continue
        if any(part in SKIP_PARTS for part in path.parts):
            continue
        findings.extend(_scan_file(path, relative.as_posix()))
    return findings
