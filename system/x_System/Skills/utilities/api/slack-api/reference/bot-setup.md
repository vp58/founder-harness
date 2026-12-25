# Bot Identity Setup (BotA-YourProduct, BotB-YourProduct, ...)

Manual one-time steps to provision a YourProduct bot identity for posting via `slack_bot_post.py`. Code-side wiring (registry entry, allowlist, send script) lives in the parent SKILL.md "Bot Identities" section. This file is the human checklist.

## Provisioning paths

- **New app**: register the Slack app and provision its token.
- **Existing app**: coordinate authorized access with the app administrator.

## BotA-YourProduct (new app)

1. Open https://api.slack.com/apps in the YourCompany workspace context. Click **Create New App** > **From scratch**.
2. App name: `BotA-YourProduct`. Workspace: YourCompany. Click **Create App**.
3. **Basic Information** > **Display Information**: app icon (YourCompany-brand image), short description ("Marketing department YourProduct agent"), background color.
4. **OAuth & Permissions** > **Scopes** > **Bot Token Scopes**, add:
   - `chat:write`
   - `channels:read`
   - `groups:read`
   - `channels:history`
   - `groups:history`
   - `users:read`
5. **App Home** > **Your App's Presence in Slack** > **Display Name (Bot Name)** = `BotA-YourProduct`. **Default username** = `product-bot`. Toggle **Always Show My Bot as Online** on if desired.
6. **OAuth & Permissions** > **Install to Workspace**. Approve. Copy the **Bot User OAuth Token** (starts with `xoxb-`).
7. Add to Keychain:
   - On a Mac: `python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents slack-bot-a-token`
   - On each other computer that posts as this bot: provision the bot token through the approved credential writer with access restricted to authorized applications.
8. Invite BotA-YourProduct to the test channel in Slack: open `#&lt;your-test-slack-channel&gt;`, type `/invite @BotA-YourProduct`, send.
9. Smoke test from the computer running the bot:
   ```bash
   python3 x_System/Skills/utilities/api/slack-api/scripts/slack_bot_post.py \
     --bot product_bot --channel &lt;CHANNEL_ID&gt; \
     --text "BotA-YourProduct phase 1 hello."
   ```
10. With the owner's approval, run a smoke test from the project root on the computer running the bot:
    ```bash
    python3 x_System/Skills/utilities/api/slack-api/scripts/slack_bot_post.py --bot '<BOT_NAME>' --channel '<CHANNEL_ID>' --text 'YourProduct bot smoke test.'
    ```

## BotB-YourProduct (existing Slack app)

1. Slack-DM the app owner:
   > Hi, I want to start posting as this bot from my machines for some of my own workflows (no change to your cron). Two options: (a) share the Bot User OAuth Token through a password manager and I'll mirror it into my Keychain, or (b) add me as a collaborator on the app at api.slack.com/apps so I can read it directly. Which works for you?
2. Once you have the token, add it to the credential store on each computer that posts as this bot:
   - On a Mac: `python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents slack-bot-b-token`
   - On each other computer that posts as this bot: provision the bot token through the approved credential writer with access restricted to authorized applications.
3. Invite BotB-YourProduct to `#&lt;your-test-slack-channel&gt;` (it is already in its production channel): `/invite @BotB-YourProduct`.
4. Smoke test:
   ```bash
   python3 x_System/Skills/utilities/api/slack-api/scripts/slack_bot_post.py \
     --bot product_bot2 --channel &lt;CHANNEL_ID&gt; \
     --text "BotB-YourProduct integration test from laptop."
   ```

## What can go wrong

- **`xoxb-` prefix check fails**: the value stored in Keychain is not the Bot User OAuth Token. It is probably the User OAuth Token (`xoxp-`) or App-Level Token (`xapp-`). Re-copy from **OAuth & Permissions** > **Bot User OAuth Token**.
- **`not_in_channel` from Slack**: bot user is not invited to that channel. In Slack, run `/invite @<Bot-Name>`.
- **The app owner declines to share the token**: register a new Slack app (separate from theirs), add it to `bot-channels.json` as a third bot key, and either migrate their cron to the new app later or run both in parallel.
- **Bot avatar is the default Slack robot**: upload a YourCompany-brand-aligned image at **Basic Information** > **Display Information** > **App Icon** before letting the bot post outside the test channel.

## Verifying tokens are in place (no Slack call)

```bash
bash x_System/Scripts/get-secret.sh slack-bot-a-token | head -c 6 ; echo
# Expect: xoxb-

bash x_System/Scripts/get-secret.sh slack-bot-b-token | head -c 6 ; echo
# Expect: xoxb-
```
