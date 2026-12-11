"""Inline Cotton component files must not end in a newline.

django-cotton emits the file verbatim. A trailing newline lands after the
closing tag and collapses to a space between inline elements, or before a
full stop.

``gyrinx/templates/cotton/`` is newline-free, so every file there is
checked. Under ``n26/core/templates/cotton/`` a file is checked only when
it says ``This renders inline``. Block components in that directory may
end with a newline.

djlint and ``end-of-file-fixer`` exclude both directories. They cannot
tell an inline file from a block component, so they must not put the
byte back. ``.editorconfig`` still asks editors to insert a final
newline; this rule is what fails the commit.
"""

from pathlib import Path

from rule_checks_finding import Finding

ID = "cotton-newline"

LIBRARY = Path("gyrinx") / "templates" / "cotton"
N26 = Path("n26") / "core" / "templates" / "cotton"
INLINE = b"This renders inline"


def run(root: Path) -> list[Finding]:
    """Return one Finding per scanned component that ends with a newline."""
    findings = []
    findings.extend(_scan(root, LIBRARY, inline_only=False))
    findings.extend(_scan(root, N26, inline_only=True))
    return findings


def _scan(root: Path, directory: Path, *, inline_only: bool) -> list[Finding]:
    base = root / directory
    if not base.is_dir():
        return []
    findings = []
    for path in sorted(base.rglob("*.html")):
        if not path.is_file():
            continue
        data = path.read_bytes()
        if inline_only and INLINE not in data:
            continue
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
