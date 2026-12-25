# Setup: Discord Bot

**What it unlocks:** Post to Discord channels (review channel, daily brief, content, errors)

**Used by:** discord-api, export notifications, review channel posts, daily brief delivery

## Steps

1. Go to https://discord.com/developers/applications
2. Click "New Application", name it (e.g., "Brain")
3. Go to "Bot" section, click "Reset Token"
4. Copy the bot token
5. Save it:

Save it to macOS Keychain (see [[Secrets Management]]):

```bash
# User-level storage (login keychain):
python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents discord-bot-token
```

6. Under "Bot" settings, enable:
   - Message Content Intent
   - Server Members Intent (if you want member lookups)

7. Go to "OAuth2" > "URL Generator"
   - Select scope: `bot`
   - Select permissions: `Send Messages`, `Read Message History`, `Embed Links`, `Attach Files`
   - Copy the generated URL and open it to invite the bot to your server

8. Update the guild ID and channel IDs in the discord-api skill or your MEMORY.md

## Verify

```bash
curl -s https://discord.com/api/v10/users/@me \
  --config <(printf 'header = "Authorization: Bot %s"\n' "$(x_System/Scripts/get-secret.sh discord-bot-token)") \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print('OK - bot:', d.get('username','?')) if 'username' in d else print('FAIL:', d)"
```

## Without this

Discord notifications (export results, review channel, daily brief, content drafts) won't be delivered. Skills that post to Discord will fail silently or report errors.
