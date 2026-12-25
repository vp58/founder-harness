"""Dropbox Sign context source (team account, read-only).

Finds every signature request (contracts, order forms, SOWs, NDAs, consulting agreements) that
names the person, their email domain or a top term, through
utilities/api/dropbox-sign-api/scripts/dropbox_sign.py lookup. Live API query per name plus the
local team index for domains. Calls are serialized by the helper's own lock, so parallel sweeps
never trip Dropbox Sign's "409 ... run in serial". Non-core: a failure is a labeled warning,
never a hold. Evidence lines stay inside the sweep (judge prompts).
"""
from __future__ import annotations

import importlib.util as _ilu
from pathlib import Path

HELPER = Path(__file__).resolve().parents[4] / "utilities/api/dropbox-sign-api/scripts/dropbox_sign.py"
MAX_LINES = 8


def _helper():
    spec = _ilu.spec_from_file_location("dropbox_sign_helper", HELPER)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def search(terms, person, domains):
    ds = _helper()
    wanted = [t for t in [person] + list(domains or []) + [t for t in (terms or []) if t and len(t) > 3][:3] if t]
    if not wanted:
        return []
    # A short live query per name; the cached team index (never rebuilt inline) covers domains.
    rows, notes = ds.lookup(ds.Client(), wanted, cached_only=True)
    if not rows and notes and all("failed" in n or "unavailable" in n for n in notes):
        raise RuntimeError("; ".join(notes)[:300])
    out = []
    for r in rows[:MAX_LINES]:
        who = ", ".join("%s %s%s" % (s["name"] or s["email"], s["status"], (" " + s["signed"]) if s["signed"] else "")
                        for s in r["signers"])
        out.append(f"{r['created']} | Dropbox Sign {r['status']} | {r['title']} | {who}")
    return out


SOURCE = {"id": "dropbox-sign", "label": "Dropbox Sign (YourCompany contracts and signatures, read-only)",
          "core": False, "search": search}
