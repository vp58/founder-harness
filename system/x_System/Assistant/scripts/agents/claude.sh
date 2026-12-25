#!/usr/bin/env bash
# Bash reads a script as it runs, so an in-place edit
# during a long run can corrupt execution. The braces make bash parse it all first.
{
# Claude Code CLI backend for run-cron.sh
# Usage: claude.sh <prompt>
# Env:
#   VAULT      (default __HARNESS_HOME__)
#   CLAUDE_BIN (optional explicit path to the claude binary)
# Behavior:
#   Invokes `claude -p` with no connected tools, file edits allowed, every other permission as your settings say, and a turn cap.
#   Turn cap defaults to 100 and is overridable per job via AGENT_MAX_TURNS (set in the
#   job plist EnvironmentVariables). Heavy multi-step jobs
#   that enrich records across several services can legitimately exceed
#   100 turns and fail with "Error: Reached max turns (100)".
#   On stdout: claude output. Caller redirects + parses.
#   Exit code: claude CLI exit code (127 only if no claude binary can be resolved).
#
# Binary resolution (robust against launchd's bare PATH and install-location changes):
#   1. $CLAUDE_BIN if exported and executable
#   2. `command -v claude` (PATH lookup, after we prepend the standard install dirs)
#   3. known absolute fallbacks

set -euo pipefail

# FD 9 is private to the runner and this wrapper. Close it on the model
# process so neither model text nor a child tool can authorize a replay.
refuse() {
  if [ "${AGENT_RECEIPT:-}" = 1 ]; then printf '%s:%s:refused\n' claude "$1" >&9; fi
  exit "$1"
}

# launchd/cron start with a minimal PATH; ensure the usual install dirs are present.
export PATH="/opt/homebrew/bin:${HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

PROMPT="${1:?claude.sh: prompt required as arg 1}"
VAULT="${VAULT:-__HARNESS_HOME__}"
# MCP config for this backend. Default is the strict EMPTY config (no servers),
# which every general cron relies on. A caller that needs specific MCP servers
# (e.g. the content crons, which need Playwright for screenshot UAT) opts in by
# exporting AGENT_MCP_CONFIG to a config file; if unset, behavior is unchanged.
# Preserve the browser MCP configuration when using the Claude
# fallback path.
MCP_CONFIG="${AGENT_MCP_CONFIG:-${VAULT}/x_System/Assistant/scripts/empty-mcp.json}"

# Turn budget. Default 100 (unchanged for every existing job). A job that needs more
# sets AGENT_MAX_TURNS in its plist EnvironmentVariables. Guarded: must be a positive
# integer, otherwise fall back to 100 rather than passing junk to the CLI.
AGENT_MAX_TURNS="${AGENT_MAX_TURNS:-100}"
if ! printf '%s' "${AGENT_MAX_TURNS}" | /usr/bin/grep -qE '^[1-9][0-9]*$'; then
  echo "claude.sh: ignoring invalid AGENT_MAX_TURNS='${AGENT_MAX_TURNS}', using 100" >&2
  AGENT_MAX_TURNS=100
fi

resolve_claude_bin() {
  if [ -n "${CLAUDE_BIN:-}" ] && [ -x "${CLAUDE_BIN}" ]; then
    printf '%s\n' "${CLAUDE_BIN}"; return 0
  fi
  local found
  found="$(command -v claude 2>/dev/null || true)"
  if [ -n "${found}" ] && [ -x "${found}" ]; then
    printf '%s\n' "${found}"; return 0
  fi
  local c
  for c in "/opt/homebrew/bin/claude" "${HOME}/.local/bin/claude" "/usr/local/bin/claude" "${HOME}/.claude/local/claude"; do
    if [ -x "${c}" ]; then printf '%s\n' "${c}"; return 0; fi
  done
  return 1
}

# Headless runs must finish their work inside the one print-mode turn.
# A model can delegate required work to a
# background subagent and end the turn before that work finishes,
# even when claude -p exits 0. The subagent dies with the session and the
# expected output may be missing. Disabling background tasks makes Agent and Bash calls
# block until they return, so every cron result is in hand before the turn ends.
export CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1

CLAUDE="$(resolve_claude_bin || true)"
if [ -z "${CLAUDE}" ]; then
  echo "claude.sh: no executable claude binary found (checked \$CLAUDE_BIN, command -v claude, and known install paths)" >&2
  refuse 127
fi

# Keep model stdout machine-readable and diagnostics on their own stream.
# Do not pass API credentials or the runner's refusal channel to the CLI.
RUN_MODEL() {
  env -u AGENT_RECEIPT -u ANTHROPIC_API_KEY -u ANTHROPIC_AUTH_TOKEN \
    "${CLAUDE}" -p "${PROMPT}" --model "$1" --output-format json \
    --permission-mode acceptEdits --strict-mcp-config --mcp-config "${MCP_CONFIG}" \
    --max-turns "${AGENT_MAX_TURNS}" 9>&- >"$2"
}

ROUTER="${VAULT}/x_System/Assistant/router/route.py"
QUOTA="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/agent_quota.py"
# Explicitly classify company jobs to make them eligible for the
# company profile rotation. A plist JOB_SCOPE wins, otherwise the job's scope comes from
# router/job-scopes.json by JOB_NAME. Anything not company (personal, mixed, unknown,
# lookup failure) routes as personal, so it can never reach a company-only login.
if [ -z "${JOB_SCOPE:-}" ] && [ -n "${JOB_NAME:-}" ] && [ -f "${ROUTER}" ]; then
  JOB_SCOPE="$(/usr/bin/python3 "${ROUTER}" job-scope --job "${JOB_NAME}" 2>/dev/null || true)"
fi
case "${JOB_SCOPE:-}" in company|personal) ;; *) JOB_SCOPE=personal;; esac
# A job that opts into MCP servers (content runners via AGENT_MCP_CONFIG) needs local MCP,
# so the router skips profiles whose policies prohibit local MCP.
ROUTER_NEEDS="${AGENT_NEEDS:-},${ROUTER_NEEDS:-}"
[ "${MCP_CONFIG}" != "${VAULT}/x_System/Assistant/scripts/empty-mcp.json" ] && ROUTER_NEEDS="${ROUTER_NEEDS},mcp_local"
# Select eligible profiles according to the task type.
# AGENT_TASK_TYPE (plist or caller) wins, else job-scopes.json task_type by JOB_NAME, else
# claude. AGENT_TASK_TYPE=video selects the configured video profile order for company work.
if [ -z "${AGENT_TASK_TYPE:-}" ] && [ -n "${JOB_NAME:-}" ] && [ -f "${ROUTER}" ]; then
  AGENT_TASK_TYPE="$(/usr/bin/python3 "${ROUTER}" job-task-type --job "${JOB_NAME}" 2>/dev/null || true)"
fi
printf '%s' "${AGENT_TASK_TYPE:-}" | /usr/bin/grep -qE '^[a-z_]+$' || AGENT_TASK_TYPE=claude
PROFILES=()
if [ "${ROUTER_DISABLE:-}" != 1 ] && [ -f "${ROUTER}" ]; then
  chain=$(/usr/bin/python3 "${ROUTER}" claude-chain --scope "${JOB_SCOPE}" \
    --task-type "${AGENT_TASK_TYPE}" --needs "${ROUTER_NEEDS}") || refuse 78
  while IFS= read -r line; do [ -n "${line}" ] && PROFILES+=("${line}"); done <<< "$chain"
else
  if [ "${ROUTER_DISABLE:-}" = 1 ] && [ "${ROUTER_BACKGROUND:-}" != 1 ]; then PROFILES=("default"); fi
fi
if [ "${#PROFILES[@]}" -eq 0 ]; then
  echo "No eligible Claude profile; refusing implicit main login" >&2
  refuse 78
fi

use_profile() {
  if [ "$1" = default ]; then unset CLAUDE_CONFIG_DIR; else export CLAUDE_CONFIG_DIR="$1"; fi
}
prof_account() {
  /usr/bin/python3 "${ROUTER}" profile-id "$1"
}
# Log which account AND model served the job (the router log used to name only the account).
record_run() {
  [ -f "${ROUTER}" ] && /usr/bin/python3 "${ROUTER}" record-run --account "$1" \
    --model "$2" --job "${JOB_NAME:-}" --rc "$3" >/dev/null 2>&1 || true
}
# Central router owns Claude model selection (accounts.yaml).
ROUTED_CLAUDE_MODEL=""
if [ -f "${ROUTER}" ]; then
  ROUTED_CLAUDE_MODEL="$(/usr/bin/python3 "${ROUTER}" model-for --launcher claude --job "${JOB_NAME:-}" --task-type "${AGENT_TASK_TYPE}" 2>/dev/null || true)"
fi
PRIMARY_MODEL="${ROUTED_CLAUDE_MODEL:-opus}"
if ! printf '%s' "${PRIMARY_MODEL}" | /usr/bin/grep -qE '^[A-Za-z0-9][A-Za-z0-9._-]*$'; then
  echo "claude.sh: ignoring invalid routed model, using opus" >&2
  PRIMARY_MODEL=opus
fi

OUT1="$(mktemp)"
trap 'rm -f "$OUT1" "$OUT1.text"' EXIT
LAST_RC=78
for prof in "${PROFILES[@]}"; do
  # claude-chain admits the default only after all other eligible profiles.
  account=$(prof_account "${prof}") || continue
  [ -n "$account" ] || continue
  use_profile "${prof}"
  echo "claude.sh: router profile=${prof}" >&2
  RC=0
  RUN_MODEL "${PRIMARY_MODEL}" "${OUT1}" || RC=$?
  parsed=0
  /usr/bin/python3 "$QUOTA" claude-result "$OUT1" "$RC" > "$OUT1.text" || parsed=$?
  if [ "$parsed" = 75 ] || [ "$parsed" = 76 ]; then
    /usr/bin/python3 "$ROUTER" record-limit --account "$account" --file "$OUT1.text" \
      --reason "cron ${JOB_NAME:-?}" >/dev/null || echo "claude.sh: cooldown write failed" >&2
  fi
  if [ "$parsed" = 75 ] || [ "$parsed" = 78 ]; then
    # Only a structured first-request refusal can release this profile.
    LAST_RC=$parsed
    echo "claude.sh: first request refused ($parsed)" >&2
    continue
  fi
  if [ "$parsed" != 0 ] && [ "$RC" = 0 ]; then RC=1; fi
  record_run "$account" "${PRIMARY_MODEL}" "${RC}"
  cat "$OUT1.text"
  exit "${RC}"
done
[ ! -s "$OUT1.text" ] || cat "$OUT1.text"
refuse "$LAST_RC"
}
exit $?
