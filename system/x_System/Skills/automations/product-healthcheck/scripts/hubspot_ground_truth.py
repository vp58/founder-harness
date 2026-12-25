#!/usr/bin/env python3
"""Pull today's HubSpot ground truth for the YourProduct health check.

"What is inside HubSpot today" is defined concretely as the records created today
(local time, America/New_York) that this PAT can actually read. Many tokens cannot read
deals, tickets or owners, so the ground truth is:

  - count of contacts created today, with a small sample
  - count of companies created today, with a small sample

The token is read from Keychain via get-secret.sh (account hubspot-private-app-token).
It is only ever placed in the Authorization header, never on a command line.

Output: a JSON blob on stdout with the counts plus a human-readable summary string
that the judge compares YourProduct's free-text answer against.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import datetime
import json
import subprocess
import sys
from pathlib import Path
from urllib import request, error


PORTAL_ID = "YOUR_PORTAL_ID"
BASE = "https://api.hubapi.com"


def xsystem_dir() -> Path:
    # scripts/hubspot_ground_truth.py -> scripts -> product-healthcheck -> automations -> Skills -> x_System
    return Path(__file__).resolve().parents[4]


def load_token() -> str:
    get_secret = xsystem_dir() / "Scripts" / "get-secret.sh"
    result = subprocess.run(
        ["bash", str(get_secret), "hubspot-private-app-token"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Could not read Keychain secret hubspot-private-app-token "
            f"(rc={result.returncode}): {result.stderr.strip()}"
        )
    token = result.stdout.strip()
    if not token.startswith("pat-"):
        raise SystemExit("hubspot-private-app-token did not look like a PAT (expected pat-...)")
    return token


def today_start_ms() -> int:
    # Anchor "today" to America/New_York explicitly so the boundary is deterministic
    # regardless of the host machine's local timezone (the docstring promises local time).
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(_owner_settings.time_zone())
    except Exception:
        tz = None
    now = datetime.datetime.now(tz)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000)


def search(token: str, obj: str, body: dict) -> dict:
    url = f"{BASE}/crm/v3/objects/{obj}/search"
    data = json.dumps(body).encode("utf-8")
    req = request.Request(
        url,
        data=data,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except error.HTTPError as e:
        raise SystemExit(f"HubSpot {obj}/search HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")


def main() -> None:
    token = load_token()
    start_ms = today_start_ms()
    today_label = datetime.datetime.fromtimestamp(start_ms / 1000).strftime("%Y-%m-%d")

    contacts = search(
        token,
        "contacts",
        {
            "filterGroups": [{"filters": [{"propertyName": "createdate", "operator": "GTE", "value": str(start_ms)}]}],
            "properties": ["email", "firstname", "lastname", "createdate", "lifecyclestage"],
            "sorts": [{"propertyName": "createdate", "direction": "DESCENDING"}],
            "limit": 10,
        },
    )
    companies = search(
        token,
        "companies",
        {
            "filterGroups": [{"filters": [{"propertyName": "createdate", "operator": "GTE", "value": str(start_ms)}]}],
            "properties": ["name", "domain", "createdate"],
            "sorts": [{"propertyName": "createdate", "direction": "DESCENDING"}],
            "limit": 10,
        },
    )

    contact_total = contacts.get("total", 0)
    company_total = companies.get("total", 0)

    contact_sample = [
        {
            "email": r["properties"].get("email"),
            "name": " ".join(x for x in [r["properties"].get("firstname"), r["properties"].get("lastname")] if x),
            "lifecyclestage": r["properties"].get("lifecyclestage"),
        }
        for r in contacts.get("results", [])
    ]
    company_sample = [
        {"name": r["properties"].get("name"), "domain": r["properties"].get("domain")}
        for r in companies.get("results", [])
    ]

    summary = (
        f"HubSpot ground truth for {today_label} (America/New_York), "
        f"limited to this PAT's contacts + companies scope:\n"
        f"- New contacts created today: {contact_total}\n"
        f"- New companies created today: {company_total}\n"
        f"Note: this PAT has no deals/tickets/owners/engagements scope (those return 403), "
        f"so pipeline, deals, and logged activities are NOT part of this ground truth."
    )

    print(json.dumps({
        "today": today_label,
        "contacts_created_today": contact_total,
        "companies_created_today": company_total,
        "contact_sample": contact_sample,
        "company_sample": company_sample,
        "summary": summary,
    }, indent=2))


if __name__ == "__main__":
    main()
