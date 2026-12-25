#!/bin/bash
_harness=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")/../.." && pwd)
# Live page gate (P0). Fail closed. See live_page_gate_hook.py.
set -uo pipefail
HELPER="$_harness/x_System/Scripts/live_page_gate_hook.py"
"$_harness"/x_System/Scripts/hook-python -I -S "$HELPER" "$@"
status=$?
if [[ $status -eq 0 ]]; then
  exit 0
fi
if [[ $status -ne 2 ]]; then
  echo "BLOCKED: LIVE PAGE GATE hook failed before it could verify the command" >&2
fi
exit 2
