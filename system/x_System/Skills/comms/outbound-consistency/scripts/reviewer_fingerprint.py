#!/usr/bin/env python3
"""Has anything changed since the AI reviewers cleared this card?

Why (Owner rule):
after Owner has seen a card, the send step no longer re-runs the AI reviewers
(repeats-old-news, claim check, answered-asks, promises-later) unless the draft,
recipients or thread changed. Rule ai-reviewers-not-rerun-after-card.

This module takes a snapshot of the Gmail state the reviewers saw, and compares
it with the state at tap time:
  * the reply thread: every non-draft message id in it (sending account);
  * every external recipient: the newest non-draft message ids to, from or cc
    that address, in BOTH Gmail accounts (so a new email from them, or a new
    send to them, in any thread counts as a change).
The snapshot is taken BEFORE the reviewers run at staging, so anything that
arrives while they run also counts as a change.

Fail closed: any read error, a missing snapshot or any difference means
"changed", and the send step runs every AI reviewer again, exactly as before
code 31. This module never blocks a send and never clears one by itself; it only
decides whether the reviewers re-run. Opt-outs, do-not-contact, holds, the
recency and duplicate checks, purchase intent and every other check run after
the tap regardless.
"""
from __future__ import annotations

import datetime as dt
import importlib.util as _ilu
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ACCOUNTS = ("personal", "work")
INTERNAL = ("company.example", "product.example", "yourcompany.com")
PEOPLE_DEPTH = 5  # newest message ids kept per recipient per account
_EMAIL = re.compile(r"[\w.+&=%'-]+@[\w-]+(?:\.[\w-]+)+")
VERSION = 1


def _pcc():
    name = "rf_prior_context_check"
    mod = sys.modules.get(name)
    if mod is None:
        spec = _ilu.spec_from_file_location(name, HERE / "prior_context_check.py")
        mod = _ilu.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def externals(to: str, cc: str = "") -> list[str]:
    out: list[str] = []
    for a in _EMAIL.findall(f"{to},{cc}"):
        a = a.lower()
        if a.split("@")[-1] not in INTERNAL and a not in out:
            out.append(a)
    return sorted(out)


def _thread_ids(account: str, thread_id: str) -> list[str]:
    pcc = _pcc()
    try:
        gf = pcc._gmail_fast()
        data = gf.get(account, f"threads/{thread_id}", {"format": "minimal"}, 25)
    except Exception:  # noqa: BLE001  fast path down: the reviewed command
        data = pcc._gws(account, ["threads", "get"], {"id": thread_id, "format": "minimal"}, 60)
    msgs = data.get("messages") or []
    return sorted(m["id"] for m in msgs if "DRAFT" not in (m.get("labelIds") or []))


def _person_ids(account: str, addr: str) -> list[str]:
    q = f"(from:{addr} OR to:{addr} OR cc:{addr}) -in:drafts"
    res = _pcc()._gmail(account, ["messages", "list"], {"q": q, "maxResults": PEOPLE_DEPTH}, 40)
    return [m["id"] for m in res.get("messages") or []]


def capture(account: str, thread_id: str, to: str, cc: str = "") -> dict:
    """Snapshot the Gmail state. {"ok": True, ...} or {"ok": False, "error": ...}."""
    account = account if account in ACCOUNTS else "work"
    try:
        snap = {"version": VERSION, "account": account, "thread_id": thread_id or "",
                "thread": _thread_ids(account, thread_id) if thread_id else [],
                "people": {}}
        for addr in externals(to, cc):
            snap["people"][addr] = {acct: _person_ids(acct, addr) for acct in ACCOUNTS}
        snap["at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        snap["ok"] = True
        return snap
    except Exception as exc:  # noqa: BLE001  fail closed: no snapshot, reviewers re-run
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}


def compare(before: dict, now: dict) -> tuple[bool, str]:
    """(unchanged, reason). Anything missing or different is a change."""
    if not (isinstance(before, dict) and before.get("ok")):
        return False, "no clean snapshot from staging"
    if not (isinstance(now, dict) and now.get("ok")):
        return False, f"could not read Gmail at tap time ({(now or {}).get('error', 'unknown')})"
    if before.get("version") != now.get("version"):
        return False, "snapshot format changed"
    for key in ("account", "thread_id"):
        if before.get(key) != now.get(key):
            return False, f"{key} changed"
    if before.get("thread") != now.get("thread"):
        return False, "the email thread has a new or removed message"
    if sorted(before.get("people") or {}) != sorted(now.get("people") or {}):
        return False, "recipients changed"
    for addr, by_acct in (before.get("people") or {}).items():
        if by_acct != (now.get("people") or {}).get(addr):
            return False, f"new email to or from {addr}"
    return True, "unchanged"


CAPTURE_TIMEOUT_SEC = 90


def capture_bounded(account: str, thread_id: str, to: str, cc: str = "",
                    timeout: float = CAPTURE_TIMEOUT_SEC) -> dict:
    """capture() in its own process under a hard time limit. Its own process, so the
    one-token Gmail reader runs on a main thread, and a slow Keychain or Gmail can never
    hold up the caller past the limit. A timeout is a failed snapshot (reviewers re-run)."""
    import json
    import subprocess
    try:
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--account", account,
                            "--thread-id", thread_id or "", "--to", to or "", "--cc", cc or ""],
                           capture_output=True, text=True, timeout=timeout)
        snap = json.loads((r.stdout or "").strip().splitlines()[-1])
        return snap if isinstance(snap, dict) else {"ok": False, "error": "bad snapshot output"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Gmail snapshot timed out after {timeout:.0f}s"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"}


if __name__ == "__main__":
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Print a Gmail snapshot as one JSON line (read-only).")
    ap.add_argument("--account", default="work")
    ap.add_argument("--thread-id", default="")
    ap.add_argument("--to", default="")
    ap.add_argument("--cc", default="")
    a = ap.parse_args()
    try:
        _pcc()._gmail_fast().prefetch((a.account,) if not externals(a.to, a.cc) else ACCOUNTS)
    except Exception:  # noqa: BLE001  fast path down: capture falls back to the reviewed command
        pass
    print(json.dumps(capture(a.account, a.thread_id, a.to, a.cc)))
