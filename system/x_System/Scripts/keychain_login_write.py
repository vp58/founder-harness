#!/usr/bin/env python3
"""Store one credential in this computer's own key store, without it ever touching a plain file, a log or a command line.

  some-command | keychain_login_write.py <name>      value on stdin
  keychain_login_write.py --prompt <name>            typed at a hidden prompt
  add --allow-agents to also list the name in secret-names.txt, so agents may read it
  add --only-here as well when the name means something on this computer alone: that list is never shared

Read it back with get-secret.sh <name>. On a Mac the key goes in the login Keychain. On Linux it goes in the desktop's key
store when secret-tool is there and answers, else in pass. With neither, nothing is stored: keys never go in a plain file.
"""
import getpass
import os
import re
import shutil
import subprocess
import sys

SERVICE = "harness-secret"  # fixed, same as get-secret.sh
ALLOWLIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "secret-names.txt")


ONLY_HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".harness", "secret-names.txt")


def allow(name: str, path: str = ALLOWLIST) -> None:
    """Put the name on a list get-secret.sh reads, once."""
    try:
        with open(path) as fh:
            names = {line.split("#")[0].strip() for line in fh}
    except FileNotFoundError:
        names = set()
    if name not in names:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a") as fh:
            fh.write(name + "\n")


def store_on_linux(name: str, value: str) -> str:
    """Where the value was stored, or an empty string. The value only ever travels on standard input."""
    if not os.environ.get("XDG_RUNTIME_DIR") and os.path.isdir(f"/run/user/{os.getuid()}"):      # a scheduled job starts without the names that lead to the store
        os.environ["XDG_RUNTIME_DIR"] = f"/run/user/{os.getuid()}"
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS") and os.path.exists(bus := os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/nonexistent"), "bus")):
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus}"
    def run(cmd, given=None):
        try:
            return subprocess.run(cmd, input=given, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            return subprocess.CompletedProcess(cmd, 1, "", "")
    if shutil.which("secret-tool"):
        where = ["service", SERVICE, "account", name]
        there = run(["secret-tool", "search", *where]).stdout      # a search never unlocks anything, and shows the secret only when the store is open
        if there and "secret = " not in there and "--prompt" not in sys.argv:
            return ""      # locked: saving would raise a dialog, and a copy in another store would be read after this old one
        if run(["secret-tool", "store", "--label", f"{SERVICE} {name}", *where], value).returncode == 0 and run(["secret-tool", "lookup", *where]).stdout.rstrip("\n") == value:
            return "the desktop key store"
    if shutil.which("pass"):
        if run(["pass", "insert", "--multiline", "--force", f"{SERVICE}/{name}"], value + "\n").returncode == 0:
            return "pass"
    return ""


def who_reads(name: str) -> str:
    """A name allowed earlier stays allowed when its value is replaced, so say so."""
    for path in (ALLOWLIST, ONLY_HERE):
        try:
            with open(path, encoding="utf-8") as f:
                if name in {line.split("#")[0].strip() for line in f}:
                    return f"AGENTS CAN READ IT: {name} was allowed before, in {path}. To stop that, take the name out of that file."
        except FileNotFoundError:
            pass
    return f"Agents cannot read it yet. To allow that, add {name} to secret-names.txt or store it again with --allow-agents."


def main() -> int:
    args = [a for a in sys.argv[1:] if a not in ("--prompt", "--allow-agents", "--only-here")]
    if len(args) != 1 or not re.fullmatch(r"[A-Za-z0-9._-]{1,200}", args[0]):
        print("usage: keychain_login_write.py [--prompt] [--allow-agents] <name>", file=sys.stderr)
        return 64
    mac = sys.platform == "darwin"
    if not mac and not (sys.platform.startswith("linux") and (shutil.which("secret-tool") or shutil.which("pass"))):
        print("This computer has no key store, so nothing was stored. On Linux install libsecret-tools (a desktop) or pass (a server). See 'A computer without a Keychain' in Atlas/Reference/Secrets Management.md.", file=sys.stderr)
        return 69
    value = (getpass.getpass(f"Value for {args[0]}: ") if "--prompt" in sys.argv else sys.stdin.read()).rstrip("\r\n")
    if not value:
        print("empty value, nothing stored", file=sys.stderr)
        return 65
    if not mac:
        where = store_on_linux(args[0], value)
        if not where:
            print("The key store refused it, so nothing was stored. secret-tool needs an unlocked desktop session; pass needs `pass init <your GPG key>` first.", file=sys.stderr)
            return 1
        if "--allow-agents" in sys.argv:
            allow(args[0], ONLY_HERE if "--only-here" in sys.argv else ALLOWLIST)
        print(f"stored {args[0]} in {where}", file=sys.stderr)
        if "--allow-agents" not in sys.argv:
            print(who_reads(args[0]), file=sys.stderr)
        return 0
    if "--prompt" not in sys.argv and subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "keychain_open.py")], stdin=subprocess.DEVNULL, capture_output=True, timeout=30).returncode:
        print("The login Keychain is locked, so nothing was stored. Unlock the Mac, then run again. No prompt was shown.", file=sys.stderr)
        return 75
    # Sent on stdin as hex, so quotes and line breaks survive and `ps` never shows the value.
    cmd = f'add-generic-password -U -s "{SERVICE}" -a "{args[0]}" -X {value.encode().hex()}\n'
    if len(cmd) > 4000:
        print("too long for the Keychain command; store it in parts", file=sys.stderr)
        return 65
    if subprocess.run(["/usr/bin/security", "-i"], input=cmd, capture_output=True, text=True, timeout=30).returncode:
        print("the Keychain refused the write", file=sys.stderr)
        return 1
    back = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", SERVICE, "-a", args[0]], capture_output=True, timeout=30)
    if back.returncode == 0 and "--allow-agents" in sys.argv:
        allow(args[0], ONLY_HERE if "--only-here" in sys.argv else ALLOWLIST)
    print(f"stored {args[0]}" if back.returncode == 0 else f"{args[0]} did not read back", file=sys.stderr)
    if back.returncode == 0 and "--allow-agents" not in sys.argv:
        print(who_reads(args[0]), file=sys.stderr)
    return back.returncode


if __name__ == "__main__":
    raise SystemExit(main())
