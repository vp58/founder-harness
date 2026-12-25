#!/usr/bin/env python3
"""Card after reply: a fresh Approve card waits for the worker's reply, then posts below it.

Keep the worker's reply together with its approval card.
Avoid placing the reply between duplicate email
templates"). A worker stages its card while it is still working, so the card
shows in the thread before the reply and then moves below it. Owner sees a card
appear, vanish and come back.

With the switch ON, request_approval.py checks and stages the card exactly as
before, but the Discord post waits in a held record. send_message.py posts the
card right after the worker's reply, under the same thread lock. The thread
reads: reply, then one card. Nothing moves.

A held card is never lost:
  - the reply in that thread releases it (send_message.py);
  - a small watcher, started with every hold, posts it when the worker ends
    without a reply, or after MAX_HOLD_SEC, whichever comes first;
  - a Discord failure at release puts the record back and the watcher retries;
  - if the retries run out, the watcher posts one note to #errors and the next
    post in the thread still releases the card.

The switch is OFF by default. It was built and left off until
after a product launch, by the owner's instruction not to
change the live card path before the launch. With the switch off this module
does nothing: no card is held, and release() finds nothing to post.

Flip it:
    python3 card_hold.py on      # hold cards for the reply
    python3 card_hold.py off     # back to posting at once (held cards post now)
    python3 card_hold.py status  # switch state and any held cards

Only a card staged by a thread worker with --no-wait is ever held, and only
while that thread has a live worker. Cron jobs, retriers and batch staging post
at once, as they always did.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
GW = VAULT / "x_System/Assistant/discord-gateway"
FLAG = Path(os.environ.get("CARD_HOLD_FLAG", str(GW / "card-after-reply.on")))
# Held records are short-lived run state, so they live in the gitignored logs folder.
HELD = Path(os.environ.get("CARD_HOLD_DIR", str(GW / "logs" / "held-cards")))
WORKERS = Path(os.environ.get("CX_WORKER_REG_DIR")
               or str(VAULT / "x_System/Assistant/logs/cx-chat-headless/workers"))
ERRORS_CHANNEL = "ERRORS_CHANNEL_ID"

MAX_HOLD_SEC = float(os.environ.get("CARD_HOLD_MAX_SEC", "300"))
NO_WORKER_GRACE_SEC = float(os.environ.get("CARD_HOLD_NO_WORKER_GRACE", "15"))
GIVE_UP_SEC = float(os.environ.get("CARD_HOLD_GIVE_UP_SEC", "1800"))
POLL_SEC = 2.0
STALE_CLAIM_SEC = 90.0


# --------------------------------------------------------------------------- switch

def enabled() -> bool:
    """The switch. CARD_AFTER_REPLY=0 or 1 wins over the flag file. Default: off."""
    env = os.environ.get("CARD_AFTER_REPLY", "").strip()
    if env == "0":
        return False
    if env == "1":
        return True
    try:
        return FLAG.exists()
    except OSError:
        return False


def _pid_alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def worker_alive(channel_id: str) -> bool:
    """True when a thread worker (dispatch_headless.py registry) is live for this thread."""
    try:
        files = list(WORKERS.glob("*.json"))
    except OSError:
        return False
    for f in files:
        try:
            rec = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        if str(rec.get("thread_id")) == str(channel_id) and _pid_alive(rec.get("pid")):
            return True
    return False


def should_hold(*, no_wait: bool, channel_id: str) -> bool:
    """Hold only a worker's own --no-wait card, in a thread whose worker is still running."""
    if not enabled() or not no_wait:
        return False
    if os.environ.get("CARD_HOLD_SKIP") == "1":
        return False
    if not os.environ.get("CX_DISPATCH_SELF"):   # not a thread worker: no reply is coming
        return False
    return worker_alive(str(channel_id))


# --------------------------------------------------------------------------- records

def _write(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with open(tmp, "w") as fh:
        json.dump(rec, fh)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _load(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return None


def held(channel_id: str | None = None) -> list[tuple[Path, dict]]:
    """Held cards, oldest first. Empty (and cheap) when nothing was ever held."""
    try:
        files = sorted(HELD.glob("*.json"))
    except OSError:
        return []
    out = []
    for f in files:
        rec = _load(f)
        if rec is None:
            continue
        if channel_id is not None and str(rec.get("channel_id")) != str(channel_id):
            continue
        out.append((f, rec))
    return sorted(out, key=lambda x: float(x[1].get("held_at") or 0))


def hold(*, channel_id: str, sha_prefix: str, chunks: list[str], pending_path: str,
         prev_card_ids: list[str] | None = None, keep_other_cards: bool = False,
         max_hold_sec: float | None = None, watch: bool = True) -> dict:
    """Write the held record and start its watcher. Raises on a write problem,
    so the caller posts the card at once instead."""
    rec = {
        "sha_prefix": sha_prefix,
        "channel_id": str(channel_id),
        "chunks": list(chunks),
        "pending_path": str(pending_path),
        "prev_card_ids": [str(i) for i in (prev_card_ids or [])],
        "keep_other_cards": bool(keep_other_cards),
        "held_at": time.time(),
        "held_at_utc": datetime.now(timezone.utc).isoformat(),
        "max_hold_sec": float(max_hold_sec if max_hold_sec is not None else MAX_HOLD_SEC),
        "attempts": 0,
    }
    path = HELD / f"{sha_prefix}.json"
    _write(path, rec)
    if watch and os.environ.get("CARD_HOLD_NO_WATCH") != "1":
        try:
            log = HELD / f"{sha_prefix}.watch.log"
            with open(log, "a") as fh:
                env = dict(os.environ)
                env.pop("THREAD_POST_LOCK_HELD", None)   # the watcher takes its own lock
                subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "watch",
                                  "--sha", sha_prefix],
                                 stdout=fh, stderr=subprocess.STDOUT, env=env,
                                 start_new_session=True)
        except Exception:  # noqa: BLE001  no watcher means no safety net: do not hold
            path.unlink(missing_ok=True)
            raise
    return rec


def start_mirror(sha_prefix: str, channel_id: str) -> str:
    """Same Gmail mirror start as request_approval.py PHASE 5, for a held email card."""
    mirror = VAULT / "x_System/Skills/utilities/api/gmail-api/scripts/mirror_card_draft.py"
    log_dir = VAULT / "x_System/Assistant/logs/gmail-mirror"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        with open(log_dir / f"{sha_prefix}.log", "a") as log_fh:
            subprocess.Popen([sys.executable, str(mirror), "--sha-prefix", sha_prefix,
                              "--channel-id", str(channel_id)],
                             stdout=log_fh, stderr=subprocess.STDOUT, start_new_session=True)
        return "started"
    except Exception as exc:  # noqa: BLE001  never block the card on the mirror
        return f"failed to start: {exc}"


# --------------------------------------------------------------------------- release

_RA = None


def _request_approval():
    """request_approval.py as a module: its atomic card post and durable write are reused."""
    global _RA
    if _RA is None:
        spec = importlib.util.spec_from_file_location("request_approval_for_hold",
                                                      HERE / "request_approval.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _RA = mod
    return _RA


def _after_stage(payload: dict, prev_ids: list[str]) -> list:
    sys.path.insert(0, str(HERE))
    import card_lifecycle  # noqa: E402
    return card_lifecycle.after_stage(payload, prev_ids)


def _claim(path: Path) -> Path | None:
    """One releaser per card: whoever renames the record first owns the post."""
    claim = path.with_name(f"{path.name}.releasing.{os.getpid()}.{int(time.time())}")
    try:
        os.rename(path, claim)
        return claim
    except OSError:
        return None


def release_one(path: Path, reason: str, ra=None, after_stage=None) -> dict:
    sha = path.name.split(".")[0]
    claim = _claim(path)
    if claim is None:
        return {"sha": sha, "status": "skipped", "why": "another poster is releasing it"}
    rec = _load(claim) or {}
    out = {"sha": sha, "reason": reason}
    try:
        pending_path = Path(rec.get("pending_path") or "")
        payload = _load(pending_path) if rec.get("pending_path") else None
        if payload is None:
            claim.unlink(missing_ok=True)
            return {**out, "status": "dropped",
                    "why": "its pending record is gone (voided, replaced or sent)"}
        if payload.get("discord_token_message_id"):
            claim.unlink(missing_ok=True)
            return {**out, "status": "dropped", "why": "the card is already posted"}
        ra = ra or _request_approval()
        try:
            draft_ids, token_id = ra.post_card_atomically(rec["channel_id"], rec["chunks"], sha)
        except BaseException as exc:  # noqa: BLE001  includes SystemExit from the atomic post
            rec["attempts"] = int(rec.get("attempts") or 0) + 1
            rec["last_error"] = str(exc)[:300]
            rec.setdefault("first_failure_at", time.time())
            _write(path, rec)                      # back in the queue, nothing lost
            claim.unlink(missing_ok=True)
            return {**out, "status": "failed", "why": rec["last_error"],
                    "attempts": rec["attempts"]}
        # Same anchor fields, same order, as request_approval.py PHASE 4.
        payload["discord_prompt_message_id"] = draft_ids[-1]
        payload["discord_draft_message_id"] = draft_ids[-1]
        payload["discord_token_message_id"] = token_id
        payload["discord_prompt_message_ids"] = draft_ids + [token_id]
        payload["held_for_reply_seconds"] = round(time.time() - float(rec.get("held_at") or time.time()), 1)
        payload["held_release_reason"] = reason
        ra.atomic_write_json_fsync(pending_path, payload)
        superseded: list = []
        if not rec.get("keep_other_cards"):
            try:
                superseded = (after_stage or _after_stage)(payload, rec.get("prev_card_ids") or [])
            except Exception as exc:  # noqa: BLE001  cleanup never fails a posted card
                superseded = [{"status": "skipped", "why": f"{type(exc).__name__}: {exc}"}]
        claim.unlink(missing_ok=True)
        return {**out, "status": "posted", "token_message_id": token_id,
                "prompt_message_ids": draft_ids + [token_id], "superseded": superseded,
                "held_seconds": payload["held_for_reply_seconds"]}
    except Exception as exc:  # noqa: BLE001  unknown trouble: put the record back
        try:
            if claim.exists() and not path.exists():
                os.rename(claim, path)
        except OSError:
            pass
        return {**out, "status": "failed", "why": f"{type(exc).__name__}: {exc}"}


def release(channel_id: str, reason: str = "reply posted", only_sha: str = "",
            ra=None, after_stage=None) -> list[dict]:
    """Post every held card for this thread, below whatever was just posted.

    Runs under the per-thread posting lock. A caller that already holds the lock
    (send_message.py) passes straight through, because the lock is inherited.
    """
    todo = [(p, r) for p, r in held(str(channel_id))
            if not only_sha or p.name.split(".")[0] == only_sha]
    if not todo:
        return []
    try:
        sys.path.insert(0, str(HERE))
        import thread_lock  # noqa: E402
        lock = thread_lock.channel_lock(str(channel_id))
    except Exception:  # noqa: BLE001  a lock problem never blocks a card
        import contextlib
        lock = contextlib.nullcontext()
    with lock:
        return [release_one(p, reason, ra=ra, after_stage=after_stage) for p, _r in todo]


# --------------------------------------------------------------------------- watcher

def _recover_stale(sha: str, now: float | None = None) -> bool:
    """A releaser that died mid-claim must not strand the card: put the record back."""
    now = now or time.time()
    path = HELD / f"{sha}.json"
    back = False
    for claim in HELD.glob(f"{sha}.json.releasing.*"):
        parts = claim.name.split(".")
        pid = parts[-2] if len(parts) >= 2 else ""
        try:
            age = now - claim.stat().st_mtime
        except OSError:
            continue
        if _pid_alive(pid) and age < STALE_CLAIM_SEC * 4:
            continue                             # a live releaser is still posting
        if not path.exists():
            try:
                os.rename(claim, path)
                back = True
            except OSError:
                pass
    return back


def _alert(rec: dict, why: str) -> None:
    """One plain note to #errors when the watcher runs out of retries."""
    minutes = int(GIVE_UP_SEC // 60)
    text = (
        "**A held Approve card could not post.**\n\n"
        f"**What:** the card for draft {rec.get('sha_prefix')} was waiting to post below a worker's reply "
        f"in <#{rec.get('channel_id')}>.\n"
        f"**What failed:** Discord refused the post for {minutes} minutes. Last error: {why[:200]}\n"
        "**What stopped:** that one card is not visible yet. Its draft and Gmail copy are safe.\n"
        "**Unblock:** nothing for Owner. The next message any bot posts in that thread posts the card. "
        "A worker can also run the card hold release for that thread."
    )
    try:
        subprocess.run([sys.executable, str(HERE / "send_message.py"), "--channel-id", ERRORS_CHANNEL,
                        "--message", text], capture_output=True, text=True, timeout=90)
    except Exception:  # noqa: BLE001
        pass


def watch(sha: str, *, sleep=time.sleep, clock=time.time, alert=None, ra=None,
          after_stage=None, max_loops: int | None = None) -> int:
    """Post the held card when no reply is coming. Exits as soon as the card is out."""
    path = HELD / f"{sha}.json"
    wait = 10.0
    loops = 0
    while True:
        loops += 1
        if max_loops is not None and loops > max_loops:
            return 2
        _recover_stale(sha, clock())
        if not path.exists():
            if not list(HELD.glob(f"{sha}.json.releasing.*")):
                return 0                         # released by the reply, or dropped
            sleep(1.0)
            continue
        rec = _load(path)
        if rec is None:
            sleep(POLL_SEC)
            continue
        age = clock() - float(rec.get("held_at") or clock())
        why = ""
        if age >= float(rec.get("max_hold_sec") or MAX_HOLD_SEC):
            why = f"no reply within {int(age)} seconds"
        elif age >= NO_WORKER_GRACE_SEC and not worker_alive(str(rec.get("channel_id"))):
            why = "the worker ended without a reply"
        elif not enabled():
            why = "the switch was turned off"
        if not why:
            sleep(POLL_SEC)
            continue
        res = release(str(rec.get("channel_id")), reason=why, only_sha=sha, ra=ra,
                      after_stage=after_stage)
        status = res[0]["status"] if res else "skipped"
        print(json.dumps({"at": datetime.now(timezone.utc).isoformat(), "sha": sha,
                          "why": why, "result": res}), flush=True)
        if status in ("posted", "dropped"):
            return 0
        if status == "failed":
            rec = _load(path) or rec
            first = float(rec.get("first_failure_at") or clock())
            if clock() - first >= GIVE_UP_SEC:
                (alert or _alert)(rec, str(res[0].get("why") or ""))
                return 1                         # the record stays: the next post releases it
            sleep(wait)
            wait = min(wait * 2, 120.0)
            continue
        sleep(POLL_SEC)


# --------------------------------------------------------------------------- CLI

def _status() -> dict:
    rows = []
    now = time.time()
    for p, r in held():
        rows.append({"sha": r.get("sha_prefix"), "channel_id": r.get("channel_id"),
                     "held_seconds": round(now - float(r.get("held_at") or now), 1),
                     "attempts": r.get("attempts", 0), "last_error": r.get("last_error", ""),
                     "worker_alive": worker_alive(str(r.get("channel_id")))})
    return {"switch": "on" if enabled() else "off", "flag_file": str(FLAG),
            "flag_file_present": FLAG.exists(), "env_override": os.environ.get("CARD_AFTER_REPLY", ""),
            "max_hold_seconds": MAX_HOLD_SEC, "held": rows}


def main() -> int:
    ap = argparse.ArgumentParser(description="Card after reply: switch, status, release, watcher.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    on = sub.add_parser("on", help="hold worker cards until the reply posts")
    on.add_argument("--note", default="")
    sub.add_parser("off", help="post cards at once (default); held cards post now")
    sub.add_parser("status", help="switch state and held cards")
    rel = sub.add_parser("release", help="post the held cards of one thread now")
    rel.add_argument("--channel-id", required=True)
    rel.add_argument("--reason", default="released by hand")
    w = sub.add_parser("watch", help="internal: post one held card when no reply is coming")
    w.add_argument("--sha", required=True)
    args = ap.parse_args()

    if args.cmd == "on":
        FLAG.parent.mkdir(parents=True, exist_ok=True)
        FLAG.write_text(json.dumps({"on_at": datetime.now(timezone.utc).isoformat(),
                                    "note": args.note}) + "\n")
        print(json.dumps(_status(), indent=2))
        return 0
    if args.cmd == "off":
        FLAG.unlink(missing_ok=True)
        flushed = []
        for ch in sorted({str(r.get("channel_id")) for _p, r in held()}):
            flushed += release(ch, reason="the switch was turned off")
        print(json.dumps({**_status(), "flushed": flushed}, indent=2))
        return 0
    if args.cmd == "status":
        print(json.dumps(_status(), indent=2))
        return 0
    if args.cmd == "release":
        print(json.dumps(release(args.channel_id, reason=args.reason), indent=2))
        return 0
    if args.cmd == "watch":
        return watch(args.sha)
    return 2


if __name__ == "__main__":
    sys.exit(main())
