"""Compare branch changes against fetched origin/main, falling back to local main only when necessary."""

import importlib.util
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.core

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "microcopy_rule_under_test",
    ROOT / "scripts" / "rule_checks" / "rules" / "microcopy.py",
)
microcopy = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(microcopy)
branch_diff_base = microcopy.branch_diff_base
changed_files = microcopy.changed_files


def test_branch_diff_base_prefers_origin_main():
    assert branch_diff_base(True) == "origin/main"
    assert branch_diff_base(False) == "main"


def test_changed_files_diffs_against_origin_main_when_present(monkeypatch):
    """CI's checkout may have no origin/main ref, so the ref check is stubbed."""
    calls = []

    def fake_run(args, **kwargs):
        calls.append(list(args))
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(microcopy, "_ref_exists", lambda root, ref: True)
    monkeypatch.setattr(microcopy.subprocess, "run", fake_run)
    changed_files(ROOT)
    three_dot = [
        call
        for call in calls
        if call[:3] == ["git", "diff", "--name-only"] and call[-1].endswith("...HEAD")
    ]
    assert three_dot == [["git", "diff", "--name-only", "origin/main...HEAD"]]


def test_changed_files_ignores_a_three_dot_diff_without_a_merge_base(monkeypatch):
    """A two-tip diff would list files the other side changed."""
    calls = []

    def fake_run(args, **kwargs):
        calls.append(list(args))
        if str(args[-1]).endswith("...HEAD"):
            return subprocess.CompletedProcess(
                args, 1, stdout="untouched.html\n", stderr="no merge base"
            )
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(microcopy, "_ref_exists", lambda root, ref: True)
    monkeypatch.setattr(microcopy.subprocess, "run", fake_run)
    paths = changed_files(ROOT)
    assert ["git", "diff", "--name-only", "origin/main...HEAD"] in calls
    assert ["git", "diff", "--name-only", "origin/main", "HEAD"] not in calls
    assert all(path.name != "untouched.html" for path in paths)


def test_changed_files_falls_back_to_main_without_origin(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append(list(args))
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(microcopy, "_ref_exists", lambda root, ref: False)
    monkeypatch.setattr(microcopy.subprocess, "run", fake_run)
    changed_files(ROOT)
    assert ["git", "diff", "--name-only", "main...HEAD"] in calls
    assert ["git", "diff", "--name-only", "origin/main...HEAD"] not in calls


def test_review_instructions_name_origin_main():
    agents = (ROOT / "AGENTS.md").read_text()
    copywriter = (ROOT / ".claude/agents/copywriter.md").read_text()
    plan = (ROOT / ".agents/skills/manual-test-plan/SKILL.md").read_text()
    skill = (ROOT / ".agents/skills/microcopy/SKILL.md").read_text()
    script = (ROOT / "scripts/rule_checks/rules/microcopy.py").read_text()

    assert "git diff origin/main...HEAD" in agents
    assert "git diff origin/main...HEAD" in copywriter
    assert "git diff main...HEAD" not in copywriter
    assert "git diff origin/main...HEAD --name-only" in plan
    assert "git log origin/main..HEAD" in plan
    assert "git diff main --name-only" not in plan
    assert "git log main..HEAD" not in plan
    assert "origin/main...HEAD" in skill
    assert 'f"{base}...HEAD"' in script
    assert '"main...HEAD"' not in script
