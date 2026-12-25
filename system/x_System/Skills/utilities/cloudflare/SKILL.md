---
name: cloudflare
description: Manage Cloudflare DNS, Pages deployments, and domain configuration.
argument-hint: [action] [domain]
user-invocable: false
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
version: 1.1
last_updated: 2026-07-28
exportable: true
---

> **Credentials note:** This setup stores credentials in macOS Keychain (service `harness-secret`). Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading plaintext files directly. See [[Secrets Management]] for the canonical pattern.

# Sub-skill: Cloudflare Management

Manage DNS records, Cloudflare Pages deployments, and domain configuration for the owner's websites.

## Account

- **Account:** you@personal.example's Account
- **Account ID:** `ACCOUNT_ID`

## Authentication

> Check the site's repo AGENTS.md for the deployment target and required token.

### 1. Workers/Pages deploy token (canonical for Workers)
- **Keychain name:** `cloudflare-personal-workers-token` (service `harness-secret`)
- **Permissions:** Scope the deployment token to the resources and operations required by the project.
- **Expiry:** Monitor credential expiry and schedule rotation before deployment access lapses.
- **Usage:** `export CLOUDFLARE_API_TOKEN="$(x_System/Scripts/get-secret.sh cloudflare-personal-workers-token)"`, then `npx wrangler deploy`. Works headless on any machine, no browser.
- **New machine setup with 1Password:** with the owner's approval, run `x_System/Scripts/bootstrap-cloudflare-deploy-token.sh` once in a local terminal on that machine, screen unlocked, with the 1Password app installed so it can approve the sign-in. It reads the token from 1Password (`op://Harness/cloudflare-personal-workers-token/password`) into the local Keychain, or mints a fresh one from the global API key and mirrors it back to 1Password. No secret is typed and nothing is written to disk.
- **You cannot copy the credential between Macs over SSH.** macOS exposes the login Keychain only to the GUI login session, so an SSH session can neither read nor write it, in either direction, even with the screen unlocked. For this 1Password workflow, run the bootstrap locally on the target machine.

### Troubleshooting missing or orphaned tokens (read this before escalating)

If `cloudflare-personal-workers-token` is missing on a host, audit both login and System keychains with `mirror-secrets-to-system-keychain.sh --audit`. If the token exists only in another machine's login keychain, `wrangler deploy` for Workers-based projects cannot run from hosts missing it in their System keychain.

Check both of these potential causes of deployment failure:

- `bootstrap-cloudflare-deploy-token.sh` was **RETIRED** and now exits 78. The "new machine setup" line above is therefore stale: do not send anyone to that script.
- `get-secret.sh` became **System-keychain-only**, with no login-keychain, 1Password, file, or cross-host fallback. A credential sitting in a login keychain is now invisible to every unattended job.

**Do NOT diagnose this as a missing permission.** If a general-purpose token lacks Workers permissions, verify which credential is designated for deployment before changing any scopes. If the designated Workers token is missing from the target host, provision it through the reviewed protected path without expanding unrelated permissions.

The credential cannot be copied between Macs over SSH; the login keychain is GUI-session only.

**Orphaned login-keychain pitfall:** If deploy tokens sit only in a machine's **login keychain** while its System keychain is empty, because `get-secret.sh` is System-only, **not even that machine can run the deploy**: the sanctioned reader looks past the login keychain and returns nothing. The credential is ORPHANED in a store we no longer read, not missing, and no Cloudflare permission is wrong. Reach peer machines over the LAN (`<host>.local`, `<lan-ip>`) if remote VPN/mesh access reports offline.

**OAuth troubleshooting:** Check the local `wrangler login` session independently. Note that an exported `CLOUDFLARE_API_TOKEN` OVERRIDES that session, so an `Authentication error [10000]` says nothing about whether OAuth works; unset the env vars to test it separately.

### 2. DNS-only API token
- **Keychain name:** `cloudflare-api-token`
- **Permissions:** `dns_records:read`, `dns_records:edit`, `zone:read`. No Workers access, so it cannot deploy.
- **Usage:** `Authorization: Bearer <token>`

### 3. Global API key (break-glass, minting only)
- **Keychain name:** `cloudflare-global-api-key`
- **Usage:** `X-Auth-Email: you@personal.example` + `X-Auth-Key: <key>`. Full account access, so prefer a scoped token for everything routine. Use it to mint or re-mint the deploy token above.
- **Known limit:** rejected by `GET /user/tokens` ("Invalid format for X-Auth-Key header"), so it can create tokens but cannot list them. Audit and revoke tokens in the dashboard.

### Do NOT rely on `wrangler login` (OAuth)
It is per-machine and it expires. The OAuth token does **not** reliably auto-refresh: once the refresh token dies, `wrangler deploy` fails headless with `Failed to fetch auth token: 400 Bad Request / Not logged in`, and it cannot be repaired without a human at a browser. Silent OAuth expiry can leave published posts returning 404. Use the Keychain token so no deploy ever depends on one machine's browser session.

### Gotcha: the login Keychain locks when the screen locks
`get-secret.sh` then returns nothing and reads look like "secret not found" when the item is really still there (metadata reads keep working, value reads do not). An unattended agent run will hit this. Both `deploy-post.sh` and the bootstrap script detect it and say so explicitly. The fix is to unlock the Mac, not to re-create the credential.

## Zones

| Domain | Zone ID | Status |
|--------|---------|--------|
| site-d.example | `ZONE_ID` | Active |
| blog.example | `ZONE_ID` | Active |

## Pages Projects

| Project | Domain | Repo | Branch | Deploy Method |
|---------|--------|------|--------|---------------|
| site-d | site-d.example | `your-github-user/site-d` | main | Cloudflare Pages direct upload (`wrangler pages deploy dist`) |

## Workers Projects

| Worker | Domain | Repo | Deploy Method |
|--------|--------|------|---------------|
| Example blog (Pages) | blog.example | `your-github-user/owner-blog` | Cloudflare **Pages**, deployed by `scripts/deploy-post.sh <slug>` with `cloudflare-api-token`. DNS: proxied CNAMEs to `owner-blog.pages.dev`. Redirects run as bundled `_worker.js`. |


**Important:** Neither project uses Git-triggered builds. Always run the deploy command after pushing.

## Quick Commands

Define this once per shell. It reads the token from your saved secrets and hands it to curl through a pipe, so the token is never in a file or on a command line:
```bash
cf_auth() { printf 'header = "Authorization: Bearer %s"\n' "$(x_System/Scripts/get-secret.sh cloudflare-api-token)"; }
```

**List zones:**
```bash
curl -s --config <(cf_auth) \
  "https://api.cloudflare.com/client/v4/zones" | python3 -m json.tool
```

**List DNS records for a zone:**
```bash
curl -s --config <(cf_auth) \
  "https://api.cloudflare.com/client/v4/zones/ZONE_ID/dns_records" | python3 -m json.tool
```

**Deploy a Pages project:**
```bash
cd /path/to/site && npm run build && npx wrangler pages deploy dist --project-name PROJECT_NAME
```

**List Pages projects:**
```bash
npx wrangler pages project list
```

**Add custom domain to Pages (requires OAuth token):**
```bash
OAUTH=$(python3 -c "import toml;print(toml.load('$HOME/Library/Preferences/.wrangler/config/default.toml')['oauth_token'])" 2>/dev/null || grep oauth_token ~/Library/Preferences/.wrangler/config/default.toml | cut -d'"' -f2)
curl -s -X POST "https://api.cloudflare.com/client/v4/accounts/ACCOUNT_ID/pages/projects/PROJECT/domains" \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$OAUTH") \
  -H "Content-Type: application/json" \
  -d '{"name":"domain.com"}'
```

## DNS Management

**Add a CNAME record:**
```bash
curl -s -X POST "https://api.cloudflare.com/client/v4/zones/ZONE_ID/dns_records" \
  --config <(cf_auth) \
  -H "Content-Type: application/json" \
  -d '{"type":"CNAME","name":"subdomain","content":"target.example.com","proxied":true,"ttl":1}'
```

**Delete a DNS record:**
```bash
curl -s -X DELETE "https://api.cloudflare.com/client/v4/zones/ZONE_ID/dns_records/RECORD_ID" \
  --config <(cf_auth)
```

## Pages Deployment Flow

1. Build the site locally (`npm run build`)
2. Deploy with wrangler: `npx wrangler pages deploy dist --project-name PROJECT`
3. Add custom domain if new (via API with OAuth token)
4. Update DNS CNAME to point to `PROJECT.pages.dev`
5. Wait ~5 min for SSL certificate provisioning

## Related

- site-d website skill: `x_System/Skills/marketing/websites/site-d/SKILL.md`
- side-project website skill: `x_System/Skills/marketing/websites/side-project/SKILL.md`
- owner-blog website skill: `x_System/Skills/marketing/websites/owner-blog/SKILL.md`
