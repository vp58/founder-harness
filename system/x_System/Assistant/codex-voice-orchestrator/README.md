# Codex Voice Orchestrator

Two orchestrators, one brain. The Discord cx-chat listener and this Codex voice
front door both feed the SAME shared SQLite queue and Claude worker pool. This
side only captures a confirmed spoken intent and delegates; it never sends and
never does gated work itself (see the delegation policy in `AGENTS.md` Section 1).

## Routing

`inject.py` routes each voice intent by this precedence:
1. `--top-level` -> a genuine top-level `#chat` row (rare).
2. `--thread-id <id>` -> reply into that specific owned thread.
3. **standing "Codex Voice" thread** (`standing_thread.json`, once registered) -> reply into it. This is the normal path: the row lands on a real Discord lane the live cx-chat listener owns and drains, so voice work surfaces in Discord and reaches the hook-enforced Claude worker path.
4. **local lane fallback** (`codex-voice-local`) -> only when no standing thread is registered, so an intent is never silently dropped. This lane is Discord-independent and is drained by `drain_voice.py`; its results are local-only (see below).

## Notification + listener-wake (the pileup fix)

The cx-chat listener is Discord-event-driven, so a voice row injected straight
into the queue does not wake it. Without a separate notification, queued work
can stall. `notify.py` (run on the Claude worker with verified hooks) posts
ONE concise nudge into the standing thread for every waiting Discord-routed voice
row. That single post BOTH surfaces the item to the owner AND wakes the listener to
drain. It is idempotent (`voice_notifications` table) and supports `--dry-run`.

```bash
python3 notify.py --dry-run   # build + print the nudge and target, no send
python3 notify.py             # post the nudge (needs the standing thread registered)
```

Do NOT rely on an unrelated Discord message happening to wake the listener.

## Local fallback lane (Discord-independent)

When no standing thread is registered, intents fall to the local lane. It stores
accepted turns in the shared queue, keeps execution metadata and commitments in
additive tables in that same database, and keeps a durable transcript in the
vault. Its workers are local-only and never post to Discord, so this is a
never-lose-work backstop, not the primary surface.

## Restart and recovery

The Desktop recovery entry point is [BOOT.md](BOOT.md). On restart, say or type
`check BOOT.md`. It runs `monitor` and `status`, reads `voice-status.md`, the
session transcript, open commitments, and job state, then resumes only safe local
work.

## Policy

`inject.py` mechanically classifies a clear request for research, checks, status,
or local draft/preparation as `auto_safe`. Any ambiguity, external send, spending,
contract/legal action, destructive or irreversible change, credential/sensitive
data action, permission/access change, or other high-impact request is
`approval_required`.

`auto_safe` work may run unattended only with a local-only worker prompt. It may
read, research, check, prepare local drafts, and record commitments. It cannot
send, post, create external records, or access sensitive credentials. The
watchdog never starts workers. `approval_required` work remains visible in the
local status and requires explicit user approval before any consequential action.
No approval is transported through Discord.

## Operator commands

```bash
# Durable local capture and commitment creation
python3 inject.py --intent "research the current launch status"

# Append local handoffs to the local vault transcript and create checkpoints.
python3 drain_voice.py dispatch

# Recover stale work and write the next-session handoff artifact.
python3 drain_voice.py monitor
python3 drain_voice.py status
python3 drain_voice.py commitments

# Only auto-safe work, local-only and never sending/posting.
python3 drain_voice.py auto --dry-run
python3 drain_voice.py auto
```

`voice_session.json`, `voice-status.md`, spool files, worker logs, and the local
transcript provide recovery after a voice-session interruption. A completed
worker does not close a commitment; it remains visible until source-verified
completion or explicit local closure.

## Deployment

`com.harness.codex-voice-drain` (runs `dispatch` every 90s) and
`com.harness.codex-voice-watchdog` (runs `monitor` every 60s) can be loaded
in launchd. Check with `launchctl list | grep codex`. Neither sends, posts, or
starts a worker. Both operate only on the local lane, so they
are effectively no-ops until intents land there. Keep automatic worker execution
separate. For reliable listener wake-up, consider a short `notify.py` timer on the
computer that listens, subject to the owner's approval.

## Manual step to finish the wiring

A subagent has no Discord plugin and cannot create a thread. Create a `#chat`
thread named "Codex Voice", copy its id, then:

```bash
python3 register_standing_thread.py --thread-id <THREAD_ID>
python3 register_standing_thread.py --show   # confirm
```
