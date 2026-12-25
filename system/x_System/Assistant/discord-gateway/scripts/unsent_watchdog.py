#!/usr/bin/env python3
"""Unsent-approvals watchdog. Alert the approver whenever an
approved send fails to complete.

Runs every 2 minutes from its LaunchAgent (via run-cron.sh) and is independent
of the approval daemon, so it still fires if the daemon itself is down. It never
sends anything to a third party and never re-executes a send. It only reads the
daemon's state directories and the router log, then posts loud reports.

Checks, every run:
  1. Daemon alive: the marker-watcher LaunchAgent has a running pid AND its
     sweep heartbeat is fresh (a wedged loop keeps its pid).
  1b. Button listener alive: the gateway client that receives every
     tap has a pid, a fresh heartbeat and a live Discord connection. If not, this
     job restarts it by its own service name and says so in #errors. This
     detects outages even when nobody is pressing buttons.
  2. Approved-but-unsent: a failed/<sha>.json inside the lookback window that has
     no completed/, voided/ or .resolved record. If pending/<sha>.json also
     exists it was re-armed or restaged and is waiting on a tap: reported as
     "waiting on your tap". Otherwise it is "approved but NOT sent".
  3. Stuck in flight: inflight/<sha>.json older than 15 minutes.
  4. Click never executed: the router recorded an Approve click for a sha that
     is still sitting in pending/ more than 5 minutes later.

Each problem is reported to its originating thread (with a mention so it
pushes) and to #errors, then re-reported every 6 hours until it clears. A
problem that clears gets no further posts. The thread hears about each problem once;
re-reports go to #errors only. Exit 0 always unless the state
directories are unreadable (exit 2), so run-cron.sh posts that failure.

Resolve a record by hand: touch failed/<sha>.resolved (it was handled another
way), or let a fresh send complete it. A .resolved older than the failure record's
failed_at is stale (written for an earlier failure on the same sha) and is ignored.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
PENDING = HERE / "pending"
INFLIGHT = HERE / "inflight"
COMPLETED = HERE / "completed"
VOIDED = HERE / "voided"
FAILED = HERE / "failed"
STATE = HERE / "state" / "unsent-watchdog.json"
ROUTER_LOG = HERE / "logs" / "router.log"
SEND_MESSAGE = HERE.parents[1] / "Skills" / "utilities" / "api" / "discord-api" / "scripts" / "send_message.py"

ERRORS_CHANNEL_ID = "100000000007366903"
APPROVER_USER_ID = "000000000000000000"
sys.path.insert(0, str(HERE.parents[1] / "Scripts"))
import owner_settings as _owner  # noqa: E402

DAEMON_LABEL = _owner.service("discord-marker-watcher")
GATEWAY_LABEL = _owner.service("discord-gateway-client")
NOT_HERE = "not scheduled on this computer"  # turned off, or another computer runs it: nothing to report or start here
GATEWAY_STATE = Path(os.path.expanduser("~/.local/state/discord-gateway"))
GATEWAY_STALE_SEC = 60       # it writes a heartbeat every 5 seconds
GATEWAY_NO_LINK_SEC = 300    # running, but no Discord connection for this long
HEARTBEAT = HERE / "state" / "marker-watcher-heartbeat.json"
HEARTBEAT_STALE_SEC = 20 * 60  # one long send can block the sweep loop ~17 min
LOOKBACK_DAYS = 14
REPING_SEC = 6 * 3600
INFLIGHT_STUCK_SEC = 15 * 60
CLICK_UNEXECUTED_SEC = 5 * 60
CLICK_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ INFO approve click sha=([a-f0-9]{12,64}) "
    r"durable-record status=(\d+)")


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception:  # noqa: BLE001
        return {}


def pend_of(rec: dict) -> dict:
    p = rec.get("pending")
    return p if isinstance(p, dict) else {}


def describe(pending: dict) -> str:
    op = pending.get("operation", "send")
    if op in ("slack_post", "slack_update"):
        sl = pending.get("slack") or {}
        text = str(sl.get("text", "")).strip().replace("\n", " ")
        return f"Slack {sl.get('channel', '')}: \"{text[:90]}\""
    if op == "gmail_send":
        em = pending.get("email") or {}
        return f"email to {em.get('to', '')}, subject \"{em.get('subject', '')}\""
    if op == "teams_post":
        return "Teams channel post"
    if op == "whatsapp_send":
        wa = pending.get("whatsapp") or {}
        return f"WhatsApp message to {wa.get('chat_name') or wa.get('chat_jid', '')}"
    return op


def gateway_fault(now: float) -> tuple[str, str]:
    """What is wrong with the button listener: ("", "") when healthy, else
    (action, plain reason). Actions: start, restart, tell (never restart: it
    stopped itself on an error only a person can fix)."""
    alive, detail = daemon_alive(GATEWAY_LABEL)
    if (GATEWAY_STATE / "fatal.json").exists():
        return "tell", "Discord refused its login, so it stopped itself: " + str(
            load(GATEWAY_STATE / "fatal.json").get("reason", ""))[:200]
    if not alive:
        # An unreadable service list is not proof that it is down.
        return ("", "") if detail == NOT_HERE or detail.startswith("launchctl failed") else ("start", "it was not running")
    hb = load(GATEWAY_STATE / "heartbeat.json")
    try:
        age = now - float(hb.get("at"))
    except Exception:  # noqa: BLE001
        return "restart", "it is running but has no readable heartbeat"
    if age > GATEWAY_STALE_SEC:
        return "restart", f"it is running but froze {int(age)} seconds ago"
    mark = GATEWAY_STATE / "no-link-since"
    if hb.get("live"):
        mark.unlink(missing_ok=True)
        return "", ""
    if not mark.exists():
        mark.write_text(str(now))
    since = now - mark.stat().st_mtime
    if since > GATEWAY_NO_LINK_SEC:
        return "tell", f"it has had no connection to Discord for {int(since // 60)} minutes and keeps retrying"
    return "", ""


def heal_gateway(now: float, dry_run: bool) -> dict | None:
    """Bring the button listener back if it is down. Returns a line for #errors."""
    action, reason = gateway_fault(now)
    if not action:
        return None
    if action in ("start", "restart") and not dry_run:
        time.sleep(5)  # launchd may be restarting it this very moment
        action, reason = gateway_fault(time.time())
        if not action:
            return None
    fixed = "Buttons do not work until it is fixed by hand."
    if action in ("start", "restart"):
        # It never sends anything itself, so a restart cannot cut off a send.
        cmd = ["launchctl", "kickstart"] + (["-k"] if action == "restart" else [])
        cmd.append(f"gui/{os.getuid()}/{GATEWAY_LABEL}")
        if dry_run:
            print("[dry-run] would run:", " ".join(cmd), file=sys.stderr)
        else:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            for _ in range(15):
                time.sleep(2)
                hb = load(GATEWAY_STATE / "heartbeat.json")
                if hb.get("live") and time.time() - float(hb.get("at") or 0) < 15:
                    fixed = "I restarted it and it is connected again."
                    break
            else:
                fixed = f"A restart did not bring it back ({r.stderr.strip()[:150] or 'no error shown'})."
    # The hour is in the key so a fault that comes back later is reported again.
    return {"key": f"gateway:{action}:{time.strftime('%Y%m%d' if action == 'tell' else '%Y%m%d%H', time.localtime(now))}", "channel": "",
            "text": f"The button listener was down: {reason}. {fixed} "
                    "Taps made while it was down were not received."}


def daemon_alive(label: str = DAEMON_LABEL) -> tuple[bool, str]:
    if not label:
        return False, NOT_HERE
    try:
        out = subprocess.run(["launchctl", "list"], capture_output=True, text=True,
                             timeout=20).stdout
    except Exception as exc:  # noqa: BLE001
        return False, f"launchctl failed: {exc}"
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 3 and parts[2] == label:
            return parts[0].strip() not in ("-", ""), line.strip()
    return False, "LaunchAgent not loaded"


def recent_clicks(now: float) -> dict[str, float]:
    clicks: dict[str, float] = {}
    try:
        lines = ROUTER_LOG.read_text(errors="replace").splitlines()[-4000:]
    except Exception:  # noqa: BLE001
        return clicks
    for line in lines:
        m = CLICK_RE.match(line)
        if not m:
            continue
        try:
            ts = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"))
        except ValueError:
            continue
        if now - ts < LOOKBACK_DAYS * 86400:
            sha = m.group(2)[:12]
            if ts >= clicks.get(sha, 0):
                # Remember whether the latest tap for this card was refused by
                # Discord (the router already notified the thread).
                if int(m.group(3)) >= 400:
                    LOST_CLICKS.add(sha)
                else:
                    LOST_CLICKS.discard(sha)
            clicks[sha] = max(ts, clicks.get(sha, 0))
    return clicks


LOST_CLICKS: set[str] = set()


def sent_another_way(rec: dict) -> bool:
    """The send was refused because this same email had already gone out after the card
    was staged (a manual send or an earlier attempt may have succeeded).
    Avoid false unsent alerts when delivery can be independently verified.
    Needs the refusal's own Sent-mail evidence: same subject, dated after staging."""
    from email.utils import parsedate_to_datetime
    base = pend_of(rec)
    out = str((rec.get("result") or {}).get("stdout", ""))
    try:
        staged = datetime.fromisoformat(str(base["created_at"]))
        sends = json.loads(out[out.index("{"):])["recent_sends"]
        subject = str(base["email"]["subject"]).strip()
        return bool(subject) and any(
            str(s.get("subject", "")).strip() == subject and parsedate_to_datetime(s["date"]) > staged
            for s in sends)
    except Exception:  # noqa: BLE001 - no clear evidence: keep the alert
        return False


def find_problems(now: float) -> list[dict]:
    problems: list[dict] = []
    alive, detail = daemon_alive()
    if alive:
        hb = load(HEARTBEAT)
        try:
            age = now - float(hb.get("at"))
        except Exception:  # noqa: BLE001
            age = None
        # A missing, unreadable or future heartbeat is unhealthy.
        if age is None:
            alive, detail = False, "it is running but has never written a readable heartbeat"
        elif age < -300:
            alive, detail = False, "its heartbeat is dated in the future"
        elif age > HEARTBEAT_STALE_SEC:
            alive, detail = False, f"its sweep loop has not checked in for {int(age // 60)} minutes"
    if not alive and detail != NOT_HERE:
        problems.append({"key": "daemon-down", "channel": "",
                         "text": f"The approval send daemon is NOT running ({detail}). "
                                 "Approve taps will not send until it restarts."})
    for f in sorted(FAILED.glob("*.json")):
        sha = f.stem
        if not re.fullmatch(r"[a-f0-9]{12,64}", sha):
            continue
        if (COMPLETED / f"{sha}.json").exists() or (VOIDED / f"{sha}.json").exists():
            continue
        rec = load(f)
        try:
            failed_at = datetime.fromisoformat(str(rec.get("failed_at"))).timestamp()
        except Exception:  # noqa: BLE001
            failed_at = f.stat().st_mtime
        # A .resolved only covers the failure it was written for. A restaged card keeps
        # its sha, so a later failure on the same sha overwrites failed/<sha>.json while an
        # older .resolved still sits beside it. Compare timestamps so an earlier
        # resolution cannot suppress a later failure.
        resolved = FAILED / f"{sha}.resolved"
        if resolved.exists():
            if resolved.stat().st_mtime >= failed_at:
                continue
        if now - failed_at > LOOKBACK_DAYS * 86400:
            continue
        if sent_another_way(rec):
            continue
        pending = load(PENDING / f"{sha}.json")
        base = pend_of(rec)
        channel = str((pending or base).get("discord_prompt_channel_id", ""))
        when = datetime.fromtimestamp(failed_at).strftime("%b %-d, %-I:%M %p ET")
        what = describe(pending or base)
        reason = str(rec.get("reason", ""))[:300]
        # Use one plain sentence, posted once. The send daemon
        # already told the thread in one sentence when the send failed, so these
        # records go to #errors only (channel ""), with the full detail.
        channel = ""
        if pending:
            problems.append({"key": f"awaiting:{sha}", "channel": channel,
                             "text": (f"Approved on {when} but it did NOT send ({reason}). "
                                      f"A fresh Approve button is waiting in this thread: {what}.")})
        else:
            problems.append({"key": f"unsent:{sha}", "channel": channel,
                             "text": (f"Approved on {when} but it was NOT sent and nothing is "
                                      f"staged to retry it: {what}. Reason: {reason}. Ask in this "
                                      "thread for a restage, or mark it handled.")})
    for f in sorted(INFLIGHT.glob("*.json")):
        p = load(f)
        # Age from the claim, not the file time: the daemon rewrites unverified
        # entries every few minutes.
        try:
            age = now - datetime.fromisoformat(str(p.get("claimed_at"))).timestamp()
        except Exception:  # noqa: BLE001
            age = now - f.stat().st_mtime
        if age > INFLIGHT_STUCK_SEC:
            problems.append({"key": f"inflight:{f.stem}",
                             "channel": str(p.get("discord_prompt_channel_id", "")),
                             "text": (f"An approved send has been in flight for {int(age // 60)} "
                                      f"minutes without a result: {describe(p)}.")})
    for sha, ts in recent_clicks(now).items():
        pf = PENDING / f"{sha}.json"
        if not pf.exists():
            continue
        p = load(pf)
        rearmed = str(p.get("rearmed_at") or p.get("created_at") or "")
        try:
            anchor = datetime.fromisoformat(rearmed).timestamp() if rearmed else 0
        except ValueError:
            anchor = 0
        if ts > anchor and now - ts > CLICK_UNEXECUTED_SEC:
            # Use plain words and give a clear next step. Explain whether the
            # send went through and how to retry it. A
            # tap Discord refused was already
            # reported in the thread by the router, so that one goes to #errors only.
            lost = sha in LOST_CLICKS
            problems.append({"key": f"click:{sha}",
                             "channel": "" if lost else str(p.get("discord_prompt_channel_id", "")),
                             "text": (f"Your Approve tap {int((now - ts) // 60)} minutes ago did not go "
                                      f"through, so nothing was sent: {describe(p)}. Tap Approve on "
                                      "the card again.")})
    # Phone Send handoffs (passkey taps): a record the daemon never claimed.
    app_state = Path(os.path.expanduser("~/.local/state/feed-bridge"))
    for sub in ("app-approvals", "app-cancels"):
        for rf in (app_state / sub).glob("*.json") if (app_state / sub).is_dir() else []:
            try:
                waited = now - rf.stat().st_mtime
            except FileNotFoundError:
                continue
            if waited > 180:
                problems.append({"key": f"phone:{sub}:{rf.stem}", "channel": "",
                                 "text": (f"A phone {'Send' if sub == 'app-approvals' else 'Cancel'} tap "
                                          f"has waited {int(waited // 60)} minutes and the send daemon "
                                          "never picked it up. Nothing sent. Use the Approve card in Discord.")})
    # A result note for a phone tap that the daemon could not post anywhere yet.
    notes_dir = app_state / "phone-notes"
    for nf in notes_dir.glob("*.json") if notes_dir.is_dir() else []:
        try:
            waited = now - nf.stat().st_mtime
        except FileNotFoundError:
            continue
        if waited > 180:
            note = load(nf)
            problems.append({"key": f"phone-note:{nf.stem}", "channel": str(note.get("channel_id", "")),
                             "text": (f"A phone {note.get('kind', 'tap')} result could not be reported for "
                                      f"{int(waited // 60)} minutes: {str(note.get('text', ''))[:300]}")})
    # A phone Send that stopped inside the Feed bridge (failed, or held after a
    # restart or a late pickup). The app card shows it; this makes sure Owner
    # hears about it even with the app closed. Recent ones only.
    for sub, label in (("failed", "did not go out"), ("held", "is on hold and needs Send now or Cancel in the app")):
        qdir = app_state / "sendqueue" / sub
        for qf in qdir.glob("s-*.json") if qdir.is_dir() else []:
            try:
                age = now - qf.stat().st_mtime
            except FileNotFoundError:
                continue
            if 120 < age < REPING_SEC:
                rec = load(qf)
                why = str(rec.get("error") or rec.get("held_reason") or "")[:200]
                problems.append({"key": f"phone-queue:{sub}:{qf.stem}", "channel": "",
                                 "text": (f"A phone Send tap for draft {str(rec.get('draft_id', ''))[:12]} {label}"
                                          + (f" ({why})" if why else "") + ". Nothing was sent by the phone path.")})
    # A queue file that was unreadable and set aside: its send never fired.
    bad_dir = app_state / "sendqueue" / "failed"
    for bf in bad_dir.glob("*.bad") if bad_dir.is_dir() else []:
        try:
            age = now - bf.stat().st_mtime
        except FileNotFoundError:
            continue
        if age < REPING_SEC:
            problems.append({"key": f"phone-queue:bad:{bf.name[:40]}", "channel": "",
                             "text": ("A phone Send's queue file on the host was unreadable and was set aside. "
                                      "That send did not go out. If you tapped Send in the last few minutes, "
                                      "check the card and tap again.")})
    # A phone Send the bridge handed over that the daemon has no trace of: the
    # hand-off record vanished before the daemon picked it up.
    sent_dir = app_state / "sendqueue" / "sent"
    done_dir = app_state / "app-approvals" / "processed"
    for sf in sent_dir.glob("s-*.json") if sent_dir.is_dir() else []:
        try:
            handed = sf.stat().st_mtime
        except FileNotFoundError:
            continue
        if not 180 < now - handed < REPING_SEC:
            continue
        draft = str(load(sf).get("draft_id", ""))
        if not re.fullmatch(r"[0-9a-f]{12}", draft):
            continue
        if (app_state / "app-approvals" / f"{draft}.json").exists():
            continue  # still waiting: reported by the check above
        seen = False
        for pf in done_dir.glob(f"{draft}.*") if done_dir.is_dir() else []:
            try:
                seen = seen or pf.stat().st_mtime >= handed - 5
            except FileNotFoundError:
                continue
        if not seen:
            problems.append({"key": f"phone-lost:{sf.stem}", "channel": "",
                             "text": (f"A phone Send for draft {draft} was handed to the send daemon "
                                      f"{int((now - handed) // 60)} minutes ago, but the daemon has no record "
                                      "of it. Treat it as not sent and check the card in Discord.")})
    return problems


def post(channel: str, text: str, dry_run: bool) -> bool:
    if dry_run:
        print(f"[dry-run] -> {channel}: {text}")
        return True
    try:
        r = subprocess.run([sys.executable, str(SEND_MESSAGE), "--channel-id", channel,
                            "--message", text], capture_output=True, text=True, timeout=60)
        return r.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="print reports, post nothing")
    ap.add_argument("--json", action="store_true", help="print problems as JSON and exit")
    args = ap.parse_args()
    if not FAILED.is_dir() or not PENDING.is_dir():
        print("state directories unreadable", file=sys.stderr)
        return 2
    now = time.time()
    problems = find_problems(now)
    gateway = heal_gateway(now, args.dry_run or args.json)
    if gateway:
        problems.append(gateway)
    if args.json:
        print(json.dumps(problems, indent=2))
        return 0
    state = load(STATE) or {}
    last = state.get("last_reported", {})
    # Avoid duplicate notifications that make distinct failures hard to identify.
    # Each failure posts to its thread ONCE. Re-pings every 6 hours go
    # to #errors only, so a blocked send never floods their thread. Nothing is hidden:
    # the first thread post still pings them, and #errors keeps reporting until it clears.
    thread_told = state.get("thread_reported", {})
    live_keys = {p["key"] for p in problems}
    post_failures = 0
    for p in problems:
        if now - float(last.get(p["key"], 0)) < REPING_SEC:
            continue
        ok_thread = True
        if p["channel"] and p["key"] not in thread_told:
            ok_thread = post(p["channel"], f"<@{APPROVER_USER_ID}> {p['text']}", args.dry_run)
        ok_err = post(ERRORS_CHANNEL_ID,
                      f"<@{APPROVER_USER_ID}> :rotating_light: Unsent-approvals watchdog: {p['text']}"
                      + ("" if ok_thread else " (thread report FAILED)"), args.dry_run)
        # Stamp only what really posted and retry anything else next run.
        if ok_thread and ok_err:
            last[p["key"]] = now
            if p["channel"]:
                thread_told[p["key"]] = thread_told.get(p["key"], now)
        else:
            post_failures += 1
    state["last_reported"] = {k: v for k, v in last.items() if k in live_keys}
    state["thread_reported"] = {k: v for k, v in thread_told.items() if k in live_keys}
    state["last_run"] = datetime.now(timezone.utc).isoformat()
    state["open_problems"] = len(problems)
    if not args.dry_run:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(state, indent=2))
    print(json.dumps({"open_problems": len(problems), "keys": sorted(live_keys),
                      "post_failures": post_failures}))
    # Non-zero so run-cron.sh raises its own #errors alert when reports failed.
    return 1 if post_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
