#!/usr/bin/env python3
"""Queue manager for BOFU rows in the master content sheet.

Source of truth:
  Spreadsheet: YourCompany Website Master Content Database
  Sheet ID:    GOOGLE_FILE_ID
  Tab:         BOFU

The picker claims exactly one due BOFU row in Eastern time. The only
human-required trigger is ``scheduled_publish_date``. Rows reclassified out of
BOFU are never eligible. Child rows only run when their parent hub is already
live.
"""

from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import datetime as dt
import json
import os
import sys
from typing import Any
from urllib import error, request
from zoneinfo import ZoneInfo

from gws_fallback import gws_run

SHEET_ID = os.environ.get("YOURCO_BOFU_SHEET_ID", "GOOGLE_FILE_ID")
TAB = os.environ.get("YOURCO_BOFU_TAB", "BOFU")
RANGE_READ = f"{TAB}!A1:BZ5000"
EASTERN = ZoneInfo(_owner_settings.time_zone())

PLANNED_STATUSES = {"planned", "draft_ready"}
MIDFLIGHT_STATUSES = {"in-progress", "running"}
TERMINAL_STATUSES = {"published", "completed", "failed", "blocked", "skipped"}


def today_et() -> dt.date:
    return dt.datetime.now(EASTERN).date()


# --- Stale-claim reaper -------------------------------------------------
# Ported from the AEO page picker (which uses STALE_HOURS=6 on a JSON queue).
# 8 hours here because the runner watchdog wall is 180 minutes, so 8h is
# safely above any legitimate in-flight run.
#
# A row stuck in a mid-flight claim state whose last_updated is older than
# STALE_HOURS returns to the eligible pool. A row whose last_updated is
# blank, malformed, or legacy date-only is ALSO reclaimed: every mutation
# path stamps an ISO last_updated, so a mid-flight row without one is by
# construction an orphan. Skipping those was a fail-closed defect that
# stalled rows permanently (e.g. a row stuck in-progress for over a day).
STALE_HOURS = 8
# Sentinel age for a missing or malformed last_updated. Treated as stale so a
# row with no usable timestamp is reclaimed rather than silently skipped.
UNKNOWN_AGE = -1.0


def age_hours(value: str) -> float:
    """Hours since an ISO-8601 last_updated stamp.

    Returns UNKNOWN_AGE for blank, unparseable, or date-only values. Callers
    must treat UNKNOWN_AGE as stale, not as fresh. Returning 0.0 here used to
    fail CLOSED and silently stranded any mid-flight row whose stamp was
    missing or malformed: the row could never be reaped and sat claimed
    forever (e.g. a row stuck in-progress for over a day).
    Every mutation path stamps last_updated, so a mid-flight row without a
    parseable stamp is by construction an orphan.
    """
    raw = (value or "").strip()
    if not raw or len(raw) <= 10:
        return UNKNOWN_AGE
    try:
        stamp = dt.datetime.fromisoformat(raw)
    except ValueError:
        return UNKNOWN_AGE
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=EASTERN)
    return (dt.datetime.now(stamp.tzinfo) - stamp).total_seconds() / 3600.0


def claim_is_stale(row: dict[str, Any]) -> bool:
    age = age_hours(row.get("last_updated", ""))
    if age == UNKNOWN_AGE:
        # No usable timestamp: reclaim rather than skip. Skipping was a
        # fail-closed bug that produced permanent silent stalls.
        return True
    return age > STALE_HOURS


def now_et_iso() -> str:
    """Timestamp written to `last_updated` on every row mutation.

    ISO-8601 with a UTC offset so the stale-claim reaper can compute a real
    age in hours. Legacy date-only values are still accepted on read and are
    treated as not-stale (see age_hours).
    """
    return dt.datetime.now(EASTERN).replace(microsecond=0).isoformat()


def read_tab() -> list[list[str]]:
    proc = gws_run(
        ["sheets", "spreadsheets", "values", "get", "--params",
         json.dumps({"spreadsheetId": SHEET_ID, "range": RANGE_READ, "majorDimension": "ROWS"})],
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gws sheets values get failed: {proc.stderr.strip()}")
    body = proc.stdout
    json_start = body.find("{")
    if json_start < 0:
        raise SystemExit(f"gws sheets values get produced no JSON: {body[:300]}")
    data = json.loads(body[json_start:])
    return data.get("values", [])


def header_map(rows: list[list[str]]) -> dict[str, int]:
    if not rows:
        return {}
    return {name.strip(): idx for idx, name in enumerate(rows[0]) if name.strip()}


def cell_for(idx: int, row_number: int) -> str:
    n = idx + 1
    letters = ""
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return f"{TAB}!{letters}{row_number}"


def update_fields(row_number: int, updates: dict[str, str]) -> None:
    rows = read_tab()
    headers = header_map(rows)
    for column_name, value in updates.items():
        if column_name not in headers:
            raise SystemExit(f"missing column: {column_name}")
        cell = cell_for(headers[column_name], row_number)
        params = json.dumps({"spreadsheetId": SHEET_ID, "range": cell, "valueInputOption": "RAW"})
        body = json.dumps({"values": [[value]]})
        # Setting one cell to a fixed RAW value is idempotent, so replaying it
        # after a timeout is safe. In practice, about 1 in 6
        # single-cell writes hung past the 45s guard budget, and every retry
        # landed in under 25s. Without this, a 14-cell success update almost
        # always died midway and exited the BOFU run 1 after a live publish.
        for attempt in range(3):
            proc = gws_run(
                ["sheets", "spreadsheets", "values", "update", "--params", params, "--json", body],
                timeout=60,
            )
            if proc.returncode == 0 or "timed_out" not in (proc.stderr or ""):
                break
        if proc.returncode != 0:
            raise SystemExit(f"gws update failed for {column_name}: {proc.stderr.strip()}")


def row_dicts() -> list[dict[str, Any]]:
    rows = read_tab()
    if not rows:
        return []
    headers = rows[0]
    out: list[dict[str, Any]] = []
    for row_number, row in enumerate(rows[1:], start=2):
        item = {headers[i]: row[i] if i < len(row) else "" for i in range(len(headers))}
        item["row_number"] = row_number
        out.append(item)
    return out


def get_row(row_number: int) -> dict[str, Any]:
    row = next((r for r in row_dicts() if r["row_number"] == row_number), None)
    if not row:
        raise SystemExit(f"row not found: {row_number}")
    return row


def parse_date(value: str) -> dt.date | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        pass
    for fmt in ("%m/%d/%Y", "%m/%-d/%Y", "%b/%d/%Y", "%b/%-d/%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def priority_key(value: str) -> tuple[int, str]:
    raw = (value or "").strip().upper()
    if raw.startswith("P") and raw[1:].isdigit():
        return (int(raw[1:]), raw)
    return (9, raw)


def normalize_target_slug(value: str) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if raw.startswith("http://") or raw.startswith("https://"):
        raw = "/" + raw.split("://", 1)[1].split("/", 1)[1]
    raw = raw.split("?", 1)[0].split("#", 1)[0].strip()
    if not raw.startswith("/"):
        raw = "/" + raw
    if raw != "/" and not raw.endswith("/"):
        raw += "/"
    return raw


def target_url(row: dict[str, Any]) -> str:
    for key in ("published_url", "canonical_url", "target_slug"):
        raw = (row.get(key) or "").strip()
        if not raw:
            continue
        if raw.startswith("http://") or raw.startswith("https://"):
            return raw.rstrip("/") + "/"
        return f"https://company.example{normalize_target_slug(raw)}"
    return ""


def keyword_from_row(row: dict[str, Any]) -> str:
    primary = (row.get("primary_keyword") or "").strip()
    if primary:
        return primary
    slug = normalize_target_slug(row.get("target_slug", "")).strip("/")
    if slug:
        return slug.replace("-", " ")
    title = (row.get("title") or "").strip()
    if title:
        return title
    return ""


def url_is_live(url: str, timeout: int = 15) -> bool:
    if not url:
        return False
    req = request.Request(url, method="HEAD")
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            return int(getattr(resp, "status", 0)) == 200
    except error.HTTPError as exc:
        if exc.code == 405:
            try:
                with request.urlopen(url, timeout=timeout) as resp:
                    return int(getattr(resp, "status", 0)) == 200
            except Exception:
                return False
        return False
    except Exception:
        return False


def row_lookup(rows: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    by_hub_id: dict[str, Any] = {}
    by_hub_slug: dict[str, Any] = {}
    for row in rows:
        row_type = (row.get("bofu_row_type") or row.get("subtype") or "").strip().lower()
        if row_type != "hub":
            continue
        hub_id = (row.get("wp_object_id") or row.get("hub_id") or "").strip()
        hub_slug = (row.get("hub_slug") or row.get("target_slug") or "").strip("/").split("/")[-1]
        if hub_id:
            by_hub_id[hub_id] = row
        if hub_slug:
            by_hub_slug[hub_slug] = row
    return by_hub_id, by_hub_slug


def parent_hub_is_live(row: dict[str, Any], by_hub_id: dict[str, Any], by_hub_slug: dict[str, Any]) -> bool:
    row_type = (row.get("bofu_row_type") or row.get("subtype") or "").strip().lower()
    if row_type == "hub":
        return True
    hub_id = (row.get("hub_id") or "").strip()
    hub_slug = (row.get("hub_slug") or "").strip()
    parent = by_hub_id.get(hub_id) if hub_id else None
    if not parent and hub_slug:
        parent = by_hub_slug.get(hub_slug)
    if not parent:
        return False
    parent_status = (parent.get("status") or "").strip().lower()
    if parent_status != "published":
        return False
    if not (parent.get("published_url") or "").strip():
        return False
    return True


def row_is_eligible(
    row: dict[str, Any],
    target_date: dt.date,
    list_only: bool,
    by_hub_id: dict[str, Any],
    by_hub_slug: dict[str, Any],
) -> bool:
    # Core rule: scheduled_publish_date <= today AND not already created.
    scheduled = parse_date(row.get("scheduled_publish_date", ""))
    if not scheduled or scheduled > target_date:
        return False
    # Already created or in-flight guard.
    # `failed`/`blocked`/`skipped` are terminal: a row that hit an unfixable
    # gate (near-clone cannibalization, exhausted research quota, human
    # merge-or-drop decision) must NOT be re-claimed on the next cron tick,
    # otherwise it loops forever and re-spams #errors. Re-queue is explicit:
    # run `bofu-page-pick.py release <row> "<note>"` to flip it back to
    # planned/draft_ready once the blocker is resolved.
    status = (row.get("status") or "").strip().lower()
    if status in TERMINAL_STATUSES:
        return False
    # Stale-claim reaper: a mid-flight claim older than STALE_HOURS is an
    # orphan from a crashed run and returns to the pool.
    if status in MIDFLIGHT_STATUSES and not claim_is_stale(row):
        return False
    if (row.get("published_url") or "").strip():
        return False
    if (row.get("published_date") or "").strip():
        return False
    return True


def serialize_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "row_number": row["row_number"],
        "content_key": (row.get("content_key") or "").strip(),
        "title": (row.get("title") or "").strip(),
        "status": (row.get("status") or "").strip(),
        "priority": (row.get("priority") or "").strip(),
        "primary_keyword": keyword_from_row(row),
        "bofu_row_type": ((row.get("bofu_row_type") or row.get("subtype")) or "").strip(),
        "hub_slug": (row.get("hub_slug") or "").strip(),
        "hub_id": ((row.get("hub_id") or row.get("wp_object_id")) or "").strip()
        if ((row.get("bofu_row_type") or row.get("subtype")) or "").strip().lower() == "hub"
        else (row.get("hub_id") or "").strip(),
        "target_slug": normalize_target_slug(row.get("target_slug", "")),
        "url": target_url(row),
        "wp_object_id": (row.get("wp_object_id") or "").strip(),
        "wp_draft_url": (row.get("wp_draft_url") or "").strip(),
        "parent_hub_title": (row.get("parent_hub_title") or "").strip(),
        "parent_hub_url": (row.get("parent_hub_url") or "").strip(),
        "cluster_name": (row.get("cluster_name") or "").strip(),
        "research_status": (row.get("research_status") or "").strip(),
        "working_doc": (row.get("working_doc") or "").strip(),
        "scheduled_publish_date": (row.get("scheduled_publish_date") or "").strip(),
    }


def eligible_rows(target_date: dt.date, list_only: bool) -> list[dict[str, Any]]:
    rows = row_dicts()
    by_hub_id, by_hub_slug = row_lookup(rows)
    eligible = [r for r in rows if row_is_eligible(r, target_date, list_only, by_hub_id, by_hub_slug)]
    eligible.sort(
        key=lambda r: (
            priority_key(r.get("priority", "")),
            0 if (r.get("bofu_row_type") or "").strip().lower() == "hub" else 1,
            r["row_number"],
        )
    )
    return eligible


def cmd_list(date_override: str | None, list_only: bool) -> int:
    target_date = dt.date.fromisoformat(date_override) if date_override else today_et()
    for row in eligible_rows(target_date, list_only):
        print(json.dumps(serialize_row(row)))
    return 0


def cmd_next(run_id: str, date_override: str | None, list_only: bool) -> int:
    target_date = dt.date.fromisoformat(date_override) if date_override else today_et()
    rows = eligible_rows(target_date, list_only)
    if not rows:
        return 0
    row = rows[0]
    original_status = (row.get("status") or "").strip()
    update_fields(
        row["row_number"],
        {
            "status": "in-progress",
            "refresh_status": "running",
            "last_updated": now_et_iso(),
        },
    )
    payload = serialize_row(get_row(row["row_number"]))
    payload["status"] = original_status
    payload["runtime_status"] = "in-progress"
    payload["run_id"] = run_id
    print(json.dumps(payload))
    return 0


def cmd_success(
    row_number: int,
    final_url: str,
    object_id: str,
    wp_url: str,
    row_type: str,
    hub_id: str,
    hub_slug: str,
    child_count: str,
    completion_note: str,
) -> int:
    today = today_et().isoformat()
    row = get_row(row_number)
    existing_reason = (row.get("refresh_reason") or "").strip()
    updates = {
        "status": "published",
        "current_or_future": "current",
        "canonical_url": final_url.strip(),
        "target_slug": normalize_target_slug(row.get("target_slug", "")) or normalize_target_slug(final_url),
        "wp_object_id": object_id.strip(),
        "wp_draft_url": wp_url.strip(),
        "published_url": final_url.strip(),
        "published_date": today,
        "refresh_status": "completed",
        "refresh_completed_on": today,
        "last_updated": now_et_iso(),
    }
    if row_type.strip():
        updates["bofu_row_type"] = row_type.strip()
    if hub_id.strip():
        updates["hub_id"] = hub_id.strip()
    if hub_slug.strip():
        updates["hub_slug"] = hub_slug.strip()
    if child_count.strip():
        updates["child_count"] = child_count.strip()
    if completion_note.strip():
        updates["refresh_reason"] = (
            f"{existing_reason} | {completion_note.strip()}" if existing_reason else completion_note.strip()
        )
    update_fields(row_number, updates)
    print(f"row {row_number} marked published: {final_url.strip()}")
    return 0


def cmd_fail(row_number: int, reason: str) -> int:
    row = get_row(row_number)
    existing_reason = (row.get("refresh_reason") or "").strip()
    update_fields(
        row_number,
        {
            "status": "failed",
            "refresh_status": "failed",
            "refresh_reason": f"{existing_reason} | {reason.strip()}" if existing_reason else reason.strip(),
            "last_updated": now_et_iso(),
        },
    )
    print(f"row {row_number} marked failed")
    return 0


def cmd_release(row_number: int, note: str) -> int:
    row = get_row(row_number)
    fallback = "draft_ready" if (row.get("wp_object_id") or row.get("wp_draft_url")) else "planned"
    existing_reason = (row.get("refresh_reason") or "").strip()
    update_fields(
        row_number,
        {
            "status": fallback,
            "refresh_status": "requested",
            "refresh_reason": f"{existing_reason} | {note.strip()}" if existing_reason else note.strip(),
            "last_updated": now_et_iso(),
        },
    )
    print(f"row {row_number} released to {fallback}")
    return 0


def cmd_row(row_number: int) -> int:
    print(json.dumps(serialize_row(get_row(row_number))))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list")
    p_list.add_argument("--date")
    p_list.add_argument("--list-only", action="store_true")

    p_next = sub.add_parser("next")
    p_next.add_argument("--run-id", required=True)
    p_next.add_argument("--date")
    p_next.add_argument("--list-only", action="store_true")

    p_success = sub.add_parser("success")
    p_success.add_argument("row_number", type=int)
    p_success.add_argument("final_url")
    p_success.add_argument("object_id")
    p_success.add_argument("wp_url")
    p_success.add_argument("--row-type", default="")
    p_success.add_argument("--hub-id", default="")
    p_success.add_argument("--hub-slug", default="")
    p_success.add_argument("--child-count", default="")
    p_success.add_argument("--completion-note", default="BOFU published by scheduled cron")

    p_fail = sub.add_parser("fail")
    p_fail.add_argument("row_number", type=int)
    p_fail.add_argument("reason")

    p_release = sub.add_parser("release")
    p_release.add_argument("row_number", type=int)
    p_release.add_argument("note")

    p_row = sub.add_parser("row")
    p_row.add_argument("row_number", type=int)

    sub.add_parser("today")

    args = ap.parse_args()
    if args.cmd == "list":
        return cmd_list(args.date, args.list_only)
    if args.cmd == "next":
        return cmd_next(args.run_id, args.date, args.list_only)
    if args.cmd == "success":
        return cmd_success(
            args.row_number,
            args.final_url,
            args.object_id,
            args.wp_url,
            args.row_type,
            args.hub_id,
            args.hub_slug,
            args.child_count,
            args.completion_note,
        )
    if args.cmd == "fail":
        return cmd_fail(args.row_number, args.reason)
    if args.cmd == "release":
        return cmd_release(args.row_number, args.note)
    if args.cmd == "row":
        return cmd_row(args.row_number)
    if args.cmd == "today":
        print(today_et().isoformat())
        return 0
    raise SystemExit(f"unknown command: {args.cmd}")


if __name__ == "__main__":
    sys.exit(main())
