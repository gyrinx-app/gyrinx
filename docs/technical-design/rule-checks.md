# Rule checks

A rule check is how a rule in agent guidance becomes a check that fails a
pull request. The guidance is the `AGENTS.md` files, `.agents/skills/`,
`.github/instructions/`, and `.github/copilot-instructions.md`. This
document is the target shape: one catalogue, the tool that already expresses
each kind of rule, and one small runner for what those tools cannot say.
Steps 1, 2, and 4 through 62 have landed; the inventory records what is wired now.

## Inventory

"Wiring" is where a failure is forced. "Config?" is whether a later pull
request can replace the script with a tool's own configuration. The runner
is still custom code; it is one program instead of a new script per rule.

| Check | Mechanism | Wiring | Config? |
| --- | --- | --- | --- |
| `scripts/check_formatter_versions.py` | `tomllib` on `uv.lock`, regex on `.pre-commit-config.yaml` | pre-commit `--config-only`; ci-checks; `gyrinx/tests/test_formatter_versions.py` | No. Two pins must agree. |
| `scripts/update_package_lock.sh --check` | npm 11.x (`package.json` `devEngines`) regenerates the lockfile with `--package-lock-only` and compares it | ci-checks "Check the npm lockfile satisfies overrides"; `gyrinx/tests/test_update_package_lock.py` | No. The committed lockfile must match. |
| `scripts/rule_checks.py` `raw-markup` | regex counts of Bootstrap classes and includes | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Ceiling baseline `scripts/rule_checks/baseline/raw-markup.json`. |
| `scripts/rule_checks.py` `cotton` | regex over `<c-*>` tags; reads `<c-vars>` for declared props; rejects a call-site `:prop` that is a filter, comparison, or negation; rejects `{% block name %}` inside an attribute; rejects a `{# #}`, `{% comment %}`, or `<!-- -->` inside `<c-vars>` that contains a quote, apostrophe, or angle bracket | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py`; behavior in `test_cotton_call_site_gates.py`, `test_cotton_callouts.py`, `test_cotton_form.py` | Landed. Call-site suppressions in `scripts/rule_checks/allow/cotton.json`. A `<c-vars>` default is Python, not a call site. A `<c-vars>` comment is not a call, so it is not suppressible. `{% blocktrans %}` and `{% blocktranslate %}` are not `{% block %}`. `test_dynamic_props_are_bare_variable_paths` still scans `gyrinx` and `n23` only; it stays until Pruner removes it. |
| `scripts/check_migrations.sh` | `makemigrations --check` | pre-commit `--pre-commit` (hides untracked migrations first) | No. Django command. |
| `scripts/check_migration_conflicts.sh` | migration graph against `origin/main`, one new leaf per app | pre-commit; ci-checks; `migration-watch.yml` | No. |
| `manage check_migration_overlap` | git diff of migration operations | `migration-watch.yml`; manual | No. |
| `scripts/rule_checks.py` `alpine` | regex scan, largest `{% if %}` branch, kit-component weights | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py`; behavior in `gyrinx/tests/test_check_n26_alpine.py` | Landed. Baseline `scripts/rule_checks/baseline/alpine.json`. |
| `scripts/check_n26_design.mjs` | rolldown AST of island source; ESLint React Hooks rules via `scripts/check_n26_react_hooks.mjs` | ci-checks `lint:n26-design` and `test:n26-design` | Reactor's script. Leave it. |
| `scripts/check_n26_endpoints.py` | Python `ast` of player routes; rolldown scan in `scripts/n26_endpoint_sites.mjs` | ci-checks "Check N26 workflow endpoints" (`node --test scripts/n26_endpoint_sites.test.mjs`); `gyrinx/tests/test_check_n26_endpoints.py`; baseline `n26/frontend/tooling/endpoint-baseline.json` | No. Contracts and the baseline stay custom. |
| `scripts/rule_checks.py` `microcopy` | regex plus `tokenize` on Python strings | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; Claude PostToolUse `scripts/rule_checks.sh microcopy --hook`; `gyrinx/tests/test_rule_checks.py`; diff base in `test_microcopy_diff_base.py` | Landed. Severity warn. CLI exits 0. `--hook` exits 2. The word list is data. |
| `scripts/rule_checks.py` `safe` | regex for the `\|safe` filter and `{% filter safe %}`, skipping template comments | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Known-set baseline `scripts/rule_checks/baseline/safe.json`. A removed call may leave a stale entry. |
| `scripts/check_core_suite_bounds.py` | integer bounds on a collected count | `test.yaml` after `pytest -m core --collect-only` | No. Suite budget. |
| `scripts/check_flatpages_browser.py` | Playwright against a running Help page | manual | No. Not a lint. |
| `scripts/check_security_mermaid.mjs` | mermaid parser on `docs/security` | pre-commit; `npm run fmt-check` inside ci-checks | No. Doc syntax. |
| `scripts/lint_templates.py` | regex for old Bootstrap classes | not wired | Do not hook it. It overlaps the raw-markup ratchet. |
| `n26/tests/sandbox/test_money_words.py` | discovers model fields and dataclass fields | pytest | No. Needs the Django app registry. |
| `scripts/rule_checks.py` `cotton-newline` | file bytes of `gyrinx/templates/cotton/`, and of N26 components that say "This renders inline", end without `\n` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Block components under `n26/core/templates/cotton/` may end with a newline. `n26/flair/staff.html` omits the newline and does not say the sentence, so it is not scanned. The pytest `test_component_files_have_no_trailing_newline` in `n23/core/tests/test_cotton_badge.py` stays until Pruner removes it. |
| `scripts/rule_checks.py` `cotton-comment` | N26 `n26/core/templates/cotton/**/*.html` opens with `{% comment %}...{% endcomment %}` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Leading whitespace and `{% load %}` may come first. Matches `introspect._COMMENT`: `{% comment "name" %}` and `{%- comment %}` are not the block. "This renders inline" stays on `cotton-newline`. |
| `scripts/rule_checks.py` `hash-comment` | a `{#` with no later `#}`, in `*.html` under `gyrinx/`, `n23/`, and `n26/`; and a `{#` whose next `#}` is on a later line, in `*.html` under `gyrinx/templates/cotton/` and `n26/core/templates/cotton/` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. djlint D058 covers a cross-line span in the templates it lints and skips a `{#` with no `#}`. Cotton directories are excluded from djlint. A `{#` inside `{% comment %}`, `{{ }}`, or `{% %}` is not a match. The pytest `test_no_multiline_hash_comments` in `n23/core/tests/test_cotton_call_site_gates.py` scans `gyrinx` and `n23` only. It stays until Pruner removes it. |
| `scripts/rule_checks.py` `gallery-demos` | AST of `Component(slug=...)` literals in `n26/designsystem/catalog.py` against numbered TSX demos for `react_only` entries or directory names under `templates/designsystem/demos/` for Cotton, `NN-name.html` filenames for `*.html` in that tree, and two files in one directory whose stems strip with `^(\d+)[-_]` to the same slug | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `demos/refinement/` is the refinement lab, not a catalog slug. Its filenames still match `NN-name.html`. A repeated stripped slug shares `id="demo-{slug}"`. |
| `scripts/rule_checks.py` `gallery-extends` | Django lexer scan of `{% extends %}` under `templates/designsystem/demos/` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `{# #}`, `{% comment %}`, `{% verbatim %}`, and `{{ }}` are not the tag. Pages outside `demos/` may extend. |
| `scripts/rule_checks.py` `gallery-meta` | leading `{# key: value #}` comments under `templates/designsystem/demos/`; any other leading `{# #}` fails, the key must be `title`, `note`, or `layout`, and `layout` must be `row`, `col`, or `full` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Blank lines stay in the run, as in `demos.py`. A `{# ... #}` line continues the scan, and one that is not `key: value` fails. The first other line ends it, so `{# djlint:off #}` in the body is not a key and a `layout` there is not metadata. Omitting `layout` is the row default. |
| `scripts/rule_checks.py` `gallery-template` | AST of non-empty `template` string literals on `Component` and `Part` in `n26/designsystem/catalog.py`, checked as files | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Roots match `designsystem.introspect`: `n26/core/templates/cotton/ui/`, `n26/core/templates/cotton/`, and installed `django-cotton-ui` `templates/cotton/ui/`. An empty path is not a file. |
| `scripts/rule_checks.py` `n26-apps` | AST of `AppConfig.name` and `label` in the three `n26/*/apps.py` files, and of `INSTALLED_APPS` in `gyrinx/settings.py` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Labels `n26`, `library`, and `designsystem`. `n26.core` before `django_cotton_ui`. |
| `scripts/rule_checks.py` `spec-within` | AST of `within=` on `Spec(...)` in `n26/library/specs.py` against `LEAF_KINDS` string values in `n26/library/views.py` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `create_slot` is the named exception. A custom view that forgets `carrier=` is outside the check. |
| `scripts/rule_checks.py` `setting-groups` | AST of module-level `@setting_group` classes under `n26/core/models/` against name imports in `n26/core/models/__init__.py` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Bare or called, a name or an attribute. `__all__` is not the import. A sibling name from the same module does not stand in for this class. |
| `scripts/rule_checks.py` `icon-class` | `class` attributes in `*.html` under `gyrinx/`, `n23/`, and `n26/`; rejects a `bi` token followed by `bi-`, and the exact tokens `bi-check-circle` and `bi-plus-circle` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Replacements are `bi-check-lg` and `bi-plus-lg`. A `bi bi-` whose name is one of those is one finding. `bi-check-circle-fill` and `bi-plus-circle-fill` are different names. Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->` are not the attribute. `{% verbatim %}` still fails. A token inside `{% %}` is not a class token. `scripts/lint_templates.py` matches the same classes and stays unwired. |
| `scripts/rule_checks.py` `badge-class` | `class` attributes in `*.html` under `gyrinx/`, `n23/`, and `n26/`; rejects a colour `bg-*` token beside `badge` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `text-bg-*` stays. `bg-opacity-*`, `bg-transparent`, `bg-body*`, and `bg-gradient` are not colour utilities. Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->` are not the attribute. `{% verbatim %}` still fails. A token inside `{% %}` is not a class token. `scripts/lint_templates.py` matches a narrower double-quoted set and stays unwired. |
| `scripts/rule_checks.py` `small-class` | `class` attributes in `*.html` under `n23/`, `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and `gyrinx/pages/templates/pages/`; rejects a `small` token | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `<small>`, `btn-sm`, `form-control-sm`, and `small-text` stay. `n26/` and the flatpage shell are Tailwind and are not scanned. An `{% extends %}` of `account/` or `admin/` is not scanned. `gyrinx/templates/500.html` is the CDN shell and is not scanned. `n23/core/templates/core/debug/design_system.html` keeps the comparison row. Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->` are not the attribute. `{% verbatim %}` still fails. A token inside `{% %}` is not a class token. `scripts/lint_templates.py` matches a double-quoted warning and stays unwired. |
| `scripts/rule_checks.py` `muted-class` | `class` attributes in `*.html` under `n23/`, `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and `gyrinx/pages/templates/pages/`; rejects a `text-muted` token | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. The replacement is `text-secondary`. N26 `text-muted` is the Tailwind `--color-muted` colour and is not scanned. The flatpage shell, account pages, allauth elements, `gyrinx/templates/platform/` outside `includes/`, `gyrinx/templates/errors/`, and `404.html` load that Tailwind sheet. An `{% extends %}` of `account/` or `admin/` is not scanned. `gyrinx/templates/500.html` is stock Bootstrap from a CDN and is not scanned. `text-muted-extra` and `not-text-muted` stay. The design-system page's struck-through word is prose. Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->` are not the attribute. `{% verbatim %}` still fails. A token inside `{% %}` is not a class token. `scripts/lint_templates.py` matches a double-quoted error and stays unwired. |
| `scripts/rule_checks.py` `inline-colour` | `style` attributes in `*.html` under `n23/`, `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and `gyrinx/pages/templates/pages/`; rejects a hardcoded `color`, `background`, or `background-color` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. A value that contains `{{` is a data colour and stays. `inherit`, `transparent`, `currentColor`, `none`, and `var(--token)` stay. N26 is Tailwind and is not scanned. An `{% extends %}` of `account/` or `admin/` is not scanned. `gyrinx/templates/500.html` is the CDN shell and is not scanned. The print-lab debug pages keep the classic sheet paper and ink. `background-image`, `border-color`, `font-size`, `margin`, and `padding` are other properties. Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->` are not the attribute. `{% verbatim %}` still fails. `scripts/lint_templates.py` matches a broader inline-style warning and stays unwired. |
| `scripts/rule_checks.py` `pack-archive` | AST of `with_packs(...)` in `n23/**/*.py`; a subscriber packs argument without `include_archived_items=True` fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. A subscriber argument is a `.packs` expression, a name bound from one in that function, or an unrebound `packs` parameter. Owner paths pass `[pack]`, including a local rebound to `[pack]`. The `with_packs` wrappers forward the flag. Test modules are ignored. A packs queryset stored on another attribute is outside the check. |
| `scripts/rule_checks.py` `n26-n23-routes` | quoted `core:` and `content:` URL names in `n26/**/*.py` and `n26/**/*.html`; a name outside the account and site allowlist fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Allowed names are `core:account_home`, `core:dice`, `core:dismiss-banner`, `core:impersonate-start`, `core:impersonate-stop`, `core:index`, `core:notifications`, `core:tinymce-upload`, and `core:track-banner-click`. Test modules, migrations, `n26/frontend`, and static vendor files are ignored. `lint-imports` does not see URL names. |
| `scripts/rule_checks.py` `n26-n23-tags` | `{% load %}` of `custom_tags` or `color_tags` in `n26/**/*.html` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Those names are the N23 tag libraries. `custom_tags` re-exports the platform tags, so a copied N23 load still renders. Platform libraries such as `platform_tags` and `badge_tags` stay allowed. Test modules, migrations, `n26/frontend`, and static vendor files are ignored. `lint-imports` does not see template loads. |
| `scripts/rule_checks.py` `n26-root-fixtures` | AST of `conftest.py` files outside `n26/`; an `n26` import or `pytest_plugins` entry fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. N26 conftest files may import `n26.tests.fixtures`. The root conftest already defines same-named fixtures such as `make_statline`, and a nearer file wins silently. `lint-imports` does not see the repository-root `conftest.py`. `.venv`, `node_modules`, and other vendor trees are skipped. |
| `scripts/rule_checks.py` `n26-n23-fixtures` | AST of N26 test modules and fixtures; a request for a root-conftest fixture that N26 does not redefine fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Pytest injects a fixture by parameter name, so a copied N23 test still runs. `lint-imports` does not see that request. `make_statline` stays allowed because N26 defines it too. Platform identity fixtures `user`, `make_user`, `site`, and `cc_user` stay allowed. A helper parameter, a `parametrize` argument, and `request.getfixturevalue` are outside the check. `.venv`, `node_modules`, and `n26/frontend` are skipped. |
| `scripts/rule_checks.py` `no-testcase` | AST of test modules under `gyrinx/`, `n23/`, and `n26/`; a collected Django `TestCase` subclass fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. N26 narrative heading classes stay allowed. A class nested in a function is not collected. The helper in `gyrinx/tests/test_pytest_database.py` uses that shape. A base imported from a helper module is outside the check. `.venv`, `node_modules`, and migrations are skipped. |
| `scripts/rule_checks.py` `generated-css` | `git ls-files` of `n23/core/static/core/css/`; a tracked `*.css` or `*.css.map` fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. A local `npm run css` writes those files on disk; the check reads the git index. Self-test copies are not a git checkout, so that scan reads files on disk. |
| `scripts/rule_checks.py` `no-render-html` | AST of the N26 display modules that assemble player-facing dataclasses; `format_html`, `mark_safe`, `django.utils.html`, `django.utils.safestring`, and a string that contains an HTML tag fail | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Views and template tags still build HTML. A stored lore or notes field may hold untrusted HTML; the check reads the Python source. `"<4"` and `"rank < 3"` stay allowed. Concatenating `"<"` with a tag name is outside the check. |
| `scripts/rule_checks.py` `n26-staff-views` | AST of `path()` routes in `n26/urls.py` and `n26/designsystem/urls.py`; an `authoring/`, `preview/`, or gallery view without `@staff_member_required` fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `authoring_views.recipes` is the named exception: it permanently redirects to the staff-gated cookbook page. `authoring/pages/` is an include of the Pages editor and is not scanned. Helper functions that take `request` but are not wired in `urls.py` stay outside the check. An aliased `staff_member_required` import stays allowed. |
| `scripts/rule_checks.py` `no-archived-default-manager` | AST of manager `get_queryset` methods under `n26/core/models/` and `n26/library/models/`; a default queryset that filters `archived` or `staged`, or that calls `unarchived()`, `live()`, `selectable()`, or a pack narrower, fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Discovery surfaces still call `selectable()` or filter `archived=False` themselves. A narrowing helper on the manager stays allowed. Admin `get_queryset` methods live outside the models packages and are not scanned. A filter stored on another name is outside the check. |
| `scripts/rule_checks.py` `debug-views-404` | AST of `path()` routes in `gyrinx/urls.py`; a `_debug/` view whose body does not raise `Http404` when `DEBUG` is false fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `/_debug/login/` creates a staff user and starts that session. N23 `_debug/` routes under `n23/core/urls/` are staff production support tools and are not scanned. A `DEBUG` test inside a helper the view calls is outside the check. An aliased view import stays allowed. |
| `scripts/rule_checks.py` `pages-admin-gate` | AST of `path()` routes in `gyrinx/pages/editor_urls.py` and `gyrinx/pages/drafts/api.py`, and of the `/admin/doc/` mount in `gyrinx/urls.py`; a Pages editor, draft-API, or admindocs route that is not wrapped in `admin_gated_patterns` fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `n26-staff-views` skips the `authoring/pages/` include. An `include()` of the already-gated draft API stays outside the wrap, because `admin_gated_patterns` wraps `URLPattern` callbacks. The admindocs mount wraps the included patterns, because that helper does not walk nested includes. `path("admin/", admin.site.urls)` is the admin site itself and is not scanned. An aliased `admin_gated_patterns` import stays allowed. |
| `scripts/rule_checks.py` `tinymce-upload-gate` | AST of the `tinymce/upload/` route in `n23/core/urls/misc.py` and of `tinymce_upload`; a view without `@login_required` or `@require_POST`, or with `@csrf_exempt`, fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. CSRF stays on Django middleware. `@csrf_protect` is the current decorator and is not required. An aliased decorator import stays allowed. Pages editor uploads use the editor gate and are not scanned. |
| `scripts/rule_checks.py` `n23-handler-atomic` | AST of module-level `handle_*` functions under `n23/core/handlers`; a function that takes a positional argument or `*args`, or that lacks `@transaction.atomic`, fails | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. Helper functions in that package stay outside the check. `@traced` stays guidance. `transaction.atomic` used only as a context manager inside the function is outside the check. An aliased `atomic` import stays allowed. Test modules are ignored. |
| `scripts/rule_checks.py` `alert-icon` | `class` attributes in `*.html` under `n23/`, `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`, and `gyrinx/pages/templates/pages/`; rejects a colour `alert-*` that omits `alert-icon` | pre-commit `rule-checks` via `scripts/rule_checks.sh`; ci-checks; `gyrinx/tests/test_rule_checks.py` | Landed. `.alert-icon` is the screen-sheet flex layout. N26 `c-ui.alert` is not scanned. An `{% extends %}` of `account/` or `admin/` is not scanned. `gyrinx/templates/500.html` is the CDN shell and is not scanned. `site_banner.html` keeps its `hstack` row. `alert-dismissible` is not a colour. `callout.html` writes the token unless `icon="none"`. Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->` are not the attribute. `{% verbatim %}` still fails. A token inside `{% %}` is not a class token. `scripts/lint_templates.py` matches a double-quoted warning and stays unwired. |
| `performance_view_queries.json` | exact query-count snapshot | pytest `n23/core/tests/test_performance_view_queries.py` | No. Needs a request. |
| N26 query-growth tests | count stays flat as the gang grows | pytest under `n26/tests/` | No. |
| `n26.E001`–`n26.E004` | app registry: assignable columns and condition relations | registered in `AppConfig.ready()`; `manage check` and `runserver` execute them | No. Django checks in `n26/core/checks.py`. |
| `gyrinx.E001`, `gyrinx.E002` | `django_cotton` installed and on template builtins | same; `n23/core/checks.py` also names Cloud Build `manage check` | No. |
| `gyrinx.tasks.E001`, `gyrinx.tasks.E002` | `@task` functions against `TaskRoute` | same; `gyrinx/tasks/checks.py` | No. |
| `scripts/check_n26_modelform.py` | Python `ast` for `ModelForm` and the three factories | open PR #3430: pre-commit plus `gyrinx/tests/test_check_n26_modelform.py` | Yes. #3430 is switching to Ruff `TID251` in `n26/core/ruff.toml` on that branch now. |
| `bandit --baseline` | Bandit's own checker | pre-commit; ci-checks | Already config. |
| `lint-imports` | import-linter forbidden contracts | pre-commit; ci-checks | Yes. `[tool.importlinter]` in `pyproject.toml`. |
| `npm run lint:ast` | ast-grep rules in `scripts/rule_checks/ast-grep/` | pre-commit; ci-checks | Yes. Rule YAML. |

Ruff (`E4`, `E7`, `E9`, `F`, `I`, `UP`, `B`, `DJ`), djlint, prettier, and the
stock pre-commit hooks are already configuration. Stylelint is an npm script
and is not a ci-checks step. `ty` runs in pre-commit
(`.venv/bin/ty check --python .venv`) and in `ci-checks` (`uv run ty check`)
for the paths in `[tool.ty.src]`. Enrolment stays in that table; this design does
not add ty rules.

`AppConfig.ready()` imports the check modules, which registers them. Pytest
does not run the check framework. `n26/core/test_assignable_wiring.py` calls
`every_assignable_has_a_column`. `gyrinx/tasks/tests/test_checks.py` calls
`check_tasks_registered`. `test_cotton_is_wired_up` repeats the cotton
install assertions and does not call `cotton_is_wired_up`.
`every_condition_is_folded` (`n26.E003`, `n26.E004`) has no pytest caller.

### What is shared

`scripts/rule_checks.sh` finds the root, sources `scripts/lib/worktree.sh`,
and execs that interpreter. PR 3430's branch currently adds another copy,
`check_n26_modelform.sh`. That pull is replacing the scanner with Ruff, so
the wrapper does not stay. The runner in `scripts/rule_checks.py` is the
shared program for the rules it owns. Other Python checks still walk files,
print, and exit on their own. Baselines do not share a shape:
`scripts/rule_checks/baseline/raw-markup.json` (global counts),
`scripts/rule_checks/baseline/alpine.json` (per-template ceilings and kit
weights), `n26/frontend/tooling/design-baseline.json` (per-rule counts, and
ci-checks diffs it against the pull-request base),
`bandit/bandit-baseline.json`,
`scripts/rule_checks/baseline/safe.json` (known-set of `|safe` calls; a
stale entry does not fail). Cotton suppressions are
`scripts/rule_checks/allow/cotton.json`. Alpine's uncharged kit caps
(`UNCHARGED_TAGS`, `UNCHARGED_PATHS`) stay constants in
`scripts/rule_checks/rules/alpine.py`. Raw-markup path exclusions are
`scripts/rule_checks/allow/raw-markup.json`. Safe scratch-template
exclusions are `scripts/rule_checks/allow/safe.json`. Django checks share
`django.core.checks.Error` and an id.

## Pattern classes

### Forbidden imports and seams

Stated in `n26/AGENTS.md` and `n26/frontend/AGENTS.md`. The nine Python
boundaries below are `lint-imports` contracts in `pyproject.toml`. Island
imports stay with Reactor.

- `n26` does not import `n23`. A direct-import search of `n26/` is empty.
- `gyrinx` and `n23` do not import `n26`. Platform code refers to N26
  through app labels, settings, and URL includes. `include("n26.urls")`
  and `apps.get_model("n26", ...)` stay allowed. Tests under
  `gyrinx/tests/` may import N26; that directory is not a `gyrinx`
  submodule in the import graph. A dynamic `import_module` call is
  outside the check.
- `n26` imports `gyrinx` only from the seam modules in that table. Tests may
  import the platform. Indirect use through a seam module is the point of
  the seam.
- `n26/core/models/` does not import `n26.library` at runtime (string labels
  instead). `settings.py` imports `DefaultAssignmentSet` under
  `TYPE_CHECKING`; that module edge is ignored. `lint-imports` cannot see
  whether that import is annotation-only.
  `no-models-runtime-library-import` rejects a runtime `n26.library`
  import in the models package. The rest of `n26.core` does import
  `n26.library`. The contract is the models package, not all of core.
- `n26.core` does not import `n26.designsystem`. Current core hits are
  strings and CSS paths, not imports.
- `n23.core.admin.maintenance` does not import `gyrinx.maintenance.admin`.
  That module patches `admin.site` on import and must run after
  `gyrinx.analytics.admin`. `n23.core` is autodiscovered first.
  `n26.maintenance` is already blocked: the `gyrinx` seam contract has
  no `ignore_imports` edge for `gyrinx.maintenance.admin`. A dynamic
  `import_module` call is outside the check.
- `n23.core.handlers` does not import `n23.core.views`. Views own HTTP
  and call handlers with domain objects. Indirect chains through models
  or tasks stay allowed. A dynamic `import_module` call is outside the
  check.
- `n23.core.models` and `n23.content.models` do not import
  `n23.core.views` or `n23.content.views`. Views own HTTP. Models stay
  usable without a request. Indirect chains through tasks stay allowed.
  A dynamic `import_module` call is outside the check.
- `n26.core.operations` and `n26.core.models` do not import
  `n26.core.views`. Views own HTTP and call operations with domain
  objects. Indirect chains through other `n26.core` modules that already
  import views stay allowed. A dynamic `import_module` call is outside
  the check.
- Browser code does not import `n26/frontend/tooling`. An island does not
  import another island. Reactor owns adoption.

### Banned Python constructs

- A `ModelForm` (including `modelform_factory`, `modelformset_factory`,
  `inlineformset_factory`) under `n26/core`. #3430 is switching this from
  an `ast` scan to Ruff `TID251` on that branch now. `n26/library` admin
  forms stay `ModelForm`s.
- `full_clean()` inside `save()`. `no-full-clean-in-save`. A helper that
  `save()` calls is outside the pattern. Stated in
  `.github/copilot-instructions.md`.
- A collected Django `TestCase` subclass in a test module under
  `gyrinx/`, `n23/`, or `n26/`. `no-testcase`. N26 narrative heading
  classes stay allowed. A class nested in a function is not collected.
  Stated in `n23/core/AGENTS.md` and `.github/copilot-instructions.md`.
- `Assignment.objects.update()` and `bulk_update()`, including a filter
  chain. `no-assignment-queryset-update`. A queryset stored on another
  name is outside the pattern. The rule ignores test modules, and
  `n26/library/merging.py`, where an update changes an assignable column
  or weapon profile and leaves hosts and roots alone. Other models do
  use `bulk_update`.
- `Assignment`, `LedgerEntry`, and `LedgerEvent` queryset creates.
  `no-ledger-create-outside-operation`. A queryset stored on another
  name is outside the pattern. The rule ignores test modules,
  `n26/core/operations.py`, `n26/library/merging.py`,
  `n26/core/campaign_packs.py`, `n26/core/counter_activation.py`, and
  `scripts/rehearse_counter_activation.py`.
- `Assignment` queryset `delete`, and `LedgerEntry` or `LedgerEvent`
  queryset `update`, `bulk_update`, and `delete`.
  `no-ledger-queryset-mutate-outside-operation`. A queryset stored on
  another name is outside the pattern. The rule ignores test modules,
  migrations, and the named conversion and maintenance writers.
- `redirect()` or `HttpResponseRedirect()` whose destination is a raw
  `request` or `self.request` lookup on `GET`, `POST`, or `META`,
  including `or` / `and` around that lookup and a `to=` or
  `redirect_to=` keyword. `no-unsafe-redirect`. Pass the value through
  `safe_redirect` or `get_return_url`. A URL stored on another name is
  outside the pattern. An f-string that interpolates a lookup into a
  trusted path stays allowed.
- `csrf_exempt` as a name or attribute. `no-csrf-exempt`. Browser
  writes keep Django's CSRF token. The rule ignores test modules,
  `gyrinx/views_csrf.py`, `gyrinx/tasks/views.py`, and
  `gyrinx/api/views.py`.
- Module-level imports of `n26.core` under `n26/library`, except
  `n26.core.models`, `n26.core.constraints`, `n26.core.fields`, and
  `n26.core.status`. `no-library-module-select-browse`. `browse` reads
  library models at import time, and `select` reads `WeaponProfile`
  when a lookup runs. Other core modules pull player-data code into
  the content package at import time. `Status` stays allowed because
  library models store it on content rows. Importing those modules
  inside a function is allowed. The rule ignores test modules. A
  dynamic `import_module` call is outside the pattern. The widened
  check is stated in `n26/library/AGENTS.md`. `n26/AGENTS.md` still
  states the original select and browse rule.
- Module-level imports of `gyrinx` in `n26/core/views/changelog.py`.
  `no-changelog-module-site-models`. The queryset helpers import
  `ChangelogEntry` and `ChangelogEntryTag` inside functions.
  `lint-imports` allows that `gyrinx.site.models` edge and cannot see
  whether the import is deferred. Importing those models inside a
  function is allowed. A dynamic `import_module` call is outside the
  pattern. Stated in `n26/AGENTS.md` and `n26/core/AGENTS.md`.
- Importing `notify`, `notify_many`, `notify_list_owner`,
  `notify_campaign_arbitrator`, or `notify_list_changed` from
  `gyrinx.site.models` in N26 non-test code outside
  `n26/notifications.py`. `no-n26-notify-import`. That seam
  is the only N26 writer. `lint-imports` already rejects those
  imports in ordinary N26 modules. The changelog view's
  `gyrinx.site.models` ignore edge still lets that file import
  them. Match the import, not the identifier `notify`: hire
  and owned views use `notify=` as a boolean, and creation binds a
  local flash helper to that name. A star import of that module
  fails. The rule ignores test modules. A dynamic `import_module`
  call is outside the pattern. Stated in `n26/AGENTS.md`. The
  import check is named in `n26/core/AGENTS.md`.
- Module-level imports of `gyrinx.querysets` under `n26/core/views`.
  `no-search-module-querysets`. Gang and campaign search views import
  `search_queryset` inside functions. `lint-imports` allows those
  `gyrinx.querysets` edges and cannot see whether the import is
  deferred. Importing that helper inside a function is allowed. The
  rule ignores test modules. A dynamic `import_module` call is outside
  the pattern. The search helper is named in `n26/AGENTS.md`. The
  deferred-import check is named in `n26/core/AGENTS.md`.
- Assigning `ModelObjects` or another `typed_manager` contract as a
  manager. `no-modelobjects-manager-assignment`. Django ignores a
  bare annotation, so the real manager stays in place. An assignment
  replaces that manager at runtime. A bare annotation stays allowed.
  An alias of the contract class is outside the pattern. Stated in
  `gyrinx/typed_manager.py`, `n26/core/models/AGENTS.md`, and
  `n26/library/models/AGENTS.md`.
- HTML construction in the N26 display modules that assemble
  player-facing dataclasses. `no-render-html`. `format_html`,
  `mark_safe`, `django.utils.html`, `django.utils.safestring`, and a
  string that contains an HTML tag fail. Views and template tags still
  build HTML. A stored lore or notes field may hold untrusted HTML;
  the check reads the Python source. `"<4"` and `"rank < 3"` stay
  allowed. Concatenating `"<"` with a tag name is outside the check.
  Stated in `n26/core/AGENTS.md`.
- Runtime imports of `n26.library` under `n26/core/models`.
  `no-models-runtime-library-import`. Library models import
  `n26.core.models`, so a runtime import cycles. `settings.py` may
  import `DefaultAssignmentSet` under `TYPE_CHECKING`. `lint-imports`
  ignores that edge and cannot see whether the import is
  annotation-only. Only the body of `if TYPE_CHECKING` stays allowed.
  `if not TYPE_CHECKING`, `else`, and `elif` run at import time.
  A relative `library` import is the same cycle. String labels stay
  allowed. A dynamic `import_module` call is outside the pattern.
  Stated in `n26/AGENTS.md` and `n26/core/models/AGENTS.md`.
- Implicit archived filters on N26 model managers.
  `no-archived-default-manager`. A manager `get_queryset` that
  filters `archived` or `staged`, or that calls `unarchived()`,
  `live()`, `selectable()`, or a pack narrower, fails. Readers opt
  into `archived=False`. Discovery surfaces still call
  `selectable()`. A narrowing helper on the manager stays allowed.
  Admin `get_queryset` methods are not scanned. A filter stored on
  another name is outside the pattern. Stated in
  `n26/core/models/AGENTS.md` and `n26/library/models/AGENTS.md`.
- Platform `/_debug/` views 404 when `DEBUG` is false.
  `debug-views-404`. `/_debug/login/` creates a staff user and starts
  that session. A `_debug/` route in `gyrinx/urls.py` whose view does
  not raise `Http404` when `settings.DEBUG` is false fails. N23
  `_debug/` routes are staff production support tools and are not
  scanned. A `DEBUG` test inside a helper the view calls is outside
  the pattern. Stated in `.agents/skills/dev-server/SKILL.md`.
- TinyMCE upload requires login and POST.
  `tinymce-upload-gate`. The `tinymce/upload/` route must wire
  `tinymce_upload`, and that view must carry `@login_required` and
  `@require_POST`. `@csrf_exempt` on that view fails. CSRF stays on
  Django middleware. `@csrf_protect` is not required. An aliased
  decorator import stays allowed. Pages editor uploads are not
  scanned. Stated in `docs/security/data-flows/media.md`.
- Pages editor routes and `/admin/doc/` use the admin MFA gate.
  `pages-admin-gate`. A `path()` in `gyrinx/pages/editor_urls.py` or
  `gyrinx/pages/drafts/api.py` that is not wrapped in
  `admin_gated_patterns` fails. The `/admin/doc/` mount in
  `gyrinx/urls.py` fails unless the included patterns are wrapped.
  `n26-staff-views` skips the `authoring/pages/` include. An
  `include()` of the already-gated draft API stays outside the wrap.
  `path("admin/", admin.site.urls)` is not scanned. An aliased
  `admin_gated_patterns` import stays allowed. Stated in
  `docs/security/data-flows/staff-authoring.md`,
  `docs/security-baseline.md`, and `n26/library/AGENTS.md`.
- The identifier `request` under `n23/core/handlers`.
  `no-handler-request`. Views keep the HTTP request and pass domain
  objects. `request_refund` is a different name. A request stored on
  another name is outside the pattern. Stated in
  `.agents/skills/gyrinx-conventions/SKILL.md` and
  `n23/core/AGENTS.md`.
- HTTP responses under `n23/core/handlers`.
  `no-handler-http`. Handlers return result dataclasses. Views own
  `HttpResponse`, `redirect`, `render`, and the other Django response
  names. `render_rows` is a different name. A response stored on
  another name is outside the pattern. Stated in
  `.agents/skills/gyrinx-conventions/SKILL.md` and
  `n23/core/AGENTS.md`.
- The identifier `messages` under `n23/core/handlers`.
  `no-handler-messages`. Views own `messages.success` and the other
  Django flash helpers. Handlers raise `ValidationError`.
  `public_message` is a different name. A `django.contrib.messages`
  import fails even when the imported name is aliased. Flash messages
  stored on another name are outside the pattern. Stated in
  `.agents/skills/gyrinx-conventions/SKILL.md` and
  `n23/core/AGENTS.md`.
- Write handlers take keyword-only arguments and run under
  `@transaction.atomic`. `n23-handler-atomic`. A module-level
  `handle_*` function under `n23/core/handlers` that takes a
  positional argument or `*args`, or that lacks that decorator,
  fails. Helper functions in that package stay outside the check.
  `@traced` stays guidance. `transaction.atomic` used only as a
  context manager inside the function is outside the check. An
  aliased `atomic` import stays allowed. Test modules are ignored.
  Stated in `.agents/skills/gyrinx-conventions/SKILL.md`,
  `n23/core/AGENTS.md`, and `n23/AGENTS.md`.
- HTTP responses in `n26/core/operations.py`.
  `no-operation-http`. Operations return domain results. Views own
  `HttpResponse`, `redirect`, `render`, and the other Django response
  names. `render_rows` is a different name. A response stored on
  another name is outside the pattern. Stated in
  `n26/core/AGENTS.md`.
- The identifier `request` in `n26/core/operations.py`.
  `no-operation-request`. Views own the HTTP request and pass domain
  objects. `request_key` and `current_request_correlation()` are
  different names. A request stored on another name is outside the
  pattern. Stated in `docs/developing-gyrinx/react.md` and
  `n26/core/AGENTS.md`.
- The identifier `messages` in `n26/core/operations.py`.
  `no-operation-messages`. Views own `messages.success` and the other
  Django flash helpers. `public_message` is a different name. A
  `django.contrib.messages` import fails even when the imported name
  is aliased. Flash messages stored on another name are outside the
  pattern. Stated in `n26/core/AGENTS.md`.
- N26 reverses of an N23 URL. `n26-n23-routes`. Account and site
  destinations stay allowed: account home, notifications, dice,
  banners, impersonation, the landing page, and rich-text upload.
  Any other `core:` or `content:` name fails. `lint-imports` does
  not see URL names. Test modules are ignored. Stated in
  `n26/AGENTS.md`, `n26/core/AGENTS.md`, and
  `n26/core/templates/AGENTS.md`.
- N26 fixtures registered from a platform or N23 conftest.
  `n26-root-fixtures`. The root conftest already defines
  `make_statline` and other same-named fixtures, and a nearer file
  wins silently. `lint-imports` does not see the repository-root
  `conftest.py`. N26 conftest files may import `n26.tests.fixtures`.
  Stated in `n26/AGENTS.md` and `n26/tests/AGENTS.md`.
- N26 tests requesting an N23 fixture. `n26-n23-fixtures`.
  `content_fighter`, `make_list`, and the other root-conftest
  fixtures that build N23 rows fail when an N26 test or fixture
  requests them. Pytest injects a fixture by parameter name.
  `lint-imports` does not see that request. A nearer N26 fixture
  of the same name stays allowed. Platform identity fixtures
  `user`, `make_user`, `site`, and `cc_user` stay allowed. A
  helper parameter, a `parametrize` argument, and
  `request.getfixturevalue` are outside the check. Stated in
  `n26/tests/AGENTS.md`.
- N26 loads of an N23 tag library. `n26-n23-tags`. `custom_tags`
  and `color_tags` fail. `custom_tags` re-exports the platform
  tags, so a copied N23 load still renders. Platform libraries
  stay allowed. `lint-imports` does not see template loads. Test
  modules are ignored. Stated in `n26/AGENTS.md` and
  `n26/core/templates/AGENTS.md`.

### Template and markup patterns

- Cotton call sites: colon props, boolean attributes, undeclared props,
  and template tags in attribute position. A call-site `:prop` must be a
  bare dotted path or a Python literal (a constant, list, or dict).
  A filter (`|`), comparison, or `not` / `and` / `or` fails: Cotton looks
  a name up, so the expression arrives empty. Attributes are tokenised
  the way Cotton does, so `::attr` and `x-bind:` are not props, and a
  `|` inside another attribute's text is not a prop. A `<c-vars>` default
  is Python, not a call site. `:disabled="True"` stays a static off-state.
  A `{% block name %}` inside an attribute fails the same check, quoted
  or not. Cotton compiles that attribute as its own template, so a child
  block of the same name leaves the default in place, and an empty block
  renders nothing. The fix is `<c-slot>`. `{% blocktrans %}` and
  `{% blocktranslate %}` are other tags and stay valid in a quoted value.
  A `{% block %}` inside `{% verbatim %}` stays text; the closer must
  repeat the opening name. An `{% endblock %}` with no opening block
  stays an attribute-position tag.
  A `{# #}`,
  `{% comment %}`, or `<!-- -->` inside `<c-vars>` that contains a quote,
  apostrophe, or angle bracket fails the same check. Enforced by
  `python scripts/rule_checks.py cotton`.
  Call-site suppressions in `scripts/rule_checks/allow/cotton.json` go stale
  when the call changes. A `<c-vars>` comment is not one of those calls.
- Hand-written Bootstrap (`btn`, `badge`, `alert`, `border rounded`, and
  three includes) must not rise, and a fall must update
  `scripts/rule_checks/baseline/raw-markup.json`. Path exclusions for component
  internals, error pages, admin, and test scratch.
- Inline Cotton component files must not end in a newline
  (`python scripts/rule_checks.py cotton-newline`). django-cotton emits
  that byte as a space. The check reads `gyrinx/templates/cotton/` and
  any file under `n26/core/templates/cotton/` that says "This renders
  inline". A block component in the N26 directory may end with a newline.
  djlint and `end-of-file-fixer` exclude both directories. The pytest in
  `test_cotton_badge.py` still checks the library bytes.
- An N26 Cotton component opens with `{% comment %}...{% endcomment %}`
  (`python scripts/rule_checks.py cotton-comment`). The gallery
  documentation panel is that block (`n26/designsystem/introspect.py`).
  Leading whitespace and `{% load %}` may come first. `{% comment "…" %}`
  and `{%- comment %}` do not match the parser. "This renders inline"
  stays with `cotton-newline`.
- A `{#` comment closes on the same line. Django's lexer does not treat a
  missing `#}`, or a `#}` on a later line, as a comment, so the text
  renders into the page. Longer notes use `{% comment %}`. A `{#` inside
  that block does not render, and `hash-comment` leaves it. The same is
  true of a `{#` inside `{{ }}` or `{% %}`. `{% verbatim %}` is text, so
  a `{#` there still fails. djlint D058 fails a cross-line span in the
  templates it lints and skips a `{#` with no `#}`.
  `gyrinx/templates/cotton/` and `n26/core/templates/cotton/` are excluded
  from djlint, so `python scripts/rule_checks.py hash-comment` reads a
  cross-line span there. It reads an unclosed `{#` in `*.html` under
  `gyrinx/`, `n23/`, and `n26/`.
- Bootstrap Icons are one hyphenated class (`bi-pencil`). The icon font
  reads that class on its own. `bi-check-circle` and `bi-plus-circle` are
  removed; the icons are `bi-check-lg` and `bi-plus-lg`.
  `python scripts/rule_checks.py icon-class` rejects `bi bi-` and those
  exact names inside a `class` attribute in `*.html` under `gyrinx/`,
  `n23/`, and `n26/`. A `bi bi-` whose name is removed is one finding, and
  it names the `lg` replacement. A `}` that closes `{% %}` is a token
  boundary, so `{% else %}bi bi-plus-circle` is that same finding. Prose,
  `<code>`, `{# #}`, `{% comment %}`,
  and `<!-- -->` are not that attribute. `{% verbatim %}` is rendered text,
  so a class there still fails. A token inside `{% %}` is not a class
  token. `scripts/lint_templates.py` matches the same classes and is not run.
- Badges use `text-bg-*`. `bg-*` alone sets the background and leaves the
  text colour, so the badge fails dark-mode contrast.
  `python scripts/rule_checks.py badge-class` rejects a colour `bg-*`
  token beside `badge` in a `class` attribute in `*.html` under
  `gyrinx/`, `n23/`, and `n26/`. `text-bg-*` stays. `bg-opacity-*`,
  `bg-transparent`, `bg-body*`, and `bg-gradient` are not colour
  utilities. Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->`
  are not that attribute. `{% verbatim %}` is rendered text, so a class
  there still fails. A token inside `{% %}` is not a class token.
  `scripts/lint_templates.py` matches a narrower double-quoted set and
  is not run.
- Compact text uses `fs-7`. Bootstrap `.small` is `0.875em`; screen
  `fs-7` is `$font-size-base * 0.9`.
  `python scripts/rule_checks.py small-class` rejects a `small` token
  in a `class` attribute in `*.html` under `n23/`,
  `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`,
  and `gyrinx/pages/templates/pages/`. Those trees load the sheet that
  defines `fs-7`. `n26/` and `gyrinx/pages/templates/flatpages/` are
  Tailwind (`text-xs`); `fs-7` is not a Tailwind utility. An
  `{% extends %}` of `account/` or `admin/` is the N26 account shell
  or Django admin, so that page is not scanned. A commented extends,
  or one inside `{% verbatim %}`, is not the page.
  `gyrinx/templates/500.html` loads Bootstrap from a CDN, which has no
  `fs-7`. `<small>`, `btn-sm`, `form-control-sm`, and `small-text` are
  not this token. `small{{ extra }}` stays one token. Prose, `<code>`,
  `{# #}`, `{% comment %}`, and `<!-- -->` are not that attribute.
  `{% verbatim %}` is rendered text, so a class there still fails.
  A token inside `{% %}` is not a class token. A quoted
  `{{ 'small' }}` still fails. An unquoted name inside `{{ }}` does not.
  `n23/core/templates/core/debug/design_system.html` keeps the
  comparison row. `scripts/lint_templates.py` matches a double-quoted
  warning and is not run.
- De-emphasised text uses `text-secondary`. Bootstrap `.text-muted` is
  `var(--bs-secondary-color)`. On the screen sheet that is
  `lighten($secondary, 15%)` in light mode. `.text-secondary` is the
  theme secondary colour; dark mode restyles it to the same lightened
  value. `python scripts/rule_checks.py muted-class` rejects a
  `text-muted` token in a `class` attribute in `*.html` under `n23/`,
  `gyrinx/templates/cotton/`, `gyrinx/templates/platform/includes/`,
  and `gyrinx/pages/templates/pages/`. Those trees load
  `core/css/screen.css`. N26 generates `text-muted` from `--color-muted`
  in `n26/designsystem/assets/cotton-ui.sources.css` and is not scanned.
  The flatpage shell, account pages, allauth elements,
  `gyrinx/templates/platform/` outside `includes/`,
  `gyrinx/templates/errors/`, and `404.html` load that Tailwind sheet.
  An `{% extends %}` of `account/` or `admin/` is the N26 account shell
  or Django admin, so that page is not scanned. A commented extends, or
  one inside `{% verbatim %}`, is not the page.
  `gyrinx/templates/500.html` loads stock Bootstrap from a CDN, where
  `.text-muted` and `.text-secondary` are different colours and the
  screen sheet's dark-mode restyle is absent. `text-muted-extra` and
  `not-text-muted` are not this token. `text-muted{{ extra }}` stays one
  token. Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->` are
  not that attribute. `{% verbatim %}` is rendered text, so a class
  there still fails. A token inside `{% %}` is not a class token. A
  quoted `{{ 'text-muted' }}` still fails. A comma in a `yesno` list
  is a boundary, so `{{ q|yesno:'text-secondary,text-muted' }}` and a
  third alternative fail. An unquoted name inside `{{ }}`, such as
  `{{ text_muted }}`, does not.
  `n23/core/templates/core/debug/design_system.html` writes the word as
  struck-through prose. `scripts/lint_templates.py` matches a
  double-quoted error and is not run.
- Colour alerts use `alert-icon`. `.alert-icon` is the flex layout that
  pins the icon. `python scripts/rule_checks.py alert-icon` rejects a
  colour `alert-*` that omits `alert-icon` in a `class` attribute in
  `*.html` under `n23/`, `gyrinx/templates/cotton/`,
  `gyrinx/templates/platform/includes/`, and
  `gyrinx/pages/templates/pages/`. Those trees load
  `core/css/screen.css`. A colour is `alert-success`, `alert-danger`,
  `alert-warning`, `alert-info`, `alert-secondary`, `alert-primary`,
  `alert-light`, `alert-dark`, `alert-{{ … }}`, or `alert-{% … %}`.
  `alert-dismissible` and `alert-heading` are not colours. N26 uses
  `c-ui.alert` and is not scanned. An `{% extends %}` of `account/` or
  `admin/` is the N26 account shell or Django admin, so that page is
  not scanned. `gyrinx/templates/500.html` loads Bootstrap from a CDN,
  which has no `.alert-icon`.
  `gyrinx/templates/platform/includes/site_banner.html` is a dismissible
  top banner with its own `hstack` layout, an optional icon, a CTA, and
  a custom close control, so that file is not scanned.
  `gyrinx/templates/cotton/callout.html` writes `alert-icon` unless
  `icon="none"`; the source still contains the token. Prose, `<code>`,
  `{# #}`, `{% comment %}`, and `<!-- -->` are not that attribute.
  `{% verbatim %}` is rendered text, so a class there still fails. A
  token inside `{% %}` is not a class token. A quoted
  `{{ 'alert alert-danger' }}` still fails. An unquoted name inside
  `{{ }}` does not. `scripts/lint_templates.py` matches a double-quoted
  warning and is not run.
- Hardcoded colours are never used. Use SCSS vars or Bootstrap classes.
  `python scripts/rule_checks.py inline-colour` rejects a hardcoded
  `color`, `background`, or `background-color` in a `style` attribute
  in `*.html` under `n23/`, `gyrinx/templates/cotton/`,
  `gyrinx/templates/platform/includes/`, and
  `gyrinx/pages/templates/pages/`. A value that contains `{{` is a
  gang, campaign, or palette colour from data and stays. `inherit`,
  `transparent`, `currentColor`, `none`, and `var(--token)` stay.
  N26 is Tailwind and is not scanned. An `{% extends %}` of
  `account/` or `admin/` is not scanned. `gyrinx/templates/500.html`
  loads stock Bootstrap from a CDN. The print-lab debug pages keep
  the classic sheet paper `#565257` and ink `#f4ece7`.
  `background-image`, `border-color`, `font-size`, `margin`, and
  `padding` are other properties. The broader inline-style warning
  in `scripts/lint_templates.py` matches those too, and a scan of
  these trees finds widths, progress bars, and `display: none`, so
  that warning stays unwired. Prose, `<code>`, `{# #}`,
  `{% comment %}`, and `<!-- -->` are not that attribute.
  `{% verbatim %}` is rendered text, so a style there still fails.
- `|safe` is the `safe` rule (`python scripts/rule_checks.py safe`). A new
  call fails. Current calls are the known-set in
  `scripts/rule_checks/baseline/safe.json`; removing one may leave a stale
  entry. Rich text uses `safe_rich_text`, which already returns a safe
  string. `{# ... #}` and `{% comment %}` are not calls, and `|safe`
  inside a quoted argument is not a call. Scratch templates
  are path exclusions in `scripts/rule_checks/allow/safe.json`.
- Alpine in N26 templates must not rise (`python scripts/rule_checks.py alpine`).
- N26 island design utilities are a separate ratchet (Reactor).
- `scripts/lint_templates.py` flags old class names and is not run. The
  `bi bi-` pattern and the removed names `bi-check-circle` and
  `bi-plus-circle` are `icon-class`. The badge `bg-*` pattern is
  `badge-class`. The `small` class is `small-class`. The Bootstrap
  `text-muted` class is `muted-class`. A colour `alert-*` without
  `alert-icon` is `alert-icon`. A hardcoded inline `color`,
  `background`, or `background-color` is `inline-colour`. Do not hook
  the rest of that script.

### File and path rules

Formatter pins, mermaid fences, and migration leaves. Generated CSS
under `n23/core/static/core/css/` is `generated-css`
(`python scripts/rule_checks.py generated-css`). The cotton newline is
`cotton-newline` in the runner. Gallery demo directory names are
`gallery-demos` (`python scripts/rule_checks.py gallery-demos`).
`demos/refinement/` is the refinement lab, not a catalog slug. A
`.html` file in that tree, including `refinement/`, is named
`NN-name.html`: `demos.py` sorts the names and strips the leading
digits for the slug. Two files in one directory that strip to the
same slug fail too: both sections are `id="demo-{slug}"`. The strip
is `^(\d+)[-_]`. Demo bodies under that tree, including
`refinement/`, are `gallery-extends`
(`python scripts/rule_checks.py gallery-extends`). `{% extends %}`
fails because the gallery includes the file. `{# #}`, `{% comment %}`,
`{% verbatim %}`, and `{{ }}` are not that tag. Gallery pages outside
`demos/` may extend. A leading `{# #}` that is not `{# key: value #}`, or whose key is not
`title`, `note`, or `layout`, is `gallery-meta`
(`python scripts/rule_checks.py gallery-meta`). `demos.py` stops on
that line, so later metadata is dropped and the comment is shown as
the demo source. Blank lines stay in the run. The first line that is
not a `{# ... #}` comment ends it. A `layout` value other than `row`,
`col`, or `full` fails the same check. Omitting `layout` is the row
default. `_demo.html` applies the flex classes and the plain canvas
only for those three. Catalog template
paths are `gallery-template`
(`python scripts/rule_checks.py gallery-template`). A non-empty
`template` on a `Component` or `Part` must name a file. An empty path
is not checked. Stock pre-commit already covers large files, private
keys, and merge markers.
Do not reimplement those.

### App wiring

`python scripts/rule_checks.py n26-apps` reads `AppConfig.name` and `label`
in `n26/core/apps.py`, `n26/library/apps.py`, and `n26/designsystem/apps.py`.
The labels stay `n26`, `library`, and `designsystem` because migrations and
string model references keep the old label after a rename. It also requires
`n26.core` before `django_cotton_ui` in `INSTALLED_APPS` in
`gyrinx/settings.py`. App template lookup walks that list in order, so
putting Cotton UI first silently reverts the `cotton/ui` overrides.
`gyrinx/settings_dev.py` copies the list and keeps the order, so the check
reads `gyrinx/settings.py` only. It does not import Django.

### Library spec `within=`

`python scripts/rule_checks.py spec-within` reads `within=` keywords on
`Spec(...)` calls in `n26/library/specs.py` and the string values of
`LEAF_KINDS` in `n26/library/views.py`. A leaf create page builds that
form without a carrier, so the picker lists every row. `create_slot` is
the named exception: the scratch page has no slot type. A custom view
that reuses a `within=` spec and forgets `carrier=` is outside the
check. It does not import Django.

### Setting groups

`python scripts/rule_checks.py setting-groups` reads module-level classes
under `n26/core/models/` whose decorator name or attribute is
`setting_group`, bare or called. Each class must be imported by that
name from its own module in `n26/core/models/__init__.py`. Django imports
the package, and the decorator runs when the class statement does. A
name only in `__all__` does not run it. An import inside a function or
`if TYPE_CHECKING` does not either, and a star import does not name the
class. Another name imported from the same module does execute the
class; the check still requires this class's name, which is how the
package imports it. A decorator whose name is not `setting_group` is
outside the check. It does not import Django.

### Ratchets, baselines, discovering guards

A raw-markup ceiling fails when a count rises, and fails when it falls
until `--update` rewrites the baseline. Alpine is a different policy. A
new direct directive or a new kit use fails, including under `--update`,
and uses are priced at the recorded weights so a lighter component cannot
hide a new use. A kit-weight change fails the plain run; `--update`
records the new weights and may raise the derived ceiling. A fall in
template counts with unchanged weights passes without `--update`. A
known-set baseline fails on new findings and does not demand that the
file shrink (Bandit). The N26 design baseline also fails on a stale entry.
`npm run lint:n26-design -- --prune` deletes stale entries and refuses to
write while new findings remain. A snapshot fails on any diff
(`performance_view_queries.json`). A discovering guard walks the registry
so a new model is covered without being added to a list
(`test_money_words.py`, `n26.E001`–`E004`). The guard's paired
`test_there_is_something_to_check` fails if discovery returns nothing.

Query snapshots and growth tests need a database and a request. They stay
pytest. They are the wrong shape for the runner.

## Tools

Prefer a tool already in the repo, then a standard tool, then the runner.

### Ruff `TID251` / `TID252`

Ruff is already required. `TID` is not in the pinned `select` list, on
purpose: a new family is a deliberate change.

`TID251` (`flake8-tidy-imports` banned-api) flags an import of a banned
object and an attribute use such as `forms.ModelForm`. A nested
`n26/core/ruff.toml` with `extend = "../../pyproject.toml"` and
`extend-select = ["TID251"]` applies only under that package, so
`n26/library` admin forms are untouched. #3430 is making that replacement
on its branch now, for the import, the alias import, the attribute
assignment, and the factory call. Ruff reports the assignment line rather
than the `class` line that subclasses a local name. The file still fails.

`per-file-ignores` stay for genuine exceptions to a repo-wide rule. A
repo-wide ban plus an ignore for every other tree is the wrong way to
scope `ModelForm`: a new package would inherit the ban by accident.

`TID252` bans some relative imports. The seam rules are absolute packages.
Do not use `TID252` here.

### import-linter

Installed as a dev dependency. Contracts live in `pyproject.toml` under
`[tool.importlinter]`. `root_packages` includes `n26`, `n23`, and `gyrinx`.
`lint-imports` runs in pre-commit and as a step in the existing ci-checks job.

Use `forbidden` contracts, not `layers`. The seams are not a total order.
`n26` → `gyrinx` sets `allow_indirect_imports = true`, because a view is
supposed to import the seam module, and the seam module imports `gyrinx`.
`n23.core.handlers` → `n23.core.views` sets `allow_indirect_imports = true`,
because handlers already import models and tasks, and `n23.core.tasks`
refreshes public pages through view classes.
`n23.core.models` / `n23.content.models` → `n23.core.views` /
`n23.content.views` sets `allow_indirect_imports = true`, because models
already import tasks, and `n23.core.tasks` refreshes public pages through
view classes.
`n26.core.operations` / `n26.core.models` → `n26.core.views` sets
`allow_indirect_imports = true`, because some `n26.core` modules already
import views, and operations and models import those modules.
`ignore_imports` lists each seam edge from the table in `n26/AGENTS.md`,
plus `n26.tests.** -> gyrinx.**` and the test modules that sit beside the
code. The default `unmatched_ignore_imports_alerting = error` fails a stale
edge. A direct `gyrinx` import that is not in the table is a code fix or a
new edge with the same kind of reason the table already requires.
`n26/request_context.py` is a seam in that table. `n26/core/views/arrivals.py`
uses the edition redirect helper rather than `gyrinx.http`.

`n26` → `n23`, `gyrinx` / `n23` → `n26`, `n26.core.models` → `n26.library`,
`n26.core` → `n26.designsystem`, and `n23.core.admin.maintenance` →
`gyrinx.maintenance.admin` do not need `allow_indirect_imports`.
Indirect is a breach. The models contract ignores the `TYPE_CHECKING` import in
`n26/core/models/settings.py`. `lint-imports` cannot tell that import
from a runtime import of the same module.
`no-models-runtime-library-import` rejects a runtime import. A runtime
import of any other library module still fails, including through an
indirect chain.

### ast-grep

`@ast-grep/cli` is a devDependency. `sgconfig.yml` points rule discovery at
`scripts/rule_checks/ast-grep/`. `npm run lint:ast` runs in pre-commit and
in ci-checks. Semgrep can say the same Python patterns and would be a
second toolchain.

`no-full-clean-in-save` matches `full_clean` called inside a function named
`save`. `no-assignment-queryset-update` matches `update` / `bulk_update` on
`Assignment.objects`, including a filter chain. The walk follows the
receiver only, so an `Assignment` lookup inside another model's
arguments is not a match. A queryset stored on another name is outside
that pattern. The assignment rule ignores test
modules and `n26/library/merging.py`.
`no-ledger-create-outside-operation` matches `create`, `get_or_create`,
`update_or_create`, and `bulk_create` on those three models.
`no-ledger-queryset-mutate-outside-operation` matches `Assignment`
queryset `delete`, and `LedgerEntry` or `LedgerEvent` queryset `update`,
`bulk_update`, and `delete`. `no-unsafe-redirect` matches `redirect` or
`HttpResponseRedirect` when an argument is a raw request lookup, or
`or` / `and` around one. A URL stored on another name is outside that
pattern. `no-csrf-exempt` matches the name or attribute `csrf_exempt`.
The CSRF failure view, signed webhooks, and the Pub/Sub push handler
are the named exceptions. `no-library-module-select-browse` matches a
module-level import of `n26.core` under `n26/library`, except
`n26.core.models`, `n26.core.constraints`, `n26.core.fields`, and
`n26.core.status`. Importing those modules inside a function stays
allowed. The rule ignores test modules. A dynamic `import_module`
call is outside that pattern. `no-changelog-module-site-models` matches a
module-level import of `gyrinx` in `n26/core/views/changelog.py`.
Importing `ChangelogEntry` or `ChangelogEntryTag` inside a function
stays allowed. A dynamic `import_module` call is outside that pattern.
`no-n26-notify-import` matches `from gyrinx.site.models import notify`
and the other platform notify helpers (`notify_many`,
`notify_list_owner`, `notify_campaign_arbitrator`,
`notify_list_changed`) in N26 non-test code, including an aliased
import and a star import of that module. `n26/notifications.py` is
the named exception. Match the import, not the identifier `notify`.
A `notify=` boolean and a local flash helper of that name stay
allowed. The rule ignores test modules. A dynamic `import_module`
call is outside that pattern.
`no-search-module-querysets` matches a module-level import of
`gyrinx.querysets` under `n26/core/views`, including
`from gyrinx.querysets import search_queryset`,
`from gyrinx import querysets`, and `import gyrinx.querysets`.
Importing that helper inside a function stays allowed. The rule
ignores test modules. A dynamic `import_module` call is outside that
pattern.
`no-modelobjects-manager-assignment` matches assignment of
`ModelObjects` or another `typed_manager` contract, including a
subscript, a call, a subscript call, and a parenthesized value.
A bare annotation stays allowed. An alias of the contract class
is outside that pattern.
`no-models-runtime-library-import` matches a `n26.library` import
under `n26/core/models` that is not in the body of `if TYPE_CHECKING`.
A relative `library` import is the same match. `if not TYPE_CHECKING`,
`else`, and `elif` still fail. String labels stay allowed.
A dynamic `import_module` call is outside that pattern.
`no-handler-request` matches the identifier or attribute `request`
under `n23/core/handlers`. `request_refund` is a different name. A
request stored on another name is outside that pattern.
`no-handler-http` matches the identifier or attribute of
`HttpResponse` and its subclasses, `JsonResponse`,
`StreamingHttpResponse`, `FileResponse`, `SimpleTemplateResponse`,
`TemplateResponse`, `redirect`, `render`, and `safe_redirect` under
`n23/core/handlers`.
`render_rows` is a different name. A response stored on another name
is outside that pattern.
`no-handler-messages` matches the identifier or attribute
`messages` under `n23/core/handlers`, and a
`django.contrib.messages` import. Views own flash messages.
Handlers raise `ValidationError`. `public_message` is a different
name. Flash messages stored on another name are outside that pattern.
`no-operation-http` matches the same identifier or attribute names in
`n26/core/operations.py`. Views own HTTP responses. Operations stay
callable from a view, a sandbox verb, or a test. `render_rows` is a
different name. A response stored on another name is outside that
pattern.
`no-operation-request` matches the identifier or attribute `request`
in `n26/core/operations.py`. Views own the HTTP request. Operations
take domain inputs. `request_key` and
`current_request_correlation()` are different names. A request stored
on another name is outside that pattern.
`no-operation-messages` matches the identifier or attribute
`messages` in `n26/core/operations.py`, and a
`django.contrib.messages` import. Views own flash messages.
Operations return domain results. `public_message` is a different
name. Flash messages stored on another name are outside that pattern.
Ruff `TID251` still fails a local
`ModelForm` alias, because the import or the `forms.ModelForm` assignment
is itself a banned reference. The queryset gap is the one this rule
leaves, and it is not worth a custom walker.

ast-grep does not parse Cotton or a Django `|filter`. Those stay in the
runner. `scripts/check_n26_design.mjs` enforces island import boundaries.
This design does not add TypeScript rules.

### eslint `no-restricted-imports`

`eslint` and `eslint-plugin-react-hooks` are devDependencies.
`scripts/check_n26_design.mjs` calls `scripts/check_n26_react_hooks.mjs`,
which runs `react-hooks/rules-of-hooks` and `react-hooks/exhaustive-deps`.
The same design check enforces N26 import boundaries and icon-only control
names. `no-restricted-imports` is not the import check. Do not add it in
the pulls below.

### The runner

One entry point, `scripts/rule_checks.py`, for rules the tools cannot express:
count ratchets, the Cotton parser, the Alpine weights, microcopy's warn
scan, `cotton-newline` (a component file's trailing byte), the `|safe`
scan, gallery demo directory names, gallery demo `{% extends %}` tags,
gallery demo metadata comments and layout values, catalog template paths, N26 app labels plus
Cotton UI order, `@setting_group` imports,
`{#` comments that cross a line or never close, the opening
`{% comment %}` block on an N26 Cotton component, subscriber
`with_packs()` calls that omit `include_archived_items=True`, N26
reverses of an N23 URL outside the account and site allowlist, N26
loads of an N23 tag library, N26 fixtures imported from a
platform or N23 conftest, N26 tests requesting an N23 fixture,
collected Django `TestCase` subclasses,
tracked generated CSS under `n23/core/static/core/css/`,
HTML construction in the N26 display modules,
staff gates on N26 authoring and gallery views,
implicit archived filters on N26 model managers,
login plus POST on the TinyMCE upload view,
and keyword-only atomic N23 write handlers.

```python
# scripts/rule_checks/rules/raw_markup.py
ID = "raw-markup"


def run(root: Path) -> list[Finding]:
    """Return one Finding per pattern whose count differs from the ceiling."""
```

`Finding` is `rule`, `path`, `line`, `message`, `severity` (`error` or
`warn`). Discovery is every module under `scripts/rule_checks/rules/` that
defines `ID` and `run`. `python scripts/rule_checks.py` runs them all.
`python scripts/rule_checks.py raw-markup` runs one. Error findings exit 1.
Warn findings print and exit 0. `--hook` prints them on stderr and exits
2 when there is no error, which is how `microcopy` behaves.
`python scripts/rule_checks.py microcopy --hook` is that mode. A
PostToolUse JSON object on stdin is scanned as the edit; otherwise the
rule reports files changed since `origin/main`.

A rule names its scan roots. That is scope, not an allowlist.

Suppressions live in `scripts/rule_checks/allow/<id>.json`: path, the
normalised snippet, the violation the entry covers, and a reason. Other
violations on that call still fail, which is what `PRE_EXISTING` does.
A suppression that matches nothing fails when the call changes. A
path-wide exclusion, such as error pages that must render without
components, has an empty snippet and an empty violation, plus a reason.

Baselines live in `scripts/rule_checks/baseline/<id>.json`. A rule declares
one policy:

- `ceiling` — a rise fails; a fall fails until `--update` rewrites the
  file. This is raw markup. The hook and CI do not pass `--update`.
- `alpine` — a new direct directive or a new kit use fails, including
  under `--update`. A kit-weight change fails the plain run; `--update`
  records the new weights and may raise the derived ceiling. A fall with
  unchanged weights passes without `--update`.
- `known-set` — new findings fail; a smaller file is allowed. This is
  Bandit's shape. Prefer Bandit's own baseline for Bandit.

### Failing example

Each runner rule has `scripts/rule_checks/examples/<id>/fail/` and `ok/`.
`python scripts/rule_checks.py --self-test` copies them to a temp root, runs
the rule, and requires at least one finding on `fail/` and none on `ok/`.
The repo scan skips `scripts/rule_checks/examples/`. One pytest,
`gyrinx/tests/test_rule_checks.py`, calls `--self-test` and the repo scan.
That is the framework's proof, the same idea as
`test_there_is_something_to_check` and the #3430 fixture tests.

`test_money_words.py` and the query snapshots stay. Cotton, Alpine, the
`|safe` known-set, `cotton-newline`, and `hash-comment` run through
`scripts/rule_checks.py`. The pytest
`test_component_files_have_no_trailing_newline` stays until Pruner removes
it. `test_no_multiline_hash_comments` stays until Pruner removes it. The tests that lock Cotton and Alpine behaviour are
`n23/core/tests/test_cotton_call_site_gates.py`,
`n23/core/tests/test_cotton_form.py`, and
`gyrinx/tests/test_check_n26_alpine.py`: the gate passes on the tree, the
hook resolves the worktree interpreter (`gyrinx/tests/test_worktree_venv.py`),
and Alpine weights and new uses behave as they do now.

Ruff's proof is `ruff check` on `examples/modelform/fail.py` with
`--config n26/core/ruff.toml` (must exit 1) and on `ok.py` (must exit 0),
as a step in ci-checks. The bad file stays outside `n26/core`, or the
nested config would fail the tree. import-linter reads the real packages,
so a bad import committed under `n26` fails the build. Its example stays
in this document. ast-grep's `fail` fixture is a file passed to `sg scan`,
also outside the package roots.

### Wiring, without a new required check

`ci-checks` and `test` are the required jobs. Add steps to `ci-checks`.
Do not add a workflow, a job, or a new status name.

- One pre-commit hook, id `rule-checks`. The entry is
  `./scripts/rule_checks.sh`, which runs `python scripts/rule_checks.py`
  with the worktree interpreter. It has replaced `check-raw-markup`,
  `check-cotton`, and the Alpine step in ci-checks.
- `lint-imports` and `npm run lint:ast` are further steps in `ci-checks`,
  next to the existing `ruff check`.
- The one pytest runs inside the existing `test` job.

A local hook and a CI step is the cotton pattern today (pre-commit plus
pytest). Keep both so skipping the hook still fails CI.

## Where a rule lives

| Kind | File |
| --- | --- |
| Import and seam bans | `[tool.importlinter]` in `pyproject.toml` |
| Scoped API ban | `n26/core/ruff.toml` extending the root Ruff config |
| Structural Python | `scripts/rule_checks/ast-grep/<id>.yml` |
| Ratchet, Cotton, Alpine, microcopy, bytes, `\|safe`, gallery demo paths, gallery demo `{% extends %}`, gallery demo metadata comments and layout values, catalog template paths, multiline and unclosed `{#` comments, N26 cotton opening `{% comment %}`, `@setting_group` imports, hyphenated Bootstrap Icons classes, badge colour classes, the compact `small` class, the Bootstrap `text-muted` class, colour alerts without `alert-icon`, hardcoded inline colours, subscriber `with_packs()` archive flag, N26 reverses of N23 URLs, N26 loads of N23 tag libraries, N26 fixtures imported from a platform or N23 conftest, N26 tests requesting an N23 fixture, collected Django `TestCase` subclasses, tracked generated N23 CSS, HTML construction in N26 display modules, staff gates on N26 authoring and gallery views, implicit archived filters on N26 model managers, platform debug views that 404 when DEBUG is false, Pages editor and `/admin/doc/` admin MFA wraps, login plus POST on the TinyMCE upload view, keyword-only arguments and `@transaction.atomic` on N23 write handlers | `scripts/rule_checks/rules/<id>.py` |
| Registry agreement | the app's `checks.py`, id kept (`n26.E001`) |
| Request query budget | the pytest that already owns it |

Guidance keeps the reason in one sentence and names the id. The rule file
is the list of exceptions. The seam table's edges move into
`ignore_imports`; `n26/AGENTS.md` keeps a short reason for each seam and
links the contract, so the list is not maintained twice. The microcopy
skill stays the long form. The checker stays the greppable subset.

Root `AGENTS.md` links this file beside `docs/developing-gyrinx/testing.md`:

`Rule checks, and how to add one: docs/technical-design/rule-checks.md.`

`n26/AGENTS.md` links the import contracts. The cotton, raw-markup, newline,
`|safe`, and `hash-comment` pointers stay in `n23/core/templates/AGENTS.md`.
`cotton-comment` stays in `n26/core/templates/AGENTS.md`.
`setting-groups` stays in `n26/core/models/AGENTS.md`.
`icon-class` stays in `.github/instructions/templates.instructions.md`.
`badge-class`, `small-class`, `muted-class`, `alert-icon`, and
`inline-colour` stay there and in `docs/DESIGN-SYSTEM.md`.
`pack-archive` stays in `n23/AGENTS.md`.
The platform and N23 ban on importing `n26` stays there too.
The original wording stays in `n26/AGENTS.md`.
`no-library-module-select-browse` stays in `n26/library/AGENTS.md`.
`no-changelog-module-site-models` stays in `n26/core/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`no-n26-notify-import` stays in `n26/core/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`n26-staff-views` stays in `n26/library/AGENTS.md` and
`n26/designsystem/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`no-archived-default-manager` stays in `n26/core/models/AGENTS.md` and
`n26/library/models/AGENTS.md`.
The original wording for `debug-views-404` stays in
`.agents/skills/dev-server/SKILL.md`.
`pages-admin-gate` stays in `n26/library/AGENTS.md`,
`docs/security/data-flows/staff-authoring.md`,
`docs/security-baseline.md`, and
`docs/security/data-flows/account-session.md`.
`tinymce-upload-gate` stays in `docs/security/data-flows/media.md`,
`docs/security/threats/t-03-active-upload.md`, and
`docs/security-baseline.md`.
`no-modelobjects-manager-assignment` stays in `gyrinx/typed_manager.py`,
`n26/core/models/AGENTS.md`, and `n26/library/models/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`no-models-runtime-library-import` stays in `n26/core/models/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`n26-n23-routes` stays in `n26/core/AGENTS.md` and
`n26/core/templates/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`n26-n23-tags` stays in `n26/core/templates/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`no-render-html` stays in `n26/core/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`n26-root-fixtures` stays in `n26/tests/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`n26-n23-fixtures` stays in `n26/tests/AGENTS.md`.
`no-handler-request` stays in `n23/core/AGENTS.md`, `n23/AGENTS.md`,
and `.agents/skills/gyrinx-conventions/SKILL.md`.
`no-handler-http` stays in those same files.
`no-handler-messages` stays in those same files.
`n23-handler-atomic` stays in those same files.
`no-operation-http` stays in `n26/core/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
`no-operation-request` stays in `n26/core/AGENTS.md`.
The original wording stays in `docs/developing-gyrinx/react.md`.
`no-operation-messages` stays in `n26/core/AGENTS.md`.
The original wording stays in `n26/AGENTS.md`.
The N23 maintenance-admin import ban stays in `n23/AGENTS.md`,
`gyrinx/maintenance/AGENTS.md`, and the module docstring of
`n23/core/admin/maintenance.py`.
The original wording stays in `n26/AGENTS.md`.
`no-testcase` stays in `n23/core/AGENTS.md`, `n23/AGENTS.md`,
`n26/tests/AGENTS.md`, and `.github/copilot-instructions.md`.
`generated-css` stays in `n23/core/static/AGENTS.md` and
`.github/copilot-instructions.md`.
The original wording stays in root `AGENTS.md`.

## Migration

Each pull is independent, lands on its own, and does not add a required
check. Ordered by what an unenforced rule can break, then by how many
scripts it deletes. Do not combine them.

1. **import-linter contracts** for `n26` → `n23`, `n26.core.models` →
   `n26.library`, `n26.core` → `n26.designsystem`, and `n26` → `gyrinx`
   with the seam ignores and `allow_indirect_imports`. Landed:
   `[tool.importlinter]` in `pyproject.toml`, a pre-commit hook, and one
   ci-checks step.
2. **ast-grep** for `full_clean` inside `save`, and for
   `Assignment.objects.update` / `bulk_update`. Done.
   `scripts/rule_checks/ast-grep/no-full-clean-in-save.yml` and
   `no-assignment-queryset-update.yml`, `npm run lint:ast` (pre-commit and
   one ci-checks step), and `fail` / `ok` fixtures under
   `scripts/rule_checks/examples/`. Test modules and
   `n26/library/merging.py` are ignored; the assignment rule file says why.
3. **ModelForm ban.** #3430 is switching that ban to Ruff `TID251` on its
   branch now, not as a follow-up after it merges. This design does not
   edit that pull. `n26/core/ruff.toml` is the check. Leave any pytest on
   that branch for Pruner.
4. **Runner plus raw markup.** Done. `scripts/rule_checks.py` discovers
   modules under `scripts/rule_checks/rules/` (`ID` and `run`). `Finding`
   is `scripts/rule_checks/finding.py`. `raw-markup` is a ceiling: baseline
   `scripts/rule_checks/baseline/raw-markup.json`, path exclusions
   `scripts/rule_checks/allow/raw-markup.json`, `--update`, and `--list`.
   `--self-test` uses `scripts/rule_checks/examples/raw-markup/`.
   `gyrinx/tests/test_rule_checks.py` runs `--self-test` and the repo scan.
   Pre-commit hook `rule-checks` and one ci-checks step run
   `scripts/rule_checks.sh` (worktree interpreter). That pull left Cotton
   on `check-cotton` and Alpine on its own ci-checks step.
   `scripts/check_raw_markup.py` and `scripts/check_raw_markup.sh` are gone.
5. **Cotton and Alpine.** Done. `cotton`
   (`scripts/rule_checks/rules/cotton.py`) and `alpine`
   (`scripts/rule_checks/rules/alpine.py`) run from the same entry point.
   Pre-commit hook `rule-checks` and the ci-checks step run
   `scripts/rule_checks.sh`. `scripts/check_cotton.sh` is gone. Cotton
   suppressions are `scripts/rule_checks/allow/cotton.json`. The Alpine
   baseline is `scripts/rule_checks/baseline/alpine.json`.
   `gyrinx/tests/test_check_n26_alpine.py` loads the Alpine rule module.
   `test_cotton_call_site_gates.py` and `test_cotton_form.py` call the
   cotton rule. `--self-test` covers `examples/cotton/` and
   `examples/alpine/`. The `alpine` policy above is the behaviour those
   tests lock.
6. **Microcopy.** Done. `microcopy`
   (`scripts/rule_checks/rules/microcopy.py`) is a warn rule. Findings
   print and the CLI exits 0. `--hook` prints them on stderr and exits 2
   when there is no error. A checkout diffs `origin/main...HEAD` when
   that ref exists, plus unstaged and untracked files, so the existing
   backlog stays fix-on-touch. A checkout with no merge base does not
   substitute a two-tip diff. `--self-test` scans
   `scripts/rule_checks/examples/microcopy/` in full because that tree
   is not the checkout. A PostToolUse payload on stdin is scanned as
   the edit text, including a Python fragment that is not a whole
   module. `scripts/check_microcopy.py` is gone. The Claude hook runs
   `scripts/rule_checks.sh microcopy --hook`.
   `gyrinx/tests/test_rule_checks.py` covers the warn exit codes.
   `gyrinx/tests/test_microcopy_diff_base.py` still locks the diff base.
7. **`|safe`.** Done. `safe` (`scripts/rule_checks/rules/safe.py`) is a
   known-set. `scripts/rule_checks/baseline/safe.json` lists each current
   call as the path plus the normalised expression (`{{ value|safe }}`,
   `{% filter safe %}`). A new call fails. A removed call may leave a
   stale entry; the known-set does not demand that the file shrink.
   `{# ... #}` and `{% comment %}` are not calls, including a note on
   the comment tag. A `{# #}` comment that contains `{% comment %}` does
   not open a block. `{% verbatim %}` is raw text until the matching
   `{% endverbatim %}` (or the same name). `|safe` inside a quoted
   argument is not a call.
   `| safe` is the same filter. `safe_rich_text` without a following
   `|safe` is not a match.
   Pytest scratch templates are path exclusions in
   `scripts/rule_checks/allow/safe.json`. `--update` rewrites the
   baseline; the hook and CI do not pass it. `--self-test` uses
   `scripts/rule_checks/examples/safe/`. The same `rule-checks` hook
   and ci-checks step run it.
8. **Cotton newline.** Done. `cotton-newline`
   (`scripts/rule_checks/rules/cotton_newline.py`) reads the bytes of
   `gyrinx/templates/cotton/` and of N26 components whose source contains
   "This renders inline". A file that ends in `\n` fails. A block
   component under `n26/core/templates/cotton/` may end with a newline.
   `--self-test` uses `scripts/rule_checks/examples/cotton-newline/`.
   djlint and `end-of-file-fixer` exclude both directories, because a
   trailing newline is emitted verbatim and the tools cannot tell an
   inline file from a block component.
   `n26/core/templates/cotton/n26/flair/staff.html` omits the newline and
   does not contain the sentence, so the rule does not list it. The
   pytest `test_component_files_have_no_trailing_newline` in
   `n23/core/tests/test_cotton_badge.py` stays until Pruner removes it.
9. **Gallery demo directories.** Done. `gallery-demos`
   (`scripts/rule_checks/rules/gallery_demos.py`) reads
   `Component(slug=...)` string literals from
   `n26/designsystem/catalog.py`. A `react_only` entry requires a
   `NN-name.tsx` under `n26/frontend/islands/gallery-examples/<slug>/`.
   A Cotton entry needs a directory and an HTML example under
   `n26/designsystem/templates/designsystem/demos/`. Only the refinement
   lab loads a demo directory outside the catalogue.
   `--self-test` uses
   `scripts/rule_checks/examples/gallery-demos/`. The same `rule-checks`
   hook and ci-checks step run it. The hook's `files` pattern includes
   `n26/designsystem/catalog.py` and TSX files under `gallery-examples/`.
10. **N26 app wiring.** Done. `n26-apps`
    (`scripts/rule_checks/rules/n26_apps.py`) reads `AppConfig.name` and
    `label` from `n26/core/apps.py`, `n26/library/apps.py`, and
    `n26/designsystem/apps.py`, and the `INSTALLED_APPS` list in
    `gyrinx/settings.py`. The labels are `n26`, `library`, and
    `designsystem`. `n26.core` must appear before `django_cotton_ui`,
    because an earlier Cotton UI app hides `cotton/ui` overrides.
    `--self-test` uses `scripts/rule_checks/examples/n26-apps/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern includes those `apps.py` files and `gyrinx/settings.py`.
11. **Gallery template paths.** Done. `gallery-template`
    (`scripts/rule_checks/rules/gallery_template.py`) reads non-empty
    `template` string literals from `Component` and `Part` calls in
    `n26/designsystem/catalog.py`. Each path must be a file under
    `n26/core/templates/cotton/ui/`, `n26/core/templates/cotton/`, or the
    installed django-cotton-ui `templates/cotton/ui/` directory — the
    same roots `designsystem.introspect.api_for` searches. An empty
    string or `None` is not a path. A path containing `..` does not
    resolve. `--self-test` uses
    `scripts/rule_checks/examples/gallery-template/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `n26/designsystem/catalog.py` and `*.html`,
    so a catalog edit or a cotton template edit runs it.
    `test_every_registered_component_and_part_has_readable_source` still
    loads those templates through Django. It stays.
12. **Library spec `within=`.** Done. `spec-within`
    (`scripts/rule_checks/rules/spec_within.py`) reads `within=` on
    `Spec(...)` in `n26/library/specs.py` and `LEAF_KINDS` in
    `n26/library/views.py`. A verb in both fails: the create page builds
    the form without a carrier, so the picker lists every row.
    `create_slot` is the named exception. `--self-test` uses
    `scripts/rule_checks/examples/spec-within/`. The same `rule-checks`
    hook and ci-checks step run it. The hook's `files` pattern includes
    `n26/library/specs.py` and `n26/library/views.py`.
13. **`{#` comments that cross a line or never close.** Done.
    `hash-comment` (`scripts/rule_checks/rules/hash_comment.py`) reads
    `*.html` under `gyrinx/`, `n23/`, and `n26/`. A `{#` with no `#}`
    later in the file fails: Django renders that text, and djlint D058
    skips it. A `{#` whose next `#}` is on a later line fails only under
    `gyrinx/templates/cotton/` and `n26/core/templates/cotton/`. D058
    already fails that span in the templates it lints. Those two
    directories are excluded from djlint, because a trailing newline is
    emitted as a space. A `{#` inside `{% comment %}` does not render.
    The closer is the exact tag `{% endcomment %}`. A `{#` inside
    `{{ }}` or `{% %}` is not an opener. `{% verbatim %}` is text, so a
    `{#` there still fails. `--self-test` uses
    `scripts/rule_checks/examples/hash-comment/`. The fail fixtures are
    excluded from djlint, or D058 would fail the cross-line span. The
    same `rule-checks` hook and ci-checks step run it. The hook's
    `files` pattern already includes `*.html`. The pytest
    `test_no_multiline_hash_comments` in
    `n23/core/tests/test_cotton_call_site_gates.py` scans `gyrinx` and
    `n23` only. It stays until Pruner removes it.
14. **Gallery demo `{% extends %}`.** Done. `gallery-extends`
    (`scripts/rule_checks/rules/gallery_extends.py`) reads `*.html` under
    `n26/designsystem/templates/designsystem/demos/`, including
    `refinement/`. Both are `{% include %}`d, and `{% extends %}`
    replaces that include with the extended page. `{# #}`,
    `{% comment %}`, `{% verbatim %}`, and `{{ }}` are not the tag.
    The comment closer is the exact tag `{% endcomment %}`.
    Gallery pages outside `demos/` may extend. `--self-test` uses
    `scripts/rule_checks/examples/gallery-extends/`. The fail fixture is
    excluded from djlint, or T042 would fail the content after the tag.
    The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `*.html`.
15. **N26 Cotton opening comment.** Done. `cotton-comment`
    (`scripts/rule_checks/rules/cotton_comment.py`) reads `*.html` under
    `n26/core/templates/cotton/`. The file must open with
    `{% comment %}...{% endcomment %}`, the block
    `n26/designsystem/introspect.py` copies into the gallery docs.
    Leading whitespace and one-line `{% load %}` tags (including
    `{%- load %}`) may come first. `{% comment "name" %}` and
    `{%- comment %}` do not match that parser. A comment later in the
    file does not count: the gallery would still show it, and the
    component contract says the block opens the file. "This renders
    inline" stays with `cotton-newline`. `--self-test` uses
    `scripts/rule_checks/examples/cotton-comment/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `*.html`.
16. **Gallery demo metadata keys.** Done. `gallery-meta`
    (`scripts/rule_checks/rules/gallery_meta.py`) reads `*.html` under
    `n26/designsystem/templates/designsystem/demos/`, including
    `refinement/`. A leading `{# key: value #}` fails when the key is
    not `title`, `note`, or `layout`. `demos.py` stops on that line, so
    the key and any later `title`, `note`, or `layout` are dropped.
    Blank lines stay in the run. A `{# ... #}` line continues it. The
    first line that is not one ends it, so `{# djlint:off #}` in the
    body is not a key. `--self-test` uses
    `scripts/rule_checks/examples/gallery-meta/`. The same `rule-checks`
    hook and ci-checks step run it. The hook's `files` pattern already
    includes `*.html`.
17. **Gallery demo layout values.** Done. `gallery-meta` also rejects a
    `layout` value other than `row`, `col`, or `full` in that same run.
    Omitting `layout` keeps the row default. `_demo.html` applies the
    row and column flex classes, and the plain full canvas, only for
    those values. A `{# layout: ... #}` after the first non-comment line
    is body source. The same examples and hook cover it.
18. **Gallery demo comments that are not key: value.** Done. `gallery-meta`
    also rejects a leading `{# ... #}` that is not `{# key: value #}`.
    `demos.py` stops on that line, so later `title`, `note`, and `layout`
    are dropped and the comment is shown in the demo source. The scan
    still continues through a `{# ... #}` line, so a later bad key or
    `layout` in that run is still reported. The first line that is not
    a `{# ... #}` comment ends the run, so `{# djlint:off #}` in the
    body is not metadata. The same examples and hook cover it.
19. **Gallery demo filenames.** Done. `gallery-demos` also rejects a
    `*.html` file under
    `n26/designsystem/templates/designsystem/demos/` whose name is not
    `NN-name.html`: two digits, a hyphen, then a lowercase slug
    (`10-d66.html`, `15-ownership-filter.html`). `demos.py` sorts the
    names and strips a leading `^(\d+)[-_]` for the slug. Two digits
    keep that sort numeric through 99. `demos/refinement/` is not a
    catalog slug, and its filenames still have to match. Nested files
    are included. The same examples and hook cover it.
20. **Setting groups.** Done. `setting-groups`
    (`scripts/rule_checks/rules/setting_groups.py`) reads module-level
    classes under `n26/core/models/` decorated with `@setting_group`
    (bare or called, a name or an attribute). Each class must be
    imported by name from its module in `n26/core/models/__init__.py`.
    Django imports that package, and the decorator runs when the class
    statement does. A name only in `__all__` does not run it. An import
    inside a function or `if TYPE_CHECKING` does not either. Another
    name imported from the same module does execute the class; the check
    still requires this class's name. `--self-test` uses
    `scripts/rule_checks/examples/setting-groups/`. The same `rule-checks`
    hook and ci-checks step run it. The hook's `files` pattern includes
    `n26/core/models/`.
21. **Bootstrap Icons classes.** Done. `icon-class`
    (`scripts/rule_checks/rules/icon_class.py`) reads `*.html` under
    `gyrinx/`, `n23/`, and `n26/`. A `class` attribute whose tokens are
    `bi` then `bi-…` fails. The icon font reads the hyphenated class on
    its own. The exact tokens `bi-check-circle` and `bi-plus-circle`
    fail too; the replacements are `bi-check-lg` and `bi-plus-lg`.
    `bi-check-circle-fill` and `bi-plus-circle-fill` are different names.
    `class="bi bi-plus-circle"` is one finding, and it names `bi-plus-lg`:
    a second finding would tell the author to write the removed name.
    A `}` that closes `{% %}` is a token boundary, so
    `{% else %}bi bi-plus-circle` is that same finding and does not leave
    `bi bi-plus-lg` behind.
    Prose, `<code>`, `{# #}`, `{% comment %}`, and `<!-- -->`
    are not that attribute. The comment closer is the exact tag
    `{% endcomment %}`. A `{# #}` that contains `{% comment %}` does not
    open a block. `{% verbatim %}` is rendered text, so a class there
    still fails. A token inside `{% %}` is not a class token; `{{ }}`
    is output, so a literal there still fails. A `class=` inside another
    attribute's quotes is not the element's class. A `<!--` inside
    `{# #}` or `{% comment %}` does not open an HTML comment. `--self-test` uses
    `scripts/rule_checks/examples/icon-class/`. The same `rule-checks`
    hook and ci-checks step run it. The hook's `files` pattern already
    includes `*.html`. `scripts/lint_templates.py` matches the same classes
    and stays unwired.
22. **Gallery demo slugs.** Done. `gallery-demos` also rejects two
    `*.html` files in one directory under
    `n26/designsystem/templates/designsystem/demos/` whose stems strip
    to the same slug. The strip is `demos.py`'s `^(\d+)[-_]`. Both
    sections would be `id="demo-{slug}"`. `demos/refinement/` is
    included. A file in another directory is a different page. Nested
    files are grouped with their own directory. The same examples and
    hook cover it.
23. **Badge colour classes.** Done. `badge-class`
    (`scripts/rule_checks/rules/badge_class.py`) reads `*.html` under
    `gyrinx/`, `n23/`, and `n26/`. A `class` attribute with a `badge`
    token and a colour `bg-*` token fails. `text-bg-*` sets the text
    colour with the background; `bg-*` alone fails dark-mode contrast.
    `bg-opacity-*`, `bg-transparent`, `bg-body*`, and `bg-gradient` are
    not colour utilities, including a same-line suffix such as
    `bg-opacity-{{ level }}`, `bg-body-{{ tone }}`, or
    `bg-opacity-{% if %}10{% endif %}`. A `{% %}` suffix is cut before
    the tag, so the leftover `bg-opacity-` or `bg-body-` stays plain.
    `bg-{% if %}warning{% endif %}` is still a colour token. `bg-{{ color }}`
    is a colour token; the fix is `text-bg-{{ color }}`. A theme colour
    (`bg-primary` and that set) is told the same `text-` form.
    `bg-white`, `bg-black`, and `bg-*-subtle` are told `text-bg-*`:
    Bootstrap defines no class with the `text-` prefix on those tokens.
    Prose, `<code>`, `{# #}`, `{% comment %}`,
    and `<!-- -->` are not that attribute. The comment closer is the
    exact tag `{% endcomment %}`. A `{# #}` that contains
    `{% comment %}` does not open a block. `{% verbatim %}` is rendered
    text, so a class there still fails. A token inside `{% %}` is not a
    class token; `{{ }}` is output, so a literal there still fails. A
    `class=` inside another attribute's quotes is not the element's
    class. A `<` followed by a same-line `{% %}` or `{{ }}` and then a
    tag name is still a tag, which is how
    `gyrinx/templates/cotton/badge.html` opens. A `<!--` inside `{# #}` or `{% comment %}` does not open an
    HTML comment. The scan is `scripts/rule_checks/html_class.py`, shared
    with `icon-class`. `--self-test` uses
    `scripts/rule_checks/examples/badge-class/`. The same `rule-checks`
    hook and ci-checks step run it. The hook's `files` pattern already
    includes `*.html`. `scripts/lint_templates.py` matches a narrower
    double-quoted set and stays unwired.
24. **Compact text class.** Done. `small-class`
    (`scripts/rule_checks/rules/small_class.py`) reads `*.html` under
    `n23/`, `gyrinx/templates/cotton/`,
    `gyrinx/templates/platform/includes/`, and
    `gyrinx/pages/templates/pages/`. A `class` attribute with a `small`
    token fails. The replacement is `fs-7`. Bootstrap `.small` is
    `0.875em`. Screen `fs-7` is `$font-size-base * 0.9` (`0.7875rem`
    at the `0.875rem` screen base). `n26/` and
    `gyrinx/pages/templates/flatpages/` are Tailwind; compact text there
    is `text-xs`, and `fs-7` is not a Tailwind utility. An
    `{% extends %}` of `account/` or `admin/` under `n23/` is the N26
    account shell or Django admin, so that file is not scanned. A
    commented extends, or one inside `{% verbatim %}`, is not the page.
    The walk is the same lexer as `gallery-extends`.
    `gyrinx/templates/500.html` loads Bootstrap from a CDN, which has
    `.small` and `fs-1`–`fs-6` and no custom `fs-7`. `<small>`,
    `btn-sm`, `form-control-sm`, and a longer token such as
    `small-text` stay. `small{{ extra }}` stays one token: the braces
    continue it. `{% else %}small` and `{% if %}small{% endif %}` fail.
    The comment and token rules are the `html_class.py` scan shared
    with `icon-class` and `badge-class`.
    `n23/core/templates/core/debug/design_system.html` keeps
    `class="small"` on the struck-through comparison row.
    `scripts/lint_templates.py` skips that file and stays unwired.
    `--self-test` uses `scripts/rule_checks/examples/small-class/`.
    The same `rule-checks` hook and ci-checks step run it. The hook's
    `files` pattern already includes `*.html`.
25. **Bootstrap `text-muted`.** Done. `muted-class`
    (`scripts/rule_checks/rules/muted_class.py`) reads `*.html` under
    `n23/`, `gyrinx/templates/cotton/`,
    `gyrinx/templates/platform/includes/`, and
    `gyrinx/pages/templates/pages/`. A `class` attribute with a
    `text-muted` token fails. The replacement is `text-secondary`.
    Bootstrap 5.3's `.text-muted` is `var(--bs-secondary-color)`. On
    the screen sheet that variable is `lighten($secondary, 15%)` in
    light mode and `lighten($secondary, 10%)` in dark mode.
    `.text-secondary` is the theme secondary colour. Dark mode
    restyles `.text-secondary` to that lightened value.
    `n26/` generates `text-muted` from `--color-muted` in
    `n26/designsystem/assets/cotton-ui.sources.css`. That Tailwind
    colour is not scanned. `gyrinx/pages/templates/flatpages/` loads
    `designsystem/app.css`; `!text-muted` there is the important
    modifier. `gyrinx/templates/platform/layouts/base.html` extends
    `n26/layouts/base.html`, so `gyrinx/templates/platform/` outside
    `includes/`, `gyrinx/templates/errors/`, `gyrinx/templates/404.html`,
    `gyrinx/templates/allauth/`, and `gyrinx/templates/account/` are
    that Tailwind sheet. `includes/` is included from the N23 shell.
    An `{% extends %}` of `account/` or `admin/` under `n23/` is the
    N26 account shell or Django admin, so that file is not scanned. A
    commented extends, or one inside `{% verbatim %}`, is not the page.
    The walk is the same lexer as `gallery-extends`.
    `gyrinx/templates/500.html` loads stock Bootstrap from a CDN, where
    `.text-muted` is the deprecated body-secondary colour and
    `.text-secondary` is the theme colour. `text-muted-extra`,
    `not-text-muted`, and `text-muted{{ extra }}` stay. `{% else %}text-muted`
    and `{% if %}text-muted{% endif %}` fail. A quoted `{{ 'text-muted' }}`
    fails. A comma in a `yesno` list is a boundary, so the second and
    third alternatives fail too. An unquoted `{{ text_muted }}` does not. The comment and
    token rules are the `html_class.py` scan shared with `icon-class`,
    `badge-class`, and `small-class`.
    `n23/core/templates/core/debug/design_system.html` writes the word
    inside `<del class="text-secondary">`. That is prose.
    `scripts/lint_templates.py` matches a double-quoted error and stays
    unwired. `--self-test` uses
    `scripts/rule_checks/examples/muted-class/`. The same `rule-checks`
    hook and ci-checks step run it. The hook's `files` pattern already
    includes `*.html`.
26. **Colour alerts without `alert-icon`.** Done. `alert-icon`
    (`scripts/rule_checks/rules/alert_icon.py`) reads `*.html` under
    `n23/`, `gyrinx/templates/cotton/`,
    `gyrinx/templates/platform/includes/`, and
    `gyrinx/pages/templates/pages/`. A `class` attribute with the token
    `alert` and a colour `alert-*` fails when `alert-icon` is absent.
    `.alert-icon` is `display: flex` with a pinned icon
    (`n23/core/static/core/scss/styles.scss`). A colour is
    `alert-success`, `alert-danger`, `alert-warning`, `alert-info`,
    `alert-secondary`, `alert-primary`, `alert-light`, `alert-dark`,
    `alert-{{ … }}`, or `alert-{% … %}`. `alert-dismissible` and
    `alert-heading` are not colours. `n26/` uses `c-ui.alert` and is
    not scanned. An `{% extends %}` of `account/` or `admin/` under
    `n23/` is the N26 account shell or Django admin, so that file is
    not scanned. A commented extends, or one inside `{% verbatim %}`,
    is not the page. The walk is the same lexer as `gallery-extends`.
    `gyrinx/templates/500.html` loads Bootstrap from a CDN, which has
    no `.alert-icon`.
    `gyrinx/templates/platform/includes/site_banner.html` is a
    dismissible top banner with its own `hstack` layout, so that file
    is not scanned. `callout.html` writes `alert-icon` unless
    `icon="none"`; the source still contains the token.
    `{% else %}alert-danger` and `{% if %}alert-danger{% endif %}` fail
    when the same class also has `alert`. A quoted
    `{{ 'alert alert-danger' }}` fails. An unquoted `{{ alert_danger }}`
    does not. The comment and token rules are the `html_class.py` scan
    shared with `icon-class`, `badge-class`, `small-class`, and
    `muted-class`. `scripts/lint_templates.py` matches a double-quoted
    warning and stays unwired. `--self-test` uses
    `scripts/rule_checks/examples/alert-icon/`. The same `rule-checks`
    hook and ci-checks step run it. The hook's `files` pattern already
    includes `*.html`.
27. **Hardcoded inline colours.** Done. `inline-colour`
    (`scripts/rule_checks/rules/inline_colour.py`) reads `*.html` under
    `n23/`, `gyrinx/templates/cotton/`,
    `gyrinx/templates/platform/includes/`, and
    `gyrinx/pages/templates/pages/`. A `style` attribute with a
    hardcoded `color`, `background`, or `background-color` fails.
    `docs/DESIGN-SYSTEM.md` says hardcoded colours are never used.
    A value that contains `{{` is a gang, campaign, or palette colour
    from data. `inherit`, `transparent`, `currentColor`, `none`, and
    `var(--token)` stay. `{% if pale %}color: #666{% endif %}` still
    fails: `%}` is a declaration boundary, and the hex is hardcoded.
    `n26/` is Tailwind and is not scanned. An
    `{% extends %}` of `account/` or `admin/` under `n23/` is the N26
    account shell or Django admin, so that file is not scanned. A
    commented extends, or one inside `{% verbatim %}`, is not the page.
    The walk is the same lexer as `gallery-extends`.
    `gyrinx/templates/500.html` loads Bootstrap from a CDN.
    `n23/core/templates/core/debug/print_lab.html` paints the classic
    print-sheet paper `#565257`. `print_lab_sheet.html` paints the
    print-sheet error ink `#f4ece7`. Those debug previews are not
    scanned. `background-image`, `border-color`, `font-size`,
    `margin`, and `padding` are other properties. The comment and
    attribute rules are the `html_class.py` scan shared with the class
    checks. `scripts/lint_templates.py` matches a broader inline-style
    warning, including those other properties, and stays unwired.
    `--self-test` uses `scripts/rule_checks/examples/inline-colour/`.
    The same `rule-checks` hook and ci-checks step run it. The hook's
    `files` pattern already includes `*.html`.
28. **Ledger queryset creates.** Done.
    `no-ledger-create-outside-operation` matches `create`,
    `get_or_create`, `update_or_create`, and `bulk_create` on
    `Assignment`, `LedgerEntry`, and `LedgerEvent`, including a filter
    chain. A queryset stored on another name is outside the pattern.
    The rule ignores test modules, `n26/core/operations.py`,
    `n26/library/merging.py`, `n26/core/campaign_packs.py`,
    `n26/core/counter_activation.py`, and
    `scripts/rehearse_counter_activation.py`. `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-ledger-create-outside-operation/`.
29. **Ledger queryset writes.** Done.
    `no-ledger-queryset-mutate-outside-operation` matches `delete` on
    an `Assignment` queryset, and `update`, `bulk_update`, and `delete`
    on a `LedgerEntry` or `LedgerEvent` queryset. A queryset stored on
    another name is outside the pattern. The rule ignores test modules,
    migrations, `n26/library/merging.py`, `n26/library/deletion.py`,
    and the named maintenance writers. `Assignment` queryset `update`
    stays on `no-assignment-queryset-update`. `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-ledger-queryset-mutate-outside-operation/`.
30. **Unvalidated request redirects.** Done. `no-unsafe-redirect`
    matches `redirect` or `HttpResponseRedirect` when an argument is a
    raw `request` or `self.request` lookup on `GET`, `POST`, or `META`,
    including `or` / `and` around that lookup and a `to=` or
    `redirect_to=` keyword. Pass the value through `safe_redirect` or
    `get_return_url`. A URL stored on another name is outside the
    pattern. An f-string that interpolates a lookup into a trusted path
    stays allowed. `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-unsafe-redirect/`.
31. **Disabled CSRF.** Done. `no-csrf-exempt` matches the name or
    attribute `csrf_exempt`. Browser writes keep Django's CSRF token.
    The rule ignores test modules, `gyrinx/views_csrf.py` (the CSRF
    failure view), `gyrinx/tasks/views.py` (the Pub/Sub push handler),
    and `gyrinx/api/views.py` (signed Patreon and Discord webhooks).
    `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-csrf-exempt/`.
32. **Subscriber pack archive reads.** Done. `pack-archive`
    (`scripts/rule_checks/rules/pack_archive.py`) reads `with_packs(...)`
    in `n23/**/*.py`. A call whose packs argument is a `.packs`
    expression, a name bound from one in that function, or an unrebound
    `packs` parameter fails unless it passes `include_archived_items=True`.
    Archiving is the pack owner's soft-delete; a subscribed list or
    campaign must still see the item. Owner paths pass `[pack]`. The
    `with_packs` wrappers forward `include_archived_items`. Test modules
    are ignored. A packs queryset stored on another attribute is outside
    the check. `--self-test` uses
    `scripts/rule_checks/examples/pack-archive/`. The same `rule-checks`
    hook and ci-checks step run it. The hook's `files` pattern includes
    `n23/**/*.py`.
33. **Library select and browse imports.** Done.
    `no-library-module-select-browse` matches a module-level import of
    `n26.core.select` or `n26.core.browse` under `n26/library`, including
    `from n26.core import select` and `import n26.core.browse`.
    `browse` reads library models at import time, and `select` reads
    `WeaponProfile` when a lookup runs. Importing those modules inside
    a function stays allowed. The rule ignores test modules. A dynamic
    `import_module` call is outside the pattern. `npm run lint:ast`
    proves `scripts/rule_checks/examples/no-library-module-select-browse/`.
    Step 62 widens the same rule to the rest of `n26.core`.
34. **Changelog queryset helper imports.** Done.
    `no-changelog-module-site-models` matches a module-level import of
    `gyrinx` in `n26/core/views/changelog.py`, including
    `from gyrinx.site.models import ChangelogEntry` and
    `import gyrinx.site.models`. The queryset helpers import those
    models inside functions. `lint-imports` allows the
    `n26.core.views.changelog -> gyrinx.site.models` edge and cannot
    see whether the import is deferred. Importing those models inside
    a function stays allowed. A dynamic `import_module` call is
    outside the pattern. `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-changelog-module-site-models/`.
35. **`typed_manager` contract assignment.** Done.
    `no-modelobjects-manager-assignment` matches assignment of
    `ModelObjects`, `HistoryAwareObjects`, `ContentObjects`,
    `PolymorphicContentObjects`, `NotificationObjects`,
    `ListActionObjects`, `ContentFighterObjects`,
    `ContentEquipmentUpgradeObjects`, `ContentWeaponProfileObjects`,
    `ContentWeaponAccessoryObjects`, `AssignmentObjects`,
    `QueuedTaskObjects`, or `ManyRelatedObjects`, including a
    subscript, a call, a subscript call, `module.Contract`, and a
    parenthesized value. Django ignores a bare annotation, so the
    real manager stays in place. An assignment replaces that manager
    at runtime. A bare annotation stays allowed. An alias of the
    contract class is outside the pattern.
    `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-modelobjects-manager-assignment/`.
36. **Models runtime library imports.** Done.
    `no-models-runtime-library-import` matches a `n26.library` import
    under `n26/core/models` that is not in the body of `if TYPE_CHECKING`,
    including `from n26.library.models.defaults import DefaultAssignmentSet`,
    `import n26.library`, and a relative `library` import. Library models
    import `n26.core.models`, so a runtime import cycles. `settings.py`
    imports `DefaultAssignmentSet` under `TYPE_CHECKING` for the
    `ChosenProfileOption.default_set` annotation. `lint-imports`
    ignores that `n26.core.models.settings -> n26.library.models.defaults`
    edge and cannot see whether the import is annotation-only. Only the
    body of `if TYPE_CHECKING` stays allowed. `if not TYPE_CHECKING`,
    `else`, and `elif` run at import time. String labels stay allowed.
    The rule ignores test modules. A dynamic `import_module` call is
    outside the pattern. `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-models-runtime-library-import/`.
37. **Platform and N23 imports of N26.** Done.
    `lint-imports` forbids `gyrinx` and `n23` from importing `n26`.
    Platform code refers to N26 through app labels, settings, and URL
    includes. `n26` already cannot import `n23`. `include("n26.urls")`
    and a string `apps.get_model("n26", ...)` stay allowed. Tests under
    `gyrinx/tests/` may import N26; that directory is not a `gyrinx`
    submodule in the import graph. A dynamic `import_module` call is
    outside the contract. Draft PR #3311 already edits `n26/AGENTS.md`,
    so that file keeps the original wording and `n23/AGENTS.md` names
    the check.
38. **N26 reverses of N23 routes.** Done.
    `n26-n23-routes` (`scripts/rule_checks/rules/n26_n23_routes.py`)
    reads quoted `core:` and `content:` URL names in `n26/**/*.py` and
    `n26/**/*.html`. N26 may reverse a platform URL only for account or
    site concerns. The allowlist is `core:account_home`, `core:dice`,
    `core:dismiss-banner`, `core:impersonate-start`,
    `core:impersonate-stop`, `core:index`, `core:notifications`,
    `core:tinymce-upload`, and `core:track-banner-click`. Any other
    `core:` or `content:` name fails. `lint-imports` does not see URL
    names. Test modules, migrations, `n26/frontend`, and static vendor
    files are ignored. `--self-test` uses
    `scripts/rule_checks/examples/n26-n23-routes/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern includes `n26/**/*.py`. Draft PR #3311 already edits
    `n26/AGENTS.md`, so that file keeps the original wording and
    `n26/core/AGENTS.md` plus `n26/core/templates/AGENTS.md` name the
    check.
39. **N26 loads of N23 tag libraries.** Done.
    `n26-n23-tags` (`scripts/rule_checks/rules/n26_n23_tags.py`)
    reads `{% load %}` tags in `n26/**/*.html`. `custom_tags` and
    `color_tags` fail, including a load beside other libraries and
    `{% load name from custom_tags %}`. `custom_tags` re-exports
    the platform tags, so a copied N23 load still renders and
    couples the editions. Platform libraries such as
    `platform_tags` and `badge_tags` stay allowed. `lint-imports`
    does not see template loads. Test modules, migrations,
    `n26/frontend`, and static vendor files are ignored.
    `--self-test` uses
    `scripts/rule_checks/examples/n26-n23-tags/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's
    `files` pattern already includes `*.html`. Draft PR #3311
    already edits `n26/AGENTS.md`, so that file keeps the original
    wording and `n26/core/templates/AGENTS.md` names the check.
40. **N26 fixtures in a platform conftest.** Done.
    `n26-root-fixtures` (`scripts/rule_checks/rules/n26_root_fixtures.py`)
    reads `conftest.py` files outside `n26/`. An import of `n26` or
    `n26.*`, and a `pytest_plugins` entry naming those modules, fails.
    Shared N26 fixtures live in `n26/tests/fixtures.py`. The root
    conftest already defines fixtures with the same names, including
    `make_statline`, and a nearer file wins silently. N26 conftest
    files may import `n26.tests.fixtures`. `lint-imports` does not
    see the repository-root `conftest.py`, because that file is not
    in a `root_packages` tree. `--self-test` uses
    `scripts/rule_checks/examples/n26-root-fixtures/`. The checkout
    scan skips that examples tree, and skips `.venv`, `node_modules`,
    `venv`, `staticfiles`, `__pycache__`, and `.git`. The example
    files are named `example_conftest.py`, because pytest loads every
    `conftest.py` it walks and `find_conftests()` treats that name as
    a real fixture registration. The same `rule-checks` hook and
    ci-checks step run it. The hook's `files` pattern includes the
    root `conftest.py` and `n23/**/*.py`. Draft PR #3311 already
    edits `n26/AGENTS.md`, so that file keeps the original wording
    and `n26/tests/AGENTS.md` names the check.
41. **Django `TestCase` subclasses.** Done.
    `no-testcase` (`scripts/rule_checks/rules/no_testcase.py`) reads
    test modules under `gyrinx/`, `n23/`, and `n26/`. A collected class
    that subclasses `TestCase`, `SimpleTestCase`,
    `TransactionTestCase`, `LiveServerTestCase`, or
    `StaticLiveServerTestCase` fails, including an alias import,
    `from django import test`, and
    `django.contrib.staticfiles.testing`. A base imported from a
    helper module is outside the check. N26 narrative heading classes
    stay allowed.
    A class nested in a function is not collected. The helper in
    `gyrinx/tests/test_pytest_database.py` uses that shape to ask
    whether a Django `TestCase` item creates a database.
    `--self-test` uses `scripts/rule_checks/examples/no-testcase/`.
    The example files are named `example_*.py`, because pytest collects
    `test_*.py`. The checkout scan skips `.venv`, `node_modules`, and
    migrations. The same `rule-checks` hook and ci-checks step run it.
    The hook's `files` pattern includes `gyrinx/**/*.py`. Draft PR
    #2997 already edits root `AGENTS.md`, so that file keeps the
    original wording and `n23/core/AGENTS.md`, `n23/AGENTS.md`,
    `n26/tests/AGENTS.md`, and `.github/copilot-instructions.md` name
    the check.
42. **Generated N23 CSS.** Done.
    `generated-css` (`scripts/rule_checks/rules/generated_css.py`)
    reads `git ls-files` under `n23/core/static/core/css/`. A tracked
    `*.css` or `*.css.map` fails. `npm run css` writes those files.
    `.gitignore` already lists the directory, but `git add -f` still
    tracks them. A local build still writes the files on disk; the
    check reads the git index.     `--self-test` uses
    `scripts/rule_checks/examples/generated-css/`. Those copies are
    not a git checkout, so the self-test scan reads files on disk.
    `.gitignore` lists `css/`, so the fail fixtures are excepted and
    stay tracked.
    The same `rule-checks` hook and ci-checks step run it. The hook's
    `files` pattern includes `n23/core/static/core/css/`. Draft PR
    #2997 already edits root `AGENTS.md`, so that file keeps the
    original wording and `n23/core/static/AGENTS.md` plus
    `.github/copilot-instructions.md` name the check.
43. **N23 handler HTTP request.** Done.
    `no-handler-request` matches the identifier or attribute `request`
    under `n23/core/handlers`. Views call handlers with domain objects
    and keep the HTTP request. `request_refund` is a different name.
    A request stored on another name is outside the pattern.
    `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-handler-request/`.
44. **N23 handler HTTP responses.** Done.
    `no-handler-http` matches the identifier or attribute of
    `HttpResponse` and its subclasses, `JsonResponse`,
    `StreamingHttpResponse`, `FileResponse`, `SimpleTemplateResponse`,
    `TemplateResponse`, `redirect`, `render`, and `safe_redirect` under
    `n23/core/handlers`. Handlers return result dataclasses. Views
    own HTTP responses. `render_rows` is a different name. A response
    stored on another name is outside the pattern.
    `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-handler-http/`.
45. **N26 tests requesting N23 fixtures.** Done.
    `n26-n23-fixtures` (`scripts/rule_checks/rules/n26_n23_fixtures.py`)
    reads N26 test modules, colocated tests, N26 conftest files, and
    `n26/tests/fixtures.py`. A parameter or `usefixtures` name fails
    when it is a fixture defined in the repository-root `conftest.py`
    and N26 does not redefine it. Every N26 conftest star-imports
    that shared fixture module, so a request there still runs.
    Pytest injects a fixture by parameter name, so a copied N23 test
    still builds `content_fighter` or `make_list`. `lint-imports` does
    not see that request. `make_statline` stays allowed because
    `n26/tests/fixtures.py` defines it too. A fixture defined, imported,
    or assigned in the same file stays allowed. Platform identity
    fixtures `user`, `make_user`, `site`, and `cc_user` stay allowed.
    A helper parameter, a `parametrize` argument, and
    `request.getfixturevalue` are outside the check.
    `n23/core/tests/conftest.py` is not visible to N26 tests.
    `--self-test` uses `scripts/rule_checks/examples/n26-n23-fixtures/`.
    The example files are named `example_*.py` and
    `example_conftest.py`, because pytest collects `test_*.py` and
    loads every `conftest.py` it walks. The checkout scan skips
    `.venv`, `node_modules`, and `n26/frontend`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `n26/**/*.py` and the root `conftest.py`.
    Draft PR #3311 already edits `n26/AGENTS.md`, so that file keeps
    the original wording and `n26/tests/AGENTS.md` names the check.
46. **HTML in N26 display modules.** Done.
    `no-render-html` (`scripts/rule_checks/rules/no_render_html.py`)
    reads the display modules that assemble player-facing dataclasses:
    `render.py`, `browse.py`, `hire.py`, `card.py`, `effects.py`,
    `rows.py`, `notes.py`, `listing.py`, `owned.py`, `preview.py`,
    `access.py`, and `render_text.py`. `format_html`, `mark_safe`,
    `django.utils.html`, `django.utils.safestring`, and a string that
    contains an HTML tag fail. A tag is `<` or `</`, a name, then
    whitespace, `/`, `>`, or the end of that string. `"<4"` and
    `"rank < 3"` stay allowed. Web templates and `render_text` consume
    the same structures, so markup built in Python shows up as tags on
    the text and print paths. Views and template tags still build HTML.
    A stored lore or notes field may hold untrusted HTML; the check
    reads the Python source. Concatenating `"<"` with a tag name is
    outside the check. `--self-test` uses
    `scripts/rule_checks/examples/no-render-html/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `n26/**/*.py`. Draft PR #3311 already
    edits `n26/AGENTS.md` and `n26/core/render.py`, so those files keep
    the original wording and `n26/core/AGENTS.md` names the check.
47. **HTTP responses in N26 operations.** Done.
    `no-operation-http` matches the identifier or attribute of
    `HttpResponse` and its subclasses, `JsonResponse`,
    `StreamingHttpResponse`, `FileResponse`, `SimpleTemplateResponse`,
    `TemplateResponse`, `redirect`, `render`, and `safe_redirect` in
    `n26/core/operations.py`. Operations return domain results. Views
    own HTTP responses. `render_rows` is a different name. A response
    stored on another name is outside the pattern.
    `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-operation-http/`. Draft PR #3311
    already edits `n26/AGENTS.md` and `n26/core/operations.py`, so
    those files keep the original wording and `n26/core/AGENTS.md`
    names the check.
48. **HTTP request in N26 operations.** Done.
    `no-operation-request` matches the identifier or attribute `request`
    in `n26/core/operations.py`. Views own the HTTP request and pass
    domain objects. `request_key` and
    `current_request_correlation()` are different names. A request
    stored on another name is outside the pattern.
    `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-operation-request/`. Draft PR
    #3311 already edits `n26/AGENTS.md` and `n26/core/operations.py`,
    and draft PR #2997 already edits
    `docs/developing-gyrinx/react.md`, so those files keep the
    original wording and `n26/core/AGENTS.md` names the check.
49. **N23 maintenance admin import of `gyrinx.maintenance.admin`.** Done.
    `lint-imports` forbids `n23.core.admin.maintenance` from importing
    `gyrinx.maintenance.admin`. That module patches `admin.site.__class__`
    on import and must run after `gyrinx.analytics.admin`. `n23.core` is
    autodiscovered first, so the import would drop the maintenance
    routes. `registry` and `views` stay allowed. `n26.maintenance` is
    already blocked: the `gyrinx` seam contract has no `ignore_imports`
    edge for `gyrinx.maintenance.admin`. A dynamic `import_module` call
    is outside the contract. Draft PR #3311 already edits `n26/AGENTS.md`,
    so that file keeps the original wording and `n23/AGENTS.md` names
    the check.
50. **Gang and campaign search helper imports.** Done.
    `no-search-module-querysets` matches a module-level import of
    `gyrinx.querysets` under `n26/core/views`, including
    `from gyrinx.querysets import search_queryset`,
    `from gyrinx import querysets`, and `import gyrinx.querysets`.
    Gang and campaign search views import that helper inside functions.
    `lint-imports` allows the
    `n26.core.views.gangs -> gyrinx.querysets` and
    `n26.core.views.campaigns -> gyrinx.querysets` edges and cannot
    see whether the import is deferred. Importing that helper inside
    a function stays allowed. The rule ignores test modules. A dynamic
    `import_module` call is outside the pattern. `npm run lint:ast`
    proves `scripts/rule_checks/examples/no-search-module-querysets/`.
    Draft PR #3311 already edits `n26/AGENTS.md` and
    `n26/core/views/campaigns.py`, and PR #4115 already edits
    `n26/core/views/gangs.py`, so those files keep the original
    wording and `n26/core/AGENTS.md` names the check.
51. **Flash messages in N26 operations.** Done.
    `no-operation-messages` matches the identifier or attribute
    `messages` in `n26/core/operations.py`, and a
    `django.contrib.messages` import, including an aliased import.
    Views own `messages.success`. Operations return domain results.
    `public_message` is a different name. Flash messages stored on
    another name are outside the pattern.
    `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-operation-messages/`. Draft PR
    #3311 already edits `n26/AGENTS.md` and `n26/core/operations.py`,
    so those files keep the original wording and `n26/core/AGENTS.md`
    names the check.
52. **Flash messages in N23 handlers.** Done.
    `no-handler-messages` matches the identifier or attribute
    `messages` under `n23/core/handlers`, and a
    `django.contrib.messages` import, including an aliased import.
    Views catch `ValidationError` and convert it to flash messages.
    Handlers return result dataclasses. `public_message` is a
    different name. Flash messages stored on another name are outside
    the pattern. `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-handler-messages/`. Current
    handlers do not import or name `messages`.
53. **Platform `notify` import in N26.** Done.
    `no-n26-notify-import` matches
    `from gyrinx.site.models import notify` in N26 non-test code,
    including an aliased import and a star import of that module.
    `n26/notifications.py` is the named exception. `lint-imports`
    already rejects that import in ordinary N26 modules. The
    changelog view's `gyrinx.site.models` ignore edge still lets
    that file import `notify`. Match the import, not the identifier
    `notify`: `n26/core/views/hire.py` and `n26/core/views/owned.py`
    use `notify=` as a boolean, and `n26/core/views/creation.py`
    binds a local flash helper to that name. The rule ignores test
    modules. A dynamic `import_module` call is outside the pattern.
    `npm run lint:ast` proves
    `scripts/rule_checks/examples/no-n26-notify-import/`. Draft PR
    #3311 already edits `n26/AGENTS.md` and `n26/notifications.py`,
    and draft PR #3306 already edits `n26/core/views/changelog.py`,
    so those files keep the original wording and
    `n26/core/AGENTS.md` names the check.
54. **Other platform notify helpers in N26.** Done.
    `no-n26-notify-import` also matches `notify_many`,
    `notify_list_owner`, `notify_campaign_arbitrator`, and
    `notify_list_changed` from `gyrinx.site.models`. Those helpers
    write the same inbox as `notify`. The changelog view's ignore
    edge still lets that file import them. `n26/notifications.py`
    remains the named exception. Current N26 non-test code does not
    import those helpers. Draft PR #3311 still edits
    `n26/AGENTS.md` and `n26/notifications.py`, and draft PR #3306
    still edits `n26/core/views/changelog.py`, so those files keep
    the original wording and `n26/core/AGENTS.md` names the check.
55. **Staff gates on N26 authoring and gallery views.** Done.
    `n26-staff-views` (`scripts/rule_checks/rules/n26_staff_views.py`)
    reads `path()` routes in `n26/urls.py` and
    `n26/designsystem/urls.py`. An `authoring/` route must wire
    `authoring_views` or `action_builder_views`, and that view must
    carry `@staff_member_required`. `preview/` must wire
    `views.preview_view`. Each gallery route must wire `views` and
    that view must carry the same decorator. An aliased import of
    `staff_member_required` stays allowed. `include()` routes are
    skipped, including the Pages editor at `authoring/pages/`.
    `authoring_views.recipes` is the named exception: it permanently
    redirects to the staff-gated cookbook page. Helper functions that
    take `request` but are not wired in `urls.py` stay outside the
    check. `--self-test` uses
    `scripts/rule_checks/examples/n26-staff-views/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `n26/**/*.py`. Draft PR #3311 already
    edits `n26/AGENTS.md`, so that file keeps the original wording
    and `n26/library/AGENTS.md` plus `n26/designsystem/AGENTS.md`
    name the check.
56. **Implicit archived filters on N26 model managers.** Done.
    `no-archived-default-manager`
    (`scripts/rule_checks/rules/no_archived_default_manager.py`) reads
    manager `get_queryset` methods under `n26/core/models/` and
    `n26/library/models/`. A default queryset that filters `archived`
    or `staged`, or that calls `unarchived()`, `live()`,
    `selectable()`, `in_packs()`, `in_default_pack()`, or
    `outside_campaign_packs()`, fails. Readers opt into
    `archived=False`. Library managers return every pack's content,
    including archived rows. Discovery surfaces still call
    `selectable()`. A narrowing helper on the manager stays allowed.
    Admin `get_queryset` methods live outside the models packages and
    are not scanned. A filter stored on another name is outside the
    check. `--self-test` uses
    `scripts/rule_checks/examples/no-archived-default-manager/`. The
    same `rule-checks` hook and ci-checks step run it. The hook's
    `files` pattern already includes `n26/**/*.py`. Draft PR #3311
    already edits `n26/AGENTS.md`, so that file keeps the original
    wording and `n26/core/models/AGENTS.md` plus
    `n26/library/models/AGENTS.md` name the check.
57. **Platform debug views 404 when DEBUG is false.** Done.
    `debug-views-404` (`scripts/rule_checks/rules/debug_views_404.py`)
    reads `path()` routes in `gyrinx/urls.py`. A `_debug/` view whose
    body does not raise `Http404` when `DEBUG` is false fails.
    `/_debug/login/` creates a staff user and starts that session.
    N23 `_debug/` routes under `n23/core/urls/` are staff production
    support tools and are not scanned. A `DEBUG` test inside a helper
    the view calls is outside the check. An aliased view import stays
    allowed. `--self-test` uses
    `scripts/rule_checks/examples/debug-views-404/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `gyrinx/**/*.py`. Open pull requests
    already edit `.agents/skills/dev-server/SKILL.md`, so that file
    keeps the original wording.
58. **Pages editor routes use the admin MFA gate.** Done.
    `pages-admin-gate` (`scripts/rule_checks/rules/pages_admin_gate.py`)
    reads `path()` routes in `gyrinx/pages/editor_urls.py` and
    `gyrinx/pages/drafts/api.py`. A route that is not wrapped in
    `admin_gated_patterns` fails. `n26-staff-views` skips the
    `authoring/pages/` include. An `include()` of the already-gated
    draft API stays outside the wrap, because `admin_gated_patterns`
    wraps `URLPattern` callbacks. An aliased `admin_gated_patterns`
    import stays allowed. `--self-test` uses
    `scripts/rule_checks/examples/pages-admin-gate/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `gyrinx/**/*.py`. Several open pull
    requests already edit `n26/urls.py`, so that file is not scanned.
59. **`/admin/doc/` uses the admin MFA gate.** Done.
    `pages-admin-gate` also reads `gyrinx/urls.py`. An `/admin/doc/`
    or admindocs include that is not wrapped in
    `admin_gated_patterns` fails. Admindocs checks only staff
    membership. The wrap sits on the included patterns, because
    `admin_gated_patterns` does not walk nested includes.
    `path("admin/", admin.site.urls)` is the admin site itself and
    is not scanned. An aliased `admin_gated_patterns` import stays
    allowed. `--self-test` uses the same
    `scripts/rule_checks/examples/pages-admin-gate/` trees. Stated
    in `docs/security-baseline.md` and
    `docs/security/data-flows/account-session.md`.
60. **TinyMCE upload requires login and POST.** Done.
    `tinymce-upload-gate`
    (`scripts/rule_checks/rules/tinymce_upload_gate.py`) reads the
    `tinymce/upload/` route in `n23/core/urls/misc.py` and
    `tinymce_upload`. The route must wire that view. The view must
    carry `@login_required` and `@require_POST`. `@csrf_exempt` on
    that view fails. CSRF stays on Django middleware.
    `@csrf_protect` is the current decorator and is not required.
    An aliased decorator import stays allowed. Pages editor uploads
    use the editor gate and are not scanned. `--self-test` uses
    `scripts/rule_checks/examples/tinymce-upload-gate/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `n23/**/*.py`. Stated in
    `docs/security/data-flows/media.md`,
    `docs/security/threats/t-03-active-upload.md`, and
    `docs/security-baseline.md`.
61. **N23 write handlers take keyword-only arguments and run atomically.** Done.
    `n23-handler-atomic`
    (`scripts/rule_checks/rules/n23_handler_atomic.py`) reads
    module-level `handle_*` functions under `n23/core/handlers`. A
    function that takes a positional argument or `*args` fails. A
    function that lacks `@transaction.atomic` fails. Helper functions
    in that package stay outside the check. `@traced` stays guidance.
    `transaction.atomic` used only as a context manager inside the
    function is outside the check. An aliased `atomic` import stays
    allowed. Test modules are ignored. `--self-test` uses
    `scripts/rule_checks/examples/n23-handler-atomic/`. The same
    `rule-checks` hook and ci-checks step run it. The hook's `files`
    pattern already includes `n23/**/*.py`. Stated in
    `.agents/skills/gyrinx-conventions/SKILL.md`,
    `n23/core/AGENTS.md`, and `n23/AGENTS.md`.
62. **Library module-level `n26.core` imports.** Done.
    `no-library-module-select-browse` now matches any module-level
    `n26.core` import under `n26/library`, except
    `n26.core.models`, `n26.core.constraints`, `n26.core.fields`,
    and `n26.core.status`. `from n26.core import models` stays
    allowed. `Status` stays allowed because library models store it
    on content rows. `browse` still reads library models at import
    time, and `select` still reads `WeaponProfile` when a lookup
    runs. Other core modules pull player-data code into the content
    package at import time. Importing those modules inside a
    function stays allowed. The rule ignores test modules. A dynamic
    `import_module` call is outside the pattern. `npm run lint:ast`
    proves `scripts/rule_checks/examples/no-library-module-select-browse/`.
    Draft PR #3311 already edits `n26/AGENTS.md`, so that file keeps
    the original wording and `n26/library/AGENTS.md` names the
    widened check.

Reactor, separately: island and tooling imports, and any change to
`check_n26_design.mjs`.

Leave these where they are: Django checks, `test_money_words.py`, both
migration commands, `check_formatter_versions.py`,
`check_core_suite_bounds.py`, query snapshots and growth tests,
`check_security_mermaid.mjs`, `check_flatpages_browser.py`, Bandit, and
`scripts/lint_templates.py` (unwired; do not give it a hook).

Out of this design: ty configuration, and any edit to product tests.
