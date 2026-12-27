#!/usr/bin/env python3
"""Is the YourProduct announcement showing inside company.example? Read-only, posts nothing.

Reads HubSpot's public CTA feed, the same call HubSpot's own script makes on every page.
app_live is true, or null when it cannot tell (null is never "not live").
An empty feed proves nothing: in practice it can come back empty while a published card is showing in
the app. Proof either way is a look at the signed-in app or HubSpot's own CTA list.
Used by the in-app announcement task pulse.
"""
import json
import urllib.parse
import urllib.request

FEED = "https://cta-service-cms2.hubspot.com/web-interactives/public/v1/embed/combinedConfigs"
PORTAL = "YOUR_HUBSPOT_PORTAL_ID"
APP_URLS = ["https://company.example/work", "https://company.example/library"]


def feed(url):
    q = urllib.parse.urlencode({"portalId": PORTAL, "currentUrl": url})
    try:
        req = urllib.request.Request(f"{FEED}?{q}", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        return None, f"could not read the HubSpot feed ({type(e).__name__}: {e})"
    n = len(data.get("sortedAudienceConfigs") or []) + len(data.get("requestedConfigs") or [])
    return (True, f"{n} CTA config(s)") if n else (None, "empty feed, which proves nothing: check the signed-in app")


def main():
    results = {u: feed(u) for u in APP_URLS}
    states = [ok for ok, _ in results.values()]
    live = True if True in states else None
    print(json.dumps({"app_live": live, "feed": {u: d for u, (_, d) in results.items()}}, indent=2))


if __name__ == "__main__":
    main()
