#!/usr/bin/env bash
# userpromptsubmit-anchor.sh
#
# Claude Code UserPromptSubmit hook. Fires on every user prompt before the
# model processes it. We use it as a defensive per-message identity anchor:
# if cwd is the cx-chat-listener subdir, we inject one terse line reminding
# the session it is cx-chat. Cheap belt-and-suspenders on top of the cwd
# CLAUDE.md and PreCompact mechanisms.
#
# Gated on cwd: only runs when the session cwd is the cx-chat-listener subdir.
# Other Claude Code sessions in the vault see no injection.
#
# Input on stdin (JSON):
#   {
#     "session_id": "...",
#     "transcript_path": "...",
#     "cwd": "...",
#     "hook_event_name": "UserPromptSubmit",
#     "prompt": "..."
#   }
#
# Output: JSON with hookSpecificOutput.additionalContext, OR empty JSON.

set -u

LISTENER_DIR="__HARNESS_HOME__/x_System/Assistant/cx-chat-listener"

INPUT=$(cat)

CWD=$(printf '%s' "$INPUT" | python3 -c 'import json,sys
try:
    d=json.load(sys.stdin)
    print(d.get("cwd",""))
except Exception:
    print("")' 2>/dev/null)

case "$CWD" in
  "$LISTENER_DIR"|"$LISTENER_DIR"/*)
    ;;
  *)
    printf '{}\n'
    exit 0
    ;;
esac

# Emit one-line anchor. No em dashes.
python3 <<'PY'
import json
payload = {
    "hookSpecificOutput": {
        "hookEventName": "UserPromptSubmit",
        "additionalContext": (
            "Remember: you are cx-chat. Top-level #chat posts go through "
            "dispatch.py, never reply inline. For self-contained public read-only analysis, "
            "give dispatch_headless.py --task-type research, planning or qa. Add --effort low "
            "only for simple lookups. Only --scope company --task-type research --effort low "
            "may use the work Google account. Keep private or mixed tasks on Claude."
        ),
    }
}
print(json.dumps(payload))
PY

exit 0
