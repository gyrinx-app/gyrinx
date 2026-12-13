"""ty checks the traced signature.

The fixtures live under tests/, which `uv run ty check` excludes, so the
deliberate errors stay out of ci-checks. This module runs ty on them.
Reverting `traced` to an untyped Callable makes the good fixture's
`assert_type` calls fail and the bad calls stop being rejected.
"""

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.core

REPO_ROOT = Path(__file__).resolve().parents[2]
TY = Path(sys.executable).parent / "ty"
FIXTURES = Path(__file__).parent / "ty_traced"


def _ty(path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(TY), "check", str(path), "--output-format", "concise"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        stdin=subprocess.DEVNULL,
    )


def test_traced_signature_fixture_typechecks():
    assert TY.is_file()
    result = _ty(FIXTURES / "signature_good.py")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "error[" not in output


def test_traced_signature_fixture_rejects_bad_calls():
    result = _ty(FIXTURES / "signature_bad.py")
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "warning[" not in output
    assert output.count("error[invalid-argument-type]") == 8
    assert output.count("error[missing-argument]") == 2
    assert output.count("error[too-many-positional-arguments]") == 2
    assert 'found `Literal["x"]`' in output
