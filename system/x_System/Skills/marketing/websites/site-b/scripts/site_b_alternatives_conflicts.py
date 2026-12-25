#!/usr/bin/env python3
"""Audit the Site B alternatives queue against the complete WordPress inventory.

Dry-run by default. With --apply, confirmed same-intent collisions are retained
in the tracker but removed from publisher eligibility as duplicate-existing.
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path
import re
import sys

import requests

from site_b_alternatives_sheet import Sheet, VAULT, now, preflight

sys.path.insert(0, str(VAULT / "x_System/Skills/marketing/websites/site-b/blog-refresh/scripts"))
from site_b_auth import get_wp_credentials

BASE = "https://site-b.example/wp-json/wp/v2"
STATUSES = "publish,draft,pending,future,private"


def normalize(value):
    value = html.unescape(re.sub(r"<[^>]+>", " ", value or "")).casefold()
    value = value.replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", value).strip()


def topic(value):
    value = normalize(value)
    value = re.sub(r"^\d+\s+", "", value)
    value = re.sub(r"^(best|top|the best)\s+", "", value)
    value = re.sub(r"\s+(and\s+competitors?|competitors?)\b.*$", "", value)
    value = re.sub(r"\s+alternatives?\b.*$", "", value)
    return value.strip()


def fetch_inventory(published_only=False):
    auth = None if published_only else get_wp_credentials()
    inventory = []
    for kind in ("pages", "posts"):
        page = 1
        while True:
            response = requests.get(
                f"{BASE}/{kind}",
                params={"status": "publish" if published_only else STATUSES,
                        "context": "view" if published_only else "edit", "per_page": 100,
                        "page": page, "orderby": "id", "order": "asc",
                        "_fields": "id,slug,status,link,title,type"},
                auth=auth, headers={"User-Agent": "site-b-alternatives-conflict-audit/1.0"}, timeout=45,
            )
            response.raise_for_status()
            batch = response.json()
            inventory.extend(batch)
            if page >= int(response.headers.get("X-WP-TotalPages", "1")):
                break
            page += 1
    return inventory


def conflicts(rows, inventory):
    results = []
    for row in rows:
        if row.get("Status", "").casefold() != "queued":
            continue
        target_slug = row["Target Slug"]
        target_topic = topic(row["Target Keyword"] or row["Competitor"])
        exact = []
        near = []
        for item in inventory:
            title = item.get("title", {}).get("raw") or item.get("title", {}).get("rendered", "")
            item_topic = topic(title)
            slug = item.get("slug", "")
            reason = None
            if slug == target_slug:
                reason = "exact-slug"
            elif item_topic and target_topic and item_topic == target_topic and "alternative" in normalize(title):
                reason = "same-alternatives-title-intent"
            elif target_topic and normalize(slug) in {
                    target_topic + " alternative", target_topic + " alternatives",
                    "best " + target_topic + " alternatives"}:
                reason = "same-alternatives-slug-intent"
            record = {"reason": reason, "id": item["id"], "type": item.get("type", ""),
                      "status": item["status"], "slug": slug, "url": item.get("link", ""),
                      "title": html.unescape(re.sub(r"<[^>]+>", "", title))}
            if reason:
                exact.append(record)
            elif (target_topic and len(target_topic) >= 4 and target_topic in item_topic
                  and "alternative" in normalize(title)):
                record["reason"] = "broader-or-narrower-alternatives-title"
                near.append(record)
        if exact or near:
            results.append({"target_slug": target_slug, "competitor": row["Competitor"],
                            "sheet_row": row["_row"], "confirmed": exact, "review": near})
    return results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--published-only", action="store_true",
                        help="Audit public inventory after non-public content was separately checked through the Site B connector")
    args = parser.parse_args()
    preflight()
    sheet = Sheet()
    rows = sheet.read()
    inventory = fetch_inventory(args.published_only)
    findings = conflicts(rows, inventory)
    confirmed = [f for f in findings if f["confirmed"]]
    review = [f for f in findings if f["review"] and not f["confirmed"]]
    report = {"audited_at": now(), "wordpress_items": len(inventory),
              "queued_rows": sum(r["Status"].casefold() == "queued" for r in rows),
              "confirmed_conflicts": confirmed, "review_only": review, "apply": args.apply}
    folder = VAULT / "x_System/Attachments/site-b-alternatives-conflict-audit-2026-08-28"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("report-" + now().replace(":", "") + ".json")
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps({"wordpress_items": report["wordpress_items"],
                      "queued_rows": report["queued_rows"],
                      "confirmed_conflicts": len(confirmed), "review_only": len(review),
                      "apply": args.apply, "report": str(path)}, indent=2))
    for finding in confirmed:
        print(json.dumps(finding, ensure_ascii=False))
    if args.apply:
        for finding in confirmed:
            matches = finding["confirmed"]
            if len(matches) != 1:
                raise RuntimeError(f"Multiple WordPress conflicts for {finding['target_slug']}; resolve manually")
            match = matches[0]
            current = sheet.get(finding["target_slug"])
            note = (current["Notes"].rstrip() + " " if current["Notes"].strip() else "")
            note += (f"Blocked by queue-wide WordPress duplicate audit: {match['type']} "
                     f"{match['id']} ({match['reason']}).")
            fields = {"Status": "duplicate-existing", "QA Status": "blocked-duplicate",
                      "Last Error": f"Existing {match['type']} {match['id']} has the same alternatives intent.",
                      "Notes": note, "WP ID": str(match["id"]),
                      "Published URL": match["url"] if match["status"] == "publish" else ""}
            sheet.update(finding["target_slug"], fields)
        after = Sheet().read()
        still_queued = {r["Target Slug"] for r in after if r["Status"].casefold() == "queued"}
        unresolved = [f["target_slug"] for f in confirmed if f["target_slug"] in still_queued]
        if unresolved:
            raise RuntimeError(f"Confirmed conflicts remain eligible: {unresolved}")
        print(f"Blocked {len(confirmed)} confirmed conflicts; verified none remain queued.")


if __name__ == "__main__":
    main()
