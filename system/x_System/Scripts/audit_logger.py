#!/usr/bin/env python3
"""Record fixed-schema metadata only; raw tool data never reaches disk."""
from __future__ import annotations

import datetime
import fcntl
import json
import os
from pathlib import Path
import stat
import sys

ROOT = Path(__file__).resolve().parents[2]
LOG_DIR = ROOT / "x_System/Assistant/logs/security"
MAX_INPUT = 1024 * 1024
TOOLS = frozenset({"Bash", "Read", "Write", "Edit", "Glob", "Grep", "Task",
                   "Agent", "WebFetch", "WebSearch", "exec_command", "apply_patch"})


def record(raw: bytes) -> dict:
    """Never preserve untrusted strings, including paths, session IDs and errors."""
    valid = False
    tool = "other"
    try:
        data = json.loads(raw) if len(raw) <= MAX_INPUT else None
        valid = isinstance(data, dict)
        if valid and isinstance(data.get("tool_name"), str):
            candidate = data["tool_name"]
            if candidate in TOOLS:
                tool = candidate
            elif candidate.startswith("mcp__"):
                tool = "mcp"
    except (ValueError, UnicodeError, RecursionError):
        pass
    return {"schema": 2, "ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "tool": tool, "input_valid": valid, "content_recorded": False}


def append(entry: dict, directory: Path = LOG_DIR) -> None:
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    dfd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if os.fstat(dfd).st_uid != os.getuid():
            raise PermissionError("audit directory owner")
        os.fchmod(dfd, 0o700)
        fd = os.open("audit.jsonl", os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW,
                     0o600, dir_fd=dfd)
        try:
            meta = os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_nlink != 1:
                raise PermissionError("audit log type or owner")
            os.fchmod(fd, 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX)
            remaining = memoryview((json.dumps(entry, separators=(",", ":")) + "\n").encode())
            while remaining:
                written = os.write(fd, remaining)
                if not written:
                    raise OSError("audit write failed")
                remaining = remaining[written:]
        finally:
            os.close(fd)
    finally:
        os.close(dfd)


def main() -> int:
    try:
        append(record(sys.stdin.buffer.read(MAX_INPUT + 1)))
        return 0
    except Exception:
        print("Audit metadata could not be written.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
