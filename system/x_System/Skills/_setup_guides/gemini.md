# Setup: Google Gemini API Key

**What it unlocks:** Image generation (Gemini 3 Pro, 3.1 Flash), nano-banana MCP server for Gemini tools

**Used by:** Image generation fallback chain, any skill using nano-banana MCP

## Steps

1. Go to https://aistudio.google.com/apikey
2. Click "Create API key"
3. Select or create a Google Cloud project
4. Copy the key
5. Save it:

Save it to macOS Keychain (see [[Secrets Management]]):

```bash
# User-level storage (login keychain):
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents gemini-api-key
```

Or set as environment variable:
```bash
export GEMINI_API_KEY="$(x_System/Scripts/get-secret.sh gemini-api-key)"
```

## Optional: nano-banana MCP Server

For Gemini image generation via MCP (used by some skills):

```bash
# Add to .mcp.json at vault root
{
  "mcpServers": {
    "nano-banana": {
      "command": "npx",
      "args": ["-y", "@anthropics/nano-banana"],
      "env": {
        "GOOGLE_API_KEY": "your-gemini-key"
      }
    }
  }
}
```

## Verify

```bash
curl -s https://generativelanguage.googleapis.com/v1beta/models \
  --config <(printf 'header = "x-goog-api-key: %s"\n' "$(x_System/Scripts/get-secret.sh gemini-api-key)") \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK -', len(d.get('models',[])), 'models') if 'models' in d else print('FAIL:', d)"
```

## Cost

Gemini API has a generous free tier. Image generation costs are minimal compared to OpenAI.

## Without this

If OpenAI is configured, this is optional (Gemini serves as fallback). If neither is configured, image generation fails entirely.
