#!/usr/bin/env python3
"""Upsert a published demand-page row into the master content spreadsheet."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from gws_fallback import gws_run  # noqa: E402

SHEET_ID = "GOOGLE_FILE_ID"
TAB = "Demand Pages"
RANGE_READ = f"{TAB}!A1:AR2000"
GWS_BIN = os.environ.get("GWS_BIN", "__HARNESS_HOME__/x_System/Scripts/gws")
GWS_CONFIG_DIR = os.environ.get(
    "GOOGLE_WORKSPACE_CLI_CONFIG_DIR",
    os.path.expanduser("~/.config/gws-work"),
)


def gws_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = GWS_CONFIG_DIR
    return env


def read_tab() -> list[list[str]]:
    proc = gws_run(
        ["sheets", "+read", "--spreadsheet", SHEET_ID, "--range", RANGE_READ],
        timeout=180,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gws sheets +read failed: {proc.stderr.strip()}")
    body = proc.stdout
    json_start = body.find("{")
    if json_start < 0:
        raise SystemExit(f"gws sheets +read produced no JSON: {body[:300]}")
    data = json.loads(body[json_start:])
    return data.get("values", [])


def norm_url(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith("http://") or value.startswith("https://"):
        path = value.split("://", 1)[1]
        path = path[path.find("/") :] if "/" in path else "/"
    else:
        path = value
    path = path.split("?", 1)[0].split("#", 1)[0].strip()
    if not path.startswith("/"):
        path = "/" + path
    if path != "/" and not path.endswith("/"):
        path += "/"
    return path.lower()


def cell_range(row_number: int) -> str:
    return f"{TAB}!A{row_number}:AR{row_number}"


def update_row(row_number: int, row_values: list[str]) -> None:
    params = json.dumps(
        {
            "spreadsheetId": SHEET_ID,
            "range": cell_range(row_number),
            "valueInputOption": "USER_ENTERED",
        }
    )
    body = json.dumps({"values": [row_values]})
    proc = gws_run(
        ["sheets", "spreadsheets", "values", "update", "--params", params, "--json", body],
        timeout=180,
    )
    if proc.returncode != 0:
        raise SystemExit(f"row update failed: {proc.stderr.strip()}")


def append_row(row_values: list[str]) -> None:
    params = json.dumps(
        {
            "spreadsheetId": SHEET_ID,
            "range": f"{TAB}!A:AR",
            "valueInputOption": "USER_ENTERED",
        }
    )
    body = json.dumps({"values": [row_values]})
    proc = gws_run(
        ["sheets", "spreadsheets", "values", "append", "--params", params, "--json", body],
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"row append failed: {proc.stderr.strip()}")


def col_letter(index: int) -> str:
    out = ""
    while index:
        index, remainder = divmod(index - 1, 26)
        out = chr(65 + remainder) + out
    return out


def split_links(value: str) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    for item in [part.strip() for part in value.replace(";", "\n").replace(",", "\n").splitlines() if part.strip()]:
        key = norm_url(item)
        if key not in seen:
            seen.add(key)
            links.append(item)
    return links


def update_internal_link_sources(source_url: str, targets: list[str]) -> list[dict[str, Any]]:
    rows = read_tab()
    headers = rows[0]
    idx = {header: i for i, header in enumerate(headers)}
    for required in ("published_url", "canonical_url", "target_slug", "internal_links_from"):
        if required not in idx:
            raise SystemExit(f"missing header: {required}")

    target_map = {norm_url(target): target for target in targets}
    matches: dict[str, tuple[int, list[str]]] = {}
    for row_number, row in enumerate(rows[1:], 2):
        for field in ("published_url", "canonical_url", "target_slug"):
            value = row[idx[field]] if idx[field] < len(row) else ""
            if norm_url(value) in target_map:
                matches[norm_url(value)] = (row_number, row)
    missing = sorted(target for key, target in target_map.items() if key not in matches)
    if missing:
        raise SystemExit(f"missing tracker targets: {missing}")

    results: list[dict[str, Any]] = []
    for target in targets:
        row_number, row = matches[norm_url(target)]
        before = row[idx["internal_links_from"]] if idx["internal_links_from"] < len(row) else ""
        links = split_links(before)
        changed = norm_url(source_url) not in {norm_url(link) for link in links}
        after = "\n".join([*links, source_url]) if changed else "\n".join(links)
        if changed:
            cell = f"{TAB}!{col_letter(idx['internal_links_from'] + 1)}{row_number}"
            params = json.dumps({"spreadsheetId": SHEET_ID, "range": cell, "valueInputOption": "USER_ENTERED"})
            body = json.dumps({"values": [[after]]})
            proc = gws_run(
                ["sheets", "spreadsheets", "values", "update", "--params", params, "--json", body],
                timeout=180,
            )
            if proc.returncode != 0:
                raise SystemExit(f"internal link update failed: {proc.stderr.strip()}")
        results.append({"row": row_number, "target": target, "changed": changed})

    readback = read_tab()
    for result in results:
        row = readback[result["row"] - 1]
        value = row[idx["internal_links_from"]] if idx["internal_links_from"] < len(row) else ""
        if norm_url(source_url) not in {norm_url(link) for link in split_links(value)}:
            raise SystemExit(f"internal link readback failed for {result['target']}")
        result["readback"] = value
    return results


def find_match(headers: list[str], rows: list[list[str]], payload: dict[str, str]) -> tuple[int | None, dict[str, str] | None]:
    idx = {h: i for i, h in enumerate(headers)}
    target_slug = norm_url(payload.get("target_slug", ""))
    published_url = norm_url(payload.get("published_url", ""))
    canonical_url = norm_url(payload.get("canonical_url", ""))
    wp_object_id = (payload.get("wp_object_id") or "").strip()

    for row_number, raw in enumerate(rows[1:], start=2):
        row = {headers[i]: raw[i] if i < len(raw) else "" for i in range(len(headers))}
        if wp_object_id and (row.get("wp_object_id") or "").strip() == wp_object_id:
            return row_number, row
        if published_url and norm_url(row.get("published_url", "")) == published_url:
            return row_number, row
        if canonical_url and norm_url(row.get("canonical_url", "")) == canonical_url:
            return row_number, row
        if target_slug and norm_url(row.get("target_slug", "")) == target_slug:
            return row_number, row
    return None, None


def build_payload(args: argparse.Namespace) -> dict[str, str]:
    status = (args.status or "published").strip()
    published_url_arg = (args.published_url or "").strip()
    today = (args.published_date or "").strip()
    if not today and status == "published" and published_url_arg:
        today = dt.date.today().isoformat()
    target_slug = norm_url(args.target_slug or args.published_url or args.canonical_url)
    published_url = published_url_arg
    canonical_url = (args.canonical_url or published_url).strip()
    wp_object_id = (args.wp_object_id or "").strip()
    content_key = (args.content_key or "").strip()
    if not content_key:
        content_key = f"DEMAND-{wp_object_id}" if wp_object_id else f"DEMAND-{target_slug.strip('/').replace('/', '-')}"
    return {
        "content_key": content_key,
        "title": (args.title or "").strip(),
        "content_family": "demand",
        "subtype": "demand_page",
        "status": status,
        "current_or_future": (args.current_or_future or "current").strip(),
        "primary_keyword": (args.primary_keyword or "").strip(),
        "secondary_keywords": (args.secondary_keywords or "").strip(),
        "topic_cluster": (args.topic_cluster or "").strip(),
        "search_intent": (args.search_intent or "").strip(),
        "funnel_stage": (args.funnel_stage or "").strip(),
        "canonical_url": canonical_url,
        "target_slug": target_slug,
        "wp_object_id": wp_object_id,
        "wp_draft_url": (args.wp_draft_url or "").strip(),
        "published_url": published_url,
        "published_date": today,
        "scheduled_publish_date": (args.scheduled_publish_date or "").strip(),
        "owner": (args.owner or "").strip(),
        "priority": (args.priority or "").strip(),
        "refresh_status": (args.refresh_status or "").strip(),
        "refresh_reason": (args.refresh_reason or "").strip(),
        "refresh_priority": (args.refresh_priority or "").strip(),
        "refresh_due_date": (args.refresh_due_date or "").strip(),
        "refresh_completed_on": (args.refresh_completed_on or "").strip(),
        "source_sheet_id": (args.source_sheet_id or "demand-page-skill-2026-04-29").strip(),
    }


def merge_row(headers: list[str], existing: dict[str, str] | None, payload: dict[str, str]) -> list[str]:
    merged = dict(existing or {})
    for key, value in payload.items():
        if value != "":
            merged[key] = value
        elif key not in merged:
            merged[key] = ""
    return [merged.get(h, "") for h in headers]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--published-url", required=True)
    ap.add_argument("--target-slug", required=True)
    ap.add_argument("--wp-object-id", required=True)
    ap.add_argument("--primary-keyword", default="")
    ap.add_argument("--secondary-keywords", default="")
    ap.add_argument("--topic-cluster", default="")
    ap.add_argument("--search-intent", default="")
    ap.add_argument("--funnel-stage", default="")
    ap.add_argument("--canonical-url", default="")
    ap.add_argument("--wp-draft-url", default="")
    ap.add_argument("--published-date", default="")
    ap.add_argument("--scheduled-publish-date", default="")
    ap.add_argument("--owner", default="")
    ap.add_argument("--priority", default="")
    ap.add_argument("--refresh-status", default="")
    ap.add_argument("--refresh-reason", default="")
    ap.add_argument("--refresh-priority", default="")
    ap.add_argument("--refresh-due-date", default="")
    ap.add_argument("--refresh-completed-on", default="")
    ap.add_argument("--source-sheet-id", default="")
    ap.add_argument("--content-key", default="")
    ap.add_argument("--status", default="published")
    ap.add_argument("--current-or-future", default="current")
    ap.add_argument("--internal-link-source", default="")
    ap.add_argument("--internal-link-targets-json", default="")
    args = ap.parse_args()

    rows = read_tab()
    if not rows:
        raise SystemExit("sheet is empty")
    headers = rows[0]
    payload = build_payload(args)
    row_number, existing = find_match(headers, rows, payload)
    row_values = merge_row(headers, existing, payload)

    if row_number is None:
        append_row(row_values)
        action = "appended"
    else:
        update_row(row_number, row_values)
        action = "updated"

    readback = read_tab()
    headers2 = readback[0]
    idx = {h: i for i, h in enumerate(headers2)}
    matched_row_number, _ = find_match(headers2, readback, payload)
    summary = {
        "action": action,
        "row_number": matched_row_number,
        "content_key": payload["content_key"],
        "published_url": payload["published_url"],
        "target_slug": payload["target_slug"],
        "wp_object_id": payload["wp_object_id"],
        "readback": {},
    }
    if matched_row_number:
        raw = readback[matched_row_number - 1]
        for field in (
            "content_key",
            "title",
            "status",
            "current_or_future",
            "canonical_url",
            "target_slug",
            "wp_object_id",
            "wp_draft_url",
            "published_url",
            "published_date",
            "source_sheet_id",
        ):
            summary["readback"][field] = raw[idx[field]] if idx[field] < len(raw) else ""
    if args.internal_link_source and args.internal_link_targets_json:
        targets = json.loads(args.internal_link_targets_json)
        if not isinstance(targets, list) or not all(isinstance(target, str) for target in targets):
            raise SystemExit("--internal-link-targets-json must be a JSON array of URLs")
        summary["internal_link_updates"] = update_internal_link_sources(args.internal_link_source, targets)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
