#!/usr/bin/env bash
# Vault Python: use the vault venv when present, else Homebrew python3.
TS_PY="__HOME__/.local/share/harness/venv/bin/python3"; [ -x "$TS_PY" ] || TS_PY=/opt/homebrew/bin/python3
# Existing LaunchAgent entrypoint. The sheet-backed lifecycle owns QA and reporting.
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${PATH}"
SCRIPT="__HARNESS_HOME__/x_System/Skills/marketing/websites/site-b/scripts/site_b_alternatives_run.py"
if [ "${DRY_RUN:-0}" = "1" ]; then
  exec "$TS_PY" "${SCRIPT}" dry-run
fi
exec "$TS_PY" "${SCRIPT}" run
