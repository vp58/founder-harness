#!/usr/bin/env bash
# Toggle the orange cloud (proxy) on a DNS record by name.
# Usage: cf_dns_set_proxied.sh DOMAIN RECORD_NAME true|false
# Example: cf_dns_set_proxied.sh product.example product.example false
set -euo pipefail

DOMAIN="${1:?usage: cf_dns_set_proxied.sh DOMAIN RECORD_NAME true|false}"
NAME="${2:?usage: cf_dns_set_proxied.sh DOMAIN RECORD_NAME true|false}"
PROXIED="${3:?usage: cf_dns_set_proxied.sh DOMAIN RECORD_NAME true|false}"
HERE=$(cd "$(dirname "$0")" && pwd)

if [ "$PROXIED" != "true" ] && [ "$PROXIED" != "false" ]; then
  echo "ERROR: third arg must be 'true' or 'false', got '$PROXIED'" >&2
  exit 1
fi

read -r ZONE_ID ACCT <<< "$("$HERE/cf_zone_id.sh" "$DOMAIN")"
GET_SECRET="${THE_SYSTEM_VAULT_ROOT:-__HARNESS_HOME__}/x_System/Scripts/get-secret.sh"
TOKEN=$(THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK=1 "$GET_SECRET" "$ACCT")

# Find record id by name
TMP=$(mktemp)
printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -s --config - "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records?name=$NAME" \
  -o "$TMP"

RECORD_ID=$(python3 -c "
import json, sys
d = json.load(open('$TMP'))
for r in d.get('result', []):
    if r.get('type') in ('A','AAAA','CNAME'):
        print(r['id'])
        break
")
rm -f "$TMP"

if [ -z "$RECORD_ID" ]; then
  echo "ERROR: no proxiable record (A/AAAA/CNAME) named $NAME in $DOMAIN" >&2
  exit 1
fi

# PATCH proxied
TMP=$(mktemp)
printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -s --config - -X PATCH "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records/$RECORD_ID" \
  -H "Content-Type: application/json" \
  --data "{\"proxied\":$PROXIED}" \
  -o "$TMP"

python3 -c "
import json
d = json.load(open('$TMP'))
if d.get('success'):
    r = d['result']
    print(f'OK: {r[\"name\"]} -> {r[\"content\"]} proxied={r[\"proxied\"]}')
else:
    print('FAIL:', d.get('errors'))
    raise SystemExit(1)
"
rm -f "$TMP"
