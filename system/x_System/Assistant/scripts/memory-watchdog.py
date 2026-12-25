#!/usr/bin/env python3
"""Memory watchdog for the local computer.

Every run (launchd StartInterval), scans user processes for runaway memory
and acts before the machine freezes:

  - RSS >= WARN_GB:  log full command line to memory-watchdog.jsonl and post
    a one-time warning to Discord #errors (deduped per pid).
  - RSS >= KILL_GB:  SIGTERM, then SIGKILL after 10s if still alive. Post to
    #errors with the full command line so the offender is identifiable.
  - Swap pressure:   if swap used >= SWAP_WARN_GB, log + warn with the top 3
    memory consumers.

Motivation: two Python processes once reached a very large memory footprint each
and froze the whole machine; they had to be killed by hand and left no
forensic trail. This watchdog is both the guard rail and the flight recorder.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

VAULT = Path("__HARNESS_HOME__")
LOG_DIR = VAULT / "x_System/Assistant/logs"
JSONL = LOG_DIR / "memory-watchdog.jsonl"
STATE = Path.home() / ".local/state/harness/memory-watchdog-warned.json"
SEND_MSG = VAULT / "x_System/Scripts/notify.py"

WARN_GB = 16
KILL_GB = 48
SWAP_WARN_GB = 7

# Never kill these even if huge (system/UI critical). Matched as substrings
# of the command line.
PROTECT = (
    "WindowServer", "kernel_task", "/sbin/launchd", "loginwindow",
    "memory-watchdog.py",
)

# Expected large residents get their own, higher ceiling instead of KILL_GB
# (substring of the command line -> kill ceiling in GB). They are neither
# warned nor killed below that ceiling. If you run gpt-oss-120b,
# allow for its memory use at full context, which can exceed
# the generic 48 GB ceiling.
# The ceiling still catches a genuine runaway or a second copy growing.
EXPECTED_LARGE = {
    "llama-server --model __HOME__/.lmstudio/models/lmstudio-community/gpt-oss-120b-GGUF/": 80,
    # If you run Qwen3.6-35B-A3B at 8-bit, allow for both the model
    # weights and the context cache. Keep gpt-oss as the
    # fallback entry above.
    "llama-server --model __HOME__/.lmstudio/models/lmstudio-community/Qwen3.6-35B-A3B-GGUF/": 56,
}


def kill_ceiling(cmd: str) -> float:
    for needle, ceiling in EXPECTED_LARGE.items():
        if needle in cmd:
            return ceiling
    return KILL_GB


_SECRET_ARG = re.compile(r"(--api-key|--token|--password)(\s+|=)\S+")


def redact(cmd: str) -> str:
    """Hide credential-like arguments before a command line is logged or posted."""
    return _SECRET_ARG.sub(r"\1\2[redacted]", cmd)


def ts() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")


def log(msg: str) -> None:
    print(f"[{ts()}] {msg}", flush=True)


def append_jsonl(rec: dict) -> None:
    rec["ts"] = ts()
    with JSONL.open("a") as f:
        f.write(json.dumps(rec) + "\n")


def post_errors(text: str) -> None:
    try:
        subprocess.run(
            [sys.executable, str(SEND_MSG), "--channel-id", "errors",
             "--message", text],
            timeout=60, capture_output=True,
        )
    except Exception as exc:  # noqa: BLE001 - alerting must not kill the watchdog
        log(f"discord post failed: {exc}")


def load_warned() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:  # noqa: BLE001
        return {}


def save_warned(warned: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(warned))


def list_procs() -> list[dict]:
    out = subprocess.run(
        ["ps", "-axo", "pid=,rss=,etime=,user=,command="],
        capture_output=True, text=True, timeout=30,
    ).stdout
    procs = []
    me = os.environ.get("USER", "owner")
    for line in out.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 5:
            continue
        pid, rss_kb, etime, user, cmd = parts
        if user != me:
            continue
        try:
            procs.append({
                "pid": int(pid),
                "rss_gb": round(int(rss_kb) / (1024 * 1024), 2),
                "etime": etime,
                "command": redact(cmd)[:500],
            })
        except ValueError:
            continue
    return procs


def swap_used_gb() -> float:
    out = subprocess.run(["/usr/sbin/sysctl", "-n", "vm.swapusage"],
                         capture_output=True, text=True, timeout=10).stdout
    m = re.search(r"used = ([\d.]+)M", out)
    return round(float(m.group(1)) / 1024, 2) if m else 0.0


def app_name(cmd: str) -> str:
    """Group helpers under their app: '/Applications/Google Chrome.app/...' -> 'Google Chrome'."""
    m = re.search(r"/([^/]+)\.app/", cmd)
    if m:
        return m.group(1)
    first = cmd.split(" ", 1)[0]
    return first.rsplit("/", 1)[-1] or first


def top_apps(procs: list[dict], n: int = 3) -> list:
    """Sum RSS per app so many mid-sized helpers (e.g. 130 browser tabs) are visible."""
    totals: dict = {}
    for p in procs:
        name = app_name(p["command"])
        gb, count = totals.get(name, (0.0, 0))
        totals[name] = (gb + p["rss_gb"], count + 1)
    ranked = sorted(totals.items(), key=lambda kv: kv[1][0], reverse=True)[:n]
    return [(name, round(gb, 1), count) for name, (gb, count) in ranked]


def kill_proc(p: dict) -> None:
    try:
        os.kill(p["pid"], signal.SIGTERM)
        time.sleep(10)
        os.kill(p["pid"], signal.SIGKILL)  # raises if already gone
    except ProcessLookupError:
        pass
    except Exception as exc:  # noqa: BLE001
        log(f"kill pid {p['pid']} failed: {exc}")


def main() -> int:
    warned = load_warned()
    procs = list_procs()
    changed = False

    for p in procs:
        if p["rss_gb"] < WARN_GB:
            continue
        protected = any(s in p["command"] for s in PROTECT)
        ceiling = kill_ceiling(p["command"])
        if ceiling > KILL_GB and p["rss_gb"] < ceiling:
            continue  # expected large resident, inside its own ceiling
        key = str(p["pid"])
        if p["rss_gb"] >= ceiling and not protected:
            log(f"KILL pid={p['pid']} rss={p['rss_gb']}GB cmd={p['command']}")
            append_jsonl({"action": "kill", **p})
            post_errors(
                f":rotating_light: memory-watchdog KILLED runaway process on {os.uname().nodename}\n"
                f"pid {p['pid']}, RSS {p['rss_gb']}GB, up {p['etime']}\n"
                f"`{p['command'][:300]}`"
            )
            kill_proc(p)
            warned.pop(key, None)
            changed = True
        elif key not in warned:
            log(f"WARN pid={p['pid']} rss={p['rss_gb']}GB cmd={p['command']}")
            append_jsonl({"action": "warn", **p})
            post_errors(
                f":warning: memory-watchdog: process over {WARN_GB}GB on {os.uname().nodename} "
                f"(kill threshold {KILL_GB}GB)\n"
                f"pid {p['pid']}, RSS {p['rss_gb']}GB, up {p['etime']}\n"
                f"`{p['command'][:300]}`"
            )
            warned[key] = ts()
            changed = True

    # Drop warned entries for pids that no longer exist
    alive = {str(p["pid"]) for p in procs}
    # Only pid keys can go stale. Non-pid keys such as "swap" carry their own
    # clear condition below. Dropping them here causes repeated
    # swap warnings.
    stale = [k for k in warned if k.isdigit() and k not in alive]
    for k in stale:
        warned.pop(k)
        changed = True

    swap = swap_used_gb()
    if swap >= SWAP_WARN_GB and "swap" not in warned:
        top = sorted(procs, key=lambda p: p["rss_gb"], reverse=True)[:3]
        lines = "\n".join(
            f"pid {p['pid']} {p['rss_gb']}GB `{p['command'][:120]}`" for p in top
        )
        apps = top_apps(procs)
        app_lines = "\n".join(
            f"{name}: {gb}GB across {n} processes" for name, gb, n in apps
        )
        append_jsonl({"action": "swap-warn", "swap_gb": swap, "top": top,
                      "top_apps": apps})
        post_errors(
            f":warning: memory-watchdog: swap used {swap}GB on {os.uname().nodename}.\n"
            f"Top apps (summed across processes):\n{app_lines}\n"
            f"Top single processes:\n{lines}"
        )
        warned["swap"] = ts()
        changed = True
    elif swap < SWAP_WARN_GB and "swap" in warned:
        warned.pop("swap")
        changed = True

    if changed:
        save_warned(warned)
    log(f"scan complete: {len(procs)} procs, swap {swap}GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
