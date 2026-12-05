import io
import json
import os
import stat
import subprocess
import tarfile
from pathlib import Path

import pytest

pytestmark = pytest.mark.core

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "update_package_lock.sh"
LOCK = ROOT / "package-lock.json"


def _fake_npm_env(tmp_path, version):
    npm = tmp_path / "npm"
    npm.write_text(
        '#!/bin/sh\n[ "$1" = "--version" ] || exit 99\n'
        f"printf '%s\\n' '{version}'\n",
        encoding="utf-8",
    )
    npm.chmod(npm.stat().st_mode | stat.S_IEXEC)
    return {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}"}


@pytest.mark.parametrize("args", [(), ("--check",)])
def test_dry_run_uses_the_same_npm_11_command(tmp_path, args):
    result = subprocess.run(
        [str(SCRIPT), *args, "--dry-run"],
        env=_fake_npm_env(tmp_path, "11.6.2"),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == (
        "npm install --package-lock-only --ignore-scripts --no-audit --no-fund"
    )


@pytest.mark.parametrize("version", ["10.9.2", "12.0.0"])
def test_rejects_other_npm_versions(tmp_path, version):
    result = subprocess.run(
        [str(SCRIPT), "--check"],
        env=_fake_npm_env(tmp_path, version),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "npm 11 is required" in result.stderr


def test_unknown_argument_exits_2():
    result = subprocess.run([str(SCRIPT), "--apply"], capture_output=True, text=True)
    assert result.returncode == 2
    assert "Unknown argument: --apply" in result.stderr


def test_repository_lockfile_is_up_to_date():
    before = LOCK.read_bytes()
    result = subprocess.run([str(SCRIPT), "--check"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr + result.stdout
    assert LOCK.read_bytes() == before


def _package_tarball(path, manifest):
    contents = json.dumps(manifest).encode()
    entry = tarfile.TarInfo("package/package.json")
    entry.size = len(contents)
    with tarfile.open(path, "w:gz") as tarball:
        tarball.addfile(entry, io.BytesIO(contents))
    return f"file:{path}"


def test_check_rejects_a_stale_nested_override(tmp_path, monkeypatch):
    # The lockfile records paths relative to its project directory.
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setenv("npm_config_cache", str(tmp_path / "cache"))
    monkeypatch.setenv("npm_config_offline", "true")
    old_leaf = _package_tarball(
        tmp_path / "leaf-v1.tgz", {"name": "fixture-leaf", "version": "1.0.0"}
    )
    new_leaf = _package_tarball(
        tmp_path / "leaf-v2.tgz", {"name": "fixture-leaf", "version": "2.0.0"}
    )
    parent = _package_tarball(
        tmp_path / "parent.tgz",
        {
            "name": "fixture-parent",
            "version": "1.0.0",
            "dependencies": {"fixture-leaf": old_leaf},
        },
    )

    project = tmp_path / "project"
    scripts = project / "scripts"
    scripts.mkdir(parents=True)
    script = scripts / SCRIPT.name
    script.write_bytes(SCRIPT.read_bytes())
    script.chmod(SCRIPT.stat().st_mode)
    package = project / "package.json"
    manifest = {"name": "fixture", "dependencies": {"fixture-parent": parent}}
    package.write_text(json.dumps(manifest), encoding="utf-8")

    subprocess.run([str(script)], check=True, capture_output=True)
    lockfile = project / "package-lock.json"
    stale_lock = lockfile.read_bytes()
    assert json.loads(stale_lock)["packages"]["node_modules/fixture-leaf"][
        "version"
    ] == ("1.0.0")
    manifest["overrides"] = {"fixture-parent": {"fixture-leaf": new_leaf}}
    package.write_text(json.dumps(manifest), encoding="utf-8")

    result = subprocess.run([str(script), "--check"], capture_output=True, text=True)
    assert result.returncode == 1
    assert "package-lock.json is out of date" in result.stderr
    assert lockfile.read_bytes() == stale_lock

    subprocess.run([str(script)], check=True, capture_output=True)
    updated_lock = lockfile.read_bytes()
    assert (
        json.loads(updated_lock)["packages"]["node_modules/fixture-leaf"]["version"]
        == "2.0.0"
    )
    result = subprocess.run([str(script), "--check"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr + result.stdout
    assert lockfile.read_bytes() == updated_lock
