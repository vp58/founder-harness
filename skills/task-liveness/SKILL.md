---
name: task-liveness
description: Source-of-truth task liveness check that auto-closes handled tasks instead of nagging the founder
triggers: task, follow-up, reminder, nudge, stale, open loop
entities: linear, jira, tasks
---

# Live-Verified Task Check

1. Never resurface a reminder or nudge from a cached task list alone.
2. Re-verify the real source of truth (sent mail, team chat, live URL, or ticket status) before asserting the obligation is still open.
3. If the task was already handled externally, log the verification source and close the task automatically.
4. If the source of truth cannot be reached, fail closed: report it as unverified rather than issuing a confident demand.
