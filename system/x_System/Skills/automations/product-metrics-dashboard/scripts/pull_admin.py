#!/usr/bin/env python3
"""pull_admin.py: read-only pull of the YourProduct System admin data (all workspaces).

Uses the signed-in agent browser profile (Playwright MCP profile) per your
browser-access standing read-only permission policy.
Only GET requests from inside product.example/admin. Never row actions.

If it prints SIGNED OUT: run your login helper (requests a sign-in link for the admin account),
then login.py --finish once the email arrives (reads it from work Gmail, read only).

Usage: python3 pull_admin.py --out raw/admin.json
"""
import argparse, json, sys, time
from playwright.sync_api import sync_playwright

PROFILE = "__HOME__/Library/Caches/ms-playwright-mcp/mcp-chrome-148d944"
A = "https://product.example/api/v1/admin"
F = """async(u)=>{const r=await fetch(u,{credentials:'include'});return [r.status,await r.text()]}"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--activity-pages", type=int, default=10)
    a = ap.parse_args()
    out = {"read_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(PROFILE, headless=True,
                                                   args=["--use-mock-keychain", "--password-store=basic"])
        pg = ctx.new_page()
        pg.goto("https://product.example/admin/overview", timeout=60000)
        time.sleep(6)
        if "login" in pg.url:
            print("SIGNED OUT: run login.py")
            pg.close(); ctx.close(); sys.exit(2)

        def get(u):
            s, b = pg.evaluate(F, u)
            try:
                return s, json.loads(b)
            except Exception:
                return s, b[:300]

        for r in (7, 30, 90):
            out[f"overview_{r}"] = get(f"{A}/overview?range={r}")[1]
        ws, off = [], 0
        while True:
            s, j = get(f"{A}/workspaces?sort=name&direction=asc&offset={off}&limit=200"
                       f"&includeDeactivated=true&includeGhosted=true")
            if s != 200 or not j.get("workspaces"):
                break
            ws += j["workspaces"]; off += 200
            if off >= j["total"]:
                break
        out["workspaces"] = ws
        since = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - 90 * 86400))
        out["hb_engagement"] = get(f"{A}/heartbeat-suggestions/engagement?since={since}")[1]
        # Activity log: max 100 rows a page; the API stops after about 10 pages.
        for key, q in [("tools", "objectType=tool_connection"), ("skills", "objectType=skill")]:
            rows, cur = [], None
            for _ in range(a.activity_pages):
                s, j = get(f"{A}/activity?limit=100&{q}" + (f"&cursor={cur}" if cur else ""))
                if s != 200 or not isinstance(j, dict):
                    break
                rows += [{k: r.get(k) for k in ("workspaceName", "occurredAt", "objectLabel",
                                                  "origin", "action")} for r in j["rows"]]
                cur = j.get("nextCursor")
                if not cur or not j["rows"]:
                    break
            out[f"activity_{key}"] = rows
        pg.close(); ctx.close()
    json.dump(out, open(a.out, "w"))
    print(f"ok workspaces={len(out['workspaces'])} read_at={out['read_at']}")


if __name__ == "__main__":
    main()
