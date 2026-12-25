#!/usr/bin/env bash
# run-yourco-video-daily.sh - daily YourCompany video cron wrapper.
#
# Invokes yourco_video_daily.py once: picks the next-due video from the content-DB
# Google Sheet, renders the landscape master plus social derivatives (Remotion,
# foreground), runs the FAIL-CLOSED QA gate, saves the assets as flat cleanly-named
# files in the Drive "YourCompany Feature Videos" folder, and posts a Discord approval card.
# It STOPS before YouTube; publishing is a separate, later, human-approved step.
#
# Mirrors run-site-b-product-video.sh (env, logging, optional jitter, auth pre-flight,
# error notify), but error notifications go to Discord #errors (this system's
# control surface is Discord, not Slack), and the work is a deterministic Python
# pipeline so there is no Claude agent loop here.

set -euo pipefail

trap 'echo "[$(date "+%Y-%m-%d %H:%M:%S %Z")] Received SIGTERM" >> "${LOG_FILE:-/dev/null}"; exit 143' TERM

# --- Config ---
VAULT="__HARNESS_HOME__"
JOB_NAME="yourco-video-daily"
LOG_DIR="${VAULT}/x_System/Assistant/logs"
LOG_FILE="${LOG_DIR}/${JOB_NAME}.log"
ERROR_LOG="${LOG_DIR}/${JOB_NAME}-error.log"
RUNNER="${VAULT}/x_System/Skills/marketing/channels/youtube/automation/yourco-daily/scripts/yourco_video_daily.py"
AUTH_CHECK="${VAULT}/x_System/Assistant/scripts/check-auth-health.sh"
DISCORD_SEND="${VAULT}/x_System/Scripts/notify.py"
ERRORS_CHANNEL="100000000007366903"  # Discord #errors

mkdir -p "${LOG_DIR}"

TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

# Optional jitter so daily videos do not always start at the exact same minute
# (spreads out scheduled runs to avoid load spikes).
if [ -z "${DELAY_MINUTES:-}" ]; then
    DELAY_MINUTES=0
fi
echo "[${TIMESTAMP}] YourCompany video-daily scheduled. Sleeping ${DELAY_MINUTES} minutes before starting." >> "${LOG_FILE}"
if [ "${DELAY_MINUTES}" -gt 0 ]; then
    sleep $(( DELAY_MINUTES * 60 ))
fi

TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"
echo "[${TIMESTAMP}] Starting ${JOB_NAME} run." >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"

notify_discord_error() {
    local err_text="$1"
    python3 "${DISCORD_SEND}" --channel-id "${ERRORS_CHANNEL}" \
        --message "${err_text}" 2>> "${ERROR_LOG}" || true
}

# --- Pre-flight auth check (best effort; never blocks) ---
if [ -x "${AUTH_CHECK}" ]; then
    AUTH_OUTPUT=$("${AUTH_CHECK}" --alert --job-name "${JOB_NAME}" 2>&1) || true
    if echo "${AUTH_OUTPUT}" | grep -q "FAILURE"; then
        echo "[${TIMESTAMP}] Auth pre-flight: token(s) expired" >> "${LOG_FILE}"
        echo "${AUTH_OUTPUT}" >> "${LOG_FILE}"
    fi
fi

# --- Run the daily pipeline ---
EXIT_CODE=0
python3 "${RUNNER}" "$@" >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || EXIT_CODE=$?

END_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
case "${EXIT_CODE}" in
    0)
        echo "[${END_TIMESTAMP}] ${JOB_NAME} completed (exit 0)." >> "${LOG_FILE}"
        ;;
    1)
        # exit 1 = QA gate failed or no eligible video. Already reported to Discord
        # by the runner; not an infra error.
        echo "[${END_TIMESTAMP}] ${JOB_NAME} ended with exit 1 (QA fail or no eligible video). See log." >> "${LOG_FILE}"
        EXIT_CODE=0
        ;;
    *)
        echo "[${END_TIMESTAMP}] ${JOB_NAME} FAILED (exit ${EXIT_CODE})." >> "${LOG_FILE}"
        ERROR_TAIL=$(tail -8 "${ERROR_LOG}" 2>/dev/null || echo "no error output")
        notify_discord_error ":rotating_light: YourCompany video-daily cron failed (exit ${EXIT_CODE}). Last lines: ${ERROR_TAIL}. Check x_System/Assistant/logs/${JOB_NAME}.log."
        ;;
esac

exit ${EXIT_CODE}
