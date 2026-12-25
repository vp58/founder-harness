#!/usr/bin/env python3
"""Daily Google Ads pulse: one short Discord post per morning, read only.

Daily Google Ads summary modeled after the Meta Ads pulse.
Posts to the same place as the Meta report (Paid Ads Reporting
thread), posted right after it. Deterministic: no model step, so no subscription use.

What it reports, per active account (every enabled, non-manager account that has an
enabled campaign or spent in the last 30 days), one section each:
  * yesterday's spend, clicks and budget pacing per campaign
  * cost per signup over 7 and 30 days, both ending yesterday (account time zone).
    "Signup" = a new HubSpot contact whose first or last page URL carries that
    campaign's Google click tag (hsa_cam=<campaign id>), re-read and parsed so a loose
    search match never counts. Google's own conversion count is shown beside it.
  * one call per campaign (recommendation only): EARLY, KEEP or CHECK
  * search terms worth blocking (spend, no conversion) or adding (converted, not a keyword)
  * anything broken: disapproved or limited ads, enabled campaigns with no delivery
    yesterday, campaigns losing impressions to budget

Pre-post checks (fail closed, nothing posts, exit 2 so run-cron alerts #errors):
  * every account's campaign rows must sum to the account-level totals for the same
    window, to the micro (right level, nothing dropped)
  * both windows end yesterday; the read time is stated in the post
  * no em dash
Missing API access posts one plain line with the fix and exits 3.

Usage:
  gads_pulse.py --dry-run          build and check, print the post, post nothing
  gads_pulse.py                    build, check, post to the Paid Ads Reporting thread
  gads_pulse.py --json             print the raw numbers (for matching against the UI)
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "x_System/Skills/marketing/gtm-ledger/scripts"))
import gads  # noqa: E402

THREAD = "100000000007960898"  # Discord "Paid Ads Reporting", same home as the Meta report
SEND = ROOT / "x_System/Scripts/notify.py"
ET = ZoneInfo(_owner_settings.time_zone())
ADS_UI = "https://ads.google.com/aw/campaigns?ocid=0&__c={cid}"
EARLY_SPEND = 50.0      # under this 30-day spend, too early to judge
CHECK_SPEND = 100.0     # at or over this 30-day spend with no signup and no conversion: check
WASTE_TERM = 10.0       # a search term with this much 7-day spend and no conversion is a block candidate


def money(x):
    return f"${x:,.0f}" if x >= 100 else f"${x:,.2f}"


def per(spend, n):
    return f"{money(spend / n)} x{n}" if n else (f"{money(spend)} x0" if spend else "-")


def gq(cid, q, tok):
    return gads.search(cid, q, tok)


def micros(m, k="costMicros"):
    return int(m.get(k, 0) or 0)


def hubspot_signups(cam_ids, since_ms, until_ms):
    """New HubSpot contacts per Google campaign id, created in [since, until). Exact parse."""
    from gtm_sweep import _secret, _post
    h = {"Authorization": "Bearer " + _secret("hubspot-private-app-token")}
    out = {c: [] for c in cam_ids}
    for cam in cam_ids:
        seen = set()
        for f in ("hs_analytics_first_url", "hs_analytics_last_url"):
            after = None
            while True:
                body = {"filterGroups": [{"filters": [
                    {"propertyName": f, "operator": "CONTAINS_TOKEN", "value": f"hsa_cam={cam}"},
                    {"propertyName": "createdate", "operator": "GTE", "value": since_ms},
                    {"propertyName": "createdate", "operator": "LT", "value": until_ms}]}],
                    "properties": ["email", "createdate", f], "limit": 100}
                if after:
                    body["after"] = after
                d = _post("https://api.hubapi.com/crm/v3/objects/contacts/search", h, body)
                for r in d.get("results", []):
                    p = r["properties"]
                    email = (p.get("email") or "").lower()
                    if r["id"] in seen or email.endswith("@company.example") or ".smoke." in email:
                        continue
                    if parse_qs(urlsplit(p.get(f) or "").query).get("hsa_cam", [""])[0] != cam:
                        continue
                    seen.add(r["id"])
                    out[cam].append({"id": r["id"], "created": p.get("createdate")})
                after = d.get("paging", {}).get("next", {}).get("after")
                if not after:
                    break
                time.sleep(0.2)
    return out


def account_data(cid, name, tok, y, d7, d30):
    rng = lambda a: f"segments.date BETWEEN '{a}' AND '{y}'"  # noqa: E731
    camp = {}
    for label, start in (("y", y), ("7", d7), ("30", d30)):
        for r in gq(cid, "SELECT campaign.id, campaign.name, campaign.status, campaign.primary_status, campaign.start_date_time, "
                         "campaign_budget.amount_micros, metrics.cost_micros, metrics.clicks, metrics.impressions, metrics.conversions"
                         + (", metrics.search_budget_lost_impression_share" if label == "7" else "")
                         + f" FROM campaign WHERE {rng(start)}", tok):
            c = r["campaign"]
            row = camp.setdefault(c["id"], {"id": c["id"], "name": c["name"], "status": c["status"],
                                           "primary": c.get("primaryStatus"), "start": c.get("startDateTime", ""),
                                           "budget": micros(r.get("campaignBudget", {}), "amountMicros") / 1e6})
            m = r.get("metrics", {})
            row[f"cost{label}"] = micros(m)
            row[f"clicks{label}"] = int(m.get("clicks", 0) or 0)
            row[f"impr{label}"] = int(m.get("impressions", 0) or 0)
            row[f"conv{label}"] = float(m.get("conversions", 0) or 0)
            if label == "7":
                row["lost_budget7"] = m.get("searchBudgetLostImpressionShare")
    # campaigns with no rows in a window (enabled, nothing served) still need the enabled list
    for r in gq(cid, "SELECT campaign.id, campaign.name, campaign.status, campaign.primary_status, campaign.start_date_time, "
                     "campaign_budget.amount_micros FROM campaign WHERE campaign.status = 'ENABLED'", tok):
        c = r["campaign"]
        camp.setdefault(c["id"], {"id": c["id"], "name": c["name"], "status": c["status"], "primary": c.get("primaryStatus"),
                                  "start": c.get("startDateTime", ""),
                                  "budget": micros(r.get("campaignBudget", {}), "amountMicros") / 1e6})
    totals = {}
    for label, start in (("y", y), ("7", d7), ("30", d30)):
        r = gq(cid, f"SELECT metrics.cost_micros, metrics.clicks FROM customer WHERE {rng(start)}", tok)
        totals[label] = sum(micros(x.get("metrics", {})) for x in r)
    ads = gq(cid, "SELECT campaign.name, ad_group.name, ad_group_ad.policy_summary.approval_status "
                  "FROM ad_group_ad WHERE campaign.status = 'ENABLED' AND ad_group.status = 'ENABLED' "
                  "AND ad_group_ad.status = 'ENABLED'", tok)
    terms = gq(cid, "SELECT campaign.name, search_term_view.search_term, search_term_view.status, metrics.cost_micros, "
                    f"metrics.clicks, metrics.conversions FROM search_term_view WHERE {rng(d7)} AND metrics.clicks > 0", tok)
    return {"cid": cid, "name": name, "campaigns": camp, "totals": totals, "ads": ads, "terms": terms}


def build(now):
    tok = gads._token()
    today = now.date()
    y = today - dt.timedelta(days=1)
    d7, d30 = y - dt.timedelta(days=6), y - dt.timedelta(days=29)
    accts = []
    for cid in gads.accessible(tok):
        try:
            c = gq(cid, "SELECT customer.descriptive_name, customer.manager, customer.status, customer.time_zone FROM customer", tok)[0]["customer"]
        except gads.AccessLevelError:
            raise
        except Exception:
            continue  # Skip a deactivated or unreadable account.
        if c.get("manager") or c.get("status") != "ENABLED":
            continue
        if c.get("timeZone") != _owner_settings.time_zone():
            raise RuntimeError(f"account {c.get('descriptiveName')} is on {c.get('timeZone')}; windows assume ET")
        a = account_data(cid, c.get("descriptiveName"), tok, y.isoformat(), d7.isoformat(), d30.isoformat())
        live = [r for r in a["campaigns"].values() if r["status"] == "ENABLED" or r.get("cost30", 0) > 0]
        if live:
            a["live"] = live
            accts.append(a)
    # HubSpot windows in local time, ending at the start of today
    def ms(d):
        return int(dt.datetime.combine(d, dt.time(), ET).timestamp() * 1000)
    for a in accts:
        ids = [r["id"] for r in a["live"]]
        s30 = hubspot_signups(ids, ms(d30), ms(today))
        for r in a["live"]:
            got = s30.get(r["id"], [])
            r["hs30"] = len(got)
            r["hs7"] = sum(1 for g in got if dt.datetime.fromisoformat(g["created"].replace("Z", "+00:00")).astimezone(ET).date() >= d7)
            r["hsy"] = sum(1 for g in got if dt.datetime.fromisoformat(g["created"].replace("Z", "+00:00")).astimezone(ET).date() == y)
    return {"read_at": now, "yesterday": y, "d7": d7, "d30": d30, "accounts": accts}


def check(data):
    """Right level, nothing dropped: campaign rows sum to account totals to the micro."""
    errs = []
    for a in data["accounts"]:
        for label in ("y", "7", "30"):
            rows = sum(r.get(f"cost{label}", 0) for r in a["campaigns"].values())
            if rows != a["totals"][label]:
                errs.append(f"{a['name']} window {label}: campaigns sum {rows} micros, account {a['totals'][label]} micros")
    return errs


def call(r, y):
    s30 = r.get("cost30", 0) / 1e6
    start = (r.get("start") or "")[:10]
    age = (y - dt.date.fromisoformat(start)).days + 1 if start else 99
    if r["status"] != "ENABLED":
        return "⏸ OFF"
    if age < 7 or s30 < EARLY_SPEND:
        return "⏳ EARLY"
    if s30 >= CHECK_SPEND and r.get("hs30", 0) == 0 and r.get("conv30", 0) == 0:
        return "🔍 CHECK"
    return "✅ KEEP"


def render(data):
    y = data["yesterday"]
    spend_y = sum(r.get("costy", 0) for a in data["accounts"] for r in a["live"]) / 1e6
    hs_y = sum(r.get("hsy", 0) for a in data["accounts"] for r in a["live"])
    spend30 = sum(r.get("cost30", 0) for a in data["accounts"] for r in a["live"]) / 1e6
    hs30 = sum(r.get("hs30", 0) for a in data["accounts"] for r in a["live"])
    lead = (f"**Google Ads, {y.strftime('%a %b')} {y.day}: {money(spend_y)} spent, {hs_y} signup{'' if hs_y == 1 else 's'} yesterday, "
            f"{money(spend30 / hs30) if hs30 else 'no signups'} per signup over 30 days.**")
    watch, todo, blocks, terms_lines = [], [], [], []
    for a in data["accounts"]:
        rows = sorted(a["live"], key=lambda r: -r.get("cost30", 0))
        lines = [f"{a['name']} - Google Ads  (spend, signups; 7d and 30d end {y.strftime('%b')} {y.day})"]
        for i, r in enumerate(rows, 1):
            c = call(r, y)
            r["call"] = c
            b = r["budget"]
            yd = r.get("costy", 0) / 1e6
            lines.append(f"{i}. {r['name']}")
            lines.append(f"   ${b:g}/day  yday {money(yd)}  7d {per(r.get('cost7', 0) / 1e6, r.get('hs7', 0))}"
                         f"  30d {per(r.get('cost30', 0) / 1e6, r.get('hs30', 0))}  G conv {r.get('conv30', 0):g}  {c}")
            if c == "🔍 CHECK":
                todo.append(f"check {a['name']} \"{r['name']}\": {money(r.get('cost30', 0) / 1e6)} in 30 days, no signup, no conversion")
            if r["status"] == "ENABLED" and r.get("impry", 0) == 0 and (r.get("start") or "9999")[:10] < y.isoformat():
                watch.append(f"2|{a['name']} \"{r['name']}\" showed 0 times yesterday ({(r.get('primary') or '').lower().replace('_', ' ')})")
            lost = r.get("lost_budget7")
            if r["status"] == "ENABLED" and lost and float(lost) >= 0.2:
                watch.append(f"3|{a['name']} \"{r['name']}\" lost {float(lost):.0%} of searches to its ${b:g} budget (7d)")
        blocks.append("```\n" + "\n".join(lines) + "\n```")
        for ad in a["ads"]:
            st = ad["adGroupAd"].get("policySummary", {}).get("approvalStatus")
            if st in ("DISAPPROVED", "AREA_OF_INTEREST_ONLY", "APPROVED_LIMITED"):
                watch.append(f"1|{a['name']} ad in \"{ad['campaign']['name']} / {ad['adGroup']['name']}\" is {st.lower().replace('_', ' ')}")
        agg = {}
        for t in a["terms"]:
            if "brand" in t["campaign"]["name"].lower():
                continue  # never suggest blocking our own name inside a brand campaign
            k = (t["searchTermView"]["searchTerm"], t["searchTermView"].get("status"))
            m = t.get("metrics", {})
            v = agg.setdefault(k, [0, 0.0])
            v[0] += micros(m)
            v[1] += float(m.get("conversions", 0) or 0)
        waste = sorted([(c, k) for k, (c, cv) in agg.items() if cv == 0 and c / 1e6 >= WASTE_TERM and k[1] != "EXCLUDED"], reverse=True)[:3]
        adds = sorted([(cv, k) for k, (c, cv) in agg.items() if cv >= 1 and k[1] == "NONE"], reverse=True)[:3]
        if waste:
            terms_lines.append(f"**{a['name']} block?** " + ", ".join(f"\"{k[0]}\" {money(c / 1e6)}" for c, k in waste) + " (7d, no conversion)")
        if adds:
            terms_lines.append(f"**{a['name']} add?** " + ", ".join(f"\"{k[0]}\" {cv:g} conv" for cv, k in adds) + " (7d, not a keyword yet)")
    watch = [w.split("|", 1)[1] for w in sorted(watch, key=lambda w: w.split("|", 1)[0])]
    out = [lead,
           "**Do today:** " + ("; ".join(todo) + "." if todo else "Nothing to do today."),
           "**Watch:** " + (watch[0] + "." if watch else "Nothing broken.")]
    if len(watch) > 1:
        out.append("**Also:** " + "; ".join(watch[1:4]) + ".")
    out += blocks
    out += terms_lines
    if any(a["name"] == "YourProduct" for a in data["accounts"]):
        out.append("**Tracking note:** Accounts without Google conversion tracking are judged only by HubSpot click tags.")
    out.append(f"Calls are recommendations; I changed nothing. Signup = new HubSpot contact carrying that campaign's Google click tag. "
               f"Read {data['read_at'].strftime('%-I:%M %p')} ET from the Google Ads API and HubSpot.")
    return "\n".join(out)


def post(text):
    r = subprocess.run([sys.executable, str(SEND), "--channel-id", THREAD, "--message", text],
                       capture_output=True, text=True, timeout=300)
    if r.returncode != 0:
        raise RuntimeError("Discord post failed: " + (r.stderr or r.stdout)[-400:])
    return r.stdout.strip()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    now = dt.datetime.now(ET)
    try:
        data = build(now)
    except gads.AccessLevelError:
        line = ("**Google Ads pulse:** no numbers today. Google says our API project is back at Test access, "
                "so live accounts can't be read. Fix: " + gads.CONSOLE)
        print(line)
        if not a.dry_run:
            post(line)
        sys.exit(3)
    if a.json:
        print(json.dumps(data, default=str, indent=2))
        return
    errs = check(data)
    if errs:
        print("PRE-POST CHECK FAILED, nothing posted:\n" + "\n".join(errs), file=sys.stderr)
        sys.exit(2)
    if not data["accounts"]:
        text = "**Google Ads pulse:** no account has an enabled campaign or any spend in the last 30 days."
    else:
        text = render(data)
    if "\u2014" in text:
        print("PRE-POST CHECK FAILED: em dash in post", file=sys.stderr)
        sys.exit(2)
    for acct in data["accounts"]:
        if f"{acct['name']} - Google Ads" not in text:
            print(f"PRE-POST CHECK FAILED: missing platform in table header for {acct['name']}", file=sys.stderr)
            sys.exit(2)
    print(text)
    if not a.dry_run:
        print(post(text))


if __name__ == "__main__":
    main()
