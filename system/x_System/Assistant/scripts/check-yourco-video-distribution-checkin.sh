#!/usr/bin/env bash
# End-asset check for yourco-video-distribution-checkin.
# The job's only output is one weekly (Monday) status post in the YourCompany Video
# Posting Project Discord thread. Exit 0 only if a bot post starting
# "**YourCompany video project" landed in that thread in the last MAX_AGE_MIN minutes.
set -euo pipefail
VAULT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
THREAD="100000000003729042"
MAX_AGE_MIN="${YOURCO_VIDEO_CHECKIN_MAX_AGE_MIN:-60}"
json="$(python3 "${VAULT}/x_System/Skills/utilities/api/discord-api/scripts/fetch_messages.py" --channel-id "${THREAD}" --limit 15)"
PYJSON="${json}" MAX_AGE_MIN="${MAX_AGE_MIN}" python3 - <<'PY'
import json, os, sys, datetime
msgs = json.loads(os.environ["PYJSON"])
cut = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=int(os.environ["MAX_AGE_MIN"]))
for m in msgs:
    if not m.get("author", {}).get("bot"):
        continue
    if not (m.get("content") or "").startswith("**YourCompany video project"):
        continue
    ts = datetime.datetime.fromisoformat(m["timestamp"])
    if ts >= cut:
        print(f"status post {m['id']} at {m['timestamp']}")
        sys.exit(0)
    print(f"latest status post is stale: {m['timestamp']}")
    sys.exit(1)
print("no status post found in the thread")
sys.exit(1)
PY
