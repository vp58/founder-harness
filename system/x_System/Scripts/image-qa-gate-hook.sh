#!/usr/bin/env bash
# image-qa-gate-hook.sh
# Claude Code PreToolUse hook for Bash tool.
# Blocks git commits and WP media uploads when image QA has not passed.
#
# Checks for /tmp/image-qa-report.json with overall: PASS and a timestamp
# within the last 30 minutes. If missing, stale, or FAIL, blocks the action.

set -euo pipefail

INPUT=$(cat)

COMMAND=$(echo "$INPUT" | python3 -c "
import sys, json
data = json.load(sys.stdin)
print(data.get('tool_input', {}).get('command', data.get('command', '')))
" 2>/dev/null || echo "")

# Only gate commands that look like image-related commits or uploads
IS_IMAGE_COMMIT=false
IS_WP_UPLOAD=false

# Check for git commits containing image files
if echo "$COMMAND" | grep -qi "git commit" && echo "$COMMAND" | grep -qiE "\.png|\.jpg|\.jpeg|images/"; then
  IS_IMAGE_COMMIT=true
fi

# Check for WP media uploads via requests.post to wp-json/wp/v2/media
if echo "$COMMAND" | grep -qi "wp-json/wp/v2/media"; then
  IS_WP_UPLOAD=true
fi

# If neither, allow
if [ "$IS_IMAGE_COMMIT" = false ] && [ "$IS_WP_UPLOAD" = false ]; then
  exit 0
fi

# --- QA gate check ---

QA_REPORT="/tmp/image-qa-report.json"

if [ ! -f "$QA_REPORT" ]; then
  echo '{"decision":"block","reason":"IMAGE QA GATE: No image QA report found at /tmp/image-qa-report.json. Run image-qa-wrapper.py --qa-only <img> (cutouts) or --qa-only --scene <img...> (full illustrated scenes) before committing/uploading images."}'
  exit 0
fi

# Check overall result and freshness
RESULT=$(python3 -c "
import json, time, os
with open('$QA_REPORT') as f:
    report = json.load(f)
overall = report.get('overall', 'UNKNOWN')
ts = report.get('timestamp', '')
# Check freshness (within last 30 minutes)
try:
    from datetime import datetime
    report_time = datetime.fromisoformat(ts)
    age_minutes = (datetime.now() - report_time).total_seconds() / 60
    fresh = age_minutes < 30
except:
    fresh = False
if overall == 'PASS' and fresh:
    print('ALLOW')
elif overall != 'PASS':
    print(f'FAIL:{overall}')
else:
    print('STALE')
" 2>/dev/null || echo "ERROR")

if [ "$RESULT" = "ALLOW" ]; then
  echo '{"decision":"allow"}'
  exit 0
elif echo "$RESULT" | grep -q "^FAIL"; then
  echo "{\"decision\":\"block\",\"reason\":\"IMAGE QA GATE: QA report shows $RESULT. Fix the image and re-run QA before committing/uploading.\"}"
  exit 0
elif [ "$RESULT" = "STALE" ]; then
  echo '{"decision":"block","reason":"IMAGE QA GATE: QA report is older than 30 minutes. Re-run QA on the current image before committing/uploading."}'
  exit 0
else
  echo '{"decision":"block","reason":"IMAGE QA GATE: Could not parse QA report. Run image-qa-wrapper.py before committing/uploading images."}'
  exit 0
fi
