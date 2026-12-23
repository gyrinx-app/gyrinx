# Gyrinx repository instructions

Gyrinx is a Django application for managing Necromunda gangs and campaigns.
N23 uses server-rendered Bootstrap pages; N26 uses Tailwind/Cotton pages with
client-rendered React islands. Django handles routing, permissions, validation
and writes.

## Instructions by directory

Read the nearest `AGENTS.md` for the files you change. These directories have
additional instructions:

- [`n23/AGENTS.md`](n23/AGENTS.md) — N23 architecture, URL-driven UI, and pack archive semantics.
- [`n23/core/AGENTS.md`](n23/core/AGENTS.md) — N23 models, views, permissions, performance, and tests.
- [`n23/core/templates/AGENTS.md`](n23/core/templates/AGENTS.md) — N23 Cotton components and template traps.
- [`n23/core/static/AGENTS.md`](n23/core/static/AGENTS.md) — N23 SCSS and JavaScript.
- [`n26/AGENTS.md`](n26/AGENTS.md) — N26 boundaries, vocabulary, design rules, and comments.
- [`n26/core/AGENTS.md`](n26/core/AGENTS.md) — N26 player-data writes, reads, UI, and tests.
- [`n26/library/AGENTS.md`](n26/library/AGENTS.md) — N26 content models, authoring, modifiers, and ingest.
- [`n26/frontend/AGENTS.md`](n26/frontend/AGENTS.md) — React island source and dependency rules.
- [`n26/designsystem/AGENTS.md`](n26/designsystem/AGENTS.md) — component gallery and demos.
- [`n26/tests/AGENTS.md`](n26/tests/AGENTS.md) — N26 test tiers, fixtures, and conventions.
- [`gyrinx/tasks/AGENTS.md`](gyrinx/tasks/AGENTS.md) — background delivery and idempotency.
- [`gyrinx/maintenance/AGENTS.md`](gyrinx/maintenance/AGENTS.md) — production repairs and backfills.
- [`gyrinx/analytics/AGENTS.md`](gyrinx/analytics/AGENTS.md) and
  [`analytics/AGENTS.md`](analytics/AGENTS.md) — application and warehouse analytics.

Reusable specialist guidance lives in [`.agents/skills/`](.agents/skills/).
Load the relevant skill before working in its area. Use `n26-feature` for the
content-driven feature workflow from context through prototype and delivery.
Use `gyrinx-conventions`
for Django and domain changes, `microcopy` for user-facing text,
`design-system` for UI, `feature-review` for changed user flows,
`design-refinement` for the final rendered design pass,
`n26-workflow-migration` when adding or changing an N26 player interaction,
and `n26-endpoint-migration` when the action saves player data. Use
`n26-react` for implementation, `sql-performance` for database-backed
pages, `worktree-db` for database lifecycle work,
`dev-server` for local browser testing, `ci-job-logs` when a GitHub Actions job
fails while the run is still going, and `canvas-viewer` for `.canvas.tsx`
artifacts when the IDE Canvas surface is unavailable. Use
`one-complete-slice` when work spans outcomes or grows beyond its original
scope, and `preview-proof` for a verified UI preview handoff.

## Working in the repository

- Use a dedicated worktree and task branch for every repository change. Reuse
  the worktree already assigned to the task. Do not edit the shared checkout or
  another task's branch.
- Store private notes, scratch analysis and handover notes outside the
  repository under `~/.local/share/gyrinx/agent-notes/<task>/`. Do not add
  private notes to the legacy `.claude/notes/` directory.
- Put requested project documentation in the relevant versioned `docs/`,
  `design/`, or script path.
- `docs/` follows Diataxis (tutorials, how-to guides, reference, explanation)
  and is published with GitBook. Add, move or delete a page together with its
  entry in `docs/SUMMARY.md`.
- Look up model definitions before using fields, choices, or relationships.
- Keep changes focused. Preserve unrelated work in a dirty checkout.

## Commands and local environment

- Start the app with `./scripts/dev.sh`. It provisions the worktree environment,
  database, migrations, frontend dependencies, initial CSS build, Django server,
  and watchers. Confirm the printed `CSS ready:` and `CSS file:` lines.
- For agent previews, use `./scripts/dev.sh --background`. Check
  `./scripts/dev.sh --status` until it reports `running`, and confirm the CSS
  lines in `logs/dev-supervisor.log` before sharing its URL. Leave a shared
  preview running after the turn. Agent previews expire after
  12 hours without requests or tool activity. Codex and Claude Code hooks
  renew a shared worktree heartbeat. Owner exit stops a preview unless it
  has a heartbeat from the last 12 hours. Use `--keep-alive` only when the
  user wants a longer review window. Servers without a verified
  owner expire after 24 idle hours by default.
- Use `./scripts/dev.sh --stop` to stop this worktree's managed server and
  `./scripts/dev.sh --prune` to clean abandoned managed servers across this
  repository's worktrees. Check ownership before stopping a preview. These
  commands need permission to inspect processes; a restricted sandbox may
  require rerunning them with the shell tool's normal approval flow. Do not
  replace ownership checks with broad `pkill` commands. `.codex/cleanup.sh`
  stops the managed server before removing this worktree's databases.
  Unverified surviving groups retain their recovery records and make cleanup
  fail. Without a compatible local interpreter, lifecycle commands use the
  pinned Python through `uv` without syncing project dependencies.
- Run Django commands with `manage`, never `python manage.py`.
- For Codex shells, run direct Python and Django commands through
  `.codex/run.sh`, for example `.codex/run.sh manage check` or
  `.codex/run.sh pytest`. After a rebase that changes `package-lock.json`,
  `n26/frontend`, Cotton templates, or icon sources, `.codex/run.sh` runs
  `npm ci` and rebuilds the ignored React manifest when they are missing or
  stale. If those sources contain Git conflict markers, `.codex/run.sh`
  skips that rebuild, names the file, and the command you asked for still
  runs. `npm run js` needs the worktree venv on PATH. Package discovery
  excludes that manifest tree, `n26/frontend/generated`, `node_modules`,
  `staticfiles`, and `logs`, so `uv sync` does not record them on the
  editable install. Do not run
  `npm audit fix` unless the task is the audit itself. Use npm 11 for frontend
  commands. It comes with Node.js 24. After editing `package.json`, regenerate
  the lockfile with `./scripts/update_package_lock.sh` and review the diff.
  CI runs the same script with `--check`. `scripts/dev.sh` and
  `scripts/fmt.sh` activate the worktree environment themselves. Pre-commit
  hook scripts find `.venv/bin/python` themselves, so a plain `git commit`
  works when PATH has no interpreter.
- Use `./scripts/test.sh` for the full suite, or build React with `npm run js`
  before direct pytest runs on a clean checkout. `pyproject.toml` already runs
  pytest with xdist and `--nomigrations`. The test database is built from the
  current models, so a migration test that needs an earlier declaration uses
  `historical_state` in `gyrinx/historical_state.py` rather than
  `django.apps.apps`.
- Run pytest via this worktree's interpreter: `.venv/bin/python -m pytest`. A
  sibling worktree's `pytest` on PATH imports that checkout's code. The root
  conftest exits if it detects that mismatch. pytest also exits when another
  pytest already holds this worktree's `logs/pytest.lock`, because both would
  share `test_<DB>_gwN`. Wait for the pid it names, then run one suite. A
  session whose tests never request the database does not create a test
  database; the autouse ContentStat seeders then leave `DB_NAME` alone, so
  those runs neither fail on an unmigrated worktree database nor write rows
  into it. Add
  `-n 0 -s <test>` when
  debugging print output, and use `-n 4` rather than saturating the shared
  Postgres lock table while another agent has a test run active. If schema
  creation then reports `out of shared memory`, wait for the other run to
  finish and rerun with `-n 4`. Each run recreates its test databases, so no
  cleanup is needed. Leave `max_locks_per_transaction` alone when the cluster
  is already tuned.
- Format with `./scripts/fmt.sh`. It skips `logs/*.html`, so an HTTP capture
  saved there is left alone. It also leaves Markdown under any `node_modules`
  directory alone, including `tools/canvas-viewer/node_modules`.
- Build SCSS with `npm run css`; never commit generated CSS under
  `n23/core/static/core/css/`.
- See [`.codex/README.md`](.codex/README.md) for worktree lifecycle and database
  isolation. Run `.codex/setup.sh` after creating a Codex worktree and
  `.codex/cleanup.sh` before deleting one.
- If `git push` is rejected with `Permission denied (publickey)`, do not change
  the remote. Codex sandboxes often have `gh` authenticated but no SSH key.
  Use `.codex/push.sh` or `.codex/run.sh git push`, which rewrite
  `git@github.com:` to HTTPS for that command only. See `.codex/README.md`.

## Development workflow

Start a dev server only for local browser testing or a requested preview.
Share its worktree-specific URL when the preview is ready.
If a page needs authentication, load the `dev-server` skill and run:

```bash
manage agent_login_url /path/to/page
# Codex shells:
.codex/run.sh manage agent_login_url /path/to/page
```

Use the printed one-click URL. Do not submit `/accounts/login/`, guess existing
credentials, reuse a person's account, or change a superuser password. Local
agent users are named `agent` or `agent-<purpose>`.

Before pushing:

1. Run `./scripts/fmt.sh`.
2. Run focused tests for the changed behaviour. For a bug fix, show that the
   regression test fails for the reported reason before the fix and passes
   after it. If you can't, explain why. Run `./scripts/test.sh` when the scope
   warrants the full suite.
3. Manually exercise non-trivial rendered or interactive changes.
4. For database-backed pages, use the `sql-performance` skill and check query
   growth with representative repeated data.
5. For changed user-facing text, use the `microcopy` skill.
6. For changes you can see, use `pr-screenshots` and attach visual evidence
   to the PR. Follow the visual evidence guidance below.

See [`docs/developing-gyrinx/testing.md`](docs/developing-gyrinx/testing.md) for
the checks required by CI. Rule checks, and how to add one:
[`docs/technical-design/rule-checks.md`](docs/technical-design/rule-checks.md).
Fix failures in the source; do not bypass static
checks or pre-commit hooks. When a GitHub Actions job fails while sibling jobs
are still running, do not wait on `gh run view --log-failed`. Load the
`ci-job-logs` skill and run `python scripts/fetch_job_logs.py` (current PR) or
pass a PR number. It reads `GET .../actions/jobs/JOB_ID/logs` and prints the
pytest `FAILURES` excerpt.

## Architecture and security

- In N23, views handle HTTP concerns, handlers own business operations, models
  own data invariants and templates receive prepared display data. Read
  [`n23/core/AGENTS.md`](n23/core/AGENTS.md) before changing these layers.
- In N26, every player-data write goes through `operation(...)`. Read
  [`n26/core/AGENTS.md`](n26/core/AGENTS.md) before changing the player-data
  pipeline.
- N23 interaction state that changes a form variant, visible section, tab, or
  choice set belongs in the URL and is rendered by the server. JavaScript may
  enhance the page, but the server must decide which fields and choices the
  form uses.
- Use React for N26 interactions and complete workflow page bodies. When
  changing an interactive task, assess migration of its reads, commands,
  confirmations and errors together. Add task-specific APIs and extract shared
  behaviour when needed. Report it as already React, migrated, or deferred
  with a concrete blocker under the [migration plan](docs/developing-gyrinx/react.md).
  Review migrated copy and comments, including copied text. Keep shareable
  state in the URL; Django retains permissions, validation and domain writes.
- Prefer existing Cotton components to hand-written framework markup. Design
  for mobile screens first, then add layouts for wider screens.
- Validate any user-provided return target with `safe_redirect`,
  `get_return_url`, or the helpers in [`gyrinx/http.py`](gyrinx/http.py).
  `no-unsafe-redirect` rejects `redirect()` or `HttpResponseRedirect()`
  when the destination is a raw `request` or `self.request` lookup on
  `GET`, `POST`, or `META`. A URL stored on another name is outside
  that check.
- A new `|safe` in a template fails the `safe` rule
  (`python scripts/rule_checks.py`). Use `safe_rich_text`, which returns a
  safe string, or leave the value auto-escaped.
- The task system may deliver a background task more than once. Any task that
  changes data must handle duplicate and concurrent runs safely.
- Python 3.14: `except E1, E2:` without parentheses is valid PEP 758. `ruff
  format` emits that form. Do not add parentheses unless the clause binds with
  `as` (`except (E1, E2) as exc`). Decline Copilot findings that call the no-`as`
  form a SyntaxError or unused import.

## Migrations and production data

- Generate migrations with `manage makemigrations <app> -n <name>`; do not type
  dependency lists by hand. The repository supports multiple migration leaves,
  so do not renumber or repoint a migration after rebasing.
- A branch adds at most one leaf per app. Run
  `manage check_migration_overlap --base origin/main` when another branch may
  touch the same schema or data.
- pre-commit runs `./scripts/check_migrations.sh --pre-commit`. It checks the
  staged tree: unstaged edits to tracked files are put aside, and untracked
  migration files are hidden for that check, then put back. An untracked
  migration for another branch does not fail this commit. Stage the
  migration with its model change. A manual `./scripts/check_migrations.sh`
  still sees untracked migration files.
- `manage prodshell` is read-only. Never work around that protection.
- Keep piped `prodshell` queries to one expression because IPython echoes
  multi-line loops unreliably. For example:
  `echo 'print(User.objects.count())' | manage prodshell`.
- Production data repair code belongs in the maintenance Backfill flow and runs
  through the task framework. Read
  [`gyrinx/maintenance/AGENTS.md`](gyrinx/maintenance/AGENTS.md) before writing
  one.
- Smoke-test migrations and data-touching work against a realistic database and
  verify affected records independently before and after the operation.

## Git and reporting

Compare a branch with `origin/main`. Fetch, then
`git diff origin/main...HEAD`, or use `gh pr diff <number>`. A local `main`
that has not been fast-forwarded makes `git diff main...HEAD` include weeks
of already-merged files. `python scripts/rule_checks.py` warns on
microcopy in files changed since `origin/main` when that ref exists.

- When authorised to merge a standalone PR into `main` opened by
  `@tgvashworth`, run `gh pr merge <number> --auto --squash` using the
  authenticated `@tgvashworth` account. Leave out `--admin` so GitHub waits
  for the required checks before merging.

For stacked PRs, prefer `gh stack` to manual merge, retarget and squash
workarounds that can cause conflicts and redundant CI runs. Inspect with
`gh stack view`; adopt existing branches in bottom-to-top order with
`gh stack init branch1 branch2`, or link existing PRs with
`gh stack link <bottom-pr> <top-pr>`. When authorised to merge, use
`gh stack merge <top-pr>` to atomically merge through the selected PR.
Branch protections, required CI and reviews still apply; do not bypass them.

Keep review fixes scoped to introduced regressions and blockers to the PR.
Track pre-existing or unrelated issues separately. Batch related fixes and
verification before pushing; avoid repeatedly expanding the task and
restarting full CI. Run the checks required for the final change.

Read [`.github/COMMIT_STYLE.md`](.github/COMMIT_STYLE.md) before committing,
creating a PR, or updating its description. Give commit and PR titles a
conventional prefix and name the affected component or path. Mark completed work
ready for review unless the user requested a draft.

Assume the technical lead has no prior context. Start with the resulting
behaviour, name the affected page, model or command, and explain internal terms
once. Include concrete verification or steps to try the change. Keep PR
descriptions factual and update screenshots when later changes make them
inaccurate.

### Visual evidence

Every draft or review-ready PR that changes rendered UI needs visible evidence in
its body, including small and copy-only changes. Use the
[`pr-screenshots`](.agents/skills/pr-screenshots/SKILL.md) skill in local and cloud
sessions. For static changes, default to matched screenshots in a Markdown table
with `Before` and `After` columns when both images are readable side by side.
Use a short video for interactions. If a capture or upload is blocked, explain
the specific limitation in the PR body and include any evidence you can publish.
