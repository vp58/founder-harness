#!/bin/zsh
set -euo pipefail
cd __HARNESS_HOME__
OUT=$(/usr/bin/python3 x_System/Skills/content/track-performance/scripts/track_performance.py collect)
print -r -- "$OUT"
SUMMARY=$(/usr/bin/python3 - "$OUT" <<'PY'
import json,sys
x=json.loads(sys.argv[1])
print(f"Content performance collection complete. Published records: {x['published_records']}. Measurable records: {x['measurable_records']}. New snapshots: {x['new_snapshots']}. Unavailable: {x['unavailable_records']}. Failed: {x['failed_records']}.")
PY
)
/usr/bin/python3 x_System/Scripts/notify.py \
  --channel-id 100000000001057723 --message "$SUMMARY" --job-output status
