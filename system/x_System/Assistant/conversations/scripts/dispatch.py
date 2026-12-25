#!/usr/bin/env python3
"""Synchronous state setup for a Discord #chat message.

Two modes:
  1. Top-level message: create a thread, create a conversation, append user turn
  2. Thread reply: look up the existing conversation, append user turn

Either way, this script handles only the deterministic state changes. It does
NOT spawn any Claude or Codex session. The caller (cx-chat) is expected to
follow up with an Agent (Task) subagent that performs the actual work using the
session_id and thread_id returned in this script's JSON output.

Output JSON (both modes):
    {
        "mode": "top-level" | "reply",
        "session_id": "<uuid>",
        "thread_id": "<discord_thread_id>",
        "channel_id": "<parent_channel_id>",
        "title": "<conversation title>",
        "convo_path": "<absolute path to active/<uuid>.md>",
        "is_new": true | false
    }

Usage:
    dispatch.py top-level \
        --channel-id <chat> --message-id <msg> --user "<username>" \
        --title "<short title>" --message "<body>"

    dispatch.py reply \
        --thread-id <thread> --message-id <msg> --user "<username>" \
        --message "<body>"
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

# Allow importing lib from the same directory.
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import lib  # noqa: E402

# Phase 0 idempotency ledger. ADDITIVE and fail-open: if the module or its DB is
# unavailable, dispatch.py behaves exactly as it did before (legacy path).
try:
    sys.path.insert(0, str(_HERE / "queue"))
    import idempotency as _idem  # noqa: E402
except Exception:  # pragma: no cover - defensive, keep live path alive
    _idem = None

VAULT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
# DISCORD_SCRIPTS is env-overridable ONLY for testing (inject fakes). Defaults
# to the real path so the live path is unchanged.
DISCORD_SCRIPTS = Path(
    os.environ.get("CX_CHAT_DISCORD_SCRIPTS",
                   str(VAULT / "x_System/Skills/utilities/api/discord-api/scripts"))
)
SEND = DISCORD_SCRIPTS / "send_message.py"
CREATE_THREAD = DISCORD_SCRIPTS / "create_thread.py"
REACT = DISCORD_SCRIPTS / "react.py"
CONVO_CLI = _HERE / "cli.py"


def _run(cmd: list[str], check: bool = True, timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=check, timeout=timeout)


def create_thread_in_chat(channel_id: str, message_id: str, name: str) -> str:
    res = _run(["python3", str(CREATE_THREAD),
                "--channel-id", channel_id,
                "--message-id", message_id,
                "--name", name[:100]])
    data = json.loads(res.stdout.strip().splitlines()[-1])
    return data["id"]


def react_eyes(channel_id: str, message_id: str) -> None:
    """Best-effort eyes reaction. Doesn't fail the dispatch if Discord rejects."""
    try:
        _run(["python3", str(REACT),
              "--channel-id", channel_id,
              "--message-id", message_id,
              "--emoji", "eyes"], check=False)
    except Exception:
        pass


def append_turn(session_id: str, speaker: str, text: str) -> None:
    _run(["python3", str(CONVO_CLI), "append-turn", session_id,
          "--speaker", speaker, "--text", text])


def thread_lookup(thread_id: str) -> str | None:
    res = _run(["python3", str(CONVO_CLI), "thread-lookup", thread_id], check=False)
    if res.returncode != 0:
        return None
    return res.stdout.strip() or None


def create_convo(title: str, thread_id: str, session_id: str) -> None:
    _run(["python3", str(CONVO_CLI), "new",
          "--title", title,
          "--thread-id", thread_id,
          "--session-id", session_id])


# ----- top-level command -----

def cmd_top_level(args: argparse.Namespace) -> int:
    # Idempotency guard (Phase 0): if this exact message_id was already
    # dispatched, replay the SAME JSON and exit 0. No second thread, no second
    # transcript append, no second eye reaction.
    if _idem is not None:
        prior = _idem.lookup(args.message_id)
        if prior is not None:
            print(json.dumps(prior))
            return 0

    session_id = str(uuid.uuid4())

    # 1. Create the Discord thread off the user's message.
    thread_id = create_thread_in_chat(args.channel_id, args.message_id, args.title)

    # 2. Create the vault conversation file.
    create_convo(args.title, thread_id, session_id)

    # 3. Append the user's first turn to the transcript.
    append_turn(session_id, "user", args.message)

    # 4. Eyes reaction on the original message.
    react_eyes(args.channel_id, args.message_id)

    convo_path = VAULT / f"x_System/Assistant/conversations/active/{session_id}.md"
    result = {
        "mode": "top-level",
        "session_id": session_id,
        "thread_id": thread_id,
        "channel_id": args.channel_id,
        "title": args.title,
        "convo_path": str(convo_path),
        "is_new": True,
    }
    if _idem is not None:
        _idem.record(args.message_id, "top-level", result)
    print(json.dumps(result))
    return 0


# ----- reply command -----

def cmd_reply(args: argparse.Namespace) -> int:
    # Idempotency guard (Phase 0): a repeated reply message_id must NOT append
    # the user's turn a second time or re-ack. Replay the stored JSON.
    if _idem is not None:
        prior = _idem.lookup(args.message_id)
        if prior is not None:
            print(json.dumps(prior))
            return 0

    session_id = thread_lookup(args.thread_id)
    if not session_id:
        print(json.dumps({"error": f"no conversation registered for thread {args.thread_id}"}),
              file=sys.stderr)
        return 2

    # 1. Append user's turn.
    append_turn(session_id, "user", args.message)

    # 2. Eyes reaction on the user's message (in the thread).
    react_eyes(args.thread_id, args.message_id)

    # 3. Load metadata for the caller.
    fm, _, path = lib.load_conversation(session_id)
    result = {
        "mode": "reply",
        "session_id": session_id,
        "thread_id": args.thread_id,
        "channel_id": fm.get("discord_channel_id"),
        "title": fm.get("title", "(untitled)"),
        "convo_path": str(path),
        "is_new": False,
    }
    if _idem is not None:
        _idem.record(args.message_id, "reply", result)
    print(json.dumps(result))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="dispatch")
    sub = p.add_subparsers(dest="cmd", required=True)

    tl = sub.add_parser("top-level", help="Top-level message in #chat")
    tl.add_argument("--channel-id", required=True, help="#chat channel id (parent)")
    tl.add_argument("--message-id", required=True, help="The user's message id (thread anchor)")
    tl.add_argument("--user", default="owner", help="Posting username")
    tl.add_argument("--title", required=True, help="Short title for the new thread/conversation")
    tl.add_argument("--message", required=True, help="User's full message body")
    tl.set_defaults(func=cmd_top_level)

    rp = sub.add_parser("reply", help="Reply in an existing thread")
    rp.add_argument("--thread-id", required=True)
    rp.add_argument("--message-id", required=True, help="The user's reply message id")
    rp.add_argument("--user", default="owner")
    rp.add_argument("--message", required=True)
    rp.set_defaults(func=cmd_reply)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
