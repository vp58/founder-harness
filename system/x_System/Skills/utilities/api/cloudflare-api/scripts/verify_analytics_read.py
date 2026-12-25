#!/usr/bin/env python3
"""Verify that the Cloudflare API tokens can read zone analytics.

Checks all three vault-managed Cloudflare tokens. For each one it lists the zones
the token can see and runs a real GraphQL httpRequests1dGroups query against the
first zone. Non-null data means Zone > Analytics > Read is granted.

Usage: python3 verify_analytics_read.py [--days 7]
Exit code 0 only when every token returns analytics data.
"""
import argparse
import datetime
import json
import subprocess
import sys
import urllib.request

TOKENS = [
    "cloudflare-owner-yourcompany",
    "cloudflare-work-api-token",
    "cloudflare-api-token",
]
GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"


def secret(name):
    env = {"THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK": "1", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}
    out = subprocess.run([GET_SECRET, name], capture_output=True, text=True, timeout=30, env=env)
    return out.stdout.strip()


def call(url, token, payload=None):
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode() if payload else None,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    try:
        return json.load(urllib.request.urlopen(req, timeout=30))
    except Exception as exc:
        try:
            return json.loads(exc.file.read().decode())
        except Exception:
            return {"success": False, "errors": [{"message": str(exc)}]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    args = ap.parse_args()

    end = datetime.date.today()
    start = end - datetime.timedelta(days=args.days)
    all_ok = True

    for name in TOKENS:
        token = secret(name)
        if not token:
            print(f"{name}: SKIP, credential not readable without a prompt")
            all_ok = False
            continue
        zones = call("https://api.cloudflare.com/client/v4/zones?per_page=50", token)
        results = zones.get("result") or []
        if not results:
            print(f"{name}: FAIL, no zones returned ({json.dumps(zones.get('errors'))})")
            all_ok = False
            continue
        zone_id, zone_name = results[0]["id"], results[0]["name"]
        query = {
            "query": '{viewer{zones(filter:{zoneTag:"%s"}){httpRequests1dGroups(limit:%d,'
            'filter:{date_geq:"%s",date_lt:"%s"}){dimensions{date} sum{requests pageViews}}}}}'
            % (zone_id, args.days, start, end)
        }
        data = call("https://api.cloudflare.com/client/v4/graphql", token, query)
        if data.get("errors"):
            print(f"{name}: FAIL on {zone_name}, {data['errors'][0]['message']}")
            all_ok = False
        else:
            groups = data["data"]["viewer"]["zones"][0]["httpRequests1dGroups"]
            total = sum(g["sum"]["requests"] for g in groups)
            print(f"{name}: OK, {len(results)} zones, {zone_name} returned {total} requests over {args.days} days")

    print("ALL TOKENS OK" if all_ok else "ANALYTICS READ MISSING")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
