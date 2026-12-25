#!/usr/bin/env python3
"""Probe which browser and computer-use paths are available on this computer.

Read-only. Never opens, closes or reloads a tab, never signs in, never reads
cookies, never touches Keychain. It only lists processes, hits the local CDP
/json/version and /json/list endpoints (metadata, no page content), and checks
which CLIs exist. Output: JSON with the ladder rungs in order and whether each
one looks usable right now.

Usage:
  python3 probe_browser_paths.py              # this computer
  python3 probe_browser_paths.py --computers  # also ask each other computer labelled "browser" whether it answers
"""
import json
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "x_System/Scripts"))
import network  # noqa: E402


def run(cmd, timeout=5):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception:
        return ""


def get_json(url, timeout=2):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except Exception:
        return None


def label_profile(user_data_dir):
    d = user_data_dir or ""
    if "ms-playwright-mcp" in d:
        return "agent-chrome (Playwright MCP profile, signed-in agent browser)"
    if "gamma-public-profile" in d:
        return "gamma persistent profile (do not close its Gamma tab)"
    if "bu-chrome-profile" in d:
        return "browser-use throwaway headless profile (not signed in)"
    return "other Chrome profile"


def cdp_browsers():
    out = []
    for line in run(["ps", "-axo", "pid,args"]).splitlines():
        if "remote-debugging-port=" not in line or "--type=" in line:
            continue
        port = re.search(r"--remote-debugging-port=(\d+)", line)
        udd = re.search(r"--user-data-dir=(.+?)(?: --|$)", line)
        if not port:
            continue
        p = int(port.group(1))
        ver = get_json(f"http://127.0.0.1:{p}/json/version")
        tabs = get_json(f"http://127.0.0.1:{p}/json/list") or []
        page_hosts = sorted({
            re.sub(r"^https?://([^/]+).*", r"\1", t.get("url", ""))
            for t in tabs if t.get("type") == "page"
        })
        out.append({
            "port": p,
            "pid": int(line.split()[0]),
            "profile": label_profile(udd.group(1) if udd else ""),
            "reachable": ver is not None,
            "browser": (ver or {}).get("Browser"),
            "open_page_hosts": page_hosts,
        })
    return out


def main():
    browsers = cdp_browsers()
    agent = [b for b in browsers if b["reachable"] and b["profile"].startswith("agent-chrome")]
    others = {n: network.address(n) for n in network.with_label("browser") if not network.is_this(n)}
    others = {n: a for n, a in others.items() if a and not a.startswith("-")}
    rungs = [
        {"rung": 1, "path": "API / MCP / CLI / vault script", "usable": "check the integration skill; a 401 is a reason to go down the ladder, not to stop"},
        {"rung": 2, "path": "curl / WebFetch (public pages)", "usable": bool(shutil.which("curl"))},
        {"rung": 3, "path": "Playwright MCP plugin", "usable": "try it; 'browser already in use' means use rung 4 against the same browser"},
        {"rung": 4, "path": "attach to signed-in agent Chrome over CDP (one tab per task, reused every step, closed only at task end)",
         "usable": bool(agent), "cdp_url": f"http://127.0.0.1:{agent[0]['port']}" if agent else None},
        {"rung": 5, "path": "browser-use CLI (headless throwaway profile, public pages only)",
         "usable": bool(shutil.which("browser-use"))},
        {"rung": 6, "path": "agent browser on another of your computers (browser_route.py)", "usable": "run with --computers to check" if others else False},
        {"rung": 7, "path": "Codex computer control", "usable": bool(shutil.which("codex"))},
        {"rung": 8, "path": "Claude computer use", "usable": "available only in sessions with the computer-use tool"},
    ]
    if "--computers" in sys.argv and others:
        rungs[5]["usable"] = {n: "ok" in run(["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ForwardAgent=no",
                                              "-o", "ConnectTimeout=5", a, "echo ok"], timeout=10) for n, a in others.items()}
    print(json.dumps({"cdp_browsers": browsers, "ladder": rungs}, indent=2))


if __name__ == "__main__":
    main()
