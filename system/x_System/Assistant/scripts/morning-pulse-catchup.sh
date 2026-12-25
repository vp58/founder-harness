#!/usr/bin/env bash
# Existing scheduled catch-up entrypoint. Recovery follows recorded failure/effect
# evidence. This process never kills an owner or blindly repeats a partial workflow.
set -euo pipefail
umask 077
VAULT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
SCRIPTS="${VAULT}/x_System/Assistant/scripts"
STATE_DIR="${HOME}/.local/state/harness"
LOG_FILE="${VAULT}/x_System/Assistant/logs/morning-pulse-catchup.log"
# The same day as the ledger uses: the owner's time zone (owner.yaml).
export TZ="$(/usr/bin/python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import owner_settings; print(owner_settings.time_zone())' "${VAULT}/x_System/Scripts")"
TODAY="$(date '+%Y-%m-%d')"
mkdir -p "$(dirname "${LOG_FILE}")" "${STATE_DIR}"
RESULT="$(mktemp "${STATE_DIR}/.pulse-recovery.XXXXXX")"
finish_catchup() {
  local rc="$?"
  trap - EXIT
  if [ "${rc}" -ne 0 ]; then
    # The ledger claims each incident before the existing sender is invoked.
    # Unknown notification delivery is recorded separately and never retried here.
    /usr/bin/python3 "${SCRIPTS}/job_outcome.py" notify-recovery morning-pulse --date "${TODAY}" >>"${LOG_FILE}" 2>&1 || true
  fi
  rm -f "${RESULT}"
  exit "${rc}"
}
trap finish_catchup EXIT

# No missing-state initialization: absence of evidence does not authorize replay.
if ! /usr/bin/python3 "${SCRIPTS}/job_outcome.py" recovery morning-pulse --date "${TODAY}" >"${RESULT}" 2>>"${LOG_FILE}"; then
  echo "Recovery unavailable; worker not started and no process terminated." >>"${LOG_FILE}"
  exit 74
fi
cat "${RESULT}" >>"${LOG_FILE}"
ACTION="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["action"])' "${RESULT}")"
case "${ACTION}" in
  wait_for_owner)
    exit 3 ;;
  stop)
    exit 3 ;;
  reconcile_only)
    # The command returns zero only for a verified complete candidate. Shadow
    # completion remains unverified in the ledger; this is not enforcement promotion.
    /usr/bin/python3 "${SCRIPTS}/job_outcome.py" reconcile morning-pulse --date "${TODAY}" >>"${LOG_FILE}" 2>&1
    ;;
  resume_checkpoint)
    ATTEMPT="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["attempt_id"])' "${RESULT}")"
    /usr/bin/python3 "${SCRIPTS}/job_outcome.py" resume-projection "${ATTEMPT}" >>"${LOG_FILE}" 2>&1
    # Rebuilding a local view does not establish a successful job outcome.
    /usr/bin/python3 "${SCRIPTS}/job_outcome.py" reconcile morning-pulse --date "${TODAY}" >>"${LOG_FILE}" 2>&1
    ;;
  retry_unstarted|retry_partial)
    # begin rechecks under its transaction that no prior worker/effect exists
    # (retry_unstarted) or that the contract authorizes one bounded rerun of an
    # incomplete artifact with no delivery receipt (retry_partial).
    # A worker can exit early with a partly written brief. Preserve an explicit caller
    # pin; never invent a Claude override.
    echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] catch-up disposition=${ACTION}; starting a fresh morning-pulse run" >>"${LOG_FILE}"
    PROMPT="Read ${VAULT}/x_System/Skills/automations/morning-pulse/SKILL.md and execute the workflow completely."
    JOB_TRIGGER=catch-up JOB_OCCURRENCE_DATE="${TODAY}" \
      "${SCRIPTS}/run-cron.sh" morning-pulse "${PROMPT}" >>"${LOG_FILE}" 2>&1 || true
    ;;
  *)
    echo "Unknown recovery disposition; no action taken." >>"${LOG_FILE}"
    exit 74 ;;
esac

# Check the final artifact at the deadline. Whatever the ledger decided above,
# if today's brief is still not finished, tell the owner in plain words. A failure to
# deliver that note must not change this script's result.
if ! /usr/bin/python3 "${SCRIPTS}/job_outcome.py" brief "${TODAY}" >/dev/null 2>&1; then
  LAST_FAIL="$(/usr/bin/python3 "${SCRIPTS}/morning-pulse-status.py" --last-failure 2>/dev/null || echo 'unknown')"
  /usr/bin/python3 "${VAULT}/x_System/Scripts/notify.py" \
    --message "**There is no finished morning brief yet for ${TODAY}.** Last run: ${LAST_FAIL}. Ask your agent for the morning pulse, or read x_System/Assistant/logs/morning-pulse.log for the error." >>"${LOG_FILE}" 2>&1 || true
fi
