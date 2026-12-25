#!/usr/bin/env python3
"""Paced one-tap batch release.

A single approval starts a paced release over a configurable
time window. Confirm that the release has started and report
progress automatically so the approver can move on without
having to check for silent failures.

A batch record (discord-gateway/batches/<batch12>.json) that carries
    "release": {"mode": "paced", "window_sec": 1800}
is released by this module instead of the daemon's per-sweep batch loop. The
approval rules do not change: the only thing that starts a release is Owner's
own Approve tap (or typed token) on the batch card, at or after the record's
not_before time, found by the daemon's own find_approver_tokens. Every member
still goes through the daemon's claim_and_execute, so each email runs the
unchanged send gate, the atomic claim, the Gmail Sent readback and the
daemon's automatic retry for a failure that provably did not send.

What this adds on top:
  start      the daemon sweep sees the tap, records it and posts "Started" with
             a ping within seconds; that message is the live counter.
  pace       member i is due at start + i * (window / total). A small pool of
             worker threads sends the due members, so one slow email never
             holds up the next.
  progress   the counter message is edited in place after every result.
  alerts     a ping in the thread and a note in the errors channel when an
             email fails for good, when the release falls behind its pace,
             when 3 fail in a row (the release pauses itself), and when
             nothing has moved for 60 seconds.
  retry      an email that failed before anything was sent, for a temporary
             reason, gets one more pass at the end with the same bytes.
  watchdog   a separate process watches the counter. It restarts a dead
             runner, pings on a stall and posts the final summary itself if
             the runner could not.
  preflight  before the release time it checks the daemon, the Gmail sign-in
             for each sending account, every member and every check still
             owed, and posts the result in the thread.
  summary    one final message with a ping plus a file that lists every
             recipient as sent or not sent, with a Gmail link for each.

Nothing here sends by itself, relaxes a gate or reads a credential.

CLI (the daemon starts these; a worker may run status or preflight):
  batch_release.py run <batch12>
  batch_release.py watchdog <batch12>
  batch_release.py preflight <batch12> [--quiet]
  batch_release.py status <batch12>
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import contextlib
import fcntl
import importlib.util
import json
import logging
import logging.handlers
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
VAULT = Path("__HARNESS_HOME__")
BATCHES_DIR = HERE / "batches"
PENDING_DIR = HERE / "pending"
INFLIGHT_DIR = HERE / "inflight"
COMPLETED_DIR = HERE / "completed"
FAILED_DIR = HERE / "failed"
SEND_TIME_CHECKS_DIR = HERE / "send-time-checks"
LOG_PATH = VAULT / "x_System/Assistant/logs/discord-batch-release.log"
SEND_MESSAGE = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/send_message.py"
GWS_ACCT = VAULT / "x_System/Scripts/gws-acct"

WORKERS = 8                     # parallel sends, each with its own gate child. Size the pool for expected send latency and target throughput.
STALL_SEC = 60                  # no result for this long while unfinished: ping
STALL_REPING_SEC = 120
PAUSE_AFTER_FAILS = 3           # failures in a row that are not about one person
DEFAULT_GAP_SEC = 120.0         # default interval of 2 minutes between personal emails
AUTO_RESUME_AFTER_SEC = 60      # a paused release probes Gmail and resumes itself
MAX_AUTO_RESUMES = 2
BEHIND_ALERT_MIN = 5            # emails behind the pace before the first alert
RUNNER_STALE_SEC = 45
EDIT_MIN_GAP_SEC = 2.0
PREFLIGHT_LEAD_SEC = 45 * 60    # the daemon runs the preflight this long before not_before
RESUME_PROBES = 4               # sign-in probes, one per AUTO_RESUME_AFTER_SEC, before "still paused"
HEALTH_RETRY_WAITS = (5, 15)    # seconds between the pre-check's sign-in tries
# The Keychain read behind every Gmail call has a 20 second limit. On a busy machine it
# misses it and the call ends "gws unavailable: system_credential_unavailable" before any
# request reaches Gmail. High system load can cause a false sign-in alarm.
# Nothing was sent, so it is temporary: probe again, and give the email its second pass.
SIGN_IN_BUSY_MARKERS = ("system_credential_unavailable",)
_health_sleep = time.sleep      # patched in tests
ACCT_LINK = {"personal": "owner%40personal.example", "work": "owner%40company.example"}

# A refusal about one person says nothing about the rest of the batch.
# The forced test failure (see _forced_test_failure) only ever applies to these.
OWN_TEST_ADDRESSES = {"you@company.example", "you@product.example", "you@personal.example"}
PERSON_BLOCK = re.compile(
    r"recent email\(s\) to|sent to .{1,80} in the last \d+ days|send hold|"
    r"employment verification|relationship check|do.not.contact|opted? out|"
    r"prior.context|repeats what this person already has|identical send found", re.I)

# Restrict designated outreach channels to business days, excluding US
# public holidays. If a release encounters a weekend or public
# holiday, remaining emails resume at 8 AM on the next business day.
BUSINESS_DAYS_ONLY_CHANNELS = {"100000000004388836"}
RESUME_HOUR_ET = 8

_PACED_CACHE: dict[str, tuple[float, bool]] = {}
_EDIT_LOCK = threading.Lock()
_LAST_EDIT = {"at": 0.0}


# ---- records and state ------------------------------------------------------

def record_path(batch: str) -> Path:
    return BATCHES_DIR / f"{batch[:12]}.json"


def state_path(batch: str) -> Path:
    return BATCHES_DIR / f"{batch[:12]}.progress.json"


def load_record(batch: str) -> dict[str, Any]:
    return json.loads(record_path(batch).read_text())


def is_paced(batch: str) -> bool:
    """True when this batch is released by this module. Cached for 5 seconds."""
    key = str(batch or "")[:12]
    if not key:
        return False
    hit = _PACED_CACHE.get(key)
    now = time.time()
    if hit and now - hit[0] < 5:
        return hit[1]
    try:
        paced = (load_record(key).get("release") or {}).get("mode") == "paced"
    except Exception:  # noqa: BLE001
        paced = False
    _PACED_CACHE[key] = (now, paced)
    return paced


def read_state(batch: str) -> dict[str, Any]:
    try:
        return json.loads(state_path(batch).read_text())
    except Exception:  # noqa: BLE001
        return {}


@contextlib.contextmanager
def _locked(batch: str):
    BATCHES_DIR.mkdir(parents=True, exist_ok=True)
    lock = BATCHES_DIR / f"{batch[:12]}.lock"
    with open(lock, "a+") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def update_state(batch: str, fn: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    """Read, change and write the state under one lock shared by the daemon,
    the runner threads and the watchdog."""
    with _locked(batch):
        st = read_state(batch)
        fn(st)
        path = state_path(batch)
        tmp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(st, indent=1))
        tmp.replace(path)
        return st


def counts(st: dict[str, Any]) -> dict[str, int]:
    done = st.get("done") or {}
    out = {"sent": 0, "failed": 0, "skipped": 0, "unverified": 0}
    for v in done.values():
        out[v.get("s", "failed")] = out.get(v.get("s", "failed"), 0) + 1
    out["done"] = sum(out[k] for k in ("sent", "failed", "skipped", "unverified"))
    out["total"] = int(st.get("total") or 0)
    out["left"] = max(0, out["total"] - out["done"])
    return out


def alive(pid: Any) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:  # noqa: BLE001
        return False


def _et(epoch: float) -> str:
    try:
        from zoneinfo import ZoneInfo
        return datetime.fromtimestamp(epoch, ZoneInfo(_owner_settings.time_zone())).strftime("%-I:%M %p ET")
    except Exception:  # noqa: BLE001
        return datetime.fromtimestamp(epoch).strftime("%H:%M")


def off_day_until(channel: str, now: float) -> float:
    """0 when emails may go out now, otherwise when they may start again (epoch)."""
    if str(channel) not in BUSINESS_DAYS_ONLY_CHANNELS:
        return 0.0
    try:
        scripts = str(HERE.parent / "scripts")
        if scripts not in sys.path:
            sys.path.append(scripts)
        import us_business_day as cal
        day = datetime.fromtimestamp(now, cal.ET).date()
        if cal.is_business_day(day):
            return 0.0
        nxt = cal.next_business_day(day)
        return datetime(nxt.year, nxt.month, nxt.day, RESUME_HOUR_ET, tzinfo=cal.ET).timestamp()
    except Exception:  # noqa: BLE001
        logging.getLogger("batch-release").exception("business-day check failed; sending as approved")
        return 0.0


def _day_et(epoch: float) -> str:
    """Monday, December 28 at 8:00 AM ET."""
    from zoneinfo import ZoneInfo
    d = datetime.fromtimestamp(epoch, ZoneInfo(_owner_settings.time_zone()))
    return f"{d.strftime('%A, %B %-d')} at {_et(epoch)}"


def _gap_words(gap: float) -> str:
    """5 minutes, 2 minutes, 90 seconds."""
    g = int(round(gap))
    if g % 60 == 0:
        return f"{g // 60} minute" + ("" if g == 60 else "s")
    return f"{g} seconds"


def who(pending: dict[str, Any]) -> str:
    em = pending.get("email") or {}
    return str(em.get("to") or pending.get("sha_prefix") or "")


def progress_line(st: dict[str, Any]) -> str:
    c = counts(st)
    total = c["total"]
    window = int(st.get("window_sec") or 0)
    bits = [f"**Sent {c['sent']} of {total}**, each one verified in Sent mail."]
    if c["skipped"]:
        bits.append(f"{c['skipped']} skipped by a safety check.")
    if c["failed"]:
        bits.append(f"{c['failed']} not sent.")
    if c["unverified"]:
        bits.append(f"{c['unverified']} could not be confirmed.")
    if (st.get("retry") or {}) and not st.get("finished_at"):
        bits.append(f"{len(st['retry'])} waiting for a second try.")
    if st.get("finished_at"):
        head = "**Batch emails finished.**"
        tail = f"Took {max(1, round((st['finished_at'] - st['started_at']) / 60))} minutes."
    elif st.get("paused"):
        head = "**Batch emails PAUSED.**"
        tail = f"{c['left']} are waiting and safe."
    elif st.get("hold_until"):
        head = "**Batch emails are waiting for the next working day.**"
        tail = f"{c['left']} to go, starting {_day_et(float(st['hold_until']))}."
    else:
        head = "**Batch emails are sending.**"
        gap = float(st.get("gap_sec") or 0)
        if gap:
            eta = float(st.get("last_dispatch_at") or time.time()) + c["left"] * gap
            tail = f"{c['left']} to go, one every {_gap_words(gap)}, done by about {_et(eta)}."
        else:
            eta = float(st.get("started_at") or time.time()) + window
            tail = f"{c['left']} to go, done by about {_et(eta)}."
    return f"{head} {' '.join(bits)} {tail}"


# ---- hooks called by the daemon (marker-watcher.py) --------------------------

def tick(mw: Any, logger: logging.Logger, token: str, timeout_sec: int) -> None:
    """Once per daemon sweep: start a release on Owner's tap, keep its runner and
    watchdog alive, and run the preflight before the release time."""
    for rec_file in sorted(BATCHES_DIR.glob("*.json")):
        if not re.fullmatch(r"[a-f0-9]{12}\.json", rec_file.name):
            continue
        try:
            rec = json.loads(rec_file.read_text())
        except Exception:  # noqa: BLE001
            continue
        if (rec.get("release") or {}).get("mode") != "paced":
            continue
        batch = str(rec.get("batch_full_sha", ""))[:12]
        if batch != rec_file.stem:
            continue
        try:
            _tick_one(mw, rec, batch, logger, token)
        except Exception as exc:  # noqa: BLE001
            logger.exception("batch release tick failed batch=%s: %s", batch, exc)


def _member_owned_by_batch(pend: dict[str, Any], batch_full_sha: str,
                           token_msg_id: str | None = None) -> bool:
    """True only when this staged pending record names this exact batch and card."""
    if not batch_full_sha:
        return False
    if str(pend.get("batch_full_sha") or "").lower() != str(batch_full_sha).lower():
        return False
    if not pend.get("discord_prompt_message_id"):
        return False
    if token_msg_id and str(pend.get("discord_token_message_id") or "") != str(token_msg_id):
        return False
    return True


def retire_batch(batch: str, reason: str, replaced_by: str = "") -> dict[str, Any]:
    """Mark an unstarted batch record retired so it can never start on a later tap."""
    key = str(batch or "")[:12]

    def apply(s: dict[str, Any]) -> None:
        if s.get("started_at") or s.get("finished_at") or s.get("rejected_at") or s.get("retired_at"):
            return
        s["retired_at"] = time.time()
        s["retired_reason"] = str(reason)[:240]
        if replaced_by:
            s["replaced_by"] = str(replaced_by)[:12]

    return update_state(key, apply)


def overlapping_live_batches(batch_full_sha: str, member_shas: list[str]) -> list[dict[str, Any]]:
    """Return any other unretired, unfinished, unrejected batch records sharing members."""
    target = {str(m).lower()[:12] for m in member_shas if m}
    if not target or not BATCHES_DIR.exists():
        return []
    me = str(batch_full_sha or "").lower()
    hits: list[dict[str, Any]] = []
    for rec_file in sorted(BATCHES_DIR.glob("*.json")):
        if not re.fullmatch(r"[a-f0-9]{12}\.json", rec_file.name):
            continue
        try:
            other = json.loads(rec_file.read_text())
        except Exception:  # noqa: BLE001
            continue
        other_full = str(other.get("batch_full_sha") or "").lower()
        if not other_full or other_full == me:
            continue
        other_key = other_full[:12]
        st = read_state(other_key)
        if st.get("finished_at") or st.get("rejected_at") or st.get("retired_at"):
            continue
        other_members = {str(m).lower()[:12] for m in other.get("members") or [] if m}
        shared = sorted(target & other_members)
        if not shared:
            continue
        still_owned = []
        for m12 in shared:
            pp = PENDING_DIR / f"{m12}.json"
            if not pp.exists():
                continue
            try:
                pend = json.loads(pp.read_text())
            except Exception:  # noqa: BLE001
                continue
            if str(pend.get("batch_full_sha") or "").lower() == other_full:
                still_owned.append(m12)
        hits.append({
            "batch": other_key,
            "batch_full_sha": other_full,
            "started": bool(st.get("started_at")),
            "shared": shared,
            "still_owned": still_owned,
        })
    return hits


def _first_pending(rec: dict[str, Any]) -> tuple[Path, dict[str, Any]] | None:
    batch_full = str(rec.get("batch_full_sha") or "").lower()
    for full in rec.get("members") or []:
        path = PENDING_DIR / f"{str(full)[:12]}.json"
        if path.exists():
            try:
                pend = json.loads(path.read_text())
            except Exception:  # noqa: BLE001
                continue
            if _member_owned_by_batch(pend, batch_full):
                return path, pend
    return None


def _tick_one(mw: Any, rec: dict[str, Any], batch: str, logger: logging.Logger, token: str) -> None:
    st = read_state(batch)
    if st.get("finished_at") or st.get("rejected_at") or st.get("retired_at"):
        return
    now = time.time()
    if not st.get("started_at"):
        nb = mw.batch_not_before(rec)
        if (nb and nb != float("inf") and not st.get("preflight_started_at")
                and nb - PREFLIGHT_LEAD_SEC <= now < nb + 6 * 3600):
            update_state(batch, lambda s: s.setdefault("preflight_started_at", now))
            _spawn("preflight", batch, logger)
        first = _first_pending(rec)
        if first is None:
            # No pending member still names this exact batch: if any member file exists
            # under a different batch (or none remain in pending), retire this stale record.
            members = [str(m)[:12] for m in rec.get("members") or []]
            superseded_by = ""
            any_unanchored = False
            for m12 in members:
                pp = PENDING_DIR / f"{m12}.json"
                if not pp.exists():
                    continue
                try:
                    p = json.loads(pp.read_text())
                except Exception:  # noqa: BLE001
                    continue
                owner = str(p.get("batch_full_sha") or "").lower()
                if owner and owner != str(rec.get("batch_full_sha") or "").lower():
                    superseded_by = owner[:12]
                    break
                if not owner:
                    any_unanchored = True
            if superseded_by:
                logger.info("retiring superseded batch %s (members owned by %s)", batch, superseded_by)
                retire_batch(batch, "superseded_by_newer_batch", replaced_by=superseded_by)
            elif not any_unanchored and members and not any((PENDING_DIR / f"{m12}.json").exists() for m12 in members):
                retire_batch(batch, "no_pending_members_remaining")
            return
        _path, pending = first
        approve, reject = mw.find_approver_tokens(pending, token, logger)
        if approve is not None:
            _start(mw, rec, batch, pending, approve, logger, token)
        elif reject is not None:
            _reject_all(mw, rec, batch, logger, token)
        return
    runner = st.get("runner") or {}
    if not alive(runner.get("pid")) or now - float(runner.get("hb") or 0) > RUNNER_STALE_SEC:
        if now - float(st.get("runner_spawned_at") or 0) > 20:
            logger.warning("batch %s runner is not alive; starting it", batch)
            update_state(batch, lambda s: s.__setitem__("runner_spawned_at", now))
            _spawn("run", batch, logger)
    dog = st.get("watchdog") or {}
    if not alive(dog.get("pid")) and now - float(st.get("watchdog_spawned_at") or 0) > 20:
        update_state(batch, lambda s: s.__setitem__("watchdog_spawned_at", now))
        _spawn("watchdog", batch, logger)


def _start(mw: Any, rec: dict[str, Any], batch: str, pending: dict[str, Any],
           approve: dict[str, Any], logger: logging.Logger, token: str) -> None:
    batch_full = str(rec.get("batch_full_sha") or "").lower()
    card_token_id = str(pending.get("discord_token_message_id") or "")
    members = [str(m)[:12] for m in rec.get("members") or []]
    window = int((rec.get("release") or {}).get("window_sec") or 1800)
    ready: list[str] = []
    for m in members:
        pp = PENDING_DIR / f"{m}.json"
        if not pp.exists():
            continue
        try:
            pend = json.loads(pp.read_text())
        except Exception:  # noqa: BLE001
            continue
        if _member_owned_by_batch(pend, batch_full, card_token_id or None):
            ready.append(m)
    if not ready:
        logger.warning("refusing to start batch %s: zero staged members match batch_full_sha and card", batch)
        retire_batch(batch, "no_owned_members_at_start")
        return
    # Retire any stale unstarted overlapping batches whose members no longer point to them;
    # fail closed if another live batch is actively running or still owns any ready member.
    overlaps = overlapping_live_batches(batch_full, ready)
    blocking = []
    for ov in overlaps:
        if ov["started"] or ov["still_owned"]:
            blocking.append(ov["batch"])
        else:
            retire_batch(ov["batch"], "superseded_at_start", replaced_by=batch)
    if blocking:
        logger.error("refusing to start batch %s: overlapping live batch(es) %s own shared members",
                     batch, ",".join(blocking))
        return
    now = time.time()
    channel = str(pending.get("discord_prompt_channel_id", ""))
    marker = {"channel_id": channel, "message_id": str(approve.get("id", "")),
              "via": approve.get("_via", "typed-token"), "ts": mw.now_iso()}

    def init(s: dict[str, Any]) -> None:
        if s.get("started_at"):
            return
        s.update({"started_at": now, "marker": marker, "order": ready, "total": len(ready),
                  "window_sec": window, "channel_id": channel, "done": {}, "fails_in_a_row": 0,
                  "gap_sec": float((rec.get("release") or {}).get("gap_sec") or DEFAULT_GAP_SEC),
                  "paused": False, "last_progress_at": now, "alerts": {}, "attempts": {},
                  "runner_spawned_at": now, "watchdog_spawned_at": now,
                  "missing_at_start": [m for m in members if m not in ready]})
    st = update_state(batch, init)
    if st.get("started_at") != now:
        return  # another sweep already started it
    logger.info("batch %s release started by msg=%s: %s members over %ss",
                batch, marker["message_id"], len(ready), window)
    _spawn("run", batch, logger)
    _spawn("watchdog", batch, logger)
    gap = float(st.get("gap_sec") or 0)
    held = off_day_until(channel, now)
    if held:
        text = (f"<@{mw.APPROVER_USER_ID}> **Your tap is in.** Today is a weekend or public holiday, so all "
                f"{len(ready)} emails wait and start {_day_et(held)}. You don't need to tap again.")
    elif gap:
        # Fixed-gap pacing starts the first eligible email immediately after approval
        # and schedules each subsequent email one configured interval later.
        total_min = max(1, round((len(ready) - 1) * gap / 60))
        text = (f"<@{mw.APPROVER_USER_ID}> **Started.** Your tap is in. The first of {len(ready)} emails "
                f"is going out now, then one every {_gap_words(gap)}. The last one goes about {total_min} "
                f"minutes from now, around {_et(now + (len(ready) - 1) * gap)}. The message below this one "
                "keeps the live count. I will ping you here if anything fails or stalls, and again when "
                "it is done.")
    else:
        mins = max(1, round(window / 60))
        text = (f"<@{mw.APPROVER_USER_ID}> **Started.** Your tap is in. {len(ready)} emails are "
                f"going out over the next {mins} minutes, about one every "
                f"{max(1, round(window / max(1, len(ready))))} seconds. The message below this one keeps "
                "the live count. I will ping you here if anything fails or stalls, and again when it is done.")
    mw.post_discord_message(channel, text, token, logger)
    mid = mw._post_message_id(channel, progress_line(st), token, logger)
    update_state(batch, lambda s: s.__setitem__("progress_message_id", mid))


def _reject_all(mw: Any, rec: dict[str, Any], batch: str, logger: logging.Logger, token: str) -> None:
    n = 0
    last: dict[str, Any] = {}
    for full in rec.get("members") or []:
        path = PENDING_DIR / f"{str(full)[:12]}.json"
        if path.exists():
            try:
                last = json.loads(path.read_text())
                mw.void_pending(path.stem, path, last, "REJECTED", logger, token)
                n += 1
            except Exception as exc:  # noqa: BLE001
                logger.error("batch %s reject of %s failed: %s", batch, path.stem, exc)
    update_state(batch, lambda s: s.__setitem__("rejected_at", time.time()))
    if last:
        mw.post_thread_report(last, f"Rejected. All {n} emails in that batch are voided. Nothing was sent.",
                              token, logger)


def _spawn(mode: str, batch: str, logger: logging.Logger) -> None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_PATH, "a") as log:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), mode, batch],
                             stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                             start_new_session=True, cwd=str(HERE))
        logger.info("batch %s: started %s process", batch, mode)
    except Exception as exc:  # noqa: BLE001
        logger.error("batch %s: could not start %s process: %s", batch, mode, exc)


def on_result(mw: Any, sha_prefix: str, pending: dict[str, Any], ok: bool, reason: str,
              token: str, logger: logging.Logger) -> None:
    """Called by the daemon's finalize for every member of a paced batch."""
    batch = str(pending.get("batch_full_sha", ""))[:12]
    now = time.time()
    person = bool(not ok and PERSON_BLOCK.search(reason or ""))
    retry_later = False
    gid = ""
    if ok:
        try:
            comp = json.loads((COMPLETED_DIR / f"{sha_prefix}.json").read_text())
            gid = str((comp.get("result") or {}).get("gmail_verification_detail", ""))
        except Exception:  # noqa: BLE001
            gid = ""
    else:
        retry_later = _retryable(mw, sha_prefix, pending, batch)
    flags: dict[str, Any] = {}

    def apply(s: dict[str, Any]) -> None:
        done = s.setdefault("done", {})
        attempts = s.setdefault("attempts", {})
        attempts[sha_prefix] = int(attempts.get(sha_prefix) or 0) + 1
        if ok:
            done[sha_prefix] = {"s": "sent", "at": now, "to": who(pending)}
            s["fails_in_a_row"] = 0
        elif retry_later and attempts[sha_prefix] < 2:
            s.setdefault("retry", {})[sha_prefix] = {"why": reason[:300], "to": who(pending)}
            s["fails_in_a_row"] = int(s.get("fails_in_a_row") or 0) + 1
            flags["queued_retry"] = True
        else:
            done[sha_prefix] = {"s": "skipped" if person else "failed", "at": now,
                                "to": who(pending), "why": reason[:400]}
            (s.get("retry") or {}).pop(sha_prefix, None)
            if not person:
                s["fails_in_a_row"] = int(s.get("fails_in_a_row") or 0) + 1
        s["last_progress_at"] = now
        c = counts(s)
        if (not ok and int(s.get("fails_in_a_row") or 0) >= PAUSE_AFTER_FAILS
                and not s.get("paused") and c["left"] > 0):
            s["paused"] = True
            s["paused_at"] = now
            s["paused_reason"] = reason[:300]
            flags["just_paused"] = True
        flags["counts"] = c
    st = update_state(batch, apply)
    if ok and gid:
        update_state(batch, lambda s: s["done"][sha_prefix].__setitem__("gid", gid))
    _edit_progress(mw, st, token, logger)
    c = flags.get("counts") or counts(st)
    name = who(pending)
    if not ok and not person and not flags.get("queued_retry"):
        note = (f"<@{mw.APPROVER_USER_ID}> One launch email did NOT send: {name}. Reason: {reason[:300]}\n"
                f"Sent {c['sent']} of {c['total']} so far. The rest keep going.")
        mw.post_discord_message(str(st.get("channel_id") or ""), note, token, logger)
        mw.post_errors_note(token, f":rotating_light: launch batch `{batch}` member `{sha_prefix}` not sent "
                            f"({name}): {reason[:600]}", logger)
    if flags.get("just_paused"):
        note = (f"<@{mw.APPROVER_USER_ID}> **The launch emails paused themselves** after "
                f"{st.get('fails_in_a_row')} failures in a row. Sent {c['sent']} of {c['total']}, "
                f"{c['left']} are waiting and safe. Last error: {reason[:300]}\n"
                f"I check the Gmail sign-in in {AUTO_RESUME_AFTER_SEC} seconds and resume by myself if it is healthy.")
        mw.post_discord_message(str(st.get("channel_id") or ""), note, token, logger)
        mw.post_errors_note(token, f":rotating_light: launch batch `{batch}` paused after "
                            f"{st.get('fails_in_a_row')} failures in a row. Last error: {reason[:600]}", logger)


def _retryable(mw: Any, sha_prefix: str, pending: dict[str, Any], batch: str) -> bool:
    """Only a failure that provably never sent, for a temporary reason, is retried."""
    try:
        rec = json.loads((FAILED_DIR / f"{sha_prefix}.json").read_text())
    except Exception:  # noqa: BLE001
        return False
    result = rec.get("result") or {}
    try:
        return (rec.get("delivery", "not_sent") == "not_sent"
                and (mw.is_transient_failure(result) or _sign_in_busy(mw, result))
                and mw.is_presend_failure(pending, result))
    except Exception:  # noqa: BLE001
        return False


def _sign_in_busy(mw: Any, result: dict[str, Any]) -> bool:
    """The Gmail sign-in could not be read in time, so no request reached Gmail."""
    if result.get("sequence_blocked") or result.get("presend_block") or result.get("timeout"):
        return False
    blob = " ".join(str(result.get(k, "")) for k in ("error", "stdout", "stderr")).lower()
    if "delivery unknown" in blob or any(m in blob for m in getattr(mw, "NON_RETRYABLE_MARKERS", ())):
        return False
    return any(m in blob for m in SIGN_IN_BUSY_MARKERS)


def _edit_progress(mw: Any, st: dict[str, Any], token: str, logger: logging.Logger, force: bool = False) -> None:
    mid = str(st.get("progress_message_id") or "")
    ch = str(st.get("channel_id") or "")
    if not (mid and ch):
        return
    with _EDIT_LOCK:
        now = time.time()
        if not force and now - _LAST_EDIT["at"] < EDIT_MIN_GAP_SEC:
            return
        _LAST_EDIT["at"] = now
    try:
        mw.edit_discord_message(ch, mid, progress_line(st), token, logger)
    except Exception as exc:  # noqa: BLE001
        logger.error("progress edit failed: %s", exc)


# ---- the runner --------------------------------------------------------------

def load_daemon() -> Any:
    spec = importlib.util.spec_from_file_location("marker_watcher", HERE / "marker-watcher.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["marker_watcher"] = mod
    spec.loader.exec_module(mod)
    return mod


def make_logger(name: str) -> logging.Logger:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        h = logging.handlers.RotatingFileHandler(LOG_PATH, maxBytes=5_000_000, backupCount=3)
        h.setFormatter(logging.Formatter(f"%(asctime)s %(levelname)s [{name} %(process)d] %(message)s"))
        logger.addHandler(h)
    return logger


def _restore_for_retry(mw: Any, sha_prefix: str, logger: logging.Logger) -> bool:
    """Put a provably unsent member back in pending/ with its exact bytes, for
    one more pass inside the same approved release."""
    fpath = FAILED_DIR / f"{sha_prefix}.json"
    if (PENDING_DIR / f"{sha_prefix}.json").exists() and not fpath.exists():
        return True  # never claimed (the forced test failure): its first real attempt
    try:
        rec = json.loads(fpath.read_text())
        pend = dict(rec.get("pending") or {})
        if not pend.get("full_sha"):
            return False
        pend.pop("claimed_at", None)
        pend["batch_retry_at"] = mw.now_iso()
        mw.atomic_write_json(PENDING_DIR / f"{sha_prefix}.json", pend)
        fpath.replace(FAILED_DIR / f"{sha_prefix}.first-attempt.{int(time.time())}.json")
        return True
    except Exception as exc:  # noqa: BLE001
        logger.error("could not restore %s for its retry: %s", sha_prefix, exc)
        return False


def _send_one(mw: Any, batch: str, sha_prefix: str, marker: dict[str, Any], token: str,
              logger: logging.Logger, timeout_sec: int) -> None:
    path = PENDING_DIR / f"{sha_prefix}.json"
    try:
        if not path.exists():
            if (COMPLETED_DIR / f"{sha_prefix}.json").exists():
                _record(batch, sha_prefix, "sent", "", "")
            else:
                _record(batch, sha_prefix, "failed", "the staged email was no longer there at send time", "")
            return
        pending = json.loads(path.read_text())
        approve, _reject = mw.find_approver_tokens(pending, token, logger)
        if approve is None:
            _record(batch, sha_prefix, "failed", "the approval could not be re-read at send time", who(pending))
            return
        if _forced_test_failure(mw, batch, sha_prefix, pending, token, logger):
            return
        mw.claim_and_execute(sha_prefix, path, marker, logger, token, timeout_sec=timeout_sec)
        st = read_state(batch)
        if sha_prefix in (st.get("done") or {}) or sha_prefix in (st.get("retry") or {}):
            return  # finalize already reported it through on_result
        if (COMPLETED_DIR / f"{sha_prefix}.json").exists():
            _record(batch, sha_prefix, "sent", "", who(pending))
        elif (INFLIGHT_DIR / f"{sha_prefix}.json").exists():
            _record(batch, sha_prefix, "unverified",
                    "Gmail accepted it but the Sent readback could not confirm it; never resent", who(pending))
            note = (f"<@{mw.APPROVER_USER_ID}> One launch email could not be confirmed: {who(pending)}. "
                    "It may have gone out. I will not resend it. Check Sent mail for it.")
            mw.post_discord_message(str(st.get("channel_id") or ""), note, token, logger)
            mw.post_errors_note(token, f":rotating_light: launch batch `{batch}` member `{sha_prefix}` unverified", logger)
        else:
            _record(batch, sha_prefix, "failed", "no result was recorded for this email", who(pending))
    except Exception as exc:  # noqa: BLE001
        logger.exception("send_one crashed sha=%s: %s", sha_prefix, exc)
        _record(batch, sha_prefix, "failed", f"the sender crashed on this email ({type(exc).__name__}: {exc})"[:300], "")


def _forced_test_failure(mw: Any, batch: str, sha_prefix: str, pending: dict[str, Any], token: str,
                         logger: logging.Logger) -> bool:
    """TEST CARDS ONLY. A batch record may name members whose first try is failed
    on purpose (release.test_force_temporary_failure), to show the retry on the
    real daemon. Nothing is sent on that try. It only ever applies to an email
    addressed to Owner themselves, so it can never touch a real recipient, and all
    it can do is delay that email until the retry pass."""
    try:
        forced = [str(x)[:12] for x in (load_record(batch).get("release") or {}).get("test_force_temporary_failure") or []]
    except Exception:  # noqa: BLE001
        return False
    to = str((pending.get("email") or {}).get("to", "")).strip().lower()
    if sha_prefix not in forced or to not in OWN_TEST_ADDRESSES:
        return False
    hit: dict[str, bool] = {}

    def apply(s: dict[str, Any]) -> None:
        attempts = s.setdefault("attempts", {})
        if int(attempts.get(sha_prefix) or 0) >= 1:
            return
        attempts[sha_prefix] = 1
        s.setdefault("retry", {})[sha_prefix] = {
            "why": "test: a temporary failure forced on purpose, before any send", "to": who(pending)}
        s["last_progress_at"] = time.time()
        hit["yes"] = True
    st = update_state(batch, apply)
    if not hit:
        return False
    logger.info("batch %s: forced test failure for %s (nothing sent on this try)", batch, sha_prefix)
    mw.post_discord_message(
        str(st.get("channel_id") or ""),
        f"**Test:** I forced a temporary failure on the email to {who(pending)}. Nothing went out on that try. "
        "It retries by itself after the others, with no tap from you.", token, logger)
    _edit_progress(mw, st, token, logger)
    return True


def _record(batch: str, sha_prefix: str, status: str, why: str, to: str) -> None:
    def apply(s: dict[str, Any]) -> None:
        s.setdefault("done", {})[sha_prefix] = {"s": status, "at": time.time(), "to": to, "why": why}
        s["last_progress_at"] = time.time()
    update_state(batch, apply)


def _gmail_probe(acct: str) -> str:
    try:
        r = subprocess.run([str(GWS_ACCT), acct, "gmail", "users", "getProfile", "--params",
                            json.dumps({"userId": "me"})], capture_output=True, text=True, timeout=45)
        return "" if r.returncode == 0 and "emailAddress" in r.stdout else \
            (r.stderr or r.stdout or f"exit {r.returncode}").strip()[-200:]
    except Exception as exc:  # noqa: BLE001
        return str(exc)[:200] or type(exc).__name__


def gmail_health(accounts: list[str], tries: int = 1) -> dict[str, str]:
    """'' when the account's Gmail sign-in answers, else the error. With tries above 1 a
    failed account is probed again after a short wait, so one slow Keychain read on a
    busy machine is not reported as a broken sign-in."""
    out = {}
    for acct in accounts:
        err = ""
        for n in range(max(1, tries)):
            err = _gmail_probe(acct)
            if not err:
                break
            if n + 1 < max(1, tries):
                _health_sleep(HEALTH_RETRY_WAITS[min(n, len(HEALTH_RETRY_WAITS) - 1)])
        out[acct] = err
    return out


def _health_with_heartbeat(batch: str, accounts: list[str]) -> dict[str, str]:
    """Probe the sign-in without letting the runner heartbeat go stale: a slow probe
    must not make the daemon start a second runner."""
    box: dict[str, str] = {}
    t = threading.Thread(target=lambda: box.update(gmail_health(accounts)), daemon=True)
    t.start()
    while t.is_alive():
        update_state(batch, lambda s: s.__setitem__("runner", {"pid": os.getpid(), "hb": time.time()}))
        t.join(1.0)
    return {a: box.get(a, "the sign-in probe did not finish") for a in accounts}


def run(batch: str) -> int:
    logger = make_logger("runner")
    mw = load_daemon()
    mw.ensure_dirs()
    token = mw.load_discord_token()
    st = read_state(batch)
    if not st.get("started_at") or st.get("finished_at"):
        logger.info("batch %s: nothing to run (started=%s finished=%s)", batch,
                    bool(st.get("started_at")), bool(st.get("finished_at")))
        return 0
    other = st.get("runner") or {}
    if alive(other.get("pid")) and int(other.get("pid")) != os.getpid() \
            and time.time() - float(other.get("hb") or 0) < RUNNER_STALE_SEC:
        logger.info("batch %s: another runner (pid %s) is alive; exiting", batch, other.get("pid"))
        return 0
    update_state(batch, lambda s: s.__setitem__("runner", {"pid": os.getpid(), "hb": time.time()}))
    logger.info("batch %s runner started pid=%s total=%s", batch, os.getpid(), st.get("total"))
    order = list(st.get("order") or [])
    total = max(1, len(order))
    spacing = float(st.get("window_sec") or 1800) / total
    if float(st.get("gap_sec") or 0):
        spacing = 0.0  # a fixed gap replaces the spread-over-window pacing
    started = float(st["started_at"])
    marker = dict(st.get("marker") or {})
    timeout_sec = int(getattr(mw, "DEFAULT_SEND_TIMEOUT_SEC", 300))
    active: dict[str, threading.Thread] = {}
    retried: set[str] = set()
    accounts: set[str] = set()

    while True:
        now = time.time()
        st = update_state(batch, lambda s: s.__setitem__("runner", {"pid": os.getpid(), "hb": now}))
        done = st.get("done") or {}
        for k in [k for k, t in active.items() if not t.is_alive()]:
            active.pop(k)
        if st.get("paused"):
            _maybe_resume(mw, batch, st, sorted(accounts) or ["work"], token, logger)
            time.sleep(1)
            continue
        channel = str(st.get("channel_id") or "")
        held = 0.0
        if any(m not in done for m in order):
            held = off_day_until(channel, now)
            if not held and now < float(st.get("hold_until") or 0):
                held = float(st["hold_until"])  # the working day has begun, but not 8 AM yet
        if held:
            first_hold = st.get("hold_until") != held

            def hold(s: dict[str, Any]) -> None:
                s["hold_until"] = held
                s["last_progress_at"] = now  # waiting on purpose is not a stall
            st = update_state(batch, hold)
            if first_hold:
                logger.info("batch %s: off day, holding until %s", batch, _day_et(held))
                _edit_progress(mw, st, token, logger, force=True)
                if done:  # a tap on an off day already said this in the first note
                    mw.post_discord_message(channel, f"The last {counts(st)['left']} emails wait for the next "
                                            f"working day and carry on {_day_et(held)}. Nothing for you to do.",
                                            token, logger)
            time.sleep(5)
            continue
        if st.get("hold_until"):
            st = update_state(batch, lambda s: s.pop("hold_until", None))
        todo = [m for m in order if m not in done and m not in active and m not in (st.get("retry") or {})]
        if not todo and not active:
            waiting = [m for m in (st.get("retry") or {}) if m not in retried]
            if waiting:
                for m in waiting:
                    retried.add(m)
                    if _restore_for_retry(mw, m, logger):
                        update_state(batch, lambda s, m=m: (s.get("retry") or {}).pop(m, None))
                        logger.info("batch %s: second pass for %s", batch, m)
                    else:
                        why = ((st.get("retry") or {}).get(m) or {}).get("why", "")
                        _record(batch, m, "failed", why or "failed and could not be retried", "")
                        update_state(batch, lambda s, m=m: (s.get("retry") or {}).pop(m, None))
                continue
            break
        for m in todo:
            if len(active) >= WORKERS:
                break
            due = started + order.index(m) * spacing
            if now < due and m not in retried:
                break  # members go in order; the next one is not due yet
            # gap_sec: minimum seconds between two sends, re-read every loop so pace can change live
            # Use the configured interval to prevent consecutive sends from running too close together.
            gap = float(st.get("gap_sec") or 0)
            if gap and (active or now - float(st.get("last_dispatch_at") or 0) < gap):
                break
            st = update_state(batch, lambda s, now=now: s.__setitem__("last_dispatch_at", now))
            try:
                accounts.add(str((json.loads((PENDING_DIR / f"{m}.json").read_text()).get("email") or {})
                                 .get("account") or "work"))
            except Exception:  # noqa: BLE001
                pass
            t = threading.Thread(target=_send_one, args=(mw, batch, m, marker, token, logger, timeout_sec),
                                 daemon=True)
            active[m] = t
            t.start()
        _pace_alert(mw, batch, st, started, spacing, total, token, logger)
        time.sleep(0.5)

    st = update_state(batch, lambda s: s.setdefault("finished_at", time.time()))
    _edit_progress(mw, st, token, logger, force=True)
    post_summary(mw, batch, token, logger)
    logger.info("batch %s runner finished: %s", batch, counts(st))
    return 0


def _maybe_resume(mw: Any, batch: str, st: dict[str, Any], accounts: list[str], token: str,
                  logger: logging.Logger) -> None:
    if st.get("resume_requested"):
        update_state(batch, lambda s: (s.__setitem__("paused", False), s.__setitem__("fails_in_a_row", 0),
                                       s.pop("resume_requested", None)))
        return
    now = time.time()
    paused_at = float(st.get("paused_at") or 0)
    last = float(st.get("resume_checked_at") or 0)
    probes = int(st.get("resume_probes") or 0) if last > paused_at else 0
    if now - paused_at < AUTO_RESUME_AFTER_SEC:
        return
    if last > paused_at and (float(st.get("resume_gave_up_at") or 0) > paused_at
                             or now - last < AUTO_RESUME_AFTER_SEC):
        return
    update_state(batch, lambda s: (s.__setitem__("resume_checked_at", time.time()),
                                   s.__setitem__("resume_probes", probes + 1)))
    health = _health_with_heartbeat(batch, accounts)
    bad = {k: v for k, v in health.items() if v}
    resumes = int(st.get("auto_resumes") or 0)
    ch = str(st.get("channel_id") or "")
    if not bad and resumes < MAX_AUTO_RESUMES:
        def go(s: dict[str, Any]) -> None:
            s["paused"] = False
            s["fails_in_a_row"] = 0
            s["auto_resumes"] = resumes + 1
            s["last_progress_at"] = time.time()
        st2 = update_state(batch, go)
        mw.post_discord_message(ch, f"<@{mw.APPROVER_USER_ID}> Gmail is healthy again, so the launch emails "
                                f"resumed by themselves. {counts(st2)['left']} to go.", token, logger)
        return
    if bad and probes + 1 < RESUME_PROBES:
        # Not healthy yet. Probe again after the next wait before calling it stuck.
        logger.warning("batch %s still paused, sign-in probe %s of %s failed: %s", batch, probes + 1,
                       RESUME_PROBES, bad)
        return
    update_state(batch, lambda s: s.__setitem__("resume_gave_up_at", time.time()))
    why = "; ".join(f"{k}: {v}" for k, v in bad.items()) or "it already resumed itself twice and failed again"
    mw.post_discord_message(ch, f"<@{mw.APPROVER_USER_ID}> **The launch emails are still paused** and need a "
                            f"fix: {why[:400]}. Nothing is lost: {counts(st)['left']} emails are waiting. "
                            "Reply here and the next worker resumes them.", token, logger)
    mw.post_errors_note(token, f":rotating_light: launch batch `{batch}` stays paused: {why[:600]}. "
                        f"Resume: set resume_requested to true in batches/{batch}.progress.json.", logger)


def _pace_alert(mw: Any, batch: str, st: dict[str, Any], started: float, spacing: float, total: int,
                token: str, logger: logging.Logger) -> None:
    c = counts(st)
    if spacing <= 0:
        return  # fixed-gap pacing: no window schedule to fall behind
    expected = min(total, int((time.time() - started) / spacing))
    behind = expected - c["done"] - WORKERS
    alerts = st.get("alerts") or {}
    level = int(alerts.get("behind_level") or 0)
    need = max(BEHIND_ALERT_MIN, total // 20) + level * 10
    if behind >= need:
        update_state(batch, lambda s: s.setdefault("alerts", {}).__setitem__("behind_level", level + 1))
        rate = c["done"] / max(1.0, time.time() - started)
        eta = time.time() + (c["left"] / rate if rate > 0 else 0)
        note = (f"<@{mw.APPROVER_USER_ID}> The launch emails are running behind: {c['done']} of {total} "
                f"done, {expected} expected by now. They keep going. "
                + (f"New finish time about {_et(eta)}." if rate > 0 else "Nothing has finished yet."))
        mw.post_discord_message(str(st.get("channel_id") or ""), note, token, logger)
        mw.post_errors_note(token, f":warning: launch batch `{batch}` behind pace: {c['done']}/{total}, "
                            f"expected {expected}.", logger)


# ---- summary ------------------------------------------------------------------

def post_summary(mw: Any, batch: str, token: str, logger: logging.Logger) -> None:
    """One final ping plus a file listing every recipient with a Sent link."""
    flag: dict[str, bool] = {}

    def claim(s: dict[str, Any]) -> None:
        if s.get("final_posted"):
            flag["skip"] = True
        else:
            s["final_posted"] = time.time()
    st = update_state(batch, claim)
    if flag.get("skip"):
        return
    c = counts(st)
    done = st.get("done") or {}
    rows = []
    for m in st.get("order") or []:
        d = done.get(m) or {"s": "failed", "why": "never attempted"}
        acct = "work"
        gid = d.get("gid", "")
        try:
            comp = json.loads((COMPLETED_DIR / f"{m}.json").read_text())
            acct = str(((comp.get("pending") or {}).get("email") or {}).get("account") or "work")
            gid = gid or str((comp.get("result") or {}).get("gmail_verification_detail", ""))
        except Exception:  # noqa: BLE001
            pass
        link = (f"https://mail.google.com/mail/?authuser={ACCT_LINK.get(acct, ACCT_LINK['work'])}#all/{gid}"
                if re.fullmatch(r"[0-9a-f]{8,24}", gid or "") else "")
        label = {"sent": "SENT", "skipped": "SKIPPED", "unverified": "NOT CONFIRMED"}.get(d.get("s"), "NOT SENT")
        when = _et(float(d["at"])) if d.get("at") else ""
        rows.append(f"{label}\t{d.get('to', '')}\t{when}\t{link or d.get('why', '')}")
    out = BATCHES_DIR / f"{batch}.summary.txt"
    out.write_text("Launch email release: every recipient\n"
                   f"Sent {c['sent']} of {c['total']}. Skipped {c['skipped']}. Not sent {c['failed']}. "
                   f"Not confirmed {c['unverified']}.\n\n" + "\n".join(rows) + "\n")
    bad = [f"- {done[m].get('to', m)}: {done[m].get('why', '')[:160]}"
           for m in st.get("order") or [] if (done.get(m) or {}).get("s") != "sent"]
    mins = max(1, round((float(st.get("finished_at") or time.time()) - float(st["started_at"])) / 60))
    text = (f"<@{mw.APPROVER_USER_ID}> **Launch emails done: {c['sent']} of {c['total']} sent**, each one "
            f"verified in Sent mail, in {mins} minutes.")
    if bad:
        text += f"\n\n**Not sent ({len(bad)}):**\n" + "\n".join(bad[:12])
        if len(bad) > 12:
            text += f"\nand {len(bad) - 12} more in the attached file."
    text += "\n\nThe attached file lists every recipient with a link to the email in Sent mail."
    try:
        r = subprocess.run([sys.executable, str(SEND_MESSAGE), "--channel-id", str(st.get("channel_id") or ""),
                            "--message", text[:1900], "--files", str(out)],
                           capture_output=True, text=True, timeout=120,
                           env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
        if r.returncode != 0:
            raise RuntimeError((r.stderr or r.stdout)[-300:])
    except Exception as exc:  # noqa: BLE001
        logger.error("summary upload failed, posting text only: %s", exc)
        mw.post_discord_message(str(st.get("channel_id") or ""), text[:1900], token, logger)
    if bad:
        mw.post_errors_note(token, f":warning: launch batch `{batch}` finished with {len(bad)} not sent. "
                            f"Detail: batches/{batch}.summary.txt", logger)


# ---- the watchdog --------------------------------------------------------------

def watchdog(batch: str) -> int:
    logger = make_logger("watchdog")
    mw = load_daemon()
    token = mw.load_discord_token()
    logger.info("batch %s watchdog started pid=%s", batch, os.getpid())
    last_ping = 0.0
    pings = 0
    while True:
        now = time.time()
        st = update_state(batch, lambda s: s.__setitem__("watchdog", {"pid": os.getpid(), "hb": now}))
        if not st.get("started_at"):
            return 0
        if st.get("finished_at"):
            if not st.get("final_posted") and now - float(st["finished_at"]) > 20:
                post_summary(mw, batch, token, logger)
            if st.get("final_posted"):
                logger.info("batch %s watchdog done", batch)
                return 0
            time.sleep(3)
            continue
        runner = st.get("runner") or {}
        runner_ok = alive(runner.get("pid")) and now - float(runner.get("hb") or 0) < RUNNER_STALE_SEC
        idle = now - float(st.get("last_progress_at") or st["started_at"])
        if not runner_ok and now - float(st.get("runner_spawned_at") or 0) > 20:
            logger.warning("batch %s: runner not alive; restarting it", batch)
            update_state(batch, lambda s: s.__setitem__("runner_spawned_at", now))
            _spawn("run", batch, logger)
        stall_after = max(STALL_SEC, float(st.get("gap_sec") or 0) + 300)  # a paced gap is not a stall
        if idle > stall_after and not st.get("paused") and now - last_ping > STALL_REPING_SEC and pings < 6:
            c = counts(st)
            last_ping = now
            pings += 1
            note = (f"<@{mw.APPROVER_USER_ID}> **The launch emails have stalled.** Nothing has gone out for "
                    f"{int(idle)} seconds. Sent {c['sent']} of {c['total']}, {c['left']} waiting. "
                    + ("The sender is running; a slow check is holding it." if runner_ok
                       else "The sender had stopped, so I restarted it."))
            mw.post_discord_message(str(st.get("channel_id") or ""), note, token, logger)
            mw.post_errors_note(token, f":rotating_light: launch batch `{batch}` stalled {int(idle)}s at "
                                f"{c['done']}/{c['total']} (runner alive: {runner_ok}).", logger)
        time.sleep(5)


# ---- preflight ------------------------------------------------------------------

_TASK_CACHE: dict[str, str] = {}


def _task_problem(ref: str) -> str:
    """Same check the send gate runs (task_link.require_active_task). '' when open."""
    if ref in _TASK_CACHE:
        return _TASK_CACHE[ref]
    try:
        import importlib.util
        p = HERE.parent.parent / "Skills" / "task-management" / "scripts" / "task_link.py"
        spec = importlib.util.spec_from_file_location("task_link_pf", p)
        tl = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tl)  # type: ignore[union-attr]
        tl.ensure_send_task(ref, create=False)  # check the linked task without creating one
        out = ""
    except Exception as exc:  # noqa: BLE001
        out = str(exc)[:200] or type(exc).__name__
    _TASK_CACHE[ref] = out
    return out


def preflight(batch: str, quiet: bool = False) -> int:
    """Check everything the release needs, before the tap. Posts one note."""
    logger = make_logger("preflight")
    mw = load_daemon()
    rec = load_record(batch)
    members = [str(m) for m in rec.get("members") or []]
    problems: list[str] = []
    owed: dict[str, int] = {}
    accounts: set[str] = set()
    ready = 0
    card_token_ids: set[str] = set()
    for full in members:
        path = PENDING_DIR / f"{full[:12]}.json"
        if not path.exists():
            problems.append(f"{full[:12]} is no longer staged")
            continue
        try:
            pend = json.loads(path.read_text())
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{full[:12]} unreadable ({exc})")
            continue
        if str(pend.get("batch_full_sha", "")).lower() != str(rec.get("batch_full_sha", "")).lower():
            problems.append(f"{who(pend)} points at another card")
            continue
        if not pend.get("discord_prompt_message_id"):
            problems.append(f"{who(pend)} has no card anchor")
            continue
        tid = str(pend.get("discord_token_message_id") or "")
        if tid:
            card_token_ids.add(tid)
        task_ref = str(pend.get("task") or "")
        if task_ref and not pend.get("task_exempt"):
            # A linked task may close between staging and approval. Check whether the
            # send gate would refuse it before requesting approval.
            bad_task = _task_problem(task_ref)
            if bad_task:
                problems.append(f"{who(pend)} links a task the send gate will refuse: {bad_task}")
                continue
        accounts.add(str((pend.get("email") or {}).get("account") or "work"))
        stc = SEND_TIME_CHECKS_DIR / f"{full}.json"
        try:
            for chk in json.loads(stc.read_text()).get("checks") or []:
                owed[chk] = owed.get(chk, 0) + 1
        except Exception:  # noqa: BLE001
            problems.append(f"{who(pend)} has no send-time check record")
            continue
        ready += 1
    if len(card_token_ids) > 1:
        problems.append(f"members span multiple Discord cards ({len(card_token_ids)} token ids)")
    overlaps = overlapping_live_batches(str(rec.get("batch_full_sha") or ""), members)
    for ov in overlaps:
        problems.append(
            f"another live batch ({ov['batch']}) also references {len(ov['shared'])} member(s); retire it first"
        )
    health = gmail_health(sorted(accounts), tries=3)
    for acct, err in health.items():
        if err:
            problems.append(f"Gmail sign-in for the {acct} account failed: {err}")
    try:
        hb = json.loads(mw.HEARTBEAT_PATH.read_text())
        age = time.time() - float(hb.get("at"))
        if age > 120 or not alive(hb.get("pid")):
            problems.append(f"the send daemon has not checked in for {int(age)} seconds")
    except Exception as exc:  # noqa: BLE001
        problems.append(f"the send daemon heartbeat is unreadable ({exc})")
    result = {"batch": batch, "members": len(members), "ready": ready, "owed_checks": owed,
              "gmail": {k: (v or "ok") for k, v in health.items()}, "problems": problems,
              "checked_at": mw.now_iso()}
    (BATCHES_DIR / f"{batch}.preflight.json").write_text(json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
    if quiet:
        return 0 if not problems else 1
    token = mw.load_discord_token()
    channel = str(rec.get("channel_id") or "")
    slow = sum(owed.values())
    if problems:
        text = (f"<@{mw.APPROVER_USER_ID}> **Launch email pre-check found {len(problems)} problem(s).** "
                f"{ready} of {len(members)} emails are ready.\n" + "\n".join(f"- {p}" for p in problems[:10]))
        mw.post_errors_note(token, f":rotating_light: launch batch `{batch}` preflight problems: "
                            + "; ".join(problems)[:1200], logger)
    else:
        text = (f"**Launch email pre-check passed.** All {ready} emails are staged, the Gmail sign-in works "
                "for every sending account and the send daemon is running. One tap on the card sends them.")
    if slow:
        text += (f"\n{slow} checks still run after the tap ("
                 + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in sorted(owed.items()))
                 + "). Each takes one to three minutes, so those emails can run past the 30 minutes.")
    mw.post_discord_message(channel, text[:1900], token, logger)
    return 0 if not problems else 1


def status(batch: str) -> int:
    st = read_state(batch)
    rec = load_record(batch)
    print(json.dumps({"batch": batch, "members": len(rec.get("members") or []),
                      "release": rec.get("release"), "not_before": rec.get("not_before"),
                      "counts": counts(st) if st else {}, "started_at": st.get("started_at"),
                      "finished_at": st.get("finished_at"), "paused": st.get("paused"),
                      "runner": st.get("runner"), "watchdog": st.get("watchdog"),
                      "retry": st.get("retry")}, indent=1))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["run", "watchdog", "preflight", "status"])
    ap.add_argument("batch")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    batch = a.batch[:12]
    if a.mode == "run":
        return run(batch)
    if a.mode == "watchdog":
        return watchdog(batch)
    if a.mode == "preflight":
        return preflight(batch, a.quiet)
    return status(batch)


if __name__ == "__main__":
    sys.exit(main())
