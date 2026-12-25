---
id: {UUID}
title: {short title generated from first message}
discord_channel_id: 100000000004857199
discord_thread_id: {thread_id}
claude_session_id: {UUID}
status: active
created: {ISO-8601}
last_message_at: {ISO-8601}
message_count: 0
last_action_by: claude
tags: []
---

# {title}

## Summary
{One-paragraph rolling summary, updated by the session each turn.}

## Open loops
- [ ] {tracked across turns}

## Transcript

{Appended each turn as:
### YYYY-MM-DD HH:MM PT, user
{message body}

### YYYY-MM-DD HH:MM PT, claude
{response body}
}
