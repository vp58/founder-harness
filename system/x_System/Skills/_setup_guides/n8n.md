# Setup: n8n (Workflow Automation)

**What it unlocks:** Create, manage, and execute automated workflows (email routing, data pipelines, scheduled tasks)

**Used by:** n8n-mcp-tools-expert, n8n-code-javascript, n8n-code-python, n8n workflow skills

## Steps

### 1. Get an n8n Instance

- **Cloud (easiest)**: Sign up at https://app.n8n.cloud
- **Self-hosted**: Run via Docker: `docker run -it --rm -p 5678:5678 n8nio/n8n`

### 2. Create API Key

1. Go to Settings > API in your n8n instance
2. Create a new API key
3. Save it:

Save it to macOS Keychain (see [[Secrets Management]]):

```bash
# Interactive user session (login keychain):
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents n8n-api-key
```

### 3. Optional: n8n MCP Server

If available as a remote MCP server through Claude's integrations, the brain will auto-detect and use it. This provides richer workflow creation capabilities through the SDK.

## Verify

```bash
curl -s https://your-instance.app.n8n.cloud/api/v1/workflows \
  --config <(printf 'header = "X-N8N-API-KEY: %s"\n' "$(x_System/Scripts/get-secret.sh n8n-api-key)") \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK -', len(d.get('data',[])), 'workflows') if 'data' in d else print('FAIL:', d)"
```

## Without this

Workflow automation skills won't work. You can still use the brain's manual skills for everything, but automated email routing, scheduled tasks, and data pipelines won't be available.
