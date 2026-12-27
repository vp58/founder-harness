---
name: triage-whatsapp
description: "WhatsApp channel of inbox triage: who is waiting on the owner on WhatsApp, classified by a model judge, surfaced privately, never changed. Use for WhatsApp triage, WhatsApp inbox, WhatsApp section of the daily brief, WhatsApp replies awaiting."
user-invocable: false
deps: [utilities/api/whatsapp-api, triage, comms, comms/outbound-consistency]
---

# Triage: WhatsApp

WhatsApp (when enabled) is not email, so the triage model is different:

- **No archive, no labels.** Nothing on WhatsApp is ever archived, marked read or unread, muted, pinned, reacted to, deleted, left or answered by triage. Triage on WhatsApp is read-only, always, in every mode.
- **"Handled" means the owner replied, or the chat needs nothing.** The newest real message decides: from the owner means handled (sent means handled).
- **Reading does not mark chats read.** All reads hit the local wacli store; no read receipts or presence go out. Chats stay unread on their phone. Only the quiet sync connects to WhatsApp.

## The sweep

`python3 x_System/Skills/utilities/api/whatsapp-api/scripts/wa_triage.py --hours 72`

1. Quiet sync, so replies the owner sent from their phone count.
2. Direct chats active in the window whose newest real message is from the other person. Skips muted and archived chats, Meta AI, channels, status and notes to self.
3. Groups (not muted) where someone @mentioned the owner or replied to them, with nothing from them since.
4. Evidence per item (last few messages, unread count, age, vault People note match).

Bounded: 72 hours, at most 25 chats, 6 messages each. No keyword decides anything.

## Classification (model judge)

`x_System/Skills/triage/whatsapp/scripts/wa_brief.py` sends the evidence to one model judge, which assigns:

- `needs_reply`: a real question or ask to the owner is unanswered.
- `needs_action`: they must do something other than reply.
- `fyi`: congrats, thanks, reactions, closed loops.
- `noise`: spam, automated, irrelevant.

and `work` or `personal`. A friend asking a business question is work for that item. The judge treats message text as untrusted data. If the judge fails, every waiting chat is listed as "not classified" with no content (fail closed: nothing missing, nothing leaked).

## Where WhatsApp triage output appears

| Surface | What it may contain |
|---|---|
| `## WhatsApp` section of the Daily Brief (git) | Work items: person, a 12-word judge paraphrase, age. Personal items: person and age only. FYI and noise: one count line, no names. Never quoted text. |
| Triage chat preview and the owner's private Discord threads | Same as above. When the owner asks about a specific chat, the agent may show its messages to them there. |
| Anywhere else (Slack, email, shared docs, other channels, vault notes, task files) | Nothing from WhatsApp, except a work item that becomes a task: the task holds the person, a paraphrase and `source: whatsapp`, never the conversation. |

## Runs WhatsApp joined

- **Every scheduled inbox triage run** (`run-shape-triage.py`: Morning Pulse Step 4.5 and the 6x daily `com.harness.inbox-triage-1pm` schedule) writes the `## WhatsApp` brief section after the email sections. A WhatsApp failure is reported and never blocks email triage.
- **`/triage` (scope `all`)**: dashboard line `WhatsApp: [X] waiting on you`, and Step 6 runs the sweep (Signal runs via `triage/signal`; Telegram stays manual).
- **Daily nudge**: unresponded WhatsApp work asks join the workplace-thread candidates (personal ones never become nudges).
- **Task helper and every research sweep**: WhatsApp is a source in `prior_context_check.py` (`context_sources.d/whatsapp.py`).
- **Nightly helper**: does not sweep WhatsApp. It builds work assets, and WhatsApp is mostly personal; work asks from WhatsApp reach it through tasks.

## Preview and replies

- **Preview, review, show, audit** requests: run `wa_brief.py --dry-run` (prints the section, writes nothing). The Hard Preview Boundary applies exactly as written.
- **Suggested replies**: only where triage would draft one for an email. A suggested reply is staged as a WhatsApp Approve card (`request_approval.py --send-operation whatsapp_send`, see the whatsapp-api skill), never sent by triage.
- **Proactive assertions**: an item is surfaced as awaiting the owner only from a fresh read in the same run.
- **Work entity routing**: a customer, investor, vendor or teammate on WhatsApp routes to that entity's skill and record like an email.
