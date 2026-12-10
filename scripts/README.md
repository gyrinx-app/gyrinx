# Gyrinx Scripts

This directory contains utility scripts for development and maintenance.

## Scripts

### `screenshot.py`

Automated UI screenshot utility using Playwright for capturing views without manual intervention.

**Usage:**

```bash
# Basic usage
.codex/run.sh python scripts/screenshot.py <url_name> [options]

# Capture before/after screenshots for UI changes
.codex/run.sh python scripts/screenshot.py core:campaign --before --args <campaign_id>
.codex/run.sh python scripts/screenshot.py core:campaign --after --args <campaign_id>
.codex/run.sh python scripts/screenshot.py authoring-create --args pickable --after

# Multiple viewports
.codex/run.sh python scripts/screenshot.py core:list --viewports desktop,mobile --args <list_id>

# Specific element only
.codex/run.sh python scripts/screenshot.py core:campaign --selector ".campaign-header" --args <id>

# Check Playwright installation
.codex/run.sh python scripts/screenshot.py --check
```

**Options:**

- `url_name`: Django URL name (e.g. `core:campaign`, `authoring-create`). N26 has no URL namespace, so use the bare name; a leading `n26:` is stripped.
- `--args`: Arguments for the URL (e.g., IDs)
- `--before`: Label screenshot as 'before'
- `--after`: Label screenshot as 'after'
- `--label`: Custom label for the screenshot
- `--viewports`: Comma-separated viewports (desktop,tablet,mobile)
- `--theme`: Color scheme (light/dark, default: light)
- `--output-dir`: Output directory (default: screenshots)
- `--selector`: CSS selector for specific element
- `--no-full-page`: Capture only viewport (not full page)
- `--username`: Dedicated `agent` or `agent-<purpose>` username (default: agent)
- `--check`: Check if Playwright is installed

**Requirements:**

- Playwright is in the locked `dev` group, so `uv sync --locked` installs it. The production image installs with `--no-dev` and leaves it out.
- Run through `.codex/run.sh` so the script uses the worktree's database and port
- The named local staff user is created with password `password` and no superuser access
- The script uses your installed Google Chrome, which updates itself with browser security fixes. Without Chrome, it uses Playwright's bundled Chromium and installs it on first run.

**Output:**

- Screenshots are saved to the gitignored `screenshots/` directory
- Files are named: `<url_name>_<label>_<viewport>_<timestamp>.png`
- Latest versions: `<url_name>_<label>_<viewport>_latest.png`
- Comparison markdown is generated for before/after pairs
- The script prints the full absolute screenshot directory for linking from a local CLI

For pull-request evidence, load the `pr-screenshots` skill. Put local image paths
in a `## Screenshots` section of the PR body and upload them with GitHub CLI 2.99+:

```bash
gh pr create --body-file /tmp/pr-body.md \
  --attach screenshots/<task>/after.png
```

GitHub replaces the local Markdown path with a durable user-attachment URL. Keep
the generated image out of git and check it for private data before uploading.

### Other Scripts

- `dev.sh`: Starts the full development environment — forks the per-worktree database, runs
  migrations, and launches Django plus `npm run watch`. The single command you use day-to-day.
  Agents use `--background` so previews survive the launching tool call and stay
  available while their owner lives. Use `--status`, `--stop`, and `--prune` to
  inspect and clean managed servers. Shutdown includes all watcher descendants.
  Pass `--setup-only` to prepare a worktree without starting Django or `npm run watch`.
  See [docs/useful-scripts.md](../docs/useful-scripts.md) for the other flags.
- `setup-local-postgres.sh`: One-time machine setup. Installs PostgreSQL 16 via Homebrew (macOS),
  initialises the cluster with ICU collation, and migrates data from any pre-existing Docker
  Postgres container.
- `cleanup-worktree-dbs.sh`: Lists (or with `--force`, drops) orphaned `gyrinx_wt_*`
  databases plus their pytest `test_*` databases. Pass `--include-tests` to also clean
  test DBs for active worktrees (pytest will recreate them on next run). Run periodically
  to reclaim disk.
- `lib/worktree.sh`: Shared helpers for per-worktree database names, Django ports,
  the worktree Python interpreter used by git hook scripts, and stamped venv and
  React-asset provisioners. Sourced by `dev.sh`, `activate_venv_hook.sh`,
  `.codex/run.sh`, cleanup scripts, and pre-commit wrappers.
- `test.sh`: Thin wrapper over `pytest`. All args are passed through. Parallel execution
  (`-n auto`) is already enabled via `pyproject.toml` addopts; use `-n 0` to force serial.
- `update_package_lock.sh`: Rewrites `package-lock.json` with npm 11.
  With `--check`, the script regenerates a temporary copy and fails if npm
  changes it. CI runs the check.
- `check_migrations.sh`: Runs `makemigrations --check`. The pre-commit hook
  passes `--pre-commit`, which hides untracked migration files for the check
  and restores them afterwards. A manual run still sees those files.
- `check_core_suite_bounds.py`: CI helper. Given a collected `pytest -m core` count,
  refuses a value outside `CORE_SUITE_MIN`..`MAX` and warns when the count is
  within 50 of the max (the next core test would fail the required job).
- `fetch_job_logs.py`: Read a GitHub Actions job log while sibling jobs are still
  running. `gh run view --log-failed` waits until the whole run ends; this helper
  uses `GET .../actions/jobs/JOB_ID/logs` and prints the pytest `FAILURES`
  excerpt. `python scripts/fetch_job_logs.py` (current PR) or pass a PR number.
  Load the `ci-job-logs` skill.
- `fmt-check.sh` / `fmt.sh`: Run / apply formatting. Markdown under any
  `node_modules` directory, including `tools/canvas-viewer/node_modules`, is left
  alone.
- `manage.py`: Django management wrapper (also available as `manage` on `PATH` once the venv is
  active).
