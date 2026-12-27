#!/usr/bin/env python3
"""Books clean-up list. READ ONLY in QuickBooks: re-reads every record behind an open item.

Each line of state/books-cleanup.jsonl is one mistake in the YourCompany Inc. books, with the
QuickBooks records behind it (`watch`) and how they looked when found (`seen`).

  books_cleanup.py check          compare every open item with live QuickBooks, print JSON
  books_cleanup.py seed <id>      record how the item's records look now (only when adding an item)

Results: changed (someone touched it: open the record and judge if the fix is right), unchanged,
read_it (no single record to watch), unchecked (the read failed: never treat as unchanged or fixed).
A change is a clue, not proof. The agent closes an item only after reading the record itself.
Exit 0 all read, 3 at least one item unchecked.
"""
import concurrent.futures as cf, json, sys
from pathlib import Path

LIST = Path(__file__).resolve().parents[1] / "state" / "books-cleanup.jsonl"
QBO = "__HARNESS_HOME__/x_System/Skills/utilities/api/quickbooks-api/scripts"
OPEN = ("open", "asked")


def load(path=LIST):
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x.strip()]


def shape(rec):
    """The parts of a record a bookkeeping fix would change."""
    out = {k: rec[k] for k in ("Name", "CurrentBalance", "Active", "TxnDate", "TotalAmt") if k in rec}
    lines = []
    for l in rec.get("Line", []):
        d = l.get(l.get("DetailType", ""), {}) or {}
        ref = d.get("AccountRef") or d.get("ItemRef") or {}
        lines.append([l.get("Amount"), ref.get("name", ""), (d.get("ClassRef") or {}).get("name", "")])
    if lines:
        out["lines"] = lines
    return out


def read(watch, query):
    """watch: {"entity": "Purchase", "where": "Id = '1'"}. Returns the shapes, sorted."""
    rows = query(f"SELECT * FROM {watch['entity']} WHERE {watch['where']} MAXRESULTS 200")
    rows = rows["QueryResponse"].get(watch["entity"], [])
    return sorted((shape(r) for r in rows), key=lambda r: json.dumps(r, sort_keys=True))


def judge(item, query):
    if not item.get("watch"):
        return {"result": "read_it"}
    try:
        now = [read(w, query) for w in item["watch"]]
    except Exception as e:  # any failed read is unchecked, never unchanged
        return {"result": "unchecked", "error": f"{type(e).__name__}: {str(e)[:160]}"}
    if now == item["seen"]:
        return {"result": "unchanged"}
    return {"result": "changed", "was": item["seen"], "now": now}


def live():
    sys.path.insert(0, QBO)
    import qbo_read
    qbo_read.access()
    return qbo_read.qbo_query


def check(items, query):
    todo = [i for i in items if i["status"] in OPEN]
    with cf.ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda i: judge(i, query), todo))
    return [{"id": i["id"], "what": i["what"], "usd": i["usd"], "status": i["status"], **r} for i, r in zip(todo, res)]


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    items = load()
    if cmd == "seed":
        query = live()
        hit = [i for i in items if i["id"] in sys.argv[2:]]
        for i in hit:
            i["seen"] = [read(w, query) for w in i.get("watch", [])]
        LIST.write_text("".join(json.dumps(i) + "\n" for i in items))
        print("seeded", [i["id"] for i in hit])
        return 0
    if cmd != "check":
        print(__doc__)
        return 2
    out = check(items, live())
    print(json.dumps({"open": len(out), "items": out}, indent=1))
    return 3 if any(o["result"] == "unchecked" for o in out) else 0


if __name__ == "__main__":
    raise SystemExit(main())
