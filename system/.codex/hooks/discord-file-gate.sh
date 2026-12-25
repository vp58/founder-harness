#!/bin/bash
# Share the vault's Discord attachment path check.
set -uo pipefail
/bin/bash __HARNESS_HOME__/.claude/hooks/discord-file-gate.sh
status=$?
if [[ $status -eq 0 ]]; then
  exit 0
fi
if [[ $status -ne 2 ]]; then
  echo "BLOCKED: Discord attachment path check failed." >&2
fi
exit 2
