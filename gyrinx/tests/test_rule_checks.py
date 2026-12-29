"""The rule-check runner agrees with its fixtures and with this tree."""

import importlib.util
import io
import json
import shutil
import subprocess
import sys
import textwrap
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
        stdin=subprocess.DEVNULL,
    )


def _load_runner():
    spec = importlib.util.spec_from_file_location("rule_checks_cli", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_rule_checks_self_test_and_repo_scan():
    """--self-test proves the fixtures, and error rules hold on this tree.

    Microcopy warnings stay exit 0, so this test does not require a clean
    microcopy scan. A branch that only warns must not fail the required job.
    """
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
    assert "microcopy fail: passed" in self_test.stdout
    assert "microcopy ok: passed" in self_test.stdout
    assert "safe fail: passed" in self_test.stdout
    assert "safe ok: passed" in self_test.stdout
    assert "cotton-newline fail: passed" in self_test.stdout
    assert "cotton-newline ok: passed" in self_test.stdout
    assert "gallery-demos fail: passed" in self_test.stdout
    assert "gallery-demos ok: passed" in self_test.stdout
    assert "gallery-extends fail: passed" in self_test.stdout
    assert "gallery-extends ok: passed" in self_test.stdout
    assert "gallery-meta fail: passed" in self_test.stdout
    assert "gallery-meta ok: passed" in self_test.stdout
    assert "gallery-template fail: passed" in self_test.stdout
    assert "gallery-template ok: passed" in self_test.stdout
    assert "n26-apps fail: passed" in self_test.stdout
    assert "n26-apps ok: passed" in self_test.stdout
    assert "spec-within fail: passed" in self_test.stdout
    assert "spec-within ok: passed" in self_test.stdout
    assert "setting-groups fail: passed" in self_test.stdout
    assert "setting-groups ok: passed" in self_test.stdout
    assert "hash-comment fail: passed" in self_test.stdout
    assert "hash-comment ok: passed" in self_test.stdout
    assert "icon-class fail: passed" in self_test.stdout
    assert "icon-class ok: passed" in self_test.stdout
    assert "badge-class fail: passed" in self_test.stdout
    assert "badge-class ok: passed" in self_test.stdout
    assert "small-class fail: passed" in self_test.stdout
    assert "small-class ok: passed" in self_test.stdout
    assert "muted-class fail: passed" in self_test.stdout
    assert "muted-class ok: passed" in self_test.stdout
    assert "alert-icon fail: passed" in self_test.stdout
    assert "alert-icon ok: passed" in self_test.stdout
    assert "inline-colour fail: passed" in self_test.stdout
    assert "inline-colour ok: passed" in self_test.stdout
    assert "pack-archive fail: passed" in self_test.stdout
    assert "pack-archive ok: passed" in self_test.stdout
    assert "n26-n23-routes fail: passed" in self_test.stdout
    assert "n26-n23-routes ok: passed" in self_test.stdout
    assert "n26-n23-tags fail: passed" in self_test.stdout
    assert "n26-n23-tags ok: passed" in self_test.stdout
    assert "n26-root-fixtures fail: passed" in self_test.stdout
    assert "n26-root-fixtures ok: passed" in self_test.stdout
    assert "n26-n23-fixtures fail: passed" in self_test.stdout
    assert "n26-n23-fixtures ok: passed" in self_test.stdout
    assert "no-testcase fail: passed" in self_test.stdout
    assert "no-testcase ok: passed" in self_test.stdout
    assert "generated-css fail: passed" in self_test.stdout
    assert "generated-css ok: passed" in self_test.stdout
    assert "no-render-html fail: passed" in self_test.stdout
    assert "no-render-html ok: passed" in self_test.stdout
    assert "cotton-comment fail: passed" in self_test.stdout
    assert "cotton-comment ok: passed" in self_test.stdout
    assert "n26-staff-views fail: passed" in self_test.stdout
    assert "n26-staff-views ok: passed" in self_test.stdout
    assert "no-archived-default-manager fail: passed" in self_test.stdout
    assert "no-archived-default-manager ok: passed" in self_test.stdout
    assert "debug-views-404 fail: passed" in self_test.stdout
    assert "debug-views-404 ok: passed" in self_test.stdout
    assert "pages-admin-gate fail: passed" in self_test.stdout
    assert "pages-admin-gate ok: passed" in self_test.stdout
    assert "tinymce-upload-gate fail: passed" in self_test.stdout
    assert "tinymce-upload-gate ok: passed" in self_test.stdout
    assert "n23-handler-atomic fail: passed" in self_test.stdout
    assert "n23-handler-atomic ok: passed" in self_test.stdout
    assert "raw-markup: ok" in repo.stdout
    assert "cotton: ok" in repo.stdout
    assert "alpine: ok" in repo.stdout
    assert "safe: ok" in repo.stdout
    assert "cotton-newline: ok" in repo.stdout
    assert "gallery-demos: ok" in repo.stdout
    assert "gallery-extends: ok" in repo.stdout
    assert "gallery-meta: ok" in repo.stdout
    assert "gallery-template: ok" in repo.stdout
    assert "n26-apps: ok" in repo.stdout
    assert "spec-within: ok" in repo.stdout
    assert "setting-groups: ok" in repo.stdout
    assert "hash-comment: ok" in repo.stdout
    assert "icon-class: ok" in repo.stdout
    assert "badge-class: ok" in repo.stdout
    assert "small-class: ok" in repo.stdout
    assert "muted-class: ok" in repo.stdout
    assert "alert-icon: ok" in repo.stdout
    assert "inline-colour: ok" in repo.stdout
    assert "pack-archive: ok" in repo.stdout
    assert "n26-n23-routes: ok" in repo.stdout
    assert "n26-n23-tags: ok" in repo.stdout
    assert "n26-root-fixtures: ok" in repo.stdout
    assert "n26-n23-fixtures: ok" in repo.stdout
    assert "no-testcase: ok" in repo.stdout
    assert "generated-css: ok" in repo.stdout
    assert "no-render-html: ok" in repo.stdout
    assert "cotton-comment: ok" in repo.stdout
    assert "n26-staff-views: ok" in repo.stdout
    assert "no-archived-default-manager: ok" in repo.stdout
    assert "debug-views-404: ok" in repo.stdout
    assert "pages-admin-gate: ok" in repo.stdout
    assert "tinymce-upload-gate: ok" in repo.stdout
    assert "n23-handler-atomic: ok" in repo.stdout


def test_hash_comment_flags_cotton_directories_djlint_skips(
    tmp_path, monkeypatch, capsys
):
    """Component directories excluded from djlint are scanned. A page is not."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    library = tmp_path / "gyrinx" / "templates" / "cotton" / "badge.html"
    component = tmp_path / "n26" / "core" / "templates" / "cotton" / "n26" / "note.html"
    page = tmp_path / "n26" / "core" / "templates" / "n26" / "page.html"
    for path in (library, component, page):
        path.parent.mkdir(parents=True)
        path.write_text("{#\nnote\n#}\n")

    assert runner.main(["hash-comment"]) == 1
    failed = capsys.readouterr().out
    assert "hash-comment: error: gyrinx/templates/cotton/badge.html:1:" in failed
    assert "hash-comment: error: n26/core/templates/cotton/n26/note.html:1:" in failed
    assert "n26/core/templates/n26/page.html" not in failed
    assert "crosses a newline" in failed

    for path in (library, component):
        path.write_text(
            "{# kept #}\n"
            "{% comment %}\n"
            "{#\n"
            "note\n"
            "#}\n"
            "{% endcomment %}\n"
            "{# {% comment %} #}\n"
            "{#\n"
            "leak\n"
            "#}\n"
            "{# {% endcomment %} #}\n"
        )

    assert runner.main(["hash-comment"]) == 1
    blocked = capsys.readouterr().out
    assert "gyrinx/templates/cotton/badge.html:8:" in blocked
    assert "n26/core/templates/cotton/n26/note.html:8:" in blocked
    assert blocked.count("crosses a newline") == 2

    library.write_text(
        "{% verbatim %}\n"
        "{% comment %}\n"
        "{#\n"
        "leak\n"
        "#}\n"
        "{% endcomment %}\n"
        "{% endverbatim %}\n"
    )
    component.write_text("{# kept #}\n{% comment %}\n{#\nnote\n#}\n{% endcomment %}\n")
    assert runner.main(["hash-comment"]) == 1
    verbatim = capsys.readouterr().out
    assert "gyrinx/templates/cotton/badge.html:3:" in verbatim
    assert "n26/core/templates/cotton/n26/note.html" not in verbatim

    library.write_text(
        '{{ "{% comment %}" }}\n{#\nleak\n#}\n{{ "{% endcomment %}" }}\n'
    )
    assert runner.main(["hash-comment"]) == 1
    quoted = capsys.readouterr().out
    assert "gyrinx/templates/cotton/badge.html:2:" in quoted


def test_hash_comment_flags_an_unclosed_opener(tmp_path, monkeypatch, capsys):
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    paths = {
        "gyrinx/templates/cotton/badge.html": tmp_path
        / "gyrinx"
        / "templates"
        / "cotton"
        / "badge.html",
        "gyrinx/templates/page.html": tmp_path / "gyrinx" / "templates" / "page.html",
        "n23/core/templates/page.html": tmp_path
        / "n23"
        / "core"
        / "templates"
        / "page.html",
        "n26/core/templates/n26/page.html": tmp_path
        / "n26"
        / "core"
        / "templates"
        / "n26"
        / "page.html",
    }
    for path in paths.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("<p>{# unclosed\n")

    assert runner.main(["hash-comment"]) == 1
    opened = capsys.readouterr().out
    assert opened.count("has no closing") == 4
    for rel in paths:
        assert f"hash-comment: error: {rel}:1:" in opened
    assert "crosses a newline" not in opened

    for path in paths.values():
        path.write_text(
            "{# kept #}\n"
            '{{ "{#" }}\n'
            '{% if "{#" %}{% endif %}\n'
            "{% comment %}\n"
            "{#\n"
            "not closed\n"
            "{% endcomment extra %}\n"
            "{# still inside\n"
            '{{ "{% endcomment %}" }}\n'
            "{% endcomment %}\n"
            "{# outer {# inner #}\n"
        )
    assert runner.main(["hash-comment"]) == 0
    assert "hash-comment: ok" in capsys.readouterr().out

    paths["gyrinx/templates/cotton/badge.html"].write_text(
        "{% verbatim %}\n{# unclosed\n{% endverbatim %}\n"
    )
    for rel, path in paths.items():
        if rel != "gyrinx/templates/cotton/badge.html":
            path.write_text("{# kept #}\n")
    assert runner.main(["hash-comment"]) == 1
    verbatim = capsys.readouterr().out
    assert "gyrinx/templates/cotton/badge.html:2:" in verbatim
    assert "has no closing" in verbatim
    assert verbatim.count("hash-comment: error:") == 1

    paths["n26/core/templates/n26/page.html"].write_text("{#\nnote\n#}\n")
    paths["gyrinx/templates/cotton/badge.html"].write_text("{# kept #}\n")
    assert runner.main(["hash-comment"]) == 0
    assert "n26/core/templates/n26/page.html" not in capsys.readouterr().out

    paths["gyrinx/templates/cotton/badge.html"].write_text(
        '{% verbatim %}\n{% if "{#" %}\nleak\n#}\n{% endverbatim %}\n'
    )
    paths["n26/core/templates/n26/page.html"].write_text(
        '{% verbatim %}{{ "{#" }}{% endverbatim %}\n'
    )
    assert runner.main(["hash-comment"]) == 1
    leaked = capsys.readouterr().out
    assert "gyrinx/templates/cotton/badge.html:2:" in leaked
    assert "crosses a newline" in leaked
    assert "n26/core/templates/n26/page.html:1:" in leaked
    assert "has no closing" in leaked

    paths["gyrinx/templates/cotton/badge.html"].write_text(
        '{% if "{#" %}\nnot a comment\n#}\n'
    )
    paths["n26/core/templates/n26/page.html"].write_text('{{ "{#" }}\n')
    assert runner.main(["hash-comment"]) == 0
    assert "hash-comment: ok" in capsys.readouterr().out


def test_microcopy_warn_exits_0_and_hook_exits_2(tmp_path, monkeypatch, capsys):
    """A warning prints and exits 0. --hook prints it on stderr and exits 2."""
    runner = _load_runner()
    page = tmp_path / "gyrinx" / "templates" / "page.html"
    page.parent.mkdir(parents=True)
    page.write_text("<p>Battle recorded successfully.</p>\n")
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(runner.sys, "stdin", io.StringIO(""))

    assert runner.main(["microcopy"]) == 0
    clean = capsys.readouterr()
    assert "microcopy: warn:" in clean.out
    assert "successfully" in clean.out
    assert clean.err == ""

    assert runner.main(["microcopy", "--hook"]) == 2
    hooked = capsys.readouterr()
    assert "microcopy: warn:" in hooked.err
    assert "successfully" in hooked.err
    assert "successfully" not in hooked.out

    page.write_text("<p>Battle recorded.</p>\n")
    assert runner.main(["microcopy"]) == 0
    assert "microcopy: ok" in capsys.readouterr().out
    assert runner.main(["microcopy", "--hook"]) == 0


def test_microcopy_hook_payload_scans_only_the_edit(tmp_path, monkeypatch, capsys):
    """PostToolUse JSON warns about the new text, not the rest of the file."""
    runner = _load_runner()
    page = tmp_path / "gyrinx" / "templates" / "page.html"
    page.parent.mkdir(parents=True)
    page.write_text("<p>Please wait.</p>\n")
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    payload = {
        "tool_input": {
            "file_path": str(page),
            "old_string": "Please wait.",
            "new_string": "Battle recorded successfully.",
        }
    }
    monkeypatch.setattr(runner.sys, "stdin", io.StringIO(json.dumps(payload)))

    assert runner.main(["microcopy", "--hook"]) == 2
    hooked = capsys.readouterr()
    assert "successfully" in hooked.err
    assert "Please" not in hooked.err
    assert "(this edit)" in hooked.err


def test_microcopy_hook_scans_an_unquoted_python_fragment(
    tmp_path, monkeypatch, capsys
):
    """An edit inside a Python string arrives without quotes."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    payload = {
        "tool_input": {
            "file_path": str(tmp_path / "gyrinx" / "messages.py"),
            "new_string": "Saved successfully.",
        }
    }
    monkeypatch.setattr(runner.sys, "stdin", io.StringIO(json.dumps(payload)))

    assert runner.main(["microcopy", "--hook"]) == 2
    assert "successfully" in capsys.readouterr().err


def test_safe_known_set_fails_a_new_call_and_keeps_a_stale_entry(
    tmp_path, monkeypatch, capsys
):
    """A new |safe fails. Comments, safe_rich_text, and a removed call do not.

    --update rewrites the known-set, including dropping the stale entry.
    The hook and CI do not pass --update.
    """
    runner = _load_runner()
    page = tmp_path / "gyrinx" / "templates" / "page.html"
    page.parent.mkdir(parents=True)
    page.write_text(
        "{# {{ hidden | safe }} #}\n"
        "{% comment %}{{ hidden_block|safe }}{% endcomment %}\n"
        "<p>{{ note|safe_rich_text }}</p>\n"
        "<p>{{ kept | safe }}</p>\n"
        "<p>{{ fresh | safe }}</p>\n"
        "{% filter safe %}trusted{% endfilter %}\n",
        encoding="utf-8",
    )
    baseline = tmp_path / "scripts" / "rule_checks" / "baseline" / "safe.json"
    baseline.parent.mkdir(parents=True)
    baseline.write_text(
        json.dumps(
            {
                "policy": "known-set",
                "sites": [
                    "gyrinx/templates/page.html {{ kept|safe }}",
                    "gyrinx/templates/retired.html {{ gone|safe }}",
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(runner.sys, "stdin", io.StringIO(""))

    assert runner.main(["safe"]) == 1
    failed = capsys.readouterr()
    assert "safe: error: gyrinx/templates/page.html:5:" in failed.out
    assert "{{ fresh|safe }}" in failed.out
    assert "safe: error: gyrinx/templates/page.html:6:" in failed.out
    assert "{% filter safe %}" in failed.out
    assert "safe_rich_text, which returns a safe string" in failed.out
    assert "auto-escaping" in failed.out
    assert "scripts/rule_checks/baseline/safe.json" in failed.out
    assert "hidden" not in failed.out
    assert "note|safe_rich_text" not in failed.out
    assert "gone|safe" not in failed.out
    assert "{{ kept|safe }}" not in failed.out

    assert runner.main(["safe", "--update"]) == 0
    written = json.loads(baseline.read_text(encoding="utf-8"))
    assert written["policy"] == "known-set"
    assert written["sites"] == [
        "gyrinx/templates/page.html {% filter safe %}",
        "gyrinx/templates/page.html {{ fresh|safe }}",
        "gyrinx/templates/page.html {{ kept|safe }}",
    ]
    assert "gone|safe" not in baseline.read_text(encoding="utf-8")
    capsys.readouterr()

    assert runner.main(["safe"]) == 0
    assert "safe: ok" in capsys.readouterr().out


def test_safe_rule_tokenises_comments_and_quoted_arguments(
    tmp_path, monkeypatch, capsys
):
    """A fake comment block does not hide |safe, and a quoted |safe is not a call.

    {% comment "note" %} is a real block comment. A {# #} comment that
    contains the words {% comment %} does not open one. |safe inside a
    quoted filter argument is text. |safe after a quoted {% is a call.
    {% verbatim %} is raw text until the matching endverbatim tag, so a
    comment tag inside it does not stay open.
    """
    runner = _load_runner()
    page = tmp_path / "gyrinx" / "templates" / "page.html"
    page.parent.mkdir(parents=True)
    page.write_text(
        "{# {% comment %} #}\n"
        "{{ slipped | safe }}\n"
        "{# {% endcomment %} #}\n"
        '{% comment "retired" %}{{ retired|safe }}{% endcomment %}\n'
        '{{ value|default:"example|safe" }}\n'
        "{{ value|default:'example|safe' }}\n"
        '{{ value|default:"{%"'
        "|safe }}\n"
        '{% comment "retired" %}\n'
        "{{ buried|safe }}\n"
        "{# {% endcomment %} #}\n"
        "{{ still_buried|safe }}\n"
        "{% endcomment %}\n"
        "{{ kept|safe }}\n"
        "{% verbatim %}{% comment %}{% endverbatim %}{{ live | safe }}\n"
        "{% verbatim %}{{ literal|safe }}{% endverbatim %}\n"
        "{% verbatim block %}{{ named|safe }}{% endverbatim %}"
        "{{ still_named|safe }}{% endverbatim block %}{{ after_named | safe }}\n",
        encoding="utf-8",
    )
    baseline = tmp_path / "scripts" / "rule_checks" / "baseline" / "safe.json"
    baseline.parent.mkdir(parents=True)
    baseline.write_text(
        json.dumps(
            {
                "policy": "known-set",
                "sites": ["gyrinx/templates/page.html {{ kept|safe }}"],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(runner.sys, "stdin", io.StringIO(""))

    assert runner.main(["safe"]) == 1
    failed = capsys.readouterr().out
    assert "gyrinx/templates/page.html:2:" in failed
    assert "{{ slipped|safe }}" in failed
    assert "gyrinx/templates/page.html:7:" in failed
    assert '{{ value|default:"{%"|safe }}' in failed
    assert "retired|safe" not in failed
    assert "example|safe" not in failed
    assert "buried|safe" not in failed
    assert "still_buried|safe" not in failed
    assert "{{ kept|safe }}" not in failed
    assert "gyrinx/templates/page.html:14:" in failed
    assert "{{ live|safe }}" in failed
    assert "gyrinx/templates/page.html:16:" in failed
    assert "{{ after_named|safe }}" in failed
    assert "{{ literal|safe }}" not in failed
    assert "{{ named|safe }}" not in failed
    assert "still_named" not in failed


def test_cotton_rejects_a_comment_inside_c_vars(tmp_path, monkeypatch, capsys):
    """A comment in <c-vars> fails when it contains a quote, apostrophe, or bracket.

    A quoted default may contain an apostrophe. A comment outside the tag,
    including one that shows a <c-vars> example, is not part of the tag.
    {% comment "note" %} and {%- comment -%} count as comments.
    """
    runner = _load_runner()
    path = tmp_path / "n26" / "core" / "templates" / "cotton" / "n26" / "widget.html"
    path.parent.mkdir(parents=True)
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    path.write_text(
        "{% comment %}\n"
        '<c-vars label="don\'t" />\n'
        "{% endcomment %}\n"
        "{# don't #}\n"
        '<c-vars label="don\'t" {# kept #} class="" />\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 0
    assert "cotton: ok" in capsys.readouterr().out

    path.write_text(
        "<c-vars\n"
        "    {# don't #}\n"
        '    {# say "hi" #}\n'
        "    {# a > b #}\n"
        "    <!-- note -->\n"
        "    {% comment %}\n"
        "    don't\n"
        "    {% endcomment %}\n"
        '    class=""\n'
        "/>\n",
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    failed = capsys.readouterr().out
    assert "widget.html:2:" in failed
    assert "contains an apostrophe." in failed
    assert "widget.html:3:" in failed
    assert "contains a quote." in failed
    assert "widget.html:4:" in failed
    assert "widget.html:5:" in failed
    assert "contains an angle bracket." in failed
    assert "widget.html:6:" in failed
    assert failed.count("comment inside <c-vars>") == 5

    path.write_text(
        '{% comment "example" %}\n'
        '<c-vars label="don\'t" />\n'
        "{% endcomment %}\n"
        "{%- comment -%}\n"
        "<c-vars {# don't #} />\n"
        "{%- endcomment -%}\n"
        '<c-vars class="" />\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 0
    assert "comment inside <c-vars>" not in capsys.readouterr().out

    path.write_text(
        "<c-vars\n"
        '    {% comment "don\'t" %}\n'
        "    kept\n"
        "    {% endcomment %}\n"
        "    {%- comment -%}\n"
        "    don't\n"
        "    {%- endcomment -%}\n"
        '    class=""\n'
        "/>\n",
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    failed = capsys.readouterr().out
    assert "widget.html:2:" in failed
    assert "widget.html:5:" in failed
    assert failed.count("comment inside <c-vars>") == 2

    path.write_text(
        '<c-vars {% comment %}{# {% endcomment %} #} don\'t {% endcomment %} class="" />\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    failed = capsys.readouterr().out
    assert "contains an apostrophe." in failed
    assert "comment inside <c-vars>" in failed

    path.write_text(
        "{% comment %}\n"
        "{# {% endcomment %} #}\n"
        "<c-vars {# don't #} />\n"
        "{% endcomment %}\n"
        '<c-vars class="" />\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 0
    assert "comment inside <c-vars>" not in capsys.readouterr().out


def test_cotton_rejects_a_prop_expression(tmp_path, monkeypatch, capsys):
    """A call-site :prop filter, comparison, or negation exits 1.

    A dotted path, a number, and a static True stay. Surrounding whitespace
    on a path still fails: Cotton looks up the raw string. A <c-vars> default
    may contain not: it is Python, not a call-site lookup. Text inside
    another attribute is not a :prop. Whitespace around = and a value
    that mixes quotes are still the prop's own text.
    """
    runner = _load_runner()
    page = tmp_path / "n26" / "core" / "templates" / "page.html"
    page.parent.mkdir(parents=True)
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(runner.sys, "stdin", io.StringIO(""))

    page.write_text(
        '<c-vars :flag="not ready"></c-vars>\n'
        "<c-btn"
        " label=\"Example :label='a|b'\""
        ' :label="fighter.name"'
        ' :count="3"'
        ' :disabled="True"'
        """ :colours="['red', 'amber']" """
        """ ::class="{ 'rotate-90': open }" """
        """ x-bind:aria-label="(open ? 'Hide' : 'Show')" """
        "></c-btn>\n",
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 0
    assert "cotton: ok" in capsys.readouterr().out

    page.write_text(
        '<c-btn :url="back_url|default:home"></c-btn>\n'
        '<c-btn :label = "a|default:b"></c-btn>\n'
        '<c-btn :open="count == 0"></c-btn>\n'
        """<c-btn :flag="'ready' == state"></c-btn>\n"""
        '<c-btn :disabled="not ready"></c-btn>\n'
        "<c-btn :disabled='not ready'></c-btn>\n"
        '<c-ui.button :disabled="ready and open"></c-ui.button>\n'
        '<c-btn :shown="count != 1"></c-btn>\n'
        '<c-btn :title=" fighter.name "></c-btn>\n'
        '<c-btn :title="   "></c-btn>\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    failed = capsys.readouterr().out
    assert "back_url|default:home" in failed
    assert "a|default:b" in failed
    assert "count == 0" in failed
    assert "'ready' == state" in failed
    assert "not ready" in failed
    assert "ready and open" in failed
    assert "count != 1" in failed
    assert "fighter.name" in failed
    assert ':title=""' in failed
    assert "Example :label" not in failed
    assert "is not a bare dotted path" in failed
    assert failed.count("is not a bare dotted path") == 10

    page.write_text(
        '{# <c-btn :disabled="not ready">Save</c-btn> #}\n'
        '<c-btn :label="fighter.name"></c-btn>\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 0
    assert "not ready" not in capsys.readouterr().out

    page.write_text(
        '{# <c-btn :disabled="not ready">Save</c-btn> #}\n'
        '<c-btn :disabled="not ready"></c-btn>\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    live = capsys.readouterr().out
    assert live.count("is not a bare dotted path") == 1
    assert "not ready" in live


def test_cotton_rejects_a_block_inside_an_attribute(tmp_path, monkeypatch, capsys):
    """{% block %} inside a component attribute exits 1.

    Quoting it leaves the block as its own template. {% if %}, {% blocktrans %},
    and {% blocktranslate %} inside a quoted value stay. A block in <c-slot>
    is the page's block. A commented-out tag is not a call.
    """
    runner = _load_runner()
    page = tmp_path / "n26" / "core" / "templates" / "page.html"
    page.parent.mkdir(parents=True)
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    monkeypatch.setattr(runner.sys, "stdin", io.StringIO(""))

    page.write_text(
        '<c-card label="{% if cond %}On{% endif %}"'
        ' note="{% blocktrans %}Hello {{ name }}{% endblocktrans %}"'
        ' hint="{% blocktranslate %}Hello{% endblocktranslate %}">\n'
        '    <c-slot name="title">{% block heading %}Save{% endblock %}</c-slot>\n'
        "</c-card>\n"
        "{% comment %}\n"
        '<c-card title="{% block heading %}{% endblock %}"></c-card>\n'
        "{% endcomment %}\n"
        '{# <c-card title="{% block heading %}Hidden{% endblock %}"> #}\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 0
    assert "cotton: ok" in capsys.readouterr().out

    page.write_text(
        '<c-card title="{% block heading %}{% endblock %}">Body</c-card>\n'
        '<c-card title="{% block heading %}Hello{% endblock heading %}">Body</c-card>\n'
        "<c-card {%- block tools -%}>Body</c-card>\n"
        '<c-card :title="{% block heading %}Default{% endblock %}">Body</c-card>\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    failed = capsys.readouterr().out
    assert failed.count("has a {% block %} inside an attribute") == 4
    assert "page.html:1:" in failed
    assert "page.html:3:" in failed
    assert "template tag in attribute position" not in failed
    assert "is not a bare dotted path" not in failed

    page.write_text(
        '<c-card {% if cond %}title="On"{% endif %}>Body</c-card>\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    mixed = capsys.readouterr().out
    assert "template tag in attribute position" in mixed
    assert "has a {% block %} inside an attribute" not in mixed

    page.write_text(
        "<c-card {% endblock %}>Body</c-card>\n"
        '<c-card :title="{% endblock %}"></c-card>\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    stray = capsys.readouterr().out
    assert "template tag in attribute position" in stray
    assert "is not a bare dotted path" in stray
    assert "has a {% block %} inside an attribute" not in stray

    page.write_text(
        '<c-card title="{% verbatim %}{% block heading %}{% endblock %}{% endverbatim %}">'
        "</c-card>\n"
        '<c-card title="{% verbatim note %}{% block heading %}Hi{% endblock %}'
        '{% endverbatim %}still{% endverbatim note %}"></c-card>\n'
        '<c-card title="{% verbatim %}ok{% endverbatim %}{% block heading %}'
        '{% endblock %}"></c-card>\n',
        encoding="utf-8",
    )
    assert runner.main(["cotton"]) == 1
    verbatim = capsys.readouterr().out
    assert verbatim.count("has a {% block %} inside an attribute") == 1
    assert "page.html:3:" in verbatim


def test_cotton_newline_exits_1_for_a_trailing_newline(tmp_path, monkeypatch, capsys):
    """A trailing newline on an inline cotton component exits 1.

    The library under gyrinx/templates/cotton/ is newline-free. An N26
    file is checked only when it says "This renders inline". A page
    template and an N26 block component may end with a newline.
    """
    runner = _load_runner()
    library = tmp_path / "gyrinx" / "templates" / "cotton" / "list" / "sep.html"
    library.parent.mkdir(parents=True)
    page = tmp_path / "gyrinx" / "templates" / "page.html"
    page.write_text("<p>Page</p>\n")
    inline = tmp_path / "n26" / "core" / "templates" / "cotton" / "n26" / "link.html"
    inline.parent.mkdir(parents=True)
    block = inline.with_name("section.html")
    block.write_text("<div>block</div>\n")
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    library.write_bytes(b"<span>x</span>")
    inline.write_bytes(
        b"{% comment %}This renders inline.{% endcomment %}<span>inline</span>"
    )
    assert runner.main(["cotton-newline"]) == 0
    assert "cotton-newline: ok" in capsys.readouterr().out

    library.write_bytes(b"<span>x</span>\n")
    assert runner.main(["cotton-newline"]) == 1
    failed = capsys.readouterr().out
    assert (
        "cotton-newline: error: gyrinx/templates/cotton/list/sep.html:1: "
        "this file ends with a newline" in failed
    )
    assert "page.html" not in failed
    assert "link.html" not in failed
    assert "section.html" not in failed

    library.write_bytes(b"<span>x</span>")
    inline.write_bytes(
        b"{% comment %}This renders inline.{% endcomment %}<span>inline</span>\n"
    )
    assert runner.main(["cotton-newline"]) == 1
    failed = capsys.readouterr().out
    assert (
        "cotton-newline: error: n26/core/templates/cotton/n26/link.html:1: "
        "this file ends with a newline" in failed
    )
    assert "sep.html" not in failed
    assert "page.html" not in failed
    assert "section.html" not in failed


def _write_gallery(tmp_path: Path, *, badge: str | None, extra: str | None) -> None:
    designsystem = tmp_path / "n26" / "designsystem"
    if designsystem.exists():
        shutil.rmtree(designsystem)
    catalog = designsystem / "catalog.py"
    catalog.parent.mkdir(parents=True)
    catalog.write_text('Component(\n    slug="badge",\n)\n', encoding="utf-8")
    demos = designsystem / "templates" / "designsystem" / "demos"
    refinement = demos / "refinement"
    refinement.mkdir(parents=True)
    (refinement / "10-density-before.html").write_text("<p>Before</p>\n")
    if badge is not None:
        directory = demos / "badge"
        directory.mkdir()
        if badge:
            (directory / "10-solid.html").write_text(badge)
    if extra is not None:
        mismatched = demos / extra
        mismatched.mkdir()
        (mismatched / "10-solid.html").write_text("<p>Solid</p>\n")


def test_gallery_demos_requires_a_numbered_example_for_react_only_components(
    tmp_path, monkeypatch, capsys
):
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    _write_gallery(tmp_path, badge="<p>Solid</p>\n", extra=None)
    catalog = tmp_path / "n26/designsystem/catalog.py"
    with catalog.open("a") as source:
        source.write('\nComponent(slug="filter-form", react_only=("FilterForm",))\n')
    demos = tmp_path / "n26/frontend/islands/gallery-examples/filter-form"
    demos.mkdir(parents=True)
    (demos / "filters.tsx").touch()
    assert runner.main(["gallery-demos"]) == 1
    assert "filter-form" in capsys.readouterr().out
    (demos / "10-filters.tsx").touch()
    assert runner.main(["gallery-demos"]) == 0
    assert "gallery-demos: ok" in capsys.readouterr().out


def test_gallery_demos_rejects_a_directory_that_is_not_a_slug(
    tmp_path, monkeypatch, capsys
):
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    _write_gallery(tmp_path, badge="<p>Solid</p>\n", extra=None)

    assert runner.main(["gallery-demos"]) == 0
    assert "gallery-demos: ok" in capsys.readouterr().out

    _write_gallery(tmp_path, badge="<p>Solid</p>\n", extra="bogus-slug")
    assert runner.main(["gallery-demos"]) == 1
    failed = capsys.readouterr().out
    assert (
        "gallery-demos: error: "
        "n26/designsystem/templates/designsystem/demos/bogus-slug: "
        "not a catalog slug" in failed
    )
    assert "refinement" not in failed

    _write_gallery(tmp_path, badge=None, extra=None)
    assert runner.main(["gallery-demos"]) == 1
    missing = capsys.readouterr().out
    assert (
        "gallery-demos: error: n26/designsystem/catalog.py:2: "
        "slug 'badge' has no "
        "n26/designsystem/templates/designsystem/demos/badge/ directory" in missing
    )
    assert "refinement" not in missing

    _write_gallery(tmp_path, badge="", extra=None)
    assert runner.main(["gallery-demos"]) == 1
    empty = capsys.readouterr().out
    assert (
        "gallery-demos: error: "
        "n26/designsystem/templates/designsystem/demos/badge: "
        'no .html demo, so the gallery page says "No examples yet"' in empty
    )
    assert "refinement" not in empty


def test_gallery_demos_rejects_a_filename_that_is_not_nn_name(
    tmp_path, monkeypatch, capsys
):
    """NN-name.html is two digits, a hyphen, and a lowercase slug.

    demos.py sorts names and strips a leading digit run. refinement/ is
    not a catalog slug, and its filenames still have to match. A bad
    name is still a demo file, so the directory is not "No examples yet".
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    _write_gallery(tmp_path, badge="<p>Solid</p>\n", extra=None)
    demos = tmp_path / "n26/designsystem/templates/designsystem/demos"
    kept = {
        "badge/10-d66.html": "<p>d66</p>\n",
        "badge/01-leading-zero.html": "<p>Zero</p>\n",
        "badge/15-ownership-filter.html": "<p>Filter</p>\n",
    }
    rejected = {
        "badge/bad-name.html": "<p>Bad</p>\n",
        "badge/10_name.html": "<p>Underscore</p>\n",
        "badge/1-short.html": "<p>Short</p>\n",
        "badge/100-wide.html": "<p>Wide</p>\n",
        "badge/10-Name.html": "<p>Capital</p>\n",
        "refinement/nope.html": "<p>Nope</p>\n",
        "badge/nested/bad-name.html": "<p>Nested</p>\n",
    }
    for relative, body in {**kept, **rejected}.items():
        path = demos / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")

    assert runner.main(["gallery-demos"]) == 1
    failed = capsys.readouterr().out
    message = (
        "rename to NN-name.html (two digits, a hyphen, then a lowercase "
        "slug); demos.py sorts these names and strips the leading digits "
        "for the slug"
    )
    for relative in rejected:
        assert (
            f"gallery-demos: error: "
            f"n26/designsystem/templates/designsystem/demos/{relative}: "
            f"{message}" in failed
        )
    for relative in ("badge/10-solid.html", *kept, "refinement/10-density-before.html"):
        assert relative not in failed
    assert "No examples yet" not in failed

    for relative in rejected:
        (demos / relative).unlink()
    assert runner.main(["gallery-demos"]) == 0
    assert "gallery-demos: ok" in capsys.readouterr().out


def test_gallery_demos_rejects_two_files_that_strip_to_the_same_slug(
    tmp_path, monkeypatch, capsys
):
    """Two files in one directory that strip to one slug share demo-{slug}.

    demos.py strips ^(\\d+)[-_] from the stem. Another directory does
    not share that id. refinement/ is not exempt. One digit or an
    underscore still strips.
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    _write_gallery(tmp_path, badge="<p>Solid</p>\n", extra=None)
    demos = tmp_path / "n26/designsystem/templates/designsystem/demos"
    badge = demos / "badge"
    (badge / "01-sizes.html").write_text("<p>Small</p>\n", encoding="utf-8")
    (badge / "02-sizes.html").write_text("<p>Large</p>\n", encoding="utf-8")

    assert runner.main(["gallery-demos"]) == 1
    failed = capsys.readouterr().out
    assert (
        "gallery-demos: error: "
        "n26/designsystem/templates/designsystem/demos/badge: "
        "01-sizes.html, 02-sizes.html strip to the same slug 'sizes', "
        'so each is id="demo-sizes"' in failed
    )
    assert failed.count("gallery-demos: error:") == 1
    assert "10-solid.html" not in failed

    (badge / "02-sizes.html").unlink()
    (demos / "refinement" / "02-sizes.html").write_text(
        "<p>Large</p>\n", encoding="utf-8"
    )
    assert runner.main(["gallery-demos"]) == 0
    assert "gallery-demos: ok" in capsys.readouterr().out

    (demos / "refinement" / "03-sizes.html").write_text(
        "<p>Larger</p>\n", encoding="utf-8"
    )
    assert runner.main(["gallery-demos"]) == 1
    refined = capsys.readouterr().out
    assert (
        "gallery-demos: error: "
        "n26/designsystem/templates/designsystem/demos/refinement: "
        "02-sizes.html, 03-sizes.html strip to the same slug 'sizes', "
        'so each is id="demo-sizes"' in refined
    )
    assert "demos/badge:" not in refined

    (demos / "refinement" / "02-sizes.html").unlink()
    (demos / "refinement" / "03-sizes.html").unlink()
    (badge / "2_sizes.html").write_text("<p>Underscore</p>\n", encoding="utf-8")
    assert runner.main(["gallery-demos"]) == 1
    underscored = capsys.readouterr().out
    assert "01-sizes.html, 2_sizes.html strip to the same slug 'sizes'" in underscored
    assert "rename to NN-name.html" in underscored
    assert 'id="demo-sizes"' in underscored

    (badge / "2_sizes.html").unlink()
    nested = badge / "nested"
    nested.mkdir()
    (nested / "01-sizes.html").write_text("<p>Small</p>\n", encoding="utf-8")
    (nested / "02-sizes.html").write_text("<p>Large</p>\n", encoding="utf-8")
    assert runner.main(["gallery-demos"]) == 1
    nested_out = capsys.readouterr().out
    assert (
        "n26/designsystem/templates/designsystem/demos/badge/nested: "
        "01-sizes.html, 02-sizes.html strip to the same slug 'sizes', "
        'so each is id="demo-sizes"' in nested_out
    )
    assert nested_out.count("gallery-demos: error:") == 1

    (nested / "01-sizes.html").unlink()
    (nested / "02-sizes.html").unlink()
    (badge / "01-sizes.html").unlink()
    assert runner.main(["gallery-demos"]) == 0
    assert "gallery-demos: ok" in capsys.readouterr().out


def _write_demo(tmp_path: Path, relative: str, body: str) -> None:
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_gallery_extends_rejects_extends_and_keeps_literals(
    tmp_path, monkeypatch, capsys
):
    """A live {% extends %} in a demo fails. Comments, verbatim, and {{ }} do not.

    A gallery page outside demos/ may extend. A {# #} that contains
    {% comment %} does not swallow the next tag.
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    demo = "n26/designsystem/templates/designsystem/demos/badge/10-basic.html"
    page = "n26/designsystem/templates/designsystem/page.html"
    _write_demo(
        tmp_path,
        demo,
        '{# {% comment %} #}\n{% extends "designsystem/page.html" %}\n',
    )
    _write_demo(tmp_path, page, '{% extends "designsystem/base.html" %}\n')

    assert runner.main(["gallery-extends"]) == 1
    failed = capsys.readouterr().out
    assert (
        "gallery-extends: error: "
        "n26/designsystem/templates/designsystem/demos/badge/10-basic.html:2: "
        "{% extends %} replaces the gallery include with a full page" in failed
    )
    assert "page.html" not in failed

    _write_demo(
        tmp_path,
        demo,
        "{# note: The class prop extends the muted defaults. "
        '{% extends "designsystem/page.html" %} #}\n'
        '{% comment "shown as text" %}\n'
        '{% extends "designsystem/page.html" %}\n'
        "{% endcomment %}\n"
        "{% comment %}\n"
        "{% endcomment example %}\n"
        '{% extends "designsystem/page.html" %}\n'
        "{% endcomment %}\n"
        "{% verbatim sample %}\n"
        "{% endverbatim %}\n"
        '{% extends "designsystem/page.html" %}\n'
        "{% endverbatim sample %}\n"
        "<c-ui.badge>{{ \"{% extends 'designsystem/page.html' %}\" }}</c-ui.badge>\n"
        '{% if label == "{% extends %}" %}literal{% endif %}\n'
        '{%extends "designsystem/page.html"%}\n',
    )
    assert runner.main(["gallery-extends"]) == 1
    nospace = capsys.readouterr().out
    assert "10-basic.html:15:" in nospace
    assert nospace.count("gallery-extends: error:") == 1
    assert "page.html" not in nospace


def test_gallery_meta_rejects_unknown_keys(tmp_path, monkeypatch, capsys):
    """A leading key other than title, note, or layout fails.

    A blank line stays in the run. The first line that is not a {# #}
    comment ends it, so {# djlint:off #} and a later typo in the body
    are not keys. A gallery page outside demos/ is not a demo.
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    demo = "n26/designsystem/templates/designsystem/demos/badge/10-basic.html"
    page = "n26/designsystem/templates/designsystem/page.html"
    _write_demo(
        tmp_path,
        demo,
        "{# title: Solid #}\n"
        "\n"
        "{# titel: dropped #}\n"
        "{# layout: col #}\n"
        "<c-ui.badge>solid</c-ui.badge>\n"
        "{# djlint:off #}\n"
        "{# titel: body #}\n",
    )
    _write_demo(tmp_path, page, "{# titel: not a demo #}\n")

    assert runner.main(["gallery-meta"]) == 1
    failed = capsys.readouterr().out
    assert (
        "gallery-meta: error: "
        "n26/designsystem/templates/designsystem/demos/badge/10-basic.html:3: "
        "unknown metadata key 'titel'; demos.py stops the run here and drops "
        "later title, note, and layout" in failed
    )
    assert failed.count("gallery-meta: error:") == 1
    assert "page.html" not in failed
    assert "djlint" not in failed

    _write_demo(
        tmp_path,
        demo,
        "{# title: Solid #}\n"
        "{#  note : still metadata #}\n"
        "\n"
        "{# layout: col #}\n"
        "<c-ui.badge>solid</c-ui.badge>\n"
        "{# djlint:off #}\n"
        "{# Title: body #}\n",
    )
    assert runner.main(["gallery-meta"]) == 0
    assert "gallery-meta: ok" in capsys.readouterr().out

    _write_demo(tmp_path, demo, "{# Title: Wrong case #}\n<p>solid</p>\n")
    assert runner.main(["gallery-meta"]) == 1
    wrong_case = capsys.readouterr().out
    assert "unknown metadata key 'Title'" in wrong_case
    assert wrong_case.count("gallery-meta: error:") == 1


def test_gallery_meta_rejects_a_layout_value(tmp_path, monkeypatch, capsys):
    """layout must be row, col, or full. Omitting it keeps the row default.

    A bad value fails in the leading run. A {# #} that is not key: value
    does not end the run, so a later layout value still fails, and that
    comment fails too. The same value after the first other line is body
    source. A gallery page outside demos/ is not a demo.
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    demo = "n26/designsystem/templates/designsystem/demos/badge/10-basic.html"
    page = "n26/designsystem/templates/designsystem/page.html"
    _write_demo(
        tmp_path,
        demo,
        "{# title: Solid #}\n{# layout: column #}\n<p>solid</p>\n",
    )
    _write_demo(tmp_path, page, "{# layout: column #}\n")

    assert runner.main(["gallery-meta"]) == 1
    failed = capsys.readouterr().out
    assert (
        "gallery-meta: error: "
        "n26/designsystem/templates/designsystem/demos/badge/10-basic.html:2: "
        "layout 'column' is not row, col, or full, so the demo canvas "
        "gets neither the flex classes nor the plain full canvas" in failed
    )
    assert failed.count("gallery-meta: error:") == 1
    assert "page.html" not in failed

    for body in (
        "{# title: Solid #}\n<p>solid</p>\n",
        "{# layout: row #}\n<p>solid</p>\n",
        "{# layout: col #}\n<p>solid</p>\n",
        "{# layout: full #}\n<p>solid</p>\n",
        "{# title: Solid #}\n<p>solid</p>\n{# layout: column #}\n",
    ):
        _write_demo(tmp_path, demo, body)
        assert runner.main(["gallery-meta"]) == 0, body
        assert "gallery-meta: ok" in capsys.readouterr().out

    _write_demo(
        tmp_path,
        demo,
        "{# not a key #}\n{# layout: column #}\n<p>solid</p>\n",
    )
    assert runner.main(["gallery-meta"]) == 1
    continued = capsys.readouterr().out
    assert "10-basic.html:1: metadata comment is not key: value" in continued
    assert "10-basic.html:2: layout 'column'" in continued
    assert continued.count("gallery-meta: error:") == 2

    _write_demo(
        tmp_path,
        demo,
        "{# layout: column #}\n{# titel: dropped #}\n<p>solid</p>\n",
    )
    assert runner.main(["gallery-meta"]) == 1
    both = capsys.readouterr().out
    assert "10-basic.html:1: layout 'column'" in both
    assert "10-basic.html:2: unknown metadata key 'titel'" in both
    assert both.count("gallery-meta: error:") == 2


def test_gallery_meta_rejects_a_comment_that_is_not_key_value(
    tmp_path, monkeypatch, capsys
):
    """A leading {# #} that is not key: value fails.

    demos.py stops there, so later metadata is dropped and the comment
    is shown in the demo source. The scan still continues, so a later
    unknown key in the same run fails too. A {# #} after the first
    other line is body source, including {# djlint:off #}. A gallery
    page outside demos/ is not a demo.
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    demo = "n26/designsystem/templates/designsystem/demos/badge/10-basic.html"
    page = "n26/designsystem/templates/designsystem/page.html"
    _write_demo(
        tmp_path,
        demo,
        "{# title: Solid #}\n"
        "{# kept as a comment, not a key #}\n"
        "{# note: dropped #}\n"
        "{# layout: col #}\n"
        "<c-ui.badge>solid</c-ui.badge>\n"
        "{# djlint:off #}\n"
        "{# also not a key #}\n",
    )
    _write_demo(tmp_path, page, "{# not a demo #}\n")

    assert runner.main(["gallery-meta"]) == 1
    failed = capsys.readouterr().out
    assert (
        "gallery-meta: error: "
        "n26/designsystem/templates/designsystem/demos/badge/10-basic.html:2: "
        "metadata comment is not key: value; demos.py stops the run here, "
        "drops later title, note, and layout, and shows the comment in "
        "the demo source" in failed
    )
    assert failed.count("gallery-meta: error:") == 1
    assert "page.html" not in failed
    assert "djlint" not in failed
    assert "also not a key" not in failed

    _write_demo(
        tmp_path,
        demo,
        "{# not a key #}\n{# titel: dropped #}\n<p>solid</p>\n",
    )
    assert runner.main(["gallery-meta"]) == 1
    both = capsys.readouterr().out
    assert "10-basic.html:1: metadata comment is not key: value" in both
    assert "10-basic.html:2: unknown metadata key 'titel'" in both
    assert both.count("gallery-meta: error:") == 2

    _write_demo(
        tmp_path,
        demo,
        "{# title: Solid #}\n"
        "\n"
        "{# layout: col #}\n"
        "<c-ui.badge>solid</c-ui.badge>\n"
        "{# djlint:off #}\n"
        "{# not a key #}\n",
    )
    assert runner.main(["gallery-meta"]) == 0
    assert "gallery-meta: ok" in capsys.readouterr().out


def _write_gallery_template(tmp_path: Path, catalog: str, files: dict[str, str]):
    catalog_path = tmp_path / "n26" / "designsystem" / "catalog.py"
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    catalog_path.write_text(catalog, encoding="utf-8")
    for relative, body in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


def test_gallery_template_requires_a_resolved_file(tmp_path, monkeypatch, capsys):
    """A missing path exits 1. An empty path, a local file, and a kit file do not.

    ``..`` is not a path inside the template roots, even when joining it
    would land on a file that exists.
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    present = {
        "n26/core/templates/cotton/n26/badge.html": "<p>badge</p>\n",
        "n26/core/templates/cotton/ui/button.html": "<p>button</p>\n",
        "n26/core/templates/cotton/n26/badge/mark.html": "<p>mark</p>\n",
    }
    _write_gallery_template(
        tmp_path,
        "Component(\n"
        '    slug="badge",\n'
        '    tag="c-n26.badge",\n'
        '    template="n26/badge.html",\n'
        '    summary="A badge.",\n'
        ")\n"
        "Component(\n"
        '    slug="button",\n'
        '    tag="c-ui.button",\n'
        '    template="button.html",\n'
        '    summary="A button.",\n'
        ")\n"
        "Component(\n"
        '    slug="island",\n'
        '    tag="c-n26.island",\n'
        '    template="",\n'
        '    summary="No cotton file.",\n'
        ")\n"
        "Component(\n"
        '    slug="adapter",\n'
        '    tag="c-n26.adapter",\n'
        "    template=None,\n"
        '    summary="React only.",\n'
        ")\n"
        'Part("c-n26.badge.mark", "n26/badge/mark.html", "A mark.")\n',
        present,
    )

    assert runner.main(["gallery-template"]) == 0
    assert "gallery-template: ok" in capsys.readouterr().out

    _write_gallery_template(
        tmp_path,
        "Component(\n"
        '    slug="badge",\n'
        '    tag="c-n26.badge",\n'
        '    template="n26/missing.html",\n'
        '    summary="Missing.",\n'
        ")\n"
        'Part("c-n26.badge.mark", "n26/also-missing.html", "Missing.")\n',
        {},
    )
    assert runner.main(["gallery-template"]) == 1
    failed = capsys.readouterr().out
    assert (
        "gallery-template: error: n26/designsystem/catalog.py:4: "
        "template 'n26/missing.html' does not resolve, so the gallery "
        "cannot read its props" in failed
    )
    assert (
        "gallery-template: error: n26/designsystem/catalog.py:7: "
        "template 'n26/also-missing.html' does not resolve" in failed
    )

    _write_gallery_template(
        tmp_path,
        'Component(slug="island", tag="c-n26.island", template="", summary="No file.")\n'
        'Component(slug="adapter", tag="c-n26.adapter", template=None, summary="React.")\n',
        {},
    )
    assert runner.main(["gallery-template"]) == 0
    assert "gallery-template: ok" in capsys.readouterr().out

    _write_gallery_template(
        tmp_path,
        'Component(slug="composer", tag="c-ui.composer", template="composer.html", summary="Kit.")\n',
        {},
    )
    assert runner.main(["gallery-template"]) == 0
    assert "gallery-template: ok" in capsys.readouterr().out

    _write_gallery_template(
        tmp_path,
        "Component(\n"
        '    slug="badge",\n'
        '    tag="c-n26.badge",\n'
        '    template="../../../designsystem/catalog.py",\n'
        '    summary="Escapes.",\n'
        ")\n",
        {},
    )
    assert runner.main(["gallery-template"]) == 1
    escaped = capsys.readouterr().out
    assert "template '../../../designsystem/catalog.py' does not resolve" in escaped


_APPS = {
    "n26/core/apps.py": ("N26Config", "n26.core", "n26"),
    "n26/library/apps.py": ("LibraryConfig", "n26.library", "library"),
    "n26/designsystem/apps.py": (
        "DesignSystemConfig",
        "n26.designsystem",
        "designsystem",
    ),
}


def _write_n26_apps(
    tmp_path: Path,
    *,
    labels: dict[str, str] | None = None,
    names: dict[str, str] | None = None,
    installed: list[str] | None = None,
) -> None:
    labels = labels or {}
    names = names or {}
    for rel, (class_name, module, label) in _APPS.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        module_name = names.get(rel, module)
        label_name = labels.get(rel, label)
        path.write_text(
            "from django.apps import AppConfig\n"
            "\n"
            "\n"
            f"class {class_name}(AppConfig):\n"
            f"    name = {module_name!r}\n"
            f"    label = {label_name!r}\n",
            encoding="utf-8",
        )
    apps = installed or ["django_cotton", "n26.core", "django_cotton_ui"]
    lines = ["INSTALLED_APPS = [", *[f"    {app!r}," for app in apps], "]", ""]
    settings = tmp_path / "gyrinx" / "settings.py"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text("\n".join(lines), encoding="utf-8")


def test_n26_apps_pins_labels_and_installed_apps_order(tmp_path, monkeypatch, capsys):
    """Pinned AppConfig labels, and n26.core before django_cotton_ui."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    _write_n26_apps(tmp_path)

    assert runner.main(["n26-apps"]) == 0
    assert "n26-apps: ok" in capsys.readouterr().out

    _write_n26_apps(
        tmp_path,
        installed=["django_cotton", "django_cotton_ui", "n26.core"],
    )
    assert runner.main(["n26-apps"]) == 1
    failed = capsys.readouterr().out
    assert (
        "n26-apps: error: gyrinx/settings.py:4: "
        "n26.core is after django_cotton_ui in INSTALLED_APPS; "
        "cotton/ui overrides lose to the kit" in failed
    )

    _write_n26_apps(tmp_path, labels={"n26/library/apps.py": "content"})
    assert runner.main(["n26-apps"]) == 1
    relabelled = capsys.readouterr().out
    assert (
        "n26-apps: error: n26/library/apps.py:6: "
        "label is 'content'; pinned label is 'library' "
        "(migrations and string model references use it)" in relabelled
    )
    assert "settings.py" not in relabelled

    _write_n26_apps(tmp_path, names={"n26/core/apps.py": "n26.player"})
    assert runner.main(["n26-apps"]) == 1
    renamed = capsys.readouterr().out
    assert (
        "n26-apps: error: n26/core/apps.py:5: "
        "name is 'n26.player'; pinned name is 'n26.core'" in renamed
    )

    _write_n26_apps(tmp_path)
    (tmp_path / "n26" / "designsystem" / "apps.py").unlink()
    assert runner.main(["n26-apps"]) == 1
    missing = capsys.readouterr().out
    assert "n26-apps: error: n26/designsystem/apps.py: missing file" in missing


def _write_cotton(tmp_path: Path, relative: str, body: str) -> None:
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def test_cotton_comment_requires_the_gallery_block(tmp_path, monkeypatch, capsys):
    """The gallery docs block opens the component. Load tags may come first.

    A named comment and a whitespace-control dash do not match
    introspect._COMMENT. A page outside cotton/ is not scanned.
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    component = "n26/core/templates/cotton/n26/badge.html"
    page = "n26/core/templates/n26/page.html"
    _write_cotton(tmp_path, page, "<div>not a component</div>\n")
    _write_cotton(
        tmp_path,
        component,
        "{% load static %}\n\n{% comment %}\n<c-n26.badge>\n{% endcomment %}\n",
    )

    assert runner.main(["cotton-comment"]) == 0
    assert "cotton-comment: ok" in capsys.readouterr().out

    _write_cotton(
        tmp_path,
        component,
        "{%- load static %}\n{% load n26_rows %}\n{% comment %}{% endcomment %}",
    )
    assert runner.main(["cotton-comment"]) == 0
    assert "cotton-comment: ok" in capsys.readouterr().out

    _write_cotton(
        tmp_path,
        component,
        "<div>no docs</div>\n{% comment %}\nlate\n{% endcomment %}\n",
    )
    assert runner.main(["cotton-comment"]) == 1
    failed = capsys.readouterr().out
    assert (
        "cotton-comment: error: "
        "n26/core/templates/cotton/n26/badge.html:1: "
        "open with {% comment %} so the gallery can read the component docs. "
        "{% load %} may come first." in failed
    )
    assert "n26/core/templates/n26/page.html" not in failed

    _write_cotton(tmp_path, component, '{% comment "docs" %}\n{% endcomment %}\n')
    assert runner.main(["cotton-comment"]) == 1
    named = capsys.readouterr().out
    assert "badge.html:1:" in named
    assert "open with {% comment %}" in named

    _write_cotton(tmp_path, component, "{%- comment %}\n{% endcomment %}\n")
    assert runner.main(["cotton-comment"]) == 1
    dashed = capsys.readouterr().out
    assert "badge.html:1:" in dashed
    assert "open with {% comment %}" in dashed

    _write_cotton(tmp_path, component, "{% comment %}\nno closer\n")
    assert runner.main(["cotton-comment"]) == 1
    unclosed = capsys.readouterr().out
    assert (
        "cotton-comment: error: "
        "n26/core/templates/cotton/n26/badge.html:1: "
        "close the opening {% comment %} with {% endcomment %} "
        "so the gallery can read the docs." in unclosed
    )

    _write_cotton(tmp_path, component, "{% load static %}\n<div></div>\n")
    assert runner.main(["cotton-comment"]) == 1
    after_load = capsys.readouterr().out
    assert "badge.html:2:" in after_load
    assert "open with {% comment %}" in after_load


def _write_setting_models(tmp_path: Path, files: dict[str, str]) -> None:
    root = tmp_path / "n26"
    if root.exists():
        shutil.rmtree(root)
    for rel, body in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(body).strip() + "\n", encoding="utf-8")


def _setting_import_message(name: str, module: str, *, missing_init: bool) -> str:
    init = "n26/core/models/__init__.py"
    if missing_init:
        detail = f"{init} is missing"
        fix = f"Import it from {module}"
    else:
        detail = f"{init} does not import it from {module}"
        fix = "Add that import"
    return (
        f"{name} is decorated with @setting_group but {detail}. "
        f"{fix} so the decorator runs when Django loads the models package "
        "and the group is registered in SETTING_GROUPS"
    )


def test_setting_groups_requires_the_package_import(tmp_path, monkeypatch, capsys):
    """Each @setting_group class is named in the models package import.

    __all__ does not run the decorator. A sibling import from the same
    module does not stand in for this class. An import inside a function
    or TYPE_CHECKING does not run when Django loads the package.
    """
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)
    module = "n26.core.models.settings"
    called = """\
        @setting_group("left-out", "assignment")
        class LeftOut:
            pass
        """

    def check(files: dict[str, str]) -> tuple[int, str]:
        _write_setting_models(tmp_path, files)
        code = runner.main(["setting-groups"])
        return code, capsys.readouterr().out

    code, out = check(
        {
            "n26/core/models/__init__.py": """\
                def setting_group(key, applies_to):
                    def decorate(cls):
                        return cls
                    return decorate

                @setting_group("inline", "assignment")
                class InlineGroup:
                    pass

                from n26.core.models.settings import ProfileRole
                from n26.core.models.bare import BareGroup as Registered
                from .extra import ExtraGroup
                """,
            "n26/core/models/settings.py": """\
                @other
                @setting_group("profile-role", "assignment")
                class ProfileRole:
                    pass

                class Plain:
                    pass

                class Outer:
                    @setting_group("nested", "assignment")
                    class Nested:
                        pass
                """,
            "n26/core/models/extra.py": """\
                @groups.setting_group("extra", "assignment")
                class ExtraGroup:
                    pass
                """,
            "n26/core/models/bare.py": """\
                @setting_group
                class BareGroup:
                    pass
                """,
            "n26/library/models/rogue.py": """\
                @setting_group("rogue", "assignment")
                class Rogue:
                    pass
                """,
        }
    )
    assert code == 0, out
    assert "setting-groups: ok" in out

    code, out = check(
        {
            "n26/core/models/__init__.py": """\
                from n26.core.models.settings import ProfileRole

                __all__ = ["ProfileRole", "LeftOut"]
                """,
            "n26/core/models/settings.py": """\
                @setting_group("profile-role", "assignment")
                class ProfileRole:
                    pass


                @setting_group("left-out", "assignment")
                class LeftOut:
                    pass
                """,
        }
    )
    assert code == 1
    assert (
        "setting-groups: error: n26/core/models/settings.py:7: "
        + _setting_import_message("LeftOut", module, missing_init=False)
        in out
    )
    assert "ProfileRole" not in out

    for body in (
        called,
        "@setting_group\nclass LeftOut:\n    pass\n",
        '@groups.setting_group("left-out", "assignment")\nclass LeftOut:\n    pass\n',
        "@groups.setting_group\nclass LeftOut:\n    pass\n",
    ):
        code, out = check(
            {
                "n26/core/models/__init__.py": "",
                "n26/core/models/settings.py": body,
            }
        )
        assert code == 1
        assert (
            "setting-groups: error: n26/core/models/settings.py:2: "
            + _setting_import_message("LeftOut", module, missing_init=False)
            in out
        )

    code, out = check(
        {
            "n26/core/models/__init__.py": """\
                from n26.core.models.settings import *
                """,
            "n26/core/models/settings.py": called,
        }
    )
    assert code == 1
    assert "does not import it from n26.core.models.settings" in out

    code, out = check(
        {
            "n26/core/models/__init__.py": """\
                def load():
                    from n26.core.models.settings import LeftOut
                """,
            "n26/core/models/settings.py": called,
        }
    )
    assert code == 1
    assert "does not import it from n26.core.models.settings" in out

    code, out = check(
        {
            "n26/core/models/__init__.py": """\
                from typing import TYPE_CHECKING

                if TYPE_CHECKING:
                    from n26.core.models.settings import LeftOut
                """,
            "n26/core/models/settings.py": called,
        }
    )
    assert code == 1
    assert "does not import it from n26.core.models.settings" in out

    code, out = check(
        {
            "n26/core/models/__init__.py": """\
                from n26.core.models.other import LeftOut
                """,
            "n26/core/models/settings.py": called,
        }
    )
    assert code == 1
    assert "does not import it from n26.core.models.settings" in out
    assert "n26.core.models.other" not in out

    code, out = check(
        {
            "n26/core/models/__init__.py": """\
                from .settings import LeftOut
                """,
            "n26/core/models/settings.py": called,
        }
    )
    assert code == 0, out
    assert "setting-groups: ok" in out

    code, out = check({"n26/core/models/settings.py": called})
    assert code == 1
    assert (
        "setting-groups: error: n26/core/models/settings.py:2: "
        + _setting_import_message("LeftOut", module, missing_init=True)
        in out
    )

    code, out = check(
        {
            "n26/core/models/__init__.py": """\
                from n26.core.models.settings import Kept
                """,
            "n26/core/models/settings.py": called,
            "n26/core/models/broken.py": "def (\n",
        }
    )
    assert code == 1
    assert "setting-groups: error: n26/core/models/broken.py: cannot read:" in out
    assert "LeftOut" in out

    code, out = check(
        {
            "n26/core/models/__init__.py": "",
            "n26/core/models/settings.py": """\
                @setting_group_extra("left-out", "assignment")
                class LeftOut:
                    pass

                @other
                class Other:
                    pass
                """,
        }
    )
    assert code == 0, out
    assert "setting-groups: ok" in out


def test_icon_class_rejects_space_separated_bootstrap_icons(
    tmp_path, monkeypatch, capsys
):
    """A bi bi- class fails. Prose, code, and comments do not."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    def check(files: dict[str, str]) -> tuple[int, str]:
        for path in tmp_path.rglob("*.html"):
            path.unlink()
        for rel, text in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        code = runner.main(["icon-class"])
        return code, capsys.readouterr().out

    clean = (
        '<i class="bi-pencil" aria-hidden="true"></i>\n'
        "<p>\n"
        "    <code>bi bi-pencil</code>\n"
        '    <code>class="bi bi-pencil"</code>\n'
        "</p>\n"
    )
    code, out = check({"n23/core/templates/core/icon.html": clean})
    assert code == 0, out
    assert "icon-class: ok" in out

    code, out = check(
        {
            "n23/core/templates/core/icon.html": (
                '<p>keep</p>\n<i class="bi bi-pencil" aria-hidden="true"></i>\n'
            )
        }
    )
    assert code == 1
    assert (
        "icon-class: error: n23/core/templates/core/icon.html:2: "
        'class uses "bi bi-pencil"; write "bi-pencil". '
        "The icon is the hyphenated class."
    ) in out

    code, out = check(
        {
            "gyrinx/templates/icon.html": "<i class='bi bi-info-circle'></i>\n",
            "n26/core/templates/n26/icon.html": (
                '<i class="me-1 bi bi-trash" aria-hidden="true"></i>\n'
            ),
            "docs/note.html": '<i class="bi bi-pencil"></i>\n',
        }
    )
    assert code == 1
    assert (
        "icon-class: error: gyrinx/templates/icon.html:1: "
        'class uses "bi bi-info-circle"; write "bi-info-circle".'
    ) in out
    assert (
        "icon-class: error: n26/core/templates/n26/icon.html:1: "
        'class uses "bi bi-trash"; write "bi-trash".'
    ) in out
    assert "docs/note.html" not in out

    code, out = check(
        {
            "n23/core/templates/core/icon.html": (
                '<i class="bi bi-dice-{{ roll }}"></i>\n'
                "<i\n"
                '    class="bi bi-plus-lg"\n'
                "></i>\n"
                "<div class=\"{{ 'bi bi-pencil' }}\"></div>\n"
            )
        }
    )
    assert code == 1
    assert 'class uses "bi bi-dice-{{ roll }}"; write "bi-dice-{{ roll }}".' in out
    assert "n23/core/templates/core/icon.html:3:" in out
    assert 'class uses "bi bi-plus-lg"; write "bi-plus-lg".' in out
    assert 'class uses "bi bi-pencil"; write "bi-pencil".' in out
    assert out.count("icon-class: error:") == 3

    hidden = (
        '{# class="bi bi-pencil" #}\n'
        "{% comment %}\n"
        '<i class="bi bi-trash"></i>\n'
        "{% endcomment %}\n"
        '<!-- <i class="bi bi-info-circle"></i> -->\n'
        '{% comment "retired" %}\n'
        '<i class="bi bi-plus-lg"></i>\n'
        "{% endcomment %}\n"
        '<i class="bi-pencil"></i>\n'
        '<div class="btn {% if el == "bi bi-pencil" %}on{% endif %}"></div>\n'
        '<code>class="bi bi-pencil"</code>\n'
    )
    code, out = check({"n23/core/templates/core/icon.html": hidden})
    assert code == 0, out

    code, out = check(
        {
            "n23/core/templates/core/icon.html": (
                "{# {% comment %} #}\n"
                '<i class="bi bi-pencil"></i>\n'
                "{% verbatim %}\n"
                "{% comment %}\n"
                '<i class="bi bi-trash"></i>\n'
                "{% endcomment %}\n"
                "{% endverbatim %}\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/icon.html:2:" in out
    assert "n23/core/templates/core/icon.html:5:" in out
    assert out.count("icon-class: error:") == 2

    code, out = check(
        {
            "n23/core/templates/core/icon.html": (
                '<i class="bi-pencil" title=\'class="bi bi-pencil"\'></i>\n'
                "{# <!-- #}\n"
                '<i class="bi bi-trash"></i>\n'
                "-->\n"
            )
        }
    )
    assert code == 1
    assert 'class uses "bi bi-trash"; write "bi-trash".' in out
    assert "bi-pencil" not in out
    assert out.count("icon-class: error:") == 1


def test_icon_class_rejects_removed_circle_icons(tmp_path, monkeypatch, capsys):
    """bi-check-circle and bi-plus-circle fail. The lg and -fill names do not."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    def check(files: dict[str, str]) -> tuple[int, str]:
        for path in tmp_path.rglob("*.html"):
            path.unlink()
        for rel, text in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        code = runner.main(["icon-class"])
        return code, capsys.readouterr().out

    clean = (
        '<i class="bi-plus-lg" aria-hidden="true"></i>\n'
        '<i class="bi-check-lg" aria-hidden="true"></i>\n'
        '<i class="bi-plus-circle-fill" aria-hidden="true"></i>\n'
        '<i class="bi-check-circle-fill" aria-hidden="true"></i>\n'
        '<i class="bi-info-circle" aria-hidden="true"></i>\n'
        "<p>\n"
        "    <code>bi-plus-circle</code>\n"
        '    <code>class="bi-check-circle"</code>\n'
        "</p>\n"
        '<div class="btn {% if el == "bi-plus-circle" %}on{% endif %}"></div>\n'
    )
    code, out = check({"n23/core/templates/core/icon.html": clean})
    assert code == 0, out
    assert "icon-class: ok" in out

    code, out = check(
        {
            "n23/core/templates/core/icon.html": (
                '<p>keep</p>\n<i class="bi-plus-circle" aria-hidden="true"></i>\n'
            )
        }
    )
    assert code == 1
    assert (
        "icon-class: error: n23/core/templates/core/icon.html:2: "
        'class uses "bi-plus-circle"; write "bi-plus-lg". '
        "bi-plus-circle is removed."
    ) in out
    assert out.count("icon-class: error:") == 1

    code, out = check(
        {
            "gyrinx/templates/icon.html": "<i class='bi-check-circle'></i>\n",
            "n26/core/templates/n26/icon.html": (
                '<i class="me-1 bi-check-circle" aria-hidden="true"></i>\n'
            ),
            "docs/note.html": '<i class="bi-plus-circle"></i>\n',
        }
    )
    assert code == 1
    assert (
        "icon-class: error: gyrinx/templates/icon.html:1: "
        'class uses "bi-check-circle"; write "bi-check-lg". '
        "bi-check-circle is removed."
    ) in out
    assert (
        "icon-class: error: n26/core/templates/n26/icon.html:1: "
        'class uses "bi-check-circle"; write "bi-check-lg".'
    ) in out
    assert "docs/note.html" not in out
    assert out.count("icon-class: error:") == 2

    code, out = check(
        {"n23/core/templates/core/icon.html": '<i class="bi bi-plus-circle"></i>\n'}
    )
    assert code == 1
    assert (
        'class uses "bi bi-plus-circle"; write "bi-plus-lg". '
        "The icon is the hyphenated class. bi-plus-circle is removed."
    ) in out
    assert 'write "bi-plus-circle"' not in out
    assert out.count("icon-class: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/icon.html": (
                '<i class="bi bi-check-circle bi-plus-circle"></i>\n'
                '<i class="bi-plus-circle{{ extra }}"></i>\n'
                '<i class="bi bi-plus-circle{{ extra }}"></i>\n'
                '<i class="{% if on %}bi-check-circle{% else %}bi-check-lg{% endif %}"></i>\n'
            )
        }
    )
    assert code == 1
    assert (
        'class uses "bi bi-check-circle"; write "bi-check-lg". '
        "The icon is the hyphenated class. bi-check-circle is removed."
    ) in out
    assert 'class uses "bi-plus-circle"; write "bi-plus-lg".' in out
    assert (
        'class uses "bi-plus-circle{{ extra }}"; write "bi-plus-lg{{ extra }}". '
        "bi-plus-circle is removed."
    ) in out
    assert (
        'class uses "bi bi-plus-circle{{ extra }}"; write "bi-plus-lg{{ extra }}". '
        "The icon is the hyphenated class. bi-plus-circle is removed."
    ) in out
    assert "n23/core/templates/core/icon.html:4:" in out
    assert 'write "bi-check-circle"' not in out
    assert 'write "bi-plus-circle"' not in out
    assert out.count("icon-class: error:") == 5

    code, out = check(
        {
            "n23/core/templates/core/icon.html": (
                '<i class="{% if on %}bi bi-plus-circle{% else %}bi bi-pencil{% endif %}"></i>\n'
                '<i class="{% else %}bi bi-plus-lg"></i>\n'
            )
        }
    )
    assert code == 1
    assert (
        'class uses "bi bi-plus-circle"; write "bi-plus-lg". '
        "The icon is the hyphenated class. bi-plus-circle is removed."
    ) in out
    assert 'class uses "bi bi-pencil"; write "bi-pencil".' in out
    assert 'class uses "bi bi-plus-lg"; write "bi-plus-lg".' in out
    assert 'write "bi-plus-circle"' not in out
    assert "bi bi-plus-lg" in out
    assert out.count("icon-class: error:") == 3

    hidden = (
        '{# class="bi-plus-circle" #}\n'
        "{% comment %}\n"
        '<i class="bi-check-circle"></i>\n'
        "{% endcomment %}\n"
        '<!-- <i class="bi-plus-circle"></i> -->\n'
        '<i class="bi-check-lg"></i>\n'
    )
    code, out = check({"n23/core/templates/core/icon.html": hidden})
    assert code == 0, out


def test_badge_class_rejects_colour_background_on_a_badge(
    tmp_path, monkeypatch, capsys
):
    """A colour bg-* token beside badge fails. text-bg-* and prose do not."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    def check(files: dict[str, str]) -> tuple[int, str]:
        for path in tmp_path.rglob("*.html"):
            path.unlink()
        for rel, text in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        code = runner.main(["badge-class"])
        return code, capsys.readouterr().out

    clean = (
        '<span class="badge text-bg-warning">Hurt</span>\n'
        "<p>\n"
        "    <code>badge bg-warning</code>\n"
        '    <code>class="badge bg-warning"</code>\n'
        "</p>\n"
        '<div class="bg-warning">Not a badge</div>\n'
        '<span class="badge bg-transparent bg-opacity-10 bg-body-secondary"></span>\n'
        '<span class="badge bg-opacity-{{ level }} bg-body-{{ tone }}"></span>\n'
        '<span class="badge bg-opacity-{% if faint %}10{% else %}25{% endif %}"></span>\n'
        '<span class="badge bg-body-{% if raised %}secondary{% endif %}"></span>\n'
        '<span class="badge text-bg-primary bg-gradient">Gloss</span>\n'
    )
    code, out = check({"n23/core/templates/core/badge.html": clean})
    assert code == 0, out
    assert "badge-class: ok" in out

    code, out = check(
        {
            "n23/core/templates/core/badge.html": (
                '<span class="badge bg-{% if on %}warning{% else %}danger{% endif %}"></span>\n'
            )
        }
    )
    assert code == 1
    assert 'class uses "bg-" on a badge; write "text-bg-*".' in out
    assert out.count("badge-class: error:") == 1

    code, out = check(
        {
            "gyrinx/templates/cotton/badge.html": (
                '<{% if link %}a href="{{ link }}"{% else %}span{% endif %}'
                ' class="badge text-bg-{{ tone }}">x</span>\n'
                '<{% if box %}div{% else %}span{% endif %} class="bg-warning"></div>\n'
            )
        }
    )
    assert code == 0, out

    code, out = check(
        {
            "gyrinx/templates/cotton/badge.html": (
                '<{% if link %}a href="{{ link }}"{% else %}span{% endif %}'
                ' class="badge bg-{{ tone }}">x</span>\n'
            )
        }
    )
    assert code == 1
    assert 'class uses "bg-{{ tone }}" on a badge; write "text-bg-{{ tone }}".' in out
    assert out.count("badge-class: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/badge.html": (
                '<p>keep</p>\n<span class="badge bg-warning">Hurt</span>\n'
            )
        }
    )
    assert code == 1
    assert (
        "badge-class: error: n23/core/templates/core/badge.html:2: "
        'class uses "bg-warning" on a badge; write "text-bg-warning". '
        "bg-* alone fails dark-mode contrast."
    ) in out

    code, out = check(
        {
            "gyrinx/templates/badge.html": "<span class='bg-danger badge'>Dead</span>\n",
            "n26/core/templates/n26/badge.html": (
                '<span class="ms-2 badge bg-primary-subtle">Tag</span>\n'
                '<span class="badge bg-black">Ink</span>\n'
            ),
            "docs/note.html": '<span class="badge bg-warning">Hurt</span>\n',
        }
    )
    assert code == 1
    assert (
        "badge-class: error: gyrinx/templates/badge.html:1: "
        'class uses "bg-danger" on a badge; write "text-bg-danger".'
    ) in out
    assert (
        "badge-class: error: n26/core/templates/n26/badge.html:1: "
        'class uses "bg-primary-subtle" on a badge; write "text-bg-*".'
    ) in out
    assert (
        "badge-class: error: n26/core/templates/n26/badge.html:2: "
        'class uses "bg-black" on a badge; write "text-bg-*".'
    ) in out
    assert "text-bg-primary-subtle" not in out
    assert "text-bg-black" not in out
    assert "docs/note.html" not in out

    code, out = check(
        {
            "n23/core/templates/core/badge.html": (
                '<span class="badge bg-{{ color }}">State</span>\n'
                "<span\n"
                '    class="badge bg-secondary"\n'
                "></span>\n"
                "<div class=\"{{ 'badge bg-info' }}\"></div>\n"
                '<span class="badge {% if on %}bg-warning{% else %}text-bg-success{% endif %}"></span>\n'
                "<span class=\"{% if kind == 'badge' %}bg-dark{% endif %}\"></span>\n"
                '<span class="rounded-circle bg-{{ color }}"></span>\n'
            )
        }
    )
    assert code == 1
    assert 'class uses "bg-{{ color }}" on a badge; write "text-bg-{{ color }}".' in out
    assert "n23/core/templates/core/badge.html:3:" in out
    assert 'class uses "bg-secondary" on a badge; write "text-bg-secondary".' in out
    assert 'class uses "bg-info" on a badge; write "text-bg-info".' in out
    assert 'class uses "bg-warning" on a badge; write "text-bg-warning".' in out
    assert "bg-dark" not in out
    assert out.count("badge-class: error:") == 4

    hidden = (
        '{# class="badge bg-warning" #}\n'
        "{% comment %}\n"
        '<span class="badge bg-danger"></span>\n'
        "{% endcomment %}\n"
        '<!-- <span class="badge bg-info"></span> -->\n'
        '{% comment "retired" %}\n'
        '<span class="badge bg-primary"></span>\n'
        "{% endcomment %}\n"
        '<span class="badge text-bg-secondary"></span>\n'
        '<div class="btn {% if el == "badge bg-warning" %}on{% endif %}"></div>\n'
        '<code>class="badge bg-warning"</code>\n'
    )
    code, out = check({"n23/core/templates/core/badge.html": hidden})
    assert code == 0, out

    code, out = check(
        {
            "n23/core/templates/core/badge.html": (
                "{# {% comment %} #}\n"
                '<span class="badge bg-warning"></span>\n'
                "{% verbatim %}\n"
                "{% comment %}\n"
                '<span class="badge bg-danger"></span>\n'
                "{% endcomment %}\n"
                "{% endverbatim %}\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/badge.html:2:" in out
    assert "n23/core/templates/core/badge.html:5:" in out
    assert out.count("badge-class: error:") == 2

    code, out = check(
        {
            "n23/core/templates/core/badge.html": (
                '<span class="badge text-bg-warning" title=\'class="badge bg-warning"\'></span>\n'
                "{# <!-- #}\n"
                '<span class="badge bg-danger"></span>\n'
                "-->\n"
            )
        }
    )
    assert code == 1
    assert 'class uses "bg-danger" on a badge; write "text-bg-danger".' in out
    assert "bg-warning" not in out
    assert out.count("badge-class: error:") == 1


def test_small_class_rejects_the_small_token(tmp_path, monkeypatch, capsys):
    """A small class token fails. Neighbouring tokens and other shells do not."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    def check(files: dict[str, str]) -> tuple[int, str]:
        for path in tmp_path.rglob("*.html"):
            path.unlink()
        for rel, text in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        code = runner.main(["small-class"])
        return code, capsys.readouterr().out

    clean = (
        '<a class="fs-7 text-secondary">N23</a>\n'
        '<small class="form-text text-secondary">Help</small>\n'
        '<span class="btn-sm form-control-sm small-text x-small smaller"></span>\n'
        "<p>\n"
        "    <code>small</code>\n"
        '    <code>class="small"</code>\n'
        "</p>\n"
        '<span class="small{{ extra }}"></span>\n'
    )
    code, out = check({"n23/core/templates/core/small.html": clean})
    assert code == 0, out
    assert "small-class: ok" in out

    code, out = check(
        {
            "n23/core/templates/core/small.html": (
                '<p>keep</p>\n<a class="small text-secondary">N23</a>\n'
            )
        }
    )
    assert code == 1
    assert (
        "small-class: error: n23/core/templates/core/small.html:2: "
        'class uses "small"; write "fs-7". Compact text is fs-7.'
    ) in out

    code, out = check(
        {
            "gyrinx/templates/cotton/small.html": '<span class="small"></span>\n',
            "gyrinx/templates/platform/includes/small.html": (
                "<span class='small'></span>\n"
            ),
            "gyrinx/pages/templates/pages/small.html": (
                '<span class="fw-medium small"></span>\n'
            ),
            "n26/core/templates/n26/small.html": '<span class="small"></span>\n',
            "gyrinx/pages/templates/flatpages/small.html": (
                '<span class="small"></span>\n'
            ),
            "gyrinx/templates/500.html": '<div class="small">CDN</div>\n',
            "gyrinx/templates/platform/layouts/base.html": (
                '<span class="small"></span>\n'
            ),
            "gyrinx/templates/admin/small.html": '<span class="small"></span>\n',
            "docs/note.html": '<span class="small"></span>\n',
        }
    )
    assert code == 1
    assert (
        "small-class: error: gyrinx/templates/cotton/small.html:1: "
        'class uses "small"; write "fs-7".'
    ) in out
    assert (
        "small-class: error: gyrinx/templates/platform/includes/small.html:1: "
        'class uses "small"; write "fs-7".'
    ) in out
    assert (
        "small-class: error: gyrinx/pages/templates/pages/small.html:1: "
        'class uses "small"; write "fs-7".'
    ) in out
    assert "n26/core/templates/n26/small.html" not in out
    assert "flatpages/small.html" not in out
    assert "gyrinx/templates/500.html" not in out
    assert "platform/layouts/base.html" not in out
    assert "admin/small.html" not in out
    assert "docs/note.html" not in out
    assert out.count("small-class: error:") == 3

    code, out = check(
        {
            "gyrinx/templates/cotton/small.html": (
                '<{% if link %}a href="{{ link }}"{% else %}span{% endif %}'
                ' class="small">x</span>\n'
            )
        }
    )
    assert code == 1
    assert 'class uses "small"; write "fs-7".' in out
    assert out.count("small-class: error:") == 1

    code, out = check(
        {
            "gyrinx/templates/cotton/small.html": (
                '<{% if link %}a href="{{ link }}"{% else %}span{% endif %}'
                ' class="fs-7">x</span>\n'
            )
        }
    )
    assert code == 0, out

    code, out = check(
        {
            "n23/core/templates/core/small.html": (
                '<span class="{% if compact %}fs-7{% else %}small{% endif %}"></span>\n'
                '<span class="{% if x %}small{% endif %}"></span>\n'
                "<span\n"
                '    class="text-muted small"\n'
                "></span>\n"
                "<div class=\"{{ 'small' }}\"></div>\n"
                "<span class=\"{% if el == 'small' %}on{% endif %}\"></span>\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/small.html:1:" in out
    assert "n23/core/templates/core/small.html:2:" in out
    assert "n23/core/templates/core/small.html:4:" in out
    assert 'class uses "small"; write "fs-7".' in out
    assert out.count("small-class: error:") == 4

    hidden = (
        '{# class="small" #}\n'
        "{% comment %}\n"
        '<span class="small"></span>\n'
        "{% endcomment %}\n"
        '<!-- <span class="small"></span> -->\n'
        '{% comment "retired" %}\n'
        '<span class="small"></span>\n'
        "{% endcomment %}\n"
        '<span class="fs-7"></span>\n'
        '<div class="btn {% if el == "small" %}on{% endif %}"></div>\n'
        '<code>class="small"</code>\n'
    )
    code, out = check({"n23/core/templates/core/small.html": hidden})
    assert code == 0, out

    code, out = check(
        {
            "n23/core/templates/core/small.html": (
                "{# {% comment %} #}\n"
                '<span class="small"></span>\n'
                "{% verbatim %}\n"
                "{% comment %}\n"
                '<span class="small"></span>\n'
                "{% endcomment %}\n"
                "{% endverbatim %}\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/small.html:2:" in out
    assert "n23/core/templates/core/small.html:5:" in out
    assert out.count("small-class: error:") == 2

    code, out = check(
        {
            "n23/core/templates/core/small.html": (
                '<span class="fs-7" title=\'class="small"\'></span>\n'
                "{# <!-- #}\n"
                '<span class="small"></span>\n'
                "-->\n"
            ),
            "n23/core/templates/core/debug/design_system.html": (
                '<span class="small" data-measure-target>Fox</span>\n'
            ),
            "n23/core/templates/core/other/design_system.html": (
                '<span class="small"></span>\n'
            ),
        }
    )
    assert code == 1
    assert 'class uses "small"; write "fs-7".' in out
    assert "debug/design_system.html" not in out
    assert "other/design_system.html" in out
    assert out.count("small-class: error:") == 2

    code, out = check(
        {
            "n23/core/templates/core/change_username.html": (
                '{% extends "account/base_manage.html" %}\n'
                '<span class="small">Name</span>\n'
            ),
            "n23/core/templates/admin/maintenance/n23/backfill_pins.html": (
                "{% extends 'admin/base_site.html' %}\n<p class=\"small\">Pins</p>\n"
            ),
            "n23/core/templates/core/page.html": (
                '{# {% extends "admin/base_site.html" %} #}\n'
                "{% comment %}\n"
                '{% extends "account/base_manage.html" %}\n'
                "{% endcomment %}\n"
                '<span class="small">Shown</span>\n'
            ),
        }
    )
    assert code == 1
    assert "change_username.html" not in out
    assert "backfill_pins.html" not in out
    assert "n23/core/templates/core/page.html:5:" in out
    assert out.count("small-class: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/verbatim.html": (
                '{% extends "core/layouts/base.html" %}\n'
                "{% verbatim %}\n"
                '{% extends "admin/base_site.html" %}\n'
                "{% endverbatim %}\n"
                '<span class="small">Shown</span>\n'
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/verbatim.html:5:" in out
    assert out.count("small-class: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/small.html": (
                "<span class=\"{{ small|yesno:'fs-7,fw-bold' }}\"></span>\n"
                '<span class="{{ small }}"></span>\n'
                "<span class=\"{{ small|default:'small' }}\"></span>\n"
                "<span class=\"{{ 'small' }}\"></span>\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/small.html:1:" not in out
    assert "n23/core/templates/core/small.html:2:" not in out
    assert "n23/core/templates/core/small.html:3:" in out
    assert "n23/core/templates/core/small.html:4:" in out
    assert out.count("small-class: error:") == 2


def test_muted_class_rejects_bootstrap_text_muted(tmp_path, monkeypatch, capsys):
    """A text-muted class token fails. Tailwind shells and neighbouring tokens do not."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    def check(files: dict[str, str]) -> tuple[int, str]:
        for path in tmp_path.rglob("*.html"):
            path.unlink()
        for rel, text in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        code = runner.main(["muted-class"])
        return code, capsys.readouterr().out

    clean = (
        '<p class="text-secondary fs-7">Uses these packs.</p>\n'
        '<span class="text-muted{{ extra }} not-text-muted text-muted-extra"></span>\n'
        "<p>\n"
        "    <code>text-muted</code>\n"
        '    <code>class="text-muted"</code>\n'
        "</p>\n"
        '<del class="text-secondary">text-muted</del>\n'
    )
    code, out = check({"n23/core/templates/core/muted.html": clean})
    assert code == 0, out
    assert "muted-class: ok" in out

    code, out = check(
        {
            "n23/core/templates/core/list/invitation_pack_setup.html": (
                '<p>keep</p>\n<p class="text-muted fs-7">Uses these packs.</p>\n'
            )
        }
    )
    assert code == 1
    assert (
        "muted-class: error: "
        "n23/core/templates/core/list/invitation_pack_setup.html:2: "
        'class uses "text-muted"; write "text-secondary". '
        "De-emphasised text is text-secondary."
    ) in out

    code, out = check(
        {
            "gyrinx/templates/cotton/muted.html": '<span class="text-muted"></span>\n',
            "gyrinx/templates/platform/includes/muted.html": (
                "<span class='text-muted'></span>\n"
            ),
            "gyrinx/pages/templates/pages/muted.html": (
                '<span class="fs-7 text-muted"></span>\n'
            ),
            "n26/core/templates/n26/muted.html": (
                '<p class="text-sm text-muted"></p>\n'
            ),
            "gyrinx/pages/templates/flatpages/default.html": (
                '<span class="!text-muted"></span>\n'
            ),
            "gyrinx/templates/500.html": '<div class="text-muted">CDN</div>\n',
            "gyrinx/templates/platform/layouts/base.html": (
                '<p class="text-sm text-muted"></p>\n'
            ),
            "gyrinx/templates/platform/user_profile.html": (
                '<p class="text-sm text-muted"></p>\n'
            ),
            "gyrinx/templates/allauth/elements/p.html": (
                '<p class="text-muted"></p>\n'
            ),
            "gyrinx/templates/allauth/elements/field.html": (
                '<div class="text-sm text-muted"></div>\n'
            ),
            "gyrinx/templates/errors/error.html": '<p class="text-muted"></p>\n',
            "gyrinx/templates/404.html": '<p class="text-muted"></p>\n',
            "gyrinx/templates/account/base_manage.html": (
                '<p class="text-sm text-muted"></p>\n'
            ),
            "gyrinx/templates/admin/muted.html": '<p class="text-muted"></p>\n',
            "docs/note.html": '<span class="text-muted"></span>\n',
        }
    )
    assert code == 1
    assert (
        "muted-class: error: gyrinx/templates/cotton/muted.html:1: "
        'class uses "text-muted"; write "text-secondary".'
    ) in out
    assert (
        "muted-class: error: gyrinx/templates/platform/includes/muted.html:1: "
        'class uses "text-muted"; write "text-secondary".'
    ) in out
    assert (
        "muted-class: error: gyrinx/pages/templates/pages/muted.html:1: "
        'class uses "text-muted"; write "text-secondary".'
    ) in out
    assert "n26/" not in out
    assert "flatpages/default.html" not in out
    assert "gyrinx/templates/500.html" not in out
    assert "platform/layouts/base.html" not in out
    assert "user_profile.html" not in out
    assert "allauth/" not in out
    assert "errors/error.html" not in out
    assert "gyrinx/templates/404.html" not in out
    assert "account/base_manage.html" not in out
    assert "admin/muted.html" not in out
    assert "docs/note.html" not in out
    assert out.count("muted-class: error:") == 3

    code, out = check(
        {
            "gyrinx/templates/cotton/muted.html": (
                '<{% if link %}a href="{{ link }}"{% else %}span{% endif %}'
                ' class="text-muted">x</span>\n'
            )
        }
    )
    assert code == 1
    assert 'class uses "text-muted"; write "text-secondary".' in out
    assert out.count("muted-class: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/muted.html": (
                '<span class="{% if quiet %}text-secondary{% else %}text-muted{% endif %}"></span>\n'
                '<span class="{% if x %}text-muted{% endif %}"></span>\n'
                "<span\n"
                '    class="fs-7 text-muted"\n'
                "></span>\n"
                "<div class=\"{{ 'text-muted' }}\"></div>\n"
                "<span class=\"{% if tone == 'text-muted' %}on{% endif %}\"></span>\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/muted.html:1:" in out
    assert "n23/core/templates/core/muted.html:2:" in out
    assert "n23/core/templates/core/muted.html:4:" in out
    assert 'class uses "text-muted"; write "text-secondary".' in out
    assert out.count("muted-class: error:") == 4

    hidden = (
        '{# class="text-muted" #}\n'
        "{% comment %}\n"
        '<span class="text-muted"></span>\n'
        "{% endcomment %}\n"
        '<!-- <span class="text-muted"></span> -->\n'
        '{% comment "retired" %}\n'
        '<span class="text-muted"></span>\n'
        "{% endcomment %}\n"
        '<span class="text-secondary"></span>\n'
        '<div class="btn {% if tone == "text-muted" %}on{% endif %}"></div>\n'
        '<code>class="text-muted"</code>\n'
        '<del class="text-secondary">text-muted</del>\n'
    )
    code, out = check({"n23/core/templates/core/muted.html": hidden})
    assert code == 0, out

    code, out = check(
        {
            "n23/core/templates/core/muted.html": (
                "{# {% comment %} #}\n"
                '<span class="text-muted"></span>\n'
                "{% verbatim %}\n"
                "{% comment %}\n"
                '<span class="text-muted"></span>\n'
                "{% endcomment %}\n"
                "{% endverbatim %}\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/muted.html:2:" in out
    assert "n23/core/templates/core/muted.html:5:" in out
    assert out.count("muted-class: error:") == 2

    code, out = check(
        {
            "n23/core/templates/core/muted.html": (
                '<span class="text-secondary" title=\'class="text-muted"\'></span>\n'
                "{# <!-- #}\n"
                '<span class="text-muted"></span>\n'
                "-->\n"
            ),
            "n23/core/templates/core/debug/design_system.html": (
                '<del class="text-secondary">text-muted</del>\n'
            ),
        }
    )
    assert code == 1
    assert 'class uses "text-muted"; write "text-secondary".' in out
    assert "debug/design_system.html" not in out
    assert out.count("muted-class: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/change_username.html": (
                '{% extends "account/base_manage.html" %}\n'
                '<p class="text-muted">Name</p>\n'
            ),
            "n23/core/templates/core/account_home.html": (
                '{% extends "account/base_manage.html" %}\n'
                '<div class="mt-1 text-sm text-muted">{{ label }}</div>\n'
            ),
            "n23/core/templates/admin/maintenance/n23/backfill_pins.html": (
                "{% extends 'admin/base_site.html' %}\n<p class=\"text-muted\">Pins</p>\n"
            ),
            "n23/core/templates/core/page.html": (
                '{# {% extends "admin/base_site.html" %} #}\n'
                "{% comment %}\n"
                '{% extends "account/base_manage.html" %}\n'
                "{% endcomment %}\n"
                '<span class="text-muted">Shown</span>\n'
            ),
        }
    )
    assert code == 1
    assert "change_username.html" not in out
    assert "account_home.html" not in out
    assert "backfill_pins.html" not in out
    assert "n23/core/templates/core/page.html:5:" in out
    assert out.count("muted-class: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/verbatim.html": (
                '{% extends "core/layouts/base.html" %}\n'
                "{% verbatim %}\n"
                '{% extends "admin/base_site.html" %}\n'
                "{% endverbatim %}\n"
                '<span class="text-muted">Shown</span>\n'
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/verbatim.html:5:" in out
    assert out.count("muted-class: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/muted.html": (
                "<span class=\"{{ text_muted|yesno:'text-secondary,fw-bold' }}\"></span>\n"
                '<span class="{{ text_muted }}"></span>\n'
                "<span class=\"{{ text_muted|default:'text-muted' }}\"></span>\n"
                "<span class=\"{{ 'text-muted' }}\"></span>\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/muted.html:1:" not in out
    assert "n23/core/templates/core/muted.html:2:" not in out
    assert "n23/core/templates/core/muted.html:3:" in out
    assert "n23/core/templates/core/muted.html:4:" in out
    assert out.count("muted-class: error:") == 2

    code, out = check(
        {
            "n23/core/templates/core/muted.html": (
                "<span class=\"{{ quiet|yesno:'text-secondary,text-muted' }}\"></span>\n"
                "<span class=\"{{ quiet|yesno:'text-secondary,fs-7,text-muted' }}\"></span>\n"
                "<span class=\"{{ quiet|yesno:'text-muted,text-secondary' }}\"></span>\n"
                "<span class=\"{{ quiet|yesno:'text-secondary,fs-7' }}\"></span>\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/muted.html:1:" in out
    assert "n23/core/templates/core/muted.html:2:" in out
    assert "n23/core/templates/core/muted.html:3:" in out
    assert "n23/core/templates/core/muted.html:4:" not in out
    assert out.count("muted-class: error:") == 3


def test_alert_icon_rejects_colour_alerts_without_layout_class(
    tmp_path, monkeypatch, capsys
):
    """A colour alert without alert-icon fails. CDN, banner, and other shells do not."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    def check(files: dict[str, str]) -> tuple[int, str]:
        for path in tmp_path.rglob("*.html"):
            path.unlink()
        for rel, text in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        code = runner.main(["alert-icon"])
        return code, capsys.readouterr().out

    clean = (
        '<div class="alert alert-danger alert-icon" role="alert">Error</div>\n'
        '<div class="alert alert-{{ variant }} alert-icon" role="alert">Dynamic</div>\n'
        '<div class="alert alert-dismissible fade show" role="alert">No colour</div>\n'
        '<div class="alert-icon" role="alert">Layout only</div>\n'
        "<p>\n"
        "    <code>alert-icon</code>\n"
        '    <code>class="alert alert-danger"</code>\n'
        "</p>\n"
    )
    code, out = check({"n23/core/templates/core/alert.html": clean})
    assert code == 0, out
    assert "alert-icon: ok" in out

    code, out = check(
        {
            "n23/core/templates/core/layouts/base.html": (
                '<div class="alert alert-success alert-dismissible fade show"'
                ' role="alert">Saved</div>\n'
            )
        }
    )
    assert code == 1
    assert (
        "alert-icon: error: "
        "n23/core/templates/core/layouts/base.html:1: "
        'class uses a colour "alert-*" without "alert-icon". '
        "Colour alerts use alert-icon."
    ) in out

    code, out = check(
        {
            "gyrinx/templates/cotton/alert.html": (
                '<div class="alert alert-warning" role="alert">Cotton</div>\n'
            ),
            "gyrinx/templates/platform/includes/alert.html": (
                "<div class='alert alert-info' role='alert'>Include</div>\n"
            ),
            "gyrinx/pages/templates/pages/alert.html": (
                '<div class="alert alert-secondary" role="alert">Page</div>\n'
            ),
            "n26/core/templates/n26/alert.html": (
                '<div class="alert alert-danger" role="alert">N26</div>\n'
            ),
            "gyrinx/pages/templates/flatpages/default.html": (
                '<div class="alert alert-danger" role="alert">Help</div>\n'
            ),
            "gyrinx/templates/500.html": (
                '<div class="alert alert-secondary mb-4" role="alert">CDN</div>\n'
            ),
            "gyrinx/templates/platform/includes/site_banner.html": (
                '<div class="alert alert-{{ banner.colour }} hstack" role="alert">'
                "Banner</div>\n"
            ),
            "gyrinx/templates/platform/layouts/base.html": (
                '<div class="alert alert-danger" role="alert">Platform</div>\n'
            ),
            "gyrinx/templates/404.html": (
                '<div class="alert alert-danger" role="alert">Missing</div>\n'
            ),
            "docs/note.html": '<div class="alert alert-danger" role="alert">Doc</div>\n',
        }
    )
    assert code == 1
    assert (
        "alert-icon: error: gyrinx/templates/cotton/alert.html:1: "
        'class uses a colour "alert-*" without "alert-icon".'
    ) in out
    assert (
        "alert-icon: error: gyrinx/templates/platform/includes/alert.html:1: "
        'class uses a colour "alert-*" without "alert-icon".'
    ) in out
    assert (
        "alert-icon: error: gyrinx/pages/templates/pages/alert.html:1: "
        'class uses a colour "alert-*" without "alert-icon".'
    ) in out
    assert "n26/" not in out
    assert "flatpages/default.html" not in out
    assert "gyrinx/templates/500.html" not in out
    assert "site_banner.html" not in out
    assert "platform/layouts/base.html" not in out
    assert "gyrinx/templates/404.html" not in out
    assert "docs/note.html" not in out
    assert out.count("alert-icon: error:") == 3

    code, out = check(
        {
            "n23/core/templates/core/alert.html": (
                '<div class="alert alert-{% if error %}danger{% else %}warning'
                '{% endif %}" role="alert">Branch</div>\n'
                '<div class="alert alert-{{ variant }}" role="alert">Dynamic</div>\n'
                "<div\n"
                '    class="alert alert-info"\n'
                '    role="alert"\n'
                "></div>\n"
                '<div class="{{ \'alert alert-warning\' }}" role="alert"></div>\n'
                "<div class=\"{% if tone == 'alert-danger' %}on{% endif %}\"></div>\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/alert.html:1:" in out
    assert "n23/core/templates/core/alert.html:2:" in out
    assert "n23/core/templates/core/alert.html:4:" in out
    assert "n23/core/templates/core/alert.html:7:" in out
    assert out.count("alert-icon: error:") == 4

    hidden = (
        '{# class="alert alert-danger" #}\n'
        "{% comment %}\n"
        '<div class="alert alert-warning"></div>\n'
        "{% endcomment %}\n"
        '<!-- <div class="alert alert-info"></div> -->\n'
        '{% comment "retired" %}\n'
        '<div class="alert alert-danger"></div>\n'
        "{% endcomment %}\n"
        '<div class="alert alert-danger alert-icon"></div>\n'
        '<div class="alert {% if tone == "alert-danger" %}on{% endif %}"></div>\n'
        '<code>class="alert alert-danger"</code>\n'
    )
    code, out = check({"n23/core/templates/core/alert.html": hidden})
    assert code == 0, out

    code, out = check(
        {
            "n23/core/templates/core/alert.html": (
                "{# {% comment %} #}\n"
                '<div class="alert alert-danger"></div>\n'
                "{% verbatim %}\n"
                "{% comment %}\n"
                '<div class="alert alert-warning"></div>\n'
                "{% endcomment %}\n"
                "{% endverbatim %}\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/alert.html:2:" in out
    assert "n23/core/templates/core/alert.html:5:" in out
    assert out.count("alert-icon: error:") == 2

    code, out = check(
        {
            "n23/core/templates/core/change_username.html": (
                '{% extends "account/base_manage.html" %}\n'
                '<div class="alert alert-danger" role="alert">Name</div>\n'
            ),
            "n23/core/templates/admin/maintenance/n23/backfill_pins.html": (
                "{% extends 'admin/base_site.html' %}\n"
                '<div class="alert alert-danger" role="alert">Pins</div>\n'
            ),
            "n23/core/templates/core/page.html": (
                '{# {% extends "admin/base_site.html" %} #}\n'
                "{% comment %}\n"
                '{% extends "account/base_manage.html" %}\n'
                "{% endcomment %}\n"
                '<div class="alert alert-danger" role="alert">Shown</div>\n'
            ),
        }
    )
    assert code == 1
    assert "change_username.html" not in out
    assert "backfill_pins.html" not in out
    assert "n23/core/templates/core/page.html:5:" in out
    assert out.count("alert-icon: error:") == 1

    code, out = check(
        {
            "n23/core/templates/core/alert.html": (
                "<div class=\"{{ alert_danger|yesno:'alert-icon,fw-bold' }}\"></div>\n"
                '<div class="{{ alert_danger }}"></div>\n'
                "<div class=\"{{ alert_danger|default:'alert alert-danger' }}\"></div>\n"
                "<div class=\"{{ 'alert alert-danger' }}\"></div>\n"
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/alert.html:1:" not in out
    assert "n23/core/templates/core/alert.html:2:" not in out
    assert "n23/core/templates/core/alert.html:3:" in out
    assert "n23/core/templates/core/alert.html:4:" in out
    assert out.count("alert-icon: error:") == 2


def test_inline_colour_rejects_hardcoded_style_colours(tmp_path, monkeypatch, capsys):
    """A hardcoded inline colour fails. Data colours and other shells do not."""
    runner = _load_runner()
    monkeypatch.setattr(runner, "repo_root", lambda: tmp_path)

    def check(files: dict[str, str]) -> tuple[int, str]:
        for path in tmp_path.rglob("*.html"):
            path.unlink()
        for rel, text in files.items():
            path = tmp_path / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        code = runner.main(["inline-colour"])
        return code, capsys.readouterr().out

    clean = (
        '<span style="background-color: {{ widget.color }}">Swatch</span>\n'
        '<div style="background: {{ hex }}"></div>\n'
        '<div style="width: 10px; height: 10px"></div>\n'
        '<div style="background-image: linear-gradient(#000, #fff)"></div>\n'
        '<div style="border-color: #000; font-size: 0.8rem"></div>\n'
        '<div style="color: inherit; background: transparent"></div>\n'
        '<div style="background-color: var(--bs-body-bg)"></div>\n'
        "<p>\n"
        '    <code>style="color: #666"</code>\n'
        "</p>\n"
    )
    code, out = check({"n23/core/templates/core/colour.html": clean})
    assert code == 0, out
    assert "inline-colour: ok" in out

    code, out = check(
        {
            "n23/core/templates/core/widgets/color_radio_option.html": (
                '<span style="font-size: 0.8rem; color: #666">W</span>\n'
            )
        }
    )
    assert code == 1
    assert (
        "inline-colour: error: "
        "n23/core/templates/core/widgets/color_radio_option.html:1: "
        'style uses hardcoded "color"; '
        "use a Bootstrap class or a template variable. "
        "Hardcoded colours are never used."
    ) in out

    code, out = check(
        {
            "gyrinx/templates/cotton/colour.html": (
                '<span style="color: #666"></span>\n'
            ),
            "gyrinx/templates/platform/includes/colour.html": (
                "<span style='background:#565257'></span>\n"
            ),
            "gyrinx/pages/templates/pages/colour.html": (
                '<span style="background-color: rgb(1, 2, 3)"></span>\n'
            ),
            "n26/core/templates/n26/colour.html": (
                '<span style="background: #565257"></span>\n'
            ),
            "gyrinx/pages/templates/flatpages/default.html": (
                '<span style="color: #666"></span>\n'
            ),
            "gyrinx/templates/500.html": '<div style="color: #666">CDN</div>\n',
            "gyrinx/templates/platform/layouts/base.html": (
                '<p style="color: #666"></p>\n'
            ),
            "docs/note.html": '<span style="color: #666"></span>\n',
        }
    )
    assert code == 1
    assert (
        "inline-colour: error: gyrinx/templates/cotton/colour.html:1: "
        'style uses hardcoded "color";'
    ) in out
    assert (
        "inline-colour: error: gyrinx/templates/platform/includes/colour.html:1: "
        'style uses hardcoded "background";'
    ) in out
    assert (
        "inline-colour: error: gyrinx/pages/templates/pages/colour.html:1: "
        'style uses hardcoded "background-color";'
    ) in out
    assert "n26/" not in out
    assert "flatpages/default.html" not in out
    assert "gyrinx/templates/500.html" not in out
    assert "platform/layouts/base.html" not in out
    assert "docs/note.html" not in out
    assert out.count("inline-colour: error:") == 3

    hidden = (
        '{# style="color: #666" #}\n'
        "{% comment %}\n"
        '<span style="color: #666"></span>\n'
        "{% endcomment %}\n"
        '<!-- <span style="background: #000"></span> -->\n'
        '<span class="text-dark">W</span>\n'
        "<span title='style=\"color: #666\"'></span>\n"
        '<code>style="color: #666"</code>\n'
    )
    code, out = check({"n23/core/templates/core/colour.html": hidden})
    assert code == 0, out

    code, out = check(
        {
            "n23/core/templates/core/colour.html": (
                "{% verbatim %}\n"
                '<span style="color: #666"></span>\n'
                "{% endverbatim %}\n"
                '<span style="{% if pale %}color: #666{% endif %}">W</span>\n'
            )
        }
    )
    assert code == 1
    assert "n23/core/templates/core/colour.html:2:" in out
    assert "n23/core/templates/core/colour.html:4:" in out
    assert out.count("inline-colour: error:") == 2

    code, out = check(
        {
            "n23/core/templates/core/change_username.html": (
                '{% extends "account/base_manage.html" %}\n'
                '<p style="color: #666">Name</p>\n'
            ),
            "n23/core/templates/admin/maintenance/n23/backfill_pins.html": (
                "{% extends 'admin/base_site.html' %}\n"
                '<p style="color: #666">Pins</p>\n'
            ),
            "n23/core/templates/core/debug/print_lab.html": (
                '<div style="background:#565257;"></div>\n'
            ),
            "n23/core/templates/core/debug/print_lab_sheet.html": (
                '<div style="color:#f4ece7;"></div>\n'
            ),
            "n23/core/templates/core/page.html": (
                '{# {% extends "admin/base_site.html" %} #}\n'
                '<span style="color: #666">Shown</span>\n'
            ),
        }
    )
    assert code == 1
    assert "change_username.html" not in out
    assert "backfill_pins.html" not in out
    assert "print_lab.html" not in out
    assert "print_lab_sheet.html" not in out
    assert "n23/core/templates/core/page.html:2:" in out
    assert out.count("inline-colour: error:") == 1
