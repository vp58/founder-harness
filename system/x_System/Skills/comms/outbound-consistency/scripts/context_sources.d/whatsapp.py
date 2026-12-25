"""WhatsApp context source (wacli on the local machine).

Read-only search of the local wacli store through whatsapp-api/scripts/wa.py:
the named person's recent chat (when the name resolves to exactly one chat) and
keyword hits for the top terms. Non-core: a failure is a labeled warning, never
a hold. Evidence lines stay inside the sweep (judge prompts); they are never
written to the vault, git or shared surfaces.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

WA = Path(__file__).resolve().parents[4] / "utilities/api/whatsapp-api/scripts/wa.py"
MAX_LINES = 8
TIMEOUT = 25


def _wa(args: list[str]) -> dict:
    proc = subprocess.run([sys.executable, str(WA)] + args, capture_output=True, text=True, timeout=TIMEOUT)
    if proc.returncode != 0:
        raise RuntimeError(f"wa.py {args[0]} failed: {(proc.stderr or proc.stdout)[-300:]}")
    return json.loads(proc.stdout)


def _line(m: dict) -> str:
    text = " ".join((m.get("text") or (f"[{m['media']}]" if m.get("media") else "")).split())[:200]
    return f"{(m.get('at') or '')[:10]} | WhatsApp {m.get('chat')} | {m.get('sender')}: {text}"


def search(terms, person, domains):
    out: list[str] = []
    seen: set[str] = set()
    if person:
        r = _wa(["resolve", person])
        if r.get("status") == "unique":
            for m in _wa(["thread", r["chat"]["jid"], "--limit", "6"]).get("messages", []):
                if m.get("id") not in seen:
                    seen.add(m.get("id"))
                    out.append(_line(m))
    for t in [t for t in (terms or []) if t and len(t) > 2][:4]:
        for m in _wa(["search", t, "--limit", "3"]).get("messages", []):
            if m.get("id") not in seen:
                seen.add(m.get("id"))
                out.append(_line(m))
    return out[:MAX_LINES]


SOURCE = {"id": "whatsapp", "label": "WhatsApp (wacli on the local machine, read-only local store)", "core": False,
          "search": search}
