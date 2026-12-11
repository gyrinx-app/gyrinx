"""A ``within=`` spec must not also be a leaf create verb.

``within`` narrows a picker only when the form is given a carrier.
``create()`` in ``n26/library/views.py`` builds a ``LEAF_KINDS`` form
without one, so that picker lists every row.

``create_slot`` is the exception. The scratch page has no slot type, so
it lists every picklist, and ``create_slot()`` rejects a list of another
type. The slot-type page passes the carrier, so the same spec narrows
there.

This module does not import Django.
"""

import ast
from pathlib import Path

from rule_checks_finding import Finding

ID = "spec-within"

SPECS = Path("n26/library/specs.py")
VIEWS = Path("n26/library/views.py")

# Scratch page: no slot type, so the picker lists every picklist.
LEAF_EXCEPTIONS = frozenset({"create_slot"})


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


def _authoring_verb(node: ast.AST) -> str | None:
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "authoring"
    ):
        return node.attr
    return None


def _uses_within(spec: ast.Call) -> int | None:
    """Line of a ``within=`` that narrows, or None when the spec has none."""
    for node in ast.walk(spec):
        if not isinstance(node, ast.keyword) or node.arg != "within":
            continue
        value = node.value
        if isinstance(value, ast.Constant) and value.value == "":
            continue
        return node.lineno
    return None


def _leaf_verbs(tree: ast.AST, path: str) -> dict[str, list[tuple[str, int]]] | Finding:
    found: dict[str, list[tuple[str, int]]] | None = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
            value = node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
            value = node.value
        else:
            continue
        if not any(
            isinstance(target, ast.Name) and target.id == "LEAF_KINDS"
            for target in targets
        ):
            continue
        if not isinstance(value, ast.Dict):
            return _finding(
                path, node.lineno, "LEAF_KINDS is not a dict of string verbs"
            )
        verbs: dict[str, list[tuple[str, int]]] = {}
        for key, item in zip(value.keys, value.values, strict=True):
            if not (
                isinstance(key, ast.Constant)
                and isinstance(key.value, str)
                and isinstance(item, ast.Constant)
                and isinstance(item.value, str)
            ):
                return _finding(
                    path,
                    item.lineno,
                    "LEAF_KINDS entries must be string literals so spec-within can see them",
                )
            verbs.setdefault(item.value, []).append((key.value, item.lineno))
        found = verbs
    if found is None:
        return _finding(path, None, "LEAF_KINDS is missing")
    return found


def _parse(path: Path, root: Path) -> ast.AST | Finding:
    rel = _rel(root, path)
    if not path.is_file():
        return _finding(rel, None, "missing file")
    try:
        return ast.parse(path.read_text(encoding="utf-8"), filename=rel)
    except (OSError, SyntaxError, UnicodeError) as exc:
        return _finding(rel, None, f"cannot read: {exc}")


def run(root: Path) -> list[Finding]:
    specs_path = root / SPECS
    views_path = root / VIEWS
    specs_tree = _parse(specs_path, root)
    if isinstance(specs_tree, Finding):
        return [specs_tree]
    views_tree = _parse(views_path, root)
    if isinstance(views_tree, Finding):
        return [views_tree]
    views_rel = _rel(root, views_path)
    leaves = _leaf_verbs(views_tree, views_rel)
    if isinstance(leaves, Finding):
        return [leaves]

    specs_rel = _rel(root, specs_path)
    findings: list[Finding] = []
    for spec in ast.walk(specs_tree):
        if not isinstance(spec, ast.Call) or _call_name(spec) != "Spec":
            continue
        line = _uses_within(spec)
        if line is None:
            continue
        if not spec.args:
            findings.append(
                _finding(
                    specs_rel,
                    line,
                    "this spec uses within= but has no verb, so spec-within "
                    "cannot tell whether a create page builds it without a carrier",
                )
            )
            continue
        verb = _authoring_verb(spec.args[0])
        if verb is None:
            findings.append(
                _finding(
                    specs_rel,
                    line,
                    "this spec uses within= but its verb is not authoring.<name>, "
                    "so spec-within cannot tell whether a create page builds it "
                    "without a carrier",
                )
            )
            continue
        if verb in LEAF_EXCEPTIONS:
            continue
        kinds = leaves.get(verb)
        if not kinds:
            continue
        named = ", ".join(f"LEAF_KINDS[{kind!r}]" for kind, _line in kinds)
        findings.append(
            _finding(
                specs_rel,
                line,
                f"{verb} uses within= and {named} names it; the create page "
                "builds that form without a carrier, so the picker lists every row",
            )
        )
    return findings
