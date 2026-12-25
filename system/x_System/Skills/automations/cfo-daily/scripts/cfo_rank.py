#!/usr/bin/env python3
"""Sort the money in a CFO snapshot by verdict. No network, no writes.

A large overdue invoice is a question, not a fact: it can be a voided renewal, paid through
a reseller, or already chased. So an invoice may be brought to the owner only when
state/verdicts.jsonl holds a fresh `open_gap` verdict for it. Everything else is either
left alone (covered, not_owed, resolving, future) or listed as "check" for the agent.

  cfo_rank.py [--snapshot FILE] [--verdicts FILE] [--min-usd 1000] [--json]
Exit 3 when a core source was not read or the snapshot is not from today.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse, datetime as dt, json, sys
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
LEAVE = {"covered", "not_owed", "resolving", "future"}
CORE = ("invoices", "books")


def load_verdicts(path, leave=LEAVE):
    """Last line per item wins. Shared by every CFO agent: the YourCompany CFO keys lines on
    `invoice`, the Personal CFO on `item`. A line without a verdict from the set or a source fails."""
    out = {}
    for line in (Path(path).read_text().splitlines() if Path(path).exists() else []):
        if line.strip():
            v = json.loads(line)
            if v["verdict"] not in set(leave) | {"open_gap"} or not v.get("source"):
                raise ValueError(f"bad verdict line: {line[:120]}")
            out[v.get("invoice") or v["item"]] = v
    return out


def rank(snap, verdicts, today, min_usd=1000):
    bad = [c for c in CORE if snap.get("coverage", {}).get(c) != "read"]
    if bad:
        raise RuntimeError("core source not read: " + ", ".join(bad))
    if snap["pulled_at"][:10] != today.isoformat():
        raise RuntimeError(f"snapshot is from {snap['pulled_at'][:10]}, not today")
    res = {"open_gap": [], "check": [], "leave": [], "small": {"count": 0, "usd": 0.0}}
    for r in snap["invoices"]["open"]:
        if r["days_late"] <= 0:
            continue
        if r["open_usd"] < min_usd:
            res["small"]["count"] += 1
            res["small"]["usd"] += r["open_usd"]
            continue
        v = verdicts.get(r["number"])
        row = {"invoice": r["number"], "customer": r["customer_name"] or r["customer_email"],
               "usd": r["open_usd"], "days_late": r["days_late"], "card_tries": r["attempt_count"],
               "verdict": v["verdict"] if v else None, "why": v["why"] if v else "never checked"}
        if v and v["recheck_by"] < today.isoformat():
            row["why"], v = f"verdict expired {row['verdict']}: {row['why']}", None
        # A gap must be proven again the day it is raised.
        if v and v["verdict"] == "open_gap" and v["checked"] != today.isoformat():
            row["why"], v = f"gap last proven {verdicts[r['number']]['checked']}: {row['why']}", None
        res["check" if not v else "open_gap" if v["verdict"] == "open_gap" else "leave"].append(row)
    for k in ("open_gap", "check", "leave"):
        res[k].sort(key=lambda x: -x["usd"])
    res["small"]["usd"] = round(res["small"]["usd"], 2)
    return res


def main():
    today = dt.datetime.now(ZoneInfo(_owner_settings.time_zone())).date()
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=str(VAULT / f"x_System/Assistant/logs/cfo-daily/snapshot-{today}.json"))
    ap.add_argument("--verdicts", default=str(HERE.parent / "state/verdicts.jsonl"))
    ap.add_argument("--min-usd", type=float, default=1000)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        res = rank(json.loads(Path(a.snapshot).read_text()), load_verdicts(a.verdicts), today, a.min_usd)
    except (RuntimeError, ValueError, OSError) as e:
        print("HOLD:", e, file=sys.stderr)
        return 3
    if a.json:
        print(json.dumps(res, indent=1))
        return 0
    for k, title in (("open_gap", "BRING TO OWNER"), ("check", "CHECK FIRST (no fresh verdict)"), ("leave", "LEAVE ALONE")):
        print(f"\n{title}: {len(res[k])}, ${sum(x['usd'] for x in res[k]):,.2f}")
        for x in res[k]:
            print(f"  ${x['usd']:>11,.2f} {x['days_late']:>4}d  {x['customer']} [{x['invoice']}] {x['why']}")
    print(f"\nUnder ${a.min_usd:,.0f} each: {res['small']['count']}, ${res['small']['usd']:,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
