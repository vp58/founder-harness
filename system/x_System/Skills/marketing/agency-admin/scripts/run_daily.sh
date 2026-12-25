#!/usr/bin/env bash
# Daily agency admin. Detection runs first, in code, so no agent can skip, shorten or
# re-scope it. Then the daily agent runs through the shared cron runner (subscription
# allowance guard, logging, #errors on failure) and reads the result.
set -uo pipefail
VAULT="__HARNESS_HOME__"
HERE="$VAULT/x_System/Skills/marketing/agency-admin/scripts"
OUT="$HOME/.cache/harness/agency-admin"
umask 077
mkdir -p "$OUT"
NOTE="The detector ran just now. Its result is $OUT/latest.json."
# A source that failed, or a day that never ran, is read back to its last full read.
if ! timeout 5400 python3 "$HERE/detect_counterparties.py" --days 2 >"$OUT/latest.tmp" 2>"$OUT/latest.err" \
   || ! python3 -m json.tool "$OUT/latest.tmp" >/dev/null 2>&1; then
  NOTE="THE DETECTOR FAILED this morning: read $OUT/latest.err, fix and rerun it first, and report the failure in the post and to #errors. Never say no new agencies were found."
else
  mv "$OUT/latest.tmp" "$OUT/latest.json"
fi
python3 "$HERE/replay_check.py" >"$OUT/latest-check.json" 2>>"$OUT/latest.err" \
  || NOTE="$NOTE The answer-key check found a miss or could not run: read $OUT/latest-check.json first and settle every row marked MISSED or not judged."
exec "$VAULT/x_System/Assistant/scripts/run-cron.sh" agency-admin "Read $VAULT/x_System/Skills/marketing/agency-admin/SKILL.md and run the daily run completely: Step 0 learn first (golden check before keeping any edit), then Steps 1 to 4. $NOTE Step 1b starts from that file: settle every entry in new_not_in_register with new_this_run true, and report every item in failed_sources. Write Discord posts to a file and pass it with \"\$(cat file)\", never with backslash-n inside a quoted string. On Mondays also run the weekly rollup and rebuild the answer key (scripts/build_answer_key.py). Post to Discord thread 100000000009837002 only if Owner has a decision or card; otherwise post nothing. Log under [agency-admin] in today's daily log, commit and push with [agency-admin]."
