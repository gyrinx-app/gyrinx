"""Cotton component files must not end in a newline.

django-cotton emits the file verbatim. A trailing newline lands after the
closing tag and collapses to a space between inline elements, or before a
full stop.

The scan root is ``gyrinx/templates/cotton/``. That library is newline-free.
djlint and ``end-of-file-fixer`` exclude it so they do not put the byte
back. ``n26/core/templates/cotton/`` is excluded from those tools too,
because a few inline components omit the newline, but most of those files
end with one. This rule does not list them.
"""

from pathlib import Path

from rule_checks_finding import Finding

ID = "cotton-newline"

LIBRARY = Path("gyrinx") / "templates" / "cotton"


def run(root: Path) -> list[Finding]:
    """Return one Finding per library component that ends with a newline."""
    base = root / LIBRARY
    if not base.is_dir():
        return []
    findings = []
    for path in sorted(base.rglob("*.html")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        if not data.endswith(b"\n"):
            continue
        findings.append(
            Finding(
                rule=ID,
                path=path.relative_to(root).as_posix(),
                line=data.count(b"\n"),
                message=(
                    "this file ends with a newline; django-cotton emits that byte as a space"
                ),
                severity="error",
            )
        )
    return findings
