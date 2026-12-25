#!/usr/bin/env bash
# run-site-b-blog-refresh.sh - Automated site-b blog refresh cron wrapper
#
# Picks the next post from the site-b sheet-backed queue via picker.py, runs the
# the blog-refresh skill in auto-publish mode, and only posts Slack after the
# pre-publish verifier and post-publish tripwire pass.

set -euo pipefail

trap 'echo "[$(date "+%Y-%m-%d %H:%M:%S %Z")] Received SIGTERM" >> "${LOG_FILE:-/dev/null}"; exit 143' TERM

# --- Config ---
VAULT="__HARNESS_HOME__"
export JOB_NAME="site-b-blog-refresh"  # the router picks the account by job scope
LOG_DIR="${VAULT}/x_System/Assistant/logs"
LOG_FILE="${LOG_DIR}/${JOB_NAME}.log"
ERROR_LOG="${LOG_DIR}/${JOB_NAME}-error.log"
PICKER="${VAULT}/x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/picker.py"
MCP_CONFIG="${VAULT}/.mcp.json"
SEND_MSG="${VAULT}/x_System/Scripts/notify.py"
AUTH_CHECK="${VAULT}/x_System/Assistant/scripts/check-auth-health.sh"
TRIPWIRE="${VAULT}/x_System/Skills/marketing/websites/site-b/blog-refresh/verifier/tripwire.py"
GET_SECRET="${VAULT}/x_System/Scripts/get-secret.sh"
SLACK_POSTER="${VAULT}/x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py"
SLACK_CHANNEL="C0EXMRD000"  # Enable posting to this channel only with the owner's approval.
CLAUDE_BIN="${CLAUDE_BIN:-/opt/homebrew/bin/claude}"

# Reasons that indicate a PERMANENT failure that must NEVER be retried or
# re-queued: guest posts, third-party authored content, and similar. These are
# routed to `picker.py skip` (status=skipped, excluded from cmd_next forever)
# instead of `picker.py fail` (status=failed, which the site-b picker treats as
# eligible again -> infinite re-queue against a post that can never pass).
# Prevent infinite retries for guest-authored posts (third-party author,
# signed content) when the generic-FAILED else branch calls
# `picker fail`, overwriting the agent's `skip` back to `failed`.
# See memory feedback_no_autorefresh_guest_posts.
PERMANENT_FAIL_RE='guest[_ -]?post|no[_ -]?autorefresh|misattribut|one-way door|third[_ -]?party|permanent'

mkdir -p "${LOG_DIR}"

# --- Size-capped log rotation ---
# Rotate at the very top of the run, BEFORE any writer opens the log via >>, so
# no process holds the fd yet and a plain mv is safe. Caps each log at ~50 MB and
# keeps one previous generation (.1). Prevents the unbounded growth that left
# the error log growing without bound (library warnings, fallback noise, tool dumps).
LOG_MAX_BYTES=52428800
rotate_if_big() {
    local f="$1"
    [ -f "${f}" ] || return 0
    local sz
    sz=$(stat -f%z "${f}" 2>/dev/null || stat -c%s "${f}" 2>/dev/null || echo 0)
    if [ "${sz}" -gt "${LOG_MAX_BYTES}" ]; then
        mv -f "${f}" "${f}.1" 2>/dev/null || : > "${f}"
        echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] rotated ${f##*/} (${sz} bytes) -> ${f##*/}.1" >> "${f}"
    fi
}
rotate_if_big "${LOG_FILE}"
rotate_if_big "${ERROR_LOG}"

TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

if [ -z "${DELAY_MINUTES:-}" ]; then
    DELAY_MINUTES=0
fi
echo "[${TIMESTAMP}] site-b blog refresh scheduled. Sleeping ${DELAY_MINUTES} minutes before starting." >> "${LOG_FILE}"
if [ "${DELAY_MINUTES}" -gt 0 ]; then
    sleep $(( DELAY_MINUTES * 60 ))
fi

TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "[${TIMESTAMP}] Waking up. Starting site-b blog refresh run." >> "${LOG_FILE}"

# Shared Slack mrkdwn canonicalizer (verbatim port of run-blog-refresh.sh's
# wrap_bare_urls): bare URLs -> <>, bare domains/emails ->
# backticks, non-entity angles + bare & encoded. Without it, Slack auto-links
# bare tokens on store, mutating the text and tripping post_with_gate's
# bare-token preflight / post-send integrity check, so the post silently dies.
WRAP_BARE_URLS="${VAULT}/x_System/Skills/utilities/api/slack-api/scripts/wrap_bare_urls.py"

# --- Helper for early-error Slack notifications ---
notify_slack_error() {
    local err_text="$1"
    err_text=$(printf '%s' "${err_text}" | python3 "${WRAP_BARE_URLS}")
    CALLING_SKILL="marketing/websites/site-b/blog-refresh" \
        python3 "${SLACK_POSTER}" \
        --token-keychain-account slack-bot-token \
        --channel "${SLACK_CHANNEL}" \
        --text "${err_text}" 2>> "${ERROR_LOG}" || true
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
    ERR_MSG=":no_entry: site-b blog-refresh cron aborted: site-b-wordpress MCP not found in any of: ${MCP_CHECK_PATHS[*]}. Install/register the MCP before running again."
    echo "[${TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
    notify_slack_error "${ERR_MSG}"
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

# --- Pre-flight WordPress credential gate ---
# Avoid wasting all three attempts when the WP
# credential could not be resolved: `site-b-wp-username` / `site-b-wp-app-password`
# lived ONLY in the login keychain, which an unattended launchd job cannot get
# an authorization prompt answered for. If a run does not fail fast, it wastes retries and time.
# Credential lookup must stay strictly inside the configured keychain resolver
# and never fall back to external credential stores or other hosts.

#
# So: prove the credential works BEFORE handing the post to the agent. A miss
# aborts in seconds with the exact one-line remediation instead of three
# doomed attempts, and the queue row is left untouched (never claimed, never
# marked failed), so the post stays eligible for the next run.
SITE_B_AUTH_DIR="${VAULT}/x_System/Skills/marketing/websites/site-b/blog-refresh/scripts"
CRED_PROBE=$(SITE_B_AUTH_DIR="${SITE_B_AUTH_DIR}" python3 - <<'PY' 2>>"${ERROR_LOG}" || true
import base64, os, sys, urllib.error, urllib.request
sys.path.insert(0, os.environ["SITE_B_AUTH_DIR"])
try:
    from site_b_auth import get_wp_credentials
    user, password = get_wp_credentials()
except Exception as exc:
    print(f"UNRESOLVED {type(exc).__name__}: {exc}")
    sys.exit(0)
token = base64.b64encode(f"{user}:{password}".encode()).decode()
req = urllib.request.Request(
    "https://site-b.example/wp-json/wp/v2/users/me?context=edit",
    headers={"Authorization": f"Basic {token}", "User-Agent": "site-b-blog-refresh-preflight/1.0"},
)
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        print("OK" if resp.status == 200 else f"UNEXPECTED HTTP {resp.status}")
except urllib.error.HTTPError as exc:
    print(f"REJECTED HTTP {exc.code}")
except Exception as exc:
    # A server can accept TLS then stall. A transport problem is not proof
    # the credential is bad, so let the run proceed and let the backup step's
    # own bounded retry policy decide.
    print(f"INDETERMINATE {type(exc).__name__}")
PY
)
case "${CRED_PROBE}" in
    OK*|INDETERMINATE*)
        echo "[${TIMESTAMP}] WP credential pre-flight: ${CRED_PROBE:-empty}" >> "${LOG_FILE}"
        ;;
    *)
        ERR_MSG=":no_entry: site-b blog-refresh cron aborted before picking a post: the site-b WordPress credential could not be resolved (${CRED_PROBE:-no probe output}). Nothing was claimed or changed. Check the credential resolver on the host machine. If using the guarded macOS Keychain resolver, ensure the WordPress username and app password are available to unattended jobs through the System keychain."
        echo "[${TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
        notify_slack_error "${ERR_MSG}"
        exit 1
        ;;
esac

# --- Pick next post ---
if [ -n "${SITE_B_BLOG_REFRESH_POST_ID:-}" ]; then
    PICKER_JSON=$(python3 "${PICKER}" status "${SITE_B_BLOG_REFRESH_POST_ID}" 2>> "${ERROR_LOG}" || true)
    if [ -n "${PICKER_JSON}" ] && ! echo "${PICKER_JSON}" | grep -q '"error"'; then
        python3 "${PICKER}" claim "${SITE_B_BLOG_REFRESH_POST_ID}" >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || true
    fi
else
    # FAIL-CLOSED: keep the picker's exit code. 3 means the
    # queue is genuinely empty; any other non-zero means the picker could not
    # read the sheet at all. Swallowing that with "|| true" is what made three
    # runs report "queue exhausted" and exit 0 while a Sheets API error
    # went unalarmed and nothing published.
    PICKER_JSON=$(python3 "${PICKER}" next 2>> "${ERROR_LOG}") || PICKER_RC=$?
    PICKER_RC=${PICKER_RC:-0}
    if [ "${PICKER_RC}" -ne 0 ] && [ "${PICKER_RC}" -ne 3 ]; then
        PICKER_ERR=$(tail -5 "${ERROR_LOG}" 2>/dev/null | tr '\n' ' ')
        ERR_MSG=":no_entry: site-b blog-refresh cron: picker FAILED rc=${PICKER_RC} (this is NOT an empty queue). Nothing was claimed. Detail: ${PICKER_ERR}"
        echo "[${TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
        notify_slack_error "${ERR_MSG}"
        exit 1
    fi
fi
if [ -z "${PICKER_JSON}" ] || echo "${PICKER_JSON}" | grep -q '"error"'; then
    echo "[${TIMESTAMP}] No posts available to refresh. Queue exhausted or all failed/skipped (picker rc=${PICKER_RC:-0}, clean exit)." >> "${LOG_FILE}"
    echo "[${TIMESTAMP}] Picker output: ${PICKER_JSON}" >> "${LOG_FILE}"
    exit 0
fi

POST_URL=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["url"])' 2>> "${ERROR_LOG}" || true)
POST_ID=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["post_id"])' 2>> "${ERROR_LOG}" || true)
POST_SLUG=$(printf '%s' "${PICKER_JSON}" | python3 -c 'import json,sys;print(json.loads(sys.stdin.read())["slug"])' 2>> "${ERROR_LOG}" || true)

if [ -z "${POST_URL}" ] || [ -z "${POST_ID}" ]; then
    ERR_MSG=":no_entry: site-b blog-refresh cron: picker returned malformed JSON: ${PICKER_JSON}"
    echo "[${TIMESTAMP}] ${ERR_MSG}" >> "${LOG_FILE}"
    notify_slack_error "${ERR_MSG}"
    exit 1
fi

echo "[${TIMESTAMP}] Selected post: ${POST_URL} (id=${POST_ID}, slug=${POST_SLUG})" >> "${LOG_FILE}"

# --- Build Claude prompt ---
read -r -d '' CLAUDE_PROMPT << 'PROMPT_EOF' || true
Run an automated site-b blog refresh on this post: POST_URL_PLACEHOLDER
Post ID: POST_ID_PLACEHOLDER
Slug: POST_SLUG_PLACEHOLDER

Mode: draft (scheduled run). Save the refreshed post as a draft for the owner to approve. Publish only if the owner has recorded permission for this job.

Before verification, save /tmp/site-b-evidence-<post-id>.json following reference/content-evidence-contract.md. Bind it to the final raw WordPress body SHA256 and post id; include intent, useful_asset, original_contribution, editorial_review, authorship, claims, and original date. Do not fabricate review or source receipts. Verifier and tripwire load that receipt automatically.

Follow the full site-b blog-refresh skill workflow at x_System/Skills/marketing/websites/site-b/blog-refresh/SKILL.md. Read that file first and execute every step in order.

Key cron rules:

1. Always back up the live post first via scripts/backup_live_post.py. Capture the backup markdown path; you must emit it in your output.
2. Use the site-b-wordpress MCP for reads and payload validation when available. For an existing published post, NEVER call `update_ai_post_draft`, even temporarily: that mutation can re-derive the slug or category path and create a canonical redirect loop. Stage locally, validate with the MCP, and save the live article only through `scripts/save_site_b_post.py --post-id <id> --body-path <path>`, with the original status preserved and no slug or category field. The MCP save path also strips JSON-LD `<script>` wrappers on some posts, which fails `schema_in_script_tags`. The helper uses the authenticated WordPress REST path and stops for review if a security control blocks the request. It refetches the post and requires exact body survival. Use WordPress REST directly for media uploads; use the helper for the final JSON-LD-preserving body, author, featured media, date, and status payload. Immediately confirm the locked permalink still returns a direct HTTP 200 before running the full verifier.
3. Preserve documented authorship. Assign an expert only when their actual contribution or review is documented in the evidence receipt.
4. Preserve existing date and date_gmt on refresh. New posts use the actual publication timestamp. WordPress modified timestamps must reflect the substantive save. Never randomize or backdate.
5. Run the pre-publish verifier before publishing:
   python3 x_System/Skills/marketing/websites/site-b/blog-refresh/verifier/verify.py --post-id POST_ID_PLACEHOLDER --mode pre-publish --backup-path "<backup md path>" --run-date $(date +%Y-%m-%d) --format json
   Rule: only verifier-approved non-applicability skips are acceptable. If the verifier reports 0 FAIL, save the draft and tell the owner it is ready. Publish only if the owner has recorded permission for this job. If there is ANY FAIL, do NOT publish. Output SITE_B_BLOG_REFRESH_FAILED: POST_URL_PLACEHOLDER <failed-check-names> and stop.
6. After publishing, run the post-publish tripwire and screenshot QA (SKILL.md Step 13.5). The wrapper will independently re-run the tripwire after your run completes as a belt-and-braces check.
7. Lane detection: site-b has 2 lanes (standard + quickbooks). Read the post's WP categories and apply the matching lane rules from SKILL.md.
8. Slack: do NOT post to Slack yourself. The wrapper posts both the root notification and a threaded change log to the website Slack channel only after its own gates pass.
9. Emit the Slack drafts as text blocks in your output using the exact markers below.

==========================================================================
HARD OUTPUT CONTRACT (READ THIS FIRST)
==========================================================================
Your output MUST contain, in this order:

  1. BACKUP_PATH: <absolute path to the backup markdown file>   (single line)
  2. WP_POST_ID: <the integer post id of the published post>     (single line)
  3. SLACK_DRAFT_ROOT_BEGIN ... SLACK_DRAFT_ROOT_END             (root post text)
  4. SLACK_DRAFT_THREAD_BEGIN ... SLACK_DRAFT_THREAD_END         (full change log)
  5. Final status line: exactly one of
        SITE_B_BLOG_REFRESH_COMPLETE: POST_URL_PLACEHOLDER
        SITE_B_BLOG_REFRESH_FAILED: POST_URL_PLACEHOLDER <reason>

The wrapper rejects the run and marks the run failed while preserving live status if any of these are missing or out of order.

Emit the Slack drafts verbatim with these markers:

SLACK_DRAFT_ROOT_BEGIN
site-b blog refresh published: <https://site-b.example/<slug>/|<title>>
Post ID: <id> | Date: <date> | Author: <documented author> | Categories: <category names> | Lane: <standard|quickbooks>
Pre-publish verifier: VERIFIER_PASSED_PLACEHOLDER/VERIFIER_TOTAL_PLACEHOLDER PASS (VERIFIER_SKIPPED_PLACEHOLDER skipped)
SLACK_DRAFT_ROOT_END

SLACK_DRAFT_THREAD_BEGIN
<full refresh report: every content change, link fix, hero plus inline image set, metadata changes, lane decision, categories carried forward, verifier output summary>
SLACK_DRAFT_THREAD_END

The wrapper substitutes the VERIFIER_*_PLACEHOLDER tokens with real counts from the post-publish tripwire. Emit them verbatim. Do NOT call the Slack send script yourself.

CATEGORIES RULES (HARD):
- Fetch the existing WP category list first: GET /wp/v2/categories?per_page=100 (paginate if needed).
- Carry forward the existing categories of the original post. Do not invent new ones.
- NEVER POST to /wp/v2/categories to create a new category. If you genuinely need one, output SITE_B_BLOG_REFRESH_FAILED with reason "categories: needs new category <slug>" and stop.

SLUG RULES (HARD, learned from an earlier cron regression):
- NEVER change the post slug during refresh. The original slug is POST_SLUG_PLACEHOLDER.
- Without automatic redirects, changing the slug can break external backlinks and return a 404.
- Do NOT include `slug` in your update payload. WP preserves the original when omitted.
- Verifier check `slug_preserved` enforces. Any FAIL here blocks publish.

CATEGORY RULES (HARD, addendum to existing CATEGORIES section):
- NEVER change the post's WP category assignment during refresh. The original categories must be carried forward verbatim.
- If categories are part of the permalink, changing them can move the URL and break backlinks without a redirect.

SHEET RULES (HARD, learned from an earlier sheet-pollution audit):
- DO NOT edit the site-b Master Content Database Google Sheet (GOOGLE_FILE_ID) directly.
- The ONLY way to update the Sheet is via picker.py subcommands: `picker.py complete <post_id>`, `picker.py fail <post_id> <reason>`, `picker.py skip <post_id> <reason>`. These touch only the refresh_status, refresh_completed_on, refresh_due_date columns.
- NEVER write the new slug, new title, new categories, new tags, or any other content-derived value back to the Sheet. The Sheet is the queue, not the canonical content source.

FAQ Q/A SPACING RULES (HARD, learned from an earlier cron regression):
- Inside the Frequently Asked Questions H2 region, each Q/A pair MUST use these inline styles. Q tight to A, modest gap above each new Q.

  <!-- wp:heading {"level":3} -->
  <h3 style="margin-top:0.75em; margin-bottom:0;">Question?</h3>
  <!-- /wp:heading -->
  <!-- wp:paragraph -->
  <p style="margin-top:0.25em; margin-bottom:0;">Answer.</p>
  <!-- /wp:paragraph -->

- The 0.75em margin-top on H3 is the ONLY pair separator. P has 0 bottom margin to keep separation between pairs small but visible.
- Without these inline styles, default margins blow out vertical space and the FAQ block dominates the page.
- Apply this on EVERY Q/A pair inside the FAQ block. The JSON-LD FAQPage schema block is unaffected.
- Verifier check `faq_qa_tight_spacing` enforces. Any FAIL here blocks publish.

FIGURE / IMAGE BLOCK RULES (HARD, learned from an earlier cron regression):
- Every `<figure>` block in the body MUST include inline style for vertical spacing. Exact form:

  <!-- wp:image {"id":<attachment_id>,"sizeSlug":"large","linkDestination":"none"} -->
  <figure class="wp-block-image size-large" style="margin-top:2.5em; margin-bottom:2.5em;"><img src="<source_url>" alt="<alt_text>" class="wp-image-<attachment_id>"/></figure>
  <!-- /wp:image -->

- Without `style="margin-top:2.5em; margin-bottom:2.5em;"` the site-b theme renders images flush against the H2 above and the paragraph below; the visual rhythm is broken.
- Apply this to EVERY wp-block-image figure in the body. These are inline images only. The hero lives exclusively in `featured_media` because the site-b theme auto-renders it above the body. Never embed the hero in `post_content`.
- Verifier check `figure_has_margin_style` enforces. Any FAIL here blocks publish.

JSON-LD SCHEMA RULES (HARD, learned from an earlier cron regression):
- EVERY JSON-LD block (Author Person schema AND FAQPage schema) MUST be wrapped EXACTLY like this:

  <!-- wp:html -->
  <script type="application/ld+json">
  {"@context": "https://schema.org", ...}
  </script>
  <!-- /wp:html -->

- NEVER wrap JSON-LD in `<div>`, `<div hidden>`, `<div style="display:none">`, HTML comments, or leave it naked.
- WP Kses strips the wrapper if it is anything other than `<script type="application/ld+json">`, and the raw JSON renders as visible escaped text on the page (the "@context" string and quotes show up to readers).
- The site-b-wordpress MCP can also strip the valid `<script>` wrapper during save. Do not rely on MCP update output for final JSON-LD preservation. After any MCP update or validation, immediately re-send the exact refreshed body through `scripts/save_site_b_post.py`, then refetch and rerun `schema_in_script_tags`.
- Use an existing correctly formatted post on the site as the canonical reference: read its raw post_content if you need a model.
- Verifier check `schema_in_script_tags` enforces. Any FAIL here blocks publish.

BODY PRESERVATION RULES (HARD, learned from repeated body_preserves_backup_terms failures):
- This is a refresh, not a replacement. Keep the original article's named people, tools, sequence, distinctive phrases, and examples unless a specific term is wrong, dead, or obsolete.
- The verifier requires at least 40% overlap against distinctive terms from the backup body. Treat 50% as the working target so small edits do not drop the run below the hard floor.
- Before publishing or emitting completion, run the verifier check directly:
  python3 x_System/Skills/marketing/websites/site-b/blog-refresh/verifier/verify.py --post-id POST_ID_PLACEHOLDER --mode pre-publish --backup-path "<backup md path>" --run-date $(date +%Y-%m-%d) --only body_preserves_backup_terms --format human
- If the check fails, do not publish. Restore more original phrasing and section substance, especially named entities, H2/H3 concepts, examples, and operational terms, then rerun the check.
- Do not solve this by weakening the verifier, changing the backup, or changing the threshold.

At the very end of your output, emit exactly one of these status lines:
SITE_B_BLOG_REFRESH_COMPLETE: POST_URL_PLACEHOLDER
SITE_B_BLOG_REFRESH_FAILED: POST_URL_PLACEHOLDER <reason>
PROMPT_EOF

# Substitute placeholders into the prompt
CLAUDE_PROMPT="${CLAUDE_PROMPT//POST_URL_PLACEHOLDER/${POST_URL}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//POST_ID_PLACEHOLDER/${POST_ID}}"
CLAUDE_PROMPT="${CLAUDE_PROMPT//POST_SLUG_PLACEHOLDER/${POST_SLUG}}"

# Freeze verified backup, audit, and image
# artifacts per post run so retries after a late verifier failure skip passing work.
CHECKPOINT_HELPER="${VAULT}/x_System/Assistant/scripts/job_checkpoint.py"
CHECKPOINT_OCC="$(date '+%Y-%m-%d')-${POST_ID}"
site_b_checkpoint_block() {
    python3 "${CHECKPOINT_HELPER}" prompt "${JOB_NAME}" --occurrence "${CHECKPOINT_OCC}" 2>> "${ERROR_LOG}" || true
}

# --- Temp file for output ---
RUN_OUTPUT=$(mktemp -t "${JOB_NAME}-output")
RUN_FINAL=$(mktemp -t "${JOB_NAME}-final")

# --- Failsafe: never leave a previously-live post unpublished ----
# Several paths below flip the live post to status=draft (tripwire revert,
# retry revert, final-failure revert). A crash, a SIGKILL, or an exhausted
# retry loop could strand it there forever. Record the pre-run status and
# restore on EVERY exit path that is not a verified publish.
ENSURE_LIVE="${VAULT}/x_System/Skills/marketing/websites/site-b/blog-refresh/scripts/ensure_post_live.py"
export SITE_B_TARGET_POST_ID="${POST_ID}"
PRE_RUN_STATUS=$(python3 - <<'PRESTATUS_PY' 2>> "${ERROR_LOG}" || true
import subprocess, requests, os
gs = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
u = subprocess.run([gs, "site-b-wp-username"], capture_output=True, text=True).stdout.strip()
p = subprocess.run([gs, "site-b-wp-app-password"], capture_output=True, text=True).stdout.strip()
pid = os.environ.get("SITE_B_TARGET_POST_ID", "")
try:
    r = requests.get(f"https://site-b.example/wp-json/wp/v2/posts/{pid}",
                     auth=(u, p), params={"_fields": "status"},
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    print(r.json().get("status", "unknown"))
except Exception:
    print("unknown")
PRESTATUS_PY
)
PRE_RUN_STATUS="${PRE_RUN_STATUS:-unknown}"
echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] Pre-run WP status for post ${POST_ID}: ${PRE_RUN_STATUS}" >> "${LOG_FILE}"

site_b_failsafe() {
    local rc=$?
    trap - EXIT TERM INT
    rm -f "${RUN_OUTPUT}" "${RUN_FINAL}" 2>/dev/null || true
    if [ "${PRE_RUN_STATUS}" = "publish" ]; then
        python3 "${ENSURE_LIVE}" --post-id "${POST_ID}" --was-status publish \
            >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || \
            notify_slack_error ":rotating_light: site-b blog-refresh FAILSAFE could not restore post ${POST_ID} (${POST_URL}) to live. Manual restore required."
    fi
    exit "${rc}"
}
trap site_b_failsafe EXIT TERM INT

echo "" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"
echo "[${TIMESTAMP}] Starting ${JOB_NAME} for ${POST_URL}" >> "${LOG_FILE}"
echo "========================================" >> "${LOG_FILE}"

# --- Retry loop ---
MAX_ATTEMPTS=3
ATTEMPT=1
REFRESH_SUCCEEDED=0
LAST_FAIL_REASON=""
SESSION_ID=$(uuidgen | tr '[:upper:]' '[:lower:]')

while [ ${ATTEMPT} -le ${MAX_ATTEMPTS} ]; do
    ATTEMPT_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')
    echo "[${ATTEMPT_TS}] Attempt ${ATTEMPT}/${MAX_ATTEMPTS} starting for ${POST_URL}" >> "${LOG_FILE}"

    # Clean up temp files from previous attempt
    rm -f "${RUN_OUTPUT}" "${RUN_FINAL}"
    RUN_OUTPUT=$(mktemp -t "${JOB_NAME}-output")
    RUN_FINAL=$(mktemp -t "${JOB_NAME}-final")

    # --- Run agent ---
    EXIT_CODE=0
    CP_BLOCK="$(site_b_checkpoint_block)"
    if [ ${ATTEMPT} -eq 1 ]; then
        RUN_PROMPT="${CLAUDE_PROMPT}"
    else
        RUN_PROMPT="${RETRY_PROMPT}"
    fi
    if [ -n "${CP_BLOCK}" ]; then
        RUN_PROMPT="${RUN_PROMPT}
${CP_BLOCK}"
    fi
    "${VAULT}/x_System/Assistant/scripts/invoke-agent.sh" "${RUN_PROMPT}" \
        > "${RUN_OUTPUT}" 2>> "${ERROR_LOG}" \
        || EXIT_CODE=$?

    cat "${RUN_OUTPUT}" >> "${LOG_FILE}"
    END_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
    STATUS_LINE=$(grep -E "^SITE_B_BLOG_REFRESH_(COMPLETE|FAILED):" "${RUN_OUTPUT}" | tail -1 || true)
    INFERRED_COMPLETE=0
    if [ ${EXIT_CODE} -eq 0 ] && [ -z "${STATUS_LINE}" ]; then
        if grep -q "SLACK_DRAFT_ROOT_BEGIN" "${RUN_OUTPUT}" \
            && grep -q "SLACK_DRAFT_ROOT_END" "${RUN_OUTPUT}" \
            && grep -q "SLACK_DRAFT_THREAD_BEGIN" "${RUN_OUTPUT}" \
            && grep -q "SLACK_DRAFT_THREAD_END" "${RUN_OUTPUT}"; then
            INFERRED_COMPLETE=1
            echo "[${END_TIMESTAMP}] No SITE_B_BLOG_REFRESH_COMPLETE token found. Recovering via Slack-draft contract." >> "${LOG_FILE}"
        fi
    fi

    # --- Evaluate attempt result ---
    if [ ${EXIT_CODE} -eq 0 ] && { grep -q "SITE_B_BLOG_REFRESH_COMPLETE" "${RUN_OUTPUT}" || [ ${INFERRED_COMPLETE} -eq 1 ]; }; then

        # Extract backup path and WP post id from agent output
        AGENT_BACKUP_PATH=$(grep -E "^BACKUP_PATH:" "${RUN_OUTPUT}" | head -1 | sed -E 's/^BACKUP_PATH:[[:space:]]*//' || true)
        AGENT_WP_POST_ID=$(grep -E "^WP_POST_ID:" "${RUN_OUTPUT}" | head -1 | sed -E 's/^WP_POST_ID:[[:space:]]*//' || true)
        AGENT_WP_POST_ID="${AGENT_WP_POST_ID:-${POST_ID}}"

        # Slack drafts extraction
        SLACK_ROOT_DRAFT=$(awk '/SLACK_DRAFT_ROOT_BEGIN/{flag=1; next} /SLACK_DRAFT_ROOT_END/{flag=0} flag' "${RUN_OUTPUT}")
        SLACK_THREAD_DRAFT=$(awk '/SLACK_DRAFT_THREAD_BEGIN/{flag=1; next} /SLACK_DRAFT_THREAD_END/{flag=0} flag' "${RUN_OUTPUT}")
        SLACK_DRAFT_OK=1
        if [ -z "${SLACK_ROOT_DRAFT}" ] || [ -z "${SLACK_THREAD_DRAFT}" ]; then
            SLACK_DRAFT_OK=0
            echo "[${END_TIMESTAMP}] Slack drafts: MISSING (root_len=${#SLACK_ROOT_DRAFT} thread_len=${#SLACK_THREAD_DRAFT})" >> "${LOG_FILE}"
        fi

        BACKUP_OK=1
        if [ -z "${AGENT_BACKUP_PATH}" ] || [ ! -f "${AGENT_BACKUP_PATH}" ]; then
            BACKUP_OK=0
            echo "[${END_TIMESTAMP}] Backup path missing or invalid: '${AGENT_BACKUP_PATH}'" >> "${LOG_FILE}"
        fi

        # --- Post-publish tripwire ---
        TRIPWIRE_OUTPUT=$(mktemp -t "${JOB_NAME}-tripwire")
        TRIPWIRE_EXIT=0
        RUN_DATE=$(date '+%Y-%m-%d')
        if [ ${BACKUP_OK} -eq 1 ]; then
            python3 "${TRIPWIRE}" --post-id "${AGENT_WP_POST_ID}" --backup-path "${AGENT_BACKUP_PATH}" --run-date "${RUN_DATE}" --no-revert \
                > "${TRIPWIRE_OUTPUT}" 2>> "${ERROR_LOG}" || TRIPWIRE_EXIT=$?
            cat "${TRIPWIRE_OUTPUT}" >> "${LOG_FILE}"
        else
            TRIPWIRE_EXIT=99
            echo "[${END_TIMESTAMP}] Skipped tripwire (no backup path)" >> "${LOG_FILE}"
        fi

        # --- Check all gates ---
        if [ ${TRIPWIRE_EXIT} -eq 0 ] && [ ${SLACK_DRAFT_OK} -eq 1 ] && [ ${BACKUP_OK} -eq 1 ]; then
            # Compute real verifier counts from the tripwire output. The tripwire prints
            # a TRIPWIRE summary line; parse with a regex.
            VERIFIER_COUNTS=$(python3 -c "
import re, sys
text = open('${TRIPWIRE_OUTPUT}').read()
m = re.search(r'TRIPWIRE[^:]*:\s*(\d+)/(\d+)\s+PASS,\s*(\d+)\s+FAIL', text)
if m:
    passed, total, failed = m.group(1), m.group(2), m.group(3)
    skipped = str(int(total) - int(passed) - int(failed))
    print(f'{passed}|{total}|{skipped}')
else:
    print('?|?|?')
" 2>> "${ERROR_LOG}")
            VERIFIER_PASSED="${VERIFIER_COUNTS%%|*}"
            REST="${VERIFIER_COUNTS#*|}"
            VERIFIER_TOTAL="${REST%%|*}"
            VERIFIER_SKIPPED="${REST#*|}"
            SLACK_ROOT_DRAFT="${SLACK_ROOT_DRAFT//VERIFIER_PASSED_PLACEHOLDER/${VERIFIER_PASSED}}"
            SLACK_ROOT_DRAFT="${SLACK_ROOT_DRAFT//VERIFIER_TOTAL_PLACEHOLDER/${VERIFIER_TOTAL}}"
            SLACK_ROOT_DRAFT="${SLACK_ROOT_DRAFT//VERIFIER_SKIPPED_PLACEHOLDER/${VERIFIER_SKIPPED}}"

            # Force the canonical live URL into the Slack root draft. Agents
            # have hallucinated slug-only URLs (e.g. missing category prefix
            # and .html suffix), producing 404 links in Slack. Replace any
            # site-b.example URL inside the draft with the WP-reported live link.
            LIVE_URL=$(python3 - <<URL_PY 2>> "${ERROR_LOG}"
import subprocess, requests, sys
gs = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
u = subprocess.run([gs,"site-b-wp-username"], capture_output=True, text=True, check=True).stdout.strip()
p = subprocess.run([gs,"site-b-wp-app-password"], capture_output=True, text=True, check=True).stdout.strip()
try:
    r = requests.get(f"https://site-b.example/wp-json/wp/v2/posts/${AGENT_WP_POST_ID}?_fields=link",
                     auth=(u,p), timeout=15)
    r.raise_for_status()
    print(r.json().get("link",""))
except Exception as e:
    print("", file=sys.stderr)
URL_PY
)
            if [ -n "${LIVE_URL}" ]; then
                SLACK_ROOT_DRAFT=$(python3 - <<URL_SUB_PY 2>> "${ERROR_LOG}"
import re, sys
text = """${SLACK_ROOT_DRAFT}"""
live = "${LIVE_URL}"
# Replace any site-b.example URL inside a Slack mrkdwn <URL|label> with the live URL
new_text = re.sub(r'<https?://(?:www\.)?site-b\.com[^|>]*(\|[^>]+)?>',
                  lambda m: f'<{live}{m.group(1) or ""}>', text)
print(new_text, end='')
URL_SUB_PY
)
                echo "[${END_TIMESTAMP}] Forced canonical URL in Slack draft: ${LIVE_URL}" >> "${LOG_FILE}"
            else
                echo "[${END_TIMESTAMP}] Could not fetch live URL from WP REST; Slack draft URL not validated" >> "${LOG_FILE}"
            fi

            echo "[${END_TIMESTAMP}] Verifier counts: ${VERIFIER_PASSED}/${VERIFIER_TOTAL} PASS (${VERIFIER_SKIPPED} skipped)" >> "${LOG_FILE}"

            REFRESH_SUCCEEDED=1
            python3 "${CHECKPOINT_HELPER}" clear "${JOB_NAME}" --occurrence "${CHECKPOINT_OCC}" >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || true
            rm -f "${TRIPWIRE_OUTPUT}"
            break
        fi

        # At least one gate failed. Determine reason for logging.
        if [ ${BACKUP_OK} -eq 0 ]; then
            LAST_FAIL_REASON="backup_path_MISSING"
        elif [ ${SLACK_DRAFT_OK} -eq 0 ]; then
            LAST_FAIL_REASON="slack_drafts_MISSING"
        else
            LAST_FAIL_REASON="tripwire_exit_${TRIPWIRE_EXIT}"
        fi

        # Preserve concrete verifier diagnostics before deleting the temp file.
        # The previous ordering removed this file first, so every retry prompt
        # degraded to the unhelpful label "unknown checks."
        TRIPWIRE_FAILURE_LINES=$(grep -E "(FAIL|ERROR)" "${TRIPWIRE_OUTPUT:-/dev/null}" 2>/dev/null | head -5 || true)
        rm -f "${TRIPWIRE_OUTPUT:-}"

        # Revert post to draft AND trash any orphan hero/inline uploads from this
        # attempt so the next attempt starts clean.
        python3 - <<REVERT_ATTEMPT_PY 2>> "${ERROR_LOG}"
import subprocess, requests, datetime as dt
get_secret = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
u = subprocess.run([get_secret, "site-b-wp-username"], capture_output=True, text=True, check=True).stdout.strip()
p = subprocess.run([get_secret, "site-b-wp-app-password"], capture_output=True, text=True, check=True).stdout.strip()
auth = (u, p)
slug = "${POST_SLUG}"
pid = ${AGENT_WP_POST_ID:-0} or None

# NEVER take a live post offline. This used to PATCH
# status=draft between retry attempts, 404ing a live URL for the whole retry
# loop (that is how a live post once sat dead
# for weeks). A failed attempt is not a reason to unpublish; the post
# keeps serving and the failsafe restores its pre-run content.
if pid:
    print(f'post {pid} left LIVE for retry (no unpublish; reason: ${LAST_FAIL_REASON})')

# Do not infer orphans from filenames or upload times. Published bodies and
# other pages may reference these media. Retain all uploads for reviewed cleanup.
print('Media retained: automatic retry cleanup disabled to protect live references')
REVERT_ATTEMPT_PY

    elif [ ${EXIT_CODE} -eq 0 ] && grep -q "SITE_B_BLOG_REFRESH_FAILED" "${RUN_OUTPUT}"; then
        LAST_FAIL_REASON=$(grep "SITE_B_BLOG_REFRESH_FAILED" "${RUN_OUTPUT}" | head -1 | sed "s|SITE_B_BLOG_REFRESH_FAILED: ${POST_URL} ||")

    else
        LAST_FAIL_REASON="exit_code_${EXIT_CODE}"
    fi

    # Attempt failed
    echo "[${END_TIMESTAMP}] Attempt ${ATTEMPT}/${MAX_ATTEMPTS} failed: ${LAST_FAIL_REASON}" >> "${LOG_FILE}"

    # Permanent/guest-post failures can never pass the playbook. Do not burn
    # further attempts retrying third-party guest content through the automated
    # refresh workflow. Break to the final disposition, which
    # routes these to `picker skip` (permanent, no re-queue).
    if echo "${LAST_FAIL_REASON}" | grep -qiE "${PERMANENT_FAIL_RE}"; then
        echo "[${END_TIMESTAMP}] Permanent/guest-post failure detected; skipping remaining retries: ${LAST_FAIL_REASON}" >> "${LOG_FILE}"
        break
    fi

    # Build targeted retry prompt based on the failure type
    if echo "${LAST_FAIL_REASON}" | grep -qE "^tripwire_exit_"; then
        FAILED_CHECKS="${TRIPWIRE_FAILURE_LINES:-unknown checks}"
        RETRY_PROMPT="The post-publish tripwire failed with these checks: ${FAILED_CHECKS}. Fetch the actual current WordPress status first. Failure handling keeps published content live. Fix the issues and re-publish. Then re-emit all required output blocks (BACKUP_PATH, WP_POST_ID, SLACK_DRAFT_ROOT, SLACK_DRAFT_THREAD, and SITE_B_BLOG_REFRESH_COMPLETE or SITE_B_BLOG_REFRESH_FAILED)."
    elif echo "${LAST_FAIL_REASON}" | grep -qE "^slack_drafts_"; then
        RETRY_PROMPT="Your output was missing the SLACK_DRAFT_ROOT or SLACK_DRAFT_THREAD blocks. Fetch the actual current WordPress status first. Failure handling keeps published content live. Re-emit all required output blocks including both Slack draft blocks."
    elif echo "${LAST_FAIL_REASON}" | grep -qE "^backup_path_"; then
        RETRY_PROMPT="Your output was missing the BACKUP_PATH line or the file did not exist. Fetch the actual current WordPress status first. Failure handling keeps published content live. Run scripts/backup_live_post.py, emit BACKUP_PATH: <absolute path> on its own line, and re-emit all required output blocks."
    elif echo "${LAST_FAIL_REASON}" | grep -qE "^exit_code_"; then
        RETRY_PROMPT="Your previous attempt crashed (exit code ${EXIT_CODE}) without emitting a status token. Check the actual current status and body of the post and continue the refresh. Re-emit all required output blocks."
    else
        FAIL_REASON="${LAST_FAIL_REASON}"
        RETRY_PROMPT="Your previous attempt reported SITE_B_BLOG_REFRESH_FAILED: ${FAIL_REASON}. Fix the issue and try again. Re-emit all required output blocks."
    fi

    ATTEMPT=$((ATTEMPT + 1))
    if [ ${ATTEMPT} -le ${MAX_ATTEMPTS} ]; then
        echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] Retrying (session=${SESSION_ID})..." >> "${LOG_FILE}"
    fi
done

# --- Post-loop: handle success or final failure ---
if [ ${REFRESH_SUCCEEDED} -eq 1 ]; then
    # All gates passed. Wrapper posts Slack now (not the agent).
    EXIT_CODE=0
    # Canonicalize the root draft (bare URL/domain/email wrap; see WRAP_BARE_URLS
    # note above). Applied AFTER the placeholder/live-URL substitutions so the
    # final bytes are canonical. Already-wrapped <URL|label> entities preserved.
    SLACK_ROOT_DRAFT=$(printf '%s' "${SLACK_ROOT_DRAFT}" | python3 "${WRAP_BARE_URLS}")
    ROOT_TS=$(CALLING_SKILL="marketing/websites/site-b/blog-refresh" \
        python3 "${SLACK_POSTER}" \
        --token-keychain-account slack-product-bot-token \
        --channel "${SLACK_CHANNEL}" \
        --text "${SLACK_ROOT_DRAFT}" 2>> "${ERROR_LOG}" | python3 -c "import sys,json,re
out=sys.stdin.read()
m=re.search(r'\"ts\":\\s*\"([0-9.]+)\"',out)
print(m.group(1) if m else '')")
    if [ -n "${ROOT_TS}" ]; then
        # Split thread draft into <=3400 char chunks at line boundaries
        CHUNK_DIR=$(mktemp -d "/tmp/${JOB_NAME}-slack-chunks-XXXXXX")
        printf '%s' "${SLACK_THREAD_DRAFT}" > "${CHUNK_DIR}/full.txt"
        python3 -c "
import os, sys
text = open('${CHUNK_DIR}/full.txt').read()
limit = 3400
chunks = []
current = ''
for line in text.split('\n'):
    candidate = current + line + '\n' if current else line + '\n'
    if len(candidate) > limit and current:
        chunks.append(current)
        current = line + '\n'
    else:
        current = candidate
if current.strip():
    chunks.append(current)
for i, chunk in enumerate(chunks):
    with open(f'${CHUNK_DIR}/chunk_{i:03d}.txt', 'w') as f:
        f.write(chunk.rstrip())
print(len(chunks))
" 2>> "${ERROR_LOG}"
        THREAD_FAIL=0
        THREAD_CHUNKS_SENT=0
        for CHUNK_FILE in "${CHUNK_DIR}"/chunk_*.txt; do
            [ -f "${CHUNK_FILE}" ] || continue
            # Canonicalize each thread chunk (bare URL/domain/email wrap; see
            # WRAP_BARE_URLS note above) so the change log clears the gate's
            # bare-token preflight and its post-send byte-integrity check.
            CHUNK_TEXT=$(python3 "${WRAP_BARE_URLS}" < "${CHUNK_FILE}")
            CALLING_SKILL="marketing/websites/site-b/blog-refresh" \
            python3 "${SLACK_POSTER}" \
                --token-keychain-account slack-product-bot-token \
                --channel "${SLACK_CHANNEL}" \
                --thread-ts "${ROOT_TS}" \
                --text "${CHUNK_TEXT}" 2>> "${ERROR_LOG}" || THREAD_FAIL=1
            THREAD_CHUNKS_SENT=$((THREAD_CHUNKS_SENT + 1))
        done
        rm -rf "${CHUNK_DIR}"
        if [ ${THREAD_FAIL} -eq 1 ]; then
            echo "[${END_TIMESTAMP}] ERROR: Slack thread: one or more chunks failed to post (${THREAD_CHUNKS_SENT} attempted)." >> "${LOG_FILE}"
            python3 "${SEND_MSG}" \
                --channel-id review \
                --mention-owner \
                --text "site-b blog-refresh: Slack thread change log FAILED to post for ${POST_URL} (root=${ROOT_TS}). Check ${JOB_NAME}-error.log." 2>> "${ERROR_LOG}" || true
        fi
        echo "[${END_TIMESTAMP}] Slack posted: root=${ROOT_TS}" >> "${LOG_FILE}"
    else
        python3 "${PICKER}" fail "${POST_ID}" "slack_root_post_failed" 2>> "${ERROR_LOG}" || true
        echo "[${END_TIMESTAMP}] Slack root post failed (no ts returned)" >> "${LOG_FILE}"
        notify_slack_error ":warning: site-b blog-refresh: live publish succeeded but Slack root post returned no timestamp for ${POST_URL}. Check x_System/Assistant/logs/${JOB_NAME}.log."
        EXIT_CODE=1
    fi

    if [ ${EXIT_CODE} -eq 0 ]; then
        python3 "${PICKER}" complete "${POST_ID}" 2>> "${ERROR_LOG}"
        echo "[${END_TIMESTAMP}] Completed successfully: ${POST_URL} (tripwire passed, Slack posted)" >> "${LOG_FILE}"
    fi

else
    # All attempts exhausted. Determine final disposition based on last failure reason.
    EXIT_CODE=1

    if echo "${LAST_FAIL_REASON}" | grep -qE "^slack_drafts_|^backup_path_"; then
        # Output-contract failure after all retries: skip (permanent).
        # Safety rule: the post is NOT unpublished here. It stays live with
        # its pre-run content (the EXIT failsafe guarantees that). A skipped
        # queue row must never cost us a live URL.
        python3 "${PICKER}" skip "${POST_ID}" "${LAST_FAIL_REASON}" 2>> "${ERROR_LOG}"
        echo "[${END_TIMESTAMP}] All ${MAX_ATTEMPTS} attempts failed. Reverted and skipped (permanent): ${LAST_FAIL_REASON} on ${POST_URL}" >> "${LOG_FILE}"
        notify_slack_error ":no_entry: site-b blog-refresh failure (${MAX_ATTEMPTS} attempts exhausted) on ${POST_URL}. Reason: ${LAST_FAIL_REASON}. Live status: still LIVE (never unpublished). Queue status: skipped (permanent). Check x_System/Assistant/logs/${JOB_NAME}.log."

    elif echo "${LAST_FAIL_REASON}" | grep -qE "^tripwire_exit_"; then
        python3 "${PICKER}" fail "${POST_ID}" "tripwire: ${LAST_FAIL_REASON} (${MAX_ATTEMPTS} attempts)" 2>> "${ERROR_LOG}"
        echo "[${END_TIMESTAMP}] All ${MAX_ATTEMPTS} attempts failed. Tripwire failure: ${LAST_FAIL_REASON}" >> "${LOG_FILE}"
        notify_slack_error ":no_entry: site-b blog-refresh tripwire failure (${MAX_ATTEMPTS} attempts exhausted) on ${POST_URL}. Reason: ${LAST_FAIL_REASON}. Live status: still LIVE (never unpublished). Check x_System/Assistant/logs/${JOB_NAME}.log."

    elif echo "${LAST_FAIL_REASON}" | grep -qE "^exit_code_"; then
        python3 "${PICKER}" fail "${POST_ID}" "${LAST_FAIL_REASON} (${MAX_ATTEMPTS} attempts)" 2>> "${ERROR_LOG}"
        echo "[${END_TIMESTAMP}] All ${MAX_ATTEMPTS} attempts failed. Agent crashed: ${LAST_FAIL_REASON}" >> "${LOG_FILE}"
        ERROR_TAIL=$(tail -5 "${ERROR_LOG}" 2>/dev/null || echo "No error output")
        notify_slack_error ":rotating_light: site-b blog-refresh cron failure (${MAX_ATTEMPTS} attempts exhausted) on ${POST_URL}. Reason: ${LAST_FAIL_REASON}. Last 5 lines: ${ERROR_TAIL}. Check x_System/Assistant/logs/${JOB_NAME}.log."

    elif echo "${LAST_FAIL_REASON}" | grep -qiE "${PERMANENT_FAIL_RE}"; then
        # Permanent failure (guest post / third-party authored content). Route to
        # `picker skip` so cmd_next excludes the row forever, NOT `picker fail`
        # (which the site-b picker treats as eligible again). Do NOT revert the live
        # post to draft: guest posts were never published by us, so the real
        # third-party content must stay untouched.
        python3 "${PICKER}" skip "${POST_ID}" "${LAST_FAIL_REASON}" 2>> "${ERROR_LOG}"
        echo "[${END_TIMESTAMP}] Permanent/guest-post failure. Marked skipped (no auto-retry); live post untouched: ${LAST_FAIL_REASON} on ${POST_URL}" >> "${LOG_FILE}"
        notify_slack_error ":no_entry: site-b blog-refresh permanent block on ${POST_URL}. Reason: ${LAST_FAIL_REASON}. Queue status: skipped (no auto-retry). Live post untouched. Needs a human decision. Check x_System/Assistant/logs/${JOB_NAME}.log."

    else
        # Agent-reported SITE_B_BLOG_REFRESH_FAILED after all retries
        python3 "${PICKER}" fail "${POST_ID}" "${LAST_FAIL_REASON} (${MAX_ATTEMPTS} attempts)" 2>> "${ERROR_LOG}"
        echo "[${END_TIMESTAMP}] All ${MAX_ATTEMPTS} attempts failed. QA failure: ${LAST_FAIL_REASON}" >> "${LOG_FILE}"
        notify_slack_error ":warning: site-b blog-refresh QA failure (${MAX_ATTEMPTS} attempts exhausted) on ${POST_URL}. Reason: ${LAST_FAIL_REASON}. Check x_System/Assistant/logs/${JOB_NAME}.log."
    fi
fi

exit ${EXIT_CODE}
