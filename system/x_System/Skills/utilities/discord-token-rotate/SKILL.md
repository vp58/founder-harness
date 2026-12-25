---
name: discord-token-rotate
description: Rotate the Harness Discord bot token after Discord force-resets it (1000-identify limit) or on manual regeneration. One script updates Keychain + 1Password, restarts all gateway agents, verifies READY, and flags the stuck cx-chat queue.
user-invocable: true
allowed-tools: Read, Bash
version: 1.0
last_updated: 2026-08-29
exportable: false
---

# Discord Bot Token Rotation

Use when Discord invalidates the bot token or when the token is regenerated manually in the developer portal.

## Symptoms of a dead token

- `discord-gateway/logs/client.log`: `4004 Authentication failed` (client treats this as FATAL and stops reconnecting).
- `marker-watcher.log`: `approver-token fetch failed ... 401` every poll.
- The owner's Discord messages to cx-chat never get a reply.

## P0: how the new token must arrive

**Never have the owner paste the token into Discord.** The cx-chat listener redacts secrets (`[REDACTED BY LISTENER]`), so the token is destroyed in transit and the message stalls in the queue.  The token must arrive out-of-band: through an approved protected provisioning workflow.

## Procedure

1. Get the new token onto the clipboard (or pipe it on stdin). It comes from Discord's reset email or https://discord.com/developers/applications > Harness > Bot > Reset Token.
2. Run:

```bash
__HARNESS_HOME__/x_System/Skills/utilities/discord-token-rotate/scripts/rotate_discord_token.sh
```

The script, in order: validates the token authenticates as the Harness bot BEFORE saving anything; writes Keychain `harness-secret`/`discord-bot-token` and verifies the `get-secret.sh` roundtrip; best-effort updates the 1Password fallback (`op://Harness/discord-bot-token`); verifies that each authorized plugin uses the rotated credential through its approved credential provider; wipes the stale gateway session state and kickstarts `discord-gateway-client`, `discord-marker-watcher`, and `codex-discord-bridge`; waits up to 90s for `READY user=Harness` in client.log; and reports how many cx-chat messages are stuck in `state='received'`.

3. **Drain the queue.** The gateway self-heals but the cx-chat queue does not (see memory `reference_discord_token_rotation_queue_no_selfdrain`). In the `cx-chat` tmux session run `conversations/scripts/queue/drainer.py` replay, then `drain-one` per message.
4. **Verify at the asset**: with the owner's approval, send a real Discord message and confirm the reply lands in the channel. READY in a log is not proof.
5. **Update every host that uses the token.** Include any scheduled jobs that send through `send_message.py` -> `get-secret.sh` using a separate System keychain copy, even if the Discord gateway runs elsewhere. A stale token can cause `401: Unauthorized` errors and silently interrupt reports and `#errors` alerts while jobs appear to run normally.

   Step 3a handles configured remote hosts automatically. If a protected keychain requires sudo, run the rotation from an interactive terminal and expect a password prompt. If a host is unreachable, mark rotation incomplete. Use only reviewed provisioning that restricts credential access to authorized consumers.

   On each configured host, using `ssh` for remote hosts, confirm that `get-secret.sh discord-bot-token` authenticates against `https://discord.com/api/v10/users/@me` as the configured bot ID.

## Prevention (why this shouldn't recur)

`discord-gateway/client.py` has two guards:

- Fatal close codes (4004 etc.) stop reconnection entirely and alert `#errors`.
- A **persistent IDENTIFY ledger** (`state/identify_ledger.json`): max 20 IDENTIFYs/hour and 400/day, counted across process restarts, so a launchd crash loop can never reach Discord's 1000/day reset threshold. When exhausted the client sleeps and alerts `#errors` instead of exiting (exiting would let launchd relaunch it and defeat the budget).

If the `#errors` channel shows "IDENTIFY budget exhausted", something is crash-looping; fix the cause in `logs/client.log` rather than raising the budget.
