#!/usr/bin/env python3
"""Launch-day scorecard read for the YourProduct launch. Read only.

One command fills one row of the launch-day table in "Efforts/YourProduct/YourProduct Launch Scorecard.md":
launch post views, bookmarks, likes, replies, quotes and reposts (official X API, one read), YourProduct signups so far
today and the social and referral share (HubSpot contacts whose product_first_interaction_at falls on that ET day,
split by hs_analytics_source), and a one-word verdict per number against the scorecard's own bars.

Built by the launch ticker during launch week, so the later scheduled ticks take one look
instead of rebuilding the reads under launch pressure.

Usage:
  launch_scorecard_read.py --post <x.com status url or id> [--date YYYY-MM-DD] [--json]
  launch_scorecard_read.py --baseline-fridays 3          # normal Friday signups, by source
  launch_scorecard_read.py --date 2026-12-04             # signups for one ET day, no X read

Never writes anywhere. Never posts. Costs one X API read per --post call.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse
import collections
import datetime as dt
import json
import re
import subprocess
import sys
import urllib.request
from zoneinfo import ZoneInfo

ET = ZoneInfo(_owner_settings.time_zone())
SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
X_SCRIPTS = "__HARNESS_HOME__/x_System/Skills/utilities/api/x-api/scripts"
LAUNCH_SOURCES = {"SOCIAL_MEDIA", "REFERRALS"}  # PAID_SOCIAL is the running Meta ads, not the launch
TEST_DOMAINS = ("@company.example", "@product.example", "@ops.example")
FOLLOWERS = 10000  # example follower count, scorecard baseline
BEST_POST_VIEWS = 100000  # example: views of your best past post

# Bars from the scorecard's "What to read, and when" table, by read hour (local time).
BARS = {
    11: {"views": 5000},
    12: {"views": 5000},
    14: {"bookmarks": 50, "signups": 15},
    16: {"bookmarks": 50, "signups": 15},
    18: {"signups": 25, "launch_signups": 5},
}


def secret(name):
    r = subprocess.run([SECRET, name], capture_output=True, text=True, timeout=30)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError(f"could not read {name} (exit {r.returncode})")
    return r.stdout.strip()


def hubspot_day(tok, day):
    """Contacts whose first YourProduct interaction is on this ET day, excluding our own test addresses."""
    start = dt.datetime.combine(day, dt.time(0), ET)
    end = start + dt.timedelta(days=1)
    now = dt.datetime.now(ET)
    if end > now:
        end = now
    body = {"filterGroups": [{"filters": [
        {"propertyName": "product_first_interaction_at", "operator": "GTE", "value": str(int(start.timestamp() * 1000))},
        {"propertyName": "product_first_interaction_at", "operator": "LT", "value": str(int(end.timestamp() * 1000))}]}],
        "properties": ["email", "hs_analytics_source", "product_first_interaction_at"], "limit": 100}
    rows, after = [], None
    while True:
        if after:
            body["after"] = after
        req = urllib.request.Request("https://api.hubapi.com/crm/v3/objects/contacts/search",
                                     data=json.dumps(body).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.loads(r.read())
        rows += [c["properties"] for c in d.get("results", [])]
        after = d.get("paging", {}).get("next", {}).get("after")
        if not after:
            break
    rows = [p for p in rows if not (p.get("email") or "").lower().endswith(TEST_DOMAINS)]
    by_source = collections.Counter((p.get("hs_analytics_source") or "UNKNOWN") for p in rows)
    return {"day": day.isoformat(), "through": end.strftime("%-I:%M %p ET"), "signups": len(rows),
            "launch_signups": sum(by_source[s] for s in LAUNCH_SOURCES), "by_source": dict(by_source.most_common())}


def x_post(post):
    m = re.search(r"(\d{10,})", post)
    if not m:
        raise SystemExit(f"no post id in {post!r}")
    sys.path.insert(0, X_SCRIPTS)
    import x_client  # noqa: E402  (vault helper, official X API, app bearer)
    t = x_client.get_tweet(m.group(1))["tweet"]
    pm = t.get("public_metrics", {})
    return {"id": t["id"], "created_at": t.get("created_at"), "views": pm.get("impression_count"),
            "bookmarks": pm.get("bookmark_count"), "likes": pm.get("like_count"), "replies": pm.get("reply_count"),
            "reposts": pm.get("retweet_count"), "quotes": pm.get("quote_count")}


def verdicts(hour, nums):
    bar_hour = max((h for h in BARS if h <= hour), default=11)
    out = {}
    for k, bar in BARS[bar_hour].items():
        v = nums.get(k)
        if v is not None:
            out[k] = f"{v} vs bar {bar}: " + ("clear signal" if v >= bar else "below bar")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--post")
    ap.add_argument("--date")
    ap.add_argument("--baseline-fridays", type=int)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    now = dt.datetime.now(ET)
    tok = secret("hubspot-private-app-token")

    if a.baseline_fridays:
        today = now.date()
        last_fri = today - dt.timedelta(days=(today.weekday() - 4) % 7 or 7)
        days = [last_fri - dt.timedelta(weeks=i) for i in range(a.baseline_fridays)]
        res = [hubspot_day(tok, d) for d in days]
        if a.json:
            print(json.dumps(res, indent=2))
        else:
            for r in res:
                print(f"{r['day']}: {r['signups']} signups, social and referral {r['launch_signups']}, by source {r['by_source']}")
            print(f"Normal Friday (mean): {sum(r['signups'] for r in res) / len(res):.1f}")
        return

    day = dt.date.fromisoformat(a.date) if a.date else now.date()
    result = {"read_at": now.strftime("%Y-%m-%d %-I:%M %p ET"), "hubspot": hubspot_day(tok, day)}
    nums = {"signups": result["hubspot"]["signups"], "launch_signups": result["hubspot"]["launch_signups"]}
    if a.post:
        x = x_post(a.post)
        result["x"] = x
        nums.update({"views": x["views"], "bookmarks": x["bookmarks"]})
        if x["views"]:
            result["ratios"] = {
                "multiple_of_following": round(x["views"] / FOLLOWERS, 2),
                "bookmarks_per_1000": round(1000 * (x["bookmarks"] or 0) / x["views"], 2),
                "likes_per_1000": round(1000 * (x["likes"] or 0) / x["views"], 2),
                "vs_best_post": round(x["views"] / BEST_POST_VIEWS, 3)}
    result["verdicts"] = verdicts(now.hour, nums)
    if a.json:
        print(json.dumps(result, indent=2))
        return
    x = result.get("x", {})
    print(f"Read {result['read_at']} | views {x.get('views', '-')} | bookmarks {x.get('bookmarks', '-')} | "
          f"replies {x.get('replies', '-')} | quotes {x.get('quotes', '-')} | reposts {x.get('reposts', '-')} | "
          f"signups today {nums['signups']} | social and referral {nums['launch_signups']}")
    print("Table row: | " + " | ".join([now.strftime("%-I %p ET"), str(x.get("views", "")), str(x.get("bookmarks", "")),
                                         str(x.get("replies", "")), "", str(nums["signups"]),
                                         str(nums["launch_signups"])]) + " |")
    for k, v in result["verdicts"].items():
        print(f"{k}: {v}")
    if "ratios" in result:
        print("Ratios: " + ", ".join(f"{k} {v}" for k, v in result["ratios"].items()))
    print("By source today: " + json.dumps(result["hubspot"]["by_source"]))


if __name__ == "__main__":
    main()
