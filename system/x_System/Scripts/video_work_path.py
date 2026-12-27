#!/usr/bin/env python3
"""Canonical local paths for video work.

Keep videos out of x_System/Attachments. If that folder syncs through iCloud,
large files can fill storage on synced devices. Video work
lives in ~/VideoWork on the rendering computer, outside iCloud and git:

  ~/VideoWork/scratch/<job>/   raw takes, intermediate renders, frames, audio
                               stems. Nothing deletes them by itself. After 14
                               days disk_watchdog.py lists the ones made here,
                               and disk_watchdog.py --clean asks before it
                               deletes. A .keep file keeps a folder off the list.
  ~/VideoWork/masters/<job>/   finished masters and Discord copies. The durable
                               home is Google Drive (video-lab-catalog.md step
                               1); this is the local copy for QA and posting.

Code-render projects keep their sources in videos/<project>/ (git) and may keep
their renders/ there too (gitignored, local to the rendering computer). Either way, nothing
video-sized is written into x_System/Attachments.

Usage:
  video_work_path.py scratch <job>       print (and create) the scratch dir
  video_work_path.py master <job>        print (and create) the masters dir
  video_work_path.py check <path>        exit 1 if the path is inside iCloud
Python:
  from video_work_path import scratch_dir, master_dir, assert_not_icloud
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path.home() / "VideoWork"
ICLOUD_MARKERS = ("Mobile Documents", "com~apple~CloudDocs", "x_System/Attachments")


def _job(job: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", job.strip()).strip("-.")
    if not slug:
        raise ValueError("job name is empty")
    return slug


def assert_not_icloud(path: str | Path) -> Path:
    p = Path(path).expanduser()
    resolved = str(p.resolve()) if p.exists() else str(p)
    for m in ICLOUD_MARKERS:
        if m in str(p) or m in resolved:
            raise ValueError(f"video output must not go to iCloud ({p}); use ~/VideoWork")
    return p


def scratch_dir(job: str) -> Path:
    d = ROOT / "scratch" / _job(job)
    d.parent.mkdir(parents=True, exist_ok=True)
    try:
        d.mkdir()
    except FileExistsError:      # it was there already, so it may be yours: it is never marked and never cleaned
        return d
    (d / ".made-by-harness").write_text(f"made by video_work_path.py: {d}\n", encoding="utf-8")
    return d


def master_dir(job: str) -> Path:
    d = ROOT / "masters" / _job(job)
    d.mkdir(parents=True, exist_ok=True)
    return d


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in {"scratch", "master", "check"}:
        print(__doc__)
        return 2
    kind, arg = argv
    if kind == "check":
        try:
            print(assert_not_icloud(arg))
            return 0
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
    print(scratch_dir(arg) if kind == "scratch" else master_dir(arg))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
