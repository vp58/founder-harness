#!/usr/bin/env bash
# Vault Python first: python3/pip3 resolve to the vault venv
# (~/.local/share/harness/venv) when present, same as run-cron.sh.
_TS_PYBIN="${HOME}/.local/share/harness/bin"
[[ -x "${_TS_PYBIN}/python3" && ":${PATH}:" != *":${_TS_PYBIN}:"* ]] && export PATH="${_TS_PYBIN}:${PATH}"
# yourco-bofu-page-runner.sh - cron entrypoint for BOFU creation and publish.

set -euo pipefail

trap 'echo "[$(date "+%Y-%m-%d %H:%M:%S %Z")] Received SIGTERM" >> "${LOG_FILE:-/dev/null}"; exit 143' TERM

VAULT="__HARNESS_HOME__"
export JOB_NAME="yourco-bofu-page"  # the router picks the account by job scope
LOG_DIR="${VAULT}/x_System/Assistant/logs"
LOG_FILE="${LOG_DIR}/${JOB_NAME}.log"
ERROR_LOG="${LOG_DIR}/${JOB_NAME}-error.log"
PICKER="${VAULT}/x_System/Skills/marketing/websites/yourcompany/scripts/bofu-page-pick.py"
SEND_MSG="${VAULT}/x_System/Scripts/notify.py"
AUTH_CHECK="${VAULT}/x_System/Assistant/scripts/check-auth-health.sh"
TRIPWIRE="${VAULT}/x_System/Skills/marketing/websites/yourcompany/bofu-page/verifier/tripwire.py"
GET_SECRET="${VAULT}/x_System/Scripts/get-secret.sh"
CLAUDE_BIN="${CLAUDE_BIN:-/opt/homebrew/bin/claude}"

mkdir -p "${LOG_DIR}"

RUN_ID="$(date '+%Y%m%d-%H%M%S')"
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

if [ -z "${DELAY_MINUTES:-}" ]; then
    DELAY_MINUTES=240
fi
echo "[${TIMESTAMP}] yourco-bofu-page run ${RUN_ID} scheduled. Sleeping ${DELAY_MINUTES} minutes." >> "${LOG_FILE}"
if [ "${DELAY_MINUTES}" -gt 0 ]; then
    sleep $(( DELAY_MINUTES * 60 ))
fi

TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "[${TIMESTAMP}] Waking up. Run ${RUN_ID} starting." >> "${LOG_FILE}"

if [ -x "${AUTH_CHECK}" ]; then
    AUTH_OUTPUT=$("${AUTH_CHECK}" --alert --job-name "${JOB_NAME}" 2>&1) || true
    if echo "${AUTH_OUTPUT}" | grep -q "FAILURE"; then
        echo "[${TIMESTAMP}] Auth pre-flight: token(s) expired" >> "${LOG_FILE}"
        echo "${AUTH_OUTPUT}" >> "${LOG_FILE}"
    fi
fi

CLAIM_OUTPUT=$(mktemp "/tmp/${JOB_NAME}-${RUN_ID}-claim-XXXXXX.json")
RUN_OUTPUT=$(mktemp "/tmp/${JOB_NAME}-${RUN_ID}-run-XXXXXX.out")
RUN_FINAL=$(mktemp "/tmp/${JOB_NAME}-${RUN_ID}-final-XXXXXX.out")
TRIPWIRE_OUTPUT=""
cleanup() {
    rm -f "${CLAIM_OUTPUT}" "${RUN_OUTPUT}" "${RUN_FINAL}"
    if [ -n "${TRIPWIRE_OUTPUT}" ]; then
        rm -f "${TRIPWIRE_OUTPUT}"
    fi
}
trap cleanup EXIT TERM

if ! python3 "${PICKER}" next --run-id "${RUN_ID}" > "${CLAIM_OUTPUT}" 2>> "${ERROR_LOG}"; then
    echo "[${TIMESTAMP}] Picker claim failed; see ${ERROR_LOG}." >> "${LOG_FILE}"
    exit 1
fi

if [ ! -s "${CLAIM_OUTPUT}" ]; then
    echo "[${TIMESTAMP}] No BOFU pages due to publish today. Exiting cleanly." >> "${LOG_FILE}"
    exit 0
fi

ROW_NUMBER=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['row_number'])")
TITLE=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['title'])")
TARGET_SLUG=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['target_slug'])")
TARGET_URL=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['url'])")
PRIMARY_KEYWORD=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['primary_keyword'])")
CONTENT_KEY=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['content_key'])")
ROW_STATUS=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['status'])")
ROW_TYPE=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['bofu_row_type'])")
HUB_ID=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['hub_id'])")
HUB_SLUG=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['hub_slug'])")
WP_OBJECT_ID=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['wp_object_id'])")
WP_DRAFT_URL=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['wp_draft_url'])")
PARENT_HUB_TITLE=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['parent_hub_title'])")
PARENT_HUB_URL=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['parent_hub_url'])")
CLUSTER_NAME=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['cluster_name'])")
SCHEDULED_PUBLISH_DATE=$(python3 -c "import json;print(json.load(open('${CLAIM_OUTPUT}'))['scheduled_publish_date'])")

ROOT_DEMAND_URL=""
ROOT_DEMAND_STATUS=""
ROOT_DEMAND_FINAL_URL=""
if [ -n "${HUB_SLUG}" ] && [ "${ROW_TYPE}" = "child" ]; then
    ROOT_DEMAND_URL="https://company.example/${HUB_SLUG}/"
    ROOT_DEMAND_CHECK=$(python3 - "${ROOT_DEMAND_URL}" <<'PY' 2>> "${ERROR_LOG}" || true
import sys
import requests

url = sys.argv[1]
try:
    resp = requests.head(url, allow_redirects=True, timeout=20)
    if resp.status_code == 405:
        resp = requests.get(url, allow_redirects=True, timeout=20)
    print(f"{resp.status_code}\t{resp.url}")
except requests.RequestException as exc:
    print(f"ERROR\t{type(exc).__name__}: {exc}")
PY
)
    ROOT_DEMAND_STATUS=$(printf '%s' "${ROOT_DEMAND_CHECK}" | awk -F '\t' '{print $1}')
    ROOT_DEMAND_FINAL_URL=$(printf '%s' "${ROOT_DEMAND_CHECK}" | awk -F '\t' '{print $2}')
fi

RUN_LOG="${LOG_DIR}/${JOB_NAME}-${RUN_ID}-row${ROW_NUMBER}.log"
{
    echo ""
    echo "========================================"
    echo "[$(date '+%Y-%m-%d %H:%M:%S %Z')] Row ${ROW_NUMBER} starting: ${CONTENT_KEY} -> ${TARGET_URL}"
    echo "Title: ${TITLE}"
    echo "========================================"
} >> "${RUN_LOG}"

PROMPT=$(cat <<PROMPT_EOF
Run a fully-automated BOFU publish for this row from the master tracker.

Mode: draft (scheduled run). Save the page as a draft for the owner to approve. Publish only if the owner has recorded permission for this job.

Sheet row data:
  Run ID:               ${RUN_ID}
  Sheet row number:     ${ROW_NUMBER}
  Content Key:          ${CONTENT_KEY}
  Scheduled publish:    ${SCHEDULED_PUBLISH_DATE}
  Row status:           ${ROW_STATUS}
  Row type:             ${ROW_TYPE}
  Title:                ${TITLE}
  Target slug:          ${TARGET_SLUG}
  Target URL:           ${TARGET_URL}
  Primary keyword:      ${PRIMARY_KEYWORD}
  Hub id:               ${HUB_ID}
  Hub slug:             ${HUB_SLUG}
  Existing object id:   ${WP_OBJECT_ID}
  Existing draft URL:   ${WP_DRAFT_URL}
  Parent hub title:     ${PARENT_HUB_TITLE}
  Parent hub URL:       ${PARENT_HUB_URL}
  Cluster name:         ${CLUSTER_NAME}
  Root demand URL:      ${ROOT_DEMAND_URL}
  Root demand status:   ${ROOT_DEMAND_STATUS}
  Root demand final:    ${ROOT_DEMAND_FINAL_URL}

Follow the full BOFU skill workflow at x_System/Skills/marketing/websites/yourcompany/bofu-page/SKILL.md. Read SKILL.md and the shared website operations manual first, then follow every step in order.

Hard requirements:
1. Pre-flight: HEAD-check the target URL. If it returns 200, the page is already live. Output BOFU_FAILED: ${CONTENT_KEY} already-live and stop.
2. Root demand-page collision check (mandatory before parent hub auto-create). If Row type is child and Root demand status is 200, record the root demand URL, status, final URL, existing page role, and canonical verdict in the working doc BEFORE creating a missing hub. Default strategy is guarded coexist, not redirect and not delete: the root demand page remains the broad informational or product-category canonical, while the BOFU hub may proceed only as a distinct buyer-stage aggregator. Use verdict "mixed cluster" only when the hub and child can be differentiated clearly. Use "refresh supporting" when the row should be routed under an existing umbrella hub or a demand-page refresh. Use "blocked" and output BOFU_FAILED: ${CONTENT_KEY} root-demand-collision when there is no distinct BOFU angle. If continuing, link the hub and child back to the root demand page as the broader category guide and do not treat that root page as generic inbound-link inventory.
3. Parent hub existence check (mandatory before duplicate check). If Row type is child, verify the parent hub exists live before doing anything else. Look up via direct HTTPS to https://wp-mcp.company.example/mcp: first get_ai_bofu_hub with the hub id if non-empty, then list_ai_bofu_hubs filtered by hub_slug. If no live published hub matches, you MUST create it as part of this run, BEFORE drafting the child, per SKILL.md Step 2 "Auto-create the parent hub when it does not exist". Derive hub title from hub_slug as an evergreen category noun phrase, write a 2 to 3 sentence hub description tied to the cluster context and the root demand-page collision verdict when applicable, call validate_ai_bofu_hub_payload, then create_ai_bofu_hub_draft, then publish_ai_bofu_hub, all via direct HTTPS. Re-fetch the hub and assert it is publish and the permalink is HTTP 200 before proceeding. Record the resolved hub_id, hub_slug, hub_permalink, and whether the hub was pre-existing or auto-created in the working doc. Use the resolved hub_id for the child draft.
3b. Inbound-link wiring when the hub was auto-created in this run (mandatory, only when Step 3 created a new hub; skip when the hub pre-existed). Per SKILL.md Step 2b "Wire inbound internal links when the hub was auto-created in this run", seed 6 inbound links to the new hub: 3 from existing YourCompany blog posts and 3 from existing YourCompany demand pages. Find candidates via Ahrefs MCP site-explorer-top-pages or site-explorer-pages-by-traffic filtered for the hub's primary keyword and close variants, falling back to GET /wp-json/wp/v2/posts?search= and GET /wp-json/wp/v2/pages?search= via HTTP Basic Auth with yourco-wp-username and yourco-wp-app-password. On each target page, replace the FIRST natural occurrence of the hub's category noun phrase (verbatim or a tightly-related variant) with an anchor tag pointing to the hub permalink. Do NOT inject new sentences. Do NOT use generic anchors like "learn more" or "this guide". Do NOT frame the link as "YourCompany already covers", "see our guide on", or similar meta-commentary. Update via POST /wp-json/wp/v2/posts/<id> or POST /wp-json/wp/v2/pages/<id> so save_post fires. Re-fetch each target and assert the anchor with href=<hub permalink> is present. Record all 6 target URLs, the 6 anchor phrases, and 6 update timestamps in the working doc under "Hub inbound-link wiring". If fewer than 3 blog or 3 demand candidates have a natural anchor placement, record what was wired and continue to the child; do NOT inject artificial sentences to force the count.
4. WP duplicate-check via the BOFU MCP: call list_ai_bofu_children on the parent hub via direct HTTPS to https://wp-mcp.company.example/mcp (do not use Claude tool wrappers). If a published BOFU child with this slug already exists for the same hub, output BOFU_FAILED: ${CONTENT_KEY} already-live and stop. The legacy /wp-json/wp/v2/bofu route was removed by EPD; do not use it.
4b. CRITICAL: Do NOT include editorial meta-commentary in the content. No "YourCompany already has related resources on", no "We already cover this in our guide to", no self-referential internal linking rationale. Internal links must be woven into natural sentences that serve the reader, not framed as inventory of existing content. Write as if this is the single authoritative resource on the topic.
5. If the row status is planned, run the full BOFU draft-creation workflow, create the working document, create the draft, verify, publish, update the sheet, and post Slack.
6. If the row status is draft_ready, reuse the existing draft object id ${WP_OBJECT_ID}. Re-fetch it, verify it, publish it, update the sheet, and post Slack. If the object cannot be fetched, output BOFU_FAILED: ${CONTENT_KEY} missing-draft and stop.
7. Working doc filename MUST include the slug to avoid collisions: Efforts/Work/Create/bofu-page/$(date '+%Y-%m-%d') <slug>.md.
8. Before publish, run the deterministic verifier as a hard gate:
   python3 x_System/Skills/marketing/websites/yourcompany/bofu-page/verifier/verify.py --object-id <draft_id> --mode pre-publish --run-date \$(date +%Y-%m-%d)
   Non-zero exit blocks publish. Output BOFU_FAILED: ${CONTENT_KEY} verifier-pre-publish: <failed-checks> and stop.
   IMPORTANT: target body word count is 400 to 450 (verifier hard-fails outside 380 to 475). If verifier reports word_count_in_band failure with count > 475, trim filler from hero description, section_2 body, product card descriptions, and FAQ answers; do NOT pad if count < 380. Re-run validate and re-fetch the draft, then re-run the verifier. Recent BOFU output has averaged 479 words which is over target; aim short.
9. If the verifier exits 0, publish the BOFU object.
10. After publish, upsert the BOFU master sheet row and verify readback.
11. Do NOT send Slack yourself in auto-publish mode. Instead emit one exact root block:
   SLACK_DRAFT_ROOT_BEGIN
   <message text for #marketing-landing-pages>
   SLACK_DRAFT_ROOT_END
   IMPORTANT: The wrapper posts this AFTER the page is published and live. Write the message
   as a publish report, NOT a draft status update. Do NOT use "draft ready", "draft complete",
   or "remains in draft". Write as if the page is already live.

   URL formatting hard rule: every URL inside the SLACK_DRAFT_ROOT block must be wrapped in
   Slack mrkdwn format <url|label> or <url>, never as a bare https://... URL. The Slack post
   script will REJECT the message if any bare URL appears (it auto-links and breaks post
   integrity). This includes URLs in body text, rollout notes, and parenthetical references.
   Example correct: <https://company.example/hub/X/Y/|Page Title>. Example WRONG (will fail):
   https://company.example/hub/X/Y/. Apply this rule before emitting SLACK_DRAFT_ROOT_END.
12. Discord notification to #content fires normally via discord-api send_message.py if the skill already requires it.
13. The cron wrapper will independently invoke the BOFU post-publish tripwire after your run. If the tripwire disagrees with your COMPLETE verdict, the wrapper trashes the BOFU object and marks the row failed.
14. Hero generation is non-negotiable: use scripts/generate_hero_bofu.py (direct HTTPS to illu-gen.company.example/mcp) for the image, and scripts/set_bofu_featured_media.py (direct HTTPS to wp-mcp.company.example/mcp) to set featured_media on the BOFU. Never call mcp__yourco-wordpress__* tool wrappers and never POST to the thin /wp-json/yourco/v1/ai-bofus/<id> REST endpoint for featured_media updates: those paths skip save_post and leave the live page on a stale Cloudflare cache.

At the very end of your output, emit:
- exactly one BOFU_META line on success:
  BOFU_META: {"object_id":"<id>","entry_type":"hub|child","hub_id":"<hub id>","hub_slug":"<hub slug>","child_count":"<count-or-blank>","wp_url":"<wp admin or preview url>","working_doc":"<path>","published_url":"<live url>"}
- exactly one final status line:
  BOFU_COMPLETE: <live url>
  or
  BOFU_FAILED: <slug-or-content-key> <reason>
PROMPT_EOF
)

EXIT_CODE=0
# Byte offset of the shared error log, so this run's own stderr can be read back.
ERROR_LOG_OFFSET=$(wc -c < "${ERROR_LOG}" 2>/dev/null | tr -d ' ' || echo 0)
# Run agent (codex first, claude fallback per agent-policy.toml).
"${VAULT}/x_System/Assistant/scripts/invoke-agent.sh" "${PROMPT}" \
    > "${RUN_OUTPUT}" 2>> "${ERROR_LOG}" \
    || EXIT_CODE=$?

cat "${RUN_OUTPUT}" >> "${RUN_LOG}"
END_TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S %Z')

STATUS_LINE=$(grep -E "^BOFU_(COMPLETE|FAILED):" "${RUN_OUTPUT}" | tail -1 || true)
META_LINE=$(grep -E "^BOFU_META:" "${RUN_OUTPUT}" | tail -1 || true)
SLACK_ROOT_DRAFT=$(awk '/SLACK_DRAFT_ROOT_BEGIN/{flag=1; next} /SLACK_DRAFT_ROOT_END/{flag=0} flag' "${RUN_OUTPUT}")
# Sanitize: strip draft-focused language (agent writes during draft phase, wrapper posts after publish)
SLACK_ROOT_DRAFT=$(printf '%s' "${SLACK_ROOT_DRAFT}" | sed \
    -e 's/[Dd]raft ready[^.]*\./Published./g' \
    -e 's/[Dd]raft complete[^.]*\./Published./g' \
    -e 's/[Dd]raft is ready[^.]*\./Published./g' \
    -e 's/[Ss]tatus: draft/Status: published/g' \
    -e 's/[Ss]tatus remains draft/Status: published/g' \
    -e 's/remains in draft/is now live/g')
SLACK_DRAFT_OK=1
if [ -z "${SLACK_ROOT_DRAFT}" ]; then
    SLACK_DRAFT_OK=0
fi
INFERRED_COMPLETE=0
if [ ${EXIT_CODE} -eq 0 ] && [ -z "${STATUS_LINE}" ]; then
    LIVE_OK=$(python3 - "${TARGET_URL}" "${TARGET_SLUG}" <<'PY' 2>> "${ERROR_LOG}" || true
import subprocess
import sys

import requests

target_url = sys.argv[1].strip()
slug = sys.argv[2].strip("/").split("/")[-1]
get_secret = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
user = subprocess.run([get_secret, "yourco-wp-username"], capture_output=True, text=True, check=True).stdout.strip()
pw = subprocess.run([get_secret, "yourco-wp-app-password"], capture_output=True, text=True, check=True).stdout.strip()

page_ok = False
if target_url:
    try:
        page_resp = requests.head(target_url, allow_redirects=True, timeout=20)
        if page_resp.status_code == 405:
            page_resp = requests.get(target_url, allow_redirects=True, timeout=20)
        page_ok = page_resp.status_code == 200
    except requests.RequestException:
        page_ok = False

rest_ok = False
try:
    rest_resp = requests.get(
        f"https://company.example/wp-json/yourco/v1/ai-bofus",
        params={"slug": slug, "status": "publish", "per_page": 20},
        auth=(user, pw),
        timeout=30,
    )
    if rest_resp.ok:
        body = rest_resp.json()
        items = body.get("results") if isinstance(body, dict) else body
        for item in (items or []):
            if item.get("slug") == slug and item.get("status") == "publish":
                rest_ok = True
                break
except requests.RequestException:
    rest_ok = False

print("1" if page_ok and rest_ok else "0")
PY
)
    if [ "${LIVE_OK}" = "1" ]; then
        INFERRED_COMPLETE=1
        STATUS_LINE="BOFU_COMPLETE: ${TARGET_URL}"
        echo "[${END_TIMESTAMP}] No BOFU_COMPLETE token found. Recovering via live published-state check." >> "${RUN_LOG}"
    fi
fi

if [ ${EXIT_CODE} -eq 0 ] && [[ "${STATUS_LINE}" == BOFU_COMPLETE:* ]]; then
    FINAL_URL=${STATUS_LINE#BOFU_COMPLETE: }
    FINAL_URL=$(echo "${FINAL_URL}" | tr -d '[:space:]')

    META_JSON=${META_LINE#BOFU_META: }
    OBJECT_ID=$(python3 -c "import json,sys; data=json.loads(sys.argv[1]) if sys.argv[1] else {}; print(data.get('object_id',''))" "${META_JSON}" 2>> "${ERROR_LOG}" || true)
    FINAL_ROW_TYPE=$(python3 -c "import json,sys; data=json.loads(sys.argv[1]) if sys.argv[1] else {}; print(data.get('entry_type',''))" "${META_JSON}" 2>> "${ERROR_LOG}" || true)
    FINAL_HUB_ID=$(python3 -c "import json,sys; data=json.loads(sys.argv[1]) if sys.argv[1] else {}; print(data.get('hub_id',''))" "${META_JSON}" 2>> "${ERROR_LOG}" || true)
    FINAL_HUB_SLUG=$(python3 -c "import json,sys; data=json.loads(sys.argv[1]) if sys.argv[1] else {}; print(data.get('hub_slug',''))" "${META_JSON}" 2>> "${ERROR_LOG}" || true)
    FINAL_CHILD_COUNT=$(python3 -c "import json,sys; data=json.loads(sys.argv[1]) if sys.argv[1] else {}; print(data.get('child_count',''))" "${META_JSON}" 2>> "${ERROR_LOG}" || true)
    WP_URL=$(python3 -c "import json,sys; data=json.loads(sys.argv[1]) if sys.argv[1] else {}; print(data.get('wp_url',''))" "${META_JSON}" 2>> "${ERROR_LOG}" || true)

    if [ -z "${OBJECT_ID}" ]; then
        OBJECT_ID=$(python3 - "${TARGET_SLUG}" <<'PY' 2>> "${ERROR_LOG}" || true
import subprocess
import sys

import requests

get_secret = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
user = subprocess.run([get_secret, "yourco-wp-username"], capture_output=True, text=True, check=True).stdout.strip()
pw = subprocess.run([get_secret, "yourco-wp-app-password"], capture_output=True, text=True, check=True).stdout.strip()
slug = sys.argv[1].strip("/").split("/")[-1]
r = requests.get(
    "https://company.example/wp-json/yourco/v1/ai-bofus",
    params={"slug": slug, "status": "any", "per_page": 20},
    auth=(user, pw),
    timeout=30,
)
body = r.json() if r.ok else []
items = body.get("results") if isinstance(body, dict) else body
for item in (items or []):
    if item.get("slug") == slug:
        print(item.get("id") or "")
        break
PY
)
    fi

    if [ -z "${WP_URL}" ] && [ -n "${OBJECT_ID}" ]; then
        WP_URL="https://company.example/wp-admin/post.php?post=${OBJECT_ID}&action=edit"
    fi

    FINAL_ROW_TYPE=${FINAL_ROW_TYPE:-${ROW_TYPE}}
    FINAL_HUB_ID=${FINAL_HUB_ID:-${HUB_ID}}
    FINAL_HUB_SLUG=${FINAL_HUB_SLUG:-${HUB_SLUG}}

    TRIPWIRE_OUTPUT=$(mktemp "/tmp/${JOB_NAME}-${RUN_ID}-row${ROW_NUMBER}-tripwire-XXXXXX.json")
    TRIPWIRE_EXIT=0

    if [ -n "${OBJECT_ID}" ]; then
        python3 "${TRIPWIRE}" \
            --object-id "${OBJECT_ID}" \
            --run-date "$(date '+%Y-%m-%d')" \
            > "${TRIPWIRE_OUTPUT}" 2>> "${ERROR_LOG}" \
            || TRIPWIRE_EXIT=$?
        cat "${TRIPWIRE_OUTPUT}" >> "${RUN_LOG}"
    else
        echo "{\"ok\": false, \"stage\": \"resolve\", \"error\": \"could not resolve BOFU object id from ${FINAL_URL}\"}" > "${TRIPWIRE_OUTPUT}"
        cat "${TRIPWIRE_OUTPUT}" >> "${RUN_LOG}"
        TRIPWIRE_EXIT=2
    fi

    if [ ${TRIPWIRE_EXIT} -eq 0 ] && [ ${SLACK_DRAFT_OK} -eq 1 ]; then
        # Canonicalize through the shared wrap_bare_urls helper:
        # bare URLs -> <>,
        # bare domains/emails -> backticks, non-entity angles + bare & encoded.
        # The agent prompt asks for pre-wrapped URLs, but a single bare domain
        # (company.example) slipping through auto-links on store, mutating the text
        # and tripping post_with_gate's bare-token preflight / integrity check so
        # the post silently never lands. Already-wrapped <URL|label> entities are
        # stashed and preserved untouched, so this is safe on compliant drafts.
        SLACK_ROOT_DRAFT=$(printf '%s' "${SLACK_ROOT_DRAFT}" | python3 "${VAULT}/x_System/Skills/utilities/api/slack-api/scripts/wrap_bare_urls.py")
        SLACK_POST_OUTPUT=$(CALLING_SKILL="marketing/websites/yourcompany/bofu-page" \
            python3 "${VAULT}/x_System/Skills/utilities/api/slack-api/scripts/post_to_auto_approved_channel.py" \
                --token-keychain-account slack-bot-token \
                --channel C0EXSVP000 \
                --text "${SLACK_ROOT_DRAFT}" 2>> "${ERROR_LOG}" || true)
        printf '%s\n' "${SLACK_POST_OUTPUT}" >> "${RUN_LOG}"
        SLACK_NOTE=""
        if ! printf '%s' "${SLACK_POST_OUTPUT}" | grep -q '"ok":[[:space:]]*true'; then
            # Soft warning only. Publish + tripwire already confirmed the page
            # is live and healthy. Slack notification is a courtesy post; its
            # failure must not roll back the row's success state in the sheet.
            echo "[${END_TIMESTAMP}] Row ${ROW_NUMBER} Slack post failed (publish is live)." >> "${RUN_LOG}"
            SLACK_NOTE="; slack-post-failed (soft warn, publish succeeded)"
            python3 "${SEND_MSG}" \
                --channel-id errors \
                --mention-owner \
                --message ":warning: **BOFU Slack Post Warning (publish succeeded)**
**Row:** ${ROW_NUMBER}
**Content key:** ${CONTENT_KEY}
**URL:** ${FINAL_URL}
**Reason:** live publish + tripwire passed; Slack root post failed
**Row status:** marked published in sheet (this is a soft warn, not a row fail)
Log: \`x_System/Assistant/logs/${JOB_NAME}-${RUN_ID}-row${ROW_NUMBER}.log\`" \
                >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
        fi
        python3 "${PICKER}" success "${ROW_NUMBER}" "${FINAL_URL}" "${OBJECT_ID}" "${WP_URL}" \
            --row-type "${FINAL_ROW_TYPE}" \
            --hub-id "${FINAL_HUB_ID}" \
            --hub-slug "${FINAL_HUB_SLUG}" \
            --child-count "${FINAL_CHILD_COUNT}" \
            --completion-note "BOFU published by scheduled cron run ${RUN_ID}${SLACK_NOTE}" \
            >> "${RUN_LOG}" 2>> "${ERROR_LOG}"
        echo "[${END_TIMESTAMP}] Row ${ROW_NUMBER} complete: ${FINAL_URL}" >> "${RUN_LOG}"
    elif [ ${SLACK_DRAFT_OK} -eq 0 ]; then
        python3 "${PICKER}" fail "${ROW_NUMBER}" "missing-slack-draft" >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
        echo "[${END_TIMESTAMP}] Row ${ROW_NUMBER} missing Slack draft block." >> "${RUN_LOG}"
        python3 "${SEND_MSG}" \
            --channel-id errors \
            --mention-owner \
            --message ":warning: **BOFU Slack Draft Failure**
**Row:** ${ROW_NUMBER}
**Content key:** ${CONTENT_KEY}
**URL:** ${FINAL_URL}
**Reason:** missing \`SLACK_DRAFT_ROOT\` block
Log: \`x_System/Assistant/logs/${JOB_NAME}-${RUN_ID}-row${ROW_NUMBER}.log\`" \
            >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
        exit 1
    else
        FAILED_CHECKS=$(python3 -c "import json; d=json.load(open('${TRIPWIRE_OUTPUT}')); print(','.join(d.get('failed_checks',[])) or d.get('error','unknown'))" 2>> "${ERROR_LOG}" || echo "unknown")
        TRASH_STATUS=$(python3 -c "import json; d=json.load(open('${TRIPWIRE_OUTPUT}')); tr=d.get('trashed') or {}; print('trashed' if tr.get('ok') else f\"trash-failed: {tr.get('error','none')}\")" 2>> "${ERROR_LOG}" || echo "unknown")
        python3 "${PICKER}" fail "${ROW_NUMBER}" "tripwire-post-publish: ${FAILED_CHECKS} | ${TRASH_STATUS}" >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
        echo "[${END_TIMESTAMP}] Row ${ROW_NUMBER} tripwire failed: ${FAILED_CHECKS} | ${TRASH_STATUS}" >> "${RUN_LOG}"
        python3 "${SEND_MSG}" \
            --channel-id errors \
            --mention-owner \
            --message ":no_entry: **BOFU Tripwire Failure**
**Row:** ${ROW_NUMBER}
**Content key:** ${CONTENT_KEY}
**URL:** ${FINAL_URL}
**Failed checks:** \`${FAILED_CHECKS}\`
**Live status:** ${TRASH_STATUS}
Log: \`x_System/Assistant/logs/${JOB_NAME}-${RUN_ID}-row${ROW_NUMBER}.log\`" \
            >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
        exit 1
    fi
elif [ ${EXIT_CODE} -eq 0 ] && [[ "${STATUS_LINE}" == BOFU_FAILED:* ]]; then
    FAIL_REASON=${STATUS_LINE#BOFU_FAILED: }
    python3 "${PICKER}" fail "${ROW_NUMBER}" "${FAIL_REASON}" >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
    echo "[${END_TIMESTAMP}] Row ${ROW_NUMBER} reported failure: ${FAIL_REASON}" >> "${RUN_LOG}"
    python3 "${SEND_MSG}" \
        --channel-id errors \
        --mention-owner \
        --message ":warning: **BOFU QA Failure**
**Row:** ${ROW_NUMBER}
**Content key:** ${CONTENT_KEY}
**Reason:** ${FAIL_REASON}
Log: \`x_System/Assistant/logs/${JOB_NAME}-${RUN_ID}-row${ROW_NUMBER}.log\`" \
        >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
    # Always emit the run-done summary line + completion notify even on a blocked/
    # dedup outcome (e.g. already-live, root-demand-collision). BOFU_FAILED is often
    # the *right* no-op call, not a hard error, so finalization must still report the
    # run finished instead of going silent. Result reflects the actual verdict.
    # Let the dedup-block path reach the summary block below so blocked runs
    # include their Run-done line and notification.
    SUMMARY_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')
    echo "[${SUMMARY_TS}] Run ${RUN_ID} done: row ${ROW_NUMBER} not published (${FAIL_REASON})." >> "${LOG_FILE}"
    python3 "${SEND_MSG}" \
        --channel-id google-drive \
        --message ":scroll: **BOFU cron run complete**
**Run ID:** ${RUN_ID}
**Date:** $(date '+%Y-%m-%d')
**Row:** ${ROW_NUMBER}
**Content key:** ${CONTENT_KEY}
**Result:** not published (${FAIL_REASON})
Log: \`x_System/Assistant/logs/${JOB_NAME}.log\`" \
        >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || true
    exit 1
else
    ERROR_TAIL=$(tail -5 "${ERROR_LOG}" 2>/dev/null || echo "(no error tail)")
    # Provider usage limit with no page work started (no BOFU_META): the row did
    # nothing wrong, so release it back to the pool instead of the terminal
    # `failed` state. invoke-agent.sh has already parked the exhausted backend,
    # so the next tick runs on the other one. Previously, a row was
    # marked failed on a Codex usage limit and never retried.
    RUN_STDERR=$(tail -c +"$((ERROR_LOG_OFFSET + 1))" "${ERROR_LOG}" 2>/dev/null || true)
    if [ -z "${META_LINE}" ] && [ "${EXIT_CODE}" -eq 78 ]; then
        # 78 = invoke-agent.sh found no worker, so nothing ran on this row.
        python3 "${PICKER}" release "${ROW_NUMBER}" "no eligible worker (exit 78), no page work started; released for retry" >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
        ERROR_TAIL="${ERROR_TAIL}
(row released for retry: no eligible worker, no page work started)"
    elif [ -z "${META_LINE}" ] && printf '%s' "${RUN_STDERR}" | grep -qiE "you.{0,3}ve hit your (usage )?limit|claude usage limit reached|approaching usage limit"; then
        python3 "${PICKER}" release "${ROW_NUMBER}" "provider usage limit before any page work; released for retry on the other backend" >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
        echo "[${END_TIMESTAMP}] Row ${ROW_NUMBER} hit a provider usage limit before any page work; released for retry." >> "${RUN_LOG}"
        ERROR_TAIL="${ERROR_TAIL}
(row released for retry: provider usage limit, no page work started)"
    else
        python3 "${PICKER}" fail "${ROW_NUMBER}" "runner-crash: exit ${EXIT_CODE}, no status token" >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
    fi
    echo "[${END_TIMESTAMP}] Row ${ROW_NUMBER} session exited ${EXIT_CODE} without a status token." >> "${RUN_LOG}"
    python3 "${SEND_MSG}" \
        --channel-id errors \
        --mention-owner \
        --message ":rotating_light: **Cron Failure: ${JOB_NAME}**
**Row:** ${ROW_NUMBER}
**Content key:** ${CONTENT_KEY}
**Exit code:** ${EXIT_CODE}
**Last 5 error lines:**
\`\`\`
${ERROR_TAIL}
\`\`\`
Log: \`x_System/Assistant/logs/${JOB_NAME}-${RUN_ID}-row${ROW_NUMBER}.log\`" \
        >> "${RUN_LOG}" 2>> "${ERROR_LOG}" || true
    exit 1
fi

SUMMARY_TS=$(date '+%Y-%m-%d %H:%M:%S %Z')
echo "[${SUMMARY_TS}] Run ${RUN_ID} done: row ${ROW_NUMBER} completed." >> "${LOG_FILE}"
python3 "${SEND_MSG}" \
    --channel-id google-drive \
    --message ":scroll: **BOFU cron run complete**
**Run ID:** ${RUN_ID}
**Date:** $(date '+%Y-%m-%d')
**Row:** ${ROW_NUMBER}
**Content key:** ${CONTENT_KEY}
**Result:** completed
Log: \`x_System/Assistant/logs/${JOB_NAME}.log\`" \
    >> "${LOG_FILE}" 2>> "${ERROR_LOG}" || true

exit 0
