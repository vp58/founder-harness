#!/usr/bin/env bash
# Prefer the vault virtual environment when available, otherwise use Homebrew Python.
TS_PY="__HOME__/.local/share/harness/venv/bin/python3"; [ -x "$TS_PY" ] || TS_PY=/opt/homebrew/bin/python3
set -euo pipefail

VAULT_ROOT="${THE_SYSTEM_VAULT_ROOT:-__HARNESS_HOME__}"
GET_SECRET="$VAULT_ROOT/x_System/Scripts/get-secret.sh"
SERVER="${1:-}"

need_secret() {
  "$GET_SECRET" "$1"
}

case "$SERVER" in
  airtable)
    export AIRTABLE_API_KEY="$(need_secret airtable-api-key)"
    exec npx -y airtable-mcp-server@1.13.0
    ;;
  apollo)
    exec "$TS_PY" "$VAULT_ROOT/x_System/Scripts/mcp-runtime/runtime.py" launch apollo
    ;;
  discord)
    exec "$TS_PY" "$VAULT_ROOT/x_System/Scripts/mcp-runtime/runtime.py" launch discord
    ;;
  flights)
    # Local flight search requires no key or login and supports search only.
    exec "$TS_PY" "$VAULT_ROOT/x_System/Skills/personal/flight-booking/scripts/flights_mcp.py"
    ;;
  gamma)
    # Official Gamma hosted MCP via stdio bridge; key read from Keychain inside the bridge.
    exec "$TS_PY" "$VAULT_ROOT/x_System/Scripts/gamma_mcp_bridge.py"
    ;;
  higgsfield|higgsfield-api)
    # The local Higgsfield bridge resolves credentials through Keychain and
    # proxies the official Higgsfield MCP. higgsfield-api is a
    # legacy alias. Local HTTP: higgsfield_bridge.py serve-http. Shell: higgsfield_bridge.py call.
    exec "$TS_PY" "$VAULT_ROOT/x_System/Scripts/higgsfield_bridge.py" serve-stdio
    ;;
  robinhood)
    # The Robinhood bridge provides read-only access. Purchases are disabled.
    exec "$TS_PY" "$VAULT_ROOT/x_System/Scripts/robinhood_bridge.py" serve-stdio
    ;;
  metabase)
    export METABASE_API_KEY="$(need_secret metabase-api-key)"
    export METABASE_URL="https://your-service.metabaseapp.com"
    exec node __HOME__/.local/lib/metabase-mcp/node_modules/@cognitionai/metabase-mcp-server/dist/server.js --read
    ;;
  nano-banana)
    exec "$TS_PY" "$VAULT_ROOT/x_System/Scripts/mcp-runtime/runtime.py" launch nano-banana
    ;;
  *)
    echo "Usage: $0 {airtable|apollo|discord|flights|gamma|higgsfield|metabase|nano-banana|robinhood}" >&2
    exit 64
    ;;
esac
