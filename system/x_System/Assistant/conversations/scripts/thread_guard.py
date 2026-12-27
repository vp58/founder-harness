#!/usr/bin/env python3
"""Thread guard: no message from Owner ends in silence.

A message can reach its destination without receiving a visible reply. A
thread guard should detect failure modes that other monitoring may leave
unnoticed: a worker that ends with no reply, a card that fails to post, a login
that refuses every job, and long jobs that show no sign of life.

One rule, checked at the place Owner looks (the Discord thread itself):

    Every message Owner sends in a #chat thread gets a reply after it, or has a
    live worker on it. If neither is true for 10 minutes, the guard restarts
    the work, says so in the thread in one line, and reports to #errors.

The queue, the transcript and the worker registry are hints. The thread is the
proof, so a failure in any layer (plugin, listener, queue, launcher, login,
worker) leaves the same fingerprint and gets the same repair.

Commands
  typing      --thread T --pid P            show "typing" in the thread while worker P runs
  exit-check  --thread T --since E --rc N   a worker ended: did a reply land? If not, restart once
  all-refused --thread T                    every login refused the worker: say so, sweep retries
  sweep       [--hours 6] [--dry-run]       find unanswered messages with no worker; restart them
  redispatch  --thread T --reason "..."     restart the thread's unanswered message(s) now
  logins                                    warn #errors once when a Claude sign-in is about to end

A restart is bounded: at most MAX_ATTEMPTS per message, MIN_GAP apart. After
that the guard posts one final note and stops. It never sends, pays or approves
anything: it only starts the same worker the listener starts.

Switches: THREAD_GUARD_DISABLE=1 turns restarts and notes off (checks still
print). CX_TYPING=0 turns the typing signal off.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Optional

VAULT = Path(os.environ.get("VAULT_ROOT", "__HARNESS_HOME__"))
CONV = VAULT / "x_System/Assistant/conversations"
SCRIPTS = Path(__file__).resolve().parent
QUEUE = SCRIPTS / "queue"
DISCORD_SCRIPTS = Path(os.environ.get("CX_CHAT_DISCORD_SCRIPTS")
                       or VAULT / "x_System/Skills/utilities/api/discord-api/scripts")
FETCH = DISCORD_SCRIPTS / "fetch_messages.py"
SEND = DISCORD_SCRIPTS / "send_message.py"
HEADLESS = Path(os.environ.get("THREAD_GUARD_HEADLESS") or SCRIPTS / "dispatch_headless.py")
ROUTER = Path(os.environ.get("THREAD_GUARD_ROUTER") or VAULT / "x_System/Assistant/router/route.py")
LOG_DIR = Path(os.environ.get("THREAD_GUARD_LOG_DIR") or VAULT / "x_System/Assistant/logs/cx-chat-headless")
STATE = Path(os.environ.get("THREAD_GUARD_STATE") or CONV / "state" / "thread-guard.json")
REGISTRY = CONV / "_registry.json"

CHAT = "100000000004857199"
ERRORS = "100000000007366903"
OWNER = "000000000000000000"

GRACE_SECONDS = int(os.environ.get("THREAD_GUARD_GRACE_SECONDS", "600"))
MAX_AGE_HOURS = float(os.environ.get("THREAD_GUARD_MAX_AGE_HOURS", "6"))
MAX_ATTEMPTS = int(os.environ.get("THREAD_GUARD_MAX_ATTEMPTS", "2"))
MIN_GAP_SECONDS = int(os.environ.get("THREAD_GUARD_MIN_GAP_SECONDS", "600"))
LOGIN_WARN_HOURS = float(os.environ.get("THREAD_GUARD_LOGIN_WARN_HOURS", "12"))
TYPING_EVERY = 8
TYPING_MAX_SECONDS = 160 * 60

# Every note the guard posts into a thread starts with this, so its own notes
# never count as the reply Owner is waiting for.
NOTE = "Thread check:"
# Bot posts that are receipts or machine notes, not an answer to a message.
NOT_A_REPLY = (
    NOTE,
    "Approved via button",
    "Send Now tapped",
    "Send Now Instead tapped",
    "Scheduled via button",
    "**Scheduled:",
    "Verified live in",
    "Sent and verified",
    "Saved in Gmail as a draft",
    "<@%s> Still sending" % OWNER,
)


def disabled() -> bool:
    return os.environ.get("THREAD_GUARD_DISABLE") == "1"


def snow_ts(snowflake: Any) -> float:
    try:
        return ((int(snowflake) >> 22) + 1420070400000) / 1000.0
    except (TypeError, ValueError):
        return 0.0


def et(ts: Optional[float] = None) -> str:
    from zoneinfo import ZoneInfo
    d = datetime.datetime.fromtimestamp(ts or time.time(), ZoneInfo(_owner_settings.time_zone()))
    return d.strftime("%I:%M %p ET").lstrip("0")


def log(msg: str) -> None:
    print("[thread-guard %s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg), flush=True)


# --------------------------------------------------------------------------
# Discord (through the vault's own scripts, so tests can swap a stand-in)
# --------------------------------------------------------------------------

def fetch(chat_id: str, limit: int = 50) -> Optional[list[dict[str, Any]]]:
    """Newest messages of a channel or thread, or None when the read failed.

    None and [] are different answers: a failed read must never look like an
    empty thread (which would read as "nothing to do")."""
    try:
        r = subprocess.run([sys.executable, str(FETCH), "--channel-id", str(chat_id), "--limit", str(limit)],
                           capture_output=True, text=True, timeout=40)
        if r.returncode != 0:
            return None
        data = json.loads(r.stdout)
    except Exception:
        return None
    return data if isinstance(data, list) else None


def post(channel: str, text: str) -> bool:
    if disabled():
        log("DISABLED, would post to %s: %s" % (channel, text[:200]))
        return False
    try:
        r = subprocess.run([sys.executable, str(SEND), "--channel-id", str(channel), "--message", text],
                           capture_output=True, text=True, timeout=60,
                           env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
        return r.returncode == 0
    except Exception:
        return False


# --------------------------------------------------------------------------
# What counts as answered
# --------------------------------------------------------------------------

def _is_chat(m: dict[str, Any]) -> bool:
    return m.get("type") in (0, 19)


# All starter/trigger message headers posted by the Feed app (task_chat.py and notification_action.py).
FEED_APP_TRIGGER_RE = re.compile(
    r"^(?:\*\*(?:Nudge from Owner \(Feed app\)|Start Chat|Task from Owner|"
    r"Owner started a chat from the Feed app|Owner, from the Feed app|"
    r"Owner decided from the Feed app|Feed app follow-up)|"
    r"From the Feed app Notifications tab:)"
)


def is_feed_app_trigger(m: dict[str, Any]) -> bool:
    text = (m.get("content") or "").lstrip()
    return bool(text and FEED_APP_TRIGGER_RE.search(text))


def is_reply(m: dict[str, Any]) -> bool:
    """A bot post that answers Owner: text, a card, a progress note. Receipts
    from the send daemon, Feed app triggers, and the guard's own notes do not count."""
    if not (m.get("author") or {}).get("bot") or not _is_chat(m):
        return False
    if is_feed_app_trigger(m):
        return False
    text = (m.get("content") or "").lstrip()
    return not any(text.startswith(p) for p in NOT_A_REPLY)


def _starter(m: dict[str, Any], thread_id: str) -> Optional[dict[str, Any]]:
    """A thread's first entry points at the #chat post that opened it. When
    Owner or the Feed app wrote that post, treat it as an actionable opener
    (its id is the thread id)."""
    if m.get("type") != 21:
        return None
    ref = m.get("referenced_message") or {}
    is_owner = str((ref.get("author") or {}).get("id")) == OWNER
    if not is_owner and not is_feed_app_trigger(ref):
        return None
    return {"id": str(ref.get("id") or thread_id), "type": 0, "author": ref.get("author"),
            "content": ref.get("content") or "", "attachments": ref.get("attachments") or [],
            "_starter": True, "_feed_app": not is_owner}


def unanswered(messages: list[dict[str, Any]], thread_id: str = "") -> list[dict[str, Any]]:
    """Owner's messages (and Feed app triggers) at the end of a thread with no reply after them, oldest first."""
    out: list[dict[str, Any]] = []
    for m in sorted(messages, key=lambda x: int(x.get("id") or 0), reverse=True):
        st = _starter(m, thread_id)
        if st is not None:
            out.append(st)
            continue
        if not _is_chat(m):
            continue
        author = m.get("author") or {}
        if (str(author.get("id")) == OWNER and not author.get("bot")) or is_feed_app_trigger(m):
            out.append(m)
        elif is_reply(m):
            break
    return list(reversed(out))


# --------------------------------------------------------------------------
# Live workers
# --------------------------------------------------------------------------

_DISPATCH = None


def _dispatch_module():
    global _DISPATCH
    if _DISPATCH is None:
        spec = importlib.util.spec_from_file_location("dispatch_headless_guard", str(SCRIPTS / "dispatch_headless.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
        _DISPATCH = mod
    return _DISPATCH


def _ps() -> str:
    try:
        return subprocess.run(["ps", "-ww", "-axo", "pid=,command="], capture_output=True, text=True, timeout=15).stdout
    except Exception:
        return ""


def live_on_thread(thread_id: str, exclude_pid: int = 0, yourco_text: Optional[str] = None) -> list[int]:
    """Pids of workers running for this thread, from the worker registry and
    from the process list (workers started before the registry existed, or
    whose record was lost, still show there). exclude_pid is the caller's own
    wrapper."""
    pids: set[int] = set()
    try:
        for rec in _dispatch_module().live_workers(str(thread_id)):
            pids.add(int(rec["pid"]))
    except Exception:
        pass
    text = _ps() if yourco_text is None else yourco_text
    for line in text.splitlines():
        if "cx-chat-headless/.prompt-" not in line or str(thread_id) not in line:
            continue
        head = line.strip().split(None, 1)[0]
        if head.isdigit():
            pids.add(int(head))
    pids.discard(int(exclude_pid or 0))
    pids.discard(os.getpid())
    return sorted(pids)


def was_cut_off(thread_id: str) -> bool:
    """The thread's newest worker was killed mid-job, wrapper and all, so its own
    exit-check never ran. When workers are terminated unexpectedly,
    their progress notes can look like answers and prevent recovery.
    A finished worker's log ends with its output; a killed one still ends on the
    wrapper's start line or a watchdog line. A deliberate stop says so instead.
    A reply turn in the transcript means it had already answered."""
    sid = str((conversation(thread_id) or {}).get("session_id") or "")
    if not sid:
        return False
    try:
        newest = max(LOG_DIR.glob("%s-2*.log" % sid[:8]), key=lambda p: p.name)
        lines = [l.strip() for l in newest.read_text(errors="replace").splitlines() if l.strip()]
    except (OSError, ValueError):
        return False
    if not lines or not CUT_OFF_LINE.match(lines[-1]):
        return False
    stamp = re.search(r"-(\d{8}-\d{6})\.log$", newest.name)
    if not stamp:
        return False
    from zoneinfo import ZoneInfo
    since = datetime.datetime.strptime(stamp.group(1), "%Y%m%d-%H%M%S").replace(
        tzinfo=ZoneInfo(_owner_settings.time_zone())).timestamp()
    return not _transcript_reply_since(sid, since)


CUT_OFF_LINE = re.compile(r"== (\d{4}-\d\d-\d\d .*profile=|watchdog: (still running|\d+m progress note|#errors alert))")


def pending(messages: list[dict[str, Any]], thread_id: str, interrupted: bool = False) -> list[dict[str, Any]]:
    """Owner's messages still owed an answer. When the worker was cut off, what it
    posted after their last message was progress, not the answer."""
    out = unanswered(messages, thread_id)
    if out or not (interrupted or was_cut_off(thread_id)):
        return out
    asks = [int(m["id"]) for m in messages if _starter(m, thread_id) is not None or is_feed_app_trigger(m)
            or (_is_chat(m) and str((m.get("author") or {}).get("id")) == OWNER)]
    return unanswered([m for m in messages if int(m["id"]) <= max(asks)], thread_id) if asks else []


# --------------------------------------------------------------------------
# State and registry
# --------------------------------------------------------------------------

def load_state() -> dict[str, Any]:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}


def save_state(st: dict[str, Any]) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    # Keep the file small: drop restart records older than two days.
    cutoff = time.time() - 2 * 86400
    msgs = {k: v for k, v in (st.get("messages") or {}).items() if float(v.get("last") or 0) >= cutoff}
    st = dict(st, messages=msgs)
    tmp = str(STATE) + ".%d.tmp" % os.getpid()
    with open(tmp, "w") as fh:
        json.dump(st, fh, indent=1)
    os.replace(tmp, STATE)


def conversation(thread_id: str) -> Optional[dict[str, Any]]:
    try:
        reg = json.loads(REGISTRY.read_text())
        sid = (reg.get("by_thread") or {}).get(str(thread_id))
        return (reg.get("conversations") or {}).get(sid) if sid else None
    except Exception:
        return None


def last_worker(session_id: str) -> dict[str, str]:
    """Login scope and model the thread's most recent worker ran with, read from
    its log. A thread only goes to the company-only login when the listener
    already sent it there."""
    out = {"scope": "personal", "model": ""}
    try:
        logs = sorted(LOG_DIR.glob("%s-2*.log" % session_id[:8]), key=lambda p: p.stat().st_mtime)
    except Exception:
        logs = []
    for p in reversed(logs[-12:]):
        try:
            head = p.read_text(errors="replace")[:600]
        except Exception:
            continue
        m = re.search(r"account=(\S+) model=(\S+)", head)
        if not m:
            continue
        if not out["model"]:
            out["model"] = m.group(2)
        if m.group(1) == "claude-c3":
            out["scope"] = "both"
            break
    return out


# --------------------------------------------------------------------------
# Restart
# --------------------------------------------------------------------------

def _queue_modules():
    sys.path.insert(0, str(QUEUE))
    import mq  # noqa: E402
    import intake  # noqa: E402
    import drainer  # noqa: E402
    return mq, intake, drainer


def _sync_queue(thread_id: str, pend: list[dict[str, Any]]) -> list[str]:
    """Bring the queue in line before a restart, so the listener never starts a
    second worker for the same message: a message with no row gets one, and a
    row still waiting ('received') is dispatched here (the idempotent
    dispatch.py binds it and writes the transcript turn). Returns the ids to
    mark spawned once the worker is launched."""
    mq, intake, drainer = _queue_modules()
    conn = mq.connect()
    ids: list[str] = []
    try:
        for m in pend:
            mid = str(m["id"])
            chat = CHAT if m.get("_starter") else str(thread_id)
            row = mq.get(conn, mid)
            if row is None:
                intake.handle_inbound(message_id=mid, chat_id=chat, body=m.get("content") or "",
                                      user=(m.get("author") or {}).get("username") or "owner", conn=conn)
                row = mq.get(conn, mid)
            if row is not None and row["state"] == "received" and not m.get("_starter"):
                drainer.claim_message(conn, mid)
                try:
                    drainer.dispatch_claimed(conn, mq.get(conn, mid))
                    ids.append(mid)
                except Exception as e:  # the restart still runs; the row is reported
                    log("queue sync failed for %s: %s" % (mid, e))
            elif row is not None and row["state"] in ("claimed", "dispatched"):
                ids.append(mid)
    finally:
        conn.close()
    return ids


def _mark_spawned(ids: list[str]) -> None:
    if not ids:
        return
    mq, _, drainer = _queue_modules()
    conn = mq.connect()
    try:
        for mid in ids:
            drainer.mark_spawned(conn, mid)
    finally:
        conn.close()


def redispatch(thread_id: str, reason: str, *, messages: Optional[list[dict[str, Any]]] = None,
               exclude_pid: int = 0, quiet: bool = False, dry_run: bool = False,
               extra_context: str = "", force: bool = False, force_key: str = "",
               interrupted: bool = False) -> dict[str, Any]:
    """Start a worker on the thread's unanswered message(s). Bounded and
    idempotent: see MAX_ATTEMPTS and MIN_GAP_SECONDS. With force (used by the
    card retrier) the thread does not need an unanswered message, the bound is
    one start per force_key (the draft), and a live worker is not a reason to
    skip: the new worker queues behind it (--on-busy wait)."""
    thread_id = str(thread_id)
    conv = conversation(thread_id)
    if not conv or conv.get("status") != "active":
        return {"ok": False, "why": "not an active conversation"}
    if messages is None:
        messages = fetch(thread_id)
    if messages is None:
        return {"ok": False, "why": "could not read the thread"}
    pend = pending(messages, thread_id, interrupted)
    if not pend and not force:
        return {"ok": False, "why": "nothing unanswered"}
    key = "forced:%s:%s" % (thread_id, force_key or "-") if force else str(pend[-1]["id"])
    st = load_state()
    ent = (st.setdefault("messages", {})).get(key) or {}
    attempts = int(ent.get("attempts") or 0)
    now = time.time()
    if force and attempts >= 1:
        return {"ok": False, "why": "already handed back once"}
    if attempts >= MAX_ATTEMPTS:
        if not ent.get("gave_up") and not dry_run and not disabled():
            post(thread_id, "%s I restarted your last message %d times and no reply came. I stopped retrying. "
                            "The details are in #errors. Send it again here to start a fresh run." % (NOTE, attempts))
            post(ERRORS, "thread guard: gave up on <#%s> after %d restarts with no reply (%s). Last reason: %s. "
                         "Worker logs: %s/%s-*.log" % (thread_id, attempts, conv.get("title"), ent.get("reason"),
                                                         LOG_DIR, str(conv.get("session_id"))[:8]))
            ent["gave_up"] = True
            st["messages"][key] = ent
            save_state(st)
        return {"ok": False, "why": "attempt limit"}
    if now - float(ent.get("last") or 0) < MIN_GAP_SECONDS:
        return {"ok": False, "why": "restarted less than %d minutes ago" % (MIN_GAP_SECONDS // 60)}
    live = live_on_thread(thread_id, exclude_pid)
    if live and not force:
        return {"ok": False, "why": "live worker", "pids": live}
    body = "\n\n".join((m.get("content") or "").strip() or "(attachment only, see the thread)" for m in pend) \
        or "(no new message from Owner; see the context)"
    context = ("Thread guard restart at %s: %s. %s Before you redo anything, check what "
               "an earlier worker already did (the transcript, cards already staged, drafts saved, files written, "
               "messages sent), so nothing is done, staged or sent twice. Do not ask Owner to repeat themselves."
               % (et(), reason, "The message below had no reply." if pend else
                  "There is no new message from Owner: the job is in the context that follows."))
    if extra_context:
        context += " " + extra_context
    if dry_run or disabled():
        return {"ok": False, "why": "dry run" if dry_run else "disabled", "would_restart": key,
                "thread": thread_id, "title": conv.get("title"), "reason": reason, "messages": len(pend)}
    spawn_ids = _sync_queue(thread_id, pend) if pend else []
    prev = last_worker(str(conv.get("session_id")))
    fd, mf = tempfile.mkstemp(prefix="guard-msg-", suffix=".txt", dir=str(LOG_DIR) if LOG_DIR.is_dir() else None)
    with os.fdopen(fd, "w") as fh:
        fh.write(body)
    env = {**os.environ, "CX_GUARD_RESTART": "1"}
    if prev["model"] and "CX_WORKER_MODEL" not in env:
        env["CX_WORKER_MODEL"] = prev["model"]
    cmd = [sys.executable, str(HEADLESS), "--session-id", str(conv["session_id"]), "--thread-id", thread_id,
           "--convo-path", str(VAULT / conv["path"]), "--title", str(conv.get("title") or "Untitled"),
           "--message-file", mf, "--context", context, "--scope", prev["scope"], "--on-busy", "wait"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env)
        info = json.loads((r.stdout or "").strip().splitlines()[-1]) if r.returncode == 0 else {}
    except Exception as e:
        r, info = None, {"error": str(e)}
    finally:
        try:
            os.remove(mf)
        except OSError:
            pass
    ent = {"attempts": attempts + 1, "last": now, "reason": reason, "thread": thread_id}
    st["messages"][key] = ent
    save_state(st)
    if not info.get("launched"):
        err = (info.get("error") or (r.stderr if r is not None else "") or "no output")[-300:]
        post(ERRORS, "thread guard: could not restart <#%s> (%s): %s" % (thread_id, reason, err))
        return {"ok": False, "why": "launch failed", "error": err}
    _mark_spawned(spawn_ids)
    if not quiet:
        post(thread_id, "%s your last message here had no reply and no worker on it, so I restarted it." % NOTE)
    post(ERRORS, "thread guard: restarted <#%s> (%s). Cause: %s. Restart %d of %d. Worker log: %s"
         % (thread_id, conv.get("title"), reason, attempts + 1, MAX_ATTEMPTS, info.get("log")))
    return {"ok": True, "thread": thread_id, "pid": info.get("pid"), "log": info.get("log"), "attempt": attempts + 1}


# --------------------------------------------------------------------------
# Worker ended
# --------------------------------------------------------------------------

def _transcript_reply_since(session_id: str, since: float) -> bool:
    """The worker's last step appends its reply to the transcript. True when a
    'claude' turn is stamped at or after the minute the worker started."""
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(_owner_settings.time_zone())
    start = datetime.datetime.fromtimestamp(since, tz).replace(second=0, microsecond=0)
    pat = re.compile(r"^### (\d{4}-\d\d-\d\d \d\d:\d\d) E[SD]T, claude\s*$")
    for sub in ("active", "archived"):
        p = CONV / sub / ("%s.md" % session_id)
        if not p.exists():
            continue
        try:
            for line in p.read_text(errors="replace").splitlines():
                m = pat.match(line.strip())
                if m and datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=tz) >= start:
                    return True
        except Exception:
            return False
    return False


def delivered(thread_id: str, since: float, rc: int, messages: list[dict[str, Any]]) -> bool:
    """Did the worker that started at `since` deliver?

    A clean exit plus any post of its own in the thread is delivery. After an
    unclean exit (crash, limit, kill) a progress note is not an answer, so the
    transcript must also show the worker's reply turn."""
    posted = any((m.get("author") or {}).get("bot") and _is_chat(m)
                 and not (m.get("content") or "").lstrip().startswith(NOTE)
                 and snow_ts(m.get("id")) >= since - 2 for m in messages)
    if not posted:
        return False
    if rc == 0:
        return True
    conv = conversation(thread_id) or {}
    return _transcript_reply_since(str(conv.get("session_id") or ""), since)


def exit_check(thread_id: str, since: float, rc: int, job: str = "", worker_log: str = "", self_pid: int = 0) -> int:
    messages = fetch(thread_id)
    if messages is None:
        log("exit-check: could not read thread %s; the sweep checks it again" % thread_id)
        return 0
    if delivered(thread_id, since, rc, messages):
        return 0
    mins = max(0, int((time.time() - since) / 60))
    reason = "the worker ended after %d min without a reply (exit %d)" % (mins, rc)
    log("exit-check: %s on thread %s" % (reason, thread_id))
    res = redispatch(thread_id, reason, messages=messages, exclude_pid=self_pid, interrupted=rc != 0)
    log("exit-check: restart result %s" % json.dumps(res))
    if not res.get("ok") and res.get("why") not in ("live worker", "nothing unanswered", "attempt limit"):
        post(ERRORS, "cx-chat worker %s ended after %d min without a reply in <#%s> (exit %d) and was not restarted: "
                     "%s. The sweep checks the thread again within 10 minutes. Log: %s"
             % (job, mins, thread_id, rc, res.get("why"), worker_log))
    return 0


def all_refused(thread_id: str, job: str = "", worker_log: str = "", self_pid: int = 0) -> int:
    """Every login refused the worker (usage limits or sign-ins). The message is
    still unanswered, so the sweep retries it; say what happened once."""
    why = ""
    try:
        r = subprocess.run([sys.executable, str(ROUTER), "logins"], capture_output=True, text=True, timeout=60)
        probs = ["%s: %s" % (v.get("email"), v.get("problem")) for v in json.loads(r.stdout).values() if v.get("problem")]
        why = "; ".join(probs)
    except Exception:
        pass
    post(ERRORS, "<@%s> cx-chat worker %s could not start for <#%s>: every Claude login refused it%s. "
                 "The thread guard retries it within 10 minutes, up to %d times. Log: %s"
         % (OWNER, job, thread_id, (" (" + why + ")") if why else " (usage limits or sign-ins)", MAX_ATTEMPTS, worker_log))
    if os.environ.get("CX_GUARD_RESTART") != "1":
        post(thread_id, "%s I could not start work on your last message, because every Claude login refused the job. "
                        "I retry it automatically in a few minutes." % NOTE)
    return 0


# --------------------------------------------------------------------------
# Sweep
# --------------------------------------------------------------------------

def candidate_threads(hours: float) -> list[str]:
    try:
        reg = json.loads(REGISTRY.read_text())
    except Exception:
        return []
    cutoff = time.time() - hours * 3600
    out = []
    for conv in (reg.get("conversations") or {}).values():
        if conv.get("status") != "active" or not conv.get("last_message_at"):
            continue
        try:
            ts = datetime.datetime.fromisoformat(conv["last_message_at"]).timestamp()
        except (ValueError, TypeError):
            continue
        if ts >= cutoff:
            out.append(str(conv["thread_id"]))
    return out


def check_thread(thread_id: str, messages: Optional[list[dict[str, Any]]], *, now: Optional[float] = None,
                 yourco_text: Optional[str] = None) -> Optional[dict[str, Any]]:
    """One thread's finding, or None when it is fine. Pure read: no restart."""
    if messages is None:
        return {"thread": str(thread_id), "status": "unread", "why": "could not read the thread"}
    pend = pending(messages, str(thread_id))
    if not pend:
        return None
    now = time.time() if now is None else now
    age = now - snow_ts(pend[-1]["id"])
    if age < GRACE_SECONDS or age > MAX_AGE_HOURS * 3600:
        return None
    conv = conversation(thread_id) or {}
    finding = {"thread": str(thread_id), "title": conv.get("title"), "message_id": str(pend[-1]["id"]),
               "waiting_min": int(age / 60), "ask": (pend[-1].get("content") or "")[:120], "messages": len(pend)}
    live = live_on_thread(thread_id, yourco_text=yourco_text)
    finding["status"] = "working" if live else "dropped"
    if live:
        finding["pids"] = live
    return finding


def sweep(hours: float = MAX_AGE_HOURS, dry_run: bool = False, pace: float = 0.4) -> dict[str, Any]:
    out: dict[str, Any] = {"checked": 0, "dropped": [], "working": [], "unread": [], "restarted": []}
    yourco_text = _ps()
    for tid in candidate_threads(hours):
        out["checked"] += 1
        messages = fetch(tid)
        f = check_thread(tid, messages, yourco_text=yourco_text)
        if f:
            out[f["status"]].append(f)
            if f["status"] == "dropped":
                res = redispatch(tid, "no reply and no worker for %d min" % f["waiting_min"],
                                 messages=messages, dry_run=dry_run)
                f["restart"] = res
                if res.get("ok"):
                    out["restarted"].append(tid)
        time.sleep(pace)
    return out


# --------------------------------------------------------------------------
# Sign-in end dates
# --------------------------------------------------------------------------

def login_alerts(dry_run: bool = False) -> list[str]:
    """One #errors post per Claude login per end date, LOGIN_WARN_HOURS ahead,
    with the exact account and command. Jobs keep running on the other logins."""
    try:
        r = subprocess.run([sys.executable, str(ROUTER), "logins"], capture_output=True, text=True, timeout=90)
        logins = json.loads(r.stdout)
    except Exception:
        return []
    st = load_state()
    seen = st.setdefault("login_alerts", {})
    sent = []
    for acct, v in logins.items():
        left = v.get("hours_left")
        if left is None or left > LOGIN_WARN_HOURS:
            continue
        key = "%s|%s" % (acct, v.get("expires_at"))
        if key in seen:
            continue
        d = v.get("config_dir") or "default"
        cmd = "claude auth login" if d == "default" else "CLAUDE_CONFIG_DIR=%s claude auth login" % d
        try:
            when = et(datetime.datetime.fromisoformat(str(v["expires_at"]).replace("Z", "+00:00")).timestamp())
        except Exception:
            when = str(v.get("expires_at"))
        state = "ended" if left <= 0 else "ends at %s (%.1f hours from now)" % (when, left)
        text = ("<@%s> Claude sign-in for %s (%s) %s. Until it is renewed, its jobs and chat workers run on the other "
                "Claude logins, which fill up faster. **Unblock:** in a terminal on the computer that runs them, run `%s` and sign in as %s. "
                "**Check:** `python3 x_System/Assistant/router/route.py logins --refresh` then shows a later end date."
                % (OWNER, v.get("email"), acct, state, cmd, v.get("email")))
        if dry_run or disabled():
            log("would alert: " + text)
        elif post(ERRORS, text):
            seen[key] = time.time()
        sent.append(acct)
    if sent and not dry_run:
        save_state(st)
    return sent


# --------------------------------------------------------------------------
# Typing signal
# --------------------------------------------------------------------------

def _typing_post(thread_id: str, token: str) -> int:
    import urllib.error
    import urllib.request
    req = urllib.request.Request("https://discord.com/api/v10/channels/%s/typing" % thread_id, data=b"", method="POST",
                                 headers={"Authorization": "Bot " + token, "Content-Length": "0",
                                          "User-Agent": "DiscordBot (https://bot.example, 1.0)"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return 0


def _pid_alive(pid: int) -> bool:
    """Running, and not a finished process waiting to be collected."""
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:
        stat = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return True
    return bool(stat) and not stat.startswith("Z")


def typing(thread_id: str, pid: int, *, every: float = TYPING_EVERY, max_seconds: float = TYPING_MAX_SECONDS,
           send=None, token: Optional[str] = None) -> int:
    """Keep Discord's "typing" line showing in the thread while worker `pid`
    runs. It is the quiet sign of life: no message, no ping, and it stops the
    moment the worker does. Returns the number of signals sent."""
    send = send or _typing_post
    if token is None:
        sys.path.insert(0, str(DISCORD_SCRIPTS))
        from send_message import load_token  # noqa: E402
        token = load_token()
    start, sent, bad = time.time(), 0, 0
    while _pid_alive(pid) and time.time() - start < max_seconds:
        code = send(str(thread_id), token)
        if code in (200, 204):
            sent, bad = sent + 1, 0
        else:
            bad += 1
            if code in (401, 403, 404) or bad >= 20:
                break  # no access to the thread, or Discord is down: stop quietly
        time.sleep(every if code != 429 else every * 3)
    return sent


# --------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("typing"); s.add_argument("--thread", required=True); s.add_argument("--pid", type=int, required=True)
    for name in ("exit-check", "all-refused"):
        s = sub.add_parser(name); s.add_argument("--thread", required=True)
        s.add_argument("--since", type=float, default=0.0); s.add_argument("--rc", type=int, default=0)
        s.add_argument("--job", default=""); s.add_argument("--log", default=""); s.add_argument("--self-pid", type=int, default=0)
    s = sub.add_parser("sweep"); s.add_argument("--hours", type=float, default=MAX_AGE_HOURS)
    s.add_argument("--dry-run", action="store_true")
    s = sub.add_parser("redispatch"); s.add_argument("--thread", required=True); s.add_argument("--reason", required=True)
    s.add_argument("--context", default=""); s.add_argument("--quiet", action="store_true")
    s.add_argument("--force", action="store_true"); s.add_argument("--dry-run", action="store_true")
    s.add_argument("--key", default="", help="with --force: one start per key (the draft id)")
    s = sub.add_parser("logins"); s.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "typing":
        if os.environ.get("CX_TYPING", "1") != "1":
            return 0
        typing(a.thread, a.pid)
        return 0
    if a.cmd == "exit-check":
        return exit_check(a.thread, a.since, a.rc, a.job, a.log, a.self_pid)
    if a.cmd == "all-refused":
        return all_refused(a.thread, a.job, a.log, a.self_pid)
    if a.cmd == "sweep":
        out = sweep(a.hours, a.dry_run)
        out["login_alerts"] = login_alerts(a.dry_run)
        print(json.dumps(out, indent=1))
        return 0
    if a.cmd == "redispatch":
        print(json.dumps(redispatch(a.thread, a.reason, quiet=a.quiet, dry_run=a.dry_run,
                                    extra_context=a.context, force=a.force, force_key=a.key)))
        return 0
    if a.cmd == "logins":
        print(json.dumps(login_alerts(a.dry_run)))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
