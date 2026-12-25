#!/usr/bin/env bash
# precompact-identity.sh
#
# Claude Code PreCompact hook. Fires right before /compact runs. Two jobs:
#
#   1. Touch a sentinel file so we can observe when the hook fired.
#   2. Emit the cx-chat listener identity verbatim on stdout, wrapped in a
#      JSON `hookSpecificOutput.additionalContext` block so Claude Code
#      injects it into the compaction summary. This guarantees the cx-chat
#      protocol survives /compact, even if the cwd CLAUDE.md mechanism is
#      somehow bypassed.
#
# Gated on cwd: only runs when the session cwd is the cx-chat-listener subdir.
# Other Claude Code sessions in the vault are unaffected.
#
# Input on stdin (JSON):
#   {
#     "session_id": "...",
#     "transcript_path": "...",
#     "cwd": "...",
#     "hook_event_name": "PreCompact",
#     "trigger": "manual" | "auto",
#     "custom_instructions": "..."
#   }
#
# Output: JSON object on stdout. Non-zero exit codes are non-fatal for
# PreCompact (Claude Code logs and continues), but we keep this script
# fail-soft anyway.

set -u

LISTENER_DIR="__HARNESS_HOME__/x_System/Assistant/cx-chat-listener"
IDENTITY_FILE="$LISTENER_DIR/CLAUDE.md"
SENTINEL="/tmp/cx-chat-precompact-marker"

# Read the input JSON from stdin so we can inspect cwd.
INPUT=$(cat)

CWD=$(printf '%s' "$INPUT" | python3 -c 'import json,sys
try:
    d=json.load(sys.stdin)
    print(d.get("cwd",""))
except Exception:
    print("")' 2>/dev/null)

# Only fire for the cx-chat listener session.
case "$CWD" in
  "$LISTENER_DIR"|"$LISTENER_DIR"/*)
    ;;
  *)
    # Not our session. Emit empty JSON and exit clean.
    printf '{}\n'
    exit 0
    ;;
esac

# Touch sentinel for observability.
date "+%Y-%m-%d %H:%M:%S %Z" > "$SENTINEL" 2>/dev/null || true

# Read identity content.
if [ ! -r "$IDENTITY_FILE" ]; then
  printf '{}\n'
  exit 0
fi

IDENTITY=$(cat "$IDENTITY_FILE")

# Emit hookSpecificOutput.additionalContext so the content rides through
# the compaction step into the post-compact context.
python3 <<PY
import json, sys
identity = open("$IDENTITY_FILE").read()
payload = {
    "hookSpecificOutput": {
        "hookEventName": "PreCompact",
        "additionalContext": (
            "CX-CHAT IDENTITY RESET (PreCompact hook): you are the cx-chat "
            "listener. Top-level posts in channel 100000000004857199 go "
            "through dispatch.py and spawn a worker via the Agent tool. "
            "Never reply inline. Full protocol below.\n\n"
            + identity
        ),
    }
}
print(json.dumps(payload))
PY

exit 0
