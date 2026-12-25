#!/usr/bin/env python3
"""Fresh current-employment check before any outbound email to a person.

Rule `fresh-employment-check-before-outreach` (P0):
Research every recipient thoroughly before proposing any
communication, because people change jobs and a quick web search
would catch it. An outbound draft could otherwise go to a stale employer address
after the person has changed jobs.

Before any outbound email draft is staged, every external recipient (to and cc)
needs ONE of:
  1. a verification row in the ledger, dated within MAX_AGE_DAYS, recording a
     current web search plus Apollo (or LinkedIn) result that confirms the
     person still holds that role at that company and that the address belongs
     to the current employer, with a source link; or
  2. a message FROM that exact address in the mailbox within INBOUND_DAYS
     (the person is actively writing from it, so the address is current).

Anything else fails closed. A failed or unreadable Gmail lookup is not a pass.
A row whose verdict is `left` or `stale` is a hard block for that address.

CLI:
  employment_check.py record --email person@example.com --name "A B" --company B \
      --title "VP X" --verdict current --source URL [--source URL] \
      --method "web search + Apollo" [--note "..."]
  employment_check.py check --account work --to "person@example.com" [--cc "person@example.com"]
  employment_check.py show --email person@example.com
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEDGER = HERE.parent / "state" / "employment_verifications.jsonl"
GWS_ACCT = str(HERE.parents[3] / "Scripts" / "gws-acct")
MAX_AGE_DAYS = 30
INBOUND_DAYS = 30
INTERNAL_DOMAINS = {
    "company.example", "product.example", "product.example", "ops.example", "site-b.example",
    "owner.com", "blog.example",
}
VERDICTS = ("current", "left", "stale", "unknown")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'&=-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")  # & and =: Substack reply addresses


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def addresses(*fields: str) -> list[str]:
    out: list[str] = []
    for f in fields:
        for m in EMAIL_RE.findall(f or ""):
            a = m.lower()
            if a not in out:
                out.append(a)
    return out


def is_internal(addr: str) -> bool:
    dom = addr.split("@", 1)[-1]
    return any(dom == d or dom.endswith("." + d) for d in INTERNAL_DOMAINS)


def load_rows(email: str | None = None) -> list[dict]:
    if not LEDGER.exists():
        return []
    rows = []
    for line in LEDGER.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if email is None or r.get("email", "").lower() == email.lower():
            rows.append(r)
    return rows


def latest(email: str) -> dict | None:
    rows = load_rows(email)
    rows.sort(key=lambda r: r.get("verified_at", ""))
    return rows[-1] if rows else None


def record(email, name, company, title, verdict, sources, method, note="") -> dict:
    if verdict not in VERDICTS:
        raise SystemExit(f"verdict must be one of {VERDICTS}")
    if verdict == "current" and not sources:
        raise SystemExit("a `current` verdict needs at least one --source link")
    row = {
        "email": email.lower(), "name": name, "company": company, "title": title,
        "verdict": verdict, "sources": list(sources), "method": method,
        "note": note, "verified_at": _now().isoformat(timespec="seconds"),
    }
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a") as fh:
        fh.write(json.dumps(row) + "\n")
    return row


def recent_inbound(account: str, addr: str, days: int = INBOUND_DAYS) -> bool:
    """True when the mailbox holds a message from addr within `days`. Raises on lookup failure."""
    params = {"userId": "me", "q": f"from:{addr} newer_than:{days}d", "maxResults": 1}
    r = subprocess.run([GWS_ACCT, account, "gmail", "users", "messages", "list",
                        "--params", json.dumps(params)],
                       capture_output=True, text=True, timeout=60)
    out = r.stdout or ""
    start = out.find("{")
    if r.returncode != 0 or start < 0:
        raise RuntimeError(f"gmail lookup failed for {addr}: {(r.stderr or out).strip()[:200]}")
    return bool(json.loads(out[start:]).get("messages"))


def check(account: str, to: str, cc: str = "", inbound_lookup=recent_inbound) -> dict:
    """Return {ok, results:[{email, status, detail}]}. Fails closed."""
    results = []
    for addr in addresses(to, cc):
        if is_internal(addr):
            results.append({"email": addr, "status": "pass", "detail": "internal domain"})
            continue
        row = latest(addr)
        if row and row.get("verdict") in ("left", "stale"):
            results.append({"email": addr, "status": "fail",
                            "detail": f"ledger says {row['verdict']} ({row.get('verified_at')}): {row.get('note') or row.get('title')}"})
            continue
        if row and row.get("verdict") == "current":
            try:
                age = _now() - dt.datetime.fromisoformat(row["verified_at"])
            except (KeyError, ValueError):
                age = dt.timedelta(days=9999)
            if age <= dt.timedelta(days=MAX_AGE_DAYS):
                results.append({"email": addr, "status": "pass",
                                "detail": f"verified {row['verified_at']}: {row.get('title')} at {row.get('company')} ({row.get('method')}) {row.get('sources', [''])[0]}"})
                continue
        try:
            if inbound_lookup(account, addr):
                results.append({"email": addr, "status": "pass",
                                "detail": f"wrote to us from this address within {INBOUND_DAYS} days"})
                continue
            detail = "no fresh employment verification and no recent inbound mail"
        except Exception as exc:  # fail closed
            detail = f"no fresh verification and inbound lookup failed ({exc})"
        results.append({"email": addr, "status": "fail", "detail": detail})
    return {"ok": all(r["status"] == "pass" for r in results), "results": results}


def failure_message(res: dict) -> str:
    bad = [f"{r['email']}: {r['detail']}" for r in res["results"] if r["status"] != "pass"]
    return ("Fresh employment check missing (P0 fresh-employment-check-before-outreach). "
            "Run a current web search and check Apollo if configured for each recipient, confirm they still hold that role at "
            "that company and the address is current, then record it with "
            "`outbound-consistency/scripts/employment_check.py record ...` and restage. Failing: "
            + " | ".join(bad))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    rp = sub.add_parser("record")
    rp.add_argument("--email", required=True)
    rp.add_argument("--name", required=True)
    rp.add_argument("--company", required=True)
    rp.add_argument("--title", required=True)
    rp.add_argument("--verdict", required=True, choices=VERDICTS)
    rp.add_argument("--source", action="append", default=[])
    rp.add_argument("--method", required=True)
    rp.add_argument("--note", default="")
    cp = sub.add_parser("check")
    cp.add_argument("--account", default="work")
    cp.add_argument("--to", required=True)
    cp.add_argument("--cc", default="")
    sp = sub.add_parser("show")
    sp.add_argument("--email", required=True)
    a = ap.parse_args()
    if a.cmd == "record":
        print(json.dumps(record(a.email, a.name, a.company, a.title, a.verdict, a.source, a.method, a.note)))
        return 0
    if a.cmd == "show":
        print(json.dumps(load_rows(a.email), indent=1))
        return 0
    res = check(a.account, a.to, a.cc)
    print(json.dumps(res, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
