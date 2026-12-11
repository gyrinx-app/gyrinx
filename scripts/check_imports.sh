#!/usr/bin/env bash
# Check the import contracts in pyproject.toml.
# Run from the repository root; pre-commit and CI also run this check.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=lib/worktree.sh
source "${SCRIPT_DIR}/lib/worktree.sh"
PYTHON=$(worktree_python "$ROOT") || exit 1
cd "$ROOT"
exec "$(dirname "$PYTHON")/lint-imports" --no-cache "$@"
