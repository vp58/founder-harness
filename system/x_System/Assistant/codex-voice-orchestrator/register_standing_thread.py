#!/usr/bin/env python3
"""Register the standing "Codex Voice" conversation/thread (one-time setup).

The Codex voice orchestrator routes every spoken intent as a REPLY into ONE
standing Discord thread, so voice-origin work shares a single unified
conversation with the rest of Harness (same queue, same transcript store) while
the voice and Discord orchestrators stay two separate processes.

A voice-origin queue row has a synthetic id and cannot open a fresh Discord
thread on its own. So the standing thread must be a REAL, owned Discord thread,
registered once here. After that, inject.py routes voice intents into it and the
existing dispatch.py reply path handles them unchanged.

This script:
    1. Registers a conversation/session bound to the given real Discord thread id
       (via the shared conversations lib: lib.create_conversation, which reuses
       the same registry/by_thread map the Discord listener uses). Idempotent: if
       the thread already maps to a session, that session is reused.
    2. Writes standing_thread.json next to this file so inject.py and drain_voice.py
       can find the standing thread + session.

It performs NO Discord write. It does not create the thread. Creating the real
Discord thread is the one manual hookup step (see README.md). Pass its id here.

Usage:
    # after creating a real #chat thread named "Codex Voice" and copying its id:
    python3 register_standing_thread.py --thread-id 1530XXXXXXXXXXXXX

    # inspect the current standing config:
    python3 register_standing_thread.py --show
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

_HERE = Path(__file__).resolve().parent
SCRIPTS = _HERE.parent / "conversations" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import lib  # noqa: E402

STANDING_CONFIG = Path(
    os.environ.get("CODEX_VOICE_STANDING_CONFIG", str(_HERE / "standing_thread.json"))
)

CHAT_CHANNEL = "100000000004857199"


def show() -> int:
    if STANDING_CONFIG.exists():
        print(STANDING_CONFIG.read_text().rstrip())
        return 0
    print("(no standing Codex Voice thread registered yet)")
    return 1


def register(thread_id: str, session_id: str | None, title: str) -> dict:
    # Reuse an existing session if this thread is already owned.
    existing = lib.thread_to_session(thread_id)
    if existing:
        sid = existing
        created = False
    else:
        sid = session_id or str(uuid.uuid4())
        lib.create_conversation(
            title=title,
            thread_id=thread_id,
            channel_id=CHAT_CHANNEL,
            tags=["codex-voice", "standing-thread"],
            session_id=sid,
        )
        created = True

    config = {
        "thread_id": str(thread_id),
        "session_id": sid,
        "title": title,
        "channel_id": CHAT_CHANNEL,
        "registered_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "note": "Standing Codex Voice thread. inject.py routes voice intents here as replies.",
    }
    STANDING_CONFIG.write_text(json.dumps(config, indent=2) + "\n")
    config["_session_created"] = created
    return config


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="register_standing_thread", description=__doc__)
    p.add_argument("--thread-id", default=None, help="Real, owned Discord thread id to bind the standing Codex Voice conversation to.")
    p.add_argument("--session-id", default=None, help="Force a specific session UUID (optional).")
    p.add_argument("--title", default="Codex Voice", help="Conversation title (default: Codex Voice).")
    p.add_argument("--show", action="store_true", help="Print the current standing config and exit.")
    args = p.parse_args(argv)

    if args.show:
        return show()
    if not args.thread_id:
        print("error: --thread-id is required (the real Discord thread id). See README.md.", file=sys.stderr)
        return 2

    config = register(args.thread_id, args.session_id, args.title)
    print(json.dumps(config, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
