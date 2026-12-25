#!/usr/bin/env python3
"""Put the owner's open tasks in order of what is at stake.

Points out of 100: stakes 40, deadline 30, the owner's goals 15, how long it has waited 10, how quick it is 5.
Stakes come from `damage:` in the note, set by whoever wrote it, never guessed from words here:
  safety, operations (a failed delivery, a customs hold, an outage), blocking, money, deadline-lapse, relationship, low.
A safety or operations problem without a due date counts as due today.
`goal:` names the owner's goal that the task serves, in the words of their own goals.

Left out: finished, looks finished, snoozed, waiting, blocked, running, or someone else's. Writes priority_rank, priority_score,
rank_reason and ranked_at in each ranked note. A note nobody checked in 12 hours says so in its reason.
A task whose last look failed gets no rank: it may be over. It is listed apart, most serious first, to be checked.

  rank-tasks.py [--dry-run] [--top 15] [--json]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_common import (ACTIVE, field, guarded_write, is_completed, is_owner, last_activity, notes, now, quoted, set_field,  # noqa: E402
                         split_note, stamp, to_date, to_time)

DAMAGE = {"safety": 1.0, "operations": 1.0, "blocking": 0.9, "money": 0.9, "deadline-lapse": 0.9, "relationship": 0.7, "low": 0.2}
HAPPENING = {"safety", "operations"}
PRIORITY = {"P0": 1.0, "P1": 0.8, "P2": 0.5, "P3": 0.2}
RANK_KEYS = ("priority_rank", "priority_score", "rank_reason", "ranked_at")


def why_left_out(front: str, today: dt.date) -> str:
    status, snooze, look = field(front, "task_status").lower(), to_date(field(front, "snooze_until")), to_date(field(front, "check_in"))
    if is_completed(front):
        return "finished, but still in Active"
    if field(front, "suspected_done") == "true":
        return "looks finished, waits for the owner's word"
    if snooze and snooze > today:
        return f"snoozed until {snooze}"
    if status == "snoozed" and not snooze:
        return "snoozed with no date"
    if status in ("waiting", "blocked", "running", "someday", "parked") and not (look and look <= today):
        return status
    if not is_owner(field(front, "owner")) and not (look and look <= today):
        return f"with {field(front, 'owner')}"
    return ""


def deadline(days: int | None) -> float:
    if days is None:
        return 0.1
    if days < 0:
        return 0.9 if days >= -14 else 0.6      # long overdue is often no longer real: check it
    return next((s for limit, s in ((1, 1.0), (3, 0.8), (7, 0.6), (14, 0.45), (30, 0.3)) if days <= limit), 0.2)


def score(front: str, text: str, today: dt.date) -> tuple[float, str]:
    why, label, due = [], field(front, "damage").lower(), to_date(field(front, "due"))
    stakes = DAMAGE.get(label, 0.35)
    if label in DAMAGE:
        why.append(f"at stake: {label.replace('-', ' ')}")
    else:
        why.append("stakes not set")
    days = (due - today).days if due else None
    if days is None and label in HAPPENING:      # a held load or an outage has no due date because it is happening now
        days = 0
    if due:
        why.append("due today" if days == 0 else f"due {due}" + (" (overdue)" if days < 0 else ""))
    promised = to_date(field(front, "promised_on"))
    if promised and (today - promised).days > 3:
        stakes = min(1.0, stakes + 0.1)
        why.append(f"promised {promised}")
    look = to_date(field(front, "check_in"))
    if look and look <= today:
        why.append("time to check in" + (f" with {field(front, 'waiting_on')}" if field(front, "waiting_on") else ""))
    goal = 1.0 if field(front, "goal") else PRIORITY.get(field(front, "priority"), 0.4)
    if field(front, "goal"):
        why.append(f"goal: {field(front, 'goal')}")
    since = to_date(field(front, "date")) or last_activity(text, today) or today
    waited = min(1.0, max(0, (today - since).days) / 60)
    quick = 1.0 if field(front, "effort").lower() in ("quick", "small", "low") else 0.4
    seen = to_time(field(front, "liveness_checked_at"))
    if not seen or (now() - seen).total_seconds() > 12 * 3600:
        why.append(f"last checked {seen.date()}" if seen else "not checked yet")
    return round(40 * stakes + 30 * deadline(days) + 15 * goal + 10 * waited + 5 * quick, 1), "; ".join(why)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    today, rows, unsure, left = now().date(), [], [], {}
    for path, text in notes(ACTIVE):
        front = split_note(text)[0]
        reason = why_left_out(front, today)
        failed = not reason and field(front, "liveness") == "unverified"
        if failed:
            points, why = score(front, text, today)
            unsure.append((points, path, why, field(front, "task_id"), field(front, "liveness_evidence")))
        if reason or failed:
            if reason:
                left.setdefault(reason, []).append(path.stem)
            new = text
            for key in RANK_KEYS:
                if field(front, key):
                    new = set_field(new, key, None)
            if new != text and not a.dry_run:
                guarded_write(path, text, new)
            continue
        points, why = score(front, text, today)
        rows.append((points, path, text, why, field(front, "task_id"), field(front, "next_action")))
    rows.sort(key=lambda r: (-r[0], r[1].name))
    unsure.sort(key=lambda r: (-r[0], r[1].name))
    for i, (points, path, text, why, _tid, _next) in enumerate(rows, 1):
        if not a.dry_run:
            new = set_field(set_field(text, "priority_rank", str(i)), "priority_score", str(points))
            guarded_write(path, text, set_field(set_field(new, "rank_reason", quoted(why)), "ranked_at", quoted(stamp())))
    if a.json:
        print(json.dumps({"ranked": [{"rank": i, "score": p, "task_id": tid, "title": path.stem, "why": why, "next": nxt}
                                     for i, (p, path, _t, why, tid, nxt) in enumerate(rows, 1)],
                          "not_confirmed": [{"task_id": tid, "title": path.stem, "why": why, "last_look": look} for _p, path, why, tid, look in unsure],
                          "left_out": left}, indent=1, ensure_ascii=False))
        return 0
    if not rows and not unsure and not left:
        print("No open tasks yet.")
        return 0
    for i, (points, path, _t, why, tid, _next) in enumerate(rows[:a.top], 1):
        print(f"{i}. {path.stem} ({tid or 'no id'}) {points}: {why}")
    if unsure:
        print("Not confirmed, so not ranked. Check each at its source, and never show one as a demand:")
        for _p, path, why, tid, look in unsure:
            print(f"- {path.stem} ({tid or 'no id'}): {why}. Last look: {look or 'no details'}")
    print(f"ranked {len(rows)}" + "".join(f"; {len(v)} {k}" for k, v in sorted(left.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
