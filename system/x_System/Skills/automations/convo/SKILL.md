---
name: convo
description: Manage persistent threaded conversations spawned from the owner's channel. List, show, archive, reopen, search, garbage-collect. Wraps x_System/Assistant/conversations/scripts/cli.py.
user-invocable: true
allowed-tools: Bash, Read
version: 1.1
last_updated: 2026-12-22
exportable: false
---

# Skill: convo

Manage persistent threaded conversations under `x_System/Assistant/conversations/`. Each conversation maps 1:1 to a Discord thread in `#chat` and a Claude Code `--session-id`.

This skill is the human-facing CLI. The cx-chat router uses the same underlying `cli.py` for spawn/resume/archive operations triggered by report messages.

## When to use

- "list conversations", "show open chats", "what's in chat"
- "archive that conversation", "close <id>"
- "reopen <id>", "bring back <id>"
- "search conversations for X", "find chats about Y"
- "show conversation <id>"
- "clean up old conversations" (gc)

## Operations

All commands go through `cli.py` (Python, no deps). Filenames use the conversation's `session_id` (UUID). You can pass the first 8 characters of an id for any command, and `cli.py` resolves the full UUID if the prefix is unique.

```bash
CONV=__HARNESS_HOME__/x_System/Assistant/conversations/scripts/cli.py

# List
python3 $CONV list                           # active + archived
python3 $CONV list --status active           # filter
python3 $CONV list --tag work                # tag filter
python3 $CONV list --json                    # machine-readable

# Show full conversation (frontmatter + body)
python3 $CONV show <id>

# New (normally cx-chat does this, not the user)
python3 $CONV new --title "..." --thread-id <discord_thread_id> --tags a,b

# Append a transcript turn (used by cx-chat dispatch logic)
python3 $CONV append-turn <id> --speaker user|claude|system --text "..."

# Status transitions
python3 $CONV archive <id> [--reason "..."]
python3 $CONV reopen <id>
python3 $CONV status <id> active|working|blocked|archived

# Thread lookup (Discord thread_id, returns session_id)
python3 $CONV thread-lookup <thread_id>

# Index regeneration (forced rebuild from disk)
python3 $CONV regen-index

# Garbage collect: archive inactive 14+ days
python3 $CONV gc [--days 14]

# Semantic search via memsearch, falls back to ripgrep
python3 $CONV search "<query>"
```

## Layout reference

```
x_System/Assistant/conversations/
├── INDEX.md           Auto-regenerated browseable index
├── _registry.json     thread_id, session_id lookup table (machine-readable)
├── _TEMPLATE.md       Template for new .md files
├── active/<id>.md     One file per active conversation
├── archived/<id>.md   Inactive 14+ days, or manually archived
└── scripts/
    ├── lib.py         Shared functions
    └── cli.py         CLI entrypoint
```

## Lifecycle

**Codex fallback #rule #codex #fallback #rate-limits:** If the owner has configured Claude as primary and enabled Codex fallback, prefer `claude -p`; when Claude is rate-limited, fall back to the guarded Codex runner (`utilities/research-routing/SKILL.md` rung 2), never bare `codex exec`.

1. **Top-level message in #chat** triggers `cli.py new`. cx-chat creates the owner's channel, calls `new --thread-id <id> --title "..."`, captures the generated `session_id`, then shells out `claude -p --session-id <session_id> "<message>"`.
2. **Reply in a thread** triggers `cli.py thread-lookup <thread_id>` to resolve session_id. cx-chat shells out `claude -p --resume <session_id> "<message>"` and appends a turn via `cli.py append-turn`.
3. **Archive** via user request ("archive this") or `gc` after 14 days inactive. File moves from `active/` to `archived/`. Session_id preserved so reopen works.
4. **Reopen** moves the .md back to `active/`. Claude session itself resumes via `--resume <session_id>` next time a reply lands.

## Status states

- `active` (default): listening for replies
- `working`: long-running subagent in flight, will post back when done
- `blocked`: needs human input or external thing
- `archived`: closed; .md in `archived/`; not in active listing

## Hard rules

- **Post only when it helps the owner.** Do not send a message unless there is a clear action for the owner to take. Every worker, sweep and revival posts to a Discord thread only when the post is worth more than their attention: something of real value, verified at its source today, is stuck on them alone. Judge by stakes, never by the type of ask; silence and a closed thread are answers, and optional asks expire quietly. Close done-elsewhere threads silently by archiving the conversation (archived means closed, and no job posts to it) and updating the task note. Status-only updates are not posts. This does not remove the reply a worker owes to a direct message from the owner. Weekly sweep: `thread-revival-sweep.md`.
- Source of truth is the .md file. `_registry.json` is rebuilt from frontmatter on every operation.
- Never edit `_registry.json` or `INDEX.md` by hand. Use `cli.py` so frontmatter and registry stay in sync.
- Filename must be `<session_id>.md` exactly. Renaming breaks resumption.
- Do not change a conversation's `claude_session_id` after creation. That id is what Claude Code uses to find the session's on-disk state.

## Linked skills

- `x_System/Skills/automations/task-helper/`, same vault-state pattern but for tasks
- `memsearch:memory-recall`, used by `convo search`

## Reconciler safety net (backstop for silently missed messages)

`x_System/Assistant/conversations/scripts/queue/reconciler.py` is a standing safety net against
the cx-chat listener silently missing an owner message in `#chat` or an owned thread (an infra
outage, a burst drop, or a message handled outside the queue-first intake path). It does NOT
replace queue-first intake+drainer; it is the backstop for when that path was skipped.

- Runs on a macOS LaunchAgent (`com.harness.cx-chat-reconciler`, every 5 minutes, via
  `run-cron.sh`), never as an ad hoc cron entry.
- Each run: lists `#chat` plus every owned thread active in the last ~6 hours (from
  `_registry.json`'s `last_message_at`), fetches recent messages via the discord-api skill's
  noninteractive token path, and finds messages from the owner's Discord id older than ~3 minutes
  but newer than 48 hours (`RECONCILER_MAX_AGE_HOURS`) with no row in the queue DB. The upper
  bound matters: a reply in older threads once made them "active" again, and
  an unbounded reconciler re-acked and re-queued old already-handled messages that predate
  the queue, which then paged the owner's channel as dead letters.
- Recovers each one with `intake.handle_inbound` (the same idempotent call the live listener
  makes: adds the eye reaction, writes the durable row), then posts a short note to the owner's channel
  naming the thread. It never posts into the owner's threads: the listener ignores every message
  authored by the bot account (feedback-loop guard), so an in-thread nudge from this script would
  never be seen and would only add noise.
- The listener drains a recovered row on its own next inbound message, and/or via its own
  pending-row watcher on the listener side, which polls `reconciler.py --pending-count` (a cheap
  one-line JSON read of ready-and-unclaimed rows, no network calls, no side effects) to decide
  when to run `drain-one` on its own initiative.
- Safe to run alongside the live listener: intake is idempotent on `message_id`, so no double-ack
  or double-dispatch is possible even if both paths race the same message.
- Queue monitor alarms: the undispatched WARN ages a row from when it became
  claimable (its same-thread predecessor went terminal), not from when it arrived, and de-dupes
  per row (re-alerts hourly). The "worker may be hung" WARN skips rows whose transcript already
  ends in a Claude reply; those have delivered and are only waiting for the 2-hour reaper.
- `python3 reconciler.py --dry-run` reports what it would recover without writing, reacting, or
  posting anything; use it to check for silent drops without side effects.

## Temporary coverage

[Paid Codex coverage](../cx-chat-codex/SKILL.md) is off unless the owner authorizes it. When enabled, it drains the same queue during a Claude outage or rate-limit window until the primary subscription resets.
