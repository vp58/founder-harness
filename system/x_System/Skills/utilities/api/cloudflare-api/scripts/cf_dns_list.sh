#!/usr/bin/env bash
# List all DNS records for a Cloudflare zone (auto-detects account).
# Usage: cf_dns_list.sh DOMAIN
set -euo pipefail

DOMAIN="${1:?usage: cf_dns_list.sh DOMAIN}"
HERE=$(cd "$(dirname "$0")" && pwd)

read -r ZONE_ID ACCT <<< "$("$HERE/cf_zone_id.sh" "$DOMAIN")"
GET_SECRET="${THE_SYSTEM_VAULT_ROOT:-__HARNESS_HOME__}/x_System/Scripts/get-secret.sh"
TOKEN=$(THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK=1 "$GET_SECRET" "$ACCT")

TMP=$(mktemp)
printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -s --config - "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records?per_page=100" \
  -o "$TMP"

python3 -c "
import json
d = json.load(open('$TMP'))
print(f'zone $DOMAIN ({\"$ACCT\"}) has {len(d.get(\"result\", []))} records:')
for r in d.get('result', []):
    p = 'proxied' if r.get('proxied') else 'dns-only'
    print(f\"  {r['id']}  {r['type']:6s}  {r['name']:40s}  -> {r['content']:60s}  {p}\")
"
rm -f "$TMP"
