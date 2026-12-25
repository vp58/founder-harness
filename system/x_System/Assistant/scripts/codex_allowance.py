#!/usr/bin/env python3
"""codex_allowance.py: never let an automation run Codex on paid credits.

Rule (subscription-only policy):
Automations must run on included subscription plans only and never spend
paid credits without explicit owner approval, nor automatically fall back
to a consumption-billed API for any scheduled automation across the vault
and its processes.

Incident: a host can use 100% of its weekly Codex subscription allowance,
and Codex then silently drew down the account's paid credit balance
with no limit error, so every rate-limit check in the
vault stayed green and Auto Marketing kept running on credits.

How it works: every Codex turn writes a `token_count` event into its session log
under ~/.codex/sessions. That event carries `rate_limits.primary/secondary`
(used_percent, resets_at) and `rate_limits.credits` (has_credits, balance). When
any subscription window is at 100% and its reset is still in the future, the
next Codex call can only be paid from credits, so Codex is NOT eligible.

Callers (the same on every computer):
  - agent_quota.py eligible codex   (run-cron.sh, invoke-agent.sh)
  - agent_quota.py probe codex      (never probes into credits)
  - router/route.py codex lane
  - aio-outreach/scripts/am_engine.py (Auto Marketing workers)

CLI:
  codex_allowance.py status          -> JSON snapshot, exit 0
  codex_allowance.py check [--job X] -> exit 0 if Codex runs on subscription,
                                        exit 3 if it would spend credits
                                        (posts one #errors alert per reset window)
Overrides: none by environment variable. Only Owner can approve credit use, and
that approval has to be recorded as a vault rule change, not a flag.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse
import datetime as dt
import glob
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
SESSIONS = HOME / ".codex" / "sessions"
STATE_DIR = HOME / ".local" / "state" / "harness"
ALERT_STATE = STATE_DIR / "codex-credit-guard.json"
VAULT = Path(__file__).resolve().parents[3]
SEND_MSG = VAULT / "x_System/Scripts/notify.py"
ERRORS_CHANNEL = "100000000007366903"
BLOCKED_EXIT = 3
# Only trust a snapshot this fresh for the "allowance is fine" answer. An
# exhausted snapshot stays authoritative until its own reset time passes.
MAX_FILES = 40


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _latest_snapshot():
    """Newest rate_limits snapshot across recent Codex session logs."""
    if not SESSIONS.is_dir():
        return None
    files = sorted(glob.glob(str(SESSIONS / "**" / "*.jsonl"), recursive=True),
                   key=lambda p: os.path.getmtime(p), reverse=True)[:MAX_FILES]
    best = None
    for f in files:
        try:
            with open(f, "rb") as fh:
                fh.seek(0, 2)
                size = fh.tell()
                fh.seek(max(0, size - 2_000_000))
                tail = fh.read().decode("utf-8", "ignore").splitlines()
        except OSError:
            continue
        for line in reversed(tail):
            if '"rate_limits"' not in line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            rl = (ev.get("payload") or {}).get("rate_limits")
            if not rl:
                continue
            ts = ev.get("timestamp")
            try:
                when = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
            except Exception:
                when = dt.datetime.fromtimestamp(os.path.getmtime(f), dt.timezone.utc)
            if best is None or when > best[0]:
                best = (when, rl, f)
            break
    return best


def _live_rate_limits(timeout=25, *, profile=None, expected_email=None):
    """Read the live account allowance through `codex app-server` (account/rateLimits/read).
    This is a read: it starts no model turn and spends nothing. Returns (when, rl) in the
    session-log shape, or None when the CLI is missing or does not answer."""
    import shutil
    import time
    exe = shutil.which("codex") or next((c for c in ("/opt/homebrew/bin/codex", "/usr/local/bin/codex")
                                           if os.path.exists(c)), None)
    if not exe:
        return None
    env = {k: v for k, v in os.environ.items() if k not in ("OPENAI_API_KEY", "CODEX_API_KEY")}
    if profile:
        env["CODEX_HOME"] = str(profile)
    env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:" + env.get("PATH", "")
    try:
        p = subprocess.Popen([exe, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, text=True, env=env)
    except OSError:
        return None
    import threading
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    try:
        limits_request = {"jsonrpc": "2.0", "id": 2, "method": "account/rateLimits/read"}
        identity_request = {"jsonrpc": "2.0", "id": 3, "method": "account/read", "params": {"refreshToken": False}}
        matched = not expected_email
        for m in ({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"clientInfo": {"name": "codex-credit-guard", "version": "1"}}},
                  {"jsonrpc": "2.0", "method": "initialized"},
                  identity_request if expected_email else limits_request):
            p.stdin.write(json.dumps(m) + "\n")
        p.stdin.flush()
        start = time.time()
        while time.time() - start < timeout:
            line = p.stdout.readline()
            if not line:
                return None
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == 3 and expected_email:
                a = (msg.get("result") or {}).get("account") or {}
                if a.get("type") != "chatgpt" or a.get("email", "").lower() != expected_email.lower():
                    return None
                matched = True
                p.stdin.write(json.dumps(limits_request) + "\n")
                p.stdin.flush()
                continue
            if msg.get("id") != 2 or not matched:
                continue
            r = (msg.get("result") or {}).get("rateLimits")
            if not r:
                return None
            def win(w):
                return w and {"used_percent": w.get("usedPercent"), "window_minutes": w.get("windowDurationMins"),
                              "resets_at": w.get("resetsAt")}
            c = r.get("credits") or {}
            rl = {"primary": win(r.get("primary")), "secondary": win(r.get("secondary")),
                  "credits": {"has_credits": c.get("hasCredits"), "balance": c.get("balance")},
                  "spend_control_reached": r.get("spendControlReached"), "plan_type": r.get("planType"),
                  "rate_limit_reached_type": r.get("rateLimitReachedType"),
                  "ordinary_usage_allowed": (msg.get("result") or {}).get("ordinaryUsageAllowed")}
            return _now(), rl
        return None
    except Exception:
        return None
    finally:
        timer.cancel()
        try:
            p.kill()
            p.wait(timeout=2)
            p.stdin.close()
            p.stdout.close()
        except Exception:
            pass


def profile_status(profile, email):
    """Strict live-only admission. Never substitute the default account's session logs."""
    if not Path(profile).is_dir():
        return {"signed_in": False, "eligible": False}
    live = _live_rate_limits(timeout=15, profile=profile, expected_email=email)
    if not live:
        return {"signed_in": None, "eligible": False}
    _, rl = live
    windows = [rl[k] for k in ("primary", "secondary") if rl.get(k)]
    used = [w.get("used_percent") for w in windows]
    credits = rl.get("credits") or {}
    ok = (not (credits.get("has_credits") and credits.get("balance") is None)
          and bool(rl.get("primary")) and all(type(v) in (int, float) and 0 <= v < 100 for v in used)
          and rl.get("ordinary_usage_allowed") is True and rl.get("spend_control_reached") is False
          and not rl.get("rate_limit_reached_type"))
    return {"signed_in": True, "eligible": ok, "plan": rl.get("plan_type"), "windows": windows, "balance": (rl.get("credits") or {}).get("balance")}


def worker_allowed(report=False):
    """A worker must have a live match for the full subscription on this host."""
    try:
        import importlib.util
        path = Path(__file__).resolve().parents[1] / "router/route.py"
        spec = importlib.util.spec_from_file_location("worker_registry", path)
        router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(router)
        # Only the vault registry can authorize full worker execution.
        router.REGISTRY = str(path.with_name("accounts.yaml"))
        reg = router.load_registry()
        actual = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
        matches = [(key, reg["accounts"][key]) for key in reg["lanes"]["cron"]
                   if reg["accounts"][key]["launcher"] == "codex"
                   and Path(router.config_dir(reg["accounts"][key])).resolve() == actual]
        scope = os.environ.get("JOB_SCOPE", "personal")
        if scope not in ("personal", "company"):
            return False
        # A shared folder is not an identity. Filter scope before checking the
        # signed-in subscription; never infer a login from host or priority.
        matches = [(k, a) for k, a in matches
                   if a.get("scope") in ("both", scope) and not a.get("public_only")
                   and not router.cooling(k)]
        if len(matches) > 1:
            matches = [(k, a) for k, a in matches if router.codex_status(a).get("eligible") is True]
        if len(matches) != 1:
            return False
        key, account = matches[0]
        if router.disabled(reg):
            return False
        if router.reserve_rank(account):
            needs = [n for n in (os.environ.get("AGENT_NEEDS","")+","+os.environ.get("ROUTER_NEEDS","")).split(",") if n]
            if os.environ.get("AGENT_MCP_CONFIG"):
                needs.append("mcp_local")
            if router.chain("cron", scope, needs, reg, log_it=False, background=True)["chosen"] != key:
                return False
        ok = router.codex_status(account).get("eligible") is True
        if ok and report:
            print(key)
        return ok
    except Exception:
        return False


def snapshot(live=True):
    found = None
    if live and os.environ.get("CODEX_GUARD_NO_LIVE") != "1":
        lv = _live_rate_limits()
        if lv:
            found = (lv[0], lv[1], "live account/rateLimits/read")
    found = found or _latest_snapshot()
    now = _now()
    out = {"host": socket.gethostname(), "checked_at": now.isoformat(), "found": bool(found)}
    if not found:
        out.update(blocked=True, reason="no verified live allowance")
        return out
    when, rl, src = found
    credits = rl.get("credits") or {}
    windows = []
    blocked_until = None
    for key in ("primary", "secondary"):
        w = rl.get(key)
        if not w:
            continue
        pct = float(w.get("used_percent") or 0)
        reset = w.get("resets_at")
        reset_dt = dt.datetime.fromtimestamp(reset, dt.timezone.utc) if reset else None
        windows.append({"window": key, "used_percent": pct, "window_minutes": w.get("window_minutes"),
                        "resets_at": reset_dt.isoformat() if reset_dt else None})
        if pct >= 100 and (reset_dt is None or reset_dt > now):
            if blocked_until is None or (reset_dt and reset_dt > blocked_until):
                blocked_until = reset_dt
    reached = rl.get("rate_limit_reached_type")
    blocked = ((credits.get("has_credits") and credits.get("balance") is None) or src != "live account/rateLimits/read" or not rl.get("primary")
               or rl.get("plan_type") not in ("pro","plus","business","team","enterprise")
               or bool(reached) or rl.get("spend_control_reached") is not False
               or rl.get("ordinary_usage_allowed") is not True
               or any(type(w.get("used_percent")) not in (float,int)
                      or not 0 <= w["used_percent"] < 98 for w in (rl.get("primary"),rl.get("secondary")) if w))
    if blocked and blocked_until is None:
        resets = [w.get("resets_at") for w in windows if w.get("resets_at")]
        blocked_until = dt.datetime.fromisoformat(max(resets)) if resets else None
    out.update(
        snapshot_at=when.isoformat(), source=src, plan=rl.get("plan_type"), windows=windows,
        credits_balance=credits.get("balance"), has_credits=credits.get("has_credits"),
        rate_limit_reached_type=reached, blocked=blocked,
        blocked_until=blocked_until.isoformat() if blocked_until else None,
        reason=("included allowance insufficient or unverified" if blocked else "on subscription"),
    )
    return out


def _et(iso):
    if not iso:
        return "unknown"
    try:
        from zoneinfo import ZoneInfo
        d = dt.datetime.fromisoformat(iso).astimezone(ZoneInfo(_owner_settings.time_zone()))
        return d.strftime("%a %b %-d at %-I:%M %p ET")
    except Exception:
        return iso


def alert_once(snap, job=None):
    """Post one #errors alert per host per reset window."""
    key = f"{snap.get('host')}|{snap.get('blocked_until')}"
    try:
        st = json.loads(ALERT_STATE.read_text())
    except Exception:
        st = {}
    if st.get("alerted_key") == key:
        return "already_alerted"
    # The live resetsAt value jitters by a second between reads (18:42:53 vs
    # 18:42:54), which changed the key and re-posted the alert every tick
    # (many duplicate #errors posts). Same host + reset within 10 min
    # counts as the same window.
    try:
        old_host, old_reset = (st.get("alerted_key") or "").split("|", 1)
        new_reset = snap.get("blocked_until")
        if old_host == snap.get("host") and old_reset and new_reset:
            gap = abs((dt.datetime.fromisoformat(new_reset)
                       - dt.datetime.fromisoformat(old_reset)).total_seconds())
            if gap < 600:
                return "already_alerted"
    except Exception:
        pass
    host = snap.get("host") or "this computer"
    msg = (
        f"Codex on {host} is out of its subscription allowance. "
        f"Automations will not run it on paid credits (policy: subscription allowance only).\n"
        f"**Blocked job:** {job or 'any Codex job'}\n"
        f"**What happens now:** jobs fall over to Claude where the job allows it, otherwise they wait.\n"
        f"**Allowance resets:** {_et(snap.get('blocked_until'))}\n"
        f"**Credit balance at last check:** {snap.get('credits_balance')}\n"
        f"**Nothing for you** unless you want to approve credit use, which needs your explicit OK."
    )
    status = "unsent"
    if SEND_MSG.exists():
        try:
            p = subprocess.run(["/usr/bin/python3", str(SEND_MSG), "--channel-id", "errors", "--message", msg],
                               capture_output=True, text=True, timeout=45)
            status = "sent" if p.returncode == 0 else f"failed rc={p.returncode}: {(p.stderr or p.stdout)[-200:]}"
        except Exception as e:
            status = f"failed {type(e).__name__}"
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if status == "sent":
        ALERT_STATE.write_text(json.dumps({"alerted_key": key, "at": _now().isoformat(), "job": job}))
    return status


def is_blocked(job=None, alert=True):
    snap = snapshot()
    if snap.get("blocked") and alert:
        snap["alert"] = alert_once(snap, job)
    return bool(snap.get("blocked")), snap


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("worker-check").add_argument("--account",action="store_true")
    c = sub.add_parser("check")
    c.add_argument("--job")
    c.add_argument("--no-alert", action="store_true")
    a = ap.parse_args()
    if a.cmd == "worker-check":
        return 0 if worker_allowed(a.account) else BLOCKED_EXIT
    if a.cmd == "status":
        print(json.dumps(snapshot(), indent=2))
        return 0
    blocked, snap = is_blocked(a.job, alert=not a.no_alert)
    print(json.dumps(snap))
    return BLOCKED_EXIT if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
