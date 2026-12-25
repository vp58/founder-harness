#!/usr/bin/env bash
# run-site-b-blog-post-research.sh - cron wrapper for site-b blog post research.
#
# Scheduled research job. Mines candidates via Ahrefs + adjacency + manual
# seeds, enriches each, dedupes against existing posts, and writes
# pending rows to Blog Posts tab.
#
# This wrapper does NOT pick a row to process; it fills the queue that the
# publish runner consumes on its configured schedule.

set -euo pipefail

trap 'echo "[$(date "+%Y-%m-%d %H:%M:%S %Z")] Received SIGTERM" >> "${LOG_FILE:-/dev/null}"; exit 143' TERM

VAULT="__HARNESS_HOME__"
export JOB_NAME="site-b-blog-post-research"
LOG_DIR="${VAULT}/x_System/Assistant/logs"
LOG_FILE="${LOG_DIR}/${JOB_NAME}.log"
ERROR_LOG="${LOG_DIR}/${JOB_NAME}-error.log"
SKILL_DIR="${VAULT}/x_System/Skills/marketing/websites/site-b/blog-post-research"
MCP_CONFIG="${VAULT}/.mcp.json"
AUTH_CHECK="${VAULT}/x_System/Assistant/scripts/check-auth-health.sh"
DISCORD_SEND="${VAULT}/x_System/Scripts/notify.py"
DISCORD_CHANNEL_CONTENT="100000000001057723"  # #content

mkdir -p "${LOG_DIR}"

TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "[${TIMESTAMP}] site-b blog post research starting." >> "${LOG_FILE}"

notify_discord_error() {
    local err_text="$1"
    python3 "${DISCORD_SEND}" \
        --channel-id errors \
        --message "${err_text}" 2>> "${ERROR_LOG}" || true
}

# --- Preconditions: site-b-wordpress MCP + Ahrefs API client (NO Ahrefs MCP) ---
# This workflow uses the shared Ahrefs API client, which reads
# configured credentials from Keychain. So we verify the client exists and an Ahrefs
# API key is readable from Keychain, not any MCP.
MCP_CHECK_PATHS=("${MCP_CONFIG}" "${HOME}/.claude.json")
HAS_SITE_MCP=0
for p in "${MCP_CHECK_PATHS[@]}"; do
    if [ -f "${p}" ]; then
        if grep -q '"site-b-wordpress"' "${p}" 2>/dev/null; then HAS_SITE_MCP=1; fi
    fi
done

AHREFS_CLIENT="${VAULT}/x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py"
GET_SECRET="${VAULT}/x_System/Scripts/get-secret.sh"
HAS_AHREFS_CLIENT=0
[ -f "${AHREFS_CLIENT}" ] && HAS_AHREFS_CLIENT=1
HAS_AHREFS_MAIN=0
HAS_AHREFS_SECOND=0
if [ -x "${GET_SECRET}" ]; then
    "${GET_SECRET}" ahrefs-api-key   >/dev/null 2>&1 && HAS_AHREFS_MAIN=1
    "${GET_SECRET}" ahrefs-api-key-2 >/dev/null 2>&1 && HAS_AHREFS_SECOND=1
fi

if [ ${HAS_SITE_MCP} -ne 1 ] || [ ${HAS_AHREFS_CLIENT} -ne 1 ] || { [ ${HAS_AHREFS_MAIN} -ne 1 ] && [ ${HAS_AHREFS_SECOND} -ne 1 ]; }; then
    ERR_MSG="site-b blog-post-research cron aborted: missing prereq. site-b-wordpress_mcp=${HAS_SITE_MCP}, ahrefs_client=${HAS_AHREFS_CLIENT}, ahrefs_main_key=${HAS_AHREFS_MAIN}, ahrefs_second_key=${HAS_AHREFS_SECOND}."
    echo "[${TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
    notify_discord_error "${ERR_MSG}"
    exit 1
fi

# --- Pre-flight auth check ---
if [ -x "${AUTH_CHECK}" ]; then
    "${AUTH_CHECK}" --alert --job-name "${JOB_NAME}" 2>&1 >> "${LOG_FILE}" || true
fi

# --- Build agent prompt ---
read -r -d '' CLAUDE_PROMPT << 'PROMPT_EOF' || true
Run an automated site-b blog post research run.

Mode: draft (scheduled run). Write the proposed rows to a draft file for the owner. Do not change the sheet unless the owner has recorded permission for this job.

Follow the full workflow at x_System/Skills/marketing/websites/site-b/blog-post-research/SKILL.md. Read that file first and execute every step in order.

Key rules:

1. Check pipeline depth first: if Blog Posts tab has >= 50 eligible rows with current_or_future=future, empty post_id, duplicate_check=PASS and no claim/block marker, skip the run and emit SITE_B_RESEARCH_SKIPPED: queue_full_<N>.
2. Mine candidates via the three streams in priority order. ALL Ahrefs calls go through the shared API client: python3 x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py call <endpoint> --params '<json>'. There is NO Ahrefs MCP.
   - Stream 1: site-explorer/organic-keywords for site-b.example at positions 4-30; prioritize relevant buyer tasks, existing content improvements, and specialist low-volume questions with sourced demand evidence
   - Stream 2: keywords-explorer/related-terms + keywords-explorer/matching-terms for the top 20 traffic-driving site-b posts (site-explorer/top-pages)
   - Stream 3: manual seeds (none on weekly cron unless passed in)
3. Cap merged candidates at 40 per run.
4. For each candidate run the 10-step enrichment pipeline in SKILL.md. Parallelize up to 8 sub-agents at a time, each handling 5 candidates.
5. Three-pass dedup against:
   - Blog Posts tab (all existing slugs + titles)
   - WP REST search_ai_content for live near-matches
   - Slug HEAD on site-b.example
6. Only genuinely new, fully briefed candidates with duplicate_check=PASS may append future rows. Route refresh/consolidate candidates to existing URLs in performance research-decisions artifacts, never new competing slugs.
7. Slug rules: evergreen only. NEVER include year, month, current/latest/now/today tokens.
8. Category: pick from site-b/blog-refresh/verifier/site-b-categories-allowlist.json. If natural category is missing, do not enqueue; record category_gap_<topic> in the research report.
9. Slug is the unified queue key. No idea_id or publish_status columns. Require the structured opportunity brief described in performance/README.md.
10. Append via pipeline_writer.py to Blog Posts!A:AE. NEVER overwrite rows. Read x_System/Attachments/site-b-performance/latest.json and prioritize evidence-backed expand/refresh decisions; missing metrics never mean zero traffic.

After writing, emit a summary block to Discord #content (channel 100000000001057723) via x_System/Scripts/notify.py per the SKILL.md Step 6 template, including pending count, blocked count, days of runway at the configured daily publishing rate, and top 5 priority candidates.

At the very end of your output, emit exactly one of:
SITE_B_RESEARCH_COMPLETE: <N>_pending_<M>_blocked
SITE_B_RESEARCH_SKIPPED: queue_full_<N>
SITE_B_RESEARCH_FAILED: <reason>
PROMPT_EOF

RUN_OUTPUT=$(mktemp "/tmp/${JOB_NAME}-XXXXXX.log")
trap 'rm -f "${RUN_OUTPUT}"' EXIT TERM

EXIT_CODE=0
"${VAULT}/x_System/Assistant/scripts/invoke-agent.sh" "${CLAUDE_PROMPT}" \
    > "${RUN_OUTPUT}" 2>> "${ERROR_LOG}" \
    || EXIT_CODE=$?

cat "${RUN_OUTPUT}" >> "${LOG_FILE}"
END_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

STATUS_LINE=$(grep -E "^SITE_B_RESEARCH_(COMPLETE|SKIPPED|FAILED):" "${RUN_OUTPUT}" | tail -1 || true)

if [ ${EXIT_CODE} -ne 0 ] || [ -z "${STATUS_LINE}" ]; then
    ERR_MSG="site-b blog-post-research failed. Exit ${EXIT_CODE}. Status line: ${STATUS_LINE:-<missing>}."
    echo "[${END_TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
    notify_discord_error "${ERR_MSG}"
    exit 1
fi

if echo "${STATUS_LINE}" | grep -q "^SITE_B_RESEARCH_FAILED:"; then
    notify_discord_error "site-b blog-post-research reported failure: $(echo "${STATUS_LINE}" | sed -E 's/^SITE_B_RESEARCH_FAILED:[[:space:]]*//')"
    exit 1
fi

echo "[${END_TIMESTAMP}] site-b blog-post-research completed: ${STATUS_LINE}" >> "${LOG_FILE}"
exit 0
