#!/usr/bin/env python3
"""Rebuild Efforts/Tasks/_Task Index.md from the task notes.

It also wakes tasks whose snooze date has come and gives an id to a note that has none. The index is made here, so never
edit it by hand: change the task note. A page of your own with that name is never replaced: the index then goes into
"_Task Index (made by task-management).md" beside it. Lines you added to the index are kept in a copy. TASK_INDEX_SKIP_WAKE=1 rebuilds the page and leaves every note alone.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_common import (ACTIVE, COMPLETED, TASKS_ROOT, add_log, field, guarded_write, is_completed, is_owner, new_id, notes, now,  # noqa: E402
                         set_field, split_note, to_date)

INDEX = TASKS_ROOT / "_Task Index.md"
SPARE = TASKS_ROOT / "_Task Index (made by task-management).md"
TASK_FIELDS = ("task_status", "next_action", "due", "priority_rank", "waiting_on", "check_in", "snooze_until")
ME = "x_System/Skills/task-management/scripts/regen-index.py"
SEAL = re.compile(r"\n<!-- made by regen-index\.py, do not edit: ([0-9a-f]{16}) -->\n?\Z")


def sealed(text: str) -> str:
    text = text.rstrip("\n") + "\n"
    return f"{text}\n<!-- made by regen-index.py, do not edit: {hashlib.sha256(text.encode()).hexdigest()[:16]} -->\n"


def whose(text: str) -> str:
    """'ours' when nothing in the page was written by hand, 'edited' when it is ours with something added, 'yours' for any other page."""
    if seal := SEAL.search(text):
        return "ours" if hashlib.sha256(text[:seal.start()].encode()).hexdigest()[:16] == seal[1] else "edited"
    if ME not in text or not text.lstrip().startswith("# Task Index"):
        return "yours"
    # A page from version 0.5.0 or older has no seal, so a row changed by hand cannot be told from one of ours: a page with rows is copied first.
    blank = re.compile(r"# Task Index|Made by `[^`]*regen-index\.py` on \S+ Change the task notes, not this page\.|No open tasks yet\.|No tasks yet\. `[^`]*` rebuilds this file from the notes in `Efforts/Tasks/`\.")
    return "ours" if all(blank.fullmatch(line) for line in text.splitlines() if line.strip()) else "edited"


def blocked() -> bool:
    """Is there no page left that this script may write?"""
    return all(os.path.lexists(p) and (p.is_symlink() or not p.is_file() or whose(p.read_text(encoding="utf-8", errors="replace")) == "yours") for p in (INDEX, SPARE))


def publish(text: str) -> Path | None:
    """Write the index without losing a line somebody else wrote. Returns where it went, or None when there was no safe place."""
    for page in (INDEX, SPARE):
        if os.path.lexists(page):
            if page.is_symlink() or not page.is_file():
                continue
            was = page.read_text(encoding="utf-8", errors="replace")
            who = whose(was)
            if who == "yours":
                continue
            if who == "edited":
                n, copy = 1, None
                while copy is None or copy.exists():
                    copy = page.with_name(f"{page.stem} (your copy {n}).md")
                    n += 1
                copy.write_bytes(page.read_bytes())
                print(f"{page.name} may hold lines you wrote. It was kept as {copy.name}")
        page.write_text(sealed(text), encoding="utf-8")
        return page
    return None


def tidy(today: dt.date) -> None:
    for path, text in notes(ACTIVE):
        front, new = split_note(text)[0], text
        if not field(front, "task_id") and any(field(front, k) for k in TASK_FIELDS):      # another note in this folder is not ours to change
            new = set_field(new, "task_id", new_id())
        wake = to_date(field(front, "snooze_until"))
        if field(front, "task_status") == "snoozed" and wake and wake <= today:
            new = add_log(set_field(set_field(new, "task_status", "active"), "snooze_until", None), "The snooze ended.")
        if new != text:
            guarded_write(path, text, new)


def section_for(front: str, today: dt.date) -> str:
    status, due, look = field(front, "task_status"), to_date(field(front, "due")), to_date(field(front, "check_in"))
    if field(front, "suspected_done") == "true" or is_completed(front):
        return "Looks finished, confirm"
    if status == "snoozed":
        return "Snoozed"
    if field(front, "liveness") == "unverified" and (status not in ("waiting", "blocked") or (look and look <= today)):
        return "Not confirmed, check first"
    if look and look <= today:
        return "Time to check in"
    if due and due < today:
        return "Overdue"
    if due and due == today:
        return "Due today"
    if status in ("waiting", "blocked"):
        return "Waiting or blocked"
    if not is_owner(field(front, "owner")):
        return "With someone else"
    if due and due <= today + dt.timedelta(days=7):
        return "Due in the next 7 days"
    return "Open"


ORDER = ("Overdue", "Due today", "Due in the next 7 days", "Not confirmed, check first", "Time to check in", "Open", "With someone else", "Waiting or blocked",
         "Looks finished, confirm", "Snoozed")


def line(path: Path, front: str) -> str:
    who = field(front, "waiting_on") or ("" if is_owner(field(front, "owner")) else field(front, "owner"))
    parts = [field(front, "next_action") or field(front, "context"), f"due {field(front, 'due')}" if field(front, "due") else "",
             f"with {who}" if who else "", f"until {field(front, 'snooze_until')}" if field(front, "snooze_until") else ""]
    return f"- [[{path.stem}]]" + "".join(f" | {p}" for p in parts if p)


def main() -> int:
    today = now().date()
    if not (TASKS_ROOT / "Active").is_dir():
        print(f"no task folder at {ACTIVE}", file=sys.stderr)
        return 2
    if blocked():      # before any note is touched
        print(f"Nothing was written: {INDEX.name} and {SPARE.name} are both your own. Rename one of them, then run this again", file=sys.stderr)
        return 1
    if os.environ.get("TASK_INDEX_SKIP_WAKE") != "1":
        tidy(today)
    groups: dict[str, list] = {}
    for path, text in notes(ACTIVE):
        front = split_note(text)[0]
        rank = field(front, "priority_rank")
        groups.setdefault(section_for(front, today), []).append((int(rank) if rank.isdigit() else 10**6, field(front, "due") or "9999", path, front))
    done = []
    for path, text in notes(COMPLETED):
        day = to_date(field(split_note(text)[0], "completed"))
        if day and day >= today - dt.timedelta(days=7):
            done.append((day, path.stem))
    out = ["# Task Index", "", f"Made by `x_System/Skills/task-management/scripts/regen-index.py` on {today}. Change the task notes, not this page.", ""]
    for name in ORDER:
        if name in groups:
            out += [f"## {name}", "", *[line(p, f) for _r, _d, p, f in sorted(groups[name], key=lambda x: x[:2] + (x[2].name,))], ""]
    if not groups:
        out += ["No open tasks yet.", ""]
    if done:
        out += ["## Finished in the last 7 days", "", *[f"- [[{t}]] | {d}" for d, t in sorted(done, reverse=True)], ""]
    page = publish("\n".join(out))
    if page is None:
        print(f"Nothing was written: {INDEX.name} and {SPARE.name} are both your own. Rename one of them, then run this again", file=sys.stderr)
        return 1
    if page != INDEX:
        print(f"{INDEX.name} is your own page and was not changed. The list is in {page.name}")
    print(f"Task Index: {sum(map(len, groups.values()))} open, {len(done)} finished in the last 7 days")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
