"""Generated N23 CSS stays out of git.

``n23/core/static/AGENTS.md`` and ``.github/copilot-instructions.md`` say
not to commit generated CSS under ``n23/core/static/core/css/``.
``npm run css`` writes those files. ``.gitignore`` already lists the
directory, but ``git add -f`` still tracks them. A committed stylesheet
then drifts from the SCSS source.

A local build writes the files on disk. The checkout scan reads the git
index, so an ignored build output does not fail. Self-test copies are
not a git checkout, so that scan reads files on disk. This module does
not import Django.
"""

import shutil
import subprocess  # nosec B404 — runs one fixed git command to list tracked CSS
from pathlib import Path

from rule_checks_finding import Finding

ID = "generated-css"
CSS_DIR = "n23/core/static/core/css"

MESSAGE = (
    "Do not commit generated CSS under n23/core/static/core/css/. "
    "Build it with npm run css"
)


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _is_generated_css(rel: str) -> bool:
    prefix = CSS_DIR + "/"
    if not rel.startswith(prefix):
        return False
    return rel.endswith(".css") or rel.endswith(".css.map")


def _git_tracked(root: Path) -> list[str] | None:
    """Return tracked generated CSS paths, or None when root is not a checkout."""
    if not (root / ".git").exists():
        return None
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git is not on PATH")
    result = subprocess.run(
        [git, "-C", str(root), "ls-files", "-z", "--", CSS_DIR],
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        detail = (
            result.stderr.decode("utf-8", "replace").strip() or "git ls-files failed"
        )
        raise RuntimeError(detail)
    paths = []
    for raw in result.stdout.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8")
        if _is_generated_css(rel):
            paths.append(rel)
    return paths


def _disk_paths(root: Path) -> list[str]:
    base = root / CSS_DIR
    if not base.is_dir():
        return []
    paths = []
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if _is_generated_css(rel):
            paths.append(rel)
    return paths


def run(root: Path) -> list[Finding]:
    """Return one finding per tracked generated CSS file."""
    try:
        tracked = _git_tracked(root)
    except RuntimeError as exc:
        return [_finding(CSS_DIR, None, str(exc))]
    paths = _disk_paths(root) if tracked is None else tracked
    return [_finding(path, None, MESSAGE) for path in paths]
