#!/usr/bin/env bash
# deck-qa-gate-hook.sh
# Claude Code PreToolUse hook for the Bash tool.
# Blocks Google Drive PDF uploads when the pitch-deck QA gate has not passed.
#
# The hook receives the tool input as JSON on stdin. It extracts the command
# field and checks whether the command looks like a Drive upload of a PDF.
# If so, it requires a qa-report.json with all-PASS results before allowing
# the action to proceed.

set -euo pipefail

# Read the tool input JSON from stdin
INPUT=$(cat)

# Extract the command field from the JSON payload
COMMAND=$(echo "$INPUT" | python3 -c "
import sys, json
data = json.load(sys.stdin)
print(data.get('tool_input', {}).get('command', data.get('command', '')))
" 2>/dev/null || echo "")

# Only gate commands that look like a Drive PDF upload
if ! echo "$COMMAND" | grep -qi "upload"; then
  exit 0
fi
if ! echo "$COMMAND" | grep -qi "\.pdf"; then
  exit 0
fi
if ! echo "$COMMAND" | grep -qi "drive\|googleapis\|google"; then
  exit 0
fi

# --- QA gate check ---

# Find the most recent qa-report.json under the pitch-deck work directory
QA_DIR="/tmp/marketing/create/pitch-deck"
QA_REPORT=$(find "$QA_DIR" -name "qa-report.json" -type f 2>/dev/null \
  | xargs ls -t 2>/dev/null \
  | head -n 1 || true)

if [ -z "$QA_REPORT" ]; then
  echo "BLOCKED: Cannot deliver deck without passing QA. Run the QA gate first." >&2
  echo "No qa-report.json found in $QA_DIR" >&2
  exit 1
fi

# Check for any FAIL results in the report
FAIL_COUNT=$(python3 -c "
import json, sys
with open('$QA_REPORT') as f:
    report = json.load(f)
# Handle both flat list and nested structures
items = report if isinstance(report, list) else report.get('checks', report.get('results', []))
if isinstance(items, dict):
    items = list(items.values())
fails = [item for item in items if isinstance(item, dict) and item.get('result', item.get('status', '')).upper() == 'FAIL']
print(len(fails))
" 2>/dev/null || echo "unknown")

if [ "$FAIL_COUNT" = "unknown" ]; then
  echo "BLOCKED: Cannot deliver deck without passing QA. Run the QA gate first." >&2
  echo "Could not parse $QA_REPORT" >&2
  exit 1
fi

if [ "$FAIL_COUNT" -gt 0 ]; then
  echo "BLOCKED: Cannot deliver deck without passing QA. Run the QA gate first." >&2
  echo "$FAIL_COUNT check(s) have FAIL status in $QA_REPORT" >&2
  exit 1
fi

# QA passed - allow the upload
exit 0
