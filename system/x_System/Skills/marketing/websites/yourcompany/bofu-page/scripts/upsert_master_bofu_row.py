#!/usr/bin/env python3
"""Upsert a BOFU hub or child row into the master YourCompany content sheet."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from gws_fallback import gws_run  # noqa: E402

SHEET_ID = "GOOGLE_FILE_ID"
TAB = "BOFU"
RANGE_READ = f"{TAB}!A1:AZ2000"
GWS_BIN = os.environ.get("GWS_BIN", "__HARNESS_HOME__/x_System/Scripts/gws")
GWS_CONFIG_DIR = os.environ.get(
    "GOOGLE_WORKSPACE_CLI_CONFIG_DIR",
    os.path.expanduser("~/.config/gws-work"),
)

MATCH_ORDER = ("content_key", "wp_object_id", "published_url", "canonical_url", "target_slug")
# Statuses that represent a failure/skip/anomaly. Whenever one of these is
# written, a dated human-readable reason MUST land in the notes column so the
# sheet itself shows which items were skipped and why.
ANOMALY_STATUSES = {"failed", "skipped", "blocked"}
# Refresh-* columns are owned exclusively by the future bofu-page-refresh skill.
# Create/publish flow must never write to them. They stay in PRESERVE_IF_BLANK
# so any existing sheet values are kept intact across upserts from this script.
REFRESH_COLUMNS = {
    "refresh_status",
    "refresh_reason",
    "refresh_priority",
    "refresh_due_date",
    "refresh_completed_on",
}
PRESERVE_IF_BLANK = {
    "scheduled_publish_date",
    "owner",
    "priority",
    "gsc_clicks",
    "gsc_impressions",
    "gsc_ctr",
    "gsc_position",
    "ga_sessions",
    "ga_signup_started",
    "ga_signup_completed",
    "ga_contact_sales_clicks",
    "notes",
    "last_updated",
    "child_count",
} | REFRESH_COLUMNS


def gws_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = GWS_CONFIG_DIR
    return env


def read_tab() -> list[list[str]]:
    proc = gws_run(
        ["sheets", "+read", "--spreadsheet", SHEET_ID, "--range", RANGE_READ],
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gws sheets +read failed: {proc.stderr.strip()}")
    body = proc.stdout
    json_start = body.find("{")
    if json_start < 0:
        raise SystemExit(f"gws sheets +read produced no JSON: {body[:300]}")
    data = json.loads(body[json_start:])
    return data.get("values", [])


def update_row(row_number: int, last_col_letter: str, row_values: list[str]) -> None:
    cell_range = f"{TAB}!A{row_number}:{last_col_letter}{row_number}"
    params = json.dumps(
        {
            "spreadsheetId": SHEET_ID,
            "range": cell_range,
            "valueInputOption": "USER_ENTERED",
        }
    )
    body = json.dumps({"values": [row_values]})
    proc = gws_run(
        ["sheets", "spreadsheets", "values", "update", "--params", params, "--json", body],
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"row update failed: {proc.stderr.strip()}")


def append_row(last_col_letter: str, row_values: list[str]) -> None:
    params = json.dumps(
        {
            "spreadsheetId": SHEET_ID,
            "range": f"{TAB}!A:{last_col_letter}",
            "valueInputOption": "USER_ENTERED",
            "insertDataOption": "INSERT_ROWS",
        }
    )
    body = json.dumps({"values": [row_values]})
    proc = gws_run(
        ["sheets", "spreadsheets", "values", "append", "--params", params, "--json", body],
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"row append failed: {proc.stderr.strip()}")


def col_letter(idx_zero_based: int) -> str:
    n = idx_zero_based + 1
    letters = ""
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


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


def stringify(value: object) -> str:
    return "" if value is None else str(value).strip()


def build_content_key(args: argparse.Namespace) -> str:
    if args.content_key:
        return args.content_key.strip()
    row_type = (args.bofu_row_type or args.subtype or "child").strip().lower()
    object_id = stringify(args.wp_object_id)
    slug_source = stringify(args.target_slug or args.hub_slug).strip("/").replace("/", "-")
    if row_type == "hub":
        suffix = object_id or slug_source
        return f"BOFU-HUB-{suffix}"
    suffix = object_id or slug_source
    return f"BOFU-CHILD-{suffix}"


def build_payload(args: argparse.Namespace) -> dict[str, str]:
    row_type = (args.bofu_row_type or args.subtype or "child").strip().lower()
    status = stringify(args.status or "planned")
    current_or_future = stringify(args.current_or_future)
    if not current_or_future:
        current_or_future = "current" if status == "published" else "future"
    published_url = stringify(args.published_url)
    canonical_url = stringify(args.canonical_url or published_url)
    target_slug = norm_url(args.target_slug or published_url or canonical_url)
    hub_slug = stringify(args.hub_slug)
    cluster_name = stringify(args.cluster_name or hub_slug)
    today = dt.date.today().isoformat()
    published_date = stringify(args.published_date or (today if status == "published" else ""))
    wp_object_id = stringify(args.wp_object_id)
    hub_id = stringify(args.hub_id or (wp_object_id if row_type == "hub" else ""))
    parent_hub_url = stringify(args.parent_hub_url or (published_url if row_type == "hub" else ""))
    payload = {
        "content_key": build_content_key(args),
        "title": stringify(args.title),
        "content_family": "bofu",
        "subtype": stringify(args.subtype or row_type),
        "status": status,
        "current_or_future": current_or_future,
        "primary_keyword": stringify(args.primary_keyword),
        "secondary_keywords": stringify(args.secondary_keywords),
        "topic_cluster": stringify(args.topic_cluster or cluster_name),
        "search_intent": stringify(args.search_intent),
        "funnel_stage": stringify(args.funnel_stage or "bofu"),
        "canonical_url": canonical_url,
        "target_slug": target_slug,
        "wp_object_id": wp_object_id,
        "wp_draft_url": stringify(args.wp_draft_url),
        "published_url": published_url,
        "published_date": published_date,
        "scheduled_publish_date": stringify(args.scheduled_publish_date),
        "owner": stringify(args.owner),
        "priority": stringify(args.priority),
        # refresh_* columns intentionally omitted, see REFRESH_COLUMNS comment above.
        # The future bofu-page-refresh skill owns those writes.
        "source_sheet_id": stringify(args.source_sheet_id or "bofu-skill-2026-04-29"),
        "source_tab": stringify(args.source_tab or hub_slug),
        "source_row_id": stringify(args.source_row_id or wp_object_id or "planned"),
        "gsc_clicks": stringify(args.gsc_clicks),
        "gsc_impressions": stringify(args.gsc_impressions),
        "gsc_ctr": stringify(args.gsc_ctr),
        "gsc_position": stringify(args.gsc_position),
        "ga_sessions": stringify(args.ga_sessions),
        "ga_signup_started": stringify(args.ga_signup_started),
        "ga_signup_completed": stringify(args.ga_signup_completed),
        "ga_contact_sales_clicks": stringify(args.ga_contact_sales_clicks),
        "notes": stringify(args.notes),
        "last_updated": stringify(args.last_updated or today),
        "bofu_row_type": row_type,
        "hub_slug": hub_slug,
        "hub_id": hub_id,
        "parent_hub_title": stringify(args.parent_hub_title),
        "parent_hub_url": parent_hub_url,
        "cluster_name": cluster_name,
        "child_count": stringify(args.child_count),
        "research_status": stringify(args.research_status),
        "working_doc": stringify(args.working_doc),
    }
    return payload


def apply_anomaly_note(payload: dict[str, str], existing: dict[str, str] | None, anomaly_reason: str) -> None:
    """If status is failed/skipped/blocked, force a dated reason into notes.

    Appends to (never overwrites) any existing notes, and is idempotent: if the
    same reason text is already present in the notes, nothing is added.
    """
    status = payload.get("status", "")
    if status not in ANOMALY_STATUSES:
        return
    reason = (anomaly_reason or payload.get("notes") or "").strip()
    if not reason:
        reason = f"status set to {status} with no reason provided (fill in)"
    existing_notes = (existing or {}).get("notes", "").strip()
    if reason in existing_notes:
        payload["notes"] = existing_notes
        return
    today = dt.date.today().isoformat()
    note_line = f"{today}: {status.upper()}: {reason}"
    payload["notes"] = f"{existing_notes} | {note_line}" if existing_notes else note_line


def find_match(headers: list[str], rows: list[list[str]], payload: dict[str, str]) -> tuple[int | None, dict[str, str] | None]:
    idx = {h: i for i, h in enumerate(headers)}
    normalized = dict(payload)
    for key in ("published_url", "canonical_url", "target_slug"):
        normalized[key] = norm_url(payload.get(key, ""))
    for row_number, raw in enumerate(rows[1:], start=2):
        row = {headers[i]: raw[i] if i < len(raw) else "" for i in range(len(headers))}
        for key in MATCH_ORDER:
            want = payload.get(key, "").strip()
            if not want:
                continue
            have = row.get(key, "").strip()
            if key in {"published_url", "canonical_url", "target_slug"}:
                if norm_url(have) == normalized[key]:
                    return row_number, row
            elif have == want:
                return row_number, row
    return None, None


def merge_row(headers: list[str], existing: dict[str, str] | None, payload: dict[str, str]) -> list[str]:
    merged = dict(existing or {})
    for header in headers:
        incoming = payload.get(header, "")
        if incoming != "":
            merged[header] = incoming
        elif header not in merged:
            merged[header] = ""
        elif header in PRESERVE_IF_BLANK:
            continue
    return [merged.get(h, "") for h in headers]


def summary_fields(headers: list[str]) -> list[str]:
    preferred = [
        "content_key",
        "title",
        "status",
        "current_or_future",
        "target_slug",
        "wp_object_id",
        "wp_draft_url",
        "published_url",
        "hub_slug",
        "hub_id",
        "cluster_name",
        "research_status",
        "working_doc",
    ]
    return [field for field in preferred if field in headers]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtype", default="")
    ap.add_argument("--status", default="planned")
    ap.add_argument("--current-or-future", default="")
    ap.add_argument("--primary-keyword", default="")
    ap.add_argument("--secondary-keywords", default="")
    ap.add_argument("--topic-cluster", default="")
    ap.add_argument("--search-intent", default="")
    ap.add_argument("--funnel-stage", default="")
    ap.add_argument("--canonical-url", default="")
    ap.add_argument("--target-slug", default="")
    ap.add_argument("--wp-object-id", default="")
    ap.add_argument("--wp-draft-url", default="")
    ap.add_argument("--published-url", default="")
    ap.add_argument("--published-date", default="")
    ap.add_argument("--scheduled-publish-date", default="")
    ap.add_argument("--owner", default="")
    ap.add_argument("--priority", default="")
    # No --refresh-* args. Refresh columns are owned by the future bofu-page-refresh skill;
    # this create/publish helper must not touch them.
    ap.add_argument("--source-sheet-id", default="")
    ap.add_argument("--source-tab", default="")
    ap.add_argument("--source-row-id", default="")
    ap.add_argument("--gsc-clicks", default="")
    ap.add_argument("--gsc-impressions", default="")
    ap.add_argument("--gsc-ctr", default="")
    ap.add_argument("--gsc-position", default="")
    ap.add_argument("--ga-sessions", default="")
    ap.add_argument("--ga-signup-started", default="")
    ap.add_argument("--ga-signup-completed", default="")
    ap.add_argument("--ga-contact-sales-clicks", default="")
    ap.add_argument("--notes", default="")
    ap.add_argument(
        "--anomaly-reason",
        default="",
        help="Human-readable reason recorded in notes when status is failed/skipped/blocked",
    )
    ap.add_argument("--last-updated", default="")
    ap.add_argument("--bofu-row-type", default="")
    ap.add_argument("--hub-slug", default="")
    ap.add_argument("--hub-id", default="")
    ap.add_argument("--parent-hub-title", default="")
    ap.add_argument("--parent-hub-url", default="")
    ap.add_argument("--cluster-name", default="")
    ap.add_argument("--child-count", default="")
    ap.add_argument("--research-status", default="")
    ap.add_argument("--working-doc", default="")
    ap.add_argument("--content-key", default="")
    args = ap.parse_args()

    rows = read_tab()
    if not rows:
        raise SystemExit("sheet is empty")
    headers = rows[0]
    payload = build_payload(args)
    row_number, existing = find_match(headers, rows, payload)
    apply_anomaly_note(payload, existing, args.anomaly_reason)
    row_values = merge_row(headers, existing, payload)
    last_col = col_letter(len(headers) - 1)

    if row_number is None:
        append_row(last_col, row_values)
        action = "appended"
    else:
        update_row(row_number, last_col, row_values)
        action = "updated"

    readback = read_tab()
    rb_headers = readback[0]
    matched_row_number, _ = find_match(rb_headers, readback, payload)
    idx = {h: i for i, h in enumerate(rb_headers)}
    summary = {
        "action": action,
        "row_number": matched_row_number,
        "content_key": payload["content_key"],
        "target_slug": payload["target_slug"],
        "wp_object_id": payload["wp_object_id"],
        "published_url": payload["published_url"],
        "readback": {},
    }
    if matched_row_number:
        raw = readback[matched_row_number - 1]
        for field in summary_fields(rb_headers):
            summary["readback"][field] = raw[idx[field]] if idx[field] < len(raw) else ""
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
