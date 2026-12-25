#!/usr/bin/env bash
# run.sh: wrapper for the YourProduct Slack health check LaunchAgent.
# Posts a question to YourProduct in #product-test, waits for a reply, validates it against
# HubSpot ground truth with a subscription codex judge, and reacts thumbs-up on pass.
# Failures (no reply, not accurate, errors) exit non-zero AND post to Discord #errors.
set -uo pipefail

VAULT="__HARNESS_HOME__"
SCRIPT="${VAULT}/x_System/Skills/automations/product-healthcheck/scripts/run_healthcheck.py"

cd "${VAULT}"
# Default wait of 210s (~3.5 min) leaves comfortable headroom inside the 10-min cadence.
exec /usr/bin/python3 "${SCRIPT}" --wait-sec 210 --poll-sec 20
