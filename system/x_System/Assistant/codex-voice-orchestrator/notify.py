#!/usr/bin/env python3
"""Notification + listener-wake for Discord-routed Codex Voice intents.

THE BUG THIS FIXES
------------------
The cx-chat Discord listener is an event-driven Claude Code session: it only
acts when a Discord message arrives. A voice intent injected straight into the
shared SQLite queue (a `received` row with a synthetic `voice-...` id) generates
NO Discord event, so the listener never wakes to drain it. It sits until an
unrelated Discord message happens to arrive. Without an explicit wake event,
voice intents can accumulate indefinitely.

WHAT THIS DOES
--------------
For every Discord-routed voice row still waiting in the shared queue (state
`received`, kind reply/top-level, id `voice-...`), it posts ONE concise nudge
into the standing Codex Voice thread (or #chat if no standing thread is
registered) via the shared discord-api `send_message.py`. That single post does
double duty:

  1. NOTIFICATION: Owner sees, in a channel they watch, that voice work is
     queued and what it is.
  2. WAKE: the post is a real Discord event in a channel/thread the live cx-chat
     listener owns, so the listener wakes and runs its normal drain loop, which
     claims and dispatches the waiting `voice-...` rows (per-lane ordered,
     idempotent). No more waiting on an unrelated message.

It is idempotent: an additive `voice_notifications` table in the same DB records
which message_ids were already nudged, so re-running never double-posts.

SECURITY POSTURE
----------------
This is a CLAUDE-SIDE component (run in a worker environment where the full hook layer is
live), NOT part of the thin Codex injector. It posts only an informational nudge
into Owner's OWN control channel (never a third-party Gmail/Slack/LinkedIn send),
and it never spawns a worker or performs a gated write. Actual work still runs
through the hook-enforced Claude worker path with the `send sha:` approval gate.
`--dry-run` builds and prints the nudge and the target without sending.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
QUEUE_DIR = _HERE.parent / "conversations" / "scripts" / "queue"
sys.path.insert(0, str(QUEUE_DIR))
sys.path.insert(0, str(_HERE))
import mq  # noqa: E402
import voice_session  # noqa: E402  (local lane id; those rows are drained by drain_voice, not notified)

VAULT_ROOT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
# DISCORD_SCRIPTS is env-overridable ONLY for testing (inject fakes), matching
# dispatch.py and intake.py. Defaults to the real path so live behaviour is
# unchanged; without this seam the notifier could not be regression-tested.
DISCORD_SCRIPTS = Path(
    os.environ.get("CX_CHAT_DISCORD_SCRIPTS",
                   str(VAULT_ROOT / "x_System/Skills/utilities/api/discord-api/scripts"))
)
SEND = DISCORD_SCRIPTS / "send_message.py"
CHAT_CHANNEL = "100000000004857199"
STANDING_CONFIG = Path(
    os.environ.get("CODEX_VOICE_STANDING_CONFIG", str(_HERE / "standing_thread.json"))
)


def load_standing() -> dict | None:
    if STANDING_CONFIG.exists():
        try:
            data = json.loads(STANDING_CONFIG.read_text())
        except (OSError, json.JSONDecodeError):
            return None
        if data.get("thread_id"):
            return data
    return None


def _init_notif(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS voice_notifications (
            message_id  TEXT PRIMARY KEY,
            notified_at REAL NOT NULL,
            target      TEXT NOT NULL
        );
        """
    )


def pending_rows(conn) -> list:
    """Discord-routed voice rows still waiting (received) and not yet notified."""
    _init_notif(conn)
    rows = conn.execute(
        """
        SELECT m.* FROM messages m
        WHERE m.state='received'
          AND m.message_id LIKE 'voice-%'
          AND m.chat_id != ?
          AND NOT EXISTS (SELECT 1 FROM voice_notifications n WHERE n.message_id=m.message_id)
        ORDER BY m.received_at ASC
        """,
        (voice_session.LANE_ID,),
    ).fetchall()
    return rows


def build_message(rows: list, target_label: str) -> str:
    n = len(rows)
    head = f"Voice intent queued ({n} waiting), routed via the Codex Voice Orchestrator into {target_label}." if n != 1 \
        else f"Voice intent queued, routed via the Codex Voice Orchestrator into {target_label}."
    lines = [head, ""]
    for r in rows:
        body = (r["body"] or "").strip().replace("\n", " ")
        if len(body) > 140:
            body = body[:137] + "..."
        lines.append(f"- Queued voice instruction {r['message_id']}")
    lines += ["", "Draining now. Results land in this thread from the Claude worker path (hooks + send sha: gate live)."]
    return "\n".join(lines)


def _send(target_channel: str, message: str) -> dict:
    res = subprocess.run(
        ["python3", str(SEND), "--channel-id", target_channel, "--message", message],
        capture_output=True, text=True, timeout=60, check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"send_message.py failed rc={res.returncode}: {res.stderr.strip()}")
    try:
        return json.loads(res.stdout.strip().splitlines()[-1])
    except (json.JSONDecodeError, IndexError):
        return {"raw": res.stdout.strip()}


# ---------------------------------------------------------------------------
# Stall surfacing
#
# THE BUG THIS FIXES
# ------------------
# pending_rows() above only sees state='received', and it EXCLUDES the local
# lane (voice_session.LANE_ID) on the assumption that drain_voice drains it.
# drain_voice dispatches that lane automatically but treats `spawn` as an
# explicit OPERATOR action, so a local-lane intent goes received -> dispatched
# and then waits forever for a human. That is two holes lining up: the row is
# past 'received' so notify never nudges it, and it is in the local lane so it
# is excluded anyway. Both conditions must be covered by stall monitoring.
#
# A dispatched instruction can remain invisible indefinitely if monitoring
# checks only newly received rows. Monitor all non-terminal states
# across every lane, including work awaiting an explicit operator action.
#
# WHAT THIS DOES
# --------------
# Any voice row, INCLUDING the local lane, that has been sitting in a
# non-terminal, un-spawned state longer than STALL_THRESHOLD_SECONDS is
# reported into Owner's control channel. It re-nags every
# STALL_RENOTIFY_SECONDS while it stays stuck, because a one-shot notice is
# easy to overlook. Same security posture as notify():
# an informational post to Owner's own channel, never a third-party send, and
# it never spawns a worker or performs a gated write.
# ---------------------------------------------------------------------------

STALL_THRESHOLD_SECONDS = 7200      # 2h: well past any healthy dispatch
STALL_RENOTIFY_SECONDS = 86400      # re-nag daily while still stuck
STALL_STATES = ("received", "claimed", "dispatched")


def _init_stall(conn) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS voice_stall_notifications (
            message_id  TEXT PRIMARY KEY,
            notified_at REAL NOT NULL,
            target      TEXT NOT NULL
        );
        """
    )


def stalled_rows(conn, *, threshold_seconds: float = STALL_THRESHOLD_SECONDS,
                 renotify_seconds: float = STALL_RENOTIFY_SECONDS,
                 now: float | None = None) -> list:
    """Voice rows stuck un-spawned past the threshold, local lane INCLUDED.

    Unlike pending_rows this does NOT filter out voice_session.LANE_ID and does
    NOT restrict to 'received', because the failure being caught is precisely a
    local-lane row that reached 'dispatched' and stopped.
    """
    _init_stall(conn)
    n = now if now is not None else time.time()
    cutoff = n - threshold_seconds
    renotify_before = n - renotify_seconds
    placeholders = ",".join("?" for _ in STALL_STATES)
    return conn.execute(
        f"""
        SELECT m.* FROM messages m
        LEFT JOIN voice_stall_notifications s ON s.message_id = m.message_id
        WHERE m.state IN ({placeholders})
          AND m.message_id LIKE 'voice-%'
          AND COALESCE(m.updated_at, m.received_at) < ?
          AND (s.message_id IS NULL OR s.notified_at < ?)
        ORDER BY m.received_at ASC
        """,
        (*STALL_STATES, cutoff, renotify_before),
    ).fetchall()


def build_stall_message(rows: list, *, now: float | None = None) -> str:
    n = now if now is not None else time.time()
    head = (
        f"{len(rows)} dictated voice instruction(s) have been queued but never run."
        if len(rows) != 1 else
        "A dictated voice instruction has been queued but never run."
    )
    lines = [head, ""]
    for r in rows:
        body = (r["body"] or "").strip().replace("\n", " ")
        if len(body) > 140:
            body = body[:137] + "..."
        age_h = int((n - (r["updated_at"] or r["received_at"] or n)) / 3600)
        lines.append(f"- [{r['state']}, stuck {age_h}h] Voice instruction {r['message_id']}")
    lines += [
        "",
        "These are waiting on an explicit spawn and will not run on their own. "
        "Reply here to action them, or clear them if they are no longer wanted.",
    ]
    return "\n".join(lines)


def notify_stalled(*, dry_run: bool, db_path: str | None = None,
                   threshold_seconds: float = STALL_THRESHOLD_SECONDS,
                   now: float | None = None) -> dict:
    """Surface un-spawned voice intents. Safe to call from the watchdog loop."""
    standing = load_standing()
    target_channel = str(standing["thread_id"]) if standing else CHAT_CHANNEL
    conn = mq.connect(db_path)
    try:
        rows = stalled_rows(conn, threshold_seconds=threshold_seconds, now=now)
        if not rows:
            return {"stalled": 0, "posted": False, "target": target_channel}
        message = build_stall_message(rows, now=now)
        if dry_run:
            return {"stalled": len(rows), "posted": False, "dry_run": True,
                    "target": target_channel, "message_preview": message,
                    "message_ids": [r["message_id"] for r in rows]}
        sent = _send(target_channel, message)
        stamp = now if now is not None else time.time()
        for r in rows:
            conn.execute(
                "INSERT INTO voice_stall_notifications (message_id, notified_at, target) "
                "VALUES (?,?,?) ON CONFLICT(message_id) DO UPDATE SET notified_at=excluded.notified_at",
                (r["message_id"], stamp, target_channel),
            )
        conn.commit()
        return {"stalled": len(rows), "posted": True, "target": target_channel,
                "sent": sent, "message_ids": [r["message_id"] for r in rows]}
    finally:
        conn.close()


def notify(*, dry_run: bool, db_path: str | None = None) -> dict:
    standing = load_standing()
    if standing:
        target_channel = str(standing["thread_id"])
        target_label = f'the standing "Codex Voice" thread'
    else:
        target_channel = CHAT_CHANNEL
        target_label = "#chat"

    conn = mq.connect(db_path)
    try:
        rows = pending_rows(conn)
        if not rows:
            return {"pending": 0, "posted": False, "target": target_channel, "note": "no un-notified waiting voice rows"}
        message = build_message(rows, target_label)
        if dry_run:
            return {
                "pending": len(rows), "posted": False, "dry_run": True,
                "target": target_channel, "target_label": target_label,
                "message_preview": message,
                "message_ids": [r["message_id"] for r in rows],
            }
        sent = _send(target_channel, message)
        now = time.time()
        for r in rows:
            conn.execute(
                "INSERT OR IGNORE INTO voice_notifications (message_id, notified_at, target) VALUES (?,?,?)",
                (r["message_id"], now, target_channel),
            )
        return {"pending": len(rows), "posted": True, "target": target_channel, "sent": sent, "message_ids": [r["message_id"] for r in rows]}
    finally:
        conn.close()


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(prog="notify", description=__doc__)
    p.add_argument("--dry-run", action="store_true", help="Build and print the nudge + target without posting.")
    p.add_argument("--db", default=None, help="Override queue DB path (testing only).")
    p.add_argument("--stalled", action="store_true",
                   help="Report voice intents stuck un-spawned past the stall threshold (local lane included).")
    args = p.parse_args(argv)
    if args.stalled:
        out = notify_stalled(dry_run=args.dry_run, db_path=args.db)
    else:
        out = notify(dry_run=args.dry_run, db_path=args.db)
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
