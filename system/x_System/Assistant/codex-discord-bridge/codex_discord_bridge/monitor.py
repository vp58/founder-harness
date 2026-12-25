from __future__ import annotations

import argparse
import sqlite3
import textwrap
import time
from datetime import datetime
from pathlib import Path

from .config import Config


def _compact(text: str, limit: int = 1200) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) > limit:
        cleaned = cleaned[: limit - 1] + "…"
    return textwrap.fill(cleaned, width=110, subsequent_indent="    ")


def render(path: Path) -> str:
    if not path.exists():
        return "Codex Discord #chatgpt monitor\n\nWaiting for the private job ledger to be created."
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=15)
    db.execute("PRAGMA busy_timeout=15000")
    try:
        jobs = db.execute(
            "SELECT event_id,channel_id,state,content,updated_at,result_message_id "
            "FROM jobs ORDER BY updated_at DESC,event_id DESC LIMIT 12"
        ).fetchall()
        deliveries = {
            row[0]: row[1]
            for row in db.execute(
                "SELECT event_id,COUNT(*) FROM deliveries WHERE state='sent' GROUP BY event_id"
            )
        }
        manifests = {
            row[0]: (row[1], row[2])
            for row in db.execute(
                "SELECT event_id,state,chunk_count FROM delivery_manifests"
            )
        }
    finally:
        db.close()

    lines = [
        "Codex Discord #chatgpt monitor (local Mac only)",
        "The LaunchAgent runs the bridge. This tmux window is observation only.",
        f"Updated {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}",
        "",
    ]
    if not jobs:
        lines.append("No jobs recorded yet.")
        return "\n".join(lines)
    for event_id, channel_id, state, content, updated_at, result_message_id in jobs:
        timestamp = datetime.fromtimestamp(updated_at).astimezone().strftime("%m-%d %H:%M:%S")
        manifest_state, expected_chunks = manifests.get(event_id, ("none", 0))
        sent_chunks = deliveries.get(event_id, 0)
        lines.append(
            f"[{timestamp}] {state.upper():9} event={event_id} source={channel_id} "
            f"output={manifest_state}:{sent_chunks}/{expected_chunks} result={result_message_id or '-'}"
        )
        lines.append(f"    Owner: {_compact(content)}")
        lines.append("")
    return "\n".join(lines).rstrip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only local monitor for the Codex Discord bridge")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    path = Config("1", "1", "1", "1", "1").state_dir / "jobs.sqlite3"
    while True:
        output = render(path)
        if args.once:
            print(output)
            return
        print("\033[2J\033[H" + output, end="", flush=True)
        time.sleep(1)


if __name__ == "__main__":
    main()
