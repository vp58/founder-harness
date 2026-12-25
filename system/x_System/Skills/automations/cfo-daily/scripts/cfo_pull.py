#!/usr/bin/env python3
"""YourCompany CFO snapshot. READ ONLY: every source is a GET, a SELECT or a search.

Scope: only the legal entity the owner designates for this report.
Include products, payment accounts and accounting classes only when they belong to that entity.
Never include the owner's personal
money or any other entity.

Never calls a payment provider. Billing data comes from the company warehouse copy,
books from QuickBooks (qbo_read), recurring revenue from ChartMogul, deals from HubSpot.

  cfo_pull.py [--out FILE]     writes the snapshot JSON, prints a short summary
Exit 0 all core sources read, 3 a core source failed (named in coverage; do not rank on it).
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse, base64, concurrent.futures as cf, datetime as dt, json, subprocess, sys
import urllib.parse, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
sys.path[:0] = [str(HERE), str(VAULT / "x_System/Skills/utilities/api/quickbooks-api/scripts")]
from warehouse import query  # noqa: E402

ET = ZoneInfo(_owner_settings.time_zone())
TODAY = dt.datetime.now(ET).date()
MAX_SYNC_AGE_H = 26
CORE = {"invoices", "books"}
ENTITY = {
    "name": "YourCompany Inc.",
    "books": "Configured QuickBooks company file (realm <QBO_REALM_ID>): applicable bank "
             "and treasury accounts, corporate cards and accounting classes for the designated entity",
    "billing": {"yourcompany": "YourCompany payment account, if configured in warehouse STRIPE_V3",
                "dash": "YourProduct payment account; plans and paid credits from warehouse PRODUCT_PROD wallet tables. "
                        "Report actual collections only from a verified billing sync"},
    "out_of_scope": "Owner's personal accounts, taxes and cards; any other company",
}

# One row per invoice: the newest synced version wins.
INVOICES = """
with i as (
  select id, number, customer, customer_name, customer_email, collection_method, status, currency,
         amount_remaining/100.0 as open_usd, attempt_count, created, due_date, subscription,
         hosted_invoice_url, billing_reason
  from STRIPE_V3.INVOICES
  where created >= dateadd('month', -18, current_date)
  qualify row_number() over (partition by id order by _sdc_batched_at desc, _sdc_sequence desc) = 1)
select * from i where status = 'open' and open_usd > 0 order by open_usd desc
"""
FRESH = "select max(_sdc_batched_at) as synced from STRIPE_V3.INVOICES"
SUBS = """
with s as (
  select * from STRIPE_V3.SUBSCRIPTIONS
  qualify row_number() over (partition by id order by _sdc_batched_at desc, _sdc_sequence desc) = 1)
select id, customer, status, cancel_at_period_end, current_period_end, canceled_at, cancel_at, collection_method
from s where status in ('active','past_due','unpaid')
  and (cancel_at_period_end or cancel_at is not null or status <> 'active')
"""


def secret(name):
    out = subprocess.run([str(VAULT / "x_System/Scripts/get-secret.sh"), name], capture_output=True,
                         text=True, timeout=20, stdin=subprocess.DEVNULL).stdout.strip()
    if not out:
        raise RuntimeError(f"{name} could not be read")
    return out


def day(v):
    if v in (None, ""):
        return None
    if isinstance(v, (int, float)):
        return dt.datetime.fromtimestamp(v, ET).date()
    return dt.datetime.fromisoformat(str(v).replace("Z", "+00:00")).date()


def invoices():
    synced = dt.datetime.fromisoformat(str(query(FRESH)[0]["synced"]).replace("Z", "+00:00"))
    if synced.tzinfo is None:
        synced = synced.replace(tzinfo=dt.timezone.utc)
    age = (dt.datetime.now(dt.timezone.utc) - synced).total_seconds() / 3600
    if age > MAX_SYNC_AGE_H:
        raise RuntimeError(f"billing copy is {age:.0f} hours old, cap {MAX_SYNC_AGE_H}")
    rows = query(INVOICES)
    for r in rows:
        due = day(r["due_date"]) or day(r["created"])
        r["days_late"] = (TODAY - due).days
        r["due"] = due.isoformat()
    return {"synced": synced.isoformat(), "open": rows}


def subscriptions():
    return query(SUBS)


def books():
    import qbo_read as q

    def rows(sql):
        r = q.qbo_query(sql).get("QueryResponse", {})
        return next((v for v in r.values() if isinstance(v, list)), [])
    acc = rows("SELECT * FROM Account WHERE Active = true MAXRESULTS 1000")
    if not acc:
        raise RuntimeError("QuickBooks returned no accounts")
    pick = lambda t: {a["Name"]: a["CurrentBalance"] for a in acc
                      if a["AccountType"] == t and abs(a.get("CurrentBalance", 0)) > 1}
    slim = lambda b, who: {"id": b["Id"], "name": b[who]["name"], "number": b.get("DocNumber"),
                           "date": b["TxnDate"], "due": b.get("DueDate"), "open_usd": b["Balance"]}
    return {"bank": pick("Bank"), "cards": pick("Credit Card"),
            "bills": [slim(b, "VendorRef") for b in rows("SELECT * FROM Bill WHERE Balance > '0' MAXRESULTS 1000")],
            "receivables": [slim(b, "CustomerRef") for b in rows("SELECT * FROM Invoice WHERE Balance > '0' MAXRESULTS 1000")]}


def recurring():
    head = {"Authorization": "Basic " + base64.b64encode((secret("chartmogul-api-key") + ":").encode()).decode()}

    def get(path, **a):
        u = "https://api.chartmogul.com/v1" + path + "?" + urllib.parse.urlencode(a)
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=head), timeout=40))
    start = (TODAY.replace(day=1) - dt.timedelta(days=150)).replace(day=1)
    months = get("/metrics/mrr", **{"start-date": start, "end-date": TODAY, "interval": "month"})["entries"]
    late, cursor = [], None
    while True:
        r = get("/customers", status="Past_Due", per_page=200, **({"cursor": cursor} if cursor else {}))
        late += r["entries"]
        cursor = r.get("cursor")
        if not r.get("has_more") or not cursor:
            break
    return {"months": [{k: (v / 100 if k.startswith("mrr") and v else v) for k, v in m.items()} for m in months],
            "past_due": [{"name": c["name"], "company": c.get("company"), "external_id": c.get("external_id"),
                          "mrr_usd": c["mrr"] / 100, "arr_usd": c["arr"] / 100} for c in late]}


def dash():
    """YourProduct plans and paid credit purchases. Credit totals are separate from cash collections."""
    plans = query("""
with w as (select * from PRODUCT_PROD.WALLET_SETTINGS
  qualify row_number() over (partition by workspace_id order by _sdc_batched_at desc, _sdc_sequence desc) = 1)
select plan_name, plan_interval, count(*) as workspaces, sum(iff(auto_recharge_enabled, 1, 0)) as auto_recharge,
       max(_sdc_batched_at) as synced
from w where plan_name is not null group by 1, 2 order by 3 desc""")
    bought = query("""
select entry_type, count(*) as entries, sum(credits) as credits from PRODUCT_PROD.WALLET_LEDGER
where stripe_event_id is not null and created_at >= dateadd('day', -30, current_date) group by 1 order by 2 desc""")
    return {"paid_plans": plans, "paid_credits_30d": bought,
            "dollars": "not available from the credit ledger"}


def renewals():
    p = subprocess.run([sys.executable, str(VAULT / "x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py"),
                        "--format", "json", "open", "--pipeline", "YourCompany - Renewals"],
                       capture_output=True, text=True, timeout=100)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout)[-300:])
    return json.loads(p.stdout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(VAULT / f"x_System/Assistant/logs/cfo-daily/snapshot-{TODAY}.json"))
    a = ap.parse_args()
    snap = {"pulled_at": dt.datetime.now(ET).isoformat(), "entity": ENTITY, "coverage": {}}
    jobs = {"invoices": invoices, "subscriptions": subscriptions, "books": books,
            "recurring": recurring, "renewals": renewals, "dash": dash}
    with cf.ThreadPoolExecutor(len(jobs)) as ex:
        futs = {ex.submit(f): n for n, f in jobs.items()}
        for f in cf.as_completed(futs):
            n = futs[f]
            try:
                snap[n] = f.result()
                snap["coverage"][n] = "read"
            except Exception as e:  # noqa: BLE001
                snap["coverage"][n] = f"UNCHECKED: {type(e).__name__}: {str(e)[:300]}"
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(snap, indent=1, default=str))
    print(json.dumps(snap["coverage"], indent=1))
    print("snapshot:", out)
    return 3 if any(snap["coverage"][c] != "read" for c in CORE) else 0


if __name__ == "__main__":
    raise SystemExit(main())
