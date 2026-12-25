#!/usr/bin/env python3
"""Check the shape of one daily brief: python3 validate_daily_brief.py "Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md"

It finds a missing main result, a section that is there twice, items without a link, unfilled gaps and too many moves.
It cannot tell whether something is true. Exit 0: fine. Exit 1: something to fix. Exit 2: no such file.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

LINKED = {"Exceptions", "Needs you", "Prepared for you", "Waiting on others"}
MOVES = {"Today", "Needs you"}
LINK = re.compile(r"\[[^\]]+\]\([^)\s]+(?:\s[^)]*)?\)|\[\[[^\]]+\]\]|https?://\S+")
GAP = re.compile(r"<(?!https?://|/?(?:br|details|summary|u|b|i|sub|sup)\b)[a-z][^<>\n@]{2,60}>|\bTODO\b|\bTBD\b|\bYYYY-MM-DD\b", re.I)


def items(body: str) -> list[tuple[int, str]]:
    """Each top-level list item with its indented lines, and where it starts."""
    found: list[tuple[int, str]] = []
    for n, line in enumerate(body.splitlines()):
        if re.match(r"(?:[-*]|\d+\.)\s+\S", line):
            found.append((n, line))
        elif found and re.match(r"\s+\S", line):
            found[-1] = (found[-1][0], found[-1][1] + "\n" + line)
    return found


def main_result(text: str) -> str:
    """The day's one result with its reason, or nothing when the page does not have it yet."""
    today = re.search(r"^## +Today[ \t]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    line = re.search(r"^\W*Today\W+(.+)$", today.group(1), re.M) if today else None
    return line.group(1).replace("**", "").strip() if line else ""


def problems(text: str) -> list[str]:
    out, sections = [], []
    heads = list(re.finditer(r"^## +(.+?)[ \t]*$", text, re.M))
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        sections.append((m.group(1), text[:m.end()].count("\n") + 1, text[m.end():end]))
    names = [name for name, _line, _body in sections]
    for name in sorted({n for n in names if names.count(n) > 1}):
        out.append(f"the section '{name}' is there {names.count(name)} times: join them")
    if len(re.findall(r"^# +Daily Brief", text, re.M)) > 1:
        out.append("two briefs in one file: join them")
    main = main_result(text)
    quiet = any(name == "Today" and re.search(r"^\W*Nothing needs you\b", body, re.M) for name, _line, body in sections)
    if not main and quiet:
        pass      # a quiet day has no main result, and nobody should make one up
    elif not main:
        out.append("no main result: the section 'Today' needs a line 'Today: ..., because ...'")
    elif "because" not in main.lower():
        out.append("the main result does not say why it matters: '..., because ...'")
    moves = 1 if main else 0
    for name, line, body in sections:
        for n, item in items(body):
            if name in MOVES:
                moves += 1
            if name in LINKED and not LINK.search(item):
                out.append(f"line {line + n}: no link to the source: {item.strip()[:70]}")
    if moves > 3:
        out.append(f"{moves} moves in 'Today' and 'Needs you': three at most, the rest stays in the task list")
    for n, line in enumerate(text.splitlines(), 1):
        gap = GAP.search(line)
        if gap:
            out.append(f"line {n}: a gap nobody filled: {gap.group(0)}")
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    path = Path(argv[0])
    if not path.is_file():
        print(f"no brief at {path}", file=sys.stderr)
        return 2
    found = problems(path.read_text(encoding="utf-8"))
    for p in found:
        print("- " + p)
    print("The brief is fine." if not found else f"{len(found)} to fix")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
