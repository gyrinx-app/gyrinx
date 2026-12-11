"""Known-set for the Django ``|safe`` filter.

A call that is not in scripts/rule_checks/baseline/safe.json fails. A
baseline entry whose call is gone does not fail. Retiring a call may
leave the file larger until ``--update``. An allowlist suppression would
fail when it matched nothing; this rule does not, so removing ``|safe``
stays green. Snippet entries in scripts/rule_checks/allow/safe.json are
rejected so they are not silently ignored. Path exclusions there skip
pytest scratch templates.

``| safe`` is the same filter. ``safe_rich_text`` is not, unless ``|safe``
follows it. ``{# ... #}`` and ``{% comment %}`` are not calls, including a
note on the comment tag (``{% comment "retired" %}``). A ``{# #}`` comment
is not a block comment even when it contains the words ``{% comment %}``.
``|safe`` inside a quoted argument is not a call. ``{% verbatim %}`` is
raw text until the matching ``{% endverbatim %}`` (or the same name), so a
``{% comment %}`` inside it does not stay open and a ``|safe`` inside it
is not a call. ``{% filter safe %}`` is the same filter in tag form.

Scan roots are ``gyrinx``, ``n23``, and ``n26``. ``scripts/rule_checks/examples/``
is outside those roots.
"""

import json
import re
from collections import Counter
from pathlib import Path

from rule_checks_allow import baseline_file, load_allow, path_excluded
from rule_checks_finding import Finding

ID = "safe"

TEMPLATE_ROOTS = ("gyrinx", "n23", "n26")
EXAMPLE_PREFIX = "scripts/rule_checks/examples/"
SKIP_PARTS = {"node_modules", ".venv", "staticfiles", "__pycache__", ".git"}
# Throwaway names the cotton harness writes beside real templates. The
# directories themselves are path exclusions in allow/safe.json.
SCRATCH_PREFIXES = ("_cotton_test", "_probe")

WHY = (
    "|safe marks output as trusted HTML and skips auto-escaping. "
    "Use safe_rich_text, which returns a safe string, leave the value "
    "auto-escaped, or add the call to "
    f"scripts/rule_checks/baseline/{ID}.json."
)

# Django's lexer, without DOTALL: a tag or {# #} comment does not cross a
# newline, and the leftmost delimiter wins. That keeps {# {% comment %} #}
# a comment instead of the start of a block.
_TOKEN = re.compile(r"\{%.*?%\}|\{\{.*?\}\}|\{#.*?#\}")
_SAFE_PIPE = re.compile(r"\|\s*safe\b")


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _finding(path: str, line: int | None, message: str) -> Finding:
    return Finding(rule=ID, path=path, line=line, message=message, severity="error")


def _normalize(expr: str) -> str:
    collapsed = re.sub(r"\s+", " ", expr).strip()
    return re.sub(r"\s*\|\s*", "|", collapsed)


def _mask_quotes(text: str) -> str:
    """Spaces out quoted spans, including backslash escapes, same length."""
    chars = list(text)
    index = 0
    limit = len(chars)
    while index < limit:
        quote = chars[index]
        if quote not in "\"'":
            index += 1
            continue
        chars[index] = " "
        index += 1
        while index < limit:
            if chars[index] == "\\" and index + 1 < limit:
                chars[index] = " "
                chars[index + 1] = " "
                index += 2
                continue
            if chars[index] == quote:
                chars[index] = " "
                index += 1
                break
            chars[index] = " "
            index += 1
    return "".join(chars)


def _tag_body(token: str) -> str:
    """Inside of a ``{% %}`` tag, without whitespace-control dashes."""
    return token[2:-2].strip().strip("-").strip()


def _safe_hits(token: str) -> int:
    """Unquoted ``|safe`` filters in one token, plus ``{% filter safe %}``."""
    count = len(_SAFE_PIPE.findall(_mask_quotes(token)))
    if not token.startswith("{%"):
        return count
    body = _mask_quotes(_tag_body(token))
    head, _, rest = body.partition(" ")
    if head != "filter":
        return count
    first = rest.split("|", 1)[0].strip().split(":", 1)[0].strip()
    if first == "safe":
        count += 1
    return count


def _calls(text: str) -> list[tuple[int, str]]:
    """Live ``|safe`` calls as ``(offset, normalised token)``.

    Tokens are read in order. ``{% verbatim %}`` is handled first, the way
    Django's lexer does: only ``{% endverbatim %}`` or
    ``{% endverbatim <same name> %}`` closes it, and tags inside it are
    not comments or filters. ``{# #}`` is skipped, so a comment that
    contains ``{% comment %}`` does not open a block. ``{% comment "note" %}``
    through the matching ``{% endcomment %}`` is skipped. The recorded
    expression is the original token, not the unquoted slice.
    """
    calls: list[tuple[int, str]] = []
    in_comment = False
    # Django stores the exact closing-tag content, e.g. "endverbatim name".
    verbatim_end: str | None = None
    for match in _TOKEN.finditer(text):
        token = match.group(0)
        if token.startswith("{#"):
            continue
        if token.startswith("{%"):
            content = token[2:-2].strip()
            if verbatim_end is not None:
                if content == verbatim_end:
                    verbatim_end = None
                continue
            if content[:9] in ("verbatim", "verbatim "):
                verbatim_end = "end" + content
                continue
            body = _tag_body(token)
            word = body.split(None, 1)[0] if body else ""
            if in_comment:
                if word == "endcomment":
                    in_comment = False
                continue
            if word == "comment":
                in_comment = True
                continue
        elif in_comment or verbatim_end is not None:
            continue
        hits = _safe_hits(token)
        if not hits:
            continue
        expr = _normalize(token)
        calls.extend((match.start(), expr) for _ in range(hits))
    return calls


def _load_entries(root: Path):
    try:
        entries = load_allow(root, ID)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return [], [_finding(f"scripts/rule_checks/allow/{ID}.json", None, str(exc))]
    findings = [
        _finding(
            f"scripts/rule_checks/allow/{ID}.json",
            None,
            (
                f"snippet suppression for {entry.path} is not applied; "
                "known-set calls belong in the baseline"
            ),
        )
        for entry in entries
        if entry.snippet or entry.violation
    ]
    return entries, findings


def _scratch(path: Path) -> bool:
    return path.name.startswith(SCRATCH_PREFIXES)


def _templates(root: Path, entries):
    for name in TEMPLATE_ROOTS:
        base = root / name
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.html")):
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            rel = _rel(root, path)
            if rel.startswith(EXAMPLE_PREFIX) or path_excluded(rel, entries):
                continue
            if _scratch(path):
                continue
            yield rel, path


def _collect(root: Path, entries) -> list[tuple[str, str, int, str]]:
    sites = []
    for rel, path in _templates(root, entries):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            # A cotton test deleted its scratch template between the glob
            # and this read. Named scratch is skipped; this covers the rest.
            continue
        for index, expr in _calls(text):
            line = text.count("\n", 0, index) + 1
            sites.append((f"{rel} {expr}", rel, line, expr))
    return sites


def _load_baseline(root: Path):
    path = baseline_file(root, ID)
    rel = _rel(root, path)
    if not path.is_file():
        return Counter(), [
            _finding(rel, None, "missing baseline; pass --update to create it")
        ]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return Counter(), [_finding(rel, None, str(exc))]
    if not isinstance(data, dict) or data.get("policy") != "known-set":
        return Counter(), [
            _finding(
                rel,
                None,
                'baseline must be an object with "policy": "known-set"',
            )
        ]
    sites = data.get("sites")
    if not isinstance(sites, list) or any(
        not isinstance(item, str) or not item.strip() for item in sites
    ):
        return Counter(), [
            _finding(rel, None, '"sites" must be a list of non-empty strings')
        ]
    return Counter(sites), []


def _write_baseline(root: Path, sites: list[tuple[str, str, int, str]]) -> None:
    path = baseline_file(root, ID)
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = sorted(site[0] for site in sites)
    payload = {"policy": "known-set", "sites": keys}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"baseline written: {_rel(root, path)} ({len(keys)} sites)")


def _new_findings(sites, recorded: Counter) -> list[Finding]:
    seen: Counter = Counter()
    findings = []
    for key, rel, line, expr in sites:
        seen[key] += 1
        if seen[key] <= recorded.get(key, 0):
            continue
        findings.append(_finding(rel, line, f"{expr}: {WHY}"))
    return findings


def run(root: Path, *, update: bool = False) -> list[Finding]:
    """Return one Finding per ``|safe`` call the known-set does not allow."""
    run.site_count = None
    entries, findings = _load_entries(root)
    if findings:
        return findings
    sites = _collect(root, entries)
    run.site_count = len(sites)
    if update:
        _write_baseline(root, sites)
        return []
    recorded, findings = _load_baseline(root)
    if findings:
        return findings
    return _new_findings(sites, recorded)
