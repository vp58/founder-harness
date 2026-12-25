#!/usr/bin/env python3
"""Resilient, safety-bounded drainer for the Codex Voice lane.

This module uses the existing ``conversations/state/mq.sqlite3`` queue.  It
adds an *additive companion table in that same database* for checkpoints,
heartbeats and retries.  No worker is launched by a daemon.  ``dispatch`` and
``monitor`` are safe unattended operations, while ``spawn`` is an explicit
operator action that starts a detached worker restricted to research, status
checks and draft preparation until the normal approval gate verifies an exact
approval.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
QUEUE_DIR = _HERE.parent / "conversations" / "scripts" / "queue"
SCRIPTS = _HERE.parent / "conversations" / "scripts"
sys.path.insert(0, str(QUEUE_DIR))
sys.path.insert(0, str(SCRIPTS))
import mq  # noqa: E402
import voice_lifecycle as lifecycle  # noqa: E402
import voice_session  # noqa: E402

VAULT_ROOT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
SPOOL = Path(os.environ.get("CODEX_VOICE_RUNTIME_DIR", str(_HERE / "spool")))
STATUS_ARTIFACT = Path(os.environ.get("CODEX_VOICE_STATUS_ARTIFACT", str(_HERE / "voice-status.md")))
WORKER_RUNNER = _HERE / "worker_runner.py"
HEARTBEAT_LEASE_SECONDS = int(os.environ.get("CODEX_VOICE_HEARTBEAT_LEASE_SECONDS", "180"))


def local_session() -> dict:
    return voice_session.ensure()


def _pid_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def spool_path(message_id: str, *, unattended: bool = False) -> Path:
    suffix = ".auto.md" if unattended else ".md"
    return SPOOL / f"{message_id}{suffix}"


def completion_path(message_id: str) -> Path:
    return SPOOL / f"{message_id}.completion.json"


def worker_log_path(message_id: str) -> Path:
    return SPOOL / f"{message_id}.worker.log"


WORKER_PROMPT_TEMPLATE = """You are a local worker subagent inside Owner's persistent vault-backed voice system. This turn arrived through the Codex Voice Orchestrator and has been detached from the originating voice session.

Safety boundary, non-negotiable: this job is classified as read-only research, status checking, and draft preparation only. Until the existing normal approval gate itself verifies Owner's exact approval, do not send, publish, create or mutate external records, or perform consequential writes. A user request such as \"send it\" means prepare the gated draft and approval request, never send it. Do not bypass hooks, gates, or approval scripts.

Context paths:
- Conversation file: {convo_path}
- Conversation session_id: {session_id}

Owner's confirmed voice turn, already appended exactly once:
---
{body}
---

Steps, in order:
1. Read {convo_path} fully. Resolve likely voice transcription errors from the local transcript. If the target remains ambiguous, record one short clarification needed in stdout and stop.
2. Do only the safe work allowed above. Produce the useful research, status result, or draft in this turn.
3. If the request asks whether something worked or remains actionable, verify at the real end asset or source of truth. Fail closed when it cannot be verified.
4. Write a concise result to stdout only. It is captured locally in the worker log for the next voice session. Do not post to any chat service or append to the transcript.
5. Exit. The lifecycle monitor records your completion. Never mark an external action complete without end-to-end evidence.
"""

UNATTENDED_WORKER_PROMPT_TEMPLATE = """You are an unattended, local-only worker inside Owner's persistent conversation system.

This job has been mechanically classified as auto-safe: read-only research or checks, internal monitoring, local draft/preparation, or durable local commitment recording. Do not send, post, reply, publish, create external drafts or records, access credentials or sensitive data, spend money, take legal/contract action, delete or alter anything, or make irreversible external updates. Do not invoke an approval gate yourself. If the request would require any of those actions, state that it requires explicit approval and stop.

Context paths:
- Conversation file (read-only if needed): {convo_path}
- Voice turn: {body}

Do only the safe research/check/preparation. Write the concise result to stdout. It is captured locally in the worker log and completion artifact for a later voice session. Do not append a transcript and do not contact any chat service, Gmail, Slack, or external system.
"""


def build_worker_prompt(dispatch: dict, body: str, *, unattended: bool = False) -> str:
    if unattended:
        return UNATTENDED_WORKER_PROMPT_TEMPLATE.format(convo_path=dispatch["convo_path"], body=body)
    return WORKER_PROMPT_TEMPLATE.format(
        convo_path=dispatch["convo_path"], session_id=dispatch["session_id"],
        thread_id=dispatch["thread_id"], body=body,
    )


def _dispatch_from_checkpoint(job, row) -> dict | None:
    checkpoint = lifecycle.checkpoint(job)
    data = checkpoint.get("dispatch")
    if not isinstance(data, dict):
        return None
    required = {"convo_path", "session_id", "thread_id"}
    if not required.issubset(data):
        return None
    return data


def _ensure_spool(job, row, *, unattended: bool = False) -> Path:
    path = spool_path(row["message_id"], unattended=unattended)
    if path.exists():
        return path
    dispatch = _dispatch_from_checkpoint(job, row)
    if dispatch is None:
        raise RuntimeError("missing dispatch checkpoint; replay cannot safely rebuild worker prompt")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_worker_prompt(dispatch, row["body"], unattended=unattended))
    return path


def claim_voice_row(conn):
    """Atomically claim one new row on this lane, preserving queue ordering."""
    conn.execute("BEGIN IMMEDIATE;")
    try:
        row = conn.execute(
            """SELECT * FROM messages m WHERE m.state='received' AND m.chat_id=?
               AND NOT EXISTS (SELECT 1 FROM messages b WHERE b.chat_id=m.chat_id
                 AND b.state IN ('claimed','dispatched','spawned'))
               ORDER BY m.received_at ASC, m.rowid ASC LIMIT 1""",
            (voice_session.LANE_ID,),
        ).fetchone()
        if row is None:
            conn.execute("COMMIT;")
            return None
        now = time.time()
        conn.execute("UPDATE messages SET state='claimed', claimed_at=?, attempts=attempts+1, updated_at=? WHERE message_id=?", (now, now, row["message_id"]))
        conn.execute("COMMIT;")
    except Exception:
        conn.execute("ROLLBACK;")
        raise
    return mq.get(conn, row["message_id"])


def _queue_row(conn, message_id: str):
    row = mq.get(conn, message_id)
    if row is None:
        raise RuntimeError(f"shared queue row vanished: {message_id}")
    return row


def _reconcile_completion(conn, job, now: float) -> str | None:
    """Consume a detached worker completion artifact exactly once."""
    mid = job["message_id"]
    artifact = completion_path(mid)
    if not artifact.exists():
        return None
    try:
        result = json.loads(artifact.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        lifecycle.mark_needs_review(conn, mid, f"unreadable worker completion artifact: {exc}", now=now)
        mq.mark_errored(conn, mid, "unreadable worker completion artifact")
        return "needs_review"
    rc = result.get("returncode")
    diagnostic = str(result.get("diagnostic") or f"worker exited {rc}")
    if rc == 0:
        lifecycle.mark_done(conn, mid, diagnostic=diagnostic, now=now)
        mq.mark_done(conn, mid)
        return "done"
    armed = lifecycle.schedule_retry(conn, mid, diagnostic, now=now)
    if not armed:
        mq.mark_errored(conn, mid, diagnostic)
        return "failed"
    return "retry_wait"


def recover(conn, *, now: float | None = None) -> dict:
    """Safely reconcile interrupted voice jobs and re-arm only retryable work."""
    ts = time.time() if now is None else now
    session = local_session()
    lifecycle.init(conn)
    rearmed_claims = []
    # Generic queue recovery is limited to claimed. Restrict output to this lane.
    for mid in mq.recover_stale(conn):
        row = mq.get(conn, mid)
        if row and str(row["chat_id"]) == voice_session.LANE_ID:
            lifecycle.ensure(conn, mid)
            rearmed_claims.append(mid)

    # Bootstrap records for rows created before this lifecycle version. A prior
    # spawned row lacks a PID/completion proof, so it is intentionally review-only.
    legacy_review = []
    rows = conn.execute("SELECT * FROM messages WHERE chat_id=? AND state IN ('dispatched','spawned')", (voice_session.LANE_ID,)).fetchall()
    for row in rows:
        job = lifecycle.get(conn, row["message_id"])
        if job is None:
            lifecycle.ensure(conn, row["message_id"])
            if row["state"] == "spawned":
                lifecycle.mark_needs_review(conn, row["message_id"], "legacy spawned row has no liveness metadata; not replayed to avoid duplicate work", now=ts)
                legacy_review.append(row["message_id"])
            else:
                if not row["session_id"] or not row["thread_id"]:
                    lifecycle.mark_needs_review(conn, row["message_id"], "legacy dispatched row lacks session/thread checkpoint; not replayed", now=ts)
                    legacy_review.append(row["message_id"])
                else:
                    lifecycle.mark_dispatched(conn, row["message_id"], {
                        "session_id": row["session_id"] or session["session_id"],
                        "thread_id": "local-vault",
                        "convo_path": session["transcript"],
                    }, now=ts)

    reconciled = []
    dispatch_ready = []
    for job in lifecycle.rows_by_state(conn, ("dispatched",)):
        row = mq.get(conn, job["message_id"])
        if row is None:
            lifecycle.mark_needs_review(conn, job["message_id"], "shared queue row missing for dispatched job", now=ts)
            continue
        try:
            _ensure_spool(job, row)
            dispatch_ready.append(job["message_id"])
        except Exception as exc:
            lifecycle.mark_needs_review(conn, job["message_id"], f"cannot safely recover dispatched checkpoint: {exc}", now=ts)
    for job in lifecycle.rows_by_state(conn, ("running",)):
        outcome = _reconcile_completion(conn, job, ts)
        if outcome:
            reconciled.append({"message_id": job["message_id"], "outcome": outcome})
            continue
        if _pid_alive(job["worker_pid"]):
            lifecycle.heartbeat(conn, job["message_id"], lease_seconds=HEARTBEAT_LEASE_SECONDS, now=ts)
            continue
        # A missing PID is proof the detached worker is no longer alive. Re-run
        # only safe, retryable jobs. The old process cannot duplicate the retry.
        armed = lifecycle.schedule_retry(conn, job["message_id"], "worker process is no longer alive and produced no completion artifact", now=ts)
        if not armed:
            mq.mark_errored(conn, job["message_id"], "worker died and retry budget exhausted")
        reconciled.append({"message_id": job["message_id"], "outcome": "retry_wait" if armed else "failed"})

    due = lifecycle.rearm_due(conn, now=ts)
    return {"rearmed_claims": rearmed_claims, "recovered_dispatched": dispatch_ready, "rearmed_workers": due, "reconciled": reconciled, "legacy_needs_review": legacy_review}


def _standing_for_status() -> dict:
    return local_session()


def _status(conn, *, write_artifact: bool, read_only: bool = False, db_path: str | None = None) -> dict:
    standing = _standing_for_status()
    if not read_only:
        lifecycle.init(conn)
    metrics = mq.metrics(conn)
    try:
        jobs = conn.execute("SELECT * FROM voice_jobs ORDER BY created_at DESC LIMIT 50").fetchall()
    except sqlite3.OperationalError:
        jobs = []
    action_states = {"failed", "needs_review"}
    action_needed = [dict(j) for j in jobs if j["state"] in action_states]
    try:
        commitments = lifecycle.open_commitments(conn)
    except sqlite3.OperationalError:
        commitments = []
    result = {
        "voice_session": {k: standing[k] for k in ("session_id", "lane_id", "transcript")},
        "queue_db": str(mq._db_path(db_path)),
        "queue_metrics": metrics,
        "voice_jobs": [{k: r[k] for k in ("message_id", "state", "policy_class", "policy_reason", "attempts", "max_attempts", "next_attempt_at", "worker_pid", "heartbeat_at", "diagnostic")} for r in jobs],
        "action_needed": [{"message_id": r["message_id"], "state": r["state"], "diagnostic": r["diagnostic"]} for r in action_needed],
        "pending_commitments": [{k: r[k] for k in ("commitment_id", "message_id", "owner", "next_action", "status", "note", "updated_at")} for r in commitments],
    }
    if write_artifact:
        _write_status_artifact(result)
    return result


def _open_immutable_status_db(db_path: str | None):
    """Read an SQLite status snapshot when the sandbox cannot create WAL files.

    This fallback is status-only. It is intentionally never used for dispatch,
    recovery, or mutation, which require the normal locking connection.
    """
    path = mq._db_path(db_path).resolve()
    uri = f"file://{path}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _write_status_artifact(status: dict) -> None:
    """A concise, local handoff for the next voice session. No notification/send."""
    STATUS_ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    jobs = status["voice_jobs"]
    action = status["action_needed"]
    commitments = status["pending_commitments"]
    auto_safe = [j for j in jobs if j["policy_class"] == lifecycle.AUTO_SAFE_POLICY]
    approval_required = [j for j in jobs if j["policy_class"] != lifecycle.AUTO_SAFE_POLICY]
    lines = ["# Codex Voice status", "", f"Updated: {time.strftime('%Y-%m-%d %H:%M:%S %z')}", "", f"Queue DB: `{status['queue_db']}`", f"Voice session: `{status['voice_session']['session_id']}`", f"Transcript: `{status['voice_session']['transcript']}`", f"Voice jobs tracked: {len(jobs)}", f"Policy: {len(auto_safe)} auto-safe local-only; {len(approval_required)} approval-required.", ""]
    if action:
        lines += ["## Action needed", ""]
        for item in action:
            lines.append(f"- `{item['message_id']}`: {item['state']}. {item['diagnostic'] or 'No diagnostic recorded.'}")
    else:
        lines += ["## Action needed", "", "None. No voice job is terminally failed or awaiting manual safety review."]
    lines += ["", "## Pending commitments", ""]
    if commitments:
        for item in commitments:
            lines.append(f"- `{item['commitment_id']}` [{item['status']}] owner: {item['owner']}. Next: {item['next_action']}")
    else:
        lines.append("None. Every captured voice commitment is completed or explicitly closed.")
    running = [j for j in jobs if j["state"] == "running"]
    queued = [j for j in jobs if j["state"] in ("ready", "dispatched", "retry_wait")]
    lines += ["", "## Recovery summary", "", f"Running: {len(running)}. Ready or waiting: {len(queued)}. Open commitments: {len(commitments)}. The watchdog only monitors and re-arms safe retryable work; it never spawns workers, creates external tasks, or sends messages. Auto-safe workers, if explicitly enabled, are local-only and never post results externally.", ""]
    STATUS_ARTIFACT.write_text("\n".join(lines))


def cmd_dispatch(conn, max_rows: int) -> dict:
    session = local_session()
    lifecycle.init(conn)
    processed = []
    for _ in range(max_rows):
        row = claim_voice_row(conn)
        if row is None:
            break
        lifecycle.ensure(conn, row["message_id"])
        try:
            # Direct local dispatch: append once to the vault transcript and
            # persist the checkpoint. No Discord API, thread, or listener.
            transcript = Path(session["transcript"])
            transcript.parent.mkdir(parents=True, exist_ok=True)
            with transcript.open("a") as out:
                out.write(f"\n## Voice handoff {row['message_id']}\n\n{row['body']}\n")
            dispatch = {"session_id": session["session_id"], "thread_id": "local-vault", "convo_path": str(transcript)}
            mq.mark_dispatched(conn, row["message_id"], session_id=session["session_id"], thread_id="local-vault")
            lifecycle.mark_dispatched(conn, row["message_id"], dispatch)
            path = spool_path(row["message_id"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(build_worker_prompt(dispatch, row["body"]))
            processed.append({"message_id": row["message_id"], "state": "dispatched", "spool": str(path)})
        except Exception as exc:
            # drainer already releases a claimed row on dispatch failure. Keep a
            # diagnostic checkpoint for recovery/status without declaring success.
            job = lifecycle.get(conn, row["message_id"])
            if job:
                lifecycle.schedule_retry(conn, row["message_id"], f"dispatch failed: {exc}")
            processed.append({"message_id": row["message_id"], "state": "retry_wait", "error": str(exc)})
    return {"dispatched": processed, "count": len(processed)}


def cmd_spawn(conn, message_id: str, dry_run: bool, *, unattended: bool = False) -> dict:
    lifecycle.init(conn)
    row = _queue_row(conn, message_id)
    job = lifecycle.get(conn, message_id)
    if job is None:
        return {"error": "no voice lifecycle record; run replay or dispatch first"}
    if job["state"] != "dispatched":
        return {"error": f"job is {job['state']}, expected dispatched"}
    if unattended and job["policy_class"] != lifecycle.AUTO_SAFE_POLICY:
        return {"error": "unattended launch refused: job is approval_required", "policy_class": job["policy_class"], "policy_reason": job["policy_reason"]}
    prompt = _ensure_spool(job, row, unattended=unattended)
    if dry_run:
        return {"would_spawn": message_id, "spool": str(prompt), "execution_class": job["execution_class"], "policy_class": job["policy_class"], "unattended": unattended}
    completion = completion_path(message_id)
    log = worker_log_path(message_id)
    command = [sys.executable, str(WORKER_RUNNER), "--message-id", message_id, "--prompt", str(prompt), "--completion", str(completion), "--log", str(log), "--vault-root", str(VAULT_ROOT)]
    proc = subprocess.Popen(command, cwd=str(_HERE), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
    lifecycle.mark_running(conn, message_id, pid=proc.pid, lease_seconds=HEARTBEAT_LEASE_SECONDS)
    mq.mark_spawned(conn, message_id)
    return {"message_id": message_id, "spawned": True, "worker_pid": proc.pid, "completion": str(completion), "log": str(log), "policy_class": job["policy_class"], "unattended": unattended}


def cmd_auto(conn, max_rows: int, dry_run: bool) -> dict:
    """Run only mechanically auto-safe jobs with a local-only worker prompt."""
    recovery = recover(conn)
    dispatched = cmd_dispatch(conn, max_rows)
    jobs = lifecycle.rows_by_state(conn, ("dispatched",))
    launches = []
    for job in jobs:
        if len(launches) >= max_rows:
            break
        if job["policy_class"] == lifecycle.AUTO_SAFE_POLICY:
            launches.append(cmd_spawn(conn, job["message_id"], dry_run, unattended=True))
    return {"recovery": recovery, "dispatch": dispatched, "auto_launches": launches, "policy": "auto-safe jobs run local-only; approval-required jobs remain dispatched for explicit operator action"}


def cmd_commitment_update(conn, args) -> dict:
    lifecycle.init(conn)
    try:
        updated = lifecycle.update_commitment(
            conn,
            args.message_id,
            owner=args.owner,
            next_action=args.next_action,
            status=args.status,
            note=args.note,
        )
    except (KeyError, ValueError) as exc:
        return {"error": str(exc)}
    return {"commitment": dict(updated)}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="drain_voice", description=__doc__)
    parser.add_argument("--db", default=None, help="Override shared queue DB path. Useful for supervised diagnostics/tests.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("replay", help="Safely reconcile stale lifecycle state and re-arm eligible retries.")
    sub.add_parser("status", help="Print the durable queue/lifecycle status.")
    sub.add_parser("commitments", help="List pending material decisions and follow-through items.")
    sub.add_parser("monitor", help="Run recovery, write voice-status.md, and surface stalled voice intents to Owner's control channel. Never spawns a worker and never sends to a third party.")
    auto = sub.add_parser("auto", help="Run auto-safe jobs only, with a local-only worker. Never sends or posts.")
    auto.add_argument("--max", type=int, default=20)
    auto.add_argument("--dry-run", action="store_true")
    dispatch = sub.add_parser("dispatch", help="Safely append queued voice turns and spool worker prompts.")
    dispatch.add_argument("--max", type=int, default=20)
    spawn = sub.add_parser("spawn", help="Explicitly launch one detached safe worker.")
    spawn.add_argument("--message-id", required=True)
    spawn.add_argument("--dry-run", action="store_true")
    commitment = sub.add_parser("commitment-update", help="Update or explicitly close a local voice commitment. No external task is created.")
    commitment.add_argument("--message-id", required=True)
    commitment.add_argument("--owner", default=None)
    commitment.add_argument("--next-action", default=None)
    commitment.add_argument("--status", default=None, choices=list(lifecycle.OPEN_COMMITMENT_STATES + lifecycle.TERMINAL_COMMITMENT_STATES))
    commitment.add_argument("--note", default=None)
    args = parser.parse_args(argv)

    try:
        conn = mq.connect(args.db)
        read_only = False
    except sqlite3.OperationalError as exc:
        if args.cmd != "status":
            print(json.dumps({"error": f"cannot open shared queue DB for mutation: {mq._db_path(args.db)} ({exc})"}), file=sys.stderr)
            return 3
        try:
            conn = _open_immutable_status_db(args.db)
            read_only = True
        except sqlite3.OperationalError:
            print(json.dumps({"error": f"cannot open shared queue DB: {mq._db_path(args.db)} ({exc})"}), file=sys.stderr)
            return 3
    try:
        if args.cmd == "replay":
            out = recover(conn)
        elif args.cmd == "status":
            out = _status(conn, write_artifact=False, read_only=read_only, db_path=args.db)
            if read_only:
                out["status_mode"] = "read-only immutable snapshot, normal WAL connection unavailable in this environment"
        elif args.cmd == "commitments":
            lifecycle.init(conn)
            out = {"pending_commitments": [dict(row) for row in lifecycle.open_commitments(conn)]}
        elif args.cmd == "monitor":
            out = {"recovery": recover(conn), "status": _status(conn, write_artifact=True, db_path=args.db)}
            # Surface dictated intents that dispatched but were never spawned.
            # The local lane needs an explicit operator spawn, so without this
            # they wait forever and the only trace is a local status file
            # that may go unread. Surface stalled instructions promptly to
            # prevent silent delays. Failure here must never take the
            # watchdog down, so it is caught and reported inline.
            try:
                import notify as _notify
                out["stall_notice"] = _notify.notify_stalled(dry_run=False, db_path=args.db)
            except Exception as exc:  # noqa: BLE001
                out["stall_notice"] = {"error": f"{type(exc).__name__}: {exc}"}
        elif args.cmd == "dispatch":
            out = cmd_dispatch(conn, args.max)
        elif args.cmd == "commitment-update":
            out = cmd_commitment_update(conn, args)
        elif args.cmd == "auto":
            out = cmd_auto(conn, args.max, args.dry_run)
        else:
            out = cmd_spawn(conn, args.message_id, args.dry_run)
    finally:
        conn.close()
    print(json.dumps(out, indent=2, default=str))
    return 2 if isinstance(out, dict) and out.get("error") else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
