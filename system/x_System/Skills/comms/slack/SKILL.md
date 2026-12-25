---
name: comms/slack
description: Unified Slack channel policy covering drafting style, opener pattern, approval, send/update wrappers, link hygiene, and one-message transaction behavior. Enforces practical message length cap (4,000 chars recommended, 40,000 hard) at compose time per marketing/create/reference/character-limits.md.
user-invocable: false
allowed-tools: Read
version: 1.5
last_updated: 2026-12-22
exportable: true
---

# Slack Channel Rules

Use this skill for all outbound Slack drafts, posts, thread replies, and edits.

## Gratitude and Respect

If the person has given us anything, the message opens by acknowledging it, before any link, any ask, and any product talk. This is the DEFAULT for every reply.

"Given us anything" covers: did us a favour, did work for us, replied at all, offered time, a call, an intro, a listing or access to their people, agreed to look at something we asked them to look at, gave feedback, or told us a straight no.

The acknowledgement must be SPECIFIC to what they did, in their peer voice, never a template phrase repeated across a batch. A reply that hands over the deliverable before recognising the person FAILS. Canonical rule and examples: `x_System/Skills/comms/email/SKILL.md`, "Gratitude and Respect".

Asks follow the same rule: any message asking a teammate to do something, or asking anyone for a favour or help on a project useful to us, must be nice, respectful, thankful, grateful, appreciative, and excited. Canonical: `x_System/Skills/comms/email/SKILL.md`, "Asks carry warmth and excitement too".


## Never Draft Purchase Intent (P0 hard rule)

Never draft, propose, or dispatch anything that expresses intent to purchase, requests pricing or a quote, asks for a proposal, SOW or contract, selects or shortlists a package, tier or plan, asks about scope of work, deliverables or what a first month or phase would cover, asks a vendor to break out or re-cut a number, or otherwise advances a commercial engagement. The only authorisation is the owner explicitly and specifically instructing that message, for that vendor.

Interest they showed on a call, in a meeting, or in a transcript is NOT authorisation. Neither is a vendor following up, an existing thread, a prior meeting they took, or an agent's inference.

Default when a vendor shares pricing, packages, a proposal or an SOW: no reply, or a neutral acknowledgement that commits to nothing and asks for nothing. Do not name a preferred package, ask what is included, or request a breakdown. Surface it to the owner and ask what they want. When in doubt, ask them first.

This binds DRAFTS as much as live dispatches, and it holds on every channel. It sits alongside the zero-spend payment gate: that rule stops us paying, this one stops us moving them toward paying. Detail: `Atlas/Reference/Purchase Intent Gate.md`.

## Hard Character Cap (Compose-Time Enforcement)

| Surface | Hard cap | Compose to | Notes |
|---|---|---|---|
| **Channel message** | **40,000** | **4,000** (recommended client cap) | Slack truncates above 40,000. Any message over ~4,000 should be split into a thread or moved to a doc. |
| **DM** | 8,000 | 4,000 | Same recommended ceiling |
| **Block Kit section text** | **3,000** | 2,950 | Per Block Kit section. Hard-truncates. |

The 4,000-char recommended cap is a readability and signal-quality rule, not an API rule. Slack accepts up to 40,000, but any message over 4,000 is almost always wrong-shaped: it should be a doc, an email, or a thread with a TL;DR.

### After every draft (initial AND every revision):

1. Run exact byte count: `echo -n "$MESSAGE" | wc -c`
2. If count > 4,000: ask whether this should be a doc, an email, or a thread with TL;DR. Do not present a wall-of-text Slack message as a draft.
3. If count > 40,000: HARD STOP. Slack will truncate. Split or move to a different surface.
4. For Block Kit messages: each section element <= 2,950 chars.

### Failure mode

A Slack message that exceeds 4,000 chars almost always loses readers. Even the asynchronous reader will skim the first paragraph and miss the ask. Split, summarize, or move to a different channel format.

Source: `marketing/create/reference/character-limits.md`.

Before drafting YourCompany work messages, read the applicable workplace communication policy. Normal work belongs in shared channels, not DMs. DMs are reserved for personal, logistics, confidential/private, sickness, or sensitive information. For work tasks, decisions, status updates, requests, follow-ups, and operational handoffs, choose the most relevant public/shared channel and include enough context and links for the message to stand alone. YourCompany's operating norm is to overcommunicate twice: if a work-channel message may be missed, use a gentle reminder or link back to the original public-channel message.

Load with:
- `x_System/Skills/comms/SKILL.md` (shared policy)
- `x_System/Skills/comms/outbound-consistency/SKILL.md` (mandatory contradiction gate)
- `x_System/Skills/utilities/api/slack-api/SKILL.md` (API mechanics)

## Videos Always Upload the Raw File

When a Slack post shares a video, upload the raw video file so it plays inline in Slack. A Drive link may sit alongside, never instead. Stage with `request_approval.py --send-operation slack_post --slack-file <video>`; mechanics in `x_System/Skills/utilities/api/slack-api/SKILL.md`.

**Draft Version History #rule #drafts #comms #p0:** When the owner asks to update or adjust a draft Slack message, email, or any other communication, always post the full new version in the chat as a new message. Keep every earlier version visible so they can see every iteration; never replace, edit over, or hide older versions.

## MCP Send Ban #rule #slack #p0

**NEVER use MCP Slack tools for sending** (`slack_send_message`, `slack_send_message_draft`, `slack_schedule_message`). Stage every send as an Approve card with `request_approval.py`. After approval, the daemon posts through the direct Slack API.

## Core Slack Format

1. Personal opener.
2. Quick context line.
3. Clear action request.
4. Practical details (owners, dates, links, numbers).
5. Explicit reply expectation.

## Tone Rules

- Before greeting anyone in a shared channel, compare their `team_id` from `users.info` with ours, and address only the other side. State no deal or relationship fact without a verified source. If their last question is unanswered, deal with it before posting anything promotional.

- Friendly and direct.
- Specific, no vague asks.
- No blame language.
- No filler intros.
- Keep momentum language: "today", "next step", "please confirm by [time/date]".

## Opener Pattern

Start with a personal, direct opener before instructions.

Intent to preserve:
- greet by name
- briefly frame the topic
- politely ask for help moving it forward

Do not reuse one exact sentence every time. Rephrase naturally based on person and context.

Examples:

`Hey Captain Moonbeam, can you move the fictional museum's robot parade checklist forward today?`

`Hey PersonA, quick update on the outreach thread, would you help move this to the next step?`

`Hey PersonB, quick follow-up on the customer item, can you take this forward and confirm when done?`

## Draft and Approval Gate

1. Never send without explicit approval.
2. Show the draft only as its staged Approve card, in raw Slack mrkdwn.
3. After any edit request, void the old card and stage the updated draft as a new one.

### Review channel Auto-Send Exception

**Review channel has moved to Discord.** The review channel is now `#review` on the Harness Discord server. Do NOT use Slack for review channel posts.

For Discord `#review` only:
1. If the owner explicitly instructs to send or post to review channel, auto-send without an extra "reply send it" round.
2. Always include `<@000000000000000000>` (@owner) mention in every review channel message.
3. Use the Discord API skill (`x_System/Skills/utilities/api/discord-api/SKILL.md`) to send.
4. This exception is only for self-review review channel posts, not third-party recipients or other channels.

## Channel Sending Rules

1. New message: stage it with `request_approval.py --no-wait --send-operation slack_post`.
2. Correction to the same `message_ts`: stage it with `--send-operation slack_update`.
   Agents never run `post_with_gate.py` or `update_with_gate.py`; the daemon does, after the tap. Allowlisted automated reports keep their own script (`post_to_auto_approved_channel.py`).
3. Never use raw `chat.postMessage` or `chat.update` directly.
4. One-message transaction rule: default is one root post unless the owner explicitly asks for multiple posts.
5. Re-read-before-edit rule: compare live text to approved baseline before `chat.update`.
7. **Announcements to many channels or groups: read each one's history first.** Before writing a note that goes to several shared channels, Slack Connect channels or groups (launches, updates, share asks), read each destination's FULL history for the subject (every earlier mention by the owner, a teammate or a bot, with replies and reactions), not the last 15 messages, then sort each into: never told (one line of context, the news, the link), told before (an update that picks up from there, no re-introduction, no repeat of links already sent), or already using it (thanks, the news, a share ask). One text per state, never one text per audience type. Greet each destination by team or person name, so every member of a batch has its own text: identical texts share one approval sha and collapse into one send, and `request_batch_approval.py` refuses repeated members. This is the channel case of `ground-channel-posts-in-channel-history` and `prior-context-sweep-before-any-draft`; `prior_context_check.py` still runs on every card.
6. If you have an executive assistant, use the designated task channel for assignments and the designated discussion channel for status updates and follow-up threads.

### Discord-Mode Approval

The approval is the owner's tap on the exact draft, so the tap is what sends it:

1. Stage the draft as an Approve card in the same turn, never as plain text (`send_message.py` refuses a draft body with no live card):

   ```bash
   python3 x_System/Skills/utilities/api/discord-api/scripts/request_approval.py --no-wait \
     --send-operation slack_post --slack-channel <C...> [--slack-thread-ts <ts>] \
     --channel-id <discord_thread_id> --action "Slack post" --target "#channel" --draft-file <file>
   ```

2. Stop there. Their tap makes the daemon run the gate, post once, read Slack back and report the link or the exact error in the thread.
3. If the draft changes, void the card and stage the new text. Never run the send scripts, wait for a typed token, or print one for them to copy.

The Slack gate still enforces channel, thread timestamp, message timestamp for edits, current-text hash for updates, text hash, duplicate suppression, link hygiene, and outbound consistency. A tap covers only the exact text on that card.

## Link and Resource Hygiene

1. Verify links, names, dates, and attachment references before send.
2. Link resources inline where first mentioned, not in a footer list.
3. For YourCompany team-facing messages, prefer HubSpot links over Attio links.
4. Never share direct Gmail mailbox links (`mail.google.com`).
5. Always Link Sources #rule #sources #p0: every source referenced in a summary, note, or chat post to the owner carries a clickable link (Slack permalink, Gmail thread URL with the right authuser, Doc/Sheet/GitHub/web URL). If a link cannot be obtained, say so explicitly. This covers what agents report to the owner; item 4 still governs messages sent to other people. How to link: write the message first with the best natural wording, ignoring links. Then hyperlink the best existing words in the finished message. Never restructure or adjust the message to squish links in (no added "(link)", "(source)", "(your post)" stubs). Applies to Slack messages, emails, chat posts, vault notes, and any referenced content.
5. Never share Obsidian vault links or local file paths.
6. Check whether the EA has access to the source material. If an EA delegation depends on a vault note, draft, brief, or research packet, convert the necessary material into a Google Doc or other shareable system and share it with the EA only with the owner's approval before posting the Slack task.
7. Never share the owner's personal Google Drive folders or sensitive personal files with an assistant's work email. For personal, family, medical, tax, banking, insurance, property, travel, or other sensitive personal information, use only a personal sharing destination approved by the owner. This is especially strict for tax and finance documents.
8. Any EA-facing Google Doc/Sheet/Slide linked in Slack must live in the correct Drive folder for the task or project. Do not link loose "My Drive" files. For personal/sensitive tasks, the file must live in the owner's relevant personal Drive folder and use the approved personal sharing path.
7. If no shareable link exists, summarize all required context in Slack text and assign owner/action.

## Draft Content Rules

1. Start with a personal opener using the opener pattern in this skill.
2. Use precise asks, owners, and due dates.
3. Keep context actionable and self-contained.
4. Never include email-style subject lines in Slack messages.
5. When including an email script/template for someone to forward or adapt, keep it in plain text. Do not wrap it in italic (`_`) or other formatting that makes it harder to copy-paste.
6. When a relevant thread already exists, reply in-thread. Do not DM or start a new root post unless there is no existing thread.

## Pre-send Operation Declaration

Before running Slack tools, explicitly state whether this is:
- posting a new message, or
- updating an existing message (include `message_ts`)

[[Work]]
