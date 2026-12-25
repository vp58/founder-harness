#!/usr/bin/env python3
"""Create, finish, snooze, wake, reopen or show one task note.

  task-action.py --action create --title "Reply to Alex about the late pallet" --source "<link or words>" \\
                 [--damage operations] [--due 2027-01-15] [--next "..."] [--context "..."] [--owner NAME] [--waiting-on NAME]
  task-action.py --action complete --task-id TH-xxxxxxxx --evidence "what proves it"
  task-action.py --action snooze   --task-id TH-xxxxxxxx --offset 1d      (1d, 1w, 1m, 14d)
  task-action.py --action wake | reopen | lookup --task-id TH-xxxxxxxx

A task needs a source: who asked, or which deadline requires it. Nothing is ever deleted, and a snooze never moves the due date.
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_common import (ACTIVE, COMPLETED, ID_RE, TASKS_ROOT, add_log, field, find_task, new_id, notes, now,  # noqa: E402
                         quoted, set_field, split_note, to_date)

DAMAGE = ("safety", "operations", "blocking", "money", "deadline-lapse", "relationship", "low")
UNITS = {"d": 1, "w": 7, "m": 30}


def offset_to_days(offset: str) -> int:
    m = re.fullmatch(r"([1-9]\d{0,2})([dwm])", offset or "")
    if not m:
        raise ValueError(f"not a time span: {offset!r}. Use 1d, 1w, 1m or 14d")
    return int(m.group(1)) * UNITS[m.group(2)]


def find_task_by_id(task_id: str) -> Path | None:
    return find_task(task_id) if ID_RE.match(task_id) else None


def _move(path: Path, text: str, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    to = folder / path.name
    if to != path and to.exists():
        raise FileExistsError(f"{to.relative_to(TASKS_ROOT)} already exists. Rename one of the two notes first")
    path.write_text(text, encoding="utf-8")
    return path.rename(to) if to != path else path


def _change(path: Path, folder: Path, log: str, **values) -> tuple[int, str]:
    text = path.read_text(encoding="utf-8")
    for key, value in values.items():
        text = set_field(text, key, value)
    text = add_log(set_field(text, "last_touched", now().date().isoformat()), log)
    try:
        to = _move(path, text, folder)
    except FileExistsError as e:
        return 2, str(e)
    return 0, f"{log} {to.relative_to(TASKS_ROOT)}"


def action_complete(path: Path, task_id: str = "", evidence: str = "", **_) -> tuple[int, str]:
    return _change(path, COMPLETED, "Completed." + (f" Evidence: {evidence}" if evidence else ""), task_status="completed",
                   completed=now().date().isoformat(), snooze_until=None, suspected_done=None, priority_rank=None,
                   priority_score=None, rank_reason=None, ranked_at=None)


def action_snooze(path: Path, task_id: str = "", offset: str = "", **_) -> tuple[int, str]:
    if not offset:
        return _change(path, path.parent, "Parked with no date.", task_status="snoozed", snooze_until=None, priority_rank=None)
    try:
        until = now().date() + dt.timedelta(days=offset_to_days(offset))
    except ValueError as e:
        return 2, str(e)
    due = to_date(field(split_note(path.read_text(encoding="utf-8"))[0], "due"))
    late = f" This is after the due date, {due}." if due and until > due else ""
    return _change(path, path.parent, f"Snoozed until {until}.{late}", task_status="snoozed", snooze_until=until.isoformat(),
                   priority_rank=None)


def action_wake(path: Path, task_id: str = "", **_) -> tuple[int, str]:
    return _change(path, ACTIVE, "Back in the active list.", task_status="active", snooze_until=None)


def action_reopen(path: Path, task_id: str = "", **_) -> tuple[int, str]:
    return _change(path, ACTIVE, "Reopened. Keep it open until the owner says it is done.", task_status="active", completed=None,
                   suspected_done=None, liveness=None, liveness_checked_at=None, liveness_override="keep", reopened=now().date().isoformat())


def create(a) -> tuple[int, str]:
    if not (a.title and a.source):
        return 2, "a new task needs --title and --source (who asked, or which deadline requires it)"
    title = re.sub(r'[\\/:*?"<>|#^\[\]]+', " ", a.title)
    title = re.sub(r"\s+", " ", title).strip(" .")[:120]
    if not title:
        return 2, "the title has no usable words"
    if title.lower().startswith("job - "):
        return 2, 'a title that starts with "Job - " belongs to the records of scheduled jobs, so this task would be in no list. Give it another title'
    for folder in ("Active", "Completed", "Someday"):
        for p, text in notes(TASKS_ROOT / folder):
            same_source = a.source.startswith("http") and field(split_note(text)[0], "source_link") == a.source
            if p.stem.lower() == title.lower() or (same_source and folder == "Active"):
                return 3, f"there is already a note for this: {folder}/{p.name}. Update that one"
    if a.due and not to_date(a.due):
        return 2, "--due must look like 2027-01-15"
    link = a.source if a.source.startswith("http") else ""
    values = [("date", now().date().isoformat()), ("tags", "[Task]"), ("task_id", new_id()),
              ("task_status", "waiting" if a.waiting_on else "active"), ("owner", quoted(a.owner)), ("damage", a.damage), ("due", a.due),
              ("next_action", quoted(a.next) if a.next else ""), ("waiting_on", quoted(a.waiting_on) if a.waiting_on else ""),
              ("source", quoted(a.source)), ("source_link", quoted(link) if link else ""), ("context", quoted(a.context) if a.context else "")]
    front = "\n".join(f"{k}: {v}".rstrip() for k, v in values)
    ACTIVE.mkdir(parents=True, exist_ok=True)
    path = ACTIVE / f"{title}.md"
    if any(p.stem.lower() == title.lower() for p in ACTIVE.glob("*.md")):      # one without a settings block is in no list, and still somebody's note
        return 3, f"there is already a note called {title} in Active, without task settings. Nothing was changed. Read it, and choose another title or add the settings to it"
    path.write_text(add_log(f"---\n{front}\n---\n\n## Current state\n\n{a.context or 'New. Not researched yet.'}\n\n## Research\n",
                            f"Created. Source: {a.source}"), encoding="utf-8")
    return 0, f"{dict(values)['task_id']} Active/{path.name}"


ACTIONS = {"complete": action_complete, "snooze": action_snooze, "wake": action_wake, "reopen": action_reopen}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--action", required=True, choices=["create", "lookup", *ACTIONS])
    ap.add_argument("--task-id", default="")
    ap.add_argument("--offset", default="", help="1d, 2w and so on. Without it the task is parked with no date")
    ap.add_argument("--evidence", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--source", default="")
    ap.add_argument("--damage", default="", choices=["", *DAMAGE])
    ap.add_argument("--due", default="")
    ap.add_argument("--next", default="")
    ap.add_argument("--context", default="")
    ap.add_argument("--owner", default="Owner")
    ap.add_argument("--waiting-on", default="")
    a = ap.parse_args(argv)
    if a.action == "create":
        code, said = create(a)
    else:
        path = find_task_by_id(a.task_id.strip())
        if not path:
            code, said = 2, f"no task has the id {a.task_id!r}"
        elif a.action == "lookup":
            code, said = 0, f"# {path.relative_to(TASKS_ROOT)}\n\n{path.read_text(encoding='utf-8')}"
        else:
            code, said = ACTIONS[a.action](path, a.task_id, offset=a.offset, evidence=a.evidence)
    print(said, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
