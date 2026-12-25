---
name: slack
description: Slack triage. Scans DMs, mentions, and channels in the YourCompany workspace. Detects replies, presents actionable items, creates tasks and drafts.
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, ToolSearch
deps: [slack-api, comms, comms/slack, task-management, mention-sync]
version: 1.2
last_updated: 2026-03-06
exportable: true
---

# Skill: Slack Triage

Processes Slack inbox (DMs, @mentions, channel activity) to zero. Every unhandled message must reach a resolution: task created, reply drafted, or acknowledged.

**Before starting:** Load these references:
- `../reference/principles.md` (presentation rules, safety tiers, priority)
- `x_System/Assistant/triage/rules.md` (learned rules)
- `x_System/Skills/utilities/api/slack-api/SKILL.md` (API mechanics, mrkdwn formatting)
- `x_System/Skills/comms/SKILL.md` (shared voice and safety policy)
- `x_System/Skills/comms/slack/SKILL.md` (Slack draft and send policy)
- `x_System/Skills/task-management/SKILL.md` (task creation)
- `x_System/Assistant/EA.md` (EA details)

## Key References

- The owner's Slack ID: `<OWNER_SLACK_ID>`
- Your assistant, if you have one: `<EA_SLACK_ID>`
- Teammate: `<TEAMMATE_SLACK_ID>`

- Assistant coordination channel, if used: `<CHANNEL_ID>`
- `#owner-daily-brief`: `<CHANNEL_ID>` (**DEPRECATED**, daily brief moved to the owner's channel (`<DISCORD_CHANNEL_ID>`). Use `notify.py`.)
- `#review`: `<CHANNEL_ID>` (**DEPRECATED**, review channel moved to the owner's channel (`<DISCORD_CHANNEL_ID>`). Use `notify.py`. Always @owner-handle.)

API patterns: `reference/slack-setup.md`

## Reading vs Sending

- **Reading/searching:** MCP tools (slack_read_channel, slack_search_public_and_private, etc.) Keyword search: `python3 x_System/Skills/utilities/api/slack-api/scripts/slack_search.py --terms "..." --hours N --json` is the canonical path and works in headless runs where the Slack MCP connector is not loaded; never report Slack as unsearchable (see slack-api "Slack search").
- **Sending:** ALWAYS use direct Slack API skill (`x_System/Skills/utilities/api/slack-api/SKILL.md`). Never MCP send tools (they bypass the local approval gate).
- MCP has attachment limitation: strips `attachments` field, making forwarded messages invisible. Use direct API to see forwarded content.

## Draft Approval Gate (Non-Negotiable)

Before any outbound Slack action (DM, channel post, thread reply, or message update):

1. Draft first, then present the draft ONLY as its staged Approve card (`request_approval.py --no-wait --send-operation ...`), never as plain text in the owner's channel (rule drafts-always-staged-with-approve-button; `notify.py` refuses a draft body with no live card).
2. The owner's Approve tap on that card is the approval.
3. A typed `yes send`, `send` or `approved` never fires a send by itself.
4. If the card is no longer at the bottom of the thread, void it and restage the same draft.
5. If the owner requests edits, revise and re-approve before any send.

## Session Flow

### 1. Scan for Activity

Use `slack_search_public_and_private` with queries like `to:me` and `from:me` to find recent DMs and mentions since last triage. See `reference/slack-setup.md` for details.

Use `last_triage` from `x_System/Assistant/triage/_state.json` as the baseline timestamp.

### 2. Reply Detection (Critical)

**Before presenting any DM or @mention as actionable:** Fetch the FULL thread/channel history INCLUDING the owner's messages (`<OWNER_SLACK_ID>`). Check if:
- The last message in the thread is from the owner, OR
- The owner sent a message AFTER the target message

If yes: skip silently. The owner already handled it.

**Reactions (thumbs up, etc.) do NOT count as replies.** Only actual messages count.

**Implementation bug to avoid:** Do NOT filter out the owner's messages during the initial scan. Always retain them to detect replies.

### 3. Classify & Process

Use priority classification from `principles.md`. Present one at a time per presentation rules.

For each actionable item:
- Show: sender, channel/DM, message content, thread context
- Actions: Draft Reply, Create Task, Acknowledge, Skip, and `Option 4: Expand and research full context`

### 4. Forwarded Message Handling

Check for `attachments` field with `is_msg_unfurl` or `is_share` flags. These are forwarded messages. The forwarded content is in the attachment, not the main text. Always surface it.

### 5. Slack Draft Formatting

When drafting a Slack reply, use Slack mrkdwn (NOT standard Markdown):
- Bold: `*bold*` (not `**bold**`)
- Italic: `_italic_` (not `*italic*`)
- Links: `<https://url|text>` (not `[text](url)`)
- User mention: `<@USER_ID>`
- Channel mention: `<#CHANNEL_ID>`
- Headers: NOT supported (use `*bold*` on own line)
- Do not include direct Gmail links (`mail.google.com`) from any mailbox. Summarize email content and use team-accessible links only.
- Do not include Obsidian vault links (`[[...]]`) or local file paths. Keep context inline or use Google Docs/shared system links.

Show raw mrkdwn in code block so the owner sees the actual syntax.

### 5a. Self-review channel default

When the owner asks to send a message to themselves for review and does not specify a destination, default to the owner's channel (`<DISCORD_CHANNEL_ID>`) via `notify.py` (`x_System/Skills/utilities/api/discord-api/SKILL.md`). Always include the owner's Discord mention `<@OWNER_DISCORD_ID>`.

### 6. Delegation to EA

When delegating to the EA, post to `#ceo-assist` (`<CHANNEL_ID>`) with `<@EA_SLACK_ID>` using direct Slack API. Never DM the EA directly.


### 7. Log

Write processed items to the Slack section of the session log.

## Task Creation from Slack

1. Follow canonical template in task-management skill
2. Set `source: slack`, `source_id: [Slack message permalink]`
3. Set `created_from: triage-YYYY-MM-DD-am/pm`
4. Include Slack permalink in Resources section

[[Work]]
