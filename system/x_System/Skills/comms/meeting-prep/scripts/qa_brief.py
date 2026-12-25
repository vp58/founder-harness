#!/usr/bin/env python3
"""qa_brief.py: on-demand QA for meeting-prep briefs (no cron). Validates a
brief note (or all of today's briefs) against a checklist and stamps a QA audit
block. Read-only except for the QA stamp it appends to the note.

Checklist:
  1 Meeting Context present (non-empty)
  2 Last Meeting Recap present (not just the placeholder)
  3 Open Action Items present (not just placeholder)
  4 Attendee Dossiers present (not just placeholder)
  5 Suggested Agenda has 3+ items
  6 System Coverage table present
  7 Blocked/unavailable systems are explicitly labeled
  8 Sources section present

Usage:
  qa_brief.py <path-to-brief.md>
  qa_brief.py today        # all Inbox/Meeting Prep - * - YYYY-MM-DD.md for today
"""

import re
import sys
from datetime import datetime
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
INBOX = VAULT / "Inbox"

PLACEHOLDERS = [
    "To be synthesized", "Pull from meeting-followup open loops",
    "What must be resolved", "Smart questions / talking points",
]


def section(text, header):
    m = re.search(rf"^##+\s*{re.escape(header)}\s*$(.*?)(?=^##\s|\Z)",
                  text, re.M | re.S)
    return (m.group(1).strip() if m else "")


def is_placeholder(body):
    if not body:
        return True
    return any(p in body for p in PLACEHOLDERS) and len(body) < 240


def qa_one(path):
    text = path.read_text()
    checks = []

    ctx = section(text, "Meeting Context")
    checks.append(("Meeting Context present", bool(ctx)))

    recap = section(text, "Last Meeting Recap")
    checks.append(("Last Meeting Recap synthesized", not is_placeholder(recap)))

    actions = section(text, "Open Action Items")
    checks.append(("Open Action Items pulled", not is_placeholder(actions)))

    dossiers = section(text, "Attendee Dossiers")
    checks.append(("Attendee Dossiers populated", not is_placeholder(dossiers)))

    agenda = section(text, "Suggested Agenda")
    items = len(re.findall(r"^\s*\d+\.\s+\S", agenda, re.M))
    checks.append(("Agenda has 3+ items", items >= 3))

    cov = section(text, "System Coverage")
    checks.append(("System Coverage table present", "| System |" in cov or "|--------|" in cov))

    # blocked systems labeled
    has_unavail = "UNAVAILABLE" in cov or "needs creds" in cov.lower()
    needs_line = re.search(r"Systems needing creds.*?:\s*(.+)", cov)
    labeled = (not has_unavail) or bool(needs_line)
    checks.append(("Blocked systems labeled", labeled))

    src = section(text, "Sources")
    checks.append(("Sources section present", bool(src) or "## Sources" in text))

    passed = sum(1 for _, ok in checks if ok)
    total = len(checks)

    stamp_ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    rows = "\n".join(f"| {name} | {'PASS' if ok else 'FAIL'} |"
                     for name, ok in checks)
    stamp = (f"\n\n## QA Audit\n\n"
             f"**QA run**: {stamp_ts}\n"
             f"**Result**: {passed}/{total} passed\n\n"
             f"| Check | Status |\n|-------|--------|\n{rows}\n")

    # remove any prior QA Audit block, then append fresh
    text = re.sub(r"\n## QA Audit\n.*?(?=\n## |\Z)", "\n", text, flags=re.S)
    if not text.endswith("\n"):
        text += "\n"
    text = text.rstrip() + stamp + "\n[[Work]]\n"
    # avoid duplicate [[Work]] trailer
    text = re.sub(r"(\[\[Work\]\]\s*){2,}\s*$", "[[Work]]\n", text)
    path.write_text(text)

    return passed, total, checks


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "today"
    if arg == "today":
        today = datetime.now().strftime("%Y-%m-%d")
        targets = sorted(INBOX.glob(f"Meeting Prep - * - {today}.md"))
    else:
        targets = [Path(arg)]
    if not targets:
        print("No meeting-prep briefs found to QA.")
        return
    for t in targets:
        if not t.exists():
            print(f"NOT FOUND: {t}")
            continue
        passed, total, checks = qa_one(t)
        print(f"{t.name}: {passed}/{total}")
        for name, ok in checks:
            if not ok:
                print(f"   FAIL: {name}")


if __name__ == "__main__":
    main()
