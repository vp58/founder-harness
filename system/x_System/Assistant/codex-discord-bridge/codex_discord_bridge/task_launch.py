"""One-time authorization for Task Helper seeded ChatGPT conversations."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

ROOT = Path("__HARNESS_HOME__/x_System/Assistant/task-session-launches")
LAUNCHER_BOT_ID = "100000000003999820"
MARKER_RE = re.compile(r"^\[TASK SESSION ([a-f0-9]{24})\]")


def consume(data: dict, *, expected_guild_id: str, expected_channel_id: str) -> bool:
    """Return True only for an exact, unexpired, unused ChatGPT launch."""
    content = str(data.get("content", ""))
    match = MARKER_RE.match(content)
    if not match:
        return False
    author = data.get("author") or {}
    if str(author.get("id", "")) != LAUNCHER_BOT_ID or not author.get("bot"):
        return False
    src = ROOT / "pending" / f"{match.group(1)}.json"
    try:
        manifest = json.loads(src.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return False
    checks = (
        str(data.get("id", "")).isdecimal(),
        str(data.get("guild_id", "")) == expected_guild_id,
        str(data.get("channel_id", "")) == expected_channel_id,
        int(data.get("type", 0)) in {0, 19},
        data.get("webhook_id") is None,
        manifest.get("guild_id") == expected_guild_id,
        manifest.get("provider") == "chatgpt",
        manifest.get("channel_id") == expected_channel_id,
        manifest.get("author_id") == LAUNCHER_BOT_ID,
        int(manifest.get("expires_at", 0)) >= int(time.time()),
        manifest.get("content_sha256") == hashlib.sha256(content.encode()).hexdigest(),
    )
    if not all(checks):
        return False
    used = ROOT / "consumed"
    used.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.replace(src, used / src.name)
    except OSError:
        return False
    return True
