#!/usr/bin/env python3
"""Existing-relationship check before any outbound email to a company.

Rule `existing-relationship-check-before-outreach` (P0):
Before proposing outreach, search the company in Slack, Google Drive and Gmail.
A company that is already an investor, partner, customer or peer gets a message that
fits that relationship, never a cold first touch.

Before any outbound email is staged, every external recipient's company (by
email domain) needs a ledger row, dated within MAX_AGE_DAYS, that records:
  - which sources were searched (must include slack, drive and gmail; the vault,
    Attio and HubSpot are recorded too when used),
  - the relationships found: investor, customer, former_customer, partner,
    integration, vendor, board, strategic, or none,
  - evidence links for anything other than `none`,
  - a one-line framing note: how the email must reflect the relationship.

Free-mail domains (gmail.com and similar) are keyed by the full address.
Missing, stale or incomplete rows fail closed. The approval card shows the
relationship line so Owner sees it before they tap Approve.

CLI:
  relationship_check.py record --domain example.com --company ExampleCo \
      --relationship investor --relationship integration \
      --searched slack --searched drive --searched gmail --searched vault \
      --evidence URL [--evidence URL] --framing "Open as an existing portfolio company"
  relationship_check.py check --to "person@example.com" [--cc "person@example.com"]
  relationship_check.py show --domain example.com
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEDGER = HERE.parent / "state" / "relationship_checks.jsonl"
MAX_AGE_DAYS = 30
REQUIRED_SOURCES = {"slack", "drive", "gmail"}
KNOWN_SOURCES = REQUIRED_SOURCES | {"vault", "attio", "hubspot", "teams", "calls", "web"}
RELATIONSHIPS = ("investor", "customer", "former_customer", "partner", "integration",
                 "vendor", "board", "strategic", "none")
INTERNAL_DOMAINS = {
    "company.example", "product.example", "product.example", "ops.example", "site-b.example",
    "owner.com", "blog.example",
}
FREEMAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "yahoo.com",
            "icloud.com", "me.com", "proton.me", "protonmail.com", "aol.com", "live.com",
            # Personal mailbox providers. Keyed by full address, so one
            # person's record never clears every other address at the same provider.
            "mac.com", "startmail.com", "post.harvard.edu", "ymail.com", "msn.com", "hey.com",
            "pm.me", "yahoo.co.uk", "yahoo.com.au", "live.com.au", "hotmail.co.uk", "bigpond.com"}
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


def key_for(addr: str) -> str:
    dom = addr.split("@", 1)[-1].lower()
    return addr.lower() if dom in FREEMAIL else dom


def is_internal(addr: str) -> bool:
    dom = addr.split("@", 1)[-1]
    return any(dom == d or dom.endswith("." + d) for d in INTERNAL_DOMAINS)


def load_rows(key: str | None = None) -> list[dict]:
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
        if key is None or r.get("key", "") == key.lower():
            rows.append(r)
    return rows


def latest(key: str) -> dict | None:
    rows = load_rows(key)
    rows.sort(key=lambda r: r.get("checked_at", ""))
    return rows[-1] if rows else None


def record(key, company, relationships, searched, evidence, framing, owners="", note="") -> dict:
    rels = [r for r in relationships if r]
    bad = [r for r in rels if r not in RELATIONSHIPS]
    if not rels or bad:
        raise SystemExit(f"--relationship must be one or more of {RELATIONSHIPS}")
    srcs = {s.lower() for s in searched}
    missing = REQUIRED_SOURCES - srcs
    if missing:
        raise SystemExit(f"searched sources must include {sorted(REQUIRED_SOURCES)}; missing {sorted(missing)}")
    if rels != ["none"] and not evidence:
        raise SystemExit("a real relationship needs at least one --evidence link")
    if not framing.strip():
        raise SystemExit("--framing is required: how the email must reflect the relationship")
    row = {
        "key": key.lower(), "company": company, "relationships": rels,
        "searched": sorted(srcs), "evidence": list(evidence), "owners": owners,
        "framing": framing, "note": note, "checked_at": _now().isoformat(timespec="seconds"),
    }
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a") as fh:
        fh.write(json.dumps(row) + "\n")
    return row


def check(to: str, cc: str = "") -> dict:
    """Return {ok, results:[{email, status, detail}]}. Fails closed."""
    results = []
    for addr in addresses(to, cc):
        if is_internal(addr):
            results.append({"email": addr, "status": "pass", "detail": "internal domain"})
            continue
        row = latest(key_for(addr))
        if not row:
            results.append({"email": addr, "status": "fail",
                            "detail": f"no relationship check on record for {key_for(addr)}"})
            continue
        try:
            age = _now() - dt.datetime.fromisoformat(row["checked_at"])
        except (KeyError, ValueError):
            age = dt.timedelta(days=9999)
        if age > dt.timedelta(days=MAX_AGE_DAYS):
            results.append({"email": addr, "status": "fail",
                            "detail": f"relationship check for {row['key']} is older than {MAX_AGE_DAYS} days"})
            continue
        if REQUIRED_SOURCES - set(row.get("searched", [])):
            results.append({"email": addr, "status": "fail",
                            "detail": f"relationship check for {row['key']} skipped {sorted(REQUIRED_SOURCES - set(row.get('searched', [])))}"})
            continue
        rels = ", ".join(row.get("relationships", []))
        results.append({"email": addr, "status": "pass",
                        "detail": f"{row.get('company')}: {rels}. Framing: {row.get('framing')}"})
    return {"ok": all(r["status"] == "pass" for r in results), "results": results}


def failure_message(res: dict) -> str:
    bad = [f"{r['email']}: {r['detail']}" for r in res["results"] if r["status"] != "pass"]
    return ("Existing relationship check missing (P0 existing-relationship-check-before-outreach"
            "). Search the company in all configured messaging, document and email accounts "
            "(plus the vault and configured CRMs) for any investor, customer, partner or integration "
            "tie, write the email to reflect it, record it with "
            "`outbound-consistency/scripts/relationship_check.py record ...` and restage. Failing: "
            + " | ".join(bad))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    rp = sub.add_parser("record")
    rp.add_argument("--domain", required=True, help="company email domain, or a full free-mail address")
    rp.add_argument("--company", required=True)
    rp.add_argument("--relationship", action="append", default=[], choices=RELATIONSHIPS)
    rp.add_argument("--searched", action="append", default=[], choices=sorted(KNOWN_SOURCES))
    rp.add_argument("--evidence", action="append", default=[])
    rp.add_argument("--framing", required=True)
    rp.add_argument("--owners", default="")
    rp.add_argument("--note", default="")
    cp = sub.add_parser("check")
    cp.add_argument("--to", required=True)
    cp.add_argument("--cc", default="")
    sp = sub.add_parser("show")
    sp.add_argument("--domain", required=True)
    a = ap.parse_args()
    if a.cmd == "record":
        print(json.dumps(record(a.domain, a.company, a.relationship, a.searched, a.evidence,
                                a.framing, a.owners, a.note)))
        return 0
    if a.cmd == "show":
        print(json.dumps(load_rows(a.domain), indent=1))
        return 0
    res = check(a.to, a.cc)
    print(json.dumps(res, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
