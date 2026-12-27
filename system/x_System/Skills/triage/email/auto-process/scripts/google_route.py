"""The one Google transport for inbox triage: reviewed routes only, never the native gws CLI.

Protect sign-in files when using the native CLI. Avoid running it in an environment
without access to its keychain, where it may delete stored credentials. Triage
then stopped with "No credentials provided". The folder names are still used here as account
selectors, but nothing in those folders is ever read.

Reads of Gmail use gmail_fast.py (one token for the run, GET only) and fall back to gws-acct.
Every write, and every Drive or Calendar call, goes to gws-acct, whose route list decides what
is allowed. A refusal raises, so callers keep failing closed.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import urllib.parse
from pathlib import Path

VAULT = Path(__file__).resolve().parents[6]
GWS_ACCT = str(VAULT / "x_System/Scripts/gws-acct")
FAST_DIR = VAULT / "x_System/Skills/comms/outbound-consistency/scripts"
ACCOUNT_FOR_DIR = {"gws-work": "work", "gws-personal": "personal", "gws": "personal"}
_prefetched: set[str] = set()


def account_for(config) -> str:
    name = Path(str(config)).name
    if name not in ACCOUNT_FOR_DIR:
        raise RuntimeError(f"unknown Google account folder: {name}")
    return ACCOUNT_FOR_DIR[name]


def _params(args: list[str]) -> dict:
    return json.loads(args[args.index("--params") + 1]) if "--params" in args else {}


def fast_read(account: str, args: list[str], timeout: float = 25) -> dict:
    """One Gmail GET. Raises on anything it cannot serve; the caller then uses gws-acct."""
    if str(FAST_DIR) not in sys.path:
        sys.path.insert(0, str(FAST_DIR))
    import gmail_fast
    words = args[:args.index("--params")] if "--params" in args else list(args)
    if words[:1] != ["users"] or words[-1] not in ("get", "list"):
        raise ValueError("not a Gmail read")
    query = _params(args)
    query.pop("userId", None)
    quote = lambda v: urllib.parse.quote(str(v), safe="")
    if words == ["users", "messages", "attachments", "get"]:
        resource = f"messages/{quote(query.pop('messageId'))}/attachments/{quote(query.pop('id'))}"
    elif len(words) == 3 and words[1] in ("messages", "threads", "labels", "drafts"):
        resource = words[1] + ("/" + quote(query.pop("id")) if words[2] == "get" else "")
    else:
        raise ValueError("not a Gmail read this reader serves")
    if account not in _prefetched and threading.current_thread() is threading.main_thread():
        _prefetched.add(account)
        gmail_fast.prefetch((account,))
    query = {k: str(v).lower() if isinstance(v, bool) else v for k, v in query.items()}
    return gmail_fast.get(account, resource, query or None, timeout)


def is_read(args: list[str]) -> bool:
    words = args[:args.index("--params")] if "--params" in args else args
    return bool(words) and words[-1] in ("get", "list")


def run(config, service: str, args: list[str], body=None, timeout: float = 90) -> dict:
    """One reviewed gws-acct call. RuntimeError on refusal or failure."""
    cmd = [GWS_ACCT, account_for(config), service, *args]
    if body is not None:
        cmd += ["--json", json.dumps(body)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "").strip()[:300]
                           or f"gws-acct exited {proc.returncode}")
    out = (proc.stdout or "").strip()
    if not out:
        return {}
    start = min([i for i in (out.find("{"), out.find("[")) if i != -1], default=-1)
    if start == -1:
        raise RuntimeError("gws-acct gave no JSON")
    return json.loads(out[start:])


def gmail(config, args: list[str], body=None, timeout: float = 90) -> dict:
    account = account_for(config)
    if body is None and is_read(args):
        try:
            return fast_read(account, args)
        except Exception:  # noqa: BLE001  the reviewed command answers instead
            pass
    return run(config, "gmail", args, body, timeout)
