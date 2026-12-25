---
tags:
  - rule
  - tasks
rule_id: one-file-per-task
created: 2026-11-04
---

# Rule: one file per task

Each task has exactly ONE file in `Efforts/Tasks/Active/` and that file is the source of truth. It holds the summary, the source links and all research, kept current.

- Keep a `## Current state` section near the top: 3 to 5 lines with the latest verified status, the next action and the date.
- Any bot or agent that researches, verifies, ranks or acts on a task updates that task's file in the same run: add a dated `## Research refresh YYYY-MM-DD` section with what was checked, the findings and the source links, and refresh `## Current state`. A check of whether the task is still open is saved with `task-liveness.py record`, which the morning list reads.
- Daily logs (`x_System/Assistant/daily/`), briefs, research reports and bot chats may point to the task file, but they are not the source of truth. Research that lands only there is incomplete work.
- Never create a second note that carries a task's research. If a standalone report is unavoidable, link it from the task file and copy the findings into the task's refresh section.

Keep research with its corresponding task.
