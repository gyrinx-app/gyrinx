# Useful Scripts

This document provides an overview of commonly used scripts in the Gyrinx project.

## Development Scripts

### `scripts/dev.sh`

Starts the full development environment with a single command. Handles per-worktree database isolation automatically: ensures the database exists (forking from the `gyrinx_main` template if needed), runs migrations, starts Django `runserver` and `npm run watch` for CSS rebuilds.

```bash
./scripts/dev.sh              # Normal startup
./scripts/dev.sh --background # Persistent agent preview
./scripts/dev.sh --status     # Current worktree's server, owner and ready URL
./scripts/dev.sh --stop       # Stop this worktree's server and watchers
./scripts/dev.sh --prune      # Clean abandoned managed servers across repo worktrees
./scripts/dev.sh --no-watch   # Skip CSS watcher
./scripts/dev.sh --setup-only # Prepare the worktree without starting Django or npm run watch
./scripts/dev.sh --reset-db   # Drop and re-fork the worktree database
```

The server restarts itself when it grows past 2,048 MB
(`GYRINX_DEV_MEMORY_LIMIT_MB`); run with `--noreload`, it stops there instead.
Agent previews expire after 12 hours without HTTP requests or agent tool
activity. Servers without a verified owner default to 24 hours. Django reloads preserve the idle timer
under `dev.sh`. Set `GYRINX_DEV_IDLE_MINUTES` to override the timeout or pass
`--keep-alive` at startup to disable idle expiry for that preview. Setting
either numeric limit to `0` disables that check.
`logs/runserver.log` records each restart and stop with its reason. See
`gyrinx/devserver/guard.py`.

Use `--background` for previews shared by an agent. It captures ownership before
detaching and returns while setup continues. Check `--status` until it reports
`running`, and verify the CSS build in `logs/dev-supervisor.log` before sharing
the URL. Leave it running after the agent finishes its turn.

Codex and Claude Code PostToolUse hooks refresh this worktree's
`logs/dev-heartbeat` after shell commands and edits, at most once per 15
minutes. They run locally without a model turn. Run agents from the preview's
worktree and enable the project hooks if prompted. Check the marker's
modification time to verify renewal. A heartbeat from any agent in the
worktree lets the preview survive its original owner's exit for up to 12
hours from that heartbeat. Further heartbeats extend that window. Without
one, owner exit still stops the preview, even with `--keep-alive`.

The supervisor locks each worktree against duplicate starts and stops the whole
Django and watcher process group on exit. `logs/dev-server.json` records its
owner PID, process start time, available session identifier and port. `--stop`
checks process identity before signalling. `--prune` checks registered worktrees
for abandoned servers and stale records. Both commands need permission to inspect
local processes. `.codex/cleanup.sh` stops the server before dropping databases.
Surviving group-member identities allow recovery if both the supervisor and
group leader exit. Unverified surviving groups retain their records and make
cleanup fail. Without a compatible venv, lifecycle commands use the pinned
Python through `uv run --no-project` without syncing project dependencies.

### `scripts/setup-local-postgres.sh`

One-time setup: installs PostgreSQL 16 and pgAdmin via Homebrew, initialises the database cluster with ICU collation (matching Linux/production sort behaviour), and creates the `gyrinx_main` development database. If Docker Postgres is running, it dumps and restores from it automatically.

```bash
./scripts/setup-local-postgres.sh
```

### `scripts/fmt.sh`

Formats all code in the project including Python, JavaScript, SCSS, and Django templates. HTML under `logs/` is skipped: djlint does not read `.gitignore`, so a saved HTTP capture there would otherwise be rewritten and then fail the lint check. Markdown under any `node_modules` directory is skipped too, including `tools/canvas-viewer/node_modules`: a bare `node_modules` ignore matches only the top-level directory, and markdownlint does not apply that nested `.gitignore` unless `gitignore` is enabled.

```bash
./scripts/fmt.sh
```

### `scripts/test.sh`

Thin wrapper over `pytest` against the local Postgres database. `pyproject.toml`
already enables parallel execution (`-n auto`) and `--nomigrations` via addopts,
so the bare invocation runs the full suite in parallel and rebuilds the test
DB from current model definitions on every run.

```bash
./scripts/test.sh                  # full suite, parallel
./scripts/test.sh -n 0             # serial
./scripts/test.sh n23/core/     # a directory
./scripts/test.sh -k campaign      # by name
```

### `scripts/update_package_lock.sh`

Rewrites `package-lock.json` with npm 11. Review the lockfile diff before
committing it. With `--check`, the script regenerates a temporary copy and
fails if npm changes it. CI runs the check.

```bash
./scripts/update_package_lock.sh
./scripts/update_package_lock.sh --check
```

### `scripts/check_migrations.sh`

Checks for any migration issues or conflicts.

```bash
./scripts/check_migrations.sh
```

## Database Scripts

### `scripts/cleanup-worktree-dbs.sh`

Finds and removes orphaned worktree databases (from deleted worktrees) along
with their pytest test databases. Pass `--include-tests` to also clean up
test DBs for *active* worktrees — pytest will recreate them on next run, so
this is a safe way to reclaim disk.

```bash
./scripts/cleanup-worktree-dbs.sh                   # Dry run: orphans only
./scripts/cleanup-worktree-dbs.sh --force           # Drop orphans
./scripts/cleanup-worktree-dbs.sh --include-tests   # Dry run + active test DBs
./scripts/cleanup-worktree-dbs.sh --include-tests --force
```

### `scripts/reset-migrations-to-main.sh`

Safely resets Django migration state to match the main branch. Useful when switching between branches with different migration histories.

```bash
./scripts/reset-migrations-to-main.sh
```

## Quality Assurance Scripts

### `scripts/fmt-check.sh`

Checks if code formatting is correct without making changes.

```bash
./scripts/fmt-check.sh
```

## Management Commands

These are Django management commands available through the `manage` command:

### `manage setupenv`

Sets up the development environment file (.env).

```bash
manage setupenv
```

### `manage ensuresuperuser`

Ensures a superuser exists for development.

```bash
manage ensuresuperuser
```

### `manage loaddata_overwrite`

Loads Django fixtures with overwrite capability. Run `manage migrate`
first: the fixture was dumped from production's schema, so the database
must be at least as new before loading.

```bash
manage migrate
manage loaddata_overwrite <fixture_name>
```
