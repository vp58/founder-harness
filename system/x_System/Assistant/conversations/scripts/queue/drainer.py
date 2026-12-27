#!/usr/bin/env python3
"""Drainer support for the cx-chat orchestrator (Council plan, Phase 2).

The LLM listener is demoted to a pure queue DRAINER. Per claimed row its only
reasoning job is: generate a 4-7 word title for a NEW top-level (classification
is a deterministic registry lookup, not reasoning). Everything else, claim,
dispatch, ordering, replay, is deterministic code here.

This module provides the deterministic half so the listener prompt shrinks to
"call drain_one, if it hands you a row needing a title, supply one, call
dispatch_claimed". It does NOT spawn the worker subagent itself (that is the
listener's Agent-tool call, which only the listener context can make).

STAGING: like intake, this is built and tested but not auto-cut-over, because
the drainer must be driven by the listener turn loop (or a coordinated process)
to pick up rows intake recorded. The legacy "listener calls dispatch.py
directly" path keeps working unchanged until that cutover.

drain flow per row:
    claim_next()                 -> atomic, per-thread-ordered
    classify_row()               -> 'reply' if thread owned, else 'top-level'
    (listener supplies title if top-level and none stored)
    dispatch.py (idempotent)     -> binds thread + session, appends transcript
    mark_dispatched()
    (listener spawns worker, then mark_spawned / mark_done)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import mq  # noqa: E402

SCRIPTS = _HERE.parent
DISPATCH = SCRIPTS / "dispatch.py"
CONVO_CLI = SCRIPTS / "cli.py"

DISCORD_CHAT_CHANNEL = "100000000004857199"
DELIVERED_RELEASE_SECONDS = 60


def classify_row(row: Any) -> str:
    """Deterministic classification: top-level vs reply. A registry lookup, not
    reasoning. If the chat_id is the #chat channel itself, it is a top-level
    post; otherwise if the thread is owned (registered) it is a reply."""
    chat_id = str(row["chat_id"])
    if chat_id == DISCORD_CHAT_CHANNEL:
        return "top-level"
    # Owned thread?
    res = subprocess.run(
        ["python3", str(CONVO_CLI), "thread-lookup", chat_id],
        capture_output=True, text=True, check=False, timeout=20,
    )
    if res.returncode == 0 and res.stdout.strip():
        return "reply"
    # Unknown thread: not ours. Caller should skip / dead-letter.
    return "unowned"


def dispatch_claimed(
    conn: Any,
    row: Any,
    *,
    title: Optional[str] = None,
) -> dict[str, Any]:
    """Run the (idempotent) dispatch.py for a claimed row and mark it dispatched.

    For a top-level row a title is required (use the stored one, else the passed
    one). Returns the parsed dispatch JSON. On dispatch failure, re-arms the row
    (release_claim) and raises so the caller can retry/alert.
    """
    kind = classify_row(row)
    if kind == "unowned":
        mq.mark_errored(conn, row["message_id"], "unowned thread, not dispatched")
        raise RuntimeError(f"unowned thread {row['chat_id']}")

    if kind == "top-level":
        the_title = row["title"] or title
        if not the_title:
            raise ValueError("top-level row needs a title before dispatch")
        cmd = [
            "python3", str(DISPATCH), "top-level",
            "--channel-id", str(row["chat_id"]),
            "--message-id", str(row["message_id"]),
            "--user", str(row["user"] or "owner"),
            "--title", the_title,
            "--message", str(row["body"]),
        ]
    else:  # reply
        cmd = [
            "python3", str(DISPATCH), "reply",
            "--thread-id", str(row["chat_id"]),
            "--message-id", str(row["message_id"]),
            "--user", str(row["user"] or "owner"),
            "--message", str(row["body"]),
        ]

    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=120)
    if res.returncode != 0:
        mq.release_claim(conn, row["message_id"])
        raise RuntimeError(f"dispatch.py failed rc={res.returncode}: {res.stderr.strip()}")

    data = json.loads(res.stdout.strip().splitlines()[-1])
    mq.mark_dispatched(
        conn, row["message_id"],
        session_id=data["session_id"], thread_id=data["thread_id"],
    )
    return data


def drain_one(conn: Any) -> Optional[dict[str, Any]]:
    """Claim and return the next ready row for the listener to title+spawn.

    Returns a dict with the row fields and its classification, or None if the
    queue has nothing claimable. The listener then supplies a title (if
    top-level and needed) and calls dispatch_claimed + spawns the worker.
    """
    # Release lanes whose worker already delivered. Workers never
    # call mark-done, so a delivered 'spawned' row can hold its thread lane until the
    # monitor's 2h reaper. The delivery proof (transcript's last turn is the
    # claude reply) is the same one reap_spawned uses; only the age floor is
    # short. A row whose worker has not replied yet is never touched.
    try:
        mq.reap_spawned(conn, ceiling_seconds=DELIVERED_RELEASE_SECONDS)
    except Exception as e:  # never let the release step block a claim
        print(f"reap_spawned (fast release) failed: {e}", file=sys.stderr)
    row = mq.claim_next(conn)
    if row is None:
        return None
    kind = classify_row(row)
    return {
        "message_id": row["message_id"],
        "chat_id": row["chat_id"],
        "user": row["user"],
        "body": row["body"],
        "kind": kind,
        "stored_title": row["title"],
        "needs_title": kind == "top-level" and not row["title"],
    }


def claim_message(conn: Any, message_id: str) -> Optional[Any]:
    """Claim one named row for a deterministic caller.

    Use when the caller
    posted its own message, enqueued it with intake, and now dispatches that
    exact row without waiting for the listener to wake. Same fast release of
    delivered lanes as drain_one, then mq.claim_specific. Returns the claimed
    row, or None when the thread is busy or the row is already taken; the row
    then stays 'received' and the listener's own drain-one takes it in order.
    """
    try:
        mq.reap_spawned(conn, ceiling_seconds=DELIVERED_RELEASE_SECONDS)
    except Exception as e:  # never let the release step block a claim
        print(f"reap_spawned (fast release) failed: {e}", file=sys.stderr)
    return mq.claim_specific(conn, message_id)


def mark_spawned(conn: Any, message_id: str) -> None:
    """Record that the worker subagent was launched for this row."""
    mq.mark_spawned(conn, message_id)


def mark_done(conn: Any, message_id: str) -> None:
    """Record that the worker finished this row (terminal)."""
    mq.mark_done(conn, message_id)


def mark_errored(conn: Any, message_id: str, error: str) -> None:
    """Dead-letter this row with an error (terminal)."""
    mq.mark_errored(conn, message_id, error)


def worker_live(row: Any) -> bool:
    """A recorded worker is still running this row's message. A
    dead listener restarts beside live workers, so it must not redo their messages."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import dispatch_headless
    ids = {str(row[k]) for k in ("thread_id", "session_id") if row[k]}
    # Only a worker started after this message was dispatched can hold it. An older
    # one never saw it and must not block a follow-up.
    since = float(row["dispatched_at"] or 0) - 1
    return any(ids & {str(w.get("thread_id")), str(w.get("session_id"))}
               and float(w.get("started_epoch") or time.time()) >= since
               for w in dispatch_headless.live_workers())


def startup_replay(conn: Any) -> dict[str, Any]:
    """On drainer/listener startup: re-arm stale claims and report what is left
    to replay so a crash mid-burst loses nothing.

    Returns {"rearmed": [ids], "pending": [{message_id,state,chat_id,worker_live}...]}.
    """
    rearmed = mq.recover_stale(conn)
    rearmed += mq.requeue_unlaunched(conn, min_age=60)
    pend = mq.pending(conn)
    return {
        "rearmed": rearmed,
        "pending": [
            {"message_id": r["message_id"], "state": r["state"],
             "chat_id": r["chat_id"], "worker_live": worker_live(r)}
            for r in pend
        ],
    }


# --- thin CLI so the listener / cron can drive it without importing Python ---

def _main(argv: list[str]) -> int:
    import argparse
    p = argparse.ArgumentParser(prog="drainer")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("drain-one")
    sub.add_parser("replay")
    sub.add_parser("metrics")
    cm = sub.add_parser(
        "claim-message",
        help="claim one named row for a deterministic caller")
    cm.add_argument("--message-id", required=True)
    dd = sub.add_parser("dispatch-claimed")
    dd.add_argument("--message-id", required=True)
    dd.add_argument("--title", default=None)
    for verb in ("spawned", "done"):
        s = sub.add_parser(f"mark-{verb}")
        s.add_argument("--message-id", required=True)
    me = sub.add_parser("mark-errored")
    me.add_argument("--message-id", required=True)
    me.add_argument("--error", required=True)
    rq = sub.add_parser(
        "requeue",
        help="worker died (restart/reboot): put the row back to 'received' so "
             "drain-one re-dispatches it. Never use mark-errored for this.")
    rq.add_argument("--message-id", required=True)
    rq.add_argument("--reason", default="")
    args = p.parse_args(argv)

    conn = mq.connect()
    try:
        if args.cmd == "drain-one":
            print(json.dumps(drain_one(conn)))
        elif args.cmd == "replay":
            print(json.dumps(startup_replay(conn)))
        elif args.cmd == "metrics":
            print(json.dumps(mq.metrics(conn)))
        elif args.cmd == "claim-message":
            row = claim_message(conn, args.message_id)
            print(json.dumps(None if row is None else {
                "message_id": row["message_id"], "chat_id": row["chat_id"],
                "kind": classify_row(row), "stored_title": row["title"]}))
        elif args.cmd == "dispatch-claimed":
            row = mq.get(conn, args.message_id)
            if row is None:
                print(json.dumps({"error": "no such message"}), file=sys.stderr)
                return 2
            print(json.dumps(dispatch_claimed(conn, row, title=args.title)))
        elif args.cmd == "mark-spawned":
            mq.mark_spawned(conn, args.message_id)
            print(json.dumps({"ok": True}))
        elif args.cmd == "mark-done":
            mq.mark_done(conn, args.message_id)
            print(json.dumps({"ok": True}))
        elif args.cmd == "mark-errored":
            mq.mark_errored(conn, args.message_id, args.error)
            print(json.dumps({"ok": True}))
        elif args.cmd == "requeue":
            row = mq.get(conn, args.message_id)
            if row is not None and worker_live(row):
                print(json.dumps({"ok": False, "reason": "a live worker is on this thread; "
                                  "leave it, the thread guard restarts it if it dies"}))
                return 0
            moved = mq.requeue(conn, args.message_id, args.reason)
            print(json.dumps({"ok": moved}))
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
