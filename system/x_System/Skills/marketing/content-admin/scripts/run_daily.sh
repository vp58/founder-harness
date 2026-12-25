#!/usr/bin/env bash
# Daily Content Admin Agent entrypoint.
# Runs deterministic cross-host discovery, self-healing control-loop auditing,
# golden checks, and premise validation FIRST in code so no agent run can skip
# or narrow them. Then hands off to run-cron.sh (subscription router, allowance
# guard, #errors alerting, completion tracking, and proof-of-work verification).
set -uo pipefail

VAULT="__HARNESS_HOME__"
HERE="$VAULT/x_System/Skills/marketing/content-admin/scripts"
STATE="$VAULT/x_System/Skills/marketing/content-admin/state"
TODAY="$(TZ=America/New_York date +%Y-%m-%d)"
RUN_DIR="$STATE/runs/$TODAY"
mkdir -p "$RUN_DIR"

PY="$HOME/.local/share/harness/venv/bin/python3"
[ -x "$PY" ] || PY="python3"

NOTE="Deterministic snapshot and control loop completed for $TODAY at $RUN_DIR."

if ! "$PY" "$HERE/collect_streams.py" --date "$TODAY" >"$RUN_DIR/collect.out" 2>"$RUN_DIR/collect.err"; then
  NOTE="COLLECTOR FAILED for $TODAY: inspect $RUN_DIR/collect.err, fix or report the exact error to #errors, and never assume streams are healthy."
elif ! "$PY" "$HERE/control_loop.py" --date "$TODAY" >"$RUN_DIR/loop.out" 2>"$RUN_DIR/loop.err"; then
  NOTE="CONTROL LOOP FAILED for $TODAY: inspect $RUN_DIR/loop.err, repair before steering any stream, and report to #errors."
fi

if ! "$PY" "$HERE/golden_check.py" >"$RUN_DIR/golden.out" 2>&1; then
  NOTE="$NOTE GOLDEN CHECK FAILED: read $RUN_DIR/golden.out and restore SKILL.md invariants before proceeding."
fi

if [ -s "$RUN_DIR/premises.json" ]; then
  if ! "$PY" "$VAULT/x_System/Scripts/premise_gate.py" check "$RUN_DIR/premises.json" >"$RUN_DIR/premise-check.out" 2>&1; then
    NOTE="$NOTE PREMISE GATE BLOCKED CANDIDATES: inspect $RUN_DIR/premise-check.out and drop blocked items."
  fi
fi

exec "$VAULT/x_System/Assistant/scripts/run-cron.sh" content-admin-daily "Read $VAULT/x_System/Skills/marketing/content-admin/SKILL.md and execute the daily orchestration run completely: Step 0 learn first (mark prior moves from live evidence, measure any due experiment with confound checks, run golden_check.py and test_content_admin_golden.py before keeping any Layer 2 to 4 edit), then Steps 1 to 4. $NOTE Read $RUN_DIR/snapshot.json and $RUN_DIR/control-loop.json. Keep unavailable analytics labeled unavailable (never zero), require owner approval for launch-video edits, follow the owner's social tracking policy, never send/publish/spend or take live pages offline without approval. If the private dashboard is configured and state changed, refresh it with scripts/render_page.py. Run owner-pages ./deploy.sh only with the owner's approval. If the owner has one concrete decision or move today, pass it through x_System/Scripts/premise_gate.py. Post only if the owner has approved posting and the specified channel is their configured destination, using only x_System/Scripts/push_gate.py post --job content-admin-daily --channel 100000000003553623; otherwise post nothing. Log under [content-admin-daily] in today's daily log, update Efforts/Tasks/Jobs/Job - content-admin-daily.md, and commit only your scoped files with [content-admin-daily]. Push only with the owner's approval."
