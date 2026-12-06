#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
check=0
dry_run=0

for arg in "$@"; do
  case "$arg" in
    --check) check=1 ;;
    --dry-run) dry_run=1 ;;
    *)
      echo "Unknown argument: $arg" >&2
      echo "Usage: ./scripts/update_package_lock.sh [--check] [--dry-run]" >&2
      exit 2
      ;;
  esac
done

cd "$ROOT"
npm_version="$(npm --version 2>/dev/null || true)"
if [[ "$npm_version" != 11.* ]]; then
  echo "npm 11 is required. Use Node.js 24, which includes npm 11." >&2
  exit 1
fi

install_args=(install --package-lock-only --ignore-scripts --no-audit --no-fund)
if [[ "$dry_run" == "1" ]]; then
  printf '%s\n' "npm ${install_args[*]}"
  exit 0
fi

if [[ "$check" == "0" ]]; then
  exec npm "${install_args[@]}"
fi

check_dir="$(mktemp -d "${TMPDIR:-/tmp}/gyrinx-package-lock.XXXXXXXX")"
trap 'rm -rf -- "$check_dir"' EXIT
cp package.json package-lock.json "$check_dir/"
if [[ -f .npmrc ]]; then
  cp .npmrc "$check_dir/"
fi

(cd -P "$check_dir" && npm "${install_args[@]}")
if ! cmp -s package-lock.json "$check_dir/package-lock.json"; then
  echo "package-lock.json is out of date." >&2
  echo "Regenerate with ./scripts/update_package_lock.sh and review the lockfile diff." >&2
  exit 1
fi
