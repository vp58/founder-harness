# Setup: Attio CRM

**What it unlocks:** Contact and company lookup, deal pipeline reviews, relationship tracking, record enrichment

**Used by:** person-research, company-research, pipeline-review, relationship-nudge, triage/attio, update-profile, mention-sync

## Steps

1. Go to your Attio workspace settings
2. Navigate to Developers > API Keys
3. Create a new API key with read/write access
4. Save it:

Save it to macOS Keychain (see [[Secrets Management]]):

```bash
# User-level storage (login keychain):
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents attio-api-key
```

## Optional: Attio MCP Server

If you use Claude Code with MCP, Attio may already be available as a remote MCP server through Claude's integrations. Check your MCP server list. The brain's skills will auto-detect and prefer MCP tools when available, falling back to direct API calls.

For Codex, add the official hosted Attio MCP server and complete OAuth:

```bash
codex mcp add attio --url https://mcp.attio.com/mcp
codex mcp login attio
codex mcp get attio
```

Expected Codex config:

```toml
[mcp_servers.attio]
url = "https://mcp.attio.com/mcp"
```

## Verify

```bash
curl -s https://api.attio.com/v2/self \
  --config <(printf 'header = "Authorization: Bearer %s"\n' "$(x_System/Scripts/get-secret.sh attio-api-key)") \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK - workspace:', d.get('data',{}).get('workspace',{}).get('name','?')) if 'data' in d else print('FAIL:', d)"
```

Verify the Codex MCP connection:

```bash
codex mcp list | grep attio
```

## Without this

CRM lookups, pipeline reviews, and contact enrichment won't work. Person research falls back to vault-only data (no external enrichment). Skills that need CRM context (call prep, relationship nudge) will have degraded output.
