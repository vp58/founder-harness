#!/usr/bin/env python3
"""Retry request_approval.py until the draft card is staged, then exit.

Why (never show draft messages without an Approve
button, or force the approver to reply twice before staging):
when staging fails because a check is temporarily unavailable (the provenance
judge timed out, a model backend hung), a worker must not post the draft body
as plain text. It reports only the error and unblock steps and leaves this
helper running, so the card with its Approve button appears by itself once
staging works, with no message needed from Owner.

Every gate stays in force: this helper only re-runs request_approval.py with
the same arguments. It never passes --allow-provenance-mention or any other
override. A real veto (the judge or a QA check rejects the draft) stops the
loop at once and reports the error to the thread without the draft body.

Usage:
  stage_when_ready.py --lock <lockfile> [--max-minutes 180] [--interval 120] \
      [--max-interval 900] [--max-attempts 12] -- <request_approval.py args...>
  stage_when_ready.py --status [--json]     every retrier, its state and the step it is in

Bounded and visible (after an earlier card hung four times with only
"attempt timed out" in a log): the wait between tries grows by half each time up to
--max-interval, the number of tries is capped, a try that passes its time limit is killed
with every process it started and reports the step it was in, and each retrier keeps a
status file that `--status` prints.

The lock file is refreshed with the current epoch on every attempt so sibling
workers on the same thread see a fresh stage lock and do not stage a second
card. A pending card that already exists for the same draft sha ends the loop.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
REQUEST = HERE / "request_approval.py"
SEND = HERE / "send_message.py"
PENDING = VAULT / "x_System/Assistant/discord-gateway/pending"

# Failures that mean "a check could not run", never "the draft was rejected".
TRANSIENT = (
    "Provenance judge unavailable",
    "worker_timeout",
    "interrupted",
    "all backends failed",
    "no_eligible_backend",
    "timed out",
    # A core source read failure is "could not
    # check", never a veto. The retrier used to stop on these as if rejected.
    "Prior-context check unavailable",
    "unreadable:",
    # Transient history read error: the send gate could not read Gmail history. Not a veto.
    "could not read prior history",
    "system_credential_unavailable",
    # get-secret.sh prints this when the credential store is
    # slow or its breaker is open; treat as transient, not a draft veto.
    "TRANSIENT: the credential store",
    "ratelimited",
    "rate limited",
    "HTTP 429",
    "HTTP 5",
    "Connection reset",
    "nodename nor servname",
    "Network is unreachable",
    "temporarily unavailable",
)
ERRORS_CHANNEL = "100000000007366903"
OWNER = "<@000000000000000000>"
PROGRESS_EVERY_SEC = 30 * 60


# A lapsed sign-in never heals on its own. Wait for the renewal (slow polling)
# instead of giving up after a few hours, so "the card posts by itself once it
# works" stays true.
CREDENTIAL_EXPIRED = {
    "graph_refresh_rejected": (
        "Microsoft Teams sign-in has expired. Cards no longer wait on Teams (rule teams-never-blocks), so this check failed on an older run.",
        "On the host machine, signed in as you@company.example, run `sudo /usr/bin/python3 "
        "__HARNESS_HOME__/x_System/Skills/utilities/api/teams-api/scripts/"
        "graph_auth.py whoami`. It asks only for your Mac password. The card then posts here by itself."),
}
CREDENTIAL_WAIT_HOURS = 72
CREDENTIAL_INTERVAL_SEC = 900

OP_LABEL = {"gmail_send": "email", "slack_post": "Slack post", "slack_update": "Slack edit",
            "teams_post": "Teams post", "whatsapp_send": "WhatsApp message"}


def _clean_error(out: str) -> str:
    """Drop the JSON stage_failure_report line; keep the human error text."""
    lines = [ln for ln in (out or "").splitlines()
             if ln.strip() and not ln.lstrip().startswith('{"stage_failure_report"')]
    return "\n".join(lines).strip()


def _expired_cause(text: str):
    for marker, pair in CREDENTIAL_EXPIRED.items():
        if marker in (text or ""):
            return pair
    return None


def _what(args: list[str]) -> str:
    op = _arg(args, "--send-operation")
    target = _arg(args, "--target") or _arg(args, "--email-to") or _arg(args, "--slack-channel")
    label = OP_LABEL.get(op, op or "draft")
    return f"{label} to {target}" if target else label


def _arg(args: list[str], name: str) -> str:
    for i, a in enumerate(args):
        if a == name and i + 1 < len(args):
            return args[i + 1]
        if a.startswith(name + "="):
            return a.split("=", 1)[1]
    return ""


def _draft_sha(args: list[str]) -> str:
    sha = _arg(args, "--draft-sha")
    if sha:
        return sha
    if _arg(args, "--send-operation") == "gmail_send":
        # The same sha request_approval.py gives an email card (recipient, subject, body and
        # thread), so the pending record, the status file and the trace all share one key.
        # Do not hash the draft file alone, or "a card already exists for
        # this draft" will not match an email card.
        body = _arg(args, "--email-body")
        bf = _arg(args, "--email-body-file") or _arg(args, "--draft-file")
        if not body and bf:
            try:
                body = Path(bf).read_text()
            except OSError:
                body = ""
        if body:
            return hashlib.sha256(
                f"{_arg(args, '--email-to')}\n{_arg(args, '--email-subject')}\n{body}\n"
                f"{_arg(args, '--email-thread-id')}".encode("utf-8")).hexdigest()
    f = _arg(args, "--draft-file")
    if f:
        return hashlib.sha256(Path(f).read_bytes()).hexdigest()
    return hashlib.sha256(_arg(args, "--draft-text").encode()).hexdigest()


def _already_pending(sha: str) -> bool:
    """A real card exists: the pending record has its Approve button message id.
    An anchorless record (staging died after the pending write) is NOT a card
    (audit finding)."""
    if not sha:
        return False
    import json as _json
    f = PENDING / f"{sha[:12]}.json"
    try:
        return bool(_json.loads(f.read_text()).get("discord_token_message_id"))
    except Exception:  # noqa: BLE001
        return False


def _post(channel: str, text: str) -> bool:
    """Post to Discord; on failure fall back to #errors and stderr (Codex audit #9)."""
    try:
        r = subprocess.run([sys.executable, str(SEND), "--channel-id", channel, "--message", text],
                           capture_output=True, text=True, timeout=60,
                           env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
        if r.returncode == 0:
            return True
        err = (r.stderr or r.stdout)[-300:]
    except Exception as e:  # noqa: BLE001
        err = str(e)
    print(f"discord post to {channel} failed: {err}", file=sys.stderr, flush=True)
    if channel != "100000000007366903":
        try:
            subprocess.run([sys.executable, str(SEND), "--channel-id", "100000000007366903", "--message",
                            f"stage_when_ready could not post to thread {channel}: {err[:300]}\n\n{text[:1200]}"],
                           capture_output=True, text=True, timeout=60)
        except Exception:  # noqa: BLE001
            pass
    return False


FINAL_DIR = VAULT / "x_System/Assistant/logs/cx-chat-headless/stage-final"
THREAD_GUARD = Path(os.environ.get("STAGE_THREAD_GUARD") or
                    VAULT / "x_System/Assistant/conversations/scripts/thread_guard.py")


def _plain_reason(out: str, last: str) -> str:
    """The checker's findings in words, without the JSON around them."""
    import re
    msgs = re.findall(r'"msg":\s*"((?:[^"\\]|\\.)*)"', out or "")
    if msgs:
        return "; ".join(dict.fromkeys(m.replace('\\"', '"') for m in msgs))[:300]
    lines = [ln.strip() for ln in (last or "").splitlines() if ln.strip() and ln.strip() not in "[]{},"]
    return (lines[-1] if lines else "no reason given")[:300]


def _owner_why(raw: str) -> str:
    """Everyday-words reason for the owner's thread. Raw text stays in #errors."""
    try:
        gw = Path(__file__).resolve().parents[5] / "Assistant" / "discord-gateway" / "scripts"
        if str(gw) not in sys.path:
            sys.path.insert(0, str(gw))
        import plain_reason  # noqa: PLC0415
        return plain_reason.short_reason(raw)
    except Exception:  # noqa: BLE001
        return "a final check did not pass"


def _hand_back_to_worker(channel: str, sha: str, why: str) -> bool:
    """Start one worker on the thread to fix the refused draft and restage it.
    Once per draft: the marker file is the bound. False means nothing started."""
    if os.environ.get("STAGE_HAND_BACK", "1") != "1" or not THREAD_GUARD.exists():
        return False
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    try:
        os.close(os.open(str(FINAL_DIR / f"{sha[:12]}.handed-back"), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False
    context = ("The Approve card for the draft you (or an earlier worker) prepared in this thread was refused by the "
               f"draft checker after that worker ended. Finding: {why}. Fix the draft yourself (for example add the "
               "missing signature), keep the Gmail draft in its thread in step, and restage it as ONE card. Do not "
               "ask Owner what to change unless the finding needs a decision only they can make.")
    try:
        r = subprocess.run([sys.executable, str(THREAD_GUARD), "redispatch", "--thread", channel, "--force", "--quiet",
                            "--key", sha[:12], "--reason", "the draft checker refused the card after the worker ended",
                            "--context", context], capture_output=True, text=True, timeout=180)
        import json
        return bool(json.loads((r.stdout or "{}").strip().splitlines()[-1]).get("ok"))
    except Exception as e:  # noqa: BLE001
        print(f"hand back to worker failed: {e}", file=sys.stderr, flush=True)
        return False


def _final_once(channel: str, sha: str, text: str) -> bool:
    """The only thread post this helper makes: one consolidated note per draft sha."""
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    marker = FINAL_DIR / f"{sha[:12]}.posted"
    try:
        fd = os.open(str(marker), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(fd)
    except FileExistsError:
        return False
    return _post(channel, text)


def _write_status(full_sha: str, /, **fields) -> None:
    """The retrier's visible state, one small file per draft (read by --status)."""
    try:
        FINAL_DIR.mkdir(parents=True, exist_ok=True)
        path = FINAL_DIR / f"{full_sha[:12]}.status.json"
        fields.setdefault("sha", full_sha[:12])
        try:
            cur = json.loads(path.read_text())
        except Exception:  # noqa: BLE001
            cur = {}
        cur.update(fields)
        cur["updated_at"] = time.time()
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(cur))
        os.replace(tmp, path)
    except Exception as e:  # noqa: BLE001  status never breaks a retry
        print(f"status write failed: {e}", file=sys.stderr, flush=True)


def _last_step(trace: Path) -> str:
    """The last step the staging run wrote to its trace file."""
    try:
        lines = [ln for ln in trace.read_text().splitlines() if ln.strip()]
        d = json.loads(lines[-1])
        who = f" for {d['addr']}" if d.get("addr") else ""
        return f"{d.get('step', '?')}{who}"
    except Exception:  # noqa: BLE001
        return ""


def _kill_group(proc) -> None:
    """Stop the staging run and everything it started (model judges, Gmail readers)."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            return
        try:
            proc.wait(timeout=5)
            return
        except subprocess.TimeoutExpired:
            continue


def _run_attempt(cmd: list[str], timeout: float, env: dict, trace: Path) -> tuple[int, str]:
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            env=env, cwd=str(VAULT), start_new_session=True)
    try:
        out, _ = proc.communicate(timeout=timeout)
        return proc.returncode, out or ""
    except subprocess.TimeoutExpired:
        step = _last_step(trace)
        _kill_group(proc)
        return 124, f"attempt timed out after {timeout:.0f}s" + (f" in step {step}" if step else "")


def _pid_alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def status_rows(max_age_hours: float = 24) -> list[dict]:
    """Every retrier seen in the last day, newest first, with a liveness check."""
    rows = []
    now = time.time()
    for f in FINAL_DIR.glob("*.status.json") if FINAL_DIR.exists() else []:
        try:
            d = json.loads(f.read_text())
        except Exception:  # noqa: BLE001
            continue
        if now - float(d.get("updated_at") or 0) > max_age_hours * 3600:
            continue
        if d.get("state") in ("trying", "waiting") and not _pid_alive(d.get("pid")):
            d["state"] = "dead"  # the retrier process is gone without a final state
        if d.get("state") == "trying":
            d["step"] = _last_step(Path(d.get("trace") or "")) or d.get("step", "")
        rows.append(d)
    return sorted(rows, key=lambda d: -float(d.get("updated_at") or 0))


def print_status(as_json: bool = False) -> int:
    rows = status_rows()
    if as_json:
        print(json.dumps(rows, indent=2))
        return 0
    if not rows:
        print("no card retriers in the last 24 hours")
        return 0
    now = time.time()
    for d in rows:
        nxt = ""
        if d.get("state") == "waiting" and d.get("next_try_at"):
            nxt = f", next try in {max(0, int(d['next_try_at'] - now))}s"
        step = f", step {d['step']}" if d.get("step") and d.get("state") == "trying" else ""
        err = f" | last error: {str(d.get('last_error'))[:160]}" if d.get("last_error") else ""
        print(f"{d.get('sha', '?')[:12]}  {d.get('state', '?'):8}  try {d.get('attempt', 0)}/{d.get('max_attempts', '?')}"
              f"  thread {d.get('channel', '?')}  {d.get('what', '')}{step}{nxt}"
              f"  (updated {int((now - float(d.get('updated_at') or now)) / 60)} min ago){err}")
    return 0


def _single_retrier(sha: str):
    """One retrier per draft sha (two retriers could post two cards)."""
    import fcntl
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(FINAL_DIR / f"{sha[:12]}.retrier.lock", "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return None
    return fh


def main() -> int:
    if "--status" in sys.argv[1:]:
        return print_status("--json" in sys.argv[1:])
    ap = argparse.ArgumentParser()
    ap.add_argument("--lock", required=True)
    ap.add_argument("--max-minutes", type=int, default=180)
    ap.add_argument("--interval", type=int, default=120, help="first wait between tries, seconds")
    ap.add_argument("--max-interval", type=int, default=900, help="longest wait between tries, seconds")
    ap.add_argument("--backoff", type=float, default=1.5, help="each wait is this many times the last")
    ap.add_argument("--max-attempts", type=int, default=12)
    # Longer than request_approval.py's own staging budget (600s plus the preflight floor),
    # so a healthy run always ends by itself and this kill timer is the last resort.
    ap.add_argument("--attempt-timeout", type=int, default=780)
    ap.add_argument("rest", nargs=argparse.REMAINDER)
    ns = ap.parse_args()
    args = [a for a in ns.rest if a != "--"] if ns.rest[:1] == ["--"] else ns.rest
    if "--allow-provenance-mention" in args:
        print("refused: this helper never passes overrides", file=sys.stderr)
        return 2
    channel = _arg(args, "--channel-id")
    sha = _draft_sha(args)
    held = _single_retrier(sha)
    if held is None:
        print(f"another retrier already holds draft {sha[:12]}; exiting")
        return 0
    deadline = time.time() + ns.max_minutes * 60
    env = dict(os.environ)
    env.setdefault("PROVENANCE_JUDGE_TIMEOUT", "150")
    # request_approval.py's staging-failure report stays quiet under the retrier:
    # this loop posts its own progress and final result (no double posts).
    env["REQUEST_APPROVAL_UNDER_RETRIER"] = "1"
    # The staging run limits itself to a little less than this helper's kill timer, so it
    # ends with a card (email) or a clear "timed out" error (chat) before it is killed.
    env.setdefault("STAGE_BUDGET_SEC", str(max(120, ns.attempt_timeout - 180)))
    FINAL_DIR.mkdir(parents=True, exist_ok=True)
    trace = FINAL_DIR / f"{sha[:12]}.trace.jsonl"
    env["STAGE_TRACE_FILE"] = str(trace)
    attempt = 0
    last = ""
    started = time.time()
    next_progress = started + PROGRESS_EVERY_SEC
    wait = max(1, ns.interval)
    max_attempts = max(1, ns.max_attempts)
    _write_status(sha, sha=sha[:12], channel=channel, what=_what(args), pid=os.getpid(), state="trying",
                  attempt=0, max_attempts=max_attempts, started_at=started, deadline_at=deadline,
                  trace=str(trace), last_error="")
    while time.time() < deadline and attempt < max_attempts:
        attempt += 1
        Path(ns.lock).write_text(str(int(time.time())))
        if _already_pending(sha):
            print(f"attempt {attempt}: card already staged for {sha[:12]}")
            _write_status(sha, state="staged", attempt=attempt, step="")
            return 0
        try:
            trace.write_text("")  # one trace per try
        except OSError:
            pass
        _write_status(sha, state="trying", attempt=attempt, next_try_at=None)
        rc, out = _run_attempt([sys.executable, str(REQUEST), *args], ns.attempt_timeout, env, trace)
        stamp = time.strftime("%I:%M %p")
        if rc == 0:
            print(f"{stamp} attempt {attempt}: staged\n{out[-600:]}")
            _write_status(sha, state="staged", attempt=attempt, step="", last_error="")
            return 0
        last = (_clean_error(out) or out.strip())[-400:]
        if _expired_cause(out):
            wait = max(wait, CREDENTIAL_INTERVAL_SEC)
            deadline = max(deadline, started + CREDENTIAL_WAIT_HOURS * 3600)
            max_attempts = 10 ** 6  # a lapsed sign-in is waited out, however many tries
        print(f"{stamp} attempt {attempt}: rc={rc} {last}", flush=True)
        if not any(t in out for t in TRANSIENT):
            # A usage or crash error is the caller's bug: log it, never post a
            # traceback into Owner's thread.
            if "Traceback" in out or "requires --" in out or "error: argument" in out:
                _write_status(sha, state="error", attempt=attempt, last_error=last[:300])
                return 2
            _write_status(sha, state="refused", attempt=attempt, last_error=last[:300])
            # No "stopped on a check" pings in the owner's thread.
            # The veto goes to #errors; their thread gets ONE consolidated note per
            # draft (never repeated), with the exact unblock step and no draft body.
            _post(ERRORS_CHANNEL, f"stage_when_ready: veto, no card staged (channel {channel}, "
                                  f"draft {sha[:12]}): {last[:600]}")
            if channel:
                why = _plain_reason(out, last)
                # Refusal hand-back: previously, the worker had already ended when the
                # checker refused its draft, so the refusal reached Owner as raw JSON
                # with "reply here with the change you want", and the card never
                # posted. A refusal is the worker's to fix: hand it back once.
                if _hand_back_to_worker(channel, sha, why):
                    _final_once(channel, sha, f"I could not post this card yet because {_owner_why(why)}. "
                                "A worker is fixing it and the card posts here when it passes.")
                else:
                    _final_once(channel, sha, f"I could not post this card because {_owner_why(why)}. "
                                "Reply here with the change you want.")
            return 1
        if time.time() >= next_progress:
            # Never silent, but progress goes to #errors only
            # (nothing in the owner's thread until the card passes).
            mins = int((time.time() - started) / 60)
            _post(ERRORS_CHANNEL, f"stage_when_ready: still retrying the card for <#{channel}> "
                                  f"(draft {sha[:12]}, {attempt} tries, {mins} min). Last error: {last[:300]}")
            next_progress = time.time() + PROGRESS_EVERY_SEC
        if attempt >= max_attempts:
            break
        pause = max(0.0, min(wait, deadline - time.time()))
        _write_status(sha, state="waiting", attempt=attempt, last_error=last[:300],
                      next_try_at=time.time() + pause, max_attempts=max_attempts, deadline_at=deadline)
        time.sleep(pause)
        wait = min(max(ns.max_interval, ns.interval), wait * max(1.0, ns.backoff))
    _write_status(sha, state="gave_up", attempt=attempt, last_error=last[:300], next_try_at=None)
    _post(ERRORS_CHANNEL, f"stage_when_ready: gave up after {attempt} tries over "
                          f"{int((time.time() - started) / 60)} min (channel {channel}, "
                          f"draft {sha[:12]}): {last[:600]}")
    if channel:
        mins = int((time.time() - started) / 60)
        gm = (" The Gmail draft is saved." if _arg(args, "--send-operation") == "gmail_send" else "")
        cause = _expired_cause(last)
        if cause:
            reason, unblock = cause
        else:
            reason = f"A pre-send check never came back: {last[:300]}"
            unblock = "Reply here and the worker restages it."
        _final_once(channel, sha, f"I could not post the card for the {_what(args)} after {mins} minutes "
                    f"because {_owner_why(last) if not cause else reason.rstrip('.').lower()}.{gm} {unblock}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
