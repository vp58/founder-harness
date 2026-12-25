#!/usr/bin/env bash
# check-press-release-weekly.sh: did the weekly press release cron actually post?
#
# The job's only real output is a message in the cx-chat thread
# "PR Newswire MCP Submission Status" (100000000008591931). That post,
# and only that post, is the end asset. Verify delivery directly because
# a scheduled process can exit successfully without producing its output.
#
# Wired as JOB_VERIFY_CMD in com.harness.press-release-weekly.plist, so it
# reuses the existing proof-of-work gate in run-cron.sh rather than adding a
# second mechanism.
#
# Modes:
#   check-press-release-weekly.sh            verify a post landed in the last
#                                            ${MAX_AGE_MIN} minutes
#   check-press-release-weekly.sh --stale    watchdog: alert #errors if the last
#                                            post is older than ${STALE_MIN}
#
# Exit: 0 = healthy, 1 = failed/stale (reason on stdout)

set -euo pipefail

VAULT="__HARNESS_HOME__"
DISCORD="${VAULT}/x_System/Skills/utilities/api/discord-api/scripts"
PR_THREAD="100000000008591931"
BOT_NAME="Harness"
# The thread carries other bot posts (submission turns, cx-chat workers), so freshness
# alone can produce false positives when an unrelated post appears
# while the job is running. The weekly post must carry this exact marker.
MARKER="WEEKLY PRESS RELEASE"

# A run takes a few minutes; the gate fires right after, so the post must be fresh.
# weekly-catchup.py passes the minutes since the scheduled slot instead.
MAX_AGE_MIN="${JOB_VERIFY_SINCE_MIN:-${PR_WEEKLY_MAX_AGE_MIN:-90}}"
# Schedule is weekly. Allow one missed cycle plus slack before shouting.
STALE_MIN="${PR_WEEKLY_STALE_MIN:-11520}"

MODE="${1:-verify}"

last_post_age_min() {
  /usr/bin/python3 - "$DISCORD" "$PR_THREAD" "$BOT_NAME" "$MARKER" <<'PY'
import datetime, json, subprocess, sys

discord_dir, channel, bot, marker = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
out = subprocess.run(
    ["/usr/bin/python3", f"{discord_dir}/fetch_messages.py",
     "--channel-id", channel, "--limit", "15"],
    capture_output=True, text=True,
)
if out.returncode != 0:
    print("ERROR could not read the press release thread: "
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
    if not content:
        continue
    if marker.lower() not in content.lower():
        continue
    ts = datetime.datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00"))
    age = (now - ts).total_seconds() / 60.0
    print(f"OK {age:.1f} {m['id']}")
    sys.exit(0)
print(f"ERROR no weekly post carrying the marker {marker!r} in the last 10 messages of the thread")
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
  LIMIT="${STALE_MIN}"
  LABEL="stale"
else
  LIMIT="${MAX_AGE_MIN}"
  LABEL="no fresh post"
fi

if [ "$(/usr/bin/python3 -c "print(1 if float('${AGE}') > float('${LIMIT}') else 0)")" = "1" ]; then
  REASON="press-release-weekly ${LABEL}: newest thread post is ${AGE} minutes old (limit ${LIMIT}). Last post id ${MSG_ID}."
  echo "FAILED: ${REASON}"
  if [ "${MODE}" = "--stale" ]; then
    /usr/bin/python3 "${DISCORD}/send_message.py" \
      --channel-id errors --mention-owner \
      --message ":rotating_light: **press-release-weekly SILENT** - ${REASON} The expected weekly press release update was not found. Check ${VAULT}/x_System/Assistant/logs/press-release-weekly.log and agent-runs.jsonl (also verify that the scheduled run started)." \
      >/dev/null 2>&1 || true
  fi
  exit 1
fi

echo "HEALTHY: newest press release thread post is ${AGE} minutes old (limit ${LIMIT}), id ${MSG_ID}."
exit 0
