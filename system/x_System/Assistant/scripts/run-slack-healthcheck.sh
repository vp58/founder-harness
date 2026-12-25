#!/usr/bin/env bash
# Daily Slack token health check wrapper.
# Invoked by com.harness.slack-healthcheck LaunchAgent.
#
# Silent on success, alerts Discord #review on failure.
# Exit code propagates from the Python script (0 ok, 1 alerted, 2 alert-send-failed).
set -euo pipefail

VAULT="__HARNESS_HOME__"
LOG_DIR="${VAULT}/x_System/Assistant/logs"
mkdir -p "$LOG_DIR"
LOG="${LOG_DIR}/slack-healthcheck.log"

TS=$(date -u +%Y-%m-%dT%H:%M:%SZ)
{
  echo "[${TS}] running slack healthcheck"
  python3 "${VAULT}/x_System/Skills/utilities/api/slack-api/scripts/healthcheck.py"
  echo "[${TS}] exit=$?"
} >> "$LOG" 2>&1
