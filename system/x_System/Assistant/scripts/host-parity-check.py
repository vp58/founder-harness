#!/usr/bin/env python3
"""Daily check that every computer you use is healthy and runs the same version of the system.

With one computer it checks that one. With more, it also looks at each computer that has an SSH address in
your network list. Differences between computers fail silently: a job reports success on one that is out of
date or out of disk, and nobody notices.

What it checks: free disk space, the size of the logs folder, how far behind the shared Git repository the
copy is, and the jobs each computer recorded as failed.

It is read only. It never repairs, restarts, signs in or reads a password. It connects only to an address you
gave, with SSH keys you already set up, never prompts and never accepts an unknown host key. A computer with
no address is listed as not checked, which is not the same as down.

Usage:
  host-parity-check.py            # check, and alert when something needs a look
  host-parity-check.py --dry-run  # print the report, send nothing
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from datetime import datetime
from pathlib import Path

VAULT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(VAULT / "x_System/Scripts"), str(Path(__file__).resolve().parent)]
import network  # noqa: E402

STATE = Path.home() / ".local/state/harness/host-parity.json"
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ForwardAgent=no", "-o", "ConnectTimeout=10"]
MIN_FREE_GB = 20
MAX_LOG_DIR_GB = 2.0
REMOTE_DISABLED_RC = 78      # no address, so nothing was tried: never the same thing as "did not answer"

# One read-only script for every computer. Each answer is one "key=value" line; a missing line means unknown.
PROBE = r"""
echo alive=1
df -Pk "$HOME" | awk 'NR==2{print "free_kb=" $4}'
cd "$H" 2>/dev/null || { echo no_folder=1; exit 0; }
du -sk x_System/Assistant/logs 2>/dev/null | awk '{print "logs_kb=" $1}'
if git remote get-url origin >/dev/null 2>&1; then
  GIT_TERMINAL_PROMPT=0 git fetch -q origin main 2>/dev/null && echo "behind=$(git rev-list --count HEAD..origin/main 2>/dev/null)" || echo git_failed=1
fi
echo "jobs=$(python3 x_System/Assistant/scripts/job_outcome.py summary 2>/dev/null | tr -d '\n')"
"""


def run(cmd, timeout=120, stdin=None):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=stdin)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except subprocess.TimeoutExpired:
        return 124, "", "no answer in time"
    except OSError as e:
        return 127, "", str(e)


def remote(script, name="", timeout=180):
    """Run a read-only script on another computer. Without an address nothing is attempted."""
    addr = network.address(name) if name else ""
    if not addr or addr.startswith("-"):
        return REMOTE_DISABLED_RC, "", "no address, so no connection was tried"
    return run(SSH + [addr, "sh -s"], timeout, script)


def folder_line(here: bool) -> str:
    """Where the system lives. On another computer: its HARNESS_HOME, else the same place under its home folder."""
    if here:
        return "H=" + shlex.quote(str(VAULT)) + "\n"
    try:
        rel = VAULT.relative_to(Path.home())
    except ValueError:
        return 'H="${HARNESS_HOME:-' + str(VAULT).replace('"', "") + '}"\n'
    return 'H="${HARNESS_HOME:-$HOME/' + str(rel).replace('"', "") + '}"\n'


def job_findings(rows, name=""):
    """A worker's exit code is not completion, so read the recorded outcome."""
    from job_outcome import health_status
    out = []
    for row in rows:
        level, message = health_status(row)
        if level != "OK":
            out.append(("CRITICAL" if level == "ISSUE" else "WARN", f"{name + ': ' if name else ''}job {row['job']}: {message}"))
    return out


def judge(name, text):
    got = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    out = []
    num = lambda k: int(got[k]) if got.get(k, "").isdigit() else None
    free, logs, behind = num("free_kb"), num("logs_kb"), num("behind")
    if free is None:
        out.append(("WARN", f"{name}: could not read free disk space"))
    elif free / 1048576 < MIN_FREE_GB:
        out.append(("CRITICAL", f"{name}: only {free / 1048576:.0f} GB free (keep at least {MIN_FREE_GB} GB)"))
    if "no_folder" in got:
        return out + [("WARN", f"{name}: the system folder was not found. Install it in the same place under the home folder, or set HARNESS_HOME there")]
    if logs and logs / 1048576 > MAX_LOG_DIR_GB:
        out.append(("WARN", f"{name}: the logs folder is {logs / 1048576:.1f} GB. Log rotation may not be running"))
    if "git_failed" in got:
        out.append(("WARN", f"{name}: could not compare with the shared Git repository"))
    elif behind and behind > 1:
        out.append(("WARN", f"{name}: {behind} commits behind the shared Git repository"))
    try:
        data = json.loads(got.get("jobs") or "null")
        if data is None:
            raise ValueError
        out += job_findings(data, name)
    except (ValueError, KeyError, TypeError):
        out.append(("WARN", f"{name}: job results could not be read, so nothing is assumed about them"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    findings, skipped, checked = [], [], []
    for name in network.computers():
        here = network.is_this(name)
        script = folder_line(here) + PROBE
        rc, out, err = run(["sh", "-s"], 180, script) if here else remote(script, name)
        if rc == REMOTE_DISABLED_RC:
            skipped.append(name)
        elif "alive=1" not in out:
            findings.append(("CRITICAL", f"{name}: could not be reached from {network.this()} ({(err or f'exit {rc}')[-200:]}). It may still be running"))
        else:
            checked.append(name)
            findings += judge(name, out)

    crit = [m for level, m in findings if level == "CRITICAL"]
    warn = [m for level, m in findings if level == "WARN"]
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")
    note = f"Checked: {', '.join(checked) or 'none'}." + (f" Not checked, no address: {', '.join(skipped)}." if skipped else "")
    failed = False
    if crit or warn:
        lines = [f"**Computer check** ({stamp})", ""]
        for title, items in (("Needs you now", crit), ("Worth a look", warn)):
            if items:
                lines += [f"**{title}**", *[f"- {m}" for m in items], ""]
        msg = "\n".join(lines + [note])
        print(msg)
        if not args.dry_run:
            rc, _, err = run([sys.executable, str(VAULT / "x_System/Scripts/notify.py"), "--channel-id", "errors", "--message", msg])
            failed = rc != 0
            if failed:
                print(f"alert not sent: {err[-300:]}", file=sys.stderr)
    else:
        print(f"All good ({stamp}). {note}")
    if not args.dry_run:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps({"checked": stamp, "computers": checked, "not_checked": skipped, "critical": len(crit), "warnings": len(warn)}))
    # Finding a problem is this job working, so it exits 0. Only a report that could not be sent is a failure.
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
