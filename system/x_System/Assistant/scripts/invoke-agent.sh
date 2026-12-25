#!/usr/bin/env bash
# Reusable backend admission for bespoke content runners.
# Usage: invoke-agent.sh <prompt> [backend-options...]
# An eligible configured backend may be chosen before execution. Once a worker
# starts, its prompt is replayed on the next backend ONLY when the worker's own
# transcript proves it never acted (agent_quota.py zero-effect); otherwise never.
# Parent occurrence, operation, attempt and deadline environment remain inherited.
set -uo pipefail
umask 077

PROMPT="${1:?invoke-agent.sh: prompt required as arg 1}"
shift || true
EXTRA_ARGS=("$@")
SCRIPTS_DIR="$(cd "$(dirname "$0")" && pwd)"
VAULT="${VAULT:-$(cd "${SCRIPTS_DIR}/../../.." && pwd)}"
export VAULT
export ROUTER_BACKGROUND=1
export ROUTER_RUN_ID="${ROUTER_RUN_ID:-$(/usr/bin/uuidgen)}"
no_worker() {
  # Say why nothing ran. Without a name the router assumes personal scope and refuses
  # company accounts (without JOB_NAME, scheduled content runs can exit 78 silently).
  echo "invoke-agent.sh: no eligible worker for job '${JOB_NAME:-}'" >&2
  [ -n "${JOB_NAME:-}" ] || echo "invoke-agent.sh: JOB_NAME is not exported by the caller; personal scope was used" >&2
  exit 78
}
export JOB_NAME
AGENTS_DIR="${SCRIPTS_DIR}/agents"
STATE_DIR="${HOME}/.local/state/harness"
QUOTA_FILE="${STATE_DIR}/agent-quota.json"
if [ -L "${STATE_DIR}" ] || ! mkdir -p "${STATE_DIR}" || ! chmod 700 "${STATE_DIR}"; then
  echo "invoke-agent.sh: state_unavailable" >&2
  exit 74
fi

# Clear inherited broad MCP credentials through the existing no-read helper.
# Without it the agent could inherit keys it does not need, so stop instead.
# shellcheck source=/dev/null
if ! { [ -r "${VAULT}/x_System/Scripts/export-mcp-env.sh" ] && . "${VAULT}/x_System/Scripts/export-mcp-env.sh" 2>/dev/null; }; then
  echo "invoke-agent.sh: env_cleanup_failed" >&2
  exit 74
fi
export AGENT_MCP_CONFIG="${AGENT_MCP_CONFIG:-${SCRIPTS_DIR}/content-mcp.json}"
AGENT_TIMEOUT_SECS="${AGENT_TIMEOUT_SECS:-5400}"
if ! [[ "${AGENT_TIMEOUT_SECS}" =~ ^[1-9][0-9]*$ ]]; then
  echo "invoke-agent.sh: invalid_timeout_config" >&2
  exit 74
fi
if [ -n "${PIN_AGENT:-}" ]; then
  case "${PIN_AGENT}" in codex|claude) ORDER=("${PIN_AGENT}");;
    *) echo "invoke-agent.sh: invalid_pinned_backend" >&2; exit 74;; esac
elif [ -z "${PREFER_AGENT:-}" ] || [ "${PREFER_AGENT}" = codex ] || [ "${PREFER_AGENT}" = claude ]; then
  case ",${AGENT_NEEDS:-},${ROUTER_NEEDS:-}," in
    *,sends,*|*,credentials,*|*,vault_write,*) ORDER=("claude") ;;
    *) ORDER=("codex" "claude") ;;
  esac
else
  echo "invoke-agent.sh: invalid_preferred_backend" >&2
  exit 74
fi

ACTIVE_CMD=""
ACTIVE_WATCHDOG=""
RUN_OUT=""
RUN_ERR=""
FIRED=""
kill_tree() {
  local top="$1" kids k
  kids="$(pgrep -P "${top}" 2>/dev/null || true)"
  for k in ${kids}; do kill_tree "${k}"; done
  kill -KILL "${top}" 2>/dev/null || true
}
cleanup() {
  [ -z "${ACTIVE_CMD}" ] || kill_tree "${ACTIVE_CMD}"
  [ -z "${ACTIVE_WATCHDOG}" ] || kill_tree "${ACTIVE_WATCHDOG}"
  [ -z "${RUN_OUT}" ] || rm -f "${RUN_OUT}"
  [ -z "${RUN_ERR}" ] || rm -f "${RUN_ERR}" "$RUN_ERR.receipt"
  [ -z "${FIRED}" ] || rm -f "${FIRED}"
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

quota_status() {
  /usr/bin/python3 - "${SCRIPTS_DIR}" "${QUOTA_FILE}" "$1" <<'PY'
import sys
try:
    sys.path.insert(0, sys.argv[1])
    from job_outcome import legacy_quota_status
    print(legacy_quota_status(sys.argv[2], sys.argv[3])['status'])
except Exception:
    print('unknown')
PY
}

# No independent retry budget: one selected worker, one existing timeout owner.
# The EXIT trap also kills the watchdog's sleeping child on a fast worker exit.
run_with_timeout() {
  local secs="$1"; shift
  "$@" &
  ACTIVE_CMD=$!
  ( sleep "${secs}"
    if kill -0 "${ACTIVE_CMD}" 2>/dev/null; then
      : > "${FIRED}"
      kill_tree "${ACTIVE_CMD}"
    fi ) &
  ACTIVE_WATCHDOG=$!
  local rc=0
  wait "${ACTIVE_CMD}" 2>/dev/null || rc=$?
  ACTIVE_CMD=""
  kill_tree "${ACTIVE_WATCHDOG}"
  wait "${ACTIVE_WATCHDOG}" 2>/dev/null || true
  ACTIVE_WATCHDOG=""
  if [ -f "${FIRED}" ]; then rc=124; fi
  return "${rc}"
}

# Preserve hard pins and supported launchers; share the scheduled pool's reserve order.
ROUTER="${SCRIPTS_DIR}/../router/route.py"
candidates=$(/usr/bin/python3 "$ROUTER" worker-order --job "${JOB_NAME:-}" --needs "${AGENT_NEEDS:-},${ROUTER_NEEDS:-}") || no_worker
ALLOWED=" ${ORDER[*]} "
if [[ "$ALLOWED" == *" codex "* ]] && [[ "$ALLOWED" == *" claude "* ]]; then
  ALLOWED="${ALLOWED}agy "
fi
ORDER=()
for candidate in $candidates; do
  case "$candidate" in claude|codex|agy)
    [[ "$ALLOWED" == *" $candidate "* ]] && ORDER+=("$candidate");; esac
done
[ "${#ORDER[@]}" -gt 0 ] || no_worker
for agent in "${ORDER[@]}"; do
  status="$(quota_status "${agent}")"
  # The claude backend checks its own cooldowns again at dispatch.
  [ "$status" = eligible ] || { [ "$agent" = claude ] && [ "$status" = deferred ]; } || continue
  AGENT_BACKEND="${AGENTS_DIR}/${agent}.sh"
  [ -x "${AGENT_BACKEND}" ] || continue

  # Keep the existing content-only browser diagnostic. Hermetic fixtures omit it.
  if [ -f "${SCRIPTS_DIR}/content-browser-preflight.py" ]; then
    /usr/bin/python3 "${SCRIPTS_DIR}/content-browser-preflight.py" --quiet >&2 || \
      echo "invoke-agent.sh: content-browser-preflight reported degraded browser UAT" >&2
  fi
  RUN_OUT="$(mktemp "${STATE_DIR}/.invoke-agent-out.XXXXXX")" || exit 74
  RUN_ERR="$(mktemp "${STATE_DIR}/.invoke-agent-err.XXXXXX")" || exit 74
  FIRED="$(mktemp "${STATE_DIR}/.invoke-agent-timeout.XXXXXX")" || exit 74
  rm -f "${FIRED}"
  EXIT_CODE=0
  AGENT_RECEIPT=1 run_with_timeout "${AGENT_TIMEOUT_SECS}" "${AGENT_BACKEND}" "${PROMPT}" \
    ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"} > "${RUN_OUT}" 2> "${RUN_ERR}" 9>"$RUN_ERR.receipt" || EXIT_CODE=$?
  cat "${RUN_ERR}" >&2

  /usr/bin/python3 - "${SCRIPTS_DIR}" "${QUOTA_FILE}" "${agent}" "${EXIT_CODE}" "${RUN_ERR}" "${FIRED}" <<'PY' >&2
import pathlib, sys
try:
    sys.path.insert(0, sys.argv[1])
    from job_outcome import update_legacy_quota
    from job_recovery import classify_failure, decide
    backend, code = sys.argv[3], int(sys.argv[4])
    if code == 0:
        update_legacy_quota(sys.argv[2], backend)
    else:
        with open(sys.argv[5], encoding='utf-8', errors='replace') as handle:
            diagnostic = handle.read(65537)
        failure = classify_failure(code, backend=backend, stderr=diagnostic,
                                   watchdog=pathlib.Path(sys.argv[6]).exists())
        decision = decide(failure, effects='unknown', allowed_fallback=False)
        if backend != 'claude':
            update_legacy_quota(sys.argv[2], backend, failure=failure)
        print('invoke-agent.sh: cause={} recovery={} unless zero effects confirmed'.format(
            failure['cause'], decision['action']))
except Exception:
    print('invoke-agent.sh: recovery_metadata_unavailable')
PY

  # The claude backend tracks its own cooldowns; do not flag it globally.
  if [ "$EXIT_CODE" -ne 0 ] && [ "$agent" != claude ] && \
     /usr/bin/python3 "$SCRIPTS_DIR/agent_quota.py" provider-limit --file "$RUN_ERR"; then
    /usr/bin/python3 "$SCRIPTS_DIR/agent_quota.py" flag "$agent" \
      --output-file "$RUN_ERR" --job "${JOB_NAME:-invoke-agent}" >&2 || \
      echo "invoke-agent.sh: quota_flag_failed for $agent" >&2
  fi

  if [ "$EXIT_CODE" -ne 0 ] && [ "$agent" != "${ORDER[${#ORDER[@]}-1]}" ] \
     && /usr/bin/python3 "$SCRIPTS_DIR/agent_quota.py" zero-effect "$agent" --code "$EXIT_CODE" \
          --receipt "$RUN_ERR.receipt" --file "$RUN_ERR" --file "$RUN_OUT" >&2; then
    echo "invoke-agent.sh: $agent exited $EXIT_CODE with zero effects; falling back in-run to the next backend" >&2
    rm -f "$RUN_OUT" "$RUN_ERR" "$RUN_ERR.receipt"; RUN_OUT=""; RUN_ERR=""
    continue
  fi
  cat "$RUN_OUT"
  exit "${EXIT_CODE}"
done

echo "invoke-agent.sh: no_eligible_backend (quota deferred, unavailable, or backend missing)" >&2
exit 78
