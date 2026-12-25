"""/tasks [status] - active task list from the Task Index.

Backing source: Efforts/Tasks/Active/ (canonical index: Efforts/Tasks/_Task Index.md) (maintained by the
x_System/Skills/task-management/ skill). Default status is "open" which means
everything under Active/. "waiting" filters to tasks whose state is waiting,
"done" reads from Completed/.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from ._common import VAULT, get_option, response

TASKS_ROOT = VAULT / "Efforts/Tasks"


def _list_active(limit: int = 25) -> list[str]:
    root = TASKS_ROOT / "Active"
    if not root.exists():
        return []
    out: list[str] = []
    # Job notes live in Efforts/Tasks/Jobs/. Skip any stragglers.
    paths = [p for p in sorted(root.glob("*.md")) if not p.name.startswith("Job - ")]
    for path in paths[:limit]:
        try:
            head = path.read_text(encoding="utf-8")[:600]
        except Exception:
            continue
        tid = ""
        for line in head.splitlines():
            if line.startswith("task_id:"):
                tid = line.split(":", 1)[1].strip()
                break
        out.append(f"- `{tid or '?'}` {path.stem}")
    return out


def _list_completed(limit: int = 15) -> list[str]:
    root = TASKS_ROOT / "Completed"
    if not root.exists():
        return []
    items = sorted(root.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    return [f"- {p.stem}" for p in items]


def handle(interaction: dict, logger: logging.Logger) -> dict[str, Any]:
    status = (get_option(interaction, "status") or "open").lower()
    logger.info("/tasks status=%s", status)
    if status == "done":
        rows = _list_completed()
        title = "Recently completed tasks"
    else:
        rows = _list_active()
        title = "Active tasks" if status == "open" else f"Tasks ({status})"
    if not rows:
        return response(f"**{title}**: (none found)")
    body = "\n".join(rows[:25])
    return response(f"**{title}**\n{body}")
