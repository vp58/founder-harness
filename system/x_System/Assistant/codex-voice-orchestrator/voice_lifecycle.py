#!/usr/bin/env python3
"""Additive durable lifecycle for Codex Voice jobs.

The shared ``messages`` table remains the single queue.  This module adds a
one-to-one record in that *same SQLite database* for voice-lane execution
metadata that the generic queue cannot know about: worker PID, heartbeat,
checkpoint, retry schedule, and terminal diagnostic.  It never creates a
second queue or replaces the shared queue's idempotency guarantees.

The retry contract is intentionally conservative.  Voice jobs are classified
as ``read-only-draft`` only.  A crashed job may be replayed only after its old
process is proven dead and only until its bounded retry budget is exhausted.
Consequential work remains behind the existing worker approval gate.
"""
from __future__ import annotations

import json
import time
from typing import Any


SAFE_EXECUTION_CLASS = "read-only-draft"
AUTO_SAFE_POLICY = "auto_safe"
APPROVAL_REQUIRED_POLICY = "approval_required"
ACTIVE_STATES = ("ready", "dispatched", "running", "retry_wait")
TERMINAL_STATES = ("done", "failed", "needs_review")
OPEN_COMMITMENT_STATES = ("pending", "in_progress", "blocked", "needs_clarification")
TERMINAL_COMMITMENT_STATES = ("completed", "closed")


def init(conn: Any) -> None:
    """Create the additive voice lifecycle table and useful indexes."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS voice_jobs (
            message_id TEXT PRIMARY KEY,
            execution_class TEXT NOT NULL DEFAULT 'read-only-draft',
            policy_class TEXT NOT NULL DEFAULT 'approval_required',
            policy_reason TEXT NOT NULL DEFAULT 'legacy or unclassified job',
            state TEXT NOT NULL DEFAULT 'ready',
            retryable INTEGER NOT NULL DEFAULT 1,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            next_attempt_at REAL,
            worker_pid INTEGER,
            worker_started_at REAL,
            heartbeat_at REAL,
            lease_expires_at REAL,
            checkpoint_json TEXT NOT NULL DEFAULT '{}',
            diagnostic TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            completed_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_voice_jobs_state ON voice_jobs(state);
        CREATE INDEX IF NOT EXISTS idx_voice_jobs_next_attempt ON voice_jobs(next_attempt_at);

        CREATE TABLE IF NOT EXISTS voice_commitments (
            commitment_id TEXT PRIMARY KEY,
            message_id TEXT NOT NULL UNIQUE,
            owner TEXT NOT NULL,
            next_action TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            note TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            completed_at REAL
        );
        CREATE INDEX IF NOT EXISTS idx_voice_commitments_status ON voice_commitments(status);
        """
    )
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(voice_jobs)")}
    if "policy_class" not in cols:
        conn.execute("ALTER TABLE voice_jobs ADD COLUMN policy_class TEXT NOT NULL DEFAULT 'approval_required'")
    if "policy_reason" not in cols:
        conn.execute("ALTER TABLE voice_jobs ADD COLUMN policy_reason TEXT NOT NULL DEFAULT 'legacy or unclassified job'")


def _now(now: float | None = None) -> float:
    return time.time() if now is None else now


def _checkpoint(value: dict[str, Any] | None) -> str:
    return json.dumps(value or {}, sort_keys=True)


def _row(conn: Any, message_id: str):
    return conn.execute("SELECT * FROM voice_jobs WHERE message_id=?", (message_id,)).fetchone()


def get(conn: Any, message_id: str):
    return _row(conn, message_id)


def ensure(
    conn: Any,
    message_id: str,
    *,
    execution_class: str = SAFE_EXECUTION_CLASS,
    retryable: bool = True,
    max_attempts: int = 3,
    policy_class: str = APPROVAL_REQUIRED_POLICY,
    policy_reason: str = "legacy or unclassified job",
    now: float | None = None,
):
    """Create a companion lifecycle record exactly once, returning its row."""
    if execution_class != SAFE_EXECUTION_CLASS:
        raise ValueError("voice background jobs must use read-only-draft execution")
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    if policy_class not in (AUTO_SAFE_POLICY, APPROVAL_REQUIRED_POLICY):
        raise ValueError(f"invalid policy class: {policy_class}")
    ts = _now(now)
    conn.execute(
        """
        INSERT OR IGNORE INTO voice_jobs
          (message_id, execution_class, policy_class, policy_reason, state, retryable, max_attempts, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'ready', ?, ?, ?, ?)
        """,
        (message_id, execution_class, policy_class, policy_reason[:500], int(retryable), max_attempts, ts, ts),
    )
    return _row(conn, message_id)


def ensure_commitment(
    conn: Any,
    message_id: str,
    *,
    owner: str,
    next_action: str,
    now: float | None = None,
):
    """Capture one pending follow-through item per accepted voice handoff.

    The initial capture is intentionally broad. A dropped voice session must
    not silently lose a material decision because a lightweight listener failed
    to classify it before disconnecting. The voice skill supplies a precise
    owner/next action for material decisions; otherwise the confirmed request
    itself is the conservative next action. Completion never auto-closes this.
    """
    if not owner.strip() or not next_action.strip():
        raise ValueError("commitment owner and next action are required")
    ts = _now(now)
    conn.execute(
        """INSERT OR IGNORE INTO voice_commitments
           (commitment_id, message_id, owner, next_action, status, created_at, updated_at)
           VALUES (?, ?, ?, ?, 'pending', ?, ?)""",
        (f"commit-{message_id}", message_id, owner.strip()[:200], next_action.strip()[:2000], ts, ts),
    )
    return get_commitment(conn, message_id)


def get_commitment(conn: Any, message_id: str):
    return conn.execute("SELECT * FROM voice_commitments WHERE message_id=?", (message_id,)).fetchone()


def open_commitments(conn: Any):
    placeholders = ",".join("?" for _ in OPEN_COMMITMENT_STATES)
    return conn.execute(
        f"SELECT * FROM voice_commitments WHERE status IN ({placeholders}) ORDER BY created_at ASC",
        OPEN_COMMITMENT_STATES,
    ).fetchall()


def update_commitment(
    conn: Any,
    message_id: str,
    *,
    owner: str | None = None,
    next_action: str | None = None,
    status: str | None = None,
    note: str | None = None,
    now: float | None = None,
):
    """Update or explicitly close a locally tracked commitment, never an external task."""
    row = get_commitment(conn, message_id)
    if row is None:
        raise KeyError(message_id)
    new_status = status or row["status"]
    if new_status not in OPEN_COMMITMENT_STATES + TERMINAL_COMMITMENT_STATES:
        raise ValueError(f"invalid commitment status: {new_status}")
    ts = _now(now)
    terminal = ts if new_status in TERMINAL_COMMITMENT_STATES else None
    conn.execute(
        """UPDATE voice_commitments SET owner=?, next_action=?, status=?, note=?,
           updated_at=?, completed_at=? WHERE message_id=?""",
        (
            (owner.strip()[:200] if owner is not None else row["owner"]),
            (next_action.strip()[:2000] if next_action is not None else row["next_action"]),
            new_status,
            (note[:2000] if note is not None else row["note"]),
            ts,
            terminal,
            message_id,
        ),
    )
    return get_commitment(conn, message_id)


def _merge_checkpoint(row: Any, patch: dict[str, Any]) -> dict[str, Any]:
    try:
        current = json.loads(row["checkpoint_json"] or "{}")
    except (TypeError, json.JSONDecodeError):
        current = {}
    current.update(patch)
    return current


def mark_dispatched(conn: Any, message_id: str, dispatch: dict[str, Any], now: float | None = None) -> None:
    row = _row(conn, message_id)
    if row is None:
        raise KeyError(message_id)
    if row["state"] == "done":
        return
    checkpoint = _merge_checkpoint(row, {"dispatch": dispatch, "phase": "dispatched"})
    cur = conn.execute(
        """UPDATE voice_jobs SET state='dispatched', checkpoint_json=?, diagnostic=NULL,
           next_attempt_at=NULL, updated_at=? WHERE message_id=?""",
        (_checkpoint(checkpoint), _now(now), message_id),
    )


def mark_running(
    conn: Any,
    message_id: str,
    *,
    pid: int,
    lease_seconds: int,
    now: float | None = None,
) -> None:
    row = _row(conn, message_id)
    if row is None:
        raise KeyError(message_id)
    ts = _now(now)
    checkpoint = _merge_checkpoint(row, {"phase": "worker-running", "worker_pid": pid})
    cur = conn.execute(
        """UPDATE voice_jobs SET state='running', attempts=attempts+1, worker_pid=?,
           worker_started_at=?, heartbeat_at=?, lease_expires_at=?, checkpoint_json=?,
           diagnostic=NULL, updated_at=? WHERE message_id=? AND state='dispatched'""",
        (pid, ts, ts, ts + lease_seconds, _checkpoint(checkpoint), ts, message_id),
    )
    if cur.rowcount != 1:
        raise RuntimeError(f"job {message_id} was not dispatched")


def heartbeat(conn: Any, message_id: str, *, lease_seconds: int, now: float | None = None) -> None:
    ts = _now(now)
    conn.execute(
        """UPDATE voice_jobs SET heartbeat_at=?, lease_expires_at=?, updated_at=?
           WHERE message_id=? AND state='running'""",
        (ts, ts + lease_seconds, ts, message_id),
    )


def mark_done(conn: Any, message_id: str, *, diagnostic: str = "worker completed", now: float | None = None) -> None:
    ts = _now(now)
    conn.execute(
        """UPDATE voice_jobs SET state='done', worker_pid=NULL, heartbeat_at=?,
           lease_expires_at=NULL, next_attempt_at=NULL, diagnostic=?, completed_at=?, updated_at=?
           WHERE message_id=?""",
        (ts, diagnostic[:2000], ts, ts, message_id),
    )


def mark_needs_review(conn: Any, message_id: str, diagnostic: str, now: float | None = None) -> None:
    ts = _now(now)
    conn.execute(
        """UPDATE voice_jobs SET state='needs_review', worker_pid=NULL, lease_expires_at=NULL,
           diagnostic=?, updated_at=? WHERE message_id=?""",
        (diagnostic[:2000], ts, message_id),
    )


def schedule_retry(conn: Any, message_id: str, diagnostic: str, now: float | None = None) -> bool:
    """Schedule bounded exponential retry, returning whether a retry was armed."""
    row = _row(conn, message_id)
    if row is None:
        raise KeyError(message_id)
    ts = _now(now)
    if not row["retryable"]:
        mark_needs_review(conn, message_id, f"not retryable: {diagnostic}", now=ts)
        return False
    if row["attempts"] >= row["max_attempts"]:
        conn.execute(
            """UPDATE voice_jobs SET state='failed', worker_pid=NULL, lease_expires_at=NULL,
               diagnostic=?, completed_at=?, updated_at=? WHERE message_id=?""",
            (f"retry exhausted after {row['attempts']} attempts: {diagnostic}"[:2000], ts, ts, message_id),
        )
        return False
    delay = min(60 * (2 ** max(0, row["attempts"] - 1)), 3600)
    conn.execute(
        """UPDATE voice_jobs SET state='retry_wait', worker_pid=NULL, heartbeat_at=?,
           lease_expires_at=NULL, next_attempt_at=?, diagnostic=?, updated_at=? WHERE message_id=?""",
        (ts, ts + delay, diagnostic[:2000], ts, message_id),
    )
    return True


def rearm_due(conn: Any, now: float | None = None) -> list[str]:
    """Move due retryable jobs back to dispatched, without re-dispatching a turn."""
    ts = _now(now)
    rows = conn.execute(
        """SELECT message_id FROM voice_jobs
           WHERE state='retry_wait' AND next_attempt_at <= ? AND retryable=1""",
        (ts,),
    ).fetchall()
    ids = [r["message_id"] for r in rows]
    for mid in ids:
        conn.execute(
            """UPDATE voice_jobs SET state='dispatched', next_attempt_at=NULL,
               updated_at=? WHERE message_id=?""",
            (ts, mid),
        )
    return ids


def rows_by_state(conn: Any, states: tuple[str, ...] | list[str]):
    placeholders = ",".join("?" for _ in states)
    return conn.execute(
        f"SELECT * FROM voice_jobs WHERE state IN ({placeholders}) ORDER BY created_at ASC",
        tuple(states),
    ).fetchall()


def checkpoint(row: Any) -> dict[str, Any]:
    try:
        return json.loads(row["checkpoint_json"] or "{}")
    except (TypeError, json.JSONDecodeError):
        return {}
