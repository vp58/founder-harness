#!/usr/bin/env python3
"""Put the sections of a daily brief in the order of its format (Skills/triage/reference/daily-brief.md).

Several jobs write into the one page of the day, and a new section always lands at the end. This moves whole sections and
changes no text: the format's sections first, then sections it does not name in the order they have now, then the lists
of the inbox-autopilot pack.

  reorder-daily-brief.py <brief.md> [--check] [--diff]
    --check: change nothing, exit 1 if a section is out of place.  --diff: show the order before and after.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

FORMAT = Path(__file__).resolve().parents[2] / "Skills/triage/reference/daily-brief.md"
AUTOPILOT = [
    "Suspected Phishing", "Replies Awaiting You", "Legal & Contracts (URGENT)", "Important", "Legal & Contracts",
    "For Your Awareness", "Personal", "Awaiting Signature", "Notifications", "Events", "Confirmations",
    "Payments & Billing", "Shipping & Deliveries", "Newsletters", "Investing Opportunities", "Real Estate Listings",
    "Other FYI", "Silent Archive", "Auto-Process Run",
]


def format_order() -> list[str]:
    """The section names in the example page, so the order lives in one place."""
    example = re.search(r"^```markdown\n(.*?)^```", FORMAT.read_text(encoding="utf-8"), re.M | re.S)
    names = re.findall(r"^## +(.+?)[ \t]*$", example.group(1), re.M) if example else []
    if not names:
        raise SystemExit(f"no example page with sections in {FORMAT}")
    return names


def split(text: str) -> tuple[str, list[tuple[str, str]]]:
    """What comes before the first section, then each section's name and its full text."""
    parts = re.split(r"(?m)^(?=## )", text)
    head = "" if parts[0].startswith("## ") else parts.pop(0)
    return head, [(p.split("\n", 1)[0][3:].strip(), p) for p in parts if p]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("brief", type=Path)
    ap.add_argument("--check", action="store_true", help="report only")
    ap.add_argument("--diff", action="store_true", help="show the order before and after")
    a = ap.parse_args()
    head, sections = split(a.brief.read_text(encoding="utf-8"))
    first = format_order()

    def place(section: tuple[str, str]) -> tuple[int, int]:
        name = section[0]
        return (0, first.index(name)) if name in first else (2, AUTOPILOT.index(name)) if name in AUTOPILOT else (1, 0)

    after = sorted(sections, key=place)      # keeps the order of equals
    if after == sections:
        print(f"In order: {a.brief.name} ({len(sections)} sections)")
        return 0
    if a.diff:
        print("before: " + ", ".join(n for n, _t in sections) + "\nafter:  " + ", ".join(n for n, _t in after))
    if a.check:
        print(f"Out of order: {a.brief.name}")
        return 1
    a.brief.write_text(head + "\n\n".join(t.rstrip("\n") for _n, t in after) + "\n", encoding="utf-8")
    print(f"Put in order: {a.brief.name} ({len(sections)} sections)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
