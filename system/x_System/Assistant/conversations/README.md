# Conversations

Persistent threaded conversations spawned from `#chat` on Discord.

**One conversation = one Discord thread = one Claude Code session_id.**

## Layout

```
conversations/
├── INDEX.md           Auto-generated browseable index. Do not edit.
├── _registry.json     Machine-readable: thread_id, session_id, status. Do not edit.
├── _TEMPLATE.md       Template for new conversation .md files.
├── active/            One .md per active conversation. Filename: <session_id>.md
├── archived/          Inactive 14+ days, or manually archived. Same filename.
└── scripts/           Python helpers (create, archive, reopen, gc, regen_index).
```

## Lifecycle

1. **New top-level message in #chat**: cx-chat creates `active/<uuid>.md`, generates `claude --session-id <uuid>`, starts a thread in Discord.
2. **Reply in thread**: cx-chat looks up `<uuid>` in `_registry.json`, shells out `claude -p --resume <uuid>`, appends transcript turn to the .md file.
3. **Status states**: `active` (default), `working` (long-running subagent in flight), `blocked` (needs human input or external thing), `archived`.
4. **Manual archive**: `convo archive <id>` or saying "archive this" in the thread. Moves .md from active/ to archived/.
5. **Auto-archive**: 14 days of `last_message_at` inactivity, then `scripts/gc.py` (launchd) sweeps to archived/.
6. **Revival**: `convo reopen <id>` moves .md back to active/. The session_id is preserved so `claude --resume` picks up where it left off.

## Search

`memsearch` indexes this folder. Run `convo search "<query>"` for semantic search across all conversations.

## See also

- `x_System/Skills/automations/convo/SKILL.md`, CLI for managing conversations
- `x_System/Assistant/agents/cx-chat.md`, router identity that owns this system
