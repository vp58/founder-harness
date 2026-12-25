#!/bin/bash
# Mid-run edit guard: bash reads a script as it runs, so an in-place edit
# can disrupt execution. The braces make bash parse the entire script first.
{
# Engine-specific worker callers must not inherit the interactive login.
set -eu
scripts="$(cd "$(dirname "$0")/.." && pwd)"
unset OPENAI_API_KEY CODEX_API_KEY
export ROUTER_BACKGROUND=1
[[ "${1:-}" == exec ]] || exit 78
python3 "$scripts/codex_allowance.py" worker-check >/dev/null || {
  echo "No eligible Codex worker; orchestration profiles are reserved." >&2
  exit 78
}
exec codex "$@"
}
exit $?
