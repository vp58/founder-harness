#!/usr/bin/env python3
"""Pull a short, real history file for every person in a batch (read only).

For each recipient it reads both Gmail accounts by address (never by keyword):
the newest messages to, from or cc that address, with date, subject, Gmail's
snippet, and whether each one is SENT, a DRAFT or received. It also copies in
the person's existing employment and relationship ledger rows and the list
row they came from. Nothing is written outside --out-dir.

Usage:
  dossier.py --recipients recipients.json --out-dir <dir> [--parallel 10] [--per-account 5]

recipients.json: [{"name","email", ...any list fields...}]
Output: <out-dir>/<email key>.json, one per person.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GWS = VAULT / "x_System/Scripts/gws-acct"
OC = VAULT / "x_System/Skills/comms/outbound-consistency"
ACCOUNTS = ("work", "personal")


def key_of(email: str) -> str:
    return re.sub(r"[^a-z0-9@._-]", "_", email.lower())


def gws(account: str, route: list[str], params: dict, timeout: int = 60) -> dict:
    cmd = [str(GWS), account, "gmail", "users", *route, "--params", json.dumps({"userId": "me", **params})]
    last = ""
    for _ in range(3):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            if r.returncode == 0:
                return json.loads(r.stdout or "{}")
            last = (r.stderr or r.stdout)[-200:]
        except subprocess.TimeoutExpired:
            last = "timeout"
    raise RuntimeError(f"{account} {'/'.join(route)}: {last}")


def history(address: str, per_account: int) -> tuple[list[dict], list[str], dict]:
    msgs, errors, totals = [], [], {}
    q = f"from:{address} OR to:{address} OR cc:{address}"
    for acct in ACCOUNTS:
        try:
            lst = gws(acct, ["messages", "list"], {"q": q, "maxResults": per_account})
            totals[acct] = int(lst.get("resultSizeEstimate") or 0)
            for ref in lst.get("messages") or []:
                m = gws(acct, ["messages", "get"], {"id": ref["id"], "format": "metadata"})
                labels = m.get("labelIds") or []
                h = {x["name"].lower(): x["value"] for x in m.get("payload", {}).get("headers", [])}
                ts = int(m.get("internalDate", "0")) // 1000
                msgs.append({
                    "account": acct, "id": m["id"], "thread": m.get("threadId"),
                    "date": dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%d"),
                    "kind": "DRAFT (unsent)" if "DRAFT" in labels else ("SENT by Owner" if "SENT" in labels else "received"),
                    "from": h.get("from", "")[:80], "to": h.get("to", "")[:120], "cc": h.get("cc", "")[:120],
                    "subject": h.get("subject", "")[:140], "snippet": (m.get("snippet") or "")[:260], "ts": ts,
                })
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc)[:200])
    msgs.sort(key=lambda x: -x["ts"])
    return msgs, errors, totals


def ledger(path: Path, field: str) -> dict:
    out = {}
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                r = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            out[str(r.get(field, "")).lower()] = r
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--recipients", required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--parallel", type=int, default=10)
    p.add_argument("--per-account", type=int, default=5)
    p.add_argument("--only-missing", action="store_true")
    a = p.parse_args()
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows = json.loads(Path(a.recipients).read_text())
    emp = ledger(OC / "state/employment_verifications.jsonl", "email")
    rel = ledger(OC / "state/relationship_checks.jsonl", "key")
    sys.path.insert(0, str(OC / "scripts"))
    import relationship_check as rc

    def one(r: dict) -> str:
        email = r["email"].lower()
        f = out / f"{key_of(email)}.json"
        if a.only_missing and f.exists() and not json.loads(f.read_text()).get("gmail_errors"):
            return "kept"
        msgs, errors, totals = history(email, a.per_account)
        real = [m for m in msgs if not m["kind"].startswith("DRAFT")]
        inbound = [m for m in real if m["kind"] == "received" and email in m["from"].lower()]
        sent = [m for m in real if m["kind"].startswith("SENT")]
        d = {**{k: r.get(k) for k in ("row", "name", "email", "group", "tier", "why", "last", "variation",
                                       "draft_notes", "screen", "screen_detail", "sheet_draft", "attio")},
             "gmail_total_estimate": totals, "gmail_errors": errors, "gmail_newest": msgs,
             "last_inbound": inbound[0]["date"] if inbound else "", "last_sent_by_owner": sent[0]["date"] if sent else "",
             "existing_drafts": [m for m in msgs if m["kind"].startswith("DRAFT")],
             "employment_record": emp.get(email), "relationship_record": rel.get(rc.key_for(email))}
        f.write_text(json.dumps(d, indent=1))
        return "error" if errors else "ok"

    counts: dict[str, int] = {}
    with cf.ThreadPoolExecutor(max_workers=a.parallel) as ex:
        for res in ex.map(one, rows):
            counts[res] = counts.get(res, 0) + 1
    print(json.dumps(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
