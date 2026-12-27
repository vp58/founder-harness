#!/usr/bin/env python3
"""Quiet check for the Signal default pulse (chat-100000000007796720). Read-only, no model.

Exit 10: Signal is linked, sync succeeded, and 0 messages have arrived yet (skip model).
Exit 0:  At least one real Signal message has arrived (wake model to verify and close).
Exit 1:  Signal is unlinked, possibly unlinked, or sync/status failed (wake model).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[5]
SIG = VAULT / "x_System/Skills/utilities/api/signal-api/scripts/sig.py"


def run_sig(cmd: str, timeout: int = 90) -> dict:
    r = subprocess.run([sys.executable, str(SIG), cmd], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:240])
    return json.loads(r.stdout)


def main() -> int:
    try:
        run_sig("sync", timeout=90)
        st = run_sig("status", timeout=20)
    except Exception as exc:  # noqa: BLE001
        print(f"Signal check failed: {exc}")
        return 1
    if not st.get("linked") or st.get("possibly_unlinked"):
        print(f"Signal link needs attention: linked={st.get('linked')}, possibly_unlinked={st.get('possibly_unlinked')}")
        return 1
    msgs = int(st.get("messages") or 0)
    chats = int(st.get("chats") or 0)
    if msgs > 0:
        print(f"Signal received {msgs} message(s) across {chats} chat(s); ready to prove first read.")
        return 0
    print(f"Signal linked (ending {st.get('number_ending', '')}), sync clean, 0 messages received yet.")
    return 10


if __name__ == "__main__":
    sys.exit(main())
