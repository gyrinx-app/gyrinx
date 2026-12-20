#!/bin/bash
# Start the Gyrinx development environment.
#
# Handles per-worktree isolation automatically:
#   - Main worktree → gyrinx_main database, port 8000
#   - Child worktrees → forked database, deterministic port
#
# Starts Django runserver + npm watch, logs to ./logs/
#
# Usage:
#   ./scripts/dev.sh                # Normal startup; auto-provisions a
#                                   # per-worktree .venv and node_modules in
#                                   # child worktrees if missing.
#   ./scripts/dev.sh --no-watch     # Skip npm watch (CSS already built)
#   ./scripts/dev.sh --background   # Persist beyond the launching tool call
#   ./scripts/dev.sh --keep-alive   # Disable idle expiry for this launch
#   ./scripts/dev.sh --status       # Show this worktree's server and owner
#   ./scripts/dev.sh --stop         # Stop this worktree's server and watchers
#   ./scripts/dev.sh --prune        # Clean abandoned managed servers in this repo
#   ./scripts/dev.sh --setup-only   # Prepare dependencies, database and CSS,
#                                   # then exit without starting Django or
#                                   # npm run watch
#   ./scripts/dev.sh --reset-db     # Drop and re-fork the worktree database
#   ./scripts/dev.sh --reset-venv   # Rebuild the worktree's .venv from scratch
#                                   # (no-op in the main worktree)

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/lib/worktree.sh"

# Lifecycle commands must work before provisioning and after a venv is removed.
# Setup-only remains synchronous and leaves no supervisor behind.
if [ "${1:-}" = "--managed-child" ]; then
  shift
elif [[ " $* " != *" --setup-only "* ]] \
  || [[ " $* " == *" --background "* || " $* " == *" --status "* \
    || " $* " == *" --stop "* || " $* " == *" --prune "* ]]; then
  DEV_PYTHON=$(worktree_python 2>/dev/null) || DEV_PYTHON=""
  if [ -n "$DEV_PYTHON" ] \
    && "$DEV_PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 14))'; then
    exec "$DEV_PYTHON" "$SCRIPT_DIR/dev_server.py" "$@"
  fi
  # Bootstrap just the pinned interpreter, without syncing Django dependencies.
  if command -v uv >/dev/null 2>&1; then
    exec uv run --no-project --python "$(cat "$SCRIPT_DIR/../.python-version")" \
      "$SCRIPT_DIR/dev_server.py" "$@"
  fi
  echo "Python 3.14 or uv is required for dev-server lifecycle commands." >&2
  echo "Install uv, then rerun ./scripts/dev.sh." >&2
  exit 1
fi

# ---------------------------------------------------------------------------
# Parse arguments
# ---------------------------------------------------------------------------
NO_WATCH=false
RESET_DB=false
RESET_VENV=false
SETUP_ONLY=false
for arg in "$@"; do
  case "$arg" in
    --no-watch) NO_WATCH=true ;;
    --keep-alive) export GYRINX_DEV_IDLE_MINUTES=0 ;;
    --setup-only) SETUP_ONLY=true ;;
    --reset-db) RESET_DB=true ;;
    --reset-venv) RESET_VENV=true ;;
    *) echo "Unknown argument: $arg"; exit 1 ;;
  esac
done

# ---------------------------------------------------------------------------
# Resolve worktree identity
# ---------------------------------------------------------------------------
WT_ROOT=$(_worktree_root)
WT_LABEL=$(worktree_label "$WT_ROOT")
DB_NAME=$(worktree_db_name "$WT_ROOT")
DJANGO_PORT=$(worktree_port "$WT_ROOT")
IS_MAIN=$(_is_main_worktree && echo true || echo false)

export DB_NAME
export DJANGO_PORT
export DB_HOST=localhost
export DB_PORT=5432
export DB_CONFIG="$(db_config_for_local)"
export DJANGO_SETTINGS_MODULE=gyrinx.settings_dev

# Ensure Homebrew Postgres bin is on PATH (Apple Silicon or Intel layout)
PG_BIN_DIR=$(homebrew_postgres_bin)
if [ -n "$PG_BIN_DIR" ]; then
  export PATH="$PG_BIN_DIR:$PATH"
fi

MAIN_WT=$(_main_worktree)

# ---------------------------------------------------------------------------
# Provision the worktree venv
# ---------------------------------------------------------------------------
# Each worktree needs its own editable install so imports resolve to its code.
WT_VENV="${WT_ROOT}/.venv"
if [ "$WT_ROOT" != "$MAIN_WT" ] && [ "$RESET_VENV" = true ]; then
  provision_worktree_venv "$WT_ROOT" true || exit 1
else
  provision_worktree_venv "$WT_ROOT" || exit 1
fi
# Ensure existing venvs also have the activation hook; duplicate installs are skipped.
install_worktree_venv_hook "$WT_VENV/bin/activate" || true

# Activate venv — child worktree's own first, then main worktree as fallback.
VENV_PATH="${WT_ROOT}/.venv"
if [ ! -d "$VENV_PATH" ] && [ "$WT_ROOT" != "$MAIN_WT" ]; then
  VENV_PATH="${MAIN_WT}/.venv"
fi
if [ -d "$VENV_PATH" ]; then
  source "$VENV_PATH/bin/activate"
else
  echo "ERROR: No .venv found in ${WT_ROOT} or ${MAIN_WT}." >&2
  echo "Create one from the main worktree before running dev.sh:" >&2
  echo "    uv sync --locked" >&2
  exit 1
fi

# Keep npm 11 local to the child worktree when Node ships an older npm.
# The venv puts its bin directory on PATH for setup and later commands.
if [ "$WT_ROOT" != "$MAIN_WT" ] && [ "$VENV_PATH" = "$WT_VENV" ] && command -v npm >/dev/null 2>&1; then
  if [[ "$(npm --version)" != 11.* ]]; then
    echo "Installing npm 11 in $WT_VENV..."
    npm install --global --prefix "$WT_VENV" --no-fund --no-audit npm@11
    hash -r
  fi
fi

# ---------------------------------------------------------------------------
# Provision per-worktree node_modules (child worktrees only)
# ---------------------------------------------------------------------------
# The watcher needs Bootstrap SCSS from node_modules. Provision missing child
# dependencies before starting it.
if [ "$WT_ROOT" != "$MAIN_WT" ] && [ ! -d "${WT_ROOT}/node_modules" ]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "ERROR: \`npm\` is required to provision frontend deps but isn't on PATH." >&2
    echo "Install Node (e.g. via nvm) and re-run \`./scripts/dev.sh\`." >&2
    exit 1
  fi
  echo "Provisioning per-worktree node_modules at ${WT_ROOT}/node_modules..."
  (cd "$WT_ROOT" && npm install --no-fund --no-audit)
fi

# Older venv activation hooks overwrite DB_HOST. Apply the selected transport
# after activation so Django and the PostgreSQL CLI use the same connection.
export DB_HOST="${GYRINX_DB_HOST:-localhost}"
export PGHOST="$DB_HOST"

# Ensure .env exists — copy from main worktree if missing
if [ ! -f "${WT_ROOT}/.env" ] && [ "$WT_ROOT" != "$MAIN_WT" ] && [ -f "${MAIN_WT}/.env" ]; then
  echo "Copying .env from main worktree..."
  cp "${MAIN_WT}/.env" "${WT_ROOT}/.env"
fi

# ---------------------------------------------------------------------------
# Ensure PostgreSQL is running
# ---------------------------------------------------------------------------
if ! pg_isready -q 2>/dev/null; then
  if ! command -v brew >/dev/null 2>&1; then
    echo "ERROR: PostgreSQL is not running and \`brew\` isn't available." >&2
    echo "Start PostgreSQL manually and re-run \`./scripts/dev.sh\`." >&2
    exit 1
  fi
  echo "Starting PostgreSQL..."
  brew services start postgresql@16
  for i in $(seq 1 30); do
    pg_isready -q 2>/dev/null && break
    sleep 1
  done
  if ! pg_isready -q 2>/dev/null; then
    echo "ERROR: PostgreSQL failed to start."
    exit 1
  fi
fi

# ---------------------------------------------------------------------------
# Handle --reset-db
# ---------------------------------------------------------------------------
if [ "$RESET_DB" = true ]; then
  if [ "$IS_MAIN" = true ]; then
    echo "ERROR: Cannot reset the main worktree database (it's the template)."
    exit 1
  fi
  if psql -lqt | cut -d \| -f 1 | grep -w "$DB_NAME" >/dev/null; then
    echo "Dropping database '$DB_NAME'..."
    dropdb "$DB_NAME"
  fi
fi

# ---------------------------------------------------------------------------
# Ensure database exists
# ---------------------------------------------------------------------------
db_exists() {
  # Consume the full list: grep -q can SIGPIPE cut under pipefail when many
  # worktree databases exist, incorrectly reporting a present database missing.
  psql -lqt | cut -d \| -f 1 | grep -w "$1" >/dev/null
}

if ! db_exists "$DB_NAME"; then
  if [ "$IS_MAIN" = true ]; then
    echo "Creating main database '$DB_NAME'..."
    createdb -O "$(whoami)" "$DB_NAME"
  else
    # Fork from template
    if ! db_exists "gyrinx_main"; then
      echo "ERROR: Template database 'gyrinx_main' does not exist."
      echo "Run ./scripts/setup-local-postgres.sh first (from the main worktree)."
      exit 1
    fi

    echo "Forking database from gyrinx_main -> $DB_NAME..."
    # Terminate connections to the template so CREATE DATABASE ... TEMPLATE works.
    psql -d postgres -c "
      SELECT pg_terminate_backend(pid)
      FROM pg_stat_activity
      WHERE datname = 'gyrinx_main' AND pid <> pg_backend_pid();
    " >/dev/null 2>&1 || true

    createdb -T gyrinx_main -O "$(whoami)" "$DB_NAME"
    echo "Database forked successfully."
  fi
fi

# ---------------------------------------------------------------------------
# Run migrations
# ---------------------------------------------------------------------------
echo "Running migrations on '$DB_NAME'..."
set +o pipefail
manage migrate --no-input 2>&1 | grep -v "^  " | grep -v "^$"
migrate_status=${PIPESTATUS[0]}
set -o pipefail
if [ "$migrate_status" -ne 0 ]; then
  echo "ERROR: Migration failed (exit $migrate_status)."
  exit "$migrate_status"
fi

# ---------------------------------------------------------------------------
# Prepare log directory
# ---------------------------------------------------------------------------
LOG_DIR="${WT_ROOT}/logs"
mkdir -p "$LOG_DIR"

# ---------------------------------------------------------------------------
# Ensure frontend toolchain is installed and CSS is built
# ---------------------------------------------------------------------------
# The watcher rebuilds changed files, so build missing or stale CSS before
# startup. Both edition stylesheets are generated by npm run css.
CSS_FILE="${WT_ROOT}/n23/core/static/core/css/styles.css"
SCSS_DIR="${WT_ROOT}/n23/core/static/core/scss"
N26_CSS_FILE="${WT_ROOT}/n26/designsystem/static/designsystem/app.css"

# Check npm before installing dependencies, building assets or starting watchers.
if ! command -v npm >/dev/null 2>&1; then
  echo "ERROR: \`npm\` is required to install frontend deps and build CSS, but isn't on PATH." >&2
  exit 1
fi

if [ ! -d "${WT_ROOT}/node_modules" ] \
  || [ "${WT_ROOT}/package-lock.json" -nt "${WT_ROOT}/node_modules" ] \
  || [ "${WT_ROOT}/package.json" -nt "${WT_ROOT}/node_modules" ]; then
  echo "Installing npm dependencies (node_modules missing or out of date)..."
  (cd "$WT_ROOT" && npm install --no-audit --no-fund)
fi

# Tailwind must see the current Cotton recipes before its source scan.
echo "Building React islands..."
(cd "$WT_ROOT" && npm run js:dev > "$LOG_DIR/npm-js-build.log" 2>&1) || {
  tail -20 "$LOG_DIR/npm-js-build.log" >&2
  exit 1
}
echo "React ready: ${WT_ROOT}/n26/core/static/n26/react/manifest.json"

# Rebuild if styles.css is missing, older than package-lock.json (deps
# changed), or older than any source file under the scss directory (a
# `git pull` or branch switch may have updated scss without touching the
# watcher's in-memory state).
scss_changed=false
if [ -f "$CSS_FILE" ] && [ -d "$SCSS_DIR" ]; then
  if [ -n "$(find "$SCSS_DIR" -type f -newer "$CSS_FILE" -print -quit 2>/dev/null)" ]; then
    scss_changed=true
  fi
fi

# Tailwind must rebuild when scanned templates, React source or recipes change.
# Exclude the generated CSS from the freshness check.
n26_changed=false
if [ -f "$N26_CSS_FILE" ]; then
  if [ -n "$(find "${WT_ROOT}/n26" -type f \( -name '*.html' -o -name '*.css' -o -name '*.tsx' -o -name '*.ts' -o -path '*/frontend/generated/cotton.json' \) \
    ! -path "$N26_CSS_FILE" -newer "$N26_CSS_FILE" -print -quit 2>/dev/null)" ]; then
    n26_changed=true
  fi
fi

if [ ! -f "$CSS_FILE" ] \
  || [ ! -f "$N26_CSS_FILE" ] \
  || [ "${WT_ROOT}/package-lock.json" -nt "$CSS_FILE" ] \
  || [ "$scss_changed" = true ] \
  || [ "$n26_changed" = true ]; then
  echo "Building CSS (initial build)..."
  (cd "$WT_ROOT" && npm run css > "$LOG_DIR/npm-css-build.log" 2>&1) || {
    echo "ERROR: Initial CSS build failed. See $LOG_DIR/npm-css-build.log" >&2
    tail -20 "$LOG_DIR/npm-css-build.log" >&2 || true
    exit 1
  }
fi

for css in "$CSS_FILE" "$N26_CSS_FILE"; do
  if [ ! -s "$css" ]; then
    echo "ERROR: Expected CSS file is missing or empty: $css" >&2
    echo "Run \`npm install && npm run css\` from $WT_ROOT to diagnose." >&2
    exit 1
  fi
  echo "CSS ready: $css ($(wc -c < "$css" | tr -d ' ') bytes)"
done
CSS_SIZE=$(wc -c < "$CSS_FILE" | tr -d ' ')
N26_CSS_SIZE=$(wc -c < "$N26_CSS_FILE" | tr -d ' ')

if [ "$SETUP_ONLY" = true ]; then
  echo
  echo "Gyrinx worktree setup complete."
  echo "  Worktree: $WT_LABEL"
  echo "  Database: $DB_NAME"
  echo "  Start:    ./scripts/dev.sh"
  echo "  Dev URL:  http://localhost:${DJANGO_PORT}"
  exit 0
fi

# A sibling worktree can hash to this port. Record a free one before the
# server starts so the banner, the cookie name and later commands agree.
resolve_status=0
resolved_port=$(resolve_dev_port "$WT_ROOT") || resolve_status=$?
if [ "$resolve_status" -eq 10 ]; then
  exit 0
fi
if [ "$resolve_status" -ne 0 ]; then
  exit "$resolve_status"
fi
export DJANGO_PORT="$resolved_port"

# ---------------------------------------------------------------------------
# Start npm watch (background)
# ---------------------------------------------------------------------------
if [ "$NO_WATCH" = false ]; then
  echo "Starting npm watch..."
  cd "$WT_ROOT"
  npm run watch > "$LOG_DIR/npm-watch.log" 2>&1 &
  WATCH_PID=$!
  cd - >/dev/null
fi

# ---------------------------------------------------------------------------
# Startup banner
# ---------------------------------------------------------------------------
echo
echo "=========================================="
echo "  Gyrinx Dev Server"
echo "=========================================="
echo "  Worktree:  $WT_LABEL"
echo "  Database:  $DB_NAME"
echo "  URL:       http://localhost:${DJANGO_PORT}"
echo "  Logs:      ${LOG_DIR}/"
echo "  CSS file:  ${CSS_FILE} (${CSS_SIZE} bytes)"
echo "             ${N26_CSS_FILE} (${N26_CSS_SIZE} bytes)"
if [ "$NO_WATCH" = false ]; then
echo "  CSS watch: running (PID ${WATCH_PID}) → ${LOG_DIR}/npm-watch.log"
fi
echo "=========================================="
echo

# ---------------------------------------------------------------------------
# Start Django runserver (foreground)
# ---------------------------------------------------------------------------
printf '%s\n' "$DJANGO_PORT" > "$LOG_DIR/dev-ready"
export GYRINX_DEV_READY_FILE="$LOG_DIR/dev-ready"
manage runserver "0.0.0.0:${DJANGO_PORT}" 2>&1 | tee "$LOG_DIR/runserver.log"
