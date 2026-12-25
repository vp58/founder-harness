#!/usr/bin/env bash
# Daily check that this computer's copy of the folder is up to date with the shared repository.
# Silent when it is, or when there is no shared repository. Otherwise it sends one alert.
set -euo pipefail

VAULT="__HARNESS_HOME__"
LOG_DIR="${VAULT}/x_System/Assistant/logs"
mkdir -p "$LOG_DIR"
LOG="${LOG_DIR}/deploy-drift-check.log"

TS=$(date -u +%Y-%m-%dT%H:%M:%SZ)
{
  echo "[${TS}] running deploy-drift-check"
  python3 "${VAULT}/x_System/Assistant/scripts/deploy-drift-check.py"
  echo "[${TS}] exit=$?"
} >> "$LOG" 2>&1
