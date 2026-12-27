#!/usr/bin/env python3
"""Durable, idempotent message queue for the cx-chat orchestrator.

Council plan, Phase 1/2 core. SQLite with WAL. One row per inbound Discord
message, keyed on the Discord message_id (UNIQUE). This is the single source of
truth for "the system has seen this message". It gives us, for free:

  - ack-once       : INSERT OR IGNORE on a UNIQUE message_id
  - dispatch-once  : an atomic claim-by-UPDATE (received -> claimed)
  - per-thread order: claims always hand back the oldest unclaimed row of a
                      chat_id, and a chat_id never has two rows in flight at once
  - crash replay   : non-terminal rows survive restart; recover_stale re-arms
                      anything stuck in a transient state past a timeout
  - observability  : oldest_unacked_age / oldest_undispatched_age / queue_depth

State machine (the `state` column):

    received   -> row inserted by intake (eye reaction already added)
    claimed    -> a drainer has taken ownership to dispatch it
    dispatched -> dispatch.py ran (thread bound, transcript appended)
    spawned    -> a worker subagent was launched
    done       -> worker finished
    errored    -> terminal failure (see error column); dead-lettered

Nothing here calls an LLM or shells out to Discord. It is pure deterministic
state. Intake (eye reaction) and dispatch (thread creation) are layered on top
in intake.py and dispatch.py respectively.

This module is ADDITIVE. The legacy dispatch.py/cli.py path keeps working with
or without this DB present.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Optional

VAULT_ROOT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
BASE = VAULT_ROOT / "x_System/Assistant/conversations"
DEFAULT_DB = BASE / "state" / "mq.sqlite3"

# A row in a transient (claimed) state for longer than this many seconds is
# assumed to belong to a crashed worker and is re-armed on recover_stale().
STALE_CLAIM_SECONDS = 300

TERMINAL_STATES = ("done", "errored")
NONTERMINAL_STATES = ("received", "claimed", "dispatched", "spawned")


def _db_path(db_path: Optional[str | Path] = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    env = os.environ.get("CX_CHAT_MQ_DB")
    return Path(env) if env else DEFAULT_DB


_INITIALIZED_DBS: set[str] = set()


def connect(db_path: Optional[str | Path] = None) -> sqlite3.Connection:
    """Open (and lazily initialize) the queue DB with WAL + sane busy timeout."""
    p = _db_path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    key = str(p.resolve())
    conn = sqlite3.connect(str(p), timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute("PRAGMA busy_timeout=30000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    if key not in _INITIALIZED_DBS:
        if str(conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower() != "wal":
            conn.execute("PRAGMA journal_mode=WAL;")
        _init(conn)
        _INITIALIZED_DBS.add(key)
    return conn


def _init(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS messages (
            message_id   TEXT PRIMARY KEY,
            chat_id      TEXT NOT NULL,
            user         TEXT,
            ts           TEXT,
            body         TEXT NOT NULL,
            kind         TEXT,              -- 'top-level' | 'reply' (best-effort hint)
            title        TEXT,              -- LLM-provided title (top-level only)
            state        TEXT NOT NULL DEFAULT 'received',
            session_id   TEXT,              -- bound once dispatched
            thread_id    TEXT,              -- bound once dispatched
            error        TEXT,
            attempts     INTEGER NOT NULL DEFAULT 0,
            received_at  REAL NOT NULL,     -- epoch seconds, when intake saw it
            acked_at     REAL,             -- when eye reaction confirmed
            claimed_at   REAL,
            dispatched_at REAL,
            updated_at   REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_state ON messages(state);
        CREATE INDEX IF NOT EXISTS idx_chat ON messages(chat_id);
        CREATE INDEX IF NOT EXISTS idx_received ON messages(received_at);
        """
    )
    _migrate(conn)


def _migrate(conn: sqlite3.Connection) -> None:
    """Idempotent, additive column migrations for an existing DB.

    Safe on rows that predate a column: ALTER TABLE ADD COLUMN backfills NULL,
    so an old errored row simply reads dead_letter_acked_at IS NULL (treated as
    not-yet-acked, so it pages once then is auto-acked by the monitor).
    """
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(messages)")}
    # dead_letter_acked_at: set once the monitor has emitted the dead-letter
    # WARN for an errored row, so a handled-but-errored row cannot page forever.
    if "dead_letter_acked_at" not in cols:
        conn.execute("ALTER TABLE messages ADD COLUMN dead_letter_acked_at REAL")


# ---------------------------------------------------------------------------
# Intake (Phase 1): record a message exactly once.
# ---------------------------------------------------------------------------

def enqueue(
    conn: sqlite3.Connection,
    *,
    message_id: str,
    chat_id: str,
    body: str,
    user: Optional[str] = None,
    ts: Optional[str] = None,
    kind: Optional[str] = None,
    title: Optional[str] = None,
) -> bool:
    """Durably record an inbound message. Idempotent on message_id.

    Returns True if a NEW row was inserted, False if this message_id was already
    present (a duplicate / retry). Either way the message is durably recorded
    exactly once. ack-once invariant lives here.
    """
    # Never record a row with no message id or no body (an empty-id row
    # can trigger a false alert in #errors as a
    # dead letter with no real message behind it). Nothing to dispatch; refuse it.
    if not str(message_id or "").strip() or not str(body or "").strip():
        import sys
        print(f"mq.enqueue: refused empty message_id or body (chat {chat_id})", file=sys.stderr)
        return False
    now = time.time()
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO messages
            (message_id, chat_id, user, ts, body, kind, title,
             state, received_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'received', ?, ?)
        """,
        (message_id, chat_id, user, ts, body, kind, title, now, now),
    )
    return cur.rowcount == 1


def mark_acked(conn: sqlite3.Connection, message_id: str) -> None:
    """Record that the eye reaction was confirmed on this message."""
    now = time.time()
    conn.execute(
        "UPDATE messages SET acked_at=COALESCE(acked_at, ?), updated_at=? "
        "WHERE message_id=?",
        (now, now, message_id),
    )


# ---------------------------------------------------------------------------
# Drainer (Phase 2): claim, dispatch, finish. All transitions atomic.
# ---------------------------------------------------------------------------

# Top-level #chat posts: every top-level message opens its OWN new
# thread and session, so they share no ordering lane. Do not key them all
# on the #chat channel id, so ONE spawned top-level row blocked every new
# top-level post until the 2h reaper ran ("drain-one returns null"). Top-level
# rows are now exempt from the per-chat_id in-flight lock; thread replies keep it.
TOP_LEVEL_CHAT_ID = "100000000004857199"


def claim_next(conn: sqlite3.Connection) -> Optional[sqlite3.Row]:
    """Atomically claim the oldest dispatch-ready message, preserving per-thread
    order and per-thread mutual exclusion.

    Per-thread ordering guarantee: a chat_id is only eligible if it has NO row
    currently in flight (claimed/dispatched/spawned). So at most one message per
    thread is being worked at a time, and it is always the oldest received one.

    Returns the claimed Row, or None if nothing is claimable right now.
    """
    now = time.time()
    # BEGIN IMMEDIATE takes a write lock up front so two concurrent drainers
    # cannot both claim the same row.
    conn.execute("BEGIN IMMEDIATE;")
    try:
        row = conn.execute(
            """
            SELECT * FROM messages m
            WHERE m.state = 'received'
              AND (m.chat_id = ? OR NOT EXISTS (
                  SELECT 1 FROM messages b
                  WHERE b.chat_id = m.chat_id
                    AND b.state IN ('claimed', 'dispatched', 'spawned')
              ))
            ORDER BY m.received_at ASC, m.rowid ASC
            LIMIT 1
            """,
            (TOP_LEVEL_CHAT_ID,),
        ).fetchone()
        if row is None:
            conn.execute("COMMIT;")
            return None
        conn.execute(
            "UPDATE messages SET state='claimed', claimed_at=?, "
            "attempts=attempts+1, updated_at=? WHERE message_id=?",
            (now, now, row["message_id"]),
        )
        conn.execute("COMMIT;")
    except Exception:
        conn.execute("ROLLBACK;")
        raise
    return conn.execute(
        "SELECT * FROM messages WHERE message_id=?", (row["message_id"],)
    ).fetchone()


def claim_specific(conn: sqlite3.Connection, message_id: str) -> Optional[sqlite3.Row]:
    """Atomically claim ONE named row, under the same rule as claim_next.

    For a deterministic caller that enqueued a row itself and wants to dispatch
    that exact row now,
    without taking some other message that is waiting for the
    listener. The per-thread rule is unchanged: a thread reply is only claimed
    when its thread has no row in flight; a top-level row is always claimable.

    Returns the claimed Row, or None when the row is missing, is no longer
    'received' (someone else has it), or its thread is busy. A None answer
    changes nothing: the row stays where it is and the normal drainer takes it
    in order later.
    """
    now = time.time()
    conn.execute("BEGIN IMMEDIATE;")
    try:
        row = conn.execute(
            """
            SELECT * FROM messages m
            WHERE m.message_id = ?
              AND m.state = 'received'
              AND (m.chat_id = ? OR NOT EXISTS (
                  SELECT 1 FROM messages b
                  WHERE b.chat_id = m.chat_id
                    AND b.state IN ('claimed', 'dispatched', 'spawned')
              ))
              AND NOT EXISTS (
                  SELECT 1 FROM messages o
                  WHERE o.chat_id = m.chat_id AND o.chat_id != ?
                    AND o.state = 'received'
                    AND (o.received_at < m.received_at
                         OR (o.received_at = m.received_at AND o.rowid < m.rowid))
              )
            """,
            (message_id, TOP_LEVEL_CHAT_ID, TOP_LEVEL_CHAT_ID),
        ).fetchone()
        if row is None:
            conn.execute("COMMIT;")
            return None
        conn.execute(
            "UPDATE messages SET state='claimed', claimed_at=?, "
            "attempts=attempts+1, updated_at=? WHERE message_id=?",
            (now, now, message_id),
        )
        conn.execute("COMMIT;")
    except Exception:
        conn.execute("ROLLBACK;")
        raise
    return conn.execute(
        "SELECT * FROM messages WHERE message_id=?", (message_id,)
    ).fetchone()


def mark_dispatched(
    conn: sqlite3.Connection,
    message_id: str,
    *,
    session_id: str,
    thread_id: str,
) -> None:
    now = time.time()
    conn.execute(
        "UPDATE messages SET state='dispatched', session_id=?, thread_id=?, "
        "dispatched_at=?, updated_at=? WHERE message_id=?",
        (session_id, thread_id, now, now, message_id),
    )


def mark_spawned(conn: sqlite3.Connection, message_id: str) -> None:
    now = time.time()
    conn.execute(
        "UPDATE messages SET state='spawned', updated_at=? WHERE message_id=?",
        (now, message_id),
    )


def mark_done(conn: sqlite3.Connection, message_id: str) -> None:
    now = time.time()
    conn.execute(
        "UPDATE messages SET state='done', updated_at=? WHERE message_id=?",
        (now, message_id),
    )


def mark_errored(conn: sqlite3.Connection, message_id: str, error: str) -> None:
    now = time.time()
    # Reset dead_letter_acked_at so a row that (re-)enters errored pages once
    # more, even if a prior errored alert for the same id was already acked.
    conn.execute(
        "UPDATE messages SET state='errored', error=?, "
        "dead_letter_acked_at=NULL, updated_at=? "
        "WHERE message_id=?",
        (error[:2000], now, message_id),
    )


def errored_unacked(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Errored rows whose dead-letter WARN has not yet been emitted/acked.

    These are the only rows the monitor should page on. Once paged, the monitor
    calls ack_dead_letters so the same handled-but-errored row does not re-warn
    every interval forever (the dead-letter siren bug).
    """
    return conn.execute(
        "SELECT * FROM messages WHERE state='errored' AND dead_letter_acked_at IS NULL "
        "ORDER BY updated_at ASC, rowid ASC"
    ).fetchall()


def ack_dead_letters(conn: sqlite3.Connection, message_ids: list[str]) -> None:
    """Mark errored rows as dead-letter-acked so they stop paging.

    Only touches rows still in 'errored'; a row that has since moved on is left
    alone. A later mark_errored on the same id clears this again (re-pages once).
    """
    now = time.time()
    for mid in message_ids:
        conn.execute(
            "UPDATE messages SET dead_letter_acked_at=? "
            "WHERE message_id=? AND state='errored'",
            (now, mid),
        )


def release_claim(conn: sqlite3.Connection, message_id: str) -> None:
    """Return a claimed-but-not-dispatched row to 'received' so it can be retried.

    Used when a drainer claims a row but fails before dispatch.py succeeds.
    """
    now = time.time()
    conn.execute(
        "UPDATE messages SET state='received', claimed_at=NULL, updated_at=? "
        "WHERE message_id=? AND state='claimed'",
        (now, message_id),
    )


def requeue(conn: sqlite3.Connection, message_id: str, reason: str = "") -> bool:
    """Return a row whose worker died (listener restart/reboot) to 'received'.

    If a reboot kills in-flight workers, the restarted
    listener must re-dispatch 'spawned' rows through the queue. Avoid calling
    mark-errored to free the lane and dispatched by hand. That paged #errors
    with a false "dead-letter: need attention" WARN for four messages that were
    in fact being handled. requeue is the correct transition: the row goes back
    to 'received', drain-one claims it again in per-thread order, and
    dispatch-claimed re-runs the idempotent dispatch.py (same session/thread,
    no duplicate user turn). It never pages. Works from claimed, dispatched,
    spawned or errored; 'done' rows are left alone. Returns True if moved.
    """
    now = time.time()
    cur = conn.execute(
        "UPDATE messages SET state='received', claimed_at=NULL, dispatched_at=NULL, "
        "error=?, attempts=attempts+1, dead_letter_acked_at=NULL, updated_at=? "
        "WHERE message_id=? AND state IN ('claimed','dispatched','spawned','errored')",
        ((("requeued: " + reason)[:2000]) if reason else None, now, message_id),
    )
    return cur.rowcount > 0


# A message whose worker was never started. The listener can die
# between dispatch.py and the launch. If an older worker was live on that thread,
# its reply then read as the answer to the newer message, and the row was closed
# unanswered. Every launch writes a log named <session8>-<local time stamp>.log, so "no
# log since the dispatch" is the proof that nobody was started for the row.
LAUNCH_LOG_DIR = Path(os.environ.get("CX_LAUNCH_LOG_DIR")
                      or VAULT_ROOT / "x_System/Assistant/logs/cx-chat-headless")
NEVER_LAUNCHED = "no worker was started for this message"


def worker_launched(r: Any) -> bool:
    """A worker was started for this row's conversation at or after its dispatch.
    Unknown (no session, no dispatch time, unreadable folder) counts as yes, so
    doubt never starts a second worker."""
    import datetime as _dt
    import re as _re
    from zoneinfo import ZoneInfo
    if r["state"] != "dispatched" or not (r["session_id"] and r["thread_id"] and r["dispatched_at"]):
        return True
    try:
        names = os.listdir(LAUNCH_LOG_DIR)
    except OSError:
        return True
    pat = _re.compile(_re.escape(r["session_id"][:8]) + r"-(\d{8}-\d{6})\.log$")
    since = int(r["dispatched_at"])
    for m in filter(None, map(pat.match, names)):
        when = _dt.datetime.strptime(m.group(1), "%Y%m%d-%H%M%S").replace(tzinfo=ZoneInfo(_owner_settings.time_zone()))
        if when.timestamp() >= since:
            return True
    return False


def requeue_unlaunched(conn: sqlite3.Connection, *, min_age: float = 600,
                       now: Optional[float] = None) -> list[str]:
    """Put 'dispatched' rows nobody started a worker for back in the queue, once each."""
    n = now if now is not None else time.time()
    moved = []
    for r in conn.execute("SELECT * FROM messages WHERE state='dispatched' AND updated_at < ?",
                          (n - min_age,)).fetchall():
        if NEVER_LAUNCHED in (r["error"] or "") or worker_launched(r):
            continue
        if requeue(conn, r["message_id"], NEVER_LAUNCHED):
            moved.append(r["message_id"])
    return moved


# ---------------------------------------------------------------------------
# Crash recovery (Phase 2): re-arm rows abandoned by a crashed drainer/worker.
# ---------------------------------------------------------------------------

def recover_stale(conn: sqlite3.Connection, stale_seconds: int = STALE_CLAIM_SECONDS) -> list[str]:
    """Re-arm rows stuck in 'claimed' past the timeout (crashed before dispatch).

    A 'claimed' row whose claim is older than stale_seconds is assumed orphaned
    and returned to 'received' for another drainer to pick up. dispatched/spawned
    rows are NOT auto-reset here (dispatch.py is idempotent, but a half-spawned
    worker is the listener's call to replay); recover_pending lists those.

    Returns the list of message_ids that were re-armed.
    """
    cutoff = time.time() - stale_seconds
    rows = conn.execute(
        "SELECT message_id FROM messages WHERE state='claimed' AND claimed_at < ?",
        (cutoff,),
    ).fetchall()
    ids = [r["message_id"] for r in rows]
    now = time.time()
    for mid in ids:
        conn.execute(
            "UPDATE messages SET state='received', claimed_at=NULL, updated_at=? "
            "WHERE message_id=?",
            (now, mid),
        )
    return ids


# ---------------------------------------------------------------------------
# Reaper: terminate genuinely-orphaned 'spawned' rows.
#
# Nothing in the normal path advances a row from 'spawned' to 'done' except the
# listener calling mark_done, which it almost never does (mark-spawned is the
# terminal listener action; the worker posts + appends the transcript but does
# not touch the queue). So a spawned row whose worker finished, crashed, or was
# reaped by the watchdog sits in 'spawned' forever and latently BLOCKS its
# per-thread lane (claim_next excludes a chat_id with any in-flight row). This
# reaper closes that leak, listener-independently (it runs from monitor.py under
# launchd), and does so CONSERVATIVELY: it only terminates a row when delivery
# is PROVEN (the worker's reply turn is present in the session transcript) AND
# the row is older than a generous ceiling (a live worker is TERM/KILLed by the
# invoke-agent / listener watchdog well under this, so nothing real is this old).
# It never touches an in-flight row, so it can neither double-post nor drop a
# message still being worked.
# ---------------------------------------------------------------------------

# A spawned row younger than this is assumed to belong to a live worker and is
# NEVER reaped. Real workers finish in minutes; the hang watchdogs kill at 90min.
# 2h sits comfortably above the 90min watchdog kill, so only genuine orphans
# qualify, while orphans clear promptly instead of lingering for a whole 6h
# window and inflating the depth metric.
REAP_SPAWNED_CEILING_SECONDS = 7200


def _transcript_last_speaker(session_id: Optional[str],
                             base: Optional[Path] = None) -> Optional[str]:
    """Return the speaker of the LAST turn in a session transcript, or None.

    Delivery proof for the reaper. Because claim_next enforces one-in-flight per
    thread, while a row is 'spawned' no other message for that same session can
    have been dispatched, so the transcript's final turn is unambiguous: if it is
    a 'claude' turn, the worker for this message posted its reply and appended it
    (delivery proven); if it is a 'user' turn, the worker has not finished yet
    (do NOT reap). Turn headers look like '### 2026-08-09 03:24 EDT, claude'.
    """
    if not session_id:
        return None
    root = base if base is not None else BASE
    path = None
    for sub in ("active", "archived"):
        cand = root / sub / f"{session_id}.md"
        if cand.exists():
            path = cand
            break
    if path is None:
        return None
    last = None
    try:
        for line in path.read_text(errors="replace").splitlines():
            s = line.strip()
            if s.startswith("### ") and s.endswith(", claude"):
                last = "claude"
            elif s.startswith("### ") and s.endswith(", user"):
                last = "user"
    except Exception:
        return None
    return last


def _replied_after(session_id: Optional[str], received_at: Optional[float],
                   base: Optional[Path] = None) -> bool:
    """True when the transcript shows a 'claude' turn after this message's own turn.

    The listener does not always hold one-in-flight per thread, so
    a later user message can make the LAST turn 'user'. Do not treat that as
    proof that an earlier message went unanswered.
    To verify delivery, find the first 'user' turn at or after the message's
    receive minute, then require a 'claude' turn after it. With no matching user
    turn, require a 'claude' turn strictly after the receive minute.
    """
    import datetime as _dt
    import re as _re
    from zoneinfo import ZoneInfo
    if not session_id or not received_at:
        return False
    root = base if base is not None else BASE
    path = next((root / sub / f"{session_id}.md" for sub in ("active", "archived")
                 if (root / sub / f"{session_id}.md").exists()), None)
    if path is None:
        return False
    tz = ZoneInfo(_owner_settings.time_zone())
    start = _dt.datetime.fromtimestamp(received_at, tz).replace(second=0, microsecond=0)
    pat = _re.compile(r"^### (\d{4}-\d\d-\d\d \d\d:\d\d) E[SD]T, (claude|user)\s*$")
    seen_own_turn = False
    try:
        for line in path.read_text(errors="replace").splitlines():
            m = pat.match(line.strip())
            if not m:
                continue
            when = _dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=tz)
            if m.group(2) == "user" and when >= start:
                seen_own_turn = True
            elif m.group(2) == "claude" and (seen_own_turn or when > start):
                return True
    except Exception:
        return False
    return False


def _registry_session(chat_id: Optional[str], base: Optional[Path] = None) -> Optional[str]:
    """Session that owns a Discord thread, from the conversation registry.

    Rows queued without a session_id need another way to
    prove delivery. Otherwise answered messages can remain 'spawned', inflate the
    in-flight depth and were falsely dead-lettered to #errors.
    """
    if not chat_id:
        return None
    import json as _json
    root = base if base is not None else BASE
    try:
        reg = _json.loads((root / "_registry.json").read_text())
        return reg.get("by_thread", {}).get(str(chat_id))
    except Exception:
        return None


def delivery_proven(r, base: Optional[Path] = None) -> bool:
    """True when the session transcript proves a worker replied to row r.

    With the row's own session_id, the last-turn check and the time check both
    count. With a session resolved from the registry, only the time check counts
    (a later reply after this message's receive time), so an older claude turn
    can never prove a message nobody answered.
    """
    sid = r["session_id"]
    if sid:
        return (_transcript_last_speaker(sid, base=base) == "claude"
                or _replied_after(sid, r["received_at"], base=base))
    try:
        chat = r["chat_id"]
    except (IndexError, KeyError):
        chat = None
    rsid = _registry_session(chat, base=base)
    return bool(rsid) and _replied_after(rsid, r["received_at"], base=base)


def reap_spawned(
    conn: sqlite3.Connection,
    *,
    ceiling_seconds: int = REAP_SPAWNED_CEILING_SECONDS,
    now: Optional[float] = None,
    base: Optional[Path] = None,
    apply: bool = True,
) -> dict[str, Any]:
    """Forward genuinely-orphaned 'spawned' rows to 'done', delivery-proven only.

    A row qualifies for reaping iff: state='spawned' AND it has been spawned
    longer than ceiling_seconds AND its session transcript's last turn is a
    'claude' turn (the worker delivered). Idempotent and conservative: a row that
    is too young, or whose transcript does not prove delivery, is left untouched.
    Pass apply=False for a dry run (reports candidates without mutating).

    Returns {"reaped": [ids], "skipped": [{message_id, reason}]}.
    """
    n = now if now is not None else time.time()
    cutoff = n - ceiling_seconds
    # 'dispatched' is included as well as 'spawned': a row the listener
    # dispatched but never marked spawned (it crashed or compacted between the
    # two calls) is just as orphaned, and was previously collected by NEITHER
    # reaper, so it blocked its lane indefinitely. Delivery proof is identical.
    rows = conn.execute(
        "SELECT * FROM messages WHERE state IN ('spawned','dispatched') "
        "AND updated_at < ? ORDER BY updated_at ASC",
        (cutoff,),
    ).fetchall()
    reaped: list[str] = []
    skipped: list[dict[str, Any]] = []
    for r in rows:
        speaker = _transcript_last_speaker(r["session_id"], base=base)
        if not worker_launched(r):
            skipped.append({"message_id": r["message_id"], "reason": NEVER_LAUNCHED})
            continue
        if delivery_proven(r, base=base):
            if apply:
                mark_done(conn, r["message_id"])
            reaped.append(r["message_id"])
        else:
            reason = (
                "no session_id" if not r["session_id"]
                else "transcript missing" if speaker is None
                else f"last turn is '{speaker}', not proven delivered"
            )
            skipped.append({"message_id": r["message_id"], "reason": reason})
    return {"reaped": reaped, "skipped": skipped}


def pending(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """All non-terminal rows, oldest first. Used by the drainer on startup to
    replay anything left mid-flight by a crash."""
    placeholders = ",".join("?" for _ in NONTERMINAL_STATES)
    return conn.execute(
        f"SELECT * FROM messages WHERE state IN ({placeholders}) "
        "ORDER BY received_at ASC, rowid ASC",
        NONTERMINAL_STATES,
    ).fetchall()


def get(conn: sqlite3.Connection, message_id: str) -> Optional[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM messages WHERE message_id=?", (message_id,)
    ).fetchone()


# ---------------------------------------------------------------------------
# Observability (Phase 1): real measured backlog numbers.
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Stall reaper: dead-letter rows whose worker never delivered.
#
# reap_spawned only forwards rows where delivery is PROVEN. A row whose worker
# crashed, was TERM/KILLed by a watchdog, or died with the listener never
# reaches a claude turn, so it stayed in flight FOREVER: it permanently blocked
# its per-thread lane (claim_next skips any chat_id with an in-flight row) and
# it kept re-firing the "a message has been in flight Ns / a worker may be
# hung" WARN. The same applies to a 'dispatched' row the listener never spawned
# a worker for. Both were found stuck for multiple DAYS in #errors.
#
# These are NOT silenced. They are moved to 'errored' with an explicit reason,
# which unblocks the lane AND makes them page once through the dead-letter WARN
# so the undelivered message is visible rather than invisibly stuck.
# ---------------------------------------------------------------------------

# Well past the 90min worker watchdog kill, so a live worker is never touched.
STALL_CEILING_SECONDS = 21600


def reap_stalled(
    conn: sqlite3.Connection,
    *,
    ceiling_seconds: int = STALL_CEILING_SECONDS,
    now: Optional[float] = None,
    base: Optional[Path] = None,
    apply: bool = True,
) -> dict[str, Any]:
    """Dead-letter in-flight rows that are far too old and NOT delivery-proven.

    Only touches 'dispatched' and 'spawned' rows older than ceiling_seconds
    whose transcript does not show a final 'claude' turn. Delivery-proven rows
    are left to reap_spawned (which marks them done, not errored).
    """
    n = now if now is not None else time.time()
    cutoff = n - ceiling_seconds
    rows = conn.execute(
        "SELECT * FROM messages WHERE state IN ('dispatched','spawned') "
        "AND updated_at < ? ORDER BY updated_at ASC",
        (cutoff,),
    ).fetchall()
    stalled: list[dict[str, Any]] = []
    for r in rows:
        if delivery_proven(r, base=base):
            continue  # delivery proven, reap_spawned owns this row
        age = int(n - (r["updated_at"] or n))
        reason = (
            f"stalled in state '{r['state']}' for {age}s with no worker reply in "
            f"the transcript; the worker never delivered. Lane unblocked and "
            f"dead-lettered by reap_stalled."
        )
        if apply:
            mark_errored(conn, r["message_id"], reason)
        stalled.append({"message_id": r["message_id"], "chat_id": r["chat_id"],
                        "state": r["state"], "age": age})
    return {"stalled": stalled}


def oldest_undispatched(conn: sqlite3.Connection) -> tuple[Optional[str], float]:
    """(message_id, claimable_since) of the longest-waiting CLAIMABLE row, or
    (None, 0.0). Claimable = 'received' with nothing in flight on its thread
    (mirrors claim_next). claimable_since is the later of received_at and the
    time its same-thread predecessor went terminal; see metrics() for why."""
    r = conn.execute(
        """
        SELECT msg.message_id AS mid,
               MAX(msg.received_at, COALESCE((
                   SELECT MAX(p.updated_at) FROM messages p
                   WHERE p.chat_id = msg.chat_id
                     AND p.message_id <> msg.message_id
                     AND p.state IN ('done', 'errored')
                     AND p.received_at <= msg.received_at
               ), 0)) AS since
        FROM messages msg
        WHERE msg.state = 'received'
          AND (msg.chat_id = ? OR NOT EXISTS (
              SELECT 1 FROM messages b
              WHERE b.chat_id = msg.chat_id
                AND b.state IN ('claimed', 'dispatched', 'spawned')
          ))
        ORDER BY since ASC LIMIT 1
        """,
        (TOP_LEVEL_CHAT_ID,),
    ).fetchone()
    if r is None:
        return None, 0.0
    return r["mid"], float(r["since"])


def metrics(conn: sqlite3.Connection) -> dict[str, Any]:
    now = time.time()
    out: dict[str, Any] = {
        "queue_depth": 0,            # non-terminal rows
        # Actionable backlog: non-terminal rows EXCLUDING 'spawned'. A 'spawned'
        # row is not backlog. mark-spawned is the terminal LISTENER action; the
        # worker never touches the queue, so a spawned row only leaves that state
        # when the reaper garbage-collects it. Counting it as depth made the WARN
        # measure reaper lag rather than real backlog, which is what produced
        # hundreds of false "queue depth >= 25" pages in #errors.
        "backlog_depth": 0,          # received/claimed/dispatched only
        "received_depth": 0,         # rows not yet claimed
        "inflight_depth": 0,         # claimed/dispatched/spawned
        "errored_count": 0,
        "errored_unacked_count": 0,  # errored rows not yet dead-letter-acked
        "oldest_unacked_age": 0.0,   # received but eye not confirmed
        "oldest_undispatched_age": 0.0,  # received AND claimable (no same-thread predecessor in flight)
        "oldest_inflight_age": 0.0,  # longest a row has been in flight (claimed/dispatched/spawned)
        "by_state": {},
    }
    for r in conn.execute("SELECT state, COUNT(*) c FROM messages GROUP BY state"):
        out["by_state"][r["state"]] = r["c"]
    out["queue_depth"] = sum(
        out["by_state"].get(s, 0) for s in NONTERMINAL_STATES
    )
    out["backlog_depth"] = sum(
        out["by_state"].get(s, 0) for s in ("received", "claimed", "dispatched")
    )
    out["received_depth"] = out["by_state"].get("received", 0)
    out["inflight_depth"] = sum(
        out["by_state"].get(s, 0) for s in ("claimed", "dispatched", "spawned")
    )
    out["errored_count"] = out["by_state"].get("errored", 0)
    r = conn.execute(
        "SELECT COUNT(*) c FROM messages "
        "WHERE state='errored' AND dead_letter_acked_at IS NULL"
    ).fetchone()
    out["errored_unacked_count"] = r["c"] if r else 0

    # Only messages nobody has picked up. A claimed row with no eye recorded is being
    # worked on, not ignored.
    r = conn.execute(
        "SELECT MIN(received_at) m FROM messages WHERE acked_at IS NULL "
        "AND state='received'"
    ).fetchone()
    if r and r["m"] is not None:
        out["oldest_unacked_age"] = max(0.0, now - r["m"])

    # Oldest undispatched age counts a 'received' row ONLY if it is actually
    # claimable right now, i.e. its thread has nothing in flight ahead of it.
    # A message legitimately serialized behind an in-flight same-thread
    # predecessor (one-in-flight-per-thread) is NOT the drainer falling behind,
    # so it must not trip the WARN. This mirrors claim_next's eligibility.
    #
    # The age is anchored at the moment the row BECAME claimable: the later of
    # its received_at and the time its same-thread predecessor went terminal
    # . Anchoring on received_at alone means that the
    # instant the reaper frees a lane, a follow-up that has been correctly
    # serialized for an hour was reported as "undispatched for 4700s" before the
    # drainer had any chance to pick it up, so every lane release paged #errors.
    # Time spent waiting behind the predecessor is in-flight time and is
    # measured by oldest_inflight_age instead.
    mid, anchor = oldest_undispatched(conn)
    if mid is not None:
        out["oldest_undispatched_age"] = max(0.0, now - anchor)

    # Oldest in-flight age: longest any row has sat in a working state. A normal
    # long task shows here; only a much higher threshold (set in monitor.py)
    # flags a genuinely hung worker, so legitimate long renders don't false-page.
    # COALESCE the age anchor so a row that reached 'spawned' with a NULL
    # claimed_at (an orphan that skipped the claim timestamp) still ages here
    # instead of being invisible: fall back to dispatched_at, then received_at.
    # Before this, the 3 oldest orphans (NULL claimed_at, ~138h) never showed.
    r = conn.execute(
        "SELECT MIN(COALESCE(claimed_at, dispatched_at, received_at)) AS mn "
        "FROM messages WHERE state IN ('claimed','dispatched','spawned')"
    ).fetchone()
    if r and r["mn"] is not None:
        out["oldest_inflight_age"] = max(0.0, now - r["mn"])

    return out
