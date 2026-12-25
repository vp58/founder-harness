#!/usr/bin/env bash
# run-site-b-blog-post-publish.sh - cron wrapper for site-b new-post publishing.
#
# Picks the next pending row from Blog Post Pipeline tab via picker.py,
# invokes the agent in auto-publish mode against the site-b-blog-post-publish
# skill, and runs the post-publish tripwire as a belt-and-braces gate.
#
# The agent posts the success message to Discord #content itself (per the
# SKILL.md workflow); this wrapper only sends to Discord on hard failures.

set -euo pipefail

trap 'echo "[$(date "+%Y-%m-%d %H:%M:%S %Z")] Received SIGTERM" >> "${LOG_FILE:-/dev/null}"; exit 143' TERM

# --- Config ---
VAULT="__HARNESS_HOME__"
export JOB_NAME="site-b-blog-post-publish"  # the router picks the account by job scope
LOG_DIR="${VAULT}/x_System/Assistant/logs"
LOG_FILE="${LOG_DIR}/${JOB_NAME}.log"
ERROR_LOG="${LOG_DIR}/${JOB_NAME}-error.log"
SKILL_DIR="${VAULT}/x_System/Skills/marketing/websites/site-b/blog-post-publish"
PICKER="${SKILL_DIR}/scripts/picker.py"
TRIPWIRE="${SKILL_DIR}/verifier/tripwire.py"
APPEND_TO_BLOG_POSTS="${SKILL_DIR}/scripts/append_to_blog_posts.py"
MCP_CONFIG="${VAULT}/.mcp.json"
AUTH_CHECK="${VAULT}/x_System/Assistant/scripts/check-auth-health.sh"
DISCORD_SEND="${VAULT}/x_System/Scripts/notify.py"
DISCORD_CHANNEL_CONTENT="100000000001057723"  # #content
CLAUDE_BIN="${CLAUDE_BIN:-/opt/homebrew/bin/claude}"

mkdir -p "${LOG_DIR}"

TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

if [ -z "${DELAY_MINUTES:-}" ]; then
    DELAY_MINUTES=0
fi
echo "[${TIMESTAMP}] site-b blog post publish scheduled. Sleeping ${DELAY_MINUTES} minutes before starting." >> "${LOG_FILE}"
if [ "${DELAY_MINUTES}" -gt 0 ]; then
    sleep $(( DELAY_MINUTES * 60 ))
fi

TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "[${TIMESTAMP}] Waking up. Starting site-b blog post publish run." >> "${LOG_FILE}"

# --- Helper for error Discord notifications ---
notify_discord_error() {
    local err_text="$1"
    # Use the argument names accepted by send_message.py
    # (--channel-id and --message). Incorrect flags can cause alerts to
    # fail silently when errors are suppressed with || true.
    python3 "${DISCORD_SEND}" \
        --channel-id "${DISCORD_CHANNEL_CONTENT}" \
        --message "${err_text}" 2>> "${ERROR_LOG}" || true
}

# --- MCP config check ---
MCP_CHECK_PATHS=("${MCP_CONFIG}" "${HOME}/.claude.json")
HAS_SITE_MCP=0
for p in "${MCP_CHECK_PATHS[@]}"; do
    if [ -f "${p}" ] && grep -q '"site-b-wordpress"' "${p}" 2>/dev/null; then
        HAS_SITE_MCP=1
        break
    fi
done
if [ ${HAS_SITE_MCP} -ne 1 ]; then
    ERR_MSG="site-b blog-post-publish cron aborted: site-b-wordpress MCP not found in any of: ${MCP_CHECK_PATHS[*]}. Install/register the MCP before running again."
    echo "[${TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
    notify_discord_error "${ERR_MSG}"
    exit 1
fi

# --- Pre-flight auth check ---
if [ -x "${AUTH_CHECK}" ]; then
    AUTH_OUTPUT=$("${AUTH_CHECK}" --alert --job-name "${JOB_NAME}" 2>&1) || true
    if echo "${AUTH_OUTPUT}" | grep -q "FAILURE"; then
        echo "[${TIMESTAMP}] Auth pre-flight: token(s) expired" >> "${LOG_FILE}"
        echo "${AUTH_OUTPUT}" >> "${LOG_FILE}"
    fi
fi

# --- Reap stale claims before picking ---
# A run that dies without calling picker.py fail leaves "in-progress: <date>" in
# notes forever, and cmd_next skips such rows. Stale claims can
# exhaust the eligible queue. Release any claim older than 2 days.
REAP_OUT=$(python3 "${PICKER}" reap --max-age-days 2 2>> "${ERROR_LOG}" || true)
echo "[${TIMESTAMP}] Reaper: ${REAP_OUT}" >> "${LOG_FILE}"
REAP_COUNT=$(printf '%s' "${REAP_OUT}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read()).get("count",0))' 2>/dev/null || echo 0)
if [ "${REAP_COUNT}" != "0" ] && [ -n "${REAP_COUNT}" ]; then
    notify_discord_error "site-b blog-post-publish: reaped ${REAP_COUNT} stale in-progress claim(s), rows are pickable again. Details: ${REAP_OUT}"
fi

# --- Pick next pipeline row ---
# Fail closed. Exit code 3 means an empty queue. Any other non-zero code
# means the picker failed. Suppressing the exit code with "|| true" can
# make a failed sheet read look like an empty queue and prevent
# the appropriate failure alert.
PICKER_JSON=$(python3 "${PICKER}" next 2>> "${ERROR_LOG}") || PICKER_RC=$?
PICKER_RC=${PICKER_RC:-0}
if [ "${PICKER_RC}" -ne 0 ] && [ "${PICKER_RC}" -ne 3 ]; then
    PICKER_ERR=$(tail -5 "${ERROR_LOG}" 2>/dev/null | tr '\n' ' ')
    echo "[${TIMESTAMP}] Picker FAILED rc=${PICKER_RC} (NOT an empty queue): ${PICKER_ERR}" >> "${LOG_FILE}"
    notify_discord_error "site-b blog-post-publish: picker FAILED rc=${PICKER_RC}. This is NOT an empty queue; nothing was claimed. Detail: ${PICKER_ERR}"
    exit 1
fi
if [ -z "${PICKER_JSON}" ] || echo "${PICKER_JSON}" | grep -q '"error"'; then
    echo "[${TIMESTAMP}] No pipeline rows eligible. Run research to refill the queue." >> "${LOG_FILE}"
    echo "[${TIMESTAMP}] Picker output: ${PICKER_JSON}" >> "${LOG_FILE}"
    # A successful exit with only a log entry can leave an empty queue
    # unnoticed across repeated scheduled runs.
    # Avoid repeating the same notification every day while the condition
    # persists. Treat an empty queue as a
    # state, not an event: alert when it first goes empty, then remind weekly.
    # The stamp is cleared on the next real pick, so the next drain alerts again.
    ALERT_STAMP="${LOG_DIR}/.${JOB_NAME}-empty-queue-alerted"
    TODAY=$(date '+%Y-%m-%d')
    LAST_ALERT=$(cat "${ALERT_STAMP}" 2>/dev/null || true)
    DAYS_SINCE=$(python3 -c 'import sys,datetime as d
try: print((d.date.fromisoformat(sys.argv[2])-d.date.fromisoformat(sys.argv[1])).days)
except Exception: print(999)' "${LAST_ALERT:-x}" "${TODAY}")
    if [ "${DAYS_SINCE}" -ge 7 ]; then
        notify_discord_error "site-b blog-post-publish: queue empty (no_eligible_rows). Nothing to publish; this reminder repeats weekly until research refills the queue or blocked rows are released. Picker: ${PICKER_JSON}"
        echo "${TODAY}" > "${ALERT_STAMP}"
    else
        echo "[${TIMESTAMP}] Empty-queue alert suppressed (last alert ${LAST_ALERT}, ${DAYS_SINCE}d ago; weekly cadence)." >> "${LOG_FILE}"
    fi
    exit 0
fi

SLUG=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["slug"])' 2>> "${ERROR_LOG}" || true)
PRIMARY_KEYWORD=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["primary_keyword"])' 2>> "${ERROR_LOG}" || true)
WORKING_TITLE=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["title"])' 2>> "${ERROR_LOG}" || true)
ARCHETYPE=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["archetype"])' 2>> "${ERROR_LOG}" || true)
LANE=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["lane"])' 2>> "${ERROR_LOG}" || true)
CATEGORY=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["categories"])' 2>> "${ERROR_LOG}" || true)

if [ -z "${SLUG}" ]; then
    ERR_MSG="site-b blog-post-publish cron: picker returned malformed JSON: ${PICKER_JSON}"
    echo "[${TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
    notify_discord_error "${ERR_MSG}"
    exit 1
fi

echo "[${TIMESTAMP}] Selected slug ${SLUG}: ${WORKING_TITLE} (${ARCHETYPE}, ${LANE})" >> "${LOG_FILE}"
rm -f "${LOG_DIR}/.${JOB_NAME}-empty-queue-alerted"  # queue refilled: re-arm the empty-queue alert

# --- Build agent prompt ---
PIPELINE_JSON_ESCAPED=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys; print(json.dumps(json.loads(sys.stdin.read()), indent=2))')

read -r -d '' CLAUDE_PROMPT << 'PROMPT_EOF' || true
Run an automated site-b new blog post publish for this planned row from the unified Blog Posts tab:

PIPELINE_ROW_JSON_PLACEHOLDER

Slug: SLUG_PLACEHOLDER
Primary keyword: PRIMARY_KEYWORD_PLACEHOLDER
Working title: WORKING_TITLE_PLACEHOLDER
Archetype: ARCHETYPE_PLACEHOLDER
Lane: LANE_PLACEHOLDER
Category: CATEGORY_PLACEHOLDER

Mode: auto-publish (cron automation). Proceed only if documented standing authorization covers this job and satisfies the human approval requirement. Otherwise stop for approval. All verification gates remain mandatory.

Before verification, save /tmp/site-b-evidence-<post-id>.json following reference/content-evidence-contract.md. Bind it to the final raw WordPress body SHA256 and post id; include intent, useful_asset, original_contribution, editorial_review, authorship, claims, and original date. Do not fabricate review or source receipts. Verifier and tripwire load that receipt automatically.

Follow the full site-b blog-post-publish skill workflow at x_System/Skills/marketing/websites/site-b/blog-post-publish/SKILL.md. Read that file first and execute every step in order. The picker has already claimed this row (notes contains "in-progress: <date>"); do not re-claim.

Key cron rules:

1. Use the site-b-wordpress MCP for content operations (create draft, read, update). The MCP does not expose author or status=publish. Use the WordPress REST API directly (HTTP Basic authentication using the configured WordPress username and application password from the approved secret provider) for media uploads, author assignment, status flips to publish, and the post date.
3. Preserve documented authorship. Assign an expert only when their actual contribution or review is documented in the evidence receipt.
4. Preserve existing date and date_gmt on refresh. New posts use the actual publication timestamp. WordPress modified timestamps must reflect the substantive save. Never randomize or backdate.
4a. Draft self-check. Catch correctable mechanical errors before final verification. Before the gate below, run the same verifier command once as a self-check. For any FAIL in these mechanical checks, fix the DRAFT (never publish during this step), then rebuild the evidence receipt so body_sha256 matches the new body: external_citations_present (each claims[].claim must be a sentence copied character for character from the final visible body, and its source_url must be a link in the body; fix the receipt or the body sentence, never invent support), headings_in_wp_block, schema_in_script_tags, figure_has_margin_style, faq_qa_tight_spacing, seo_meta_description_set, internal_links_resolve, title_body_coherence, date_within_window. At most two self-check rounds. Do not use this step to bypass a substantive failure (SERP authority, cannibalization, slug taken, evidence you cannot support); stop on those.
4b. Run the pre-publish verifier gate before publishing:
   python3 x_System/Skills/marketing/websites/site-b/blog-post-publish/verifier/verify.py --post-id <id> --mode pre-publish --slug SLUG_PLACEHOLDER --run-date $(date +%Y-%m-%d) --max-date-age-days 7 --format json
   Rule: this gate run is final. Only verifier-approved non-applicability skips are acceptable. If verifier reports 0 FAIL, publish only if the owner has recorded permission for this job; otherwise save the draft and tell the owner it is ready. If ANY FAIL, output SITE_B_POST_FAILED: SLUG_PLACEHOLDER <failed-check-names> and stop.
5. After publishing, capture screenshots via the refresh screenshot_qa.py script and visually inspect them. The wrapper will independently re-run the tripwire after your run completes.
6. Slug uniqueness: Before publishing, check for existing content and redirects by confirming HEAD https://site-b.example/SLUG_PLACEHOLDER/ returns 404. If 200/301, output SITE_B_POST_FAILED with reason "slug_taken_at_publish_time" and call `python3 SKILL_DIR/scripts/picker.py block SLUG_PLACEHOLDER slug_taken_at_publish_time` before stopping.
7. SERP re-check: re-run the SERP overview at draft time. If the archetype has materially shifted, adjust the outline. If the SERP is now dominated by an authoritative source the site cannot compete with, call `picker.py block` and stop.
8. Sheet writeback: after a successful publish AND the post-publish tripwire returns 0 FAIL, call ONCE (no separate append step; the row already exists from research):
   - `python3 SKILL_DIR/scripts/picker.py complete SLUG_PLACEHOLDER --post-id <id> --live-url <live-url> --featured-media <attachment_id> --word-count <n> --title "<final-title>" --categories "<comma-separated names>" --tags "<comma-separated names>"`
   The picker promotes the row from current_or_future=future to current and fills in post_id, url, title, categories, tags, featured_media, word_count_est, published_date, modified_date, status, last_audit_date.
9. Discord notification: after the publish AND the post-publish tripwire pass, post the root + thread change log to Discord #content (channel 100000000001057723) via x_System/Scripts/notify.py per the SKILL.md Step 17 template.
10. JSON-LD schema MUST be wrapped in `<!-- wp:html --><script type="application/ld+json">...</script><!-- /wp:html -->`. Never in `<div>`. Verifier check `schema_in_script_tags` enforces.
11. Schema must identify the actual page and documented author. FAQ schema is optional and must match useful visible questions exactly.
12. Categories: pick from `site-b/blog-refresh/verifier/site-b-categories-allowlist.json`. NEVER create a new category.
13. Slug evergreen rule: NEVER include year, month, current/latest/now/today/this/best tokens. Verifier check `slug_is_evergreen` enforces.

At the very end of your output, emit exactly one of these status lines:
SITE_B_POST_COMPLETE: <live-url>
SITE_B_POST_FAILED: SLUG_PLACEHOLDER <reason>
PROMPT_EOF

# Substitute placeholders
CLAUDE_PROMPT="${CLAUDE_PROMPT//SLUG_PLACEHOLDER/${SLUG}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//PRIMARY_KEYWORD_PLACEHOLDER/${PRIMARY_KEYWORD}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//WORKING_TITLE_PLACEHOLDER/${WORKING_TITLE}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//ARCHETYPE_PLACEHOLDER/${ARCHETYPE}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//LANE_PLACEHOLDER/${LANE}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//CATEGORY_PLACEHOLDER/${CATEGORY}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//SKILL_DIR/${SKILL_DIR}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//PIPELINE_ROW_JSON_PLACEHOLDER/${PIPELINE_JSON_ESCAPED}}"

# --- Temp file for output ---
RUN_OUTPUT=$(mktemp "/tmp/${JOB_NAME}-XXXXXX.log")
trap 'rm -f "${RUN_OUTPUT}"' EXIT TERM

# --- Pre-flight: clear debris from a previous FAILED attempt on this slug ---
# The workflow creates the draft and uploads the hero BEFORE the pre-publish
# verifier runs, so a verifier failure leaves both behind. On the next run the
# same slug is re-picked, a second draft + second hero are created, and the run
# then fails deterministically on slug_not_in_use and hero_no_orphan_uploads
# against its own leftovers. Cleaning first makes retries idempotent.
# Only trashes DRAFTS; a published post owning the slug exits 1 for a human.
CLEANUP="${SKILL_DIR}/scripts/cleanup_stale_attempt.py"
if [ -f "${CLEANUP}" ]; then
    CLEANUP_OUT=$(python3 "${CLEANUP}" --slug "${SLUG}" --row-title "${WORKING_TITLE}" 2>> "${ERROR_LOG}") || CLEANUP_RC=$?
    CLEANUP_RC=${CLEANUP_RC:-0}
    printf '%s\n' "${CLEANUP_OUT}" >> "${LOG_FILE}"
    if [ "${CLEANUP_RC}" -eq 4 ]; then
        # This row's own earlier run published the post, then died before the sheet
        # writeback. Reconcile the existing publication without blocking the row.
        RECON_JSON=$(printf '%s\n' "${CLEANUP_OUT}" | sed -n 's/^RECONCILE //p' | tail -1)
        RECON_ARGS=()
        while IFS= read -r -d '' ARG; do RECON_ARGS+=("${ARG}"); done < <(printf '%s' "${RECON_JSON}" | python3 -c 'import json,sys
d=json.loads(sys.stdin.read()); a=["--post-id",str(d["post_id"]),"--live-url",d["live_url"],"--title",d["title"],"--published-date",d["published_date"]]
a+= ["--featured-media",str(d["featured_media"])] if d.get("featured_media") else []
sys.stdout.write("".join(x+"\0" for x in a))' 2>> "${ERROR_LOG}")
        if [ "${#RECON_ARGS[@]}" -gt 0 ] && python3 "${PICKER}" complete "${SLUG}" "${RECON_ARGS[@]}" >> "${LOG_FILE}" 2>> "${ERROR_LOG}"; then
            echo "[${TIMESTAMP}] Reconciled ${SLUG}: already published by an earlier run; sheet updated, nothing republished." >> "${LOG_FILE}"
            notify_discord_error "site-b blog-post-publish: ${SLUG} was already live from an earlier run that crashed before its sheet writeback. Sheet row reconciled as published; nothing was changed on the site. ${RECON_JSON}"
        else
            python3 "${PICKER}" block "${SLUG}" "reconcile_writeback_failed" >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || true
            notify_discord_error "site-b blog-post-publish: ${SLUG} is live from an earlier run but the sheet reconcile FAILED; row blocked. ${RECON_JSON}"
        fi
        exit 0
    fi
    if [ "${CLEANUP_RC}" -eq 1 ]; then
        ERR_MSG="site-b blog-post-publish aborted for ${SLUG}: a non-draft post already owns the slug. ${CLEANUP_OUT}"
        echo "[${TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
        python3 "${PICKER}" block "${SLUG}" "slug_owned_by_live_post" >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || true
        notify_discord_error "${ERR_MSG}"
        exit 1
    fi
fi

echo "" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"
echo "[${TIMESTAMP}] Starting ${JOB_NAME} for slug ${SLUG}" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"

# --- Run agent ---
EXIT_CODE=0
"${VAULT}/x_System/Assistant/scripts/invoke-agent.sh" "${CLAUDE_PROMPT}" \
    > "${RUN_OUTPUT}" 2>> "${ERROR_LOG}" \
    || EXIT_CODE=$?

cat "${RUN_OUTPUT}" >> "${LOG_FILE}"
END_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

# --- Parse final status ---
STATUS_LINE=$(grep -E "^SITE_B_POST_(COMPLETE|FAILED):" "${RUN_OUTPUT}" | tail -1 || true)

if [ ${EXIT_CODE} -ne 0 ] || [ -z "${STATUS_LINE}" ]; then
    ERR_MSG="site-b blog-post-publish failed for slug ${SLUG}. Exit ${EXIT_CODE}. Status line: ${STATUS_LINE:-<missing>}."
    echo "[${END_TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
    python3 "${PICKER}" fail "${SLUG}" "runner_exit_${EXIT_CODE}_or_missing_status" 2>> "${ERROR_LOG}" || true
    notify_discord_error "${ERR_MSG}"
    exit 1
fi

if echo "${STATUS_LINE}" | grep -q "^SITE_B_POST_FAILED:"; then
    REASON=$(echo "${STATUS_LINE}" | sed -E 's/^SITE_B_POST_FAILED:[[:space:]]*//')
    echo "[${END_TIMESTAMP}] Agent reported failure: ${REASON}" >> "${LOG_FILE}"
    # Release the claim unconditionally in the wrapper because
    # an agent may stop at the verifier without calling picker.py fail. The
    # row then retains its "in-progress: <date>" marker, and cmd_next skips rows whose
    # notes contain "in-progress". An unreleased claim can stall the entire
    # pipeline when no other rows are eligible.
    # picker.py fail strips the marker and records
    # the reason, and is idempotent, so calling it here is safe even when the agent
    # already did.
    python3 "${PICKER}" fail "${SLUG}" "${REASON}" >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || true
    notify_discord_error "site-b blog-post-publish reported failure for slug ${SLUG}: ${REASON}"
    exit 1
fi

# --- COMPLETE path: extract the published live URL and verify ---
LIVE_URL=$(echo "${STATUS_LINE}" | sed -E 's/^SITE_B_POST_COMPLETE:[[:space:]]*//')
echo "[${END_TIMESTAMP}] Agent reports SITE_B_POST_COMPLETE: ${LIVE_URL}" >> "${LOG_FILE}"

# Extract WP post id from agent output (agent should emit WP_POST_ID: <id>)
WP_POST_ID=$(grep -E "^WP_POST_ID:" "${RUN_OUTPUT}" | tail -1 | sed -E 's/^WP_POST_ID:[[:space:]]*//' || true)
if [ -z "${WP_POST_ID}" ]; then
    # Fall back to picker status (the agent should have called picker.complete which writes post_id)
    WP_POST_ID=$(python3 "${PICKER}" status "${SLUG}" 2>/dev/null | python3 -c 'import json,sys; d=json.loads(sys.stdin.read()); print(d.get("post_id",""))' 2>/dev/null || true)
fi

if [ -n "${WP_POST_ID}" ]; then
    # --- Wrapper-side tripwire (belt-and-braces; agent should have run it too) ---
    echo "[${END_TIMESTAMP}] Running wrapper-side tripwire for post ${WP_POST_ID}..." >> "${LOG_FILE}"
    TRIPWIRE_OUT=$(python3 "${TRIPWIRE}" --post-id "${WP_POST_ID}" --slug "${SLUG}" --run-date "$(date +%Y-%m-%d)" 2>&1 || true)
    echo "${TRIPWIRE_OUT}" >> "${LOG_FILE}"
    if ! echo "${TRIPWIRE_OUT}" | grep -qx "TRIPWIRE_OK"; then
        ERR_MSG="site-b blog-post-publish tripwire failed for post ${WP_POST_ID} (slug ${SLUG}); published status preserved. Inspect logs: ${LOG_FILE}"
        echo "[${END_TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
        python3 "${PICKER}" fail "${SLUG}" "tripwire_failed_live_status_preserved" 2>> "${ERROR_LOG}" || true
        notify_discord_error "${ERR_MSG}"
        exit 1
    fi
else
    notify_discord_error "site-b blog-post-publish cannot verify completion: missing WP_POST_ID for ${SLUG}."
    exit 1
fi

echo "[${END_TIMESTAMP}] site-b blog-post-publish completed: ${LIVE_URL}" >> "${LOG_FILE}"
exit 0
