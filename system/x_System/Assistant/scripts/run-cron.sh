#!/usr/bin/env bash
# Vault Python first: python3/pip3 resolve to the vault venv
# (~/.local/share/harness/venv), never to whichever python3 Homebrew links.
_TS_PYBIN="${HOME}/.local/share/harness/bin"
[[ -x "${_TS_PYBIN}/python3" && ":${PATH}:" != *":${_TS_PYBIN}:"* ]] && export PATH="${_TS_PYBIN}:${PATH}"
# run-cron.sh: Agent-agnostic cron wrapper for Harness LaunchAgents.
# Usage: run-cron.sh <job-name> <prompt-or-EXEC-command>
# Env:
#   PIN_AGENT  optional. If set (codex|claude|cursor), forces that agent and skips selection.
#   PREFER_AGENT optional (codex|claude). Legacy hint, subordinate to reserve order.
#              PIN_AGENT is only for jobs that must never run on
#              the other backend (a Claude-only send path, for example).
#
# Behavior:
#   - If prompt starts with "EXEC ", runs that local command directly under the
#     same logging/auth/alert wrapper.
#   - Otherwise uses the configured pin or existing codex/claude order
#   - Honors per-run rate-limit state in ~/.local/state/harness/agent-quota.json
#   - Recovery uses current failure evidence; opaque workers are never blindly replayed
#   - Hard errors stop the chain (do NOT silently fall through)
#   - Logs every run to <job>.log AND appends a structured line to agent-runs.jsonl
#   - Posts Discord #errors on hard failure and on all-agents-rate-limited

set -euo pipefail
umask 077
# Resolve from this checkout so isolated fixture tests cannot touch the live vault.
VAULT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

# Clear legacy broad MCP credentials before launching a generic agent. Explicit
# service launches acquire only their own System credential; startup reads none.
if [ -r "${VAULT}/x_System/Scripts/export-mcp-env.sh" ]; then
  # shellcheck source=/dev/null
  . "${VAULT}/x_System/Scripts/export-mcp-env.sh" 2>/dev/null || true
fi

# Trap SIGTERM so we log it cleanly instead of dying silently
interrupt_run() {
  trap '' TERM INT
  [ -z "${ACTIVE_CMD_PID:-}" ] || kill_tree "${ACTIVE_CMD_PID}" KILL
  [ -z "${ACTIVE_WD_PID:-}" ] || kill_tree "${ACTIVE_WD_PID}" KILL
  EXIT_CODE="$1"
  RECORD_REASON="interrupted"
  exit "$1"
}
trap 'interrupt_run 143' TERM
trap 'interrupt_run 130' INT

JOB_NAME="${1:?Usage: run-cron.sh <job-name> <prompt>}"
PROMPT="${2:?Usage: run-cron.sh <job-name> <prompt>}"
[[ "${JOB_NAME}" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || exit 64
# Exported so agents/claude.sh can look up the job's router scope and log the job name.
export JOB_NAME VAULT
case "${PIN_AGENT:-}" in ""|codex|claude|cursor) ;; *) echo "run-cron.sh: invalid PIN_AGENT" >&2; exit 64;; esac
case "${PREFER_AGENT:-}" in ""|codex|claude) ;; *) echo "run-cron.sh: invalid PREFER_AGENT" >&2; exit 64;; esac

SCRIPTS_DIR="${VAULT}/x_System/Assistant/scripts"
AGENTS_DIR="${SCRIPTS_DIR}/agents"
LOG_DIR="${VAULT}/x_System/Assistant/logs"
STATE_DIR="${HOME}/.local/state/harness"
QUOTA_FILE="${STATE_DIR}/agent-quota.json"
RUNS_LOG="${LOG_DIR}/agent-runs.jsonl"

# Per-run wall-clock cap. A hung agent (codex/claude stalling mid-run) must not
# run forever: it holds the per-job lock and starves the catch-up. macOS ships no
# timeout(1)/gtimeout, so we use a pure-bash watchdog (background sleep + kill).
# Default 75 min; override per-job via JOB_TIMEOUT_SECS in the plist env.
JOB_TIMEOUT_SECS="${JOB_TIMEOUT_SECS:-4500}"

# kill_tree <pid>: signal a pid and all its descendants, children first. Used by the
# watchdog so a hung agent's whole tree (run-cron child -> agent backend -> codex/
# claude) is reaped, not just the top shell.
kill_tree() {
  local top="$1" sig="${2:-TERM}"
  local kids
  kids="$(pgrep -P "${top}" 2>/dev/null || true)"
  local k
  for k in ${kids}; do kill_tree "${k}" "${sig}"; done
  kill -"${sig}" "${top}" 2>/dev/null || true
}

# run_with_timeout <secs> <cmd...>: runs cmd; if it exceeds <secs>, kills its whole
# process tree. Returns the cmd's exit code, or 124 on timeout (mirrors coreutils
# timeout). A sentinel file signals which path was taken so we don't misreport.
run_with_timeout() {
  local secs="$1"; shift
  RUN_TIMEOUT_FIRED=0
  local fired="${STATE_DIR}/.${JOB_NAME}.timedout.$$"
  rm -f "${fired}"
  "$@" &
  local cmd_pid=$!
  ACTIVE_CMD_PID="${cmd_pid}"
  ( sleep "${secs}"
    if kill -0 "${cmd_pid}" 2>/dev/null; then
      : > "${fired}"
      kill_tree "${cmd_pid}" KILL
    fi ) &
  local wd_pid=$!
  ACTIVE_WD_PID="${wd_pid}"
  local rc=0
  wait "${cmd_pid}" 2>/dev/null || rc=$?
  kill_tree "${wd_pid}" KILL
  wait "${wd_pid}" 2>/dev/null || true
  if [ -f "${fired}" ]; then rc=124; RUN_TIMEOUT_FIRED=1; rm -f "${fired}"; fi
  ACTIVE_CMD_PID=""; ACTIVE_WD_PID=""
  return "${rc}"
}

LOG_FILE="${LOG_DIR}/${JOB_NAME}.log"
ERROR_LOG="${LOG_DIR}/${JOB_NAME}-error.log"
SEND_MSG="${VAULT}/x_System/Scripts/notify.py"
AUTH_CHECK="${SCRIPTS_DIR}/check-auth-health.sh"

mkdir -p "${LOG_DIR}" "${STATE_DIR}"

# Log rotation: keep this job's logs from growing unbounded. When a log exceeds
# LOG_CAP_BYTES, gzip it to a timestamped archive and truncate the live file
# (inode preserved). Keeps the newest 2 archives per log. Runs before any write
# so the rotation cost is paid once per crossing, not per line.
LOG_CAP_BYTES=$(( 50 * 1024 * 1024 ))   # 50 MB
rotate_if_big() {
  local f="$1"
  [ -f "$f" ] || return 0
  local sz
  sz=$(/usr/bin/stat -f %z "$f" 2>/dev/null || echo 0)
  [ "$sz" -gt "$LOG_CAP_BYTES" ] || return 0
  local stamp
  stamp=$(date '+%Y%m%d-%H%M%S')
  if /usr/bin/gzip -c "$f" > "${f}.${stamp}.gz" 2>/dev/null; then
    : > "$f"
    ls -1t "${f}".*.gz 2>/dev/null | tail -n +3 | while IFS= read -r old; do rm -f "$old"; done
  fi
}
rotate_if_big "${LOG_FILE}"
rotate_if_big "${ERROR_LOG}"

# Completion admission and the one EXIT finalizer cover every execution branch.
OUTCOME_HELPER="${SCRIPTS_DIR}/job_outcome.py"
ATTEMPT_ID=""
LOCK_OWNED=0
RECORD_AGENT=none
RECORD_CODE=0
RECORD_DURATION=0
RECORD_REASON=not_started
LEGACY_RESULT=not_run
ALERT_STATUS=not_required
WORKER_STARTED=0
WORKER_TIMEOUT_FIRED=0

# Every run opens a running task
# note in Efforts/Tasks/Active before work and closes it on every exit path.
# Best-effort: a note-write failure is logged to the error log and never changes
# the job's own outcome. JOB_TASK_NOTE=0 opts a job out (vault-sync is off by
# default inside the helper because its own run would retrigger it).
TASK_LINK="${VAULT}/x_System/Skills/task-management/scripts/task_link.py"
TASK_NOTE_OPEN=0
open_task_note() {
  [ -f "${TASK_LINK}" ] || return 0
  if /usr/bin/python3 "${TASK_LINK}" job-open --job "${JOB_NAME}" \
      --owner "${JOB_TASK_OWNER:-${JOB_NAME}}" ${JOB_TASK_SOURCE_LINK:+--source-link "${JOB_TASK_SOURCE_LINK}"} \
      --attempt "${ATTEMPT_ID:-}" >>"${LOG_FILE}" 2>>"${ERROR_LOG}"; then
    TASK_NOTE_OPEN=1
  else
    echo "Task note open failed for ${JOB_NAME}; job continues." >>"${ERROR_LOG}"
  fi
}
close_task_note() {
  [ "${TASK_NOTE_OPEN}" -eq 1 ] || return 0
  TASK_NOTE_OPEN=0
  /usr/bin/python3 "${TASK_LINK}" job-close --job "${JOB_NAME}" --code "$1" \
    --reason "${RECORD_REASON:-unknown}" --owner "${JOB_TASK_OWNER:-${JOB_NAME}}" \
    --output "x_System/Assistant/logs/${JOB_NAME}.log" >>"${LOG_FILE}" 2>>"${ERROR_LOG}" \
    || echo "Task note close failed for ${JOB_NAME}." >>"${ERROR_LOG}"
}

finalize_run() {
  local rc="$?" result_file outcome_rc=0
  trap - EXIT
  if [ -n "${ATTEMPT_ID}" ]; then
    if [ "${EXIT_CODE:-${rc}}" -eq 3 ] && [ "${LEGACY_RESULT}" = not_run ] && [ "${WORKER_STARTED}" -eq 1 ]; then
      verify_outcome || true
    fi
    result_file="${STATE_DIR}/.${JOB_NAME}.outcome.$$"
    /usr/bin/python3 "${OUTCOME_HELPER}" finish "${ATTEMPT_ID}" \
      --code "${EXIT_CODE:-${rc}}" --agent "${RECORD_AGENT}" --duration "${RECORD_DURATION}" \
      --reason "${RECORD_REASON}" --legacy "${LEGACY_RESULT}" --alert "${ALERT_STATUS}" > "${result_file}" 2>>"${ERROR_LOG}" || outcome_rc=$?
    if [ "${outcome_rc}" -ne 0 ]; then
      echo "Completion state unavailable after execution; reconcile evidence before retry. Worker rc=${EXIT_CODE:-${rc}}" >> "${ERROR_LOG}"
      rc=74
    else
      /usr/bin/python3 - "${result_file}" "${RUNS_LOG}" "${TIMESTAMP:-$(date '+%Y-%m-%d %H:%M:%S %Z')}" "${RECORD_CODE}" <<'PYLOG'
import json, sys
r=json.load(open(sys.argv[1]))
r.update(ts=sys.argv[3], exit_code=int(sys.argv[4]), outcome=r['overall'])
# Keep legacy fields, but never label worker-only success as verified completion.
if r['reason'] in ('success','degraded_benign'):
    r['reason']='verified_completion' if r['overall'] in ('complete','complete_with_warnings') else 'execution_only'
with open(sys.argv[2], 'a') as f:
    f.write(json.dumps(r)+'\n')
PYLOG
      if /usr/bin/python3 - "${result_file}" <<'PYGATE'
import json, sys
r=json.load(open(sys.argv[1]))
sys.exit(0 if r['rollout']=='enforced' and r['overall'] not in ('complete','complete_with_warnings','verified_noop') else 1)
PYGATE
      then
        [ "${rc}" -ne 0 ] || rc=65
        if [ "${ALERT_STATUS}" = not_required ]; then
          post_discord_alert ":warning: **${JOB_NAME}: completion unverified** Required evidence did not pass. Reconcile the saved attempt before retrying delivery."
          /usr/bin/python3 "${OUTCOME_HELPER}" alert "${ATTEMPT_ID}" "${ALERT_STATUS}" >>"${LOG_FILE}" 2>>"${ERROR_LOG}" || true
        fi
      fi
    fi
    rm -f "${result_file}"
  fi
  # Change gate: snapshot the inputs only after a verified successful model run, so the
  # job's own edits never trigger the next run and a failed run retries next hour.
  if [ -n "${GATE_CMD:-}" ] && [ "${WORKER_STARTED}" -eq 1 ] && [ "${rc}" -eq 0 ]; then
    "${GATE_CMD}" record >>"${LOG_FILE}" 2>>"${ERROR_LOG}" \
      || echo "Change gate record failed for ${JOB_NAME}; next hour runs the model." >>"${ERROR_LOG}"
  fi
  close_task_note "${rc}"
  if [ "${LOCK_OWNED}" -eq 1 ]; then rm -rf "${LOCK_DIR}"; fi
  exit "${rc}"
}
trap finalize_run EXIT

# Pre-run change gate. An executable at
# job-gate.d/<job-name> is a cheap no-model check: exit 10 skips this invocation before
# any lock, admission, task note or model call; exit 0 runs. Any other result is a gate
# error: fail open (run the model) and alert #errors once the alert helper is defined.
# JOB_GATE_BYPASS=1 forces a run. EXEC jobs are never gated.
GATE_CMD=""
GATE_ERROR=""
GATE_REGISTRY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/job-gate.d"
if [[ "${PROMPT}" != EXEC\ * ]] && [ -x "${GATE_REGISTRY_DIR}/${JOB_NAME}" ]; then
  GATE_CMD="${GATE_REGISTRY_DIR}/${JOB_NAME}"
  GATE_RC=0
  GATE_OUT="$(run_with_timeout 60 "${GATE_CMD}" check 2>&1)" || GATE_RC=$?
  if [ "${GATE_RC}" -eq 10 ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] ${JOB_NAME} skipped by change gate, no model run: ${GATE_OUT}" >> "${LOG_FILE}"
    exit 0
  elif [ "${GATE_RC}" -ne 0 ]; then
    GATE_ERROR="exit ${GATE_RC}: $(printf '%s' "${GATE_OUT}" | tail -5)"
    echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] ${JOB_NAME} change gate error, running the model anyway: ${GATE_ERROR}" >> "${ERROR_LOG}"
  else
    echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] ${JOB_NAME} change gate: ${GATE_OUT}" >> "${LOG_FILE}"
  fi
fi

# Concurrency guard: never run two instances of the same job at once.
# Without this, a second invocation (manual kickstart, double-fire, overlap with a
# still-running prior run) silently proceeds and launchd's "replace instance on
# restart" SIGKILLs the in-flight run, leaving a half-finished job and no log line.
# macOS has no flock(1), so we use an atomic mkdir lock with a PID + stale check.
LOCK_DIR="${STATE_DIR}/${JOB_NAME}.lock.d"
if mkdir "${LOCK_DIR}" 2>/dev/null; then
  echo "$$" > "${LOCK_DIR}/pid"
else
  OLD_PID="$(cat "${LOCK_DIR}/pid" 2>/dev/null || echo '')"
  if [ -n "${OLD_PID}" ] && kill -0 "${OLD_PID}" 2>/dev/null; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] ${JOB_NAME} already running (pid ${OLD_PID}); skipping this invocation" >> "${LOG_FILE}"
    /usr/bin/python3 "${OUTCOME_HELPER}" begin "${JOB_NAME}" --skipped --pid "$$" >>"${LOG_FILE}" 2>>"${ERROR_LOG}" || true
    exit 0
  fi
  # Stale lock (holder gone): reclaim it.
  echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] ${JOB_NAME} reclaiming stale lock (old pid ${OLD_PID:-unknown})" >> "${LOG_FILE}"
  echo "$$" > "${LOCK_DIR}/pid"
fi
# Release the lock on any exit (success, error, or signal).
LOCK_OWNED=1
# Persist admission before starting any worker. No state means no migrated side effect.
ADMISSION_FILE="${STATE_DIR}/.${JOB_NAME}.admission.$$"
if ! /usr/bin/python3 "${OUTCOME_HELPER}" begin "${JOB_NAME}" \
    --mode "${JOB_MODE:-normal}" --trigger "${JOB_TRIGGER:-manual}" --pid "$$" \
    ${JOB_OCCURRENCE_DATE:+--date "${JOB_OCCURRENCE_DATE}"} >"${ADMISSION_FILE}" 2>>"${ERROR_LOG}"; then
  rm -f "${ADMISSION_FILE}"
  echo "Completion admission unavailable; worker not started." >>"${ERROR_LOG}"
  exit 74
fi
ATTEMPT_ID="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["attempt_id"])' "${ADMISSION_FILE}")"
export JOB_ATTEMPT_ID="${ATTEMPT_ID}"
export JOB_RUN_ID="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["run_id"])' "${ADMISSION_FILE}")"
export JOB_OCCURRENCE_DATE="$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["occurrence_date"])' "${ADMISSION_FILE}")"
export JOB_MODE="${JOB_MODE:-normal}"
rm -f "${ADMISSION_FILE}"
open_task_note
# Backends also receive context in the prompt if their process strips environment.
if [[ "${PROMPT}" != EXEC\ * ]]; then
  PROMPT="${PROMPT}
Completion context: JOB_ATTEMPT_ID=${JOB_ATTEMPT_ID}, JOB_RUN_ID=${JOB_RUN_ID}, JOB_OCCURRENCE_DATE=${JOB_OCCURRENCE_DATE}, JOB_MODE=${JOB_MODE}. Preserve these values when running child tools. Follow the job skill's delivery receipt instructions."
  CHECKPOINT_HELPER="${SCRIPTS_DIR}/job_checkpoint.py"
  if run_with_timeout 20 /usr/bin/python3 "${CHECKPOINT_HELPER}" enabled "${JOB_NAME}" >/dev/null 2>&1; then
    CHECKPOINT_PROMPT="$(run_with_timeout 20 /usr/bin/python3 "${CHECKPOINT_HELPER}" prompt "${JOB_NAME}" --occurrence "${JOB_OCCURRENCE_DATE}" 2>>"${ERROR_LOG}" || true)"
    [ -z "${CHECKPOINT_PROMPT}" ] || PROMPT="${PROMPT}
${CHECKPOINT_PROMPT}"
  fi
fi

# Legacy quota hints remain compatible until all shared writers are migrated.
# Unknown state is not affirmative eligibility. Direct deterministic jobs bypass this gate.
# Central subscription router (router/accounts.yaml + route.py) owns account, lane, and model choice.
if [ -n "${PIN_AGENT:-}" ]; then
  ORDER="${PIN_AGENT}"
else
  # Only interchangeable workers. Preserve hard pins and Claude-only capabilities.
  # Soft preferences cannot spend the orchestrator before another eligible worker.
  case ",${AGENT_NEEDS:-},${ROUTER_NEEDS:-}," in
    *,sends,*|*,credentials,*|*,vault_write,*) ORDER="claude" ;;
    *) ORDER="codex cursor claude" ;;
  esac
fi
ELIGIBLE=()
# Direct commands are not model prompts, but their nested workers inherit the reserve.
export ROUTER_BACKGROUND=1
export ROUTER_RUN_ID="${ROUTER_RUN_ID:-$(/usr/bin/uuidgen)}"
export JOB_NAME
POOL_ROUTER="${SCRIPTS_DIR}/../router/route.py"
if [[ "${PROMPT}" != EXEC\ * ]]; then
  POOL_RC=0
  POOL_ORDER=$(/usr/bin/python3 "${POOL_ROUTER}" worker-order --job "${JOB_NAME}" --needs "${AGENT_NEEDS:-},${ROUTER_NEEDS:-}" 2>>"${ERROR_LOG}") || POOL_RC=$?
  if [ "${POOL_RC}" -ne 0 ]; then
    END_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')
    echo "[${END_TS}] Router error: route.py worker-order exited ${POOL_RC} (see ${ERROR_LOG})" >> "${LOG_FILE}"
    post_discord_alert ":rotating_light: **Router Crash: ${JOB_NAME}**
The central subscription router crashed (exit ${POOL_RC}) while selecting a worker. This is NOT a quota skip. Check ${ERROR_LOG} for syntax or merge errors."
    write_run_record "none" 70 0 "router_error"
    exit 70
  fi
  # Intersect rather than expand: a hard pin or protected task stays restricted.
  ALLOWED=" ${ORDER} "
  if [[ "${ALLOWED}" == *" codex "* ]] && [[ "${ALLOWED}" == *" cursor "* ]]; then
    ALLOWED="${ALLOWED}agy "
  fi
  ORDER=""
  for backend in ${POOL_ORDER}; do
    case "${backend}" in codex|cursor|claude|agy) ;; *) continue ;; esac
    [[ "${ALLOWED}" == *" ${backend} "* ]] && ORDER="${ORDER:+${ORDER} }${backend}"
  done
else
  ORDER=""
fi
for agent in ${ORDER}; do
  status=$(/usr/bin/python3 "${OUTCOME_HELPER}" quota-status "${agent}" | /usr/bin/python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])') || status=unknown
  # A family-wide legacy Claude hint cannot park a different live profile.
  # worker-order and claude-chain each enforce account-specific cooldowns.
  if [ "$status" = eligible ] || { [ "$agent" = claude ] && [ "$status" = deferred ]; }; then
    ELIGIBLE+=("$agent")
  fi
done

# Logging header
TIMESTAMP="$(date '+%Y-%m-%d %H:%M:%S %Z')"
{
  echo ""
  echo "========================================"
  echo "[${TIMESTAMP}] Starting ${JOB_NAME}"
  echo "  Order:    ${ORDER}"
  echo "  Eligible: ${ELIGIBLE[*]:-<none>}"
  [ -n "${PIN_AGENT:-}" ] && echo "  PIN_AGENT=${PIN_AGENT}"
  [ -n "${PREFER_AGENT:-}" ] && echo "  PREFER_AGENT=${PREFER_AGENT}"
  echo "========================================"
} >> "${LOG_FILE}"

# Append a JSONL run record
write_run_record() {
  local agent="$1" code="$2" duration_ms="$3" reason="$4"
  RECORD_AGENT="${agent}"
  RECORD_CODE="${code}"
  RECORD_DURATION="${duration_ms}"
  RECORD_REASON="${reason}"
}

# Shared quota compatibility and failure handling. Never classify historic output.
clear_rate_limit() {
  /usr/bin/python3 "${OUTCOME_HELPER}" quota-result "$1" --code 0 >>"${LOG_FILE}" 2>>"${ERROR_LOG}" || true
}
start_worker() {
  if ! /usr/bin/python3 "${OUTCOME_HELPER}" worker-start "${ATTEMPT_ID}" "$1" >/dev/null 2>>"${ERROR_LOG}"; then
    EXIT_CODE=74
    RECORD_REASON=state_unavailable
    exit 74
  fi
  WORKER_STARTED=1
}
record_worker_failure() {
  local watchdog_args=()
  [ "${WORKER_TIMEOUT_FIRED}" -ne 1 ] || watchdog_args=(--watchdog)
  /usr/bin/python3 "${OUTCOME_HELPER}" failure "${ATTEMPT_ID}" --code "$1" --backend "$2" --stderr-file "$3" \
    ${watchdog_args[@]+"${watchdog_args[@]}"} >>"${LOG_FILE}" 2>>"${ERROR_LOG}" || return 74
}

# verify_outcome: post-run proof-of-work gate.
#
# An agentic CLI can exit 0 whenever the model
# produces a final message, INCLUDING when that message says "I could not complete the
# run-cron.sh once trusted the exit code, recorded reason=success, stamped the success
# heartbeat, and never alerted. Partial runs looked perfect in every log.
#
# So a zero exit is now necessary but NOT sufficient. A job may declare JOB_VERIFY_CMD in
# its plist: a command that inspects the job's REAL END ASSET and exits 0 only if the work
# actually landed. If it fails, the run is converted from success to failure, alerted to
# #errors, and the success heartbeat is NOT stamped. Jobs without JOB_VERIFY_CMD are
# checked by the completion finalizer as unverified during migration.
#
# The check must be on the artifact, never on the agent's own self-report: the agent's
# self-report alone cannot establish completion.
# JOB_VERIFY_CMD may be set only in the calling plist's environment.
# Apply the same verification gate to alternate invocation paths,
# including catch-up and manual runs, to prevent an empty final artifact
# from being logged as reason=success. Verification also has a
# per-job registry: an executable at job-verify.d/<job-name> is used whenever the env
# var is unset, so every invocation path of a registered job gets the same gate.
VERIFY_OUTPUT=""
VERIFY_REGISTRY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/job-verify.d"
verify_outcome() {
  local cmd="${JOB_VERIFY_CMD:-}"
  if [ -z "${cmd}" ] && [ -x "${VERIFY_REGISTRY_DIR}/${JOB_NAME}" ]; then
    cmd="${VERIFY_REGISTRY_DIR}/${JOB_NAME}"
  fi
  [ -n "${cmd}" ] || { LEGACY_RESULT=not_run; return 0; }
  # Task Helper's exact source check belongs to the finalizer, once per attempt.
  # Arbitrary additional commands retain their arguments and run exactly once.
  if [ "${JOB_NAME}" = task-helper ] && { [ "${cmd}" = "${VERIFY_REGISTRY_DIR}/task-helper" ] || [ "${cmd}" = "${SCRIPTS_DIR}/check-task-helper.sh" ]; }; then
    LEGACY_RESULT=not_run
    return 0
  fi
  JOB_VERIFY_CMD="${cmd}"   # so downstream log lines reflect the effective gate
  local verify_rc=0 verify_capture
  verify_capture="$(mktemp "${STATE_DIR}/.${JOB_NAME}.verify.XXXXXX")"
  run_with_timeout "${JOB_VERIFY_TIMEOUT_SECS:-120}" /bin/bash -lc "${cmd}" >"${verify_capture}" 2>&1 || verify_rc=$?
  VERIFY_OUTPUT="$(cat "${verify_capture}")"
  rm -f "${verify_capture}"
  if [ "${verify_rc}" -eq 0 ]; then LEGACY_RESULT=passed; return 0; fi
  LEGACY_RESULT=failed
  [ "${verify_rc}" -ne 124 ] || LEGACY_RESULT=unavailable
  return 1
}

# Check Discord-alert helper presence (don't fail if missing)
post_discord_alert() {
  local message="$1"
  # Throttle repeated alerts from frequently scheduled jobs.
  # An alert identical (numbers aside) to one this job
  # already posted inside the repeat window is counted, not posted; the next post says how
  # many were held. alert_throttle.py fails open: any doubt posts, and a new error text
  # always posts at once. A held repeat keeps ALERT_STATUS=sent: its alert is live in #errors.
  local throttle="${SCRIPTS_DIR}/alert_throttle.py" verdict="" note=""
  if [ -f "${throttle}" ]; then
    verdict=$(printf '%s' "${message}" | /usr/bin/python3 "${throttle}" check --job "${JOB_NAME}" 2>>"${ERROR_LOG}") || verdict=""
    note=$(printf '%s\n' "${verdict}" | sed -n '2p')
    verdict=$(printf '%s\n' "${verdict}" | sed -n '1p')
    if [ "${verdict}" = hold ]; then
      echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] Alert held: identical to one already posted inside the repeat window" >> "${LOG_FILE}"
      ALERT_STATUS=sent
      return 0
    fi
  fi
  local outgoing="${message}"
  [ -z "${note}" ] || outgoing="${message}
${note}"
  if [ -x "${SEND_MSG}" ] || [ -f "${SEND_MSG}" ]; then
    if run_with_timeout 45 /usr/bin/python3 "${SEND_MSG}" \
      --channel-id errors \
      --mention-owner \
      --message "${outgoing}" 2>>"${ERROR_LOG}"; then
      ALERT_STATUS=sent
      [ ! -f "${throttle}" ] || printf '%s' "${message}" | /usr/bin/python3 "${throttle}" posted --job "${JOB_NAME}" 2>>"${ERROR_LOG}" || true
    else
      ALERT_STATUS=failed
    fi
  else
    ALERT_STATUS=unavailable
  fi
}

# Change gate error (set above, before the alert helper existed): the model runs anyway,
# but the broken gate is surfaced. Keep the finalizer's alert slot untouched.
if [ -n "${GATE_ERROR}" ]; then
  PRIOR_ALERT_STATUS="${ALERT_STATUS}"
  post_discord_alert ":warning: **Change Gate Error: ${JOB_NAME}**
**Time:** $(date '+%Y-%m-%d %H:%M:%S %Z')
The cheap pre-run check failed, so the model is running this hour anyway (fail open).
\`\`\`
${GATE_ERROR}
\`\`\`
Gate: \`x_System/Assistant/scripts/job-gate.d/${JOB_NAME}\`"
  ALERT_STATUS="${PRIOR_ALERT_STATUS}"
fi

# All-rate-limited bail-out. This gate applies ONLY to LLM-agent crons (which need
# codex/claude to do their work). A deterministic "EXEC ..." direct command (e.g.
# the inbox-triage runner) does NOT depend on an LLM agent being reachable, so it
# must NEVER be skipped by agent rate-limit state. By policy, triage must never
# be paused or disrupted: a rate-limit is not allowed to be a global
# off-switch for a deterministic EXEC job. Such jobs fall through to the EXEC
# branch below and always run.
if [ "${#ELIGIBLE[@]}" -eq 0 ] && [[ "${PROMPT}" != EXEC\ * ]]; then
  END_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')
  echo "[${END_TS}] No eligible backend: quota deferred or availability unverified" >> "${LOG_FILE}"
  post_discord_alert ":warning: **Cron Skipped: ${JOB_NAME}**
No eligible backend. Quota is deferred or state is unverified. The next scheduled invocation will reassess eligibility."
  write_run_record "none" 78 0 "all_agents_rate_limited"
  exit 78
fi

# Auth pre-flight (kept from previous wrapper)
if [ -x "${AUTH_CHECK}" ]; then
  AUTH_OUTPUT=$("${AUTH_CHECK}" --alert --job-name "${JOB_NAME}" 2>&1) || true
  if echo "${AUTH_OUTPUT}" | /usr/bin/grep -q "FAILURE"; then
    echo "[${TIMESTAMP}] Auth pre-flight returned a diagnostic; source-specific evidence is required" >> "${LOG_FILE}"
    echo "${AUTH_OUTPUT}" >> "${LOG_FILE}"
  fi
fi

# Direct local command mode for deterministic crons that should not depend on
# an LLM session being reachable. The plist still uses this canonical wrapper,
# so logging, auth pre-flight, run records, and failure alerts stay consistent.
if [[ "${PROMPT}" == EXEC\ * ]]; then
  COMMAND="${PROMPT#EXEC }"
  START_EPOCH=$(date +%s)
  echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] Invoking agent=direct command=${COMMAND}" >> "${LOG_FILE}"
  RUN_OUTPUT=$(mktemp "${STATE_DIR}/.${JOB_NAME}-direct-XXXXXX")
  # Capture THIS run's stderr to its own fresh file so a failure alert quotes the
  # ACTUAL current error, not whatever was last left in the shared ERROR_LOG. That
  # shared log is appended only when a run writes stderr, so for a job that reports
  # on stdout (the inbox-triage runner) it went stale for months and alerts quoted
  # unrelated output. We still append this run's stderr to ERROR_LOG for history.
  RUN_ERR=$(mktemp "${STATE_DIR}/.${JOB_NAME}-direct-err-XXXXXX")
  EXIT_CODE=0
  run_direct() { cd "${VAULT}"; /bin/bash -lc "${COMMAND}"; }
  start_worker direct
  run_with_timeout "${JOB_TIMEOUT_SECS}" run_direct > "${RUN_OUTPUT}" 2>"${RUN_ERR}" || EXIT_CODE=$?
  # Snapshot before alert/verifier calls reuse the timeout helper.
  WORKER_TIMEOUT_FIRED="${RUN_TIMEOUT_FIRED}"
  cat "${RUN_OUTPUT}" >> "${LOG_FILE}"
  cat "${RUN_ERR}" >> "${ERROR_LOG}"
  if [ "${EXIT_CODE}" -ne 0 ] && [ "${EXIT_CODE}" -ne 3 ]; then
    record_worker_failure "${EXIT_CODE}" direct "${RUN_ERR}" || { EXIT_CODE=74; exit 74; }
  fi

  # Sanitize error tail before Discord #errors alerts: collapse raw tracebacks/JSON,
  # strip local __HOME__ paths, and never return a blank block. Full output stays in logs.
  sanitize_alert_tail() {
    /usr/bin/python3 -c '
import json, re, sys
raw = sys.stdin.read().strip()
if not raw:
    print("No error output captured")
    raise SystemExit(0)
lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
if any(ln.startswith("Traceback (most recent call last)") for ln in lines):
    non_frame = [ln for ln in lines if not ln.startswith(("Traceback ", "File "))]
    lines = non_frame[-3:] if non_frame else [lines[-1]]
joined = "\n".join(lines)
if joined.startswith("{") or joined.startswith("["):
    try:
        obj = json.loads(joined)
        if isinstance(obj, dict):
            summary = ", ".join(f"{k}={obj[k]}" for k in list(obj.keys())[:5])
            joined = f"JSON error payload ({summary[:240]})"
    except Exception:
        pass
joined = re.sub(r"/Users/[^/\s\"'\''`,;)]+/Harness/", "", joined)
joined = re.sub(r"/Users/[^\s\"'\''`,;)]+", "<local-path>", joined)
out = "\n".join(joined.splitlines()[-6:]).strip()
print(out[:600] if out else "No error output captured")
' 2>/dev/null || echo "No error output captured"
  }

  # Alert tail from THIS run's real output: prefer fresh stderr, fall back to
  # stdout, so a Cron Failure alert body is always current and actionable.
  direct_run_tail() {
    if [ -s "${RUN_ERR}" ]; then
      /usr/bin/tail -12 "${RUN_ERR}" 2>/dev/null | sanitize_alert_tail
    elif [ -s "${RUN_OUTPUT}" ]; then
      /usr/bin/tail -12 "${RUN_OUTPUT}" 2>/dev/null | sanitize_alert_tail
    else
      echo "No error output captured"
    fi
  }
  if [ ${EXIT_CODE} -eq 124 ] && [ "${WORKER_TIMEOUT_FIRED}" -eq 1 ]; then
    END_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')
    echo "[${END_TS}] TIMEOUT ${JOB_NAME} agent=direct after ${JOB_TIMEOUT_SECS}s; tree killed" >> "${LOG_FILE}"
    write_run_record "direct" 124 $(( JOB_TIMEOUT_SECS * 1000 )) "timeout"
    post_discord_alert ":rotating_light: **Cron Timeout: ${JOB_NAME}**
**Time:** ${END_TS}
Direct command exceeded ${JOB_TIMEOUT_SECS}s and was killed. Recovery must verify prior effects before any retry."
    rm -f "${RUN_OUTPUT}" "${RUN_ERR}"
    exit 124
  fi

  END_EPOCH=$(date +%s)
  DUR_MS=$(( (END_EPOCH - START_EPOCH) * 1000 ))
  END_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')

  if [ ${EXIT_CODE} -eq 0 ]; then
    # Same proof-of-work gate as the agent path: exit 0 is necessary, not sufficient.
    if ! verify_outcome; then
      echo "[${END_TS}] VERIFY FAILED ${JOB_NAME} agent=direct: exited 0 but end asset check failed" >> "${LOG_FILE}"
      echo "${VERIFY_OUTPUT}" >> "${LOG_FILE}"
      write_run_record "direct" 65 ${DUR_MS} "verify_failed"
      post_discord_alert ":rotating_light: **Cron Produced No Real Output: ${JOB_NAME}**
**Time:** ${END_TS}
**Agent:** direct (exited 0, ran ${DUR_MS}ms)
**Reason:** verify_failed - exited 0 but its end asset check FAILED.
\`\`\`
${VERIFY_OUTPUT}
\`\`\`
Success heartbeat was NOT stamped.
Log: \`x_System/Assistant/logs/${JOB_NAME}.log\`"
      rm -f "${RUN_OUTPUT}" "${RUN_ERR}"
      exit 65
    fi
    # A verified success ends the occurrence: the next run starts fresh, never from these checkpoints.
    run_with_timeout 20 /usr/bin/python3 "${SCRIPTS_DIR}/job_checkpoint.py" enabled "${JOB_NAME}" >/dev/null 2>&1 \
      && run_with_timeout 20 /usr/bin/python3 "${SCRIPTS_DIR}/job_checkpoint.py" clear "${JOB_NAME}" --occurrence "${JOB_OCCURRENCE_DATE}" >>"${LOG_FILE}" 2>>"${ERROR_LOG}" || true
    echo "[${END_TS}] Worker exited via agent=direct (${DUR_MS}ms)" >> "${LOG_FILE}"
    write_run_record "direct" 0 ${DUR_MS} "success"
    rm -f "${RUN_OUTPUT}" "${RUN_ERR}"
    exit 0
  fi

  # Exit code 3 is a legacy warning diagnostic; it still enters the finalizer. A deterministic EXEC job ran to
  if [ ${EXIT_CODE} -eq 3 ]; then
    echo "[${END_TS}] Worker exited via agent=direct with benign warnings (${DUR_MS}ms)" >> "${LOG_FILE}"
    write_run_record "direct" 3 ${DUR_MS} "degraded_benign"
    rm -f "${RUN_OUTPUT}" "${RUN_ERR}"
    exit 3
  fi

  ERROR_TAIL=$(direct_run_tail)
  echo "[${END_TS}] FAILED ${JOB_NAME} agent=direct code=${EXIT_CODE} reason=direct_exec_error" >> "${LOG_FILE}"
  write_run_record "direct" ${EXIT_CODE} ${DUR_MS} "direct_exec_error"
  post_discord_alert ":rotating_light: **Cron Failure: ${JOB_NAME}**
**Time:** ${END_TS}
**Agent attempted:** direct
**Exit code:** ${EXIT_CODE}
**Reason:** direct_exec_error
**Last error lines (this run):**
\`\`\`
${ERROR_TAIL}
\`\`\`
Log: \`x_System/Assistant/logs/${JOB_NAME}.log\`"
  rm -f "${RUN_OUTPUT}" "${RUN_ERR}"
  exit ${EXIT_CODE}
fi

# Try each eligible agent
START_EPOCH=$(date +%s)
SELECTED=""
EXIT_CODE=0
SELECTION_REASON="no_eligible_attempt"
FALLBACK_NOTE=""
FALLBACK_ALERT=0
AGENT_INDEX=0

for agent in "${ELIGIBLE[@]}"; do
  AGENT_INDEX=$((AGENT_INDEX + 1))
  AGENT_BACKEND="${AGENTS_DIR}/${agent}.sh"
  if [ ! -x "${AGENT_BACKEND}" ]; then
    echo "[${TIMESTAMP}] backend missing: ${AGENT_BACKEND}" >> "${LOG_FILE}"
    EXIT_CODE=69
    SELECTION_REASON="backend_missing_${agent}"
    continue
  fi

  echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] Invoking agent=${agent} (timeout=${JOB_TIMEOUT_SECS}s)" >> "${LOG_FILE}"
  RUN_OUTPUT=$(mktemp "${STATE_DIR}/.${JOB_NAME}-${agent}-XXXXXX")
  RUN_ERR=$(mktemp "${STATE_DIR}/.${JOB_NAME}-${agent}-err-XXXXXX")
  EXIT_CODE=0
  start_worker "${agent}"
  AGENT_RECEIPT=1 run_with_timeout "${JOB_TIMEOUT_SECS}" "${AGENT_BACKEND}" "${PROMPT}" \
    > "${RUN_OUTPUT}" 2>"${RUN_ERR}" 9>"$RUN_ERR.receipt" || EXIT_CODE=$?
  # Worker timeout evidence must survive later alert/verifier watchdog calls.
  WORKER_TIMEOUT_FIRED="${RUN_TIMEOUT_FIRED}"
  cat "${RUN_OUTPUT}" >> "${LOG_FILE}"
  cat "${RUN_ERR}" >> "${ERROR_LOG}"
  ERROR_TAIL=$(/usr/bin/tail -5 "${RUN_ERR}" 2>/dev/null || true)
  # claude -p prints "Error: Reached max turns (N)" to stdout, not stderr, so the
  # alert must include the relevant line from stdout.
  MAX_TURNS_LINE="$(/usr/bin/grep -o 'Reached max turns ([0-9]*)' "${RUN_OUTPUT}" 2>/dev/null | /usr/bin/head -1 || true)"
  if [ -n "${MAX_TURNS_LINE}" ]; then
    ERROR_TAIL="${MAX_TURNS_LINE}: raise AGENT_MAX_TURNS in this job's plist or split the work
${ERROR_TAIL}"
  fi
  if [ "${EXIT_CODE}" -ne 0 ] && [ "${EXIT_CODE}" -ne 3 ]; then
    record_worker_failure "${EXIT_CODE}" "${agent}" "${RUN_ERR}" || { EXIT_CODE=74; exit 74; }
  fi

  # Timeout: the agent hung past the wall-clock cap and its tree was killed. Treat
  # as a hard failure for this agent, but do NOT fall through to the next agent
  # mid-day (the catch-up job owns the retry). Alert loudly.
  if [ ${EXIT_CODE} -eq 124 ] && [ "${WORKER_TIMEOUT_FIRED}" -eq 1 ]; then
    echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] agent=${agent} TIMEOUT after ${JOB_TIMEOUT_SECS}s; tree killed" >> "${LOG_FILE}"
    SELECTED="${agent}"
    SELECTION_REASON="timeout"
    rm -f "${RUN_OUTPUT}" "${RUN_ERR}" "$RUN_ERR.receipt"
    break
  fi

  if [ ${EXIT_CODE} -eq 0 ] || [ ${EXIT_CODE} -eq 3 ]; then
    # Worker completed; required evidence is finalized on exit.
    SELECTED="${agent}"
    SELECTION_REASON="success"
    clear_rate_limit "${agent}"
    rm -f "${RUN_OUTPUT}" "${RUN_ERR}" "$RUN_ERR.receipt"
    break
  fi

  # Only current provider diagnostics, not a prompt echo or final answer.
  # Claude manages per-profile cooldowns inside its launcher.
  RATE_LIMITED=0
  if [ "$agent" != claude ] && /usr/bin/python3 "${SCRIPTS_DIR}/agent_quota.py" \
       provider-limit --file "$RUN_ERR"; then
    RATE_LIMITED=1
    /usr/bin/python3 "${SCRIPTS_DIR}/agent_quota.py" flag "$agent" --output-file "$RUN_ERR" \
      --job "$JOB_NAME" >>"$LOG_FILE" 2>>"$ERROR_LOG" || true
  fi
  # Release the start even for the final refusal: otherwise the next
  # scheduled attempt sees a possibly acted worker and cannot recover.
  if /usr/bin/python3 "${SCRIPTS_DIR}/agent_quota.py" zero-effect "$agent" \
       --code "$EXIT_CODE" --receipt "$RUN_ERR.receipt" --file "$RUN_ERR" --file "$RUN_OUTPUT" \
       >>"$LOG_FILE" 2>>"$ERROR_LOG" \
     && /usr/bin/python3 "$OUTCOME_HELPER" worker-refused "$ATTEMPT_ID" "$agent" \
          --evidence "$([ "$RATE_LIMITED" -eq 1 ] && echo quota_refusal_zero_effect || echo error_zero_effect)" \
          >/dev/null 2>>"$ERROR_LOG"; then
    WORKER_STARTED=0
    FALLBACK_NOTE="${FALLBACK_NOTE}${agent} declined before work began (exit ${EXIT_CODE}). "
    if [ "$RATE_LIMITED" != 1 ] && [ ! -s "$RUN_ERR.receipt" ]; then
      FALLBACK_ALERT=1
      FALLBACK_TAIL="$ERROR_TAIL"
    fi
    echo "agent=$agent exit=$EXIT_CODE zero effects confirmed" >>"$LOG_FILE"
    rm -f "$RUN_OUTPUT" "$RUN_ERR" "$RUN_ERR.receipt"
    if [ "$AGENT_INDEX" -lt "${#ELIGIBLE[@]}" ]; then continue; fi
    SELECTED="$agent"
    SELECTION_REASON=not_started
    EXIT_CODE=78
    break
  fi

  # An opaque backend may have performed effects before failing. Failure evidence
  # is persisted above; changing backend does not make repeating the prompt safe.
  # Hard error: stop, do NOT fall through to next agent (real bugs deserve real alerts)
  echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] agent=${agent} hard_error exit=${EXIT_CODE}; not falling through" >> "${LOG_FILE}"
  SELECTED="${agent}"
  SELECTION_REASON="hard_error"
  rm -f "${RUN_OUTPUT}" "${RUN_ERR}" "$RUN_ERR.receipt"
  break
done

END_EPOCH=$(date +%s)
DUR_MS=$(( (END_EPOCH - START_EPOCH) * 1000 ))
END_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')

# Final outcome
if [ "${SELECTION_REASON}" = "success" ]; then
  # Proof-of-work gate: the agent exited 0, but did the work actually land? For a job
  # with JOB_VERIFY_CMD, the end asset decides, not the exit code.
  if ! verify_outcome; then
    echo "[${END_TS}] VERIFY FAILED ${JOB_NAME} agent=${SELECTED}: agent exited 0 but the end asset check failed" >> "${LOG_FILE}"
    echo "${VERIFY_OUTPUT}" >> "${LOG_FILE}"
    write_run_record "${SELECTED}" 65 ${DUR_MS} "verify_failed"
    CHECKPOINT_RESUME="$(run_with_timeout 20 /usr/bin/python3 "${CHECKPOINT_HELPER:-${SCRIPTS_DIR}/job_checkpoint.py}" summary "${JOB_NAME}" --occurrence "${JOB_OCCURRENCE_DATE}" 2>/dev/null || true)"
    SAFE_VERIFY_OUT="$(printf '%s\n' "${VERIFY_OUTPUT:-No verifier output}" | /usr/bin/python3 -c 'import re,sys; s=sys.stdin.read().strip(); s=re.sub(r"/Users/[^/\s\"'\''`,;)]+/Harness/","",s); s=re.sub(r"/Users/[^\s\"'\''`,;)]+","<local-path>",s); print((s or "No verifier output")[:500])' 2>/dev/null || echo "Verifier failed")"
    post_discord_alert ":rotating_light: **Cron Produced No Real Output: ${JOB_NAME}**
**Time:** ${END_TS}
**Agent:** ${SELECTED} (exited 0, ran ${DUR_MS}ms)
**Reason:** verify_failed - the agent reported success but its end asset check FAILED.
${CHECKPOINT_RESUME:+**Resume:** ${CHECKPOINT_RESUME}
}
\`\`\`
${SAFE_VERIFY_OUT}
\`\`\`
This is a silent partial run: the job aborted midway and reported success anyway. Success heartbeat was NOT stamped.
Log: \`x_System/Assistant/logs/${JOB_NAME}.log\`"
    exit 65
  fi

  run_with_timeout 20 /usr/bin/python3 "${CHECKPOINT_HELPER:-${SCRIPTS_DIR}/job_checkpoint.py}" enabled "${JOB_NAME}" >/dev/null 2>&1 \
    && run_with_timeout 20 /usr/bin/python3 "${CHECKPOINT_HELPER:-${SCRIPTS_DIR}/job_checkpoint.py}" clear "${JOB_NAME}" --occurrence "${JOB_OCCURRENCE_DATE}" >>"${LOG_FILE}" 2>>"${ERROR_LOG}" || true
  echo "[${END_TS}] Worker exited via agent=${SELECTED} (${DUR_MS}ms)" >> "${LOG_FILE}"
  [ -n "${JOB_VERIFY_CMD:-}" ] && echo "[${END_TS}] Verified at end asset: ${VERIFY_OUTPUT}" >> "${LOG_FILE}"
  [ -z "${FALLBACK_NOTE}" ] || echo "[${END_TS}] Fallback used: ${FALLBACK_NOTE}" >> "${LOG_FILE}"
  # A non-quota codex error that claude covered is still a real bug: surface it
  # without paging as a failure, and without consuming the finalizer's alert slot.
  if [ "${FALLBACK_ALERT}" -eq 1 ]; then
    PRIOR_ALERT_STATUS="${ALERT_STATUS}"
    post_discord_alert ":warning: **Cron Recovered by Fallback: ${JOB_NAME}**
**Time:** ${END_TS}
${FALLBACK_NOTE}${SELECTED} completed the run.
\`\`\`
${FALLBACK_TAIL:-No error output}
\`\`\`
Log: \`x_System/Assistant/logs/${JOB_NAME}.log\`"
    ALERT_STATUS="${PRIOR_ALERT_STATUS}"
  fi
  write_run_record "${SELECTED}" "${EXIT_CODE}" ${DUR_MS} "success"
  # Completion facts and heartbeat are committed by the EXIT finalizer.
  exit "${EXIT_CODE}"
fi

# Either hard error, all rate-limited, or backend issues
ERROR_TAIL="${ERROR_TAIL:-No current error output}"
echo "[${END_TS}] FAILED ${JOB_NAME} agent=${SELECTED:-none} code=${EXIT_CODE} reason=${SELECTION_REASON}" >> "${LOG_FILE}"
write_run_record "${SELECTED:-none}" ${EXIT_CODE} ${DUR_MS} "${SELECTION_REASON}"

# Don't alert on rate-limited path if a fallback succeeded earlier (we exited via success above).
# Don't alert on rate-limited path if all candidates exhausted (handled at top).
# Do alert on hard_error and missing-backend.
if [ "${SELECTION_REASON}" = "hard_error" ] || [ "${SELECTION_REASON}" = "timeout" ] || [[ "${SELECTION_REASON}" == backend_missing_* ]]; then
  CHECKPOINT_RESUME="$(run_with_timeout 20 /usr/bin/python3 "${CHECKPOINT_HELPER:-${SCRIPTS_DIR}/job_checkpoint.py}" summary "${JOB_NAME}" --occurrence "${JOB_OCCURRENCE_DATE}" 2>/dev/null || true)"
  SAFE_ERROR_TAIL="$(printf '%s\n' "${ERROR_TAIL:-No current error output}" | /usr/bin/python3 -c 'import re,sys; lines=[ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]; lines=([ln for ln in lines if not ln.startswith(("Traceback ","File "))][-3:] or [lines[-1]]) if any(ln.startswith("Traceback (most recent call last)") for ln in lines) else lines[-6:]; s="\n".join(lines); s=re.sub(r"/Users/[^/\s\"'\''`,;)]+/Harness/","",s); s=re.sub(r"/Users/[^\s\"'\''`,;)]+","<local-path>",s); print((s or "No current error output")[:500])' 2>/dev/null || echo "No current error output")"
  post_discord_alert ":rotating_light: **Cron Failure: ${JOB_NAME}**
**Time:** ${END_TS}
**Agent attempted:** ${SELECTED:-none}
**Exit code:** ${EXIT_CODE}
**Reason:** ${SELECTION_REASON}${FALLBACK_NOTE:+
**Fallback:** ${FALLBACK_NOTE}}
${CHECKPOINT_RESUME:+**Resume:** ${CHECKPOINT_RESUME}
}
**Last 5 error lines:**
\`\`\`
${SAFE_ERROR_TAIL}
\`\`\`
Log: \`x_System/Assistant/logs/${JOB_NAME}.log\`"
fi

if [ "$SELECTION_REASON" = not_started ]; then
  post_discord_alert ":warning: **Cron Skipped: ${JOB_NAME}**
**Time:** ${END_TS}
No worker started. The next schedule will check eligibility again.${FALLBACK_NOTE:+
**Fallback:** ${FALLBACK_NOTE}}"
  EXIT_CODE=78
fi

exit ${EXIT_CODE}
