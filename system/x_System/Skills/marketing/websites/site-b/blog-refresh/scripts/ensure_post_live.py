#!/usr/bin/env python3
"""Failsafe: a site-b post that was live before a refresh must be live after it.

Mirrors the YourCompany demand-page ensure_page_live.py guarantee. A
blog-refresh wrapper may revert a post to status=draft on failure.
Without a restore path, a crash, a SIGKILL, or an exhausted retry loop could
leave a previously live post unavailable indefinitely.
Check the original publication status before attempting recovery
and verify the result.

Usage:
  python3 ensure_post_live.py --post-id <post_id> --was-status publish
Exits 0 when the post is live (or was never live), 1 when it could not be fixed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys

import requests

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
API = "https://site-b.example/wp-json/wp/v2/posts"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


def secret(name: str) -> str:
    return subprocess.run([GET_SECRET, name], capture_output=True, text=True,
                          check=True).stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--post-id", type=int, required=True)
    ap.add_argument("--was-status", default="publish")
    args = ap.parse_args()

    if args.was_status != "publish":
        print("post was not live before the run; nothing to restore")
        return 0

    auth = (secret("site-b-wp-username"), secret("site-b-wp-app-password"))
    r = requests.get(f"{API}/{args.post_id}", auth=auth, headers=UA,
                     params={"_fields": "id,status,link"}, timeout=30)
    r.raise_for_status()
    cur = r.json()
    if cur.get("status") == "publish":
        print(f"post {args.post_id} already live: {cur.get('link')}")
        return 0

    # Timezone offsets can cause status=future when publishing without an explicit
    # past date schedules the post instead of publishing it.
    # Restore with the ORIGINAL publish date (live page guard
    # snapshot). Using "now minus a day" can silently re-date established
    # articles. With no known date it stops.
    body = {"status": "publish"}
    orig = None
    try:
        import json as _json
        snap = "__HARNESS_HOME__/x_System/Assistant/state/live-page-guard/snapshot-site-b_com.json"
        orig = (_json.load(open(snap))["live"].get(f"posts:{args.post_id}") or {}).get("date_gmt")
    except Exception:
        orig = None
    if orig:
        g = dt.datetime.fromisoformat(orig)
        body["date_gmt"] = g.strftime("%Y-%m-%dT%H:%M:%S")
        body["date"] = (g - dt.timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%S")
    else:
        # Never invent a date: readers use it to judge how fresh the page is.
        raise SystemExit("The original publish date is not known. Look it up (site backup, sitemap or web archive) and set it by hand.")
    w = requests.post(f"{API}/{args.post_id}", auth=auth, headers=UA,
                      json=body, timeout=40)
    w.raise_for_status()
    j = w.json()
    live = requests.get(j["link"], headers=UA, timeout=30).status_code
    print(f"FAILSAFE RESTORE post {args.post_id}: status={j.get('status')} "
          f"http={live} {j.get('link')}")
    return 0 if (j.get("status") == "publish" and live == 200) else 1


if __name__ == "__main__":
    sys.exit(main())
