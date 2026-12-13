#!/usr/bin/env bash
#
# Check branch leaves and compatibility with the serving revision.
#
# Several leaves per app are allowed on main (see gyrinx/migration_graph.py):
# branches merge without renaming or repointing, and a generated migration
# joins the leaves. Each branch may add at most one leaf per app.
#
# Compares against origin/main unless MIGRATION_BASE says otherwise. Uses the
# worktree .venv when present so a plain git commit can run this hook.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=lib/worktree.sh
source "${SCRIPT_DIR}/lib/worktree.sh"

cd "$ROOT"
# shellcheck source=lib/untracked_migrations.sh
source "${SCRIPT_DIR}/lib/untracked_migrations.sh"
trap restore_untracked_migrations EXIT
hide_untracked_migrations "$@"

PYTHON=$(worktree_python "$ROOT") || exit 1
"$PYTHON" scripts/manage.py check_migration_conflicts --base "${MIGRATION_BASE:-origin/main}"
"$PYTHON" scripts/manage.py check_migration_safety --base "${MIGRATION_BASE:-origin/main}"
