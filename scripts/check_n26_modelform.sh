#!/usr/bin/env bash
# Reject a ModelForm under n26/core. Run from the repository root.
# Pre-commit and gyrinx/tests/test_check_n26_modelform.py run this too.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
# shellcheck source=lib/worktree.sh
source "${SCRIPT_DIR}/lib/worktree.sh"
PYTHON=$(worktree_python "$ROOT") || exit 1
cd "$ROOT"
exec "$PYTHON" scripts/check_n26_modelform.py "$@"
