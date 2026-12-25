#!/usr/bin/env bash
# nightly-session-maintenance.sh - Log activity and compress context in all cx- tmux sessions
# Runs at 4:00 AM via launchd. Sends /log then /compress to each session.

set -euo pipefail

LOG_DIR="__HARNESS_HOME__/x_System/Assistant/logs"
LOG_FILE="${LOG_DIR}/nightly-session-maintenance.log"
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

mkdir -p "${LOG_DIR}"

echo "" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"
echo "[${TIMESTAMP}] Starting nightly session maintenance" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"

# Get all cx- sessions
SESSIONS=$(tmux list-sessions -F '#{session_name}' 2>/dev/null | grep '^cx-' || true)

if [ -z "${SESSIONS}" ]; then
    echo "[${TIMESTAMP}] No cx- sessions found. Skipping." >> "${LOG_FILE}"
    exit 0
fi

for SESSION in ${SESSIONS}; do
    echo "[$(date '+%H:%M:%S')] Processing ${SESSION}..." >> "${LOG_FILE}"

    # Send /log and wait for it to process
    tmux send-keys -t "${SESSION}" "/log" Enter
    sleep 60

    # Send /compact (the built-in context compression command)
    tmux send-keys -t "${SESSION}" "/compact" Enter
    sleep 30

    echo "[$(date '+%H:%M:%S')] ${SESSION} done." >> "${LOG_FILE}"
done

END_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "[${END_TIMESTAMP}] Completed nightly maintenance for: ${SESSIONS//$'\n'/, }" >> "${LOG_FILE}"
