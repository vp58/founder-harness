#!/usr/bin/env python3
"""Safety-net reconciler for the cx-chat queue.

Why this exists
----------------
A reconciliation sweep can find messages that never got the
eye-emoji ack, a queue row, or a reply. Diagnose these gaps by checking
the cx-chat healthcheck log
(x_System/Assistant/scripts/healthcheck/cx-chat-healthcheck.log):

  - Messages can arrive during a listener outage
    (listener process dead, tmux session stale). The healthcheck can detect
    and restart the listener, but messages sent during the outage
    may still need to be recovered.
  - Other messages can disappear during intake even when
    there is no corresponding
    logged healthcheck restart or Discord-plugin outage. These losses
    can occur when messages are handled inline or missed during a
    burst of several messages. Enforce the queue-first intake+drainer
    protocol to reduce this risk.

So the failure modes are (a) infra outages that predate a message's ack, and
(b) messages that simply never got intake-ed even while the listener was
alive. Both leave the same fingerprint: a message authored by Owner, in a
channel/thread we own, with no row in the queue DB. This script finds that
fingerprint and repairs it.

What it does, every run
------------------------
1. Build the candidate list of chat_ids to check: the #chat channel itself,
   plus every thread_id in the conversation registry whose last_message_at
   is within RECENT_HOURS (default 6h) -- cheap proxy for "active thread"
   without needing a Discord "list threads" call this skill doesn't expose.
2. For each candidate, fetch recent messages via the discord-api skill's
   noninteractive token path (fetch_messages.py, System-keychain backed,
   never triggers a prompt).
3. Keep messages authored by Owner (OWNER_DISCORD_ID), older than
   MIN_AGE_SECONDS (default 180s, so we never race the live listener's own
   intake) but newer than MAX_AGE_HOURS (default 48h, so reactivating an old
   thread never resurrects its pre-queue history), that have no row in the
   queue DB (mq.get returns None).
4. Call intake.handle_inbound for each recovered message. That is the same
   idempotent call the live listener makes, so it adds the eye reaction and
   the durable row with no LLM involved and no double-ack risk.
5. Post one short note to #errors per THREAD that had a recovery, naming the
   thread and how many messages it recovered.

Idempotent and safe to run concurrently with the live listener: intake is
idempotent on message_id, this script never mutates anything the listener
owns, and worst case it and the listener both call handle_inbound for the
same message at nearly the same time, which mq.enqueue's INSERT OR IGNORE
already tolerates.

Rate limits: one fetch_messages.py call per candidate chat_id, paced by
REQUEST_SLEEP_SECONDS between calls (well under Discord's per-route limits
for a GET at this volume).

THREAD GUARD: a queue row is not a reply. On the same messages this
pass already fetched, thread_guard.py checks the thread itself: a message of
Owner's with no reply after it and no live worker for 10 minutes is restarted
(bounded, one-line note in the thread, detail in #errors). The same pass warns
#errors once when a Claude sign-in is within 12 hours of its end date.
RECONCILER_GUARD=0 switches this off.

WAKE CHECK: when the host sleeps, the registry
cannot track activity in older threads, so RECENT_HOURS alone may miss
them. When the last finished pass is more than WAKE_GAP_SECONDS ago, this pass
also asks Discord which threads got a message since then and checks those too.
The time of the last pass moves on only when that whole check worked, so a
failed one is tried again on the next pass.

DRAINING: this script never posts into a thread to wake the listener. The
listener's Section 0 ignores every message authored by the bot account, so a
nudge from this script (also posted as the bot) would never be seen and would
only add noise to Owner's threads. Draining a row this script recovers is the
listener session's responsibility: it drains on its next inbound message as
usual, and/or via its own pending-row watcher on the listener side. This
script exposes `--pending-count`, a cheap one-line JSON read of how many rows
are currently ready-and-unclaimed, for the listener session to poll and decide
when to run drain-one on its own initiative. See `pending_count()` below.
"""
from __future__ import annotations

import argparse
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
import intake  # noqa: E402

VAULT_ROOT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
CONVERSATIONS_DIR = VAULT_ROOT / "x_System/Assistant/conversations"
REGISTRY_PATH = CONVERSATIONS_DIR / "_registry.json"
CONVO_CLI = CONVERSATIONS_DIR / "scripts/cli.py"
DISCORD_SCRIPTS = VAULT_ROOT / "x_System/Skills/utilities/api/discord-api/scripts"
FETCH_MESSAGES = DISCORD_SCRIPTS / "fetch_messages.py"
SEND_MESSAGE = DISCORD_SCRIPTS / "send_message.py"

CHAT_CHANNEL = "100000000004857199"
ERRORS_CHANNEL = "100000000007366903"
OWNER_DISCORD_ID = "000000000000000000"

RECENT_HOURS = float(os.environ.get("RECONCILER_RECENT_HOURS", "6"))
MIN_AGE_SECONDS = int(os.environ.get("RECONCILER_MIN_AGE_SECONDS", "180"))
# Upper bound on how old a message may be and still be recovered.
# Without it, reactivating an old thread can make historical messages
# eligible for recovery. In particular, messages among the
# last FETCH_LIMIT that predate the queue can look
# "missing" and be acknowledged and queued again, requiring
# manual cleanup and triggering #errors. A missed live message is typically
# minutes or hours old, so treat older messages as history.
MAX_AGE_HOURS = float(os.environ.get("RECONCILER_MAX_AGE_HOURS", "48"))
REQUEST_SLEEP_SECONDS = float(os.environ.get("RECONCILER_REQUEST_SLEEP_SECONDS", "1.2"))
FETCH_LIMIT = int(os.environ.get("RECONCILER_FETCH_LIMIT", "50"))
FETCH_TIMEOUT_SECONDS = int(os.environ.get("RECONCILER_FETCH_TIMEOUT_SECONDS", "45"))
GUILD_ID = "100000000004640619"
WAKE_GAP_SECONDS = int(os.environ.get("RECONCILER_WAKE_GAP_SECONDS", "900"))
WAKE_OVERLAP_SECONDS = 600
LAST_PASS_PATH = CONVERSATIONS_DIR / "state/reconciler-last-pass.json"
LOG_PATH = VAULT_ROOT / "x_System/Assistant/conversations/scripts/queue/reconciler.log"


def _log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S %Z')}] {msg}"
    try:
        with open(LOG_PATH, "a") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    print(line, file=sys.stderr)


def _discord_snowflake_ts(snowflake: str) -> float:
    """Discord epoch (2015-01-01) is embedded in the top 42 bits of a snowflake."""
    try:
        return ((int(snowflake) >> 22) + 1420070400000) / 1000.0
    except (ValueError, TypeError):
        return 0.0


def candidate_chat_ids() -> list[str]:
    """#chat itself, plus owned threads active in the last RECENT_HOURS."""
    ids = [CHAT_CHANNEL]
    if not REGISTRY_PATH.exists():
        return ids
    try:
        data = json.loads(REGISTRY_PATH.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        _log(f"WARN could not read registry: {exc}")
        return ids
    cutoff = time.time() - RECENT_HOURS * 3600
    for convo in data.get("conversations", {}).values():
        if convo.get("status") != "active":
            continue
        last = convo.get("last_message_at")
        if not last:
            continue
        try:
            import datetime
            ts = datetime.datetime.fromisoformat(last).timestamp()
        except (ValueError, TypeError):
            continue
        if ts >= cutoff:
            ids.append(str(convo["thread_id"]))
    return ids


def read_last_pass() -> Optional[float]:
    try:
        return float(json.loads(LAST_PASS_PATH.read_text())["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_last_pass(at: float) -> None:
    try:
        tmp = LAST_PASS_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps({"at": at}) + "\n")
        tmp.replace(LAST_PASS_PATH)
    except OSError as exc:
        _log(f"WARN could not save the time of this pass: {exc}")


def list_active_threads() -> Optional[list[dict[str, Any]]]:
    """Every open thread in Owner's server, or None when Discord could not be read."""
    try:
        sys.path.insert(0, str(DISCORD_SCRIPTS))
        import fetch_messages as _fm
        data = _fm.request_json(
            f"https://discord.com/api/v10/guilds/{GUILD_ID}/threads/active", _fm.load_token())
        threads = data.get("threads")
        return threads if isinstance(threads, list) else None
    except (Exception, SystemExit) as exc:
        _log(f"WARN wake check could not list threads: {type(exc).__name__}")
        return None


def threads_touched_since(threads: list[dict[str, Any]], since: float) -> list[str]:
    """#chat threads whose newest message is later than `since`."""
    return [str(t["id"]) for t in threads
            if str(t.get("parent_id")) == CHAT_CHANNEL
            and _discord_snowflake_ts(str(t.get("last_message_id") or "")) >= since]


def is_owned(chat_id: str) -> bool:
    if chat_id == CHAT_CHANNEL:
        return True
    res = subprocess.run(
        ["python3", str(CONVO_CLI), "thread-lookup", chat_id],
        capture_output=True, text=True, check=False, timeout=20,
    )
    return res.returncode == 0 and bool(res.stdout.strip())


def fetch_recent_messages(chat_id: str,
                          failed: Optional[list[str]] = None) -> list[dict[str, Any]]:
    """Recent messages, or [] on a failed read; `failed` collects failed ids."""
    failed = [] if failed is None else failed
    # Under heavy load a read can exceed its timeout. An uncaught
    # timeout can abort the whole pass and leave later threads
    # unchecked. Skip only the slow thread until the next pass.
    try:
        res = subprocess.run(
            ["python3", str(FETCH_MESSAGES), "--channel-id", chat_id,
             "--limit", str(FETCH_LIMIT)],
            capture_output=True, text=True, check=False, timeout=FETCH_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        _log(f"WARN fetch_messages timed out after {FETCH_TIMEOUT_SECONDS}s for {chat_id}; skipped this pass")
        failed.append(chat_id)
        return []
    if res.returncode != 0:
        _log(f"WARN fetch_messages failed for {chat_id} rc={res.returncode}: "
             f"{res.stderr.strip()[:200]}")
        failed.append(chat_id)
        return []
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        _log(f"WARN could not parse fetch_messages output for {chat_id}")
        failed.append(chat_id)
        return []
    if isinstance(data, dict):
        # Error shape or single-message shape; neither is a list of recents.
        return []
    return data if isinstance(data, list) else []


def find_missing(chat_id: str, conn: Any,
                 messages: Optional[list[dict[str, Any]]] = None,
                 now: Optional[float] = None) -> list[dict[str, Any]]:
    if messages is None:
        messages = fetch_recent_messages(chat_id)
    now = time.time() if now is None else now
    max_age = MAX_AGE_HOURS * 3600
    missing = []
    for m in messages:
        author = m.get("author") or {}
        if str(author.get("id")) != OWNER_DISCORD_ID:
            continue
        if author.get("bot"):
            continue
        msg_id = str(m.get("id"))
        if not msg_id:
            continue
        age = now - _discord_snowflake_ts(msg_id)
        if age < MIN_AGE_SECONDS:
            continue  # too fresh: let the live listener's own intake win the race
        if age > max_age:
            continue  # history, not a missed live message (see MAX_AGE_HOURS)
        if mq.get(conn, msg_id) is not None:
            continue  # already recorded, nothing to do
        missing.append(m)
    return missing


def post_recovery_note(chat_id: str, recovered_ids: list[str], dry_run: bool) -> None:
    text = (f"reconciler: recovered {len(recovered_ids)} missed message(s) "
            f"in thread <#{chat_id}> that had no queue row (ids: "
            f"{', '.join(recovered_ids)}). Eye reaction and queue row added; "
            f"the listener drains it on its next pass (no message is posted "
            f"into the thread).")
    if dry_run:
        _log(f"DRY-RUN would post to #errors: {text}")
        return
    subprocess.run(
        ["python3", str(SEND_MESSAGE), "--channel-id", ERRORS_CHANNEL, "--message", text],
        capture_output=True, text=True, check=False, timeout=20,
    )


def _load_guard():
    """The thread guard, or None when it is switched off or cannot
    load. The guard must never break the reconcile pass itself."""
    if os.environ.get("RECONCILER_GUARD", "1") != "1":
        return None
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("thread_guard", str(_HERE.parent / "thread_guard.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        return mod
    except Exception as exc:
        _log(f"WARN thread guard unavailable: {exc}")
        return None


def guard_thread(guard: Any, chat_id: str, messages: list[dict[str, Any]], yourco_text: str,
                 dry_run: bool, summary: dict[str, Any]) -> None:
    """Second check on the same messages: a queue row is not a
    reply. A message of Owner's that has had no reply after it and no live
    worker for 10 minutes is restarted by the thread guard, whatever layer lost
    it. An empty read is skipped, never treated as an empty thread."""
    if guard is None or chat_id == CHAT_CHANNEL or not messages:
        return
    try:
        finding = guard.check_thread(chat_id, messages, yourco_text=yourco_text)
        if not finding or finding.get("status") != "dropped":
            return
        res = guard.redispatch(chat_id, "no reply and no worker for %d min" % finding["waiting_min"],
                               messages=messages, dry_run=dry_run)
        finding["restart"] = res
        summary.setdefault("guard_dropped", []).append(finding)
        _log(f"guard: thread {chat_id} had no reply and no worker for {finding['waiting_min']} min: {res}")
    except Exception as exc:
        _log(f"WARN thread guard failed on {chat_id}: {exc}")


def run(dry_run: bool) -> dict[str, Any]:
    conn = mq.connect()
    summary: dict[str, Any] = {"checked": 0, "skipped_unowned": 0, "recovered": {}}
    guard = _load_guard()
    yourco_text = guard._ps() if guard else ""
    started = time.time()
    last_pass = read_last_pass()
    wake_only: set[str] = set()
    failed: list[str] = []
    wake_ok = True
    try:
        candidates = candidate_chat_ids()
        if last_pass is not None and started - last_pass > WAKE_GAP_SECONDS:
            threads = list_active_threads()
            if threads is None:
                wake_ok = False
            else:
                touched = threads_touched_since(threads, last_pass - WAKE_OVERLAP_SECONDS)
                wake_only = set(touched) - set(candidates)
                candidates += sorted(wake_only)
                summary["wake_check"] = {"gap_min": round((started - last_pass) / 60),
                                         "extra_threads": len(wake_only)}
                _log(f"wake check: {summary['wake_check']}")
        summary["checked"] = len(candidates)
        for chat_id in candidates:
            if not is_owned(chat_id):
                summary["skipped_unowned"] += 1
                continue
            messages = fetch_recent_messages(chat_id, failed)
            if chat_id not in wake_only:
                guard_thread(guard, chat_id, messages, yourco_text, dry_run, summary)
            missing = find_missing(chat_id, conn, messages=messages)
            if missing:
                recovered_ids = []
                for m in missing:
                    msg_id = str(m["id"])
                    author = m.get("author") or {}
                    body = m.get("content", "")
                    if dry_run:
                        _log(f"DRY-RUN would intake message {msg_id} in {chat_id}: "
                             f"{body[:80]!r}")
                        recovered_ids.append(msg_id)
                        continue
                    result = intake.handle_inbound(
                        message_id=msg_id, chat_id=chat_id, body=body,
                        user=author.get("username") or "owner",
                        ts=m.get("timestamp"), conn=conn,
                    )
                    _log(f"recovered message {msg_id} in {chat_id}: {result}")
                    recovered_ids.append(msg_id)
                if recovered_ids:
                    summary["recovered"][chat_id] = recovered_ids
                    post_recovery_note(chat_id, recovered_ids, dry_run)
            time.sleep(REQUEST_SLEEP_SECONDS)
        # Outside a wake check one slow thread is retried by the next pass anyway.
        if not dry_run and wake_ok and not ("wake_check" in summary and failed):
            write_last_pass(started)
        if guard is not None:
            try:
                alerts = guard.login_alerts(dry_run=dry_run)
                if alerts:
                    summary["login_alerts"] = alerts
            except Exception as exc:
                _log(f"WARN login alert check failed: {exc}")
    finally:
        conn.close()
    return summary


def pending_count() -> dict[str, Any]:
    """Cheap, single-query read of how many rows are ready-and-unclaimed right
    now (state='received' with no in-flight row for their thread -- the exact
    set mq.claim_next() would draw from). Meant to be polled cheaply by the
    listener session to decide when to run drain-one on its own initiative;
    this process never claims or dispatches anything itself."""
    conn = mq.connect()
    try:
        row = conn.execute(
            """
            SELECT COUNT(*) AS n FROM messages m
            WHERE m.state = 'received'
              AND NOT EXISTS (
                  SELECT 1 FROM messages b
                  WHERE b.chat_id = m.chat_id
                    AND b.state IN ('claimed', 'dispatched', 'spawned')
              )
            """
        ).fetchone()
        return {"pending_count": row["n"], "at": time.time()}
    finally:
        conn.close()


def main(argv: Optional[list[str]] = None) -> int:
    p = argparse.ArgumentParser(description="Reconcile missed #chat messages into the queue")
    p.add_argument("--dry-run", action="store_true",
                    help="Report what would be recovered without writing or reacting")
    p.add_argument("--pending-count", action="store_true",
                    help="Print {\"pending_count\": N, \"at\": <epoch>} and exit; "
                         "no reconcile pass, no network calls, no side effects")
    args = p.parse_args(argv)
    if args.pending_count:
        print(json.dumps(pending_count()))
        return 0
    summary = run(dry_run=args.dry_run)
    print(json.dumps(summary, indent=2))
    total_recovered = sum(len(v) for v in summary["recovered"].values())
    _log(f"run complete dry_run={args.dry_run} checked={summary['checked']} "
         f"recovered_total={total_recovered}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
