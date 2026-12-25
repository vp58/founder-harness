# Codex Voice BOOT

When the owner says or types **"check BOOT.md"**, first read every file in this Codex Voice Orchestrator folder, including documentation, source code, configuration, current session state, logs, and recovery artifacts. Do not rely on a partial read or an older conversational summary. Then run:

```bash
python3 drain_voice.py monitor
python3 drain_voice.py status
```

Read `voice-status.md`, the local voice transcript named in status, the pending
commitments, and the canonical Vault priority list at
`__HARNESS_HOME__/Efforts/Tasks/_Daily Top 50.md`. Treat that
Top 50 as the current prioritized task context for the session. Resume only
`auto_safe` work through `drain_voice.py auto`.
For `approval_required` work, prepare the local draft or request an explicit
local approval. Never use Discord or another chat service as a dependency or
approval channel. Never send, spend, sign, delete, change access, handle
credentials/sensitive data, or make irreversible external changes without the
existing explicit approval gate.
