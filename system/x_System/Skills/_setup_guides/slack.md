# Setup: Slack Integration

**What it unlocks:** Read/search Slack messages, send authorized messages via the Slack API with transparent attribution

**Used by:** comms/slack, triage/slack, review channel posts, daily brief posts

## Steps

### Option A: User Token (recommended for full access)

1. Go to https://api.slack.com/apps
2. Create a new app (or use existing)
3. Under "OAuth & Permissions", add these User Token Scopes:
   - `channels:read`, `channels:history`
   - `groups:read`, `groups:history`
   - `im:read`, `im:history`
   - `mpim:read`, `mpim:history`
   - `chat:write`
   - `search:read`
   - `users:read`
   - `files:read`
4. Install to workspace
5. Copy the User OAuth Token (starts with `xoxp-`)
6. Save the JSON blob to macOS Keychain (see [[Secrets Management]]). The keychain stores the entire JSON as the secret value; consumers parse it after retrieval:

```bash
# Interactive user session (login keychain):
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents slack-token
```

### Option B: Slack MCP (read/search only)

If you use Claude Code with MCP, Slack may be available as a remote MCP server. Use it for reading and searching. For outbound messages, preserve bot attribution or clearly disclose automated authorship when posting through an authorized user account.

## Verify

```bash
TOKEN=$(x_System/Scripts/get-secret.sh slack-token | python3 -c "import sys,json; print(json.load(sys.stdin)['token'])")
curl -s https://slack.com/api/auth.test --config <(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN") \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK - user:', d.get('user','?')) if d.get('ok') else print('FAIL:', d)"
```

Then say which Slack member is you, so your own messages are never taken for a reply. In Slack open your profile, choose the three dots, then **Copy member ID**, and run:

```bash
.harness/bin/harness owner slack_user_id=<your member id>
```

## Without this

Slack triage, Slack search, and Slack message sending won't work. Skills that post to Slack channels (daily brief, review channel) will fail.
