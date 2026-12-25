# Slack Inbox Configuration

## Reading/Searching: MCP Tools (claude_ai_Slack)

- `slack_read_channel` - read channel messages
- `slack_read_thread` - read thread replies
- `slack_read_user_profile` - get user info
- `slack_search_channels` - find channels
- `slack_search_public` - search public messages
- `slack_search_public_and_private` - search all messages
- `slack_search_users` - find users

## Sending Messages: Direct Slack API

Skill reference: `x_System/Skills/utilities/api/slack-api/SKILL.md`

- NEVER use MCP tools (`slack_send_message`, `slack_send_message_draft`, `slack_schedule_message`) for sending; route sends through the approval gate below.
- NEVER call `chat.postMessage` directly for outbound sends.
- Stage every send as an Approve card; the daemon posts it after the owner's tap. Agents never run the send wrappers:
  - `python3 x_System/Skills/utilities/api/discord-api/scripts/request_approval.py --no-wait --send-operation slack_post --slack-channel <CHANNEL_ID> --channel-id <DISCORD_THREAD_ID> --action "Slack post" --target "<name>" --draft-file <file>`
- `post_with_gate.py` runs `require_gate_pass.py` and enforces an approval contract with exact outgoing text hash match.
- For corrections, stage the same way with `--send-operation slack_update --slack-message-ts <MESSAGE_TS>`.

## Key Channels

- Use the owner's designated channel for assistant communication, if configured. Send direct messages only with the owner's approval.
- Deliver the daily brief only to a destination the owner has approved.
- Use the designated assistant task channel, if configured. Automatic task creation is off unless the owner enables it.

## Triage Flow

1. Search for recent DMs and mentions: `slack_search_public_and_private` with query `to:me` or mentions
2. Read unread channels for important messages (including #ceo-assist)
3. For each actionable item: create task or draft response
4. Drafts only (never send without Tier 3 confirmation)
5. When delegating to an assistant, draft a message for the designated channel mentioning `<@EA_SLACK_ID>`. Use the direct Slack API skill to post only after Tier 3 confirmation.
