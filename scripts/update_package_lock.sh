#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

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

select_npm_command() {
  local required_major="$1"
  local npm_version
  if npm_version="$(npm --version 2>/dev/null)" && [[ "${npm_version%%.*}" == "$required_major" ]]; then
    npm_cmd=(npm)
  else
    npm_cmd=(npx --yes "npm@${required_major}")
  fi
}

print_cmd() {
  printf '%q' "$1"
  shift
  for arg in "$@"; do
    printf ' %q' "$arg"
  done
  printf '\n'
}

cd "$ROOT"

if [[ "$check" == "0" ]]; then
  select_npm_command 11
  install_args=(install --package-lock-only --ignore-scripts --no-audit --no-fund)
  if [[ "$dry_run" == "1" ]]; then
    print_cmd "${npm_cmd[@]}" "${install_args[@]}"
  else
    "${npm_cmd[@]}" "${install_args[@]}"
  fi
fi

# npm 11's full-tree listing can flag valid dependencies under scoped overrides.
select_npm_command 10
check_args=(ls --all --package-lock-only)
if [[ "$dry_run" == "1" ]]; then
  print_cmd "${npm_cmd[@]}" "${check_args[@]}"
elif ! "${npm_cmd[@]}" "${check_args[@]}"; then
  echo "package-lock.json does not satisfy package.json overrides." >&2
  echo "Regenerate with ./scripts/update_package_lock.sh and review the lockfile diff." >&2
  exit 1
fi
