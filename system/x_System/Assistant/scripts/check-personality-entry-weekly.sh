#!/usr/bin/env bash
# check-personality-entry-weekly.sh: did the weekly personality prompt actually post?
#
# The job's only real output is a message in the cx-chat thread "Weekly
# Personality Entry" (100000000005480014) whose first line is the marker
# WEEKLY PERSONALITY ENTRY. A prompt describing a verification check
# does not enforce it. Register the check with the runner so that
# each invocation verifies the expected marker in the destination thread.
# A successful process exit alone cannot establish delivery.
#
# Registered at job-verify.d/personality-entry-weekly so run-cron.sh applies it
# on every invocation path (schedule, weekly-catchup kickstart, manual).
#
# Modes:
#   check-personality-entry-weekly.sh          verify a marker post landed in the
#                                              last ${MAX_AGE_MIN} minutes
#   check-personality-entry-weekly.sh --stale  report if the newest marker post is
#                                              older than ${STALE_MIN}
# Exit: 0 = healthy, 1 = failed/stale (reason on stdout). Read-only on Discord.

set -euo pipefail

VAULT="__HARNESS_HOME__"
DISCORD="${VAULT}/x_System/Skills/utilities/api/discord-api/scripts"
THREAD="100000000005480014"
BOT_NAME="Harness"
MARKER="WEEKLY PERSONALITY ENTRY"

MAX_AGE_MIN="${PERSONALITY_WEEKLY_MAX_AGE_MIN:-90}"
STALE_MIN="${PERSONALITY_WEEKLY_STALE_MIN:-11520}"

MODE="${1:-verify}"

last_post_age_min() {
  /usr/bin/python3 - "$DISCORD" "$THREAD" "$BOT_NAME" "$MARKER" <<'PY'
import datetime, json, subprocess, sys

discord_dir, channel, bot, marker = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
out = subprocess.run(
    ["/usr/bin/python3", f"{discord_dir}/fetch_messages.py",
     "--channel-id", channel, "--limit", "20"],
    capture_output=True, text=True,
)
if out.returncode != 0:
    print("ERROR could not read the personality thread: "
          + (out.stderr or "")[:200].replace("\n", " "))
    sys.exit(0)
try:
    msgs = json.loads(out.stdout)
except Exception as exc:
    print(f"ERROR unparseable Discord response: {exc}")
    sys.exit(0)

now = datetime.datetime.now(datetime.timezone.utc)
for m in msgs:
    if (m.get("author") or {}).get("username") != bot:
        continue
    content = (m.get("content") or "").strip()
    if not content.upper().startswith(marker):
        continue
    ts = datetime.datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00"))
    age = (now - ts).total_seconds() / 60.0
    print(f"OK {age:.1f} {m['id']}")
    sys.exit(0)
print(f"ERROR no bot post beginning with the marker {marker!r} in the last 20 messages of the thread")
PY
}

RESULT="$(last_post_age_min)"
STATUS="${RESULT%% *}"

if [ "${STATUS}" != "OK" ]; then
  echo "FAILED: ${RESULT#ERROR }"
  exit 1
fi

AGE="$(echo "${RESULT}" | /usr/bin/awk '{print $2}')"
MSG_ID="$(echo "${RESULT}" | /usr/bin/awk '{print $3}')"

if [ "${MODE}" = "--stale" ]; then
  LIMIT="${STALE_MIN}"; LABEL="stale"
else
  LIMIT="${MAX_AGE_MIN}"; LABEL="no fresh post"
fi

if [ "$(/usr/bin/python3 -c "print(1 if float('${AGE}') > float('${LIMIT}') else 0)")" = "1" ]; then
  echo "FAILED: personality-entry-weekly ${LABEL}: newest marker post is ${AGE} minutes old (limit ${LIMIT}). Last post id ${MSG_ID}."
  exit 1
fi

echo "HEALTHY: newest personality prompt post is ${AGE} minutes old (limit ${LIMIT}), id ${MSG_ID}."
exit 0
