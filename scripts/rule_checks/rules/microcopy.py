"""Warn about off-style microcopy.

The long form is .agents/skills/microcopy/SKILL.md. This rule catches the
greppable subset: the word list below, an exclamation mark in copy, and
Title Case after a leading verb in a template. Each finding is a warning.
The runner exits 0. ``--hook`` exits 2 when there is no error.

A checkout reports files changed since ``origin/main`` (or ``main`` when
that remote ref is absent), plus unstaged and untracked files. A missing
merge base adds no branch files. A two-tip diff would list files the
other side changed. Existing copy stays put until a change touches the
file. ``--self-test``
copies the example tree outside this checkout, so that tree is scanned in full.

``--hook`` with a PostToolUse JSON payload on stdin scans only the text
the edit introduced. The word list is maintained by hand against the
skill; when a ban is added there, add it here too.

Scan scope is ``.html``, ``.py``, and ``.txt`` outside the excluded
directories. ``scripts/rule_checks/examples/`` is skipped on a checkout
so the fail fixture does not warn on the repository.
"""

import io
import pathlib
import re
import subprocess  # nosec B404 — fixed git commands that list changed files
import tokenize

ID = "microcopy"
SEVERITY = "warn"
EXAMPLE_PREFIX = "scripts/rule_checks/examples/"
SUFFIXES = {".html", ".py", ".txt"}

# (regex, hint). Case-insensitive. Applied to template lines and, in .py
# files, to string literals (docstrings included) via tokenize.
WORD_RULES = [
    (r"\bsuccessfully\b", 'state the fact instead: "Battle recorded."'),
    (r"\bnought\b", 'quaint — write "0"'),
    (
        r"\bshel(f|ves)\b",
        "commerce metaphor — say section, category, or the relational name",
    ),
    (
        r"\bshops?\b",
        "commerce metaphor — say section, category, or the relational name",
    ),
    (r"\btill\b", 'banned — name the payment point; never "till" for "until"'),
    (r"\bsow(s|n|ing)?\b", 'say "create"'),
    (r"\bpressed\b", '"clicked", not "pressed"'),
    (r"\bobligations?\b", "banned — name the mechanism that tracks what is owed"),
    (r"\bdebts?\b", "banned — name the mechanism that tracks what is owed"),
    (r"\bsells\b", "a collection contains/includes things; it is not a merchant"),
    (
        r"\banswers?\b",
        'speech metaphor — use "pick", "choose", or "select" (they differ; see the skill)',
    ),
    (r"\bSKU\b", 'say "assignable"'),
    (r"\bseamless(ly)?\b", "marketing-speak — describe, never sell"),
    (r"\bpowerful\b", "marketing-speak — describe, never sell"),
    (r"\brobust\b", "marketing-speak — describe, never sell"),
    (r"\bleverage\b", 'say "use"'),
    (r"\bunlock(s|ed|ing)?\b", "marketing-speak — say what becomes available"),
    (r"\bdelve\b", "AI tell — use a plain verb"),
    (r"\bget started\b", "onboarding cliché — name the first action instead"),
    (r"\bready to\b", "hype heading — name the thing shown instead"),
    (r"\bwe are sorry\b|\bwe're sorry\b", "no apologies — state the rule or the fact"),
    (r"\boops\b", "no drama — state what happened"),
    (r"\bplease\b", 'drop "please" — instructions are imperative'),
]

# "cost" is price-vs-rating confusion; the ban is n26-wide (test_money_words
# enforces models — this catches copy).
N26_WORD_RULES = [
    (r"\bcosts?\b", "banned in n26 — price (asked now) or rating (added to worth)"),
    (
        r"\blearn(s|ed|ing|t)?\b",
        'if this is about skills, say "select" — skills are selected, never learned',
    ),
]

# An exclamation mark ending a sentence in copy. Must not match `!=`,
# `!important`, `<!--`, or Tailwind important suffixes (`py-0!`,
# `font-bold!`); class attribute values are blanked before this runs, which
# also covers single-word utilities (`hidden!`).
BANG = re.compile(r"(?<![-\w])[A-Za-z]{2,}!(?=[\"'<\s]|$)")

# class="..." values carry no copy and are where Tailwind's `!` suffixes and
# utility words live — blank them before scanning a template line.
CLASS_ATTR = re.compile(r"""\bclass=("[^"]*"|'[^']*')""")

# Title Case after a leading verb in template text: ">Add Fighter<". Second
# capitalised word must not be a proper noun or an initialism.
TITLE_CASE = re.compile(
    r">\s*(Add|New|Create|Edit|Delete|Remove|Save|Copy|Update|Confirm|Change|"
    r"Select|Send|View|Manage|Assign|Archive|Upload|Record) ([A-Z][a-z]+)"
)
PROPER_NOUNS = {"Necromunda", "Gyrinx", "Patreon", "Discord", "Google", "Bootstrap"}

# Directory names whose subtrees hold no product copy, matched against path
# segments (never substrings). scripts/ and the agent trees quote the banned
# words on purpose.
EXCLUDE_DIRS = {
    "migrations",
    "tests",
    "node_modules",
    ".venv",
    "rule-reference",
    "static",
    "scripts",
    ".claude",
    ".agents",
}


def _finding(path: str, line: int, message: str):
    from rule_checks_finding import Finding

    return Finding(
        rule=ID,
        path=path,
        line=line,
        message=message,
        severity=SEVERITY,
    )


def _parts(root: pathlib.Path, path: pathlib.Path) -> tuple[str, ...]:
    """Path segments relative to root, including another worktree's tree."""
    resolved = path.resolve()
    try:
        return resolved.relative_to(root.resolve()).parts
    except ValueError:
        parts = resolved.parts
        if "worktrees" in parts:
            index = parts.index("worktrees")
            return parts[index + 2 :]
        return parts


def _skipped(rel: str, parts: tuple[str, ...]) -> bool:
    if rel.startswith(EXAMPLE_PREFIX):
        return True
    if any(part in EXCLUDE_DIRS for part in parts):
        return True
    return any(part.startswith("test_") for part in parts)


def scan_text(text: str, parts: tuple[str, ...], *, is_template: bool):
    """(line, message) hits in text. Line numbers start at 1 inside text."""
    rules = list(WORD_RULES)
    if parts and parts[0] == "n26":
        rules += N26_WORD_RULES
    compiled = [(re.compile(rx, re.IGNORECASE), hint) for rx, hint in rules]

    findings = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        scannable = CLASS_ATTR.sub('class=""', line) if is_template else line
        for rx, hint in compiled:
            match = rx.search(scannable)
            if match:
                word = match.group(0)
                findings.append((lineno, f"“{word}” — {hint}"))
        if BANG.search(scannable) and "<!--" not in line:
            findings.append((lineno, "exclamation mark in copy — end with a full stop"))
        if is_template:
            match = TITLE_CASE.search(line)
            if match and match.group(2) not in PROPER_NOUNS:
                verb, noun = match.group(1), match.group(2)
                findings.append(
                    (
                        lineno,
                        f"“{verb} {noun}” — sentence case: “{verb} {noun.lower()}”",
                    )
                )
    return findings


def python_strings(text: str):
    """(start_line, string_source) for every string literal.

    Docstrings and f-string text are included. Comments and code never reach
    the word rules this way. f-strings tokenize as FSTRING_MIDDLE chunks on
    Python 3.12+; on older Pythons they arrive as plain STRING tokens.
    """
    string_types = {tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", -1)}
    tokenize_errors = (tokenize.TokenError, IndentationError, SyntaxError)
    found = []
    try:
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            if tok.type in string_types:
                found.append((tok.start[0], tok.string))
    except tokenize_errors:
        return None
    return found


def _scan_source(text: str, label: str, parts: tuple[str, ...], *, is_template: bool):
    if is_template:
        return [
            _finding(label, line, message)
            for line, message in scan_text(text, parts, is_template=True)
        ]
    strings = python_strings(text)
    if strings is None:
        return [
            _finding(label, line, message)
            for line, message in scan_text(text, parts, is_template=False)
        ]
    findings = []
    for start_line, source in strings:
        for line, message in scan_text(source, parts, is_template=False):
            findings.append(_finding(label, start_line + line - 1, message))
    return findings


def scan_file(root: pathlib.Path, path: pathlib.Path):
    parts = _parts(root, path)
    rel = "/".join(parts)
    if _skipped(rel, parts) or path.suffix not in SUFFIXES:
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, UnicodeDecodeError:
        return []
    return _scan_source(text, rel, parts, is_template=path.suffix in {".html", ".txt"})


def hook_findings(root: pathlib.Path, payload: dict):
    """Scan only the text this edit introduced."""
    tool_input = payload.get("tool_input") or {}
    file_path = tool_input.get("file_path")
    if not file_path:
        return []
    path = pathlib.Path(file_path)
    if path.suffix not in SUFFIXES:
        return []
    parts = _parts(root, path)
    rel = "/".join(parts)
    if _skipped(rel, parts):
        return []

    texts = []
    if "content" in tool_input:
        texts.append(tool_input["content"])
    if "new_string" in tool_input:
        texts.append(tool_input["new_string"])
    for edit in tool_input.get("edits") or []:
        if isinstance(edit, dict) and edit.get("new_string"):
            texts.append(edit["new_string"])

    label = f"{rel} (this edit)"
    # The replacement is a fragment. A Python edit inside a string often
    # arrives without quotes, so tokenize would see names and miss the words.
    is_template = path.suffix in {".html", ".txt"}
    findings = []
    for text in texts:
        if not isinstance(text, str):
            continue
        findings.extend(
            _finding(label, line, message)
            for line, message in scan_text(text, parts, is_template=is_template)
        )
    return findings


def branch_diff_base(origin_main_exists: bool) -> str:
    """Three-dot diffs use the last fetched upstream.

    A local ``main`` that was never fast-forwarded makes ``main...HEAD``
    list weeks of already-merged files. ``origin/main`` is that upstream.
    A checkout with no origin remote falls back to ``main``.
    """
    if origin_main_exists:
        return "origin/main"
    return "main"


def _ref_exists(root: pathlib.Path, ref: str) -> bool:
    result = subprocess.run(  # nosec B607 — fixed argv; git is resolved from PATH
        ["git", "rev-parse", "--verify", "--quiet", ref],
        capture_output=True,
        text=True,
        cwd=str(root),
        check=False,
    )
    return result.returncode == 0


def _is_checkout(root: pathlib.Path) -> bool:
    """True when root is this git worktree, not a directory inside it.

    ``git rev-parse`` walks up to a parent checkout. ``--self-test`` copies
    fixtures into a temp directory that may sit inside the worktree; that
    copy is not the checkout and must be scanned in full.
    """
    result = subprocess.run(  # nosec B607 — fixed argv; git is resolved from PATH
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return False
    try:
        return pathlib.Path(result.stdout.strip()).resolve() == root.resolve()
    except OSError:
        return False


def _git_lines(root: pathlib.Path, args: list[str]) -> tuple[int, list[str]]:
    result = subprocess.run(  # nosec B607 — fixed argv; git is resolved from PATH
        args,
        capture_output=True,
        text=True,
        cwd=str(root),
        check=False,
    )
    return result.returncode, result.stdout.splitlines()


def changed_files(root: pathlib.Path) -> list[pathlib.Path]:
    base = branch_diff_base(_ref_exists(root, "origin/main"))
    names: list[str] = []
    # Three-dot needs the merge base. Without it, a two-tip diff lists files
    # the other side changed, so those names are left out.
    code, found = _git_lines(root, ["git", "diff", "--name-only", f"{base}...HEAD"])
    if code == 0:
        names.extend(found)
    for args in (
        ["git", "diff", "--name-only", "HEAD"],
        ["git", "ls-files", "--others", "--exclude-standard"],
    ):
        _, found = _git_lines(root, args)
        names.extend(found)
    seen: list[str] = []
    for name in names:
        if name and name not in seen:
            seen.append(name)
    return [root / name for name in seen]


def _walk(root: pathlib.Path) -> list[pathlib.Path]:
    found = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in SUFFIXES:
            continue
        rel_path = path.relative_to(root)
        if _skipped(rel_path.as_posix(), rel_path.parts):
            continue
        found.append(path)
    return found


def _files(root: pathlib.Path) -> list[pathlib.Path]:
    if _is_checkout(root):
        return [path for path in changed_files(root) if path.is_file()]
    return _walk(root)


def run(root: pathlib.Path, *, hook_payload: dict | None = None) -> list:
    """Return one warning per microcopy hit in scope."""
    if hook_payload is not None:
        return hook_findings(root, hook_payload)
    findings = []
    for path in _files(root):
        findings.extend(scan_file(root, path))
    return findings
