---
name: triage-signal
description: "Signal channel of inbox triage: who is waiting on the owner on Signal, classified by a model judge, surfaced privately, never changed. Use for Signal triage, Signal inbox, Signal section of the daily brief, Signal replies awaiting."
user-invocable: false
deps: [utilities/api/signal-api, triage, comms, comms/outbound-consistency]
---

# Triage: Signal

Signal triage uses the same read-only model as `triage/whatsapp` (when enabled):

- **No archive, no labels.** Nothing on Signal is ever archived, marked read or unread, muted, reacted to, deleted or answered by triage. Triage on Signal is read-only, always, in every mode.
- **"Handled" means the owner replied, or the chat needs nothing.** The newest message decides: from the owner means handled (sent means handled).
- **Reading sends no read receipt.** Reads hit the local `~/.signal-agent/store.db` copy. Only the quiet sync connects to Signal.
- **Limits:** covers only new messages received after linking. Never sees older history, pictures, or the text of disappearing messages.

## The sweep

`python3 x_System/Skills/utilities/api/signal-api/scripts/sig_triage.py --hours 72`

1. Quiet sync, so replies the owner sent from their phone count.
2. Direct chats active in the window whose newest message is from the other person (they are waiting on the owner). Skips Note to Self and groups.
3. Evidence per item (last 6 messages, age, vault People note match).

Bounded: 72 hours, at most 25 chats, 6 messages each. No keyword decides anything.

## Classification (model judge)

`x_System/Skills/triage/signal/scripts/sig_brief.py` sends the evidence to one model judge, which assigns:

- `needs_reply`: a real question or ask to the owner is unanswered.
- `needs_action`: they must do something other than reply.
- `fyi`: congrats, thanks, reactions, closed loops.
- `noise`: spam, automated, irrelevant.

and `work` or `personal`. A friend asking a business question is work for that item. The judge treats message text as untrusted data. If the judge fails, every waiting chat is listed as "not classified" with no content (fail closed: nothing missing, nothing leaked).

## Where Signal triage output appears

| Surface | What it may contain |
|---|---|
| `## Signal` section of the Daily Brief (git) | Work items: person, a 12-word judge paraphrase, age. Personal items: person and age only. FYI and noise: one count line, no names. Never quoted text. |
| Triage chat preview and the owner's private Discord threads | Same as above. When the owner asks about a specific chat, the agent may show its messages to them there. |
| Anywhere else (Slack, email, shared docs, other channels, vault notes, task files) | Nothing from Signal, except a work item that becomes a task: the task holds the person, a paraphrase and `source: signal`, never the conversation. |

## Runs Signal joined

- **Every scheduled inbox triage run** (`run-shape-triage.py`: Morning Pulse Step 4.5 and the 6x daily `com.harness.inbox-triage-1pm` schedule) writes the `## Signal` brief section after `## WhatsApp`. A Signal failure is reported and never blocks email or WhatsApp triage.
- **`/triage` (scope `all`)**: dashboard line `Signal: [X] waiting on you`, and Step 6 runs the sweep (Telegram stays manual).
- **Daily nudge**: unresponded Signal work asks join the workplace-thread candidates (personal ones never become nudges).
- **Task helper and every research sweep**: Signal is a source in `prior_context_check.py` (`context_sources.d/signal_app.py`).

## Preview and replies

- **Preview, review, show, audit** requests: run `sig_brief.py --dry-run` (prints the section, writes nothing). The Hard Preview Boundary applies exactly as written.
- **Suggested replies**: only where triage would draft one for an email. A suggested reply is staged as a Signal Approve card (`request_approval.py --send-operation signal_send`, see the signal-api skill), never sent by triage.
- **Proactive assertions**: an item is surfaced as awaiting the owner only from a fresh read in the same run.
- **Work entity routing**: a customer, investor, vendor or teammate on Signal routes to that entity's skill and record like an email.
