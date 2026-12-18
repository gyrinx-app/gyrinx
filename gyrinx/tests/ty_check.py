"""Run ty on fixture files that `uv run ty check` does not include.

`[tool.ty.src] exclude` drops `**/tests/**`. Passing a path on the command
line still checks that file, which is how the fixtures stay out of
ci-checks and still run from pytest.
"""

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TY = Path(sys.executable).parent / "ty"


def ty_check(*paths: Path, verbose: bool = False) -> subprocess.CompletedProcess[str]:
    if not paths:
        raise ValueError("ty_check requires a path")
    command = [
        str(TY),
        "check",
        *(str(path) for path in paths),
        "--output-format",
        "concise",
    ]
    if verbose:
        command.append("--verbose")
    return subprocess.run(
        command,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        stdin=subprocess.DEVNULL,
    )
