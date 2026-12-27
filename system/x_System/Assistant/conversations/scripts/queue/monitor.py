#!/usr/bin/env python3
"""Backlog observability + alerting for the cx-chat queue (Council Phase 1/5).

Emits the real measured numbers the council asked for and alerts when they cross
thresholds:

    oldest_unacked_age      PAGE  -> intake is down / the human is being ignored
    oldest_undispatched_age WARN  -> the drainer is falling behind
    queue_depth / errored   context

Designed to run from launchd on a short interval (like the existing 5-minute
healthcheck). Alerts go to the #errors Discord channel via the existing
send_message.py. Fail-open: a monitor that cannot read the DB warns to stderr
but never crashes the box.

The undispatched-age WARN fires ONLY for a message the drainer could dispatch
right now (its thread has nothing in flight). A message correctly serialized
behind an in-flight same-thread predecessor (one-in-flight-per-thread) is not
the drainer falling behind, so it does not count (mq.metrics enforces this). A
genuinely STUCK in-flight worker is caught separately by oldest_inflight_age at
a much higher threshold, so normal long tasks (renders) don't false-alarm.

Thresholds are env-overridable so they can be tuned without code edits:
    CX_CHAT_PAGE_UNACKED_SEC      (default 120)
    CX_CHAT_WARN_UNDISPATCHED_SEC (default 180)
    CX_CHAT_WARN_INFLIGHT_SEC     (default 1800)
    CX_CHAT_WARN_DEPTH            (default 25)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
import mq  # noqa: E402

VAULT_ROOT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
SEND = VAULT_ROOT / "x_System/Skills/utilities/api/discord-api/scripts/send_message.py"
ERRORS_CHANNEL = "100000000007366903"
METRICS_LOG = VAULT_ROOT / "x_System/Assistant/conversations/logs/queue-metrics.jsonl"
# Sidecar de-dupe state for the in-flight WARN so one stuck row alerts once (and
# then only every RE_ALERT_INFLIGHT_SEC) instead of re-posting every 300s run for
# the row's entire life. Lives next to queue-metrics.jsonl in monitor's own logs.
ALERT_STATE = VAULT_ROOT / "x_System/Assistant/conversations/logs/queue-monitor-alert-state.json"

PAGE_UNACKED = float(os.environ.get("CX_CHAT_PAGE_UNACKED_SEC", "120"))
WARN_UNDISPATCHED = float(os.environ.get("CX_CHAT_WARN_UNDISPATCHED_SEC", "180"))
WARN_INFLIGHT = float(os.environ.get("CX_CHAT_WARN_INFLIGHT_SEC", "5400"))
WARN_DEPTH = int(os.environ.get("CX_CHAT_WARN_DEPTH", "25"))
# How often to RE-alert on the SAME still-stuck in-flight row (seconds). A
# genuinely hung worker still nags at this cadence; it just no longer spams the
# identical WARN every 300s run. Default 6h.
RE_ALERT_INFLIGHT = float(os.environ.get("CX_CHAT_REALERT_INFLIGHT_SEC", "21600"))
# Same rate-limit for the unacked PAGE. It had none, so ONE row that could never
# be acked could otherwise post an identical PAGE every 300s run.
# This does NOT silence the alert: a NEW oldest-unacked row
# pages immediately, and the same still-unacked row keeps nagging at this
# cadence. Default 1h, tighter than in-flight because PAGE is higher severity.
RE_ALERT_UNACKED = float(os.environ.get("CX_CHAT_REALERT_UNACKED_SEC", "3600"))
# Apply the same rate limit to the undispatched WARN so one
# undrained claimable row cannot repeat the warning every 300s run. A NEW
# oldest-undispatched row still warns immediately. Default 1h.
RE_ALERT_UNDISPATCHED = float(os.environ.get("CX_CHAT_REALERT_UNDISPATCHED_SEC", "3600"))


def _alert(text: str) -> None:
    try:
        subprocess.run(
            ["python3", str(SEND), "--channel-id", ERRORS_CHANNEL, "--message", text],
            capture_output=True, text=True, timeout=20, check=False,
        )
    except Exception as e:  # pragma: no cover
        print(f"alert send failed: {e}", file=sys.stderr)


def _log_metrics(m: dict) -> None:
    try:
        METRICS_LOG.parent.mkdir(parents=True, exist_ok=True)
        rec = dict(m)
        rec["at"] = time.time()
        with METRICS_LOG.open("a") as f:
            f.write(json.dumps(rec) + "\n")
    except Exception:
        pass


def _load_alert_state() -> dict:
    try:
        return json.loads(ALERT_STATE.read_text())
    except Exception:
        return {}


def _save_alert_state(state: dict) -> None:
    try:
        ALERT_STATE.parent.mkdir(parents=True, exist_ok=True)
        ALERT_STATE.write_text(json.dumps(state))
    except Exception:
        pass


def _oldest_unacked_id(conn) -> "str | None":
    """message_id of the oldest still-unacked row (the one metrics ages).

    Same source of truth mq.metrics uses for oldest_unacked_age, so the identity
    always matches the age we page on.
    """
    r = conn.execute(
        "SELECT message_id FROM messages WHERE acked_at IS NULL "
        "AND state='received' ORDER BY received_at ASC LIMIT 1"
    ).fetchone()
    return r["message_id"] if r else None


def _oldest_undelivered_inflight(conn, now: float) -> "tuple[str | None, float]":
    """(message_id, age) of the oldest in-flight row whose worker has NOT yet
    delivered, or (None, 0.0).

    A row whose transcript already ends in a 'claude' turn has delivered its
    reply; it is only waiting for mq.reap_spawned to mark it done (the listener
    rarely calls mark-done). That is reaper lag, not a hung worker, so it must
    not fire the "worker may be hung" WARN.
    Same age anchor as mq.metrics.
    """
    rows = conn.execute(
        "SELECT message_id, session_id, received_at, "
        "COALESCE(claimed_at, dispatched_at, received_at) AS anchor "
        "FROM messages WHERE state IN ('claimed','dispatched','spawned') "
        "ORDER BY anchor ASC"
    ).fetchall()
    for r in rows:
        # A reply after this message counts even when a later user
        # message is now the last turn (mq._replied_after).
        if mq.delivery_proven(r):
            continue
        return r["message_id"], max(0.0, now - (r["anchor"] or now))
    return None, 0.0


def _inflight_suppression(prev: "dict | None", inflight_id: "str | None",
                          now: float) -> "tuple[bool, dict | None]":
    """Decide whether to suppress the in-flight WARN and return the new state.

    prev is the last recorded {"id", "last_alert_at"} (or None). inflight_id is
    the oldest stuck row THIS run when it is over threshold, else None. Fires when
    a different row is stuck, or the same row crosses the re-alert interval; keeps
    quiet in between so a single hung worker cannot spam every run. When nothing
    is stuck, the state is cleared so a later, distinct stuck row alerts fresh.
    """
    if inflight_id is None:
        return True, None
    if (prev and prev.get("id") == inflight_id
            and (now - float(prev.get("last_alert_at", 0))) < RE_ALERT_INFLIGHT):
        return True, prev
    return False, {"id": inflight_id, "last_alert_at": now}


def _unacked_suppression(prev: "dict | None", unacked_id: "str | None",
                         now: float) -> "tuple[bool, dict | None]":
    """Same contract as _inflight_suppression, for the unacked PAGE."""
    if unacked_id is None:
        return True, None
    if (prev and prev.get("id") == unacked_id
            and (now - float(prev.get("last_alert_at", 0))) < RE_ALERT_UNACKED):
        return True, prev
    return False, {"id": unacked_id, "last_alert_at": now}


def _undispatched_suppression(prev: "dict | None", row_id: "str | None",
                              now: float) -> "tuple[bool, dict | None]":
    """Same contract as _inflight_suppression, for the undispatched WARN."""
    if row_id is None:
        return True, None
    if (prev and prev.get("id") == row_id
            and (now - float(prev.get("last_alert_at", 0))) < RE_ALERT_UNDISPATCHED):
        return True, prev
    return False, {"id": row_id, "last_alert_at": now}


def check(alert: bool = True) -> dict:
    conn = mq.connect()
    now = time.time()
    try:
        # Reap genuinely-orphaned 'spawned' rows FIRST, before metrics, so a lane
        # freed this run is immediately reflected (and a real backlog behind an
        # orphan stops false-alarming). Conservative + delivery-proven: see
        # mq.reap_spawned. This is the listener-independent closure of the
        # spawned->done leak; monitor.py already runs under launchd on a short
        # interval, so orphans can never accumulate silently again.
        reaped_info = {"reaped": [], "skipped": []}
        try:
            reaped_info = mq.reap_spawned(conn, now=now)
        except Exception as e:  # never let the reaper crash the monitor
            print(f"reap_spawned failed: {e}", file=sys.stderr)

        # A message whose worker was never started goes back in the queue.
        try:
            mq.requeue_unlaunched(conn, now=now)
        except Exception as e:
            print(f"requeue_unlaunched failed: {e}", file=sys.stderr)

        # Then dead-letter rows that are far too old AND not delivery-proven.
        # These are undelivered messages whose worker died; leaving them in
        # flight blocked their thread lane forever and re-fired the in-flight
        # WARN every interval. Dead-lettering unblocks the lane and pages once.
        stalled_info = {"stalled": []}
        try:
            stalled_info = mq.reap_stalled(conn, now=now)
        except Exception as e:
            print(f"reap_stalled failed: {e}", file=sys.stderr)

        m = mq.metrics(conn)
        m["reaped"] = reaped_info
        m["stalled"] = stalled_info
        # Pull the errored rows that have not yet had their dead-letter WARN
        # emitted. Only these page; a handled-but-errored row that already paged
        # is acked below so it cannot re-warn every interval forever.
        unacked_errored = mq.errored_unacked(conn)
        unacked_ids = [r["message_id"] for r in unacked_errored]

        # In-flight WARN de-dupe. mq.metrics already recomputes oldest_inflight_age
        # LIVE from mq.sqlite3 every run, so a cleared row drops to 0 instantly and
        # never re-warns. What was missing was rate-limiting: a row genuinely stuck
        # for hours re-posted the identical WARN every 300s run. Alert once per
        # stuck row, then only every RE_ALERT_INFLIGHT_SEC, keyed on the row's id.
        state = _load_alert_state()
        und_id, und_age = _oldest_undelivered_inflight(conn, now)
        m["oldest_undelivered_inflight_age"] = und_age
        inflight_over = und_age >= WARN_INFLIGHT
        inflight_id = und_id if inflight_over else None
        suppress_inflight, new_inflight_state = _inflight_suppression(
            state.get("inflight"), inflight_id, now
        )

        unacked_over = m.get("oldest_unacked_age", 0.0) >= PAGE_UNACKED
        unacked_row_id = _oldest_unacked_id(conn) if unacked_over else None
        suppress_unacked, new_unacked_state = _unacked_suppression(
            state.get("unacked"), unacked_row_id, now
        )

        undisp_over = m.get("oldest_undispatched_age", 0.0) >= WARN_UNDISPATCHED
        undisp_id = mq.oldest_undispatched(conn)[0] if undisp_over else None
        suppress_undisp, new_undisp_state = _undispatched_suppression(
            state.get("undispatched"), undisp_id, now
        )

        alerts = _build_alerts(m, unacked_ids, suppress_inflight=suppress_inflight,
                               suppress_unacked=suppress_unacked,
                               suppress_undispatched=suppress_undisp)

        if alert:
            for a in alerts:
                _alert(a)
            # Ack the dead-letters we just paged on so the siren stops. A NEW
            # errored row still pages once (it starts unacked); mark_errored
            # resets the ack so a row that re-errors pages again.
            if unacked_ids:
                mq.ack_dead_letters(conn, unacked_ids)
            # Persist the in-flight de-dupe state (records this run's alert time or
            # clears it when nothing is stuck) so the next run knows to stay quiet.
            state["inflight"] = new_inflight_state
            state["unacked"] = new_unacked_state
            state["undispatched"] = new_undisp_state
            _save_alert_state(state)
    finally:
        conn.close()
    _log_metrics(m)

    m["alerts"] = alerts
    return m


def _build_alerts(m: dict, unacked_errored_ids: list,
                  suppress_inflight: bool = False,
                  suppress_unacked: bool = False,
                  suppress_undispatched: bool = False) -> list:
    alerts = []
    if not suppress_unacked and m["oldest_unacked_age"] >= PAGE_UNACKED:
        alerts.append(
            f"PAGE cx-chat intake: oldest unacked message is "
            f"{int(m['oldest_unacked_age'])}s old (threshold {int(PAGE_UNACKED)}s). "
            f"The eye reaction is not firing. {m['received_depth']} message(s) waiting."
        )
    if not suppress_undispatched and m["oldest_undispatched_age"] >= WARN_UNDISPATCHED:
        alerts.append(
            f"WARN cx-chat drainer: oldest undispatched message is "
            f"{int(m['oldest_undispatched_age'])}s old (threshold {int(WARN_UNDISPATCHED)}s). "
            f"queue_depth={m['queue_depth']}."
        )
    inflight_age = m.get("oldest_undelivered_inflight_age",
                         m.get("oldest_inflight_age", 0.0))
    if not suppress_inflight and inflight_age >= WARN_INFLIGHT:
        alerts.append(
            f"WARN cx-chat worker: a message has been in flight with no reply "
            f"for {int(inflight_age)}s (threshold {int(WARN_INFLIGHT)}s). "
            f"A worker may be hung. inflight_depth={m['inflight_depth']}."
        )
    # Alert on ACTIONABLE backlog (received/claimed/dispatched), not raw
    # queue_depth. queue_depth includes 'spawned', which is not backlog: the
    # worker never marks the queue done, so a spawned row only clears when the
    # reaper collects it. Alerting on queue_depth therefore paged on reaper lag
    # and generated hundreds of false "queue depth >= 25" messages in #errors.
    backlog = m.get("backlog_depth", m["queue_depth"])
    if backlog >= WARN_DEPTH:
        alerts.append(
            f"WARN cx-chat backlog depth {backlog} >= {WARN_DEPTH}. "
            f"by_state={m['by_state']}."
        )
    if unacked_errored_ids:
        alerts.append(
            f"WARN cx-chat dead-letter: {len(unacked_errored_ids)} errored "
            f"message(s) need attention: {', '.join(unacked_errored_ids)}."
        )

    return alerts


if __name__ == "__main__":
    out = check(alert="--no-alert" not in sys.argv)
    print(json.dumps(out, indent=2))
