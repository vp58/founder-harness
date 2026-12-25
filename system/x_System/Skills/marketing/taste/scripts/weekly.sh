#!/bin/bash
# Weekly taste system job (Fridays 9 AM via LaunchAgent and run-cron.sh).
# Sync calibration picks, apply auto-promotions with notices, sameness alarm,
# monthly baseline flag, then score the AI judges against Owner's picks.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
python3 "$D/taste.py" health
python3 "$D/judge.py" calibrate --limit 10
