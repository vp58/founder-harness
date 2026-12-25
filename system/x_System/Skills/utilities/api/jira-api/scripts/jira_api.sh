#!/usr/bin/env bash
# jira_api.sh: call the Jira Cloud REST API v3 for your site.
#
# Usage:
#   jira_api.sh <METHOD> <path> [<json-body>]
#
# Examples:
#   jira_api.sh GET /rest/api/3/myself
#   jira_api.sh GET '/rest/api/3/project/search?maxResults=100'
#   jira_api.sh GET /rest/api/3/issue/YourCompany-123
#   jira_api.sh POST /rest/api/3/issue '{"fields":{...}}'
#
# Credentials: BASIC AUTH, email + API token. NOT interactive OAuth.
#   - atlassian-api-token  (required) from Keychain service harness-secret
#   - atlassian-email      (optional) defaults to you@company.example
# Both are read via x_System/Scripts/get-secret.sh.
#
# Why basic auth and not OAuth: an Atlassian OAuth access token expires in ~1h and
# its refresh requires a browser consent round trip. That is unusable for crons and
# background agents. An API token does not expire on a session boundary and needs
# no browser. See SKILL.md.
#
# Output: pretty-printed JSON to stdout. Exits non-zero on HTTP >= 400.

set -euo pipefail

METHOD="${1:-}"
API_PATH="${2:-}"
BODY="${3:-}"

if [[ -z "$METHOD" || -z "$API_PATH" ]]; then
  echo "Usage: $0 <METHOD> <path> [<json-body>]" >&2
  exit 64
fi

SITE="${JIRA_SITE:-https://your-site.atlassian.net}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# scripts/ -> jira-api/ -> api/ -> utilities/ -> Skills/ -> x_System/ -> vault root
GET_SECRET="${SCRIPT_DIR}/../../../../../Scripts/get-secret.sh"

TOKEN="$("$GET_SECRET" atlassian-api-token 2>/dev/null || true)"
if [[ -z "$TOKEN" ]]; then
  cat >&2 <<'MSG'
ERROR: atlassian-api-token is not in the Keychain.

This is a Keychain gap, not a reason to open a browser. To fix it:
  1. Owner generates a token at https://id.atlassian.com/manage-profile/security/api-tokens
  2. Store it. This asks for the token:
       python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents atlassian-api-token

Do NOT substitute interactive OAuth. See jira-api/SKILL.md.
MSG
  exit 1
fi

EMAIL="$("$GET_SECRET" atlassian-email 2>/dev/null || true)"
if [[ -z "$EMAIL" ]]; then EMAIL="you@company.example"; fi

TMP="$(mktemp -t jira_api)"
trap 'rm -f "$TMP"' EXIT

CURL_ARGS=(
  -sS -X "$METHOD"
  --config -
  -H "Accept: application/json"
  -H "Content-Type: application/json"
  -w '\n%{http_code}'
  -o "$TMP"
)

if [[ -n "$BODY" ]]; then
  CURL_ARGS+=(-d "$BODY")
fi

# The token goes to curl on standard input, so it never shows in a process list.
HTTP_CODE="$(printf 'user = "%s:%s"\n' "$EMAIL" "$TOKEN" | curl "${CURL_ARGS[@]}" "${SITE}${API_PATH}" | tail -n1)"

python3 - "$TMP" "$HTTP_CODE" <<'PY'
import json, sys
path, code = sys.argv[1], sys.argv[2]
raw = open(path).read()
try:
    print(json.dumps(json.loads(raw), indent=2))
except Exception:
    print(raw)
if code and int(code) >= 400:
    print(f"HTTP {code}", file=sys.stderr)
    sys.exit(1)
PY
