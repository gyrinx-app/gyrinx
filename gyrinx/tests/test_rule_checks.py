"""The rule-check runner agrees with its fixtures and with this tree."""

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.core

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "rule_checks.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_rule_checks_self_test_and_repo_scan():
    """--self-test proves the fixtures, and the repo scan holds the ceiling."""
    self_test = _run("--self-test")
    repo = _run()
    assert self_test.returncode == 0, self_test.stdout + self_test.stderr
    assert repo.returncode == 0, repo.stdout + repo.stderr
    assert "raw-markup fail: passed" in self_test.stdout
    assert "raw-markup ok: passed" in self_test.stdout
    assert "cotton fail: passed" in self_test.stdout
    assert "cotton ok: passed" in self_test.stdout
    assert "alpine fail: passed" in self_test.stdout
    assert "alpine ok: passed" in self_test.stdout
    assert "raw-markup: ok" in repo.stdout
    assert "cotton: ok" in repo.stdout
    assert "alpine: ok" in repo.stdout
