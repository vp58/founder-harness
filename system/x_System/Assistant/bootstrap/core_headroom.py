#!/usr/bin/env python3
"""Room left in CLAUDE.md, the main rules file every agent loads, under t0_cap.

Nightly capacity monitoring:
the nightly rules check measures CLAUDE.md against the configured t0_cap.
This script posts to #errors ONCE when the room left drops under MARGIN tokens,
so the next "over the cap" is seen before it blocks a build. No status-only
posts: nothing is posted while room is healthy, and the same cap never alerts
twice. When room recovers (a cap change or a trim), the alert re-arms.

Where the next room comes from when the cap fills: test a rule move with
x_System/Assistant/bootstrap/tests/rule_move_harness.py (replays real messages,
a move must lose zero rules), then ask Owner.

Usage: core_headroom.py            print room only
       core_headroom.py --alert    also post once to #errors under the margin
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402
import rulescan as rs  # noqa: E402

MARGIN = 400  # tokens; about one typical core rule
ERRORS_CHANNEL = "100000000007366903"
SEND = rs.VAULT / "x_System/Scripts/notify.py"
STATE = rs.VAULT / "x_System/Assistant/state/core-headroom.json"


def exact_tokens(text: str) -> tuple[int, bool]:
    """o200k_base count: tiktoken in-process, else uv's cached env, else estimate."""
    n, exact = rs.count_tokens(text)
    if exact:
        return n, True
    uv = shutil.which("uv") or str(Path.home() / ".local/bin/uv")
    if Path(uv).exists():
        try:
            out = subprocess.run(
                [uv, "run", "--quiet", "--with", "tiktoken", "python", "-c",
                 "import sys,tiktoken;print(len(tiktoken.get_encoding('o200k_base').encode(sys.stdin.read())))"],
                input=text, capture_output=True, text=True, timeout=120, check=True)
            return int(out.stdout.strip()), True
        except (subprocess.SubprocessError, ValueError, OSError):
            pass
    return int(len(text) / 4.5) + 1, False


def measure() -> tuple[int, int, bool]:
    data = build.load()
    src = build.live_targets(data)["CLAUDE.md"]
    n, exact = exact_tokens(build.outputs(data)[src])
    return n, int(data["budgets"]["t0_cap"]), exact


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--alert", action="store_true")
    args = ap.parse_args()
    n, cap, exact = measure()
    room = cap - n
    print(f"CLAUDE.md {n} tokens ({'o200k_base' if exact else 'estimate'}), cap {cap}, room {room}")
    if not args.alert or not exact:
        return 0
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if room >= MARGIN:
        if state.get("alerted_cap"):
            STATE.write_text(json.dumps({"alerted_cap": None}) + "\n")
        return 0
    if state.get("alerted_cap") == cap:
        return 0
    msg = (f"**Rules file nearly full.** CLAUDE.md, the main rules file every agent loads, is {n:,} "
           f"units against its {cap:,} limit, so {max(room, 0):,} units are left. The next new rule "
           "will not build once it is over. Nothing broke yet. Next step: test a rule move with the "
           "replay harness (bootstrap/tests/rule_move_harness.py, zero rules lost) before asking "
           "Owner to move rules or raise the limit.")
    r = subprocess.run(["python3", str(SEND), "--channel-id", ERRORS_CHANNEL, "--message", msg],
                       capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL)
    if r.returncode == 0:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps({"alerted_cap": cap, "tokens": n}) + "\n")
    else:
        print(f"alert post failed: {r.stderr.strip()[:300]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
