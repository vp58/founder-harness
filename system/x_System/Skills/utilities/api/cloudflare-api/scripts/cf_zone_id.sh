#!/usr/bin/env bash
# Find the Cloudflare zone id for a domain across all three accounts:
#   1. cloudflare-api-token             personal account
#   2. cloudflare-work-api-token        work account
#   3. cloudflare-owner-yourcompany     organization account
# Order is narrowest-scope first so the returned token has minimum blast radius.
# Usage: cf_zone_id.sh DOMAIN
# Echoes "ZONE_ID ACCOUNT_NAME" on success, exit 1 on not found.
set -euo pipefail

DOMAIN="${1:?usage: cf_zone_id.sh DOMAIN}"
GET_SECRET="${THE_SYSTEM_VAULT_ROOT:-__HARNESS_HOME__}/x_System/Scripts/get-secret.sh"

for ACCT in cloudflare-api-token cloudflare-work-api-token cloudflare-owner-yourcompany; do
  # Route through get-secret.sh: it checks login then System keychain, distinguishes
  # a real miss from a locked/denied keychain, and never reaches 1Password unless
  # explicitly opted in. Reading `security` directly here used to swallow a locked
  # keychain as "not present" and silently skip to the next account.
  TOKEN=$(THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK=1 "$GET_SECRET" "$ACCT" 2>/dev/null) || TOKEN=""
  if [ -z "$TOKEN" ]; then continue; fi
  TMP=$(mktemp)
  printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -s --config - "https://api.cloudflare.com/client/v4/zones?name=$DOMAIN" \
    -o "$TMP"
  ZID=$(python3 -c "
import json, sys
d = json.load(open('$TMP'))
if not d.get('success'):
    sys.exit(0)
for z in d.get('result', []):
    print(z['id'])
    break
")
  rm -f "$TMP"
  if [ -n "$ZID" ]; then
    echo "$ZID $ACCT"
    exit 0
  fi
done

echo "ERROR: zone $DOMAIN not found in any configured Cloudflare account" >&2
exit 1
