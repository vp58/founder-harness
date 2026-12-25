---
name: cloudflare-api
description: Direct Cloudflare API access across the owner's three Cloudflare accounts (personal personal, work-personal lab, and YourCompany Inc org). Covers DNS record CRUD, proxy toggling, page rules, bulk redirects, zone discovery, and account selection.
user-invocable: false
allowed-tools: Read, Bash
version: 1.2
last_updated: 2026-06-06
exportable: true
---

# Cloudflare API skill

Direct API access patterns for managing Cloudflare zones, DNS, and edge rules. Three accounts, three tokens, all in macOS Keychain.

## The three accounts

Use one Cloudflare account, or keep experiments and live sites in separate accounts. The rows below are an example.

| # | Account name (in Cloudflare UI) | Account ID | Login | Purpose |
|---|---|---|---|---|
| 1 | **you@personal.example's Account** | `<PERSONAL_ACCOUNT_ID>` | `you@personal.example` | Personal personal. The owner's side projects. |
| 2 | **you@company.example's Account** | `<LAB_ACCOUNT_ID>` | `you@company.example` | Work-personal LAB. Pre-production work projects, experimental projects not yet moved to the org account. |
| 3 | **YourCompany, Inc.** | `<ORG_ACCOUNT_ID>` | `you@company.example` (org member) | The actual YourCompany company account. Real production zones. |

Accounts 2 and 3 are both visible when the owner logs in as `you@company.example`; the dashboard's account switcher toggles between them.

## Credentials and token-to-account map

All tokens live in `harness-secret` Keychain service.

| Keychain name | Sees account(s) | Use for |
|---|---|---|
| `cloudflare-api-token` | Personal personal (1) | Personal projects only |
| `cloudflare-work-api-token` | Lab (2) | Lab work projects only |
| `cloudflare-owner-yourcompany` | Lab (2) AND YourCompany Inc Org (3) | Anything in either account. Required for YourCompany Inc Org. |

Notes:
- The `cloudflare-owner-yourcompany` token has org-member scope, so it sees both work accounts. Prefer the narrower `cloudflare-work-api-token` for lab work to keep blast radius small; reach for `cloudflare-owner-yourcompany` only when touching YourCompany Inc Org zones.
- No single token sees all three accounts. The probe pattern below tries each in priority order.

Read a token:

```bash
TOKEN=$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh cloudflare-work-api-token)
```

NEVER `security dump-keychain`. Always query the specific account name. If you need a token whose name you do not know, ask the owner rather than enumerate.

## Zones by account

This is a snapshot; verify with `cf_zone_id.sh DOMAIN` before acting.

Identify the Cloudflare account that owns the target zone using the owner's configured accounts.




## Before any "deploy blocked" or "credential blocked" report (P0)

Run the resolver first and quote it:

```bash
python3 __HARNESS_HOME__/x_System/Scripts/deploy-access-check.py            # every registered site
python3 __HARNESS_HOME__/x_System/Scripts/deploy-access-check.py --site owner-blog
```

It enumerates every Cloudflare credential name in the System keychain (metadata only), reads each with no UI, never prints a value, and proves per site the permission the deploy needs (Pages Edit via the non-mutating `upload-token` call; CI sites via the latest GitHub Actions run). It prints the working token, the command, and the last successful deploy. Site registry: `x_System/Scripts/deploy-routes.json`; add every new deploy target there. `send_message.py` refuses a Discord blocker report for a site the resolver can still deploy. One token failing is never the whole answer: the three tokens see different accounts, and `cloudflare-work-api-token` returns 401 on `/user/tokens/verify` while still working (it is account-scoped).

## Pick the right account

If you do not know which account a domain is on, query each token. The wrong token returns an empty zones list (success: true, result: []), not an auth error, so checking the count is the only reliable signal:

```bash
for ACCT in cloudflare-api-token cloudflare-work-api-token cloudflare-owner-yourcompany; do
  T=$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh "$ACCT")
  curl -s "https://api.cloudflare.com/client/v4/zones?name=DOMAIN.HERE" \
    --config <(printf 'header = "Authorization: Bearer %s"\n' "$T") \
    -o /tmp/cf.json
  COUNT=$(python3 -c "import json; print(len(json.load(open('/tmp/cf.json')).get('result', [])))")
  echo "$ACCT: $COUNT zones"
done
```

The probe tries tokens in narrowest-to-broadest order so lab zones match the lab-scoped token first, and YourCompany Inc Org zones fall through to the org-scoped token. The first token that returns `1` is the right one for that domain.

## Common operations

### List zones (sanity check)

```bash
curl -s "https://api.cloudflare.com/client/v4/zones?per_page=50" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -o /tmp/cf.json
python3 -c "
import json
for z in json.load(open('/tmp/cf.json')).get('result', []):
    print(f'{z[\"name\"]:30s} {z[\"id\"]} {z[\"status\"]}')
"
```

### List DNS records in a zone

```bash
curl -s "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records?per_page=100" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -o /tmp/cf.json
python3 -c "
import json
for r in json.load(open('/tmp/cf.json')).get('result', []):
    p = 'proxied' if r.get('proxied') else 'dns-only'
    print(f\"{r['type']:6s} {r['name']:40s} {r['content']:50s} {p}\")
"
```

### Create a DNS record

```bash
curl -s -X POST "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -H "Content-Type: application/json" \
  --data '{
    "type": "CNAME",
    "name": "www",
    "content": "<app-host>.up.railway.app",
    "ttl": 1,
    "proxied": false
  }' \
  -o /tmp/cf.json
```

`ttl: 1` means "auto" (Cloudflare's default 5min when proxied, 5min when not). For TXT/CNAME during cert provisioning use `proxied: false`.

### Update a DNS record (PATCH = partial; PUT = full replace)

```bash
curl -s -X PATCH "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records/$RECORD_ID" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -H "Content-Type: application/json" \
  --data '{"proxied": false}' \
  -o /tmp/cf.json
```

The most common edit. Toggling the orange cloud is a one-field PATCH.

### Delete a DNS record

```bash
curl -s -X DELETE "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records/$RECORD_ID" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN")
```

### Create a redirect rule (apex .com to .ai pattern)

Cloudflare's modern redirect path is **Bulk Redirect Lists** plus **Single Redirect Rules**. The legacy Page Rules API still works but new work should use Single Redirects.

Single redirect (whole-domain 301):

```bash
# 1. Create a redirect ruleset for the product.example zone (one-time per zone)
curl -s -X POST "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/rulesets" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -H "Content-Type: application/json" \
  --data '{
    "name": "redirect-to-yourproduct-ai",
    "kind": "zone",
    "phase": "http_request_dynamic_redirect",
    "rules": [{
      "expression": "(http.host eq \"product.example\" or http.host eq \"product.example\")",
      "action": "redirect",
      "action_parameters": {
        "from_value": {
          "status_code": 301,
          "target_url": {
            "expression": "concat(\"https://product.example\", http.request.uri.path)"
          },
          "preserve_query_string": true
        }
      }
    }]
  }' \
  -o /tmp/cf.json
```

The `product.example` zone still needs an A or AAAA proxied record at `@` so requests reach Cloudflare's edge for the redirect to fire. Use any IP (the rule intercepts before origin):

```bash
curl -s -X POST "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -H "Content-Type: application/json" \
  --data '{"type":"A","name":"@","content":"192.0.2.1","ttl":1,"proxied":true}'
```

## Cert provisioning gotcha (Railway, Vercel, Fly, anything Let's Encrypt)

When the platform asks for a CNAME and provisions Let's Encrypt itself, Cloudflare proxy MUST be OFF (gray cloud) until the cert lands. Reason: Let's Encrypt's HTTP-01 / TLS-ALPN challenge needs to reach the platform directly. Cloudflare's edge intercepts, the challenge fails, and provisioning hangs forever.

Sequence:
1. Add CNAME with `proxied: false`
2. Add the platform's TXT verify record
3. Wait ~2-5 min for cert to provision
4. Confirm `https://yourdomain.com/health` (or equivalent) returns 200
5. Optional: flip to `proxied: true` for Cloudflare's caching/security

If you flip on step 5, set Cloudflare SSL/TLS mode to **Full (strict)** in the same zone (default is "Full"; strict is required so Cloudflare validates the origin cert and the platform's cert is what actually serves).

## Zone settings

Common zone-level toggles (SSL mode, Always Use HTTPS, HSTS):

```bash
# Set SSL/TLS mode to Full (strict)
curl -s -X PATCH "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/settings/ssl" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -H "Content-Type: application/json" \
  --data '{"value":"strict"}'

# Force HTTPS
curl -s -X PATCH "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/settings/always_use_https" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  -H "Content-Type: application/json" \
  --data '{"value":"on"}'
```

## Pagination

The list endpoints default to 20 results. If a zone has more than 20 records, paginate:

```bash
curl -s "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records?per_page=100&page=1" ...
```

`result_info.total_pages` tells you how many pages exist.

## Helper scripts

This skill ships four scripts under `scripts/`:

- `cf_zone_id.sh DOMAIN` finds a zone id across both accounts. Echoes the zone id and the account name to use.
- `cf_dns_list.sh DOMAIN` lists all DNS records for a zone (auto-detects account).
- `cf_dns_set_proxied.sh DOMAIN RECORD_NAME true|false` toggles the orange cloud on a record by name.
- `verify_analytics_read.py` checks all three tokens for the `zone.analytics.read` permission by running a real GraphQL `httpRequests1dGroups` query. Exits non-zero if any token lacks the permission.

The three shell scripts pick the right token automatically using the multi-account probe pattern above. None of them require the owner to specify which account.

## Security hook compatibility

The vault PreToolUse security hook blocks pipelines that pipe downloaded content into a shell (`curl ... | sh`, `curl ... | python3 -c`). Always:

1. `curl ... -o /tmp/file.json`
2. `python3 -c "import json; ..."` (reads the file)

The two-step pattern is on every example above.

## Deploying apps on yourcompany.net (the established stack)

We deploy our own apps on the `yourcompany.net` zone aggressively, and we own the execution end to end. Check that the deployment token has only the permissions the deploy needs.

**Standard stack for a new app on the domain:**

1. Cloudflare Worker (optionally with static `[assets]`) as the runtime, or an Astro app via `@astrojs/cloudflare`.
2. D1 for structured data; `wrangler secret put` (piped from Keychain via `get-secret.sh`) for secrets. Never plaintext secrets in repo.
3. Deploy with `wrangler` using the org token from Keychain, account id pinned in the config:
   ```bash
   export CLOUDFLARE_API_TOKEN=$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh cloudflare-owner-yourcompany)
   export CLOUDFLARE_ACCOUNT_ID=<ORG_ACCOUNT_ID>
   wrangler d1 migrations apply <db> --remote --config wrangler.prod.toml
   wrangler deploy --config wrangler.prod.toml
   ```
4. Custom subdomain via a **Workers custom domain** (`[[routes]]` with `custom_domain = true` in wrangler), so Cloudflare auto-manages the DNS record and edge cert. A worker upload can succeed while route attachment returns `403`. When it does, attach the domain directly with the account-scoped API (use the account-scoped `workers/domains` endpoint when authorized for custom domains):
   ```bash
   curl -s -X PUT "https://api.cloudflare.com/client/v4/accounts/<ORG_ACCOUNT_ID>/workers/domains" \
     --config <(printf 'header = "Authorization: Bearer %s"\n' "$CLOUDFLARE_API_TOKEN") -H "Content-Type: application/json" \
     --data '{"zone_id":"<ZONE_ID>","hostname":"<sub>.yourcompany.net","service":"<worker-name>","environment":"production"}' \
     -o /tmp/cf.json
   ```

Canonical reference implementation: `x_System/Dashboards/product-brain-mcp/` (Worker + D1 + assets, `wrangler.prod.toml`, README deploy block). Copy that pattern for any new app on the domain.

### Live deployments (example inventory format)

| Hostname | What it is | Type | Account / source |
|---|---|---|---|
| `app.yourcompany.net` | Example Worker app | Worker + D1 + assets | org acct |






Astro + `@astrojs/cloudflare` dashboards can also deploy via wrangler. Leave unrelated existing workers in the org account untouched.

To re-verify the live list: list workers with `GET accounts/<ORG_ACCOUNT_ID>/workers/scripts`, workers custom domains with `GET accounts/<ORG_ACCOUNT_ID>/workers/domains`, and DNS with `GET zones/<ZONE_ID>/dns_records`.

## When to use this skill vs Cloudflare dashboard UI

Use the API when:
- Toggling a single setting in a known location (proxy on/off, TTL change, CNAME swap)
- Bulk DNS record creation/migration
- Programmatic verification (DNS records exist, cert provisioned, redirect fires)

Use the UI when:
- Setting up a new zone for the first time and you want to see the full picture
- Debugging an unfamiliar feature (Page Shield, Workers, R2 routing)
- Granting a team member access (the API token approach is for automation, not user management)

## Token rotation

Cloudflare API tokens expire when explicitly rotated, never auto-expire. Rotate yearly minimum, or sooner if a token leaks. Rotation flow:

1. Cloudflare dashboard, profile, API Tokens, Create Token (use the same scopes as the old one)
2. Store new token in keychain under the same account name (overwrite):
   ```bash
   python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents cloudflare-work-api-token
   ```
3. Verify with `cf_zone_id.sh product.example`
4. Revoke old token in the Cloudflare UI

`-U` updates if the entry exists, creates otherwise. The 60-day passphrase prompt does not fire on re-add.
