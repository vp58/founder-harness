#!/usr/bin/env python3
"""Pick which of your computers should run a browser task.

With one computer the answer is always this one. With more, give the label "browser" to each computer that
runs an agent browser (agent_browser_server.sh) and an SSH address to reach it. A task then goes to the first
of them that works, so your own screen stays free, and comes back here when none does. When a computer you
set up is blocked, the reason goes to your alert channel, at most once every 6 hours for each reason.

  browser_route.py pick --task "<what>" [--url U] [--needs-signin <account>] [--smoke]
      Prints JSON: {"computer": name, "local": true|false, "mcp_url": ..., "reason": ...}
      local false: use the Playwright MCP server at mcp_url; the tunnel is already open.
      local true:  use the browser ladder on this computer (rungs 3 and 4 in SKILL.md).
  browser_route.py blocked --computer NAME --task "<what>" --reason "<exact blocker>" [--url U] [--unblock "<step>"]
      For a task that started on another computer and hit a wall. Reports it and hands the task back here.
  browser_route.py connect NAME | disconnect NAME
      Open or close the tunnel to one computer by hand.

A task that needs an account goes only to a computer with the label "signed-in:<account>".
Connections start here, go only to an address you gave, never prompt and never accept an unknown host key.
Meta and LinkedIn are never opened in a browser on any computer.
"""
import argparse, hashlib, json, os, shlex, subprocess, sys, time, urllib.parse, urllib.request
from pathlib import Path

VAULT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(VAULT / "x_System/Scripts"))
import network  # noqa: E402

STATE = VAULT / "x_System/Assistant/logs/browser-route-state.json"
PORT = int(os.environ.get("AGENT_BROWSER_PORT", "8940"))      # the server's port on each computer
FIRST_LOCAL_PORT = PORT + 100                                   # here: one port for each computer, never the server's own
DEDUPE_SEC = 6 * 3600
BANNED = ("facebook.com", "instagram.com", "fb.com", "messenger.com", "threads.net", "linkedin.com")
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ForwardAgent=no", "-o", "ConnectTimeout=10"]
SERVER = "x_System/Skills/utilities/browser-access/scripts/agent_browser_server.sh"


def browsers():
    """{name: (address, local port)} for the other computers that run an agent browser."""
    out = {}
    for i, name in enumerate(sorted(network.with_label("browser"))):
        addr = "" if network.is_this(name) else network.address(name)
        if addr and not addr.startswith("-"):
            out[name] = (addr, FIRST_LOCAL_PORT + i)
    return out


def sock(name):
    d = Path.home() / ".ssh"
    d.mkdir(mode=0o700, exist_ok=True)
    return str(d / ("browser-%s.sock" % hashlib.sha1(name.encode()).hexdigest()[:10]))


def server_cmd():
    """The system lives in HARNESS_HOME on the other computer, else in the same place under its home folder."""
    try:
        default = "$HOME/" + str(VAULT.relative_to(Path.home()))
    except ValueError:
        default = str(VAULT)
    return 'AGENT_BROWSER_PORT=%d bash "${HARNESS_HOME:-%s}"/%s ensure' % (PORT, default, shlex.quote(SERVER))


def connect(name, addr, port):
    """Open the tunnel, or reuse it, and make sure the browser server runs. Returns "" or what went wrong."""
    s = sock(name)
    try:
        if subprocess.run(["ssh", "-S", s, "-O", "check", addr], capture_output=True, timeout=20).returncode:
            Path(s).unlink(missing_ok=True)
            r = subprocess.run(SSH + ["-o", "ExitOnForwardFailure=yes", "-fN", "-M", "-S", s, "-L", f"127.0.0.1:{port}:localhost:{PORT}", addr],
                               stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=40)
            if r.returncode:
                return f"could not connect: {r.stderr.strip()[-250:]}"
        r = subprocess.run(SSH + [addr, server_cmd()], capture_output=True, text=True, timeout=90)
        return "" if r.returncode == 0 else f"its browser did not start: {(r.stdout + r.stderr).strip()[-250:]}"
    except subprocess.TimeoutExpired:
        return "no answer in time"


def disconnect(name, addr):
    subprocess.run(["ssh", "-S", sock(name), "-O", "exit", addr], capture_output=True, timeout=20)


def _rpc(url, method, params, sid=None, rid=1):
    body = json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}).encode()
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if sid:
        h["mcp-session-id"] = sid
    with urllib.request.urlopen(urllib.request.Request(url, data=body, headers=h), timeout=60) as r:
        return r.headers.get("mcp-session-id"), r.read().decode()


def ready(name, addr, port, smoke):
    """"" when the browser on that computer answers, else the exact reason."""
    why = connect(name, addr, port)
    if why:
        return why
    url = f"http://127.0.0.1:{port}/mcp"
    try:
        sid, _ = _rpc(url, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "browser_route", "version": "2"}})
        if smoke:
            _, out = _rpc(url, "tools/call", {"name": "browser_navigate", "arguments": {"url": "https://example.com"}}, sid, 2)
            if "Example Domain" not in out:
                return f"test page did not load: {out[:250]}"
            _rpc(url, "tools/call", {"name": "browser_close", "arguments": {}}, sid, 3)
    except Exception as e:  # noqa: BLE001
        return f"its browser is not answering: {e}"
    return ""


def report(name, task, reason, url=None, unblock=None):
    key = hashlib.sha1(f"{name}:{reason.split(':')[0]}".encode()).hexdigest()[:12]
    try:
        st = json.loads(STATE.read_text())
    except (OSError, ValueError):
        st = {}
    if time.time() - st.get(key, 0) < DEDUPE_SEC:
        return "already reported"
    msg = (f"The browser on {name} was blocked, so the task moved to {network.this()}.\n\n**Task:** {task}\n" + (f"**Site:** {url}\n" if url else "")
           + f"**Reason:** {reason}\n**To fix it:** {unblock or f'fix this on {name} so the next task can stay there.'}")
    r = subprocess.run([sys.executable, str(VAULT / "x_System/Scripts/notify.py"), "--channel-id", "errors", "--message", msg],
                       capture_output=True, text=True, timeout=120)
    if r.returncode:
        return "report not sent: " + r.stderr.strip()[-200:]
    st[key] = time.time()
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st))
    return "sent"


def here(reason, reports=None):
    return {"computer": network.this(), "local": True, "mcp_url": None, "reason": reason, "reports": reports or {},
            "next": "Use the browser ladder in browser-access/SKILL.md on this computer, rungs 3 and 4."}


def banned(url):
    host = (urllib.parse.urlsplit(url if "://" in url else "https://" + url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in BANNED)


def pick(a):
    all_browsers = browsers()
    if not all_browsers:
        return here("no other computer runs an agent browser")
    use = all_browsers
    if a.needs_signin:
        allowed = set(network.with_label("signed-in:" + a.needs_signin))
        use = {n: v for n, v in all_browsers.items() if n in allowed}
        if not use:
            return here(f"no other computer is signed in to {a.needs_signin}")
    reports = {}
    for name, (addr, port) in use.items():
        why = ready(name, addr, port, a.smoke)
        if not why:
            return {"computer": name, "local": False, "mcp_url": f"http://127.0.0.1:{port}/mcp", "reason": "ready", "reports": reports}
        reports[name] = f"{why} ({report(name, a.task, why, a.url, f'Check that {name} is on, that `ssh {addr}` works without a password prompt, and that its agent browser runs.')})"
    return here("no other browser was ready", reports)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pick")
    p.add_argument("--task", required=True); p.add_argument("--url"); p.add_argument("--needs-signin"); p.add_argument("--smoke", action="store_true")
    b = sub.add_parser("blocked")
    b.add_argument("--computer", required=True); b.add_argument("--task", required=True); b.add_argument("--reason", required=True)
    b.add_argument("--url"); b.add_argument("--unblock")
    for c in ("connect", "disconnect"):
        sub.add_parser(c).add_argument("computer")
    a = ap.parse_args()

    if getattr(a, "url", None) and banned(a.url):
        print(json.dumps({"computer": None, "reason": "Meta and LinkedIn are never opened in an agent browser."}))
        return 2
    if a.cmd == "blocked":
        print(json.dumps(here(a.reason, {a.computer: report(a.computer, a.task, a.reason, a.url, a.unblock)})))
        return 0
    if a.cmd in ("connect", "disconnect"):
        if a.computer not in browsers():
            print(f"{a.computer} has no \"browser\" label or no address in your network list", file=sys.stderr)
            return 1
        addr, port = browsers()[a.computer]
        if a.cmd == "disconnect":
            disconnect(a.computer, addr)
            print("closed")
            return 0
        why = connect(a.computer, addr, port)
        print(why or f"http://127.0.0.1:{port}/mcp")
        return 1 if why else 0
    print(json.dumps(pick(a)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
