# Setup: Apollo (People & Company Enrichment)

**What it unlocks:** Enrich contact records with job titles, company info, social profiles, email verification

**Used by:** person-research, company-research, record-enrichment

## Steps

1. Sign up at https://www.apollo.io (free tier available)
2. Go to Settings > Integrations > API
3. Copy your API key
4. Save it:

Save it to macOS Keychain (see [[Secrets Management]]):

```bash
# User-level storage (login keychain):
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents apollo-api-key
```

## Optional: Apollo MCP Server

If Apollo is available as a remote MCP server through Claude's integrations, the brain will auto-detect and prefer it. This provides richer search and enrichment capabilities.

## Verify

```bash
curl -s "https://api.apollo.io/api/v1/auth/health" \
  --config <(printf 'header = "X-Api-Key: %s"\n' "$(x_System/Scripts/get-secret.sh apollo-api-key)") \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK') if d.get('is_logged_in') else print('FAIL:', d)"
```

## Without this

Person and company research falls back to vault-only data and web searches. No automated enrichment of contact records. Still functional, just less thorough.
