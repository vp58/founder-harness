#!/usr/bin/env python3
"""Upsert a level-2 markdown section in a daily brief file.

Usage:
  python3 upsert_daily_brief_section.py <brief_path> --heading "## Section" --content-file /tmp/body.md
  echo "line" | python3 upsert_daily_brief_section.py <brief_path> --heading "## Section"

Behavior:
- If the section exists, replace only that section body.
- If it does not exist, append it to the end of the document.
- Prevent duplicate section headings by operating on the first exact heading match.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


def find_section_bounds(lines: list[str], heading: str) -> tuple[int, int] | None:
    start = None
    for i, line in enumerate(lines):
        if line.rstrip("\n") == heading:
            start = i
            break
    if start is None:
        return None

    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("## "):
            end = j
            break
    return start, end


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("brief_path", type=Path)
    parser.add_argument("--heading", required=True, help='Exact level-2 heading, e.g. "## Metrics"')
    parser.add_argument("--content-file", type=Path, default=None)
    args = parser.parse_args()

    if not args.heading.startswith("## "):
        raise SystemExit("Heading must be a level-2 heading starting with '## '")

    if args.content_file:
        content = args.content_file.read_text()
    else:
        content = sys.stdin.read()

    content = content.strip("\n")

    text = args.brief_path.read_text() if args.brief_path.exists() else ""
    lines = text.splitlines(keepends=True)

    new_section = [args.heading + "\n", "\n"]
    if content:
        new_section.extend([line + "\n" for line in content.split("\n")])
    else:
        new_section.append("_None_\n")
    new_section.append("\n")

    bounds = find_section_bounds(lines, args.heading)
    if bounds is None:
        if lines and not lines[-1].endswith("\n"):
            lines[-1] += "\n"
        if lines and lines[-1].strip():
            lines.append("\n")
        lines.extend(new_section)
    else:
        start, end = bounds
        lines = lines[:start] + new_section + lines[end:]

    args.brief_path.write_text("".join(lines).rstrip() + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
