#!/usr/bin/env python3
"""Recent-send precheck for a batch: the same query the send gate runs
(in:sent to:<addr> in the last 14 days, in the sending account), run up front so
a member is not staged for ten minutes only to be refused at the last step.

    recent_sends.py --emails emails.json --out recent_sends.json [--parallel 8]
"""
import argparse, datetime as dt, json, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VAULT = Path(__file__).resolve().parents[6]
GWS = VAULT / "x_System/Scripts/gws-acct"


def gws(account, service, params):
    last = ""
    for _ in range(2):
        r = subprocess.run([str(GWS), account, *service, "--params", json.dumps(params)],
                           capture_output=True, text=True, timeout=60)
        if r.returncode == 0:
            return json.loads(r.stdout or "{}")
        last = (r.stderr or r.stdout).strip()[-200:]
    raise RuntimeError(last)


def one(e):
    acct = e.get("account") or "work"
    after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=14)).strftime("%Y/%m/%d")
    addrs = [e["to"]] + ([e["cc"]] if e.get("cc") else [])
    q = "in:sent (" + " OR ".join(f"to:{a}" for a in addrs) + f") after:{after}"
    out = {"to": e["to"], "name": e["name"], "account": acct, "recent": [], "error": ""}
    try:
        r = gws(acct, ["gmail", "users", "messages", "list"], {"userId": "me", "q": q, "maxResults": 10})
        for m in (r.get("messages") or [])[:5]:
            g = gws(acct, ["gmail", "users", "messages", "get"], {"userId": "me", "id": m["id"], "format": "metadata"})
            h = {x["name"].lower(): x["value"] for x in (g.get("payload") or {}).get("headers") or []}
            out["recent"].append({"subject": h.get("subject", "")[:120], "date": h.get("date", "")[:31],
                                  "labels": g.get("labelIds") or []})
        out["count"] = len(r.get("messages") or [])
    except Exception as ex:  # noqa: BLE001
        out["error"] = str(ex)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emails", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--parallel", type=int, default=8)
    a = ap.parse_args()
    emails = json.loads(Path(a.emails).read_text())
    with ThreadPoolExecutor(a.parallel) as ex:
        res = list(ex.map(one, emails))
    Path(a.out).write_text(json.dumps(res, indent=1))
    print({"with_recent": sum(1 for r in res if r.get("count")), "errors": sum(1 for r in res if r["error"])})


if __name__ == "__main__":
    main()
