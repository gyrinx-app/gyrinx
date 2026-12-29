#!/usr/bin/env python3
"""Run rules the stock linters cannot express.

    python scripts/rule_checks.py
    python scripts/rule_checks.py raw-markup
    python scripts/rule_checks.py cotton
    python scripts/rule_checks.py alpine
    python scripts/rule_checks.py microcopy
    python scripts/rule_checks.py safe
    python scripts/rule_checks.py cotton-newline
    python scripts/rule_checks.py gallery-demos
    python scripts/rule_checks.py gallery-extends
    python scripts/rule_checks.py gallery-meta
    python scripts/rule_checks.py gallery-template
    python scripts/rule_checks.py n26-apps
    python scripts/rule_checks.py spec-within
    python scripts/rule_checks.py setting-groups
    python scripts/rule_checks.py hash-comment
    python scripts/rule_checks.py icon-class
    python scripts/rule_checks.py badge-class
    python scripts/rule_checks.py small-class
    python scripts/rule_checks.py muted-class
    python scripts/rule_checks.py alert-icon
    python scripts/rule_checks.py inline-colour
    python scripts/rule_checks.py pack-archive
    python scripts/rule_checks.py n26-n23-routes
    python scripts/rule_checks.py n26-n23-tags
    python scripts/rule_checks.py n26-root-fixtures
    python scripts/rule_checks.py n26-n23-fixtures
    python scripts/rule_checks.py no-testcase
    python scripts/rule_checks.py generated-css
    python scripts/rule_checks.py no-render-html
    python scripts/rule_checks.py cotton-comment
    python scripts/rule_checks.py n26-staff-views
    python scripts/rule_checks.py no-archived-default-manager
    python scripts/rule_checks.py debug-views-404
    python scripts/rule_checks.py pages-admin-gate
    python scripts/rule_checks.py tinymce-upload-gate
    python scripts/rule_checks.py n23-handler-atomic
    python scripts/rule_checks.py --self-test
    python scripts/rule_checks.py raw-markup --update
    python scripts/rule_checks.py alpine --update
    python scripts/rule_checks.py safe --update
    python scripts/rule_checks.py raw-markup --list btn
    python scripts/rule_checks.py --hook
    python scripts/rule_checks.py microcopy --hook

Error findings exit 1. Warnings print and exit 0. ``--hook`` prints
warnings on stderr and exits 2 when the only findings are warnings, so a
Claude or Cursor hook can feed them back. A PostToolUse JSON payload on
stdin is passed to a rule that accepts ``hook_payload``. The hook and CI
do not pass ``--update``.

``scripts/rule_checks/`` holds rules, baselines, and examples. It is not a
package: an ``__init__.py`` there would shadow this module.
"""

from __future__ import annotations

import argparse
import importlib.util
import inspect
import json
import shutil
import sys
import tempfile
from pathlib import Path


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _rules_dir() -> Path:
    return Path(__file__).resolve().parent / "rule_checks"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def discover() -> list:
    """Load every rule module under scripts/rule_checks/rules/."""
    directory = _rules_dir()
    _load("rule_checks_finding", directory / "finding.py")
    _load("rule_checks_allow", directory / "allow.py")
    _load("rule_checks_html_class", directory / "html_class.py")
    rules = []
    seen: dict[str, Path] = {}
    for path in sorted((directory / "rules").glob("*.py")):
        if path.name.startswith("_"):
            continue
        module = _load(f"rule_checks_rule_{path.stem}", path)
        rule_id = getattr(module, "ID", None)
        run = getattr(module, "run", None)
        if not isinstance(rule_id, str) or not callable(run):
            print(f"{path}: a rule module needs ID and run()", file=sys.stderr)
            raise SystemExit(2)
        if rule_id in seen:
            print(
                f"duplicate rule id {rule_id}: {seen[rule_id]} and {path}",
                file=sys.stderr,
            )
            raise SystemExit(2)
        seen[rule_id] = path
        rules.append(module)
    return rules


def _select(rules: list, names: list[str]) -> list | None:
    if not names:
        return rules
    by_id = {rule.ID: rule for rule in rules}
    missing = [name for name in names if name not in by_id]
    if missing:
        known = ", ".join(sorted(by_id)) or "(none)"
        print(
            f"unknown rule: {', '.join(missing)} (known: {known})",
            file=sys.stderr,
        )
        return None
    return [by_id[name] for name in names]


def _accepts(rule, name: str) -> bool:
    parameters = inspect.signature(rule.run).parameters
    if name in parameters:
        return True
    return any(
        parameter.kind == inspect.Parameter.VAR_KEYWORD
        for parameter in parameters.values()
    )


def call_run(
    rule, root: Path, *, update: bool, hook_payload: dict | None = None
) -> list:
    if update and not _accepts(rule, "update"):
        print(f"{rule.ID}: --update is not supported", file=sys.stderr)
        raise SystemExit(2)
    kwargs = {}
    if _accepts(rule, "update"):
        kwargs["update"] = update
    if hook_payload is not None and _accepts(rule, "hook_payload"):
        kwargs["hook_payload"] = hook_payload
    return list(rule.run(root, **kwargs))


def _format(finding) -> str:
    formatter = getattr(finding, "format", None)
    if callable(formatter):
        return formatter()
    return str(finding)


def _is_warn(finding) -> bool:
    return getattr(finding, "severity", "error") == "warn"


def _hook_payload() -> dict | None:
    """PostToolUse JSON on stdin, or None when the CLI should scan files.

    A terminal and an empty stdin keep the file scan, which is how
    ``--hook`` reports a warning written on disk. A JSON object is the
    edit payload and is not a file scan.
    """
    stdin = sys.stdin
    if stdin is None or stdin.isatty():
        return None
    try:
        raw = stdin.read()
    except OSError, ValueError:
        return None
    if not raw.strip():
        return None
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    return payload


def scan(
    rules: list,
    root: Path,
    *,
    update: bool,
    hook: bool,
    hook_payload: dict | None = None,
) -> int:
    errors = 0
    warns = 0
    # stderr is what a hook exit of 2 feeds back to the agent.
    finding_out = sys.stderr if hook else sys.stdout
    for rule in rules:
        findings = call_run(
            rule, root, update=update, hook_payload=hook_payload if hook else None
        )
        for finding in findings:
            print(_format(finding), file=finding_out)
            if _is_warn(finding):
                warns += 1
            else:
                errors += 1
        if findings or update:
            continue
        count = getattr(rule.run, "site_count", None)
        if isinstance(count, int):
            noun = "site" if count == 1 else "sites"
            print(f"{rule.ID}: ok ({count} {noun} at baseline)")
        else:
            print(f"{rule.ID}: ok")
    if errors:
        return 1
    if warns and hook:
        return 2
    return 0


def self_test(rules: list) -> int:
    """Copy each rule's fail/ and ok/ trees and require the matching result."""
    failed = False
    for rule in rules:
        for label, expect in (("fail", True), ("ok", False)):
            source = _rules_dir() / "examples" / rule.ID / label
            if not source.is_dir():
                print(
                    f"{rule.ID} {label}: missing scripts/rule_checks/examples/{rule.ID}/{label}",
                    file=sys.stderr,
                )
                failed = True
                continue
            with tempfile.TemporaryDirectory() as tmp:
                dest = Path(tmp) / "root"
                shutil.copytree(source, dest)
                findings = call_run(rule, dest, update=False)
            if (len(findings) > 0) == expect:
                print(f"{rule.ID} {label}: passed")
                continue
            failed = True
            wanted = "a finding" if expect else "no findings"
            print(f"{rule.ID} {label}: expected {wanted}", file=sys.stderr)
            for finding in findings:
                print(_format(finding), file=sys.stderr)
    return 1 if failed else 0


def list_pattern(rule, root: Path, pattern: str) -> int:
    lister = getattr(rule, "list_sites", None)
    if not callable(lister):
        print(f"{rule.ID}: does not list sites", file=sys.stderr)
        return 2
    try:
        sites = lister(root, pattern)
    except ValueError as exc:
        print(f"{rule.ID}: {exc}", file=sys.stderr)
        return 2
    for site in sites:
        print(site)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run repository rule checks.")
    parser.add_argument("rules", nargs="*", metavar="RULE")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Require findings in examples/<id>/fail and none in ok.",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Rewrite baselines. The hook and CI do not pass this.",
    )
    parser.add_argument(
        "--hook",
        action="store_true",
        help=(
            "Exit 2 when the only findings are warnings. "
            "A PostToolUse JSON object on stdin is scanned as the edit."
        ),
    )
    parser.add_argument(
        "--list",
        metavar="PATTERN",
        help="Print sites for one rule's pattern.",
    )
    args = parser.parse_args(argv)
    if args.self_test and (args.update or args.hook or args.list is not None):
        print(
            "--self-test does not combine with --update, --hook, or --list",
            file=sys.stderr,
        )
        return 2

    rules = discover()
    if not rules:
        print("no rule checks discovered", file=sys.stderr)
        return 2
    selected = _select(rules, args.rules)
    if selected is None:
        return 2
    if args.self_test:
        return self_test(selected)
    root = repo_root()
    if args.list is not None:
        if len(selected) != 1:
            print("--list needs one rule id", file=sys.stderr)
            return 2
        return list_pattern(selected[0], root, args.list)
    payload = _hook_payload() if args.hook else None
    return scan(
        selected,
        root,
        update=args.update,
        hook=args.hook,
        hook_payload=payload,
    )


if __name__ == "__main__":
    raise SystemExit(main())
