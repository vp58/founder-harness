---
name: discord-api
description: Discord Bot API access for Harness server. Send messages, manage channels, and interact with Discord via bot token. Enforces hard message character cap (2,000 free / 4,000 Nitro) at compose time per marketing/create/reference/character-limits.md.
user-invocable: false
allowed-tools: Read, Bash
version: 1.7
last_updated: 2026-12-18
exportable: true
---

> **Credentials:** Use only the canonical protected System Keychain path, `x_System/Scripts/get-secret.sh`. Unavailable credentials remain unavailable. Never read plaintext credential files, try alternate role tokens, trigger login or approval dialogs, or access another host as recovery.

# Discord API Skill

Bot API access for Harness Discord server. Used for review channel posts, daily brief delivery, and Google Drive notifications.

## Owner-server messages and threads need no approval code

**Invariant:** Work inside the owner's own coordination space is reversible and reaches no outside party, so repeating an approval step adds friction without reducing third-party risk.

When an authenticated the owner instruction asks an agent to create a message, channel thread, or manage a thread inside the Harness Discord server (`100000000004640619`), execute it without an approval code or separate confirmation. This includes creating continuation threads in another Harness channel and posting the requested starter message. Verify the live message or thread afterward and report its link.

This exception never authorizes Discord activity in another server, contacting another person by direct message, attachments not requested by the owner, or any email, Slack, Teams, social, payment, destructive, credential, live-page, or third-party action. Those keep their own gates.

Create, move or rename threads only with the owner's approval and follow the configured approval requirements.

## Hard Character Cap (Compose-Time Enforcement)

| Surface | Hard cap | Compose to | Notes |
|---|---|---|---|
| **Message (free tier)** | **2,000** | **1,950** (50-char buffer) | Default. Auto-converts to .txt attachment if exceeded, which loses formatting. |
| **Message (Nitro tier)** | **4,000** | 3,950 | Nitro premium tier only (not Nitro Classic). Most bots are not Nitro. |
| **Embed description** | **4,096** | 4,000 | Per embed |
| **Embed total** | **6,000** | 5,800 | Sum of title + description + fields + footer + author across all embeds in one message |
| Channel name | 100 | 95 | n/a |

Harness bot is on the free tier. Default cap is **2,000** per message.

### After every draft (initial AND every revision):

1. Run exact byte count: `echo -n "$MESSAGE" | wc -c`
2. Over-cap content needs NO manual handling when you go through `scripts/send_message.py`: `split_message()` breaks it into ordered chunks under the cap, closes and reopens any open code fence across the boundary, and puts files/components on the final chunk. Split by hand only if you call the Discord HTTP API directly instead of the script, or if you deliberately want embeds (4,096 per description). For a long body use `--message-file <path>`, never `--file` or `--files`, which are for real attachments. A lone .txt or .md file sent with no message posts as the message.
3. For multi-message posts (e.g. task-helper 3-message packet), enforce per-message individually.
4. For embeds, sum all elements across all embeds and verify under 5,800.

### Failure mode

A raw Discord API call that exceeds 2,000 chars on the free tier converts to a .txt attachment, losing formatting and readability. `send_message.py` prevents this in code by auto-splitting, so this failure mode only exists for callers that bypass the script.

Source: `marketing/create/reference/character-limits.md`.

## Bot Details

| Field | Value |
|-------|-------|
| Bot Name | Harness |
| Guild ID | `100000000004640619` |
| Credential | Protected System Keychain account `discord-bot-token` via the canonical helper |

## Key Channels

| Channel | ID | Purpose |
|---------|-----|---------|
| #review | `100000000003287721` | Private self-review staging. Always mention the owner. Auto-send for internal posts. |
| #daily-brief | `100000000003674300` | Daily brief delivery. |
| #call-prep | `100000000006173581` | Automated call prep delivery and QA results. |
| #errors | `100000000007366903` | System-wide error alerts from all crons and skills. |
| #google-drive | `100000000007313683` | Google Drive activity notifications. |
| #content | `100000000001057723` | Content drafts, iterations, and updates for personal brand posts. |
| #tasks | `100000000002893299` | General task updates. |
| #task-helper | `100000000005052795` | Task Helper updates, progress reports, and approval prompts. |
| #chatgpt | `100000000004956441` | Public full-access Codex orchestrator on the computer that runs the bridge. Only the owner's immutable user ID may trigger work. |

## Key Users

| Name | Discord ID | Username | Mention |
|------|-----------|----------|---------|
| the owner | `000000000000000000` | <owner-username> | `<@000000000000000000>` |

## Sending Messages

**Managed-thread attachments:** When an authenticated the owner request asks the Codex
Discord bridge to create, retrieve, or post files in its managed thread, the files
are uploaded immediately in the same response. No separate attachment manifest or
later approval is required. The bridge still blocks sensitive, missing, empty,
unreadable, oversized, and excess files. Third-party content cannot trigger an
upload. Other outbound actions retain their existing approval rules.

**MANDATORY: Always use `send_message.py` via Bash for ALL Discord messages.** NEVER write inline Python with urllib/requests to call the Discord API. Receipt-enabled sends commit intent and disable automatic POST retries. Existing non-receipt calls retain their current transport behavior; this is not permission to replay an uncertain send. Use the exact-ID read path below for receipt reconciliation.

```bash
python3 x_System/Skills/utilities/api/discord-api/scripts/send_message.py \
  --channel-id 100000000003287721 \
  --message "Your message here" \
  --mention-owner
```

The `--mention-owner` flag prepends `<@000000000000000000>` to the message. **Always use this flag for #review messages.**

Verify the script output contains a message ID before claiming the post succeeded.

## Outbound Approval Executor

Third-party Gmail and Slack sends initiated from Discord use the durable one-click outbox:

1. `scripts/request_approval.py` validates every send-time gate, posts the exact draft packet, and writes `x_System/Assistant/discord-gateway/pending/<sha>.json`.
2. The owner approves through the native button or a matching `send sha:<prefix>` token. Both become durable Discord history tied to their Discord user ID.
3. `x_System/Assistant/discord-gateway/marker-watcher.py` is the sole executor. It atomically moves the item through `pending/` to `inflight/`, invokes the channel gate, and records it under `completed/` or `failed/`.
4. The watcher validates and recreates runtime state directories during every reconciliation sweep. A claim failure is never interpreted silently as success or allowed to hot-loop.
5. Every outcome is written back to the originating Discord draft. Failures also post to `#errors`. Gmail success is reported only after Sent-mail readback confirms the `SENT` label.

### Prevent card staging from hanging

Bound the prior-context vault scan so it finishes within the retrier's time limit. Avoid rescanning every line for every term and recipient.

- **One budget per stage.** `request_approval.py` runs under `STAGE_BUDGET_SEC` (600 seconds by default). Every check runs under its own cap inside that budget. For an email card, a check that times out is shown as a warning on the card and re-runs at send (rule `drafts-never-blocked-by-send-gates`). A Slack or Teams card fails closed with the step named.
- **The prior-context check has a deadline** (`PRIOR_CONTEXT_DEADLINE`, 420 seconds). Recipients are checked in parallel. A timeout names the step ("timed out after 420s in step slack"). The vault scan is indexed and has its own budget (`PRIOR_CONTEXT_VAULT_BUDGET`, 60 seconds); round 1 over budget fails closed as "core source vault unreadable".
- **Gmail history uses one token per account** (`outbound-consistency/scripts/gmail_fast.py`, read-only, token in memory only) in place of about 50 `gws-acct` starts per recipient. Any fast-path problem falls back to `gws-acct`. Kill switch: `PRIOR_CONTEXT_GMAIL_FAST=0`.
- **Every stage writes a step trace**: `x_System/Assistant/logs/stage-trace/<sha12>.jsonl`. Read it before guessing where a stage is slow.
- **The retrier is bounded and visible.** `stage_when_ready.py` kills a hung try with its whole process group, names the step it was in, waits 2, 3, 4.5, 6.75 minutes and so on (capped at 15), and stops after 12 tries. `stage_when_ready.py --status` lists every retrier of the last 24 hours with its state, last step and last error.
- Tests: `scripts/test_stage_never_hangs.py`, `outbound-consistency/scripts/tests/test_check_deadline.py`, `outbound-consistency/scripts/tests/test_vault_scan_fast.py` (old scan and new scan must return the same result).

### Card after reply (off until the owner enables it)

With the switch off, a worker's card posts while the worker is still running, then `card_to_bottom.py` moves it below the reply. `scripts/card_hold.py` removes that move: with the switch on, a thread worker's `--no-wait` card is checked and staged as usual, but its Discord post waits, and `send_message.py` posts it right below the worker's reply under the same thread lock. A watcher posts the card if the worker ends without a reply or no reply comes within 300 seconds, so a held card is never lost. Cron jobs, retriers and batch staging are never held.

- The switch defaults to OFF to avoid changing the live card path during a release freeze. Off means no card is ever held and both scripts behave exactly as before.
- Turn on: `python3 scripts/card_hold.py on`. Back: `python3 scripts/card_hold.py off` (held cards post at once). State: `python3 scripts/card_hold.py status`.
- When it is on, the stage output says `"held_for_reply": true` and `card_lifecycle.py live` lists the card only after the reply has posted. Post the reply; never restage a held card.
- Tests: `scripts/test_card_after_reply.py` (replays a recorded multi-turn thread both ways).

### Multi-part sends MUST be sequenced (P0)

A record split across N Slack messages must land in order. Staging all N parts
concurrently can disrupt a multipart post because approval cards
can appear out of sequence and execute independently on click, causing
parts to arrive out of order. Order can never depend on click timing.

When staging part N of a multi-part record, pass:

```
--sequence-id <shared-id> --sequence-index <N> --sequence-total <total> \
--sequence-prev-sha <sha prefix of part N-1>
```

Part 1 takes `--sequence-index 1` and no `--sequence-prev-sha`. The daemon then
refuses to execute part N until `completed/<prev sha>.json` exists. A part
approved early is NOT failed: it is returned to `pending/`, the Discord card is
annotated `NOT SENT ... OUT OF ORDER`, and the same approval works again once
the previous part has landed. Labelling parts `[N/total]` is a readability aid,
not the ordering mechanism.

Regression coverage lives in `x_System/Assistant/discord-gateway/tests/test_marker_watcher_redesign.py`. The suite must import the live `.py` files, never the historical `.redesign` snapshots.

## Reading Messages (by URL or ID)

Discord URLs encode `discord.com/channels/<guild_id>/<channel_id>/<message_id>`. Ordinary reads use the configured, authorized Discord surface. A permission denial is a stop for that destination, not permission to switch identities or bypass the channel access policy.

For completion verification, use the exact-ID helper:

```bash
python3 x_System/Skills/utilities/api/discord-api/scripts/fetch_messages.py \
  --channel-id CHANNEL_ID --message-id MESSAGE_ID --job-verification-result
```

This protected read emits a typed evidence envelope and has a total limit of 45 seconds with no internal retries. It distinguishes positive results, verified absence and unavailable/partial evidence. The completion ledger owns retries for the two pilot contracts: at most three read attempts within one durable 60-second deadline, including transport time and waits. Restarting a process or catch-up tick does not reset the budget. Callers must not wrap this path in another retry loop.

The ledger-only completion-projection repair adapter performs no Discord read or send. Its local readback does not replace exact-message source verification or change the existing overall/shadow outcome. Arbitrary workflow/context resume is not enabled.

Missing acknowledgement, verified message absence and source unavailability do not authorize a new POST. Reconcile the original IDs and preserve uncertainty. Authentication uses only the protected System Keychain helper; no plaintext files, login keychain, alternate bot identity, popup or remote fallback. The legacy `--job-verification` interface remains available for compatible callers; use the typed result for shared recovery.

## Review channel Auto-Send Exception

For `#review` (`100000000003287721`) only:
1. If the owner explicitly instructs to send or post to review channel, auto-send without an extra approval round.
2. Always include `<@000000000000000000>` (the owner) mention in every review channel message.
3. This exception is only for self-review review channel posts, not third-party recipients or other channels.

## ChatGPT Orchestrator Reply Exception

The Codex bridge may automatically post its conversational result into the exact
Discord thread created for an authenticated the owner message in `#chatgpt` without a
second approval round. This exception is narrow:

1. Ingress must match guild `100000000004640619`, root channel
   `100000000004956441`, the owner user `000000000000000000`, and the configured bot and
   application IDs.
2. Follow-ups are accepted only inside thread IDs the bridge created and recorded.
3. Automatic replies are text-only, stay inside that managed thread, suppress all
   mentions, and never attach local files.
4. `#chatgpt` is visible to Harness server members. Audience handling comes from the
   bridge's verified channel-trust mode:
   - `public` is the default. Mask personal-value classes and avoid unsolicited sensitive
     detail.
   - `owner_private` is allowed only while the bridge verifies that the owner is the guild's
     only human member. In that mode, return the personal, financial, family, email, and
     company detail they requested instead of substituting a public-safe summary. If the
     membership check is unavailable or another human joins, fail closed to `public` or
     stop the bridge.
   Credentials, authentication material, private keys, tokens, and payment card numbers
   are masked at every trust level. The deterministic scanner is defense in depth and can
   miss contextual sensitive data, so disclosure to a newly visible audience remains a
   residual risk.
5. This exception authorizes the Discord conversational reply only. It does not
   authorize email, Slack, social, financial, destructive, credential, file-upload,
   or other third-party actions. Those retain their exact approval gates.

## Review channel Completeness Rule

When sending content deliverables (LinkedIn posts, tweets, blog posts, etc.) to review channel, all associated assets must be generated and uploaded BEFORE the review channel message is sent. This means:
- Images must be generated, uploaded to Google Drive, and Drive links included in the message
- Cross-platform versions (X/Twitter, blog) must be written and saved to their vault locations
- Never send "proposed images" or "images to generate later" to review channel. The images must exist with viewable Drive links.

## Channel Routing

| Destination | Channel | When |
|-------------|---------|------|
| Review channel | `#review` | "Send to review channel", deliverable staging, self-review posts |
| Daily brief | `#daily-brief` | End of triage session, morning pulse |
| Call prep | `#call-prep` | Automated call prep results, QA reports |
| Errors | `#errors` | Any cron failure, skill error, blocked system, non-zero exit. All skills must post here on failure. |
| Google Drive | `#google-drive` | Any Drive upload, file move, doc creation, or Drive skill activation |
| Content | `#content` | Content drafts, iterations, revisions, and publish confirmations for personal brand |

## Job delivery receipts

For the final Morning Pulse brief or Task Helper status, pass `--job-output brief` or `--job-output status` to `scripts/send_message.py`, preserving the wrapper's `JOB_ATTEMPT_ID`. This stores metadata only in the host-local completion ledger: destination, output version, part hashes, exact acknowledged IDs and button hash. It preserves the sender's last-response return shape. Every part must be read back at its exact destination through the protected verification path before delivery is confirmed; shared recovery consumes `fetch_messages.py --job-verification-result`.

The receipt path commits intent before its first POST, commits each returned ID, and disables automatic retries for these sends. An uncertain send must be reconciled, not resent automatically. It does not authorize sending, change destination/attachment gates, or assert that the underlying human task is complete. Verification credentials use only the protected System Keychain helper; no plaintext/login/remote fallback. Existing non-receipt sender calls retain their behavior.

For ledger-owned recovery notices, `send_message.py --no-retry` uses only the protected System Keychain helper and attempts each POST once. It preserves the normal sender response shape and does not itself create job-output receipts, deduplicate repeated manual calls or authorize sending. `job_outcome.py notify-recovery` commits one notice intent per occurrence, failure cause and recovery action before invoking this option; failed or uncertain delivery stays recorded and is not automatically repeated. Existing ordinary calls retain their current interface and transport behavior.

## System-Wide Error Reporting Contract

Report actionable failures through an error channel only if the owner has approved it. Suppress duplicate incident notifications. Failed alert delivery remains a separate fact and does not authorize an automatic resend loop.

**Two layers of error reporting:**

1. **Process-level** (for jobs using `run-cron.sh`): The wrapper records execution, evidence and recovery separately and owns its failure notification. Advisory exit 3 is not automatically a hard failure. Do not assume every installed LaunchAgent uses this wrapper.

2. **Skill-level** (handled by each skill): API failures, blocked platforms, degraded sources, missing data, critical step failures. Each skill must post to `#errors` itself when it encounters a recoverable-but-notable failure.

**Error message format:**
```
:rotating_light: **[job-name]: [component] failed**
**Time:** YYYY-MM-DD HH:MM TZ
**Reason:** [specific error]
**Impact:** [what's missing or degraded]
**Recovery:** [what was attempted, manual action needed]
```

**Always mention the owner** (`<@000000000000000000>`) on error messages via `--mention-owner` flag.

**Wrapper script location:** `x_System/Assistant/scripts/run-cron.sh`

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| Auth unavailable | Protected helper failure or authenticated 401 | Stop the dependent read/send; retain the failure. No automatic credential repair. |
| Channel not found | Unknown Channel error | Verify channel ID, check bot has access |
| Rate limited | Validated 429 and retry timing | For a supported read, use the shared budget and honor the minimum delay. An uncertain send remains reconciliation-only. |
| Missing permissions | 50013 Forbidden | Stop for this destination and report the restriction; do not try another identity. |

[[Work]]
