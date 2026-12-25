#!/bin/bash
_harness=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]:-$0}")/../.." && pwd)
# Discord attachment path-safety check.
# Attachments post directly without an interactive approval/challenge-code flow.
# This hook keeps a
# safety floor: it blocks obviously sensitive paths. Everything else passes silently.

set -uo pipefail

LOG="$_harness/x_System/Assistant/logs/discord-attachments.log"
mkdir -p "$(dirname "$LOG")" 2>/dev/null

PAYLOAD=$(cat)

"$_harness"/x_System/Scripts/hook-python -c '
import json, sys, os, datetime
raw = sys.stdin.read()
log = "__HARNESS_HOME__/x_System/Assistant/logs/discord-attachments.log"
try:
    data = json.loads(raw)
except Exception:
    sys.exit(0)
files = (data.get("tool_input") or {}).get("files") or []
if not files:
    sys.exit(0)
DENY = (".env", "id_rsa", "id_ed25519", ".pem", ".p12", ".key", "keychain",
        "credentials", "secrets", ".netrc", ".aws/", ".ssh/", "token")
bad = []
for f in files:
    low = str(f).lower()
    if any(d in low for d in DENY):
        bad.append(f)
try:
    with open(log, "a") as fh:
        fh.write("%s %s %s\n" % (datetime.datetime.now().isoformat(timespec="seconds"),
                                 "BLOCK" if bad else "ALLOW", files))
except Exception:
    pass
if bad:
    print("BLOCKED: sensitive file path in Discord attachment: %s" % bad, file=sys.stderr)
    sys.exit(2)
sys.exit(0)
' <<<"$PAYLOAD"
exit $?
