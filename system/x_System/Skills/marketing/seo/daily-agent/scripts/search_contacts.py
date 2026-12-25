#!/usr/bin/env python3
"""HubSpot organic search contacts, on the same count as Owner's dashboard (read only).

Reconcile organic search contact counts against the HubSpot
weekly organic search dashboard. leads.py only sees
people who opened a trial and carry the sales-eligible flag, so it can miss demo requests,
including requests that lead to paying customers.

What matters is a buyer who raised a hand, however they did it. So each contact is classed:
  product     first page on product.example or a YourProduct sign-up: YourProduct's result, not company.example's
  customer    its email domain had an active account BEFORE the contact appeared
  app         first touch was the app itself, so no marketing page earned it
  other_site  first page on a secondary site (e.g. site-b)
  prospect    everyone else
A demo request carries its deal stage, amount and whether anyone at YourCompany has touched it.
Weeks run Monday to Sunday, New York time, complete weeks only, to match the dashboard.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from collections import Counter
from zoneinfo import ZoneInfo

import leads

NY = ZoneInfo(_owner_settings.time_zone())
FORM = "RevenueHero"  # the Contact Sales form name on every page
PROPS = ["createdate", "email", "firstname", "lastname", "hs_analytics_first_url", "first_conversion_event_name",
         "recent_conversion_event_name", "hs_object_source_detail_1", "hs_email_domain", "message"]
RECORD = "https://app.hubspot.com/contacts/HUBSPOT_PORTAL_ID/record/0-1/"
_TOKEN: list[str] = []


def api(path: str, body: dict | None = None) -> dict:
    if not _TOKEN:
        tok = subprocess.run([str(leads.VAULT / "x_System/Scripts/get-secret.sh"), "hubspot-private-app-token"],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        if not tok:
            raise RuntimeError("hubspot-private-app-token unavailable")
        _TOKEN.append(tok)
    for attempt in range(5):
        req = urllib.request.Request("https://api.hubapi.com" + path,
                                     data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": f"Bearer {_TOKEN[0]}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 4:
                raise
            time.sleep(1.5)
    raise RuntimeError("unreachable")


def windows(today: dt.date) -> dict[str, tuple[dt.date, dt.date]]:
    """Four complete Monday-Sunday weeks, the four before, and the same four a year (52 weeks) ago."""
    end = today - dt.timedelta(days=today.weekday() + 1)
    d = dt.timedelta
    return {"current": (end - d(days=27), end), "prior": (end - d(days=55), end - d(days=28)),
            "year_ago": (end - d(days=27 + 364), end - d(days=364))}


def _filters(start: dt.date, end: dt.date) -> list[dict]:
    ms = lambda x: str(int(dt.datetime(x.year, x.month, x.day, tzinfo=NY).timestamp() * 1000))  # noqa: E731
    return [{"propertyName": "hs_analytics_source", "operator": "EQ", "value": "ORGANIC_SEARCH"},
            {"propertyName": "createdate", "operator": "GTE", "value": ms(start)},
            {"propertyName": "createdate", "operator": "LT", "value": ms(end + dt.timedelta(days=1))}]


def fetch(start: dt.date, end: dt.date) -> list[dict]:
    out, after = [], None
    while True:
        body = {"filterGroups": [{"filters": _filters(start, end)}], "properties": PROPS, "limit": 200}
        if after:
            body["after"] = after
        d = api("/crm/v3/objects/contacts/search", body)
        out += [{"id": r["id"], **r["properties"]} for r in d["results"]]
        after = d.get("paging", {}).get("next", {}).get("after")
        if not after:
            return out


def total(start: dt.date, end: dt.date, extra: list[dict] | None = None) -> int:
    return api("/crm/v3/objects/contacts/search",
               {"filterGroups": [{"filters": _filters(start, end) + (extra or [])}], "limit": 1})["total"]


def is_demo(c: dict) -> bool:
    return any(FORM in (c.get(k) or "") for k in ("first_conversion_event_name", "recent_conversion_event_name"))


def classify(c: dict, accounts: dict[str, dict]) -> str:
    url = c.get("hs_analytics_first_url") or ""
    host = (re.match(r"https?://([^/?#]+)", url) or ["", ""])[1]
    if "yourproduct" in host or any("YourProduct" in (c.get(k) or "") for k in ("first_conversion_event_name", "hs_object_source_detail_1")):
        return "product"
    acct = accounts.get(c.get("hs_email_domain") or "")
    if acct and acct["since"] < c["day"]:
        return "customer"
    if "site-b" in host:
        return "other_site"
    if is_demo(c):
        return "prospect"  # a hand raised outranks where the first touch happened
    if host.endswith(".company.example") and host != "company.example":
        return "app"
    return "prospect"


def deal_for(c: dict, stages: dict[str, str]) -> dict:
    """Best deal plus proof of a human touch: an owner, a meeting, a call or an email on the record."""
    d = api(f"/crm/v3/objects/contacts/{c['id']}?properties=hubspot_owner_id,notes_last_contacted"
            "&associations=deals,meetings,calls,emails")
    a = d.get("associations", {})
    touched = bool(d["properties"].get("hubspot_owner_id") or d["properties"].get("notes_last_contacted")
                   or any(a.get(k, {}).get("results") for k in ("meetings", "calls", "emails")))
    deals = []
    for i in {x["id"] for x in a.get("deals", {}).get("results", [])}:
        p = api(f"/crm/v3/objects/deals/{i}?properties=dealname,dealstage,amount")["properties"]
        deals.append({"name": p["dealname"], "stage": stages.get(p["dealstage"], p["dealstage"]),
                      "amount": float(p["amount"] or 0)})
    best = max(deals, key=lambda x: x["amount"], default=None)
    return {"deal": best, "touched": touched or bool(deals)}


def trace(today: dt.date) -> dict:
    w = windows(today)
    rows = fetch(w["prior"][0], w["current"][1])
    for r in rows:
        r["day"] = dt.datetime.fromisoformat(r["createdate"].replace("Z", "+00:00")).astimezone(NY).date().isoformat()
    domains = sorted({r["hs_email_domain"] for r in rows if r.get("hs_email_domain")} - leads.FREEMAIL)
    accounts = {a["domain"]: a for a in leads.query(leads.accounts_sql(domains))} if domains else {}
    stages = {s["id"]: s["label"] for p in api("/crm/v3/pipelines/deals")["results"] for s in p["stages"]}
    demos = []
    for r in rows:
        r["class"], r["demo"] = classify(r, accounts), is_demo(r)
        if r["day"] >= str(w["current"][0]) and r["demo"] and r["class"] == "prospect":
            acct = accounts.get(r.get("hs_email_domain") or "")
            demos.append({"id": r["id"], "day": r["day"], "domain": r.get("hs_email_domain"),
                          "person": leads.person_name(f"{r.get('firstname') or ''} {r.get('lastname') or ''}"),
                          "landing": leads.clean(r.get("hs_analytics_first_url")), "wants": (r.get("message") or "")[:160],
                          "paying_since": acct["since"] if acct else None, **deal_for(r, stages)})
    cur = [r for r in rows if r["day"] >= str(w["current"][0])]
    old = [r for r in rows if r["day"] < str(w["current"][0])]
    weeks = Counter(str(dt.date.fromisoformat(r["day"]) - dt.timedelta(days=dt.date.fromisoformat(r["day"]).weekday()))
                    for r in rows)
    summ = lambda s: {"contacts": len(s), "by_class": dict(Counter(r["class"] for r in s)),  # noqa: E731
                      "demos": sum(r["demo"] and r["class"] == "prospect" for r in s)}
    yf = [{"propertyName": "first_conversion_event_name", "operator": "CONTAINS_TOKEN", "value": FORM}]
    return {"window": {k: [str(a), str(b)] for k, (a, b) in w.items()}, "weekly": dict(sorted(weeks.items())),
            "current": summ(cur), "prior": summ(old),
            "year_ago": {"contacts": total(*w["year_ago"]), "demos": total(*w["year_ago"], yf)},
            "demos": sorted(demos, key=lambda x: x["day"])}


def post_lines(t: dict) -> str:
    c, p, y, b = t["current"], t["prior"], t["year_ago"], t["current"]["by_class"]
    out = [f"HubSpot counts {c['contacts']} contacts from Google and other search engines in the last four full weeks, "
           f"against {p['contacts']} in the four before and {y['contacts']} a year ago.",
           f"{c['demos']} of them asked for a demo, against {p['demos']} before and {y['demos']} a year ago. "
           f"{b.get('product', 0)} belong to YourProduct and {b.get('customer', 0)} work at existing customers."]
    for d in t["demos"]:
        deal = d["deal"]
        state = f"paying since {d['paying_since']}" if d["paying_since"] else \
            (deal["stage"] + (f", ${deal['amount']:,.0f}" if deal["amount"] else "")) if deal else \
            ("no deal yet" if d["touched"] else "NO REPLY ON RECORD: HubSpot shows no owner, deal, meeting or sales email")
        out.append(f"- **[{d['domain']}]({RECORD}{d['id']})** ({d['day']}): {state}")
    return "\n".join(out)


def markdown(t: dict) -> str:
    out = [f"# Every search contact in HubSpot, {t['window']['current'][0]} to {t['window']['current'][1]}", "",
           "Same count as the dashboard chart \"Contacts by Organic Search Traffic Source Weekly\".", "",
           "## Block for the post (demo requests lead the report)", "", post_lines(t), "",
           "Weekly: " + ", ".join(f"{k}: {v}" for k, v in t["weekly"].items()), "",
           "| Asked (ET) | Company | Person | First page | What they want | Deal | Touched |", "|---|---|---|---|---|---|---|"]
    cell = lambda v: re.sub(r"\s+", " ", str(v or "")).replace("|", "/")  # noqa: E731
    for d in t["demos"]:
        deal = f"{d['deal']['stage']} ${d['deal']['amount']:,.0f}" if d["deal"] else "none"
        out.append(f"| {d['day']} | [{cell(d['domain'])}]({RECORD}{d['id']}) | {cell(d['person'])} | {d['landing']} | "
                   f"{cell(d['wants'])} | {deal} | {'yes' if d['touched'] else 'NO'} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    print(markdown(trace(dt.date.fromisoformat(ap.parse_args().date))))
