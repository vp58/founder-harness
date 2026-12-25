#!/usr/bin/env python3
"""Keep track of which open tasks were really checked, and record what the check found.

The agent does the looking: it opens the source, reads the whole thread and the sent mail, and looks at the result itself.
This script says which tasks need a look, and refuses a verdict that has no evidence.

  task-liveness.py due [--hours 12] [--top 20] [--json]
  task-liveness.py record --task TH-xxxxxxxx --verdict open|waiting|done|moot|unverified --evidence "..." [--source "<link>"] [--next "..."]
  task-liveness.py reopen --task TH-xxxxxxxx
  task-liveness.py look "https://example.com/page"      one safe, read-only look at a public page

open        proven alive today, and the next step is yours or the owner's. A task that was waiting, blocked or marked as finished
            comes back to the active list.
waiting     alive, and someone else has the next step.
done        proven finished: marked with the evidence for the owner to confirm. Their yes closes it, with task-action.py --action complete.
moot        no longer needed: flagged for the owner to confirm, never closed here.
unverified  the source could not be read. Never show it as a demand.
Silence proves nothing. It is not a sign that a task is open, and not a sign that it is done.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safe_link import hide_keys, probe  # noqa: E402
from task_common import (ACTIVE, add_log, field, find_task, guarded_write, is_completed, is_owner, notes, now, quoted,  # noqa: E402
                         set_field, split_note, stamp, to_date, to_time)

HIGH = {"safety", "operations", "blocking", "money", "deadline-lapse"}


def due(hours: float) -> list[dict]:
    """Open tasks with no check in the last `hours`, or whose last look failed: high stakes first, then the due date, then the oldest check."""
    rows, today = [], now().date()
    for p, text in notes(ACTIVE):
        f = split_note(text)[0]
        snooze = to_date(field(f, "snooze_until"))
        if is_completed(f) or (snooze and snooze > today):
            continue
        seen = to_time(field(f, "liveness_checked_at"))
        age = (now() - seen).total_seconds() / 3600 if seen else None
        if age is not None and 0 <= age < hours and field(f, "liveness") != "unverified":
            continue
        rows.append({"task_id": field(f, "task_id"), "title": p.stem, "damage": field(f, "damage"), "due": field(f, "due"),
                     "checked_hours_ago": None if age is None else round(age, 1), "unverified": field(f, "liveness") == "unverified", "source": hide_keys(field(f, "source_link") or field(f, "source"))})
    return sorted(rows, key=lambda r: (r["damage"] not in ("safety", "operations"), r["damage"] not in HIGH, r["due"] or "9999", -(r["checked_hours_ago"] or 1e9), r["title"]))


def actions():
    spec = importlib.util.spec_from_file_location("task_action", Path(__file__).with_name("task-action.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def back_to_active(text: str) -> str:
    """The task is the owner's again, so clear what kept it out of the ranking. A snooze, someday and another person's task stay."""
    front = split_note(text)[0]
    if field(front, "suspected_done") == "true":      # remember the old sign, so that it does not hide the task again
        text = set_field(text, "suspected_done_dismissed", quoted(field(front, "suspected_done_evidence")))
        for key in ("suspected_done", "suspected_done_evidence", "suspected_done_at"):
            text = set_field(text, key, None)
    status = field(front, "task_status").lower()
    if status in ("waiting", "blocked") and is_owner(field(front, "owner")):
        why = field(front, "waiting_on") or field(front, "blocker")
        text = set_field(text, "task_status", "active")
        for key in ("waiting_on", "check_in", "blocker"):
            text = set_field(text, key, None)
        text = add_log(text, f"No longer {status}" + (f" ({why})." if why else "."))
    return text


def record(a) -> tuple[int, str]:
    path = find_task(a.task, ("Active",))
    if not path:
        return 2, f"no active task {a.task!r}"
    if not a.evidence.strip():
        return 2, "say what you looked at and what it showed (--evidence)"
    if a.verdict in ("done", "moot") and not a.source.strip():
        return 2, f"{a.verdict} needs --source: the message, receipt, file or words that prove it"
    text = old = path.read_text(encoding="utf-8")
    proof = hide_keys(a.evidence.strip() + (f" ({a.source.strip()})" if a.source.strip() else ""))
    text = set_field(text, "liveness", a.verdict)
    text = set_field(text, "liveness_evidence", quoted(proof))
    if a.verdict != "unverified":      # a failed look is not a check
        text = set_field(text, "liveness_checked_at", quoted(stamp()))
    if a.next:
        text = set_field(text, "next_action", quoted(a.next))
    if a.verdict == "open":
        text = back_to_active(text)
    if a.verdict == "waiting":
        text = set_field(text, "task_status", "waiting")
    if a.verdict in ("done", "moot"):      # a check never closes a task: only the owner's word does
        text = set_field(set_field(text, "suspected_done", "true"), "suspected_done_evidence", quoted(proof))
    text = add_log(text, f"Checked: {a.verdict}. {proof}")
    if not guarded_write(path, old, text):
        return 1, "nothing saved"
    if a.verdict in ("done", "moot"):
        return 0, f"{path.stem}: ask the owner to confirm that it can close"
    if a.verdict == "waiting" and not to_date(field(split_note(text)[0], "check_in")):
        return 0, f"{path.stem}: waiting. Set waiting_on and check_in in the note, or it stays out of the ranking"
    return 0, f"{path.stem}: {a.verdict}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("due")
    d.add_argument("--hours", type=float, default=12)
    d.add_argument("--top", type=int, default=20)
    d.add_argument("--json", action="store_true")
    r = sub.add_parser("record")
    r.add_argument("--task", required=True)
    r.add_argument("--verdict", required=True, choices=["open", "waiting", "done", "moot", "unverified"])
    r.add_argument("--evidence", required=True)
    r.add_argument("--source", default="")
    r.add_argument("--next", default="")
    o = sub.add_parser("reopen")
    o.add_argument("--task", required=True)
    k = sub.add_parser("look")
    k.add_argument("url")
    a = ap.parse_args(argv)
    if a.cmd == "look":
        print(probe(a.url))
        return 0
    if a.cmd == "due":
        rows = due(a.hours)
        if a.json:
            print(json.dumps(rows[:a.top], indent=1, ensure_ascii=False))
        else:
            for x in rows[:a.top]:
                ago = "could not be confirmed last time" if x["unverified"] else "never checked" if x["checked_hours_ago"] is None else f"checked {x['checked_hours_ago']:.0f} hours ago"
                print(f"{x['task_id'] or 'no id'} | {x['title']} | {x['damage'] or 'stakes not set'} | due {x['due'] or 'not set'} | {ago} | {x['source']}")
            print(f"{len(rows)} open tasks need a look")
        return 0
    if a.cmd == "reopen":
        path = find_task(a.task)
        code, said = actions().action_reopen(path) if path else (2, f"no task {a.task!r}")
    else:
        code, said = record(a)
    print(said, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
