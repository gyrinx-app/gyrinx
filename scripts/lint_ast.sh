#!/usr/bin/env bash
# Structural Python rules. The project scan skips the example fixtures;
# those files are scanned on their own so a fail/ case must match and an
# ok/ case must not.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
SG="${ROOT}/node_modules/.bin/ast-grep"
EXAMPLES="${ROOT}/scripts/rule_checks/examples"

if [[ ! -x "$SG" ]]; then
  echo "ast-grep is not installed. Run npm ci." >&2
  exit 1
fi

cd "$ROOT"

prove() {
  local expect="$1"
  local id="$2"
  local path="$3"
  local minimum="$4"
  local output status count

  set +e
  output=$("$SG" scan --filter "^${id}$" --json=compact --color=never "$path" 2>/dev/null)
  status=$?
  set -e

  count=$(printf '%s' "$output" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')
  if [[ "$expect" == "fail" ]]; then
    if [[ "$status" -ne 1 || "$count" -lt "$minimum" ]]; then
      echo "expected ${id} to report at least ${minimum} match(es) in ${path} (status ${status}, count ${count})" >&2
      "$SG" scan --filter "^${id}$" --color=never "$path" >&2 || true
      exit 1
    fi
    return
  fi
  if [[ "$status" -ne 0 || "$count" -ne 0 ]]; then
    echo "expected ${id} to accept ${path} (status ${status}, count ${count})" >&2
    "$SG" scan --filter "^${id}$" --color=never "$path" >&2 || true
    exit 1
  fi
}

prove fail no-full-clean-in-save "${EXAMPLES}/no-full-clean-in-save/fail.py" 3
prove pass no-full-clean-in-save "${EXAMPLES}/no-full-clean-in-save/ok.py" 0
prove fail no-assignment-queryset-update "${EXAMPLES}/no-assignment-queryset-update/fail.py" 7
prove pass no-assignment-queryset-update "${EXAMPLES}/no-assignment-queryset-update/ok.py" 0
prove fail no-ledger-create-outside-operation "${EXAMPLES}/no-ledger-create-outside-operation/fail.py" 7
prove pass no-ledger-create-outside-operation "${EXAMPLES}/no-ledger-create-outside-operation/ok.py" 0
prove fail no-ledger-queryset-mutate-outside-operation "${EXAMPLES}/no-ledger-queryset-mutate-outside-operation/fail.py" 9
prove pass no-ledger-queryset-mutate-outside-operation "${EXAMPLES}/no-ledger-queryset-mutate-outside-operation/ok.py" 0
prove fail no-unsafe-redirect "${EXAMPLES}/no-unsafe-redirect/fail.py" 10
prove pass no-unsafe-redirect "${EXAMPLES}/no-unsafe-redirect/ok.py" 0
prove fail no-csrf-exempt "${EXAMPLES}/no-csrf-exempt/fail.py" 7
prove pass no-csrf-exempt "${EXAMPLES}/no-csrf-exempt/ok.py" 0
prove fail no-library-module-select-browse "${EXAMPLES}/no-library-module-select-browse/fail" 10
prove pass no-library-module-select-browse "${EXAMPLES}/no-library-module-select-browse/ok" 0
prove fail no-changelog-module-site-models "${EXAMPLES}/no-changelog-module-site-models/fail" 10
prove pass no-changelog-module-site-models "${EXAMPLES}/no-changelog-module-site-models/ok" 0
prove fail no-modelobjects-manager-assignment "${EXAMPLES}/no-modelobjects-manager-assignment/fail.py" 15
prove pass no-modelobjects-manager-assignment "${EXAMPLES}/no-modelobjects-manager-assignment/ok.py" 0
prove fail no-models-runtime-library-import "${EXAMPLES}/no-models-runtime-library-import/fail" 15
prove pass no-models-runtime-library-import "${EXAMPLES}/no-models-runtime-library-import/ok" 0
prove fail no-handler-request "${EXAMPLES}/no-handler-request/fail" 12
prove pass no-handler-request "${EXAMPLES}/no-handler-request/ok" 0
prove fail no-handler-http "${EXAMPLES}/no-handler-http/fail" 23
prove pass no-handler-http "${EXAMPLES}/no-handler-http/ok" 0
prove fail no-operation-http "${EXAMPLES}/no-operation-http/fail" 23
prove pass no-operation-http "${EXAMPLES}/no-operation-http/ok" 0
prove fail no-operation-request "${EXAMPLES}/no-operation-request/fail" 12
prove pass no-operation-request "${EXAMPLES}/no-operation-request/ok" 0
prove fail no-operation-messages "${EXAMPLES}/no-operation-messages/fail" 19
prove pass no-operation-messages "${EXAMPLES}/no-operation-messages/ok" 0
prove fail no-handler-messages "${EXAMPLES}/no-handler-messages/fail" 20
prove pass no-handler-messages "${EXAMPLES}/no-handler-messages/ok" 0
prove fail no-search-module-querysets "${EXAMPLES}/no-search-module-querysets/fail" 10
prove pass no-search-module-querysets "${EXAMPLES}/no-search-module-querysets/ok" 0
prove fail no-n26-notify-import "${EXAMPLES}/no-n26-notify-import/fail" 10
prove pass no-n26-notify-import "${EXAMPLES}/no-n26-notify-import/ok" 0

"$SG" scan --color=never --globs '!scripts/rule_checks/examples/**' .
