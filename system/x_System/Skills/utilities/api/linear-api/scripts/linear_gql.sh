#!/usr/bin/env bash
# linear_gql.sh: run a GraphQL query/mutation against the Linear API.
#
# Usage:
#   linear_gql.sh '<graphql>' ['<json-variables>']
#
# Examples:
#   linear_gql.sh '{ viewer { id name email } }'
#   linear_gql.sh 'query($id:String!){ issue(id:$id){ identifier title } }' '{"id":"TEAM-12"}'
#
# Credentials: linear-api-key from Keychain (service harness-secret) via get-secret.sh.
# Linear personal API keys go in the Authorization header RAW (no "Bearer " prefix).
# Output: pretty-printed JSON to stdout. Exits non-zero if the response contains GraphQL errors.

set -euo pipefail

QUERY="${1:-}"
# Use empty default then promote to "{}" because bash parameter expansion
# eats one of the braces if the default is written literally as ${2:-{}}.
VARIABLES="${2:-}"
if [[ -z "$VARIABLES" ]]; then VARIABLES='{}'; fi

if [[ -z "$QUERY" ]]; then
  echo "Usage: $0 '<graphql>' ['<json-variables>']" >&2
  exit 64
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# scripts/ -> linear-api/ -> api/ -> utilities/ -> Skills/ -> x_System/ -> vault root
GET_SECRET="${SCRIPT_DIR}/../../../../../Scripts/get-secret.sh"

KEY="$("$GET_SECRET" linear-api-key)"
if [[ -z "$KEY" ]]; then
  echo "ERROR: could not resolve linear-api-key from get-secret.sh" >&2
  exit 1
fi

# Build the request body safely (handles quotes/newlines in the query).
BODY="$(QUERY="$QUERY" VARIABLES="$VARIABLES" python3 -c '
import json, os
print(json.dumps({"query": os.environ["QUERY"], "variables": json.loads(os.environ["VARIABLES"])}))
')"

TMP="$(mktemp -t linear_gql)"
trap 'rm -f "$TMP"' EXIT

printf 'header = "Authorization: %s"\n' "$KEY" | curl -sS --config - -X POST https://api.linear.app/graphql \
  -H "Content-Type: application/json" \
  -d "$BODY" -o "$TMP"

python3 - "$TMP" <<'PY'
import json, sys
with open(sys.argv[1]) as f:
    data = json.load(f)
print(json.dumps(data, indent=2))
sys.exit(1 if data.get("errors") else 0)
PY
