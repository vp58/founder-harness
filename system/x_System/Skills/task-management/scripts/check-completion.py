#!/usr/bin/env python3
"""Look in this folder for signs that an active task is already finished, and flag it for the owner to confirm.

It reads two places every install has: the finished notes in Efforts/Tasks/Completed, and the daily log. It works with no mail or
chat connected. Sent mail, chat and calendar are the agent's part (task-liveness.py). It never closes or moves a task.

  check-completion.py [--dry-run] [--json]      flag what looks finished
  check-completion.py --list                    what waits for the owner's word
  check-completion.py --keep TH-xxxxxxxx        the owner says it is still open: do not flag it on this evidence again
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from task_common import (ACTIVE, COMPLETED, DAILY, field, find_task, guarded_write, is_completed, notes, now, quoted,  # noqa: E402
                         set_field, split_note, stamp, to_date)

CLOSED = r"(?:moved to completed|marked (?:as )?(?:done|complete|completed)|completed|closed|resolved|is done|done)"
NOT_CLOSED = re.compile(r"\b(?:not (?:yet )?(?:done|sent|closed|completed|resolved)|still open|unverified|reopen\w*|looks? (?:done|finished))\b", re.I)


def words(title: str) -> list[str]:
    return re.sub(r"[^\w ]+", " ", title.lower()).split()


FILLER = {"a", "an", "the", "to", "of", "for", "in", "on", "at", "and", "with", "le", "la", "les", "du", "der", "die", "das"}      # two titles may differ in these. FR, EN, DE and EL are not filler: they can be languages


def finished_twin(path: Path, front: str, finished: list[tuple[Path, str]]) -> str:
    """The same id, or nearly the same title with the same numbers. Repeating work differs in its date."""
    for p, text in finished:
        if field(front, "task_id") and field(split_note(text)[0], "task_id") == field(front, "task_id"):
            return f"a finished note has the same id: [[{p.stem}]]"
        a, b = words(path.stem), words(p.stem)
        if re.findall(r"\d+", path.stem) != re.findall(r"\d+", p.stem):
            continue
        ended, began = to_date(field(split_note(text)[0], "completed")), to_date(field(front, "date"))
        if ended and began and ended < began:      # finished before this one was opened: a new round of the same work
            continue
        if [w for w in a if w not in FILLER] == [w for w in b if w not in FILLER] and difflib.SequenceMatcher(None, " ".join(a), " ".join(b)).ratio() >= 0.9:
            return f"a finished note has almost the same title: [[{p.stem}]]"
    return ""


def said_in_log(path: Path, front: str) -> str:
    since = to_date(field(front, "date")) or now().date() - dt.timedelta(days=30)
    reopened = to_date(field(front, "reopened"))      # the owner said "still open" after these lines were written
    names = [re.escape(f"[[{path.stem}]]")] + ([re.escape(field(front, "task_id"))] if field(front, "task_id") else [])
    rx = [re.compile(p, re.I) for n in names for p in (rf"\b(?:closed|completed|finished|done|resolved)\W{{1,3}}{n}",
                                                       rf"{n}\s*(?:\([^)]*\)\s*)?(?:was |is |now |has been )*{CLOSED}\b")]
    for f in sorted(DAILY.glob("????-??-??.md"), reverse=True) if DAILY.is_dir() else []:
        day = to_date(f.stem)
        if not day or day < since or (reopened and day <= reopened):
            continue
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            if not NOT_CLOSED.search(line) and any(r.search(line) for r in rx):
                return f"{f.stem} daily log: {line.strip()[:200]}"
    return ""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--keep", default="")
    a = ap.parse_args(argv)
    if a.keep:
        path = find_task(a.keep, ("Active",))
        if not path:
            print(f"no active task {a.keep!r}", file=sys.stderr)
            return 2
        text = path.read_text(encoding="utf-8")
        new = set_field(text, "suspected_done_dismissed", quoted(field(split_note(text)[0], "suspected_done_evidence")))
        for key in ("suspected_done", "suspected_done_evidence", "suspected_done_at"):
            new = set_field(new, key, None)
        return 0 if guarded_write(path, text, new) else 1
    open_notes = [(p, t, split_note(t)[0]) for p, t in notes(ACTIVE)]
    if a.list:
        flagged = [(p, f) for p, _t, f in open_notes if field(f, "suspected_done") == "true"]
        for p, f in flagged:
            print(f"{field(f, 'task_id') or 'no id'} | {p.stem} | {field(f, 'suspected_done_evidence')}")
        print(f"{len(flagged)} to confirm")
        return 0
    finished, found, checked = notes(COMPLETED), [], 0
    for path, text, front in open_notes:
        if is_completed(front) or field(front, "suspected_done") == "true":
            continue
        checked += 1
        why = finished_twin(path, front, finished) or said_in_log(path, front)
        if not why or quoted(why).strip('"') == field(front, "suspected_done_dismissed"):
            continue
        found.append({"task_id": field(front, "task_id"), "title": path.stem, "evidence": why})
        if not a.dry_run:
            new = set_field(set_field(text, "suspected_done", "true"), "suspected_done_evidence", quoted(why))
            guarded_write(path, text, set_field(new, "suspected_done_at", quoted(stamp())))
    if a.json:
        print(json.dumps({"checked": checked, "flagged": found}, indent=1, ensure_ascii=False))
    else:
        for x in found:
            print(f"looks finished: {x['title']} ({x['task_id'] or 'no id'}): {x['evidence']}")
        print(f"checked {checked} active tasks, {len(found)} look finished" + (", nothing written" if a.dry_run else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
