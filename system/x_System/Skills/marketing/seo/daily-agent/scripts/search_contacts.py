#!/usr/bin/env python3
"""HubSpot organic search contacts, on the same count as Owner's dashboard (read only).

Counting only trial signups underreports organic demand compared with the HubSpot
chart "Contacts by Organic Search Traffic Source Weekly". leads.py only sees
people who opened a trial and carry the sales-eligible flag, so it misses demo requests,
including buyers who convert into paying customers.

What matters is a buyer who raised a hand, however they did it. 

YourCompany and YourProduct are never added together (keep YourProduct and YourCompany contacts clearly
separate). Every contact has ONE home product, and every count, comparison and list is per product:
  1. What they asked for on arrival decides: a YourCompany demo or trial, or a YourProduct sign-up. So a person who
     lands on company.example and signs up for YourProduct is a YourProduct contact.
  2. Asked for both, or for neither: the first page decides. People in both are named once, on their own line.
  3. A YourProduct sign-up more than 7 days after arrival never moves an older YourCompany contact, so past weeks hold.
  4. site-b visitors who asked for neither belong to neither product and are counted apart.
Inside its product each contact is then classed:
  customer       its email domain, or an account this person joined, was an active YourCompany account BEFORE the
                 contact appeared. A customer's employee who signs up for YourProduct is in the YourProduct block, named as this.
  product_customer  joined a YourProduct workspace that already paid
  app            first touch was the YourCompany app itself, so no marketing page earned it
  prospect       everyone else
A demo request carries its deal stage, amount and whether anyone at YourCompany has touched it.
Weeks run Monday to Sunday, New York time, complete weeks only, to match the dashboard.

Every counted contact is listed, not only the demo requests (avoiding reports where a page labeled "every search
contact" omits most of them). Each row shows where the person came from and what became of them, and the
current unfinished week gets its own table. markdown() refuses to write a list shorter than its count.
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
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import leads

NY = ZoneInfo(_owner_settings.time_zone())
FORM = "RevenueHero"  # the Contact Sales form name on every page
PROPS = ["createdate", "email", "firstname", "lastname", "hs_analytics_first_url", "first_conversion_event_name",
         "recent_conversion_event_name", "hs_object_source_detail_1", "hs_email_domain", "message",
         "hs_analytics_source_data_1", "hs_analytics_source_data_2", "num_associated_deals", "product_first_interaction_at",
         "first_conversion_date"]
PRODUCT = {"ps": "YourCompany", "dash": "YourProduct", "site-b": "site-b"}
CLASS = {"prospect": "Prospect", "customer": "Existing YourCompany customer",
         "product_customer": "Joined a paying YourProduct team", "app": "App login, no marketing page"}
YOURPRODUCT = re.compile(r"\bYourProduct\b")  # match whole product name, not substrings in unrelated page titles
ARRIVAL_DAYS = 7
SEARCH, AI = "ORGANIC_SEARCH", "AI_REFERRALS"
RECORD = "https://app.hubspot.com/contacts/YOUR_PORTAL_ID/record/0-1/"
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


def _filters(start: dt.date, end: dt.date, source: str = SEARCH) -> list[dict]:
    ms = lambda x: str(int(dt.datetime(x.year, x.month, x.day, tzinfo=NY).timestamp() * 1000))  # noqa: E731
    return [{"propertyName": "hs_analytics_source", "operator": "EQ", "value": source},
            {"propertyName": "createdate", "operator": "GTE", "value": ms(start)},
            {"propertyName": "createdate", "operator": "LT", "value": ms(end + dt.timedelta(days=1))}]


def month_windows(month: str) -> dict[str, tuple[dt.date, dt.date]]:
    """A calendar month, the month before and the same month a year ago, for the monthly report."""
    def span(y, m):
        a = dt.date(y, m, 1)
        return a, (a + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    y, m = map(int, month.split("-"))
    return {"current": span(y, m), "prior": span(y - (m == 1), m - 1 or 12), "year_ago": span(y - 1, m)}


def fetch(start: dt.date, end: dt.date, source: str = SEARCH) -> list[dict]:
    out, after = [], None
    while True:
        body = {"filterGroups": [{"filters": _filters(start, end, source)}], "properties": PROPS, "limit": 200}
        if after:
            body["after"] = after
        d = api("/crm/v3/objects/contacts/search", body)
        out += [{"id": r["id"], **r["properties"]} for r in d["results"]]
        after = d.get("paging", {}).get("next", {}).get("after")
        if not after:
            return out


def is_demo(c: dict) -> bool:
    return any(FORM in (c.get(k) or "") for k in ("first_conversion_event_name", "recent_conversion_event_name"))


def members_sql(emails: list[str]) -> str:
    """Every YourCompany account each person created or joined."""
    vals = ",".join("'" + e.replace("'", "''") + "'" for e in emails)
    day = lambda col: f"to_char(convert_timezone('America/New_York',{col}),'YYYY-MM-DD')"  # noqa: E731
    return f"""
select lower(u.primary_email) email, o.name account, o.account_status status, o.subscription_status sub,
  o.num_checklists_total runs, coalesce(lower(o.creator_email)=lower(u.primary_email), false) own,
  {day('x.created_at')} joined, {day('o.created_at')} created
from analytics.dim_users u
join analytics.stg_yourcompany__organization_memberships x on x.user_id=u.user_id and x.deleted_at is null
join analytics.dim_organizations o on o.organization_id=x.organization_id
where lower(u.primary_email) in ({vals})
order by o.created_at"""


def dash_sql(emails: list[str]) -> str:
    """Each person's YourProduct login, workspace and first payment, from YourProduct's own database."""
    vals = ",".join("'" + e.replace("'", "''") + "'" for e in emails)
    day = lambda col: f"to_char(convert_timezone('America/New_York',{col}),'YYYY-MM-DD')"  # noqa: E731
    db = "yourcompany.yourproduct_prod"
    return f"""
with paid as (
  select workspace_id, min(created_at) since from {db}.wallet_ledger
  where entry_type in ('purchase','auto_recharge') and stripe_ref is not null group by 1)
select lower(u.email) email, {day('min(u.createdat)')} signed_up, {day('min(m.createdat)')} joined,
  {day('min(p.since)')} paid_since, max(iff(lower(w.created_by_email)=lower(u.email),1,0)) own
from {db}."USER" u
left join {db}.member m on m.userid=u.id and m._sdc_deleted_at is null
left join {db}.workspaces w on w.id=m.organizationid
left join paid p on p.workspace_id=w.id
where lower(u.email) in ({vals}) group by 1"""


def joined_account(c: dict) -> dict | None:
    """An account someone else created before this contact appeared, still active or behind on payment."""
    return next((a for a in c.get("accounts", []) if not a["own"] and a["created"] < c["day"]
                 and a["sub"] in ("active", "past_due")), None)


def first_page(c: dict) -> str:
    """App addresses can hold invite tokens and record names, so keep only their first path part."""
    url = leads.clean(c.get("hs_analytics_first_url"))
    m = re.match(r"(https?://([^/]+)/[^/]*)", url)
    return m[1] if m and m[2].startswith("app.") else url


def outcome(c: dict) -> str:
    """What became of this person, from the CRM and the product, never guessed."""
    out = ["asked for a demo"] if c["demo"] else []
    d = c.get("dash") or {}
    if c["product"] == "dash" or d:
        out.append("signed up for YourProduct" if d or asked_dash(c) else "no YourProduct signup found")
        if d.get("joined"):
            out.append("set up a workspace" if d["own"] else "joined a teammate's workspace")
        elif d or asked_dash(c):
            out.append("never set up a workspace")
        if c.get("product_first_interaction_at"):
            out.append("has used it")
        if d.get("paid_since"):
            out.append(f"paying for YourProduct since {d['paid_since']}")
    joined = joined_account(c)
    for a in c.get("accounts", []):
        auto = re.search(r"['\u2019]s Organization$", a["account"] or "")  # named after an email handle
        name = "" if auto else f" ({a['account']})"
        if a["own"]:
            state = {"active": "now paying" if a["status"] == "Customer" else "active, not paying",
                     "trialing": "still running", "canceled": "ended"}.get(a["sub"], a["sub"] or "status unknown")
            out.append(f"started a trial {a['created']}{name}, {state}, workflow runs: {a['runs'] or 0}")
        elif a is joined:
            out.append(f"joined existing account {a['account']}")
    if c["class"] == "customer" and not joined:
        out.append(f"email domain matches existing account {c.get('employer')}")
    if c.get("deal"):
        out.append("deal: " + c["deal"]["stage"] + (f" ${c['deal']['amount']:,.0f}" if c["deal"]["amount"] else ""))
    return "; ".join(out) or "no signup or deal found"


def _host(c: dict) -> str:
    return (re.match(r"https?://([^/?#]+)", c.get("hs_analytics_first_url") or "") or ["", ""])[1]


def _on_arrival(c: dict, day: str | None) -> bool:
    return not day or (dt.date.fromisoformat(day[:10]) - dt.date.fromisoformat(c["day"])).days <= ARRIVAL_DAYS


def asked_dash(c: dict) -> bool:
    """Signed up for YourProduct when they arrived, not months later."""
    d = c.get("dash") or {}
    return bool(YOURPRODUCT.search(c.get("hs_object_source_detail_1") or "")
                or (YOURPRODUCT.search(c.get("first_conversion_event_name") or "") and FORM not in c["first_conversion_event_name"]
                    and _on_arrival(c, c.get("first_conversion_date")))
                or (d.get("signed_up") and _on_arrival(c, d["signed_up"])))


def asked_ps(c: dict) -> bool:
    return is_demo(c) or any(a["own"] and _on_arrival(c, a["created"]) for a in c.get("accounts", []))


def product(c: dict) -> str:
    """The one product this contact counts for. See the rule at the top of this file."""
    d, p = asked_dash(c), asked_ps(c)
    if d != p:
        return "product" if d else "ps"
    return "dash" if "yourproduct" in _host(c) else "site-b" if "site-b" in _host(c) else "ps"


def in_both(c: dict) -> bool:
    return bool((asked_dash(c) or c.get("dash")) and (asked_ps(c) or c["class"] == "customer"
                                                      or any(a["own"] for a in c.get("accounts", []))))


def classify(c: dict, accounts: dict[str, dict]) -> str:
    acct = accounts.get(c.get("hs_email_domain") or "")
    if (acct and acct["since"] < c["day"]) or joined_account(c):
        return "customer"
    d = c.get("dash") or {}
    if d.get("paid_since") and not d["own"] and d["paid_since"] < d["joined"]:
        return "product_customer"
    if is_demo(c):
        return "prospect"  # a hand raised outranks where the first touch happened
    if _host(c).endswith(".company.example") and _host(c) != "company.example":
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


def summarize(rows: list[dict]) -> dict:
    """Counts per product. There is no combined figure here on purpose."""
    out = {}
    for k in PRODUCT:
        r = [x for x in rows if x["product"] == k]
        out[k] = {"contacts": len(r), "by_class": dict(Counter(x["class"] for x in r))}
        if k == "ps":
            out[k]["demos"] = sum(x["demo"] and x["class"] == "prospect" for x in r)
        if k == "dash":
            d = [x.get("dash") or {} for x in r]
            out[k].update(workspace=sum(bool(x.get("joined")) for x in d), paying=sum(bool(x.get("paid_since")) for x in d),
                          used=sum(bool(x.get("product_first_interaction_at")) for x in r))
    return out


def trace(today: dt.date, source: str = SEARCH, w: dict | None = None) -> dict:
    """source AI traces people an AI assistant sent; the default stays the dashboard's search count.
    w replaces the four-week windows, for example month_windows(); it then has no unfinished week."""
    last, open_week = (min(today, w["current"][1]), False) if w else (today, True)
    w = w or windows(today)
    with ThreadPoolExecutor(2) as ex:
        new, year = ex.map(lambda ab: fetch(*ab, source), ((w["prior"][0], last), w["year_ago"]))
    rows = new + year
    for r in rows:
        r["day"] = dt.datetime.fromisoformat(r["createdate"].replace("Z", "+00:00")).astimezone(NY).date().isoformat()
    domains = sorted({r["hs_email_domain"] for r in rows if r.get("hs_email_domain") and not leads.is_shared_mail(r["hs_email_domain"])})
    emails = sorted({r["email"].lower() for r in rows if r.get("email")})
    ask = lambda sql, keys: leads.query(sql(keys)) if keys else []  # noqa: E731
    with ThreadPoolExecutor(3) as ex:
        a, m, d = (ex.submit(ask, f, k) for f, k in ((leads.accounts_sql, domains), (members_sql, emails), (dash_sql, emails)))
        accounts, members, dash = {x["domain"]: x for x in a.result()}, m.result(), {x["email"]: x for x in d.result()}
    accts: dict[str, list[dict]] = {}
    for a in members:
        accts.setdefault(a["email"], []).append(a)
    stages = {s["id"]: s["label"] for p in api("/crm/v3/pipelines/deals")["results"] for s in p["stages"]}
    for r in rows:
        mail = (r.get("email") or "").lower()
        r["accounts"], r["dash"] = accts.get(mail, []), dash.get(mail)
        r["demo"], r["product"], r["class"] = is_demo(r), product(r), classify(r, accounts)
        r["employer"] = (accounts.get(r.get("hs_email_domain") or "") or {}).get("account")
    span = lambda k: [r for r in rows if str(w[k][0]) <= r["day"] <= str(w[k][1])]  # noqa: E731
    cur, old, ago = span("current"), span("prior"), span("year_ago")
    part = [r for r in new if r["day"] > str(w["current"][1])]
    demos = []
    for r in cur + part:
        if r["demo"] or int(r.get("num_associated_deals") or 0):
            r.update(deal_for(r, stages))
    for r in cur:
        if r["demo"] and r["class"] == "prospect" and r["product"] == "ps":
            acct = accounts.get(r.get("hs_email_domain") or "")
            demos.append({"id": r["id"], "day": r["day"], "domain": r.get("hs_email_domain"),
                          "person": leads.person_name(f"{r.get('firstname') or ''} {r.get('lastname') or ''}"),
                          "landing": leads.clean(r.get("hs_analytics_first_url")), "wants": (r.get("message") or "")[:160],
                          "paying_since": acct["since"] if acct else None, "deal": r["deal"], "touched": r["touched"]})
    monday = lambda r: str(dt.date.fromisoformat(r["day"]) - dt.timedelta(days=dt.date.fromisoformat(r["day"]).weekday()))  # noqa: E731
    listed = lambda s: [{"id": r["id"], "day": r["day"], "domain": r.get("hs_email_domain"),  # noqa: E731
                         "person": leads.person_name(f"{r.get('firstname') or ''} {r.get('lastname') or ''}"),
                         "engine": (r.get("hs_analytics_source_data_1") or "") if source == AI else
                         (r.get("hs_analytics_source_data_2") or "").title(), "landing": first_page(r),
                         "product": r["product"], "both": in_both(r), "class": r["class"], "outcome": outcome(r),
                         "dash_paid_since": (r.get("dash") or {}).get("paid_since")}
                        for r in sorted(s, key=lambda r: r["createdate"])]
    return {"contacts": listed(cur),
            "partial": {"open": open_week, "by_product": summarize(part), "contacts_list": listed(part), "to": str(today),
                        "from": str(w["current"][1] + dt.timedelta(days=1)),
                        "read_at": dt.datetime.now(NY).strftime("%Y-%m-%d %-I:%M %p ET")},
            "window": {k: [str(a), str(b)] for k, (a, b) in w.items()},
            "weekly": {k: dict(sorted(Counter(monday(r) for r in cur + old if r["product"] == k).items())) for k in PRODUCT},
            "current": summarize(cur), "prior": summarize(old), "year_ago": summarize(ago),
            "hubspot_chart": {"current": len(cur), "prior": len(old), "year_ago": len(ago), "partial": len(part)},
            "demos": sorted(demos, key=lambda x: x["day"])}


def demo_line(d: dict) -> str:
    deal = d["deal"]
    state = f"paying since {d['paying_since']}" if d["paying_since"] else \
        (deal["stage"] + (f", ${deal['amount']:,.0f}" if deal["amount"] else "")) if deal else \
        ("no deal yet" if d["touched"] else "NO REPLY ON RECORD: HubSpot shows no owner, deal, meeting or sales email")
    return f"- **[{d['domain']}]({RECORD}{d['id']})** ({d['day']}): {state}"


def _n(n: int, one: str, many: str) -> str:
    return f"{n or 'None'} {one if n == 1 else many}"


def _week(part: dict, t: dict) -> str:
    """Empty for a finished calendar month, which has no unfinished week."""
    if t["partial"]["to"] < t["partial"]["from"] or not t["partial"]["open"]:
        return ""
    asked = f", {part['demos']} asked for a demo" if "demos" in part else ""
    return f" This week so far: {part['contacts']} new{asked}."


def _against(k: str, field: str, t: dict) -> str:
    """The two comparisons for one product. YourProduct has no year-ago figure until it has a year of its own."""
    y = t["year_ago"][k]
    out = f"against {t['prior'][k][field]} before"
    return out + (f" and {y[field]} a year ago" if y["contacts"] else "")


def _yourco_line(name: str, t: dict) -> list[str]:
    c, part = t["current"]["ps"], t["partial"]["by_product"]["ps"]
    demo_ids = {d["id"] for d in t["demos"]}
    out = [f"- **{name}:** {c['contacts']} new contacts, {_against('ps', 'contacts', t)}. {c['demos']} asked for a demo, "
           f"{_against('ps', 'demos', t)}. "
           + _n(c["by_class"].get("customer", 0), "works", "work") + " at existing customers." + _week(part, t)]
    out += ["  " + demo_line(d) for d in t["demos"]]
    return out + [f"  - **[{x['domain']}]({RECORD}{x['id']})** ({x['day']}): trial, now paying" for x in t["contacts"]
                  if x["product"] == "ps" and x["class"] == "prospect" and "now paying" in x["outcome"] and x["id"] not in demo_ids]


def _dash_line(name: str, t: dict) -> list[str]:
    c, p, part = t["current"]["dash"], t["prior"]["dash"], t["partial"]["by_product"]["dash"]
    cust, team = c["by_class"].get("customer", 0), c["by_class"].get("product_customer", 0)
    out = [f"- **{name}:** {c['contacts']} new contacts, {_against('dash', 'contacts', t)}. {c['workspace']} got into a YourProduct "
           f"workspace, against {p['workspace']}. {c['used']} used YourProduct, against {p['used']}. {c['paying']} now paying, against "
           f"{p['paying']}. " + _n(cust, "works", "work") + " at existing YourCompany customers."
           + (f" {team} joined a YourProduct team that already paid." if team else "")
           + _week(part, t)]
    return out + [f"  - **[{x['domain']}]({RECORD}{x['id']})** ({x['day']}): paying for YourProduct since {x['dash_paid_since']}"
                  for x in t["contacts"] if x["product"] == "dash" and x["dash_paid_since"]]


def post_lines(search: dict | None, ai: dict | None) -> str:
    """People, in two blocks that never share a total: YourCompany first, YourProduct second."""
    got = [(n, t) for n, t in (("From search", search), ("From AI assistants", ai)) if t]
    lost = [f"- **{n}:** I could not read these from HubSpot today." for n, t in
            (("From search", search), ("From AI assistants", ai)) if not t]
    if not got:
        return "\n".join(["**People**", *lost])
    a, b = got[0][1]["window"]["current"]
    out = [f"New contacts in HubSpot, {a} to {b}, against the period just before it. Each person counts once, under one product.", ""]
    for title, line in (("**YourCompany**", _yourco_line), ("**YourProduct**", _dash_line)):
        out += [title] + [x for n, t in got for x in line(n, t)] + lost + [""]
    if not any(t["year_ago"]["dash"]["contacts"] for _, t in got):
        out[-1:] = ["- No year-ago figure: nobody signed up for YourProduct then.", ""]
    both = [x for _, t in got for x in t["contacts"] if x["both"]]
    out.append("**In both products:** " + (", ".join(
        f"[{x['domain']}]({RECORD}{x['id']}) (counted under {PRODUCT[x['product']]})" for x in both) or "nobody") + ".")
    n = sum(t["current"]["site-b"]["contacts"] for _, t in got)
    if n:
        out.append(f"**Neither product:** {n} came through site-b and asked for neither.")
    return "\n".join(out)


def mixed(text: str, *traces: dict | None) -> list[str]:
    """Every place a report adds YourCompany and YourProduct together. Empty means the report is clean."""
    traces = [t for t in traces if t]
    bad = []
    periods = lambda t: {**{k: t[k] for k in ("current", "prior", "year_ago")}, "partial": t["partial"]["by_product"]}  # noqa: E731
    own = {v["contacts"] for t in traces for s in periods(t).values() for v in s.values()}
    whole = {n for t in traces for n in t["hubspot_chart"].values()} - own
    for line in text.splitlines():
        plain = re.sub(r"\]\([^)]*\)|https?://\S+|\d{4}-\d{2}-\d{2}|\$[\d,.]+", " ", line)
        for part in re.split(r"(?<=[.;])\s", plain):
            hit = {int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", part) if x.strip(",")} & whole
            if hit and re.search(r"\bcontacts?\b|\bpeople\b", part, re.I):
                bad.append(f"adds YourCompany and YourProduct together ({', '.join(map(str, sorted(hit)))}): {part.strip()[:140]}")
        if re.search(r"belongs? to yourproduct", plain, re.I):
            bad.append(f"says \"belong to YourProduct\": {line[:120]}")
    if traces:
        a, b = (re.search(rf"^\W*{n}\W*$", text, re.M) for n in ("YourCompany", "YourProduct"))
        if not a or not b or a.start() > b.start():
            bad.append("needs a YourCompany block, then a YourProduct block, each under its own heading")
    return bad


def markdown(t: dict, ai: dict | None = None, single: bool = False) -> str:
    """single: one source on purpose (the monthly table), so a missing AI read is not reported as a failure."""
    total = t["hubspot_chart"]["current"]
    split = lambda k: " + ".join(f"{t[k][p]['contacts']} {n}" for p, n in PRODUCT.items() if t[k][p]["contacts"]) or "0"  # noqa: E731
    block = post_lines(t, ai)
    if single:
        block = "\n".join(x for x in block.splitlines() if "could not read" not in x)
    out = [f"# Every search contact in HubSpot, {t['window']['current'][0]} to {t['window']['current'][1]}", "",
           "## Block for the post (people lead the report)", "", block, "",
           "## How this ties to the HubSpot chart", "",
           "The dashboard chart \"Contacts by Organic Search Traffic Source Weekly\" mixes the products. Split:", ""]
    out += [f"- {n}: {t['hubspot_chart'][k]} = {split(k)}" for k, n in
            (("current", "This period"), ("prior", "Period before"), ("year_ago", "A year ago"))]
    out += [f"- {PRODUCT[k]} by week: " + ", ".join(f"{d}: {n}" for d, n in v.items()) for k, v in t["weekly"].items() if v]
    out += ["", "## YourCompany demo requests", "",
            "| Asked (ET) | Company | Person | First page | What they want | Deal | Touched |", "|---|---|---|---|---|---|---|"]
    cell = lambda v: re.sub(r"\s+", " ", str(v or "")).replace("|", "/")  # noqa: E731
    for d in t["demos"]:
        deal = f"{d['deal']['stage']} ${d['deal']['amount']:,.0f}" if d["deal"] else "none"
        out.append(f"| {d['day']} | [{cell(d['domain'])}]({RECORD}{d['id']}) | {cell(d['person'])} | {d['landing']} | "
                   f"{cell(d['wants'])} | {deal} | {'yes' if d['touched'] else 'NO'} |")
    p = t["partial"]
    part_n = sum(v["contacts"] for v in p["by_product"].values())
    for n, rows in ((total, t["contacts"]), (part_n, p["contacts_list"])):
        if n != len(rows):
            raise RuntimeError(f"search contact list holds {len(rows)} of {n} counted contacts")
    out += ["", "Google does not share what each person typed.", "", *tables(t["contacts"], t["current"], "Search engine")]
    if part_n:
        out += [f"# This week so far, {p['from']} to {p['to']} (not in the counts above), read {p['read_at']}", "",
                *tables(p["contacts_list"], p["by_product"], "Search engine")]
    return "\n".join(out) + "\n"


def tables(rows: list[dict], counts: dict, via: str) -> list[str]:
    """One table per product. Refuses a list that does not match its count."""
    cell = lambda v: re.sub(r"\s+", " ", str(v or "")).replace("|", "/")  # noqa: E731
    out = []
    for k, name in PRODUCT.items():
        mine = [c for c in rows if c["product"] == k]
        if len(mine) != counts[k]["contacts"]:
            raise RuntimeError(f"{name} list holds {len(mine)} of {counts[k]['contacts']} counted contacts")
        if mine:
            types = ", ".join(f"{CLASS[c]} {n}" for c, n in Counter(c["class"] for c in mine).most_common())
            out += [f"## {name}: all {len(mine)} contacts", "", f"By type: {types}.", "",
                    f"| Arrived (ET) | Company or email domain | Person | {via} | First page | Type | What happened |",
                    "|---|---|---|---|---|---|---|"]
            out += [f"| {c['day']} | [{cell(c['domain'])}]({RECORD}{c['id']}) | {cell(c['person'])} | {cell(c['engine'])} | "
                    f"{c['landing']} | {CLASS[c['class']]} | {cell(c['outcome'])} |" for c in mine] + [""]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--month", help="YYYY-MM: a calendar month, for the monthly report")
    ap.add_argument("--check", type=Path, help="a report or post: exit 1 if it adds YourCompany and YourProduct together")
    a = ap.parse_args()
    if a.check:
        ps = json.loads((leads.VAULT / "x_System/Assistant/seo/daily-agent/runs" / a.date / "ps.json").read_text())
        found = mixed(a.check.read_text(), ps.get("search_contacts"), ps.get("ai_contacts"))
        if a.check.name == "discord-post.md":
            import primeindexer_weekly
            found += filter(None, [primeindexer_weekly.missing_from(dt.date.fromisoformat(a.date), a.check.read_text())])
        print("\n".join(found) or "clean: YourCompany and YourProduct are separate")
        raise SystemExit(bool(found))
    day = dt.date.fromisoformat(a.date)
    if a.month:
        print(markdown(trace(day, w=month_windows(a.month)), single=True))
    else:
        with ThreadPoolExecutor(2) as pool:
            print(markdown(*pool.map(lambda src: trace(day, src), (SEARCH, AI))))
