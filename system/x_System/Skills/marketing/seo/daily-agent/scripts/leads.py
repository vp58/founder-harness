#!/usr/bin/env python3
"""Trace every YourCompany sales-eligible search signup to its source (read only).

Raw signup totals are misleading without context on where each lead came from.
Naive reports can count many signups that turn out to be employees of existing
customers who searched Google for the login page and created stray trial accounts.

A lead is a company we did not already serve. So each signup is classed from evidence:
  existing_account  its email domain already belongs to an older account with an active subscription
  paid_click        a Google Ads click id or paid medium, even when labelled organic
  app_login         first touch was the app itself, so no marketing page earned it
  new_company       everything else: first touch on a marketing page, no active account found

This integration requires Snowflake ANALYTICS access via the Metabase API. Likely searches come from Search Console
for the landing page; Google never ties a search to a person, so they are always "likely".
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import urllib.request
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

VAULT = Path(__file__).resolve().parents[6]
FREEMAIL = {"gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "proton.me",
            "protonmail.com", "aol.com", "live.com", "msn.com", "deleted.invalid"}
MAIL_BRAND = ("live", "hotmail", "outlook", "yahoo", "ymail", "gmx", "charter", "comcast", "verizon", "att", "sbcglobal",
              "bellsouth", "cox", "btinternet", "bigpond", "optusnet", "googlemail", "me", "mac", "mail", "zoho", "yandex")


def is_shared_mail(domain: str | None) -> bool:
    """A public mail provider or home internet company: strangers share it, so it never proves an employer.

    For example, regional webmail or ISP domains can falsely match strangers as existing customers.
    """
    d = (domain or "").lower()
    name, _, tld = d.partition(".")
    return d in FREEMAIL or (name in MAIL_BRAND and tld in ("com", "net", "ru")) or \
        (name in ("live", "hotmail", "outlook", "yahoo", "gmx") and bool(tld))
LABEL = {"new_company": "New company", "existing_account": "Existing account",
         "paid_click": "Paid ad click", "app_login": "App login, no marketing page"}


def query(sql: str) -> list[dict]:
    key = subprocess.run([str(VAULT / "x_System/Scripts/get-secret.sh"), "metabase-api-key"],
                         capture_output=True, text=True, timeout=20).stdout.strip()
    if not key:
        raise RuntimeError("metabase-api-key unavailable")
    req = urllib.request.Request(
        "https://your-service.metabaseapp.com/api/dataset",
        data=json.dumps({"database": 3, "type": "native", "native": {"query": sql}}).encode(),
        headers={"x-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=55) as resp:
        d = json.load(resp)
    if d.get("error"):
        raise RuntimeError(f"Metabase query error: {str(d['error'])[:240]}")
    cols = [c["name"].lower() for c in d["data"]["cols"]]
    return [dict(zip(cols, row)) for row in d["data"]["rows"]]


def signups_sql(start: dt.date, end: dt.date) -> str:
    return f"""
select o.organization_id id, to_char(convert_timezone('America/New_York', o.created_at),'YYYY-MM-DD') signup_date,
  o.created_at::date win_date, o.name org_name, o.company_size, o.industry,
  lower(case when o.email_domain='deleted.invalid' then o.cb_company_domain else o.email_domain end) domain,
  o.first_utm_source source, o.first_utm_medium medium, o.first_referrer_url referrer,
  o.first_landing_page_url landing, o.lead_conversion_page_url signup_page,
  to_char(convert_timezone('America/New_York', o.first_seen_at),'YYYY-MM-DD') first_seen,
  o.num_checklists_total runs, o.num_users_total users, o.account_status, o.hubspot_url,
  trim(coalesce(c.first_name,'')||' '||coalesce(c.last_name,'')) person, c.job_title
from analytics.dim_organizations o
left join analytics.stg_hubspot__contacts c on lower(c.email)=lower(o.creator_email)
where o.created_at::date between '{start}' and '{end}' and o.is_sales_eligible
  and lower(o.first_utm_source) in ('google','bing')
qualify row_number() over (partition by o.organization_id order by c.last_modified_at desc nulls last)=1
order by o.created_at"""


def accounts_sql(domains: list[str]) -> str:
    """Active accounts owned by, or substantially staffed from, each domain.

    Being a stray guest in someone else's account is not enough: 5+ members and 20%+ of them.
    """
    vals = ",".join("'" + d.replace("'", "''") + "'" for d in domains)
    return f"""
with m as (
  select u.primary_email_domain domain, x.organization_id, count(distinct u.user_id) n
  from analytics.dim_users u
  join analytics.stg_yourcompany__organization_memberships x on x.user_id=u.user_id and x.deleted_at is null
  where u.primary_email_domain in ({vals}) group by 1,2)
select coalesce(m.domain, lower(o.email_domain)) domain, o.organization_id account_id, o.name account, o.plan_name,
  to_char(o.created_at,'YYYY-MM-DD') since, o.num_users_total users,
  o.num_unique_user_logins_last_30_days logins_30d, o.hubspot_url
from analytics.dim_organizations o left join m on m.organization_id=o.organization_id
where o.subscription_status='active'
  and (lower(o.email_domain) in ({vals}) or (m.n>=5 and m.n>=0.2*o.num_users_total))
qualify row_number() over (partition by coalesce(m.domain, lower(o.email_domain))
  order by coalesce(o.mrr,0) desc, o.num_users_total desc nulls last)=1"""


def classify(row: dict, accounts: dict[str, dict]) -> str:
    landing = row.get("landing") or ""
    acct = accounts.get(row.get("domain") or "")
    if acct and acct["account_id"] != row["id"] and acct["since"] <= row["signup_date"]:
        return "existing_account"
    if any(k in landing for k in ("gclid=", "gad_source=", "msclkid=")) or \
            (row.get("medium") or "").lower() in ("ppc", "cpc", "paid_search"):
        return "paid_click"
    if (urlsplit(landing).hostname or "").startswith("app."):
        return "app_login"
    return "new_company"


def clean(url: str | None) -> str:
    """Drop query strings: they can carry ad ids and signed tokens."""
    p = urlsplit(url or "")
    return f"{p.scheme}://{p.netloc}{p.path}" if p.netloc else ""


def person_name(raw: str | None) -> str:
    """A name holding digits or symbols is a mistyped password or handle: never copy it out."""
    s = (raw or "").strip()
    return "" if any(ch.isdigit() or ch in "$#@!%^*" for ch in s) else s


def company_key(row: dict) -> str:
    d = row.get("domain") or ""
    return d if d and not is_shared_mail(d) else row["id"]


def summarize(rows: list[dict]) -> dict:
    by = Counter(r["class"] for r in rows)
    return {"signups": len(rows), "by_class": dict(by),
            "new_companies": len({company_key(r) for r in rows if r["class"] == "new_company"})}


def likely_searches(gsc_rows, prop: str, url: str, start: dt.date, end: dt.date) -> list[str]:
    rows = gsc_rows(prop, start, end, ["query"], 50,
                    [{"dimension": "page", "operator": "equals", "expression": url}])
    rows.sort(key=lambda r: (-r["clicks"], -r["impressions"]))
    return [r["keys"][0] for r in rows[:3]]


def trace(today: dt.date, gsc_rows=None, prop: str = "sc-domain:company.example") -> dict:
    end = today - dt.timedelta(days=1)
    start, prior = end - dt.timedelta(days=27), end - dt.timedelta(days=55)
    rows = query(signups_sql(prior, end))
    domains = sorted({r["domain"] for r in rows if r["domain"] and not is_shared_mail(r["domain"])})
    accounts = {a["domain"]: a for a in query(accounts_sql(domains))} if domains else {}
    for r in rows:
        r["class"] = classify(r, accounts)
        r["person"] = person_name(r.get("person"))
        if r["class"] == "existing_account":
            r["account"] = {k: accounts[r["domain"]][k] for k in ("account", "plan_name", "users", "logins_30d")}
        r["landing"], r["signup_page"], r["referrer"] = map(clean, (r["landing"], r["signup_page"], r["referrer"]))
    cur = [r for r in rows if r["win_date"][:10] >= str(start)]
    old = [r for r in rows if r["win_date"][:10] < str(start)]
    if gsc_rows:
        cache: dict[str, list[str]] = {}
        gend = today - dt.timedelta(days=3)
        for r in cur:
            if r["class"] == "new_company" and r["landing"]:
                if r["landing"] not in cache:
                    cache[r["landing"]] = likely_searches(gsc_rows, prop, r["landing"],
                                                          gend - dt.timedelta(days=27), gend)
                r["likely_searches"] = cache[r["landing"]]
    return {"window": {"current": [str(start), str(end)], "prior": [str(prior), str(start - dt.timedelta(days=1))]},
            "current": summarize(cur), "prior": summarize(old), "leads": cur, "prior_leads": old}


def post_lines(t: dict) -> str:
    """The lead block for the Discord post: one line per new company, each with its source."""
    c, p = t["current"], t["prior"]
    out = [f"{c['new_companies']} new companies started a YourCompany trial from search in 28 days, against {p['new_companies']} in the 28 before."]
    for r in t["leads"]:
        if r["class"] != "new_company":
            continue
        name = r["domain"] if not is_shared_mail(r["domain"]) else r["org_name"]
        engine = (r["source"] or "search").capitalize()
        out.append(f"- **{name}** ({r['signup_date']}): {engine} to {r['landing']}")
    left = Counter(LABEL[r["class"]] + (f" {r['account']['account']}" if r.get("account") else "")
                   for r in t["leads"] if r["class"] != "new_company")
    if left:
        out.append("Not counted as leads: " + ", ".join(f"{n} from {k[0].lower() + k[1:]}" for k, n in left.most_common()) + ".")
    return "\n".join(out)


def markdown(t: dict) -> str:
    c, p = t["current"], t["prior"]
    cell = lambda v: str(v or "unknown").replace("|", "/")  # noqa: E731
    out = [f"# Where the search signups came from, {t['window']['current'][0]} to {t['window']['current'][1]}", "",
           f"New companies from search: **{c['new_companies']}** (prior 28 days: {p['new_companies']}). "
           f"All flagged signups: {c['signups']} (prior: {p['signups']}).", "",
           "## Block for the post", "", "YourCompany trials only. YourProduct signups are in search-contacts.md.", "", post_lines(t), ""]
    for title, rows in (("This period", t["leads"]), ("Prior period", t["prior_leads"])):
        out += [f"## {title}", "",
                "| Signed up (ET) | Company | Person | Type | Search engine | First page | Signed up on | Likely searches | Size | Runs |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for r in rows:
            kind = LABEL[r["class"]]
            if r.get("account"):
                kind += f": {r['account']['account']}"
            who = r["person"] + (f", {r['job_title']}" if r.get("job_title") else "")
            name = f"[{cell(r['org_name'])}]({r['hubspot_url']})" if r.get("hubspot_url") else cell(r["org_name"])
            out.append(f"| {r['signup_date']} | {name} ({cell(r['domain'])}) | {cell(who)} | {cell(kind)} | "
                       f"{cell(r['source'])} | {cell(r['landing'])} | {cell(r['signup_page'])} | "
                       f"{cell(', '.join(r.get('likely_searches', [])) or 'not traced')} | "
                       f"{cell(r['company_size'])} | {r['runs'] or 0} |")
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--no-gsc", action="store_true")
    a = ap.parse_args()
    fn = None
    if not a.no_gsc:
        from collect import gsc_rows as fn
    print(markdown(trace(dt.date.fromisoformat(a.date), fn)))
