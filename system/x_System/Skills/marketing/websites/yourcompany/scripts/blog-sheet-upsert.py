#!/usr/bin/env python3
"""blog-sheet-upsert.py - Append or update a row in the Master Database sheet for a blog post.

Reads the WP post via REST API to derive title/slug/status/date/author/url,
then upserts a row in the "Blog Posts" tab of the master spreadsheet.

Idempotent: keyed by `content_key = BLOG-<slug>`. If the row exists, updates
in place (preserving any column the agent did not pass). If not, appends.

Refresh columns (refresh_status, refresh_reason, refresh_priority,
refresh_due_date, refresh_completed_on) are NEVER touched by this script;
they are managed by the refresh cron.

Usage:
    blog-sheet-upsert.py --wp-post-id 12345 \
        --primary-keyword "sop templates" \
        --secondary-keywords "standard operating procedures,sop examples" \
        --topic-cluster "Operations" \
        --search-intent informational \
        --funnel-stage tofu \
        --priority P2 \
        --subtype blog \
        --apply

Defaults to --dry-run. Pass --apply to write to the sheet.
"""

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

import requests

from gws_fallback import gws_run
from yourco_url_classifier import NonBlogURLError, assert_blog_post_url

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
SHEET_ID = "GOOGLE_FILE_ID"
TAB = "Blog Posts"
WP_BASE = "https://company.example/wp-json/wp/v2"

COL_NAMES = [
    "content_key", "title", "content_family", "subtype", "status", "current_or_future",
    "primary_keyword", "secondary_keywords", "topic_cluster", "search_intent", "funnel_stage",
    "canonical_url", "target_slug", "wp_object_id", "wp_draft_url", "published_url",
    "published_date", "scheduled_publish_date", "owner", "priority",
    "refresh_status", "refresh_reason", "refresh_priority", "refresh_due_date", "refresh_completed_on",
    "source_sheet_id", "source_tab",
]
REFRESH_COLS = {"refresh_status", "refresh_reason", "refresh_priority",
                "refresh_due_date", "refresh_completed_on"}

# These values are derived from the current WordPress object on every run.
# A blank value can be meaningful, such as clearing wp_draft_url after a post
# is published, so it must not be replaced with a stale value from the sheet.
WP_AUTHORITATIVE_COLS = {
    "title", "status", "current_or_future", "canonical_url", "target_slug",
    "wp_object_id", "wp_draft_url", "published_url", "published_date",
    "scheduled_publish_date", "owner",
}


def col_letter(idx_zero_based: int) -> str:
    n = idx_zero_based + 1
    s = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def sheet_read(rng: str):
    p = gws_run(
        ["sheets", "+read", "--spreadsheet", SHEET_ID, "--range", rng],
        timeout=30,
    )
    if p.returncode != 0:
        raise RuntimeError(f"gws +read failed: {p.stderr[:300]}")
    return json.loads(p.stdout).get("values", [])


def sheet_update(rng: str, values: list[list]):
    body = {"range": f"{TAB}!{rng}", "majorDimension": "ROWS", "values": values}
    payload = {"spreadsheetId": SHEET_ID, "range": f"{TAB}!{rng}",
               "valueInputOption": "USER_ENTERED"}
    p = gws_run(
        ["sheets", "spreadsheets", "values", "update",
         "--params", json.dumps(payload), "--json", json.dumps(body)],
        timeout=30,
    )
    if p.returncode != 0:
        raise RuntimeError(f"gws values update failed: {p.stderr[:300]}")


def sheet_append(values_row: list):
    body = {"values": [values_row], "majorDimension": "ROWS"}
    payload = {
        "spreadsheetId": SHEET_ID,
        "range": f"{TAB}!A1",
        "valueInputOption": "USER_ENTERED",
        "insertDataOption": "INSERT_ROWS",
    }
    p = gws_run(
        ["sheets", "spreadsheets", "values", "append",
         "--params", json.dumps(payload), "--json", json.dumps(body)],
        timeout=30,
    )
    if p.returncode != 0:
        raise RuntimeError(f"gws values append failed: {p.stderr[:300]}")
    return json.loads(p.stdout)


def find_row_by_content_key(content_key: str) -> Optional[int]:
    """Return 1-based row number of the row with the given content_key, or None."""
    rows = sheet_read(f"{TAB}!A1:A5000")
    for i, row in enumerate(rows, start=1):
        if row and row[0] == content_key:
            return i
    return None


def fetch_wp_post(post_id: int) -> dict:
    _get_secret = str(VAULT / "x_System/Scripts/get-secret.sh")
    user = subprocess.check_output([_get_secret, "yourco-wp-username"], text=True).strip()
    pw = subprocess.check_output([_get_secret, "yourco-wp-app-password"], text=True).strip()
    r = requests.get(f"{WP_BASE}/posts/{post_id}", auth=(user, pw),
                     params={"context": "edit"}, timeout=30)
    r.raise_for_status()
    post = r.json()
    # Look up author name
    author_id = post.get("author")
    author_name = ""
    if author_id:
        ar = requests.get(f"{WP_BASE}/users/{author_id}", auth=(user, pw), timeout=30)
        if ar.status_code == 200:
            author_name = ar.json().get("name", "")
    post["_author_name"] = author_name
    return post


def build_row_values(post: dict, args, existing_row: Optional[list] = None) -> dict:
    """Return a {col_name: value} dict, merging post fields, agent-provided args, and existing row.

    Refresh columns are NEVER touched here; they are excluded from the output dict so the
    caller can preserve them on update.
    """
    slug = post.get("slug", "")
    content_key = f"BLOG-{slug}"
    raw_status = post.get("status", "")
    if raw_status == "publish":
        status = "published"
        current_or_future = "current"
    elif raw_status == "future":
        status = "scheduled"
        current_or_future = "future"
    else:
        status = raw_status or "draft"
        current_or_future = "future"

    title = post.get("title", {}).get("rendered", "") or post.get("title", {}).get("raw", "")
    link = post.get("link", "")
    date_iso = (post.get("date") or "")[:10]

    target_slug = f"/{slug}/" if slug else ""
    canonical_url = link
    published_url = link if raw_status == "publish" else ""
    wp_object_id = str(post.get("id", ""))
    # WP draft preview URL is non-trivial; for drafts use the canonical edit-preview path.
    wp_draft_url = ""
    if raw_status != "publish":
        wp_draft_url = f"https://company.example/wp-admin/post.php?post={wp_object_id}&action=edit"

    scheduled_publish_date = date_iso if raw_status == "future" else ""
    published_date = date_iso if raw_status == "publish" else ""

    owner = args.owner or post.get("_author_name", "") or "the owner"

    # Agent-provided fields (with defaults)
    out = {
        "content_key": content_key,
        "title": title,
        "content_family": "blog",
        "subtype": args.subtype or "blog",
        "status": status,
        "current_or_future": current_or_future,
        "primary_keyword": args.primary_keyword or "",
        "secondary_keywords": args.secondary_keywords or "",
        "topic_cluster": args.topic_cluster or "",
        "search_intent": args.search_intent or "",
        "funnel_stage": args.funnel_stage or "",
        "canonical_url": canonical_url,
        "target_slug": target_slug,
        "wp_object_id": wp_object_id,
        "wp_draft_url": wp_draft_url,
        "published_url": published_url,
        "published_date": published_date,
        "scheduled_publish_date": scheduled_publish_date,
        "owner": owner,
        "priority": args.priority or "",
        # source_* fields are metadata about origin. Set only on new rows; preserved on update.
        "source_sheet_id": "" if existing_row is not None else "blog-skill-creation",
        "source_tab": "" if existing_row is not None else "blog",
    }

    # If updating an existing row, preserve any non-empty cell the agent left blank.
    if existing_row is not None:
        for i, col in enumerate(COL_NAMES):
            if col in REFRESH_COLS:
                continue
            existing_val = existing_row[i] if i < len(existing_row) else ""
            new_val = out.get(col, "")
            if col not in WP_AUTHORITATIVE_COLS and not new_val and existing_val:
                out[col] = existing_val
    return out


def render_full_row(values: dict, existing_row: Optional[list] = None) -> list[str]:
    """Build the full 27-column row, preserving refresh_* cols from existing_row if any."""
    row = []
    for col in COL_NAMES:
        if col in REFRESH_COLS and existing_row is not None:
            idx = COL_NAMES.index(col)
            row.append(existing_row[idx] if idx < len(existing_row) else "")
        else:
            row.append(values.get(col, ""))
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--wp-post-id", type=int, required=True)
    ap.add_argument("--primary-keyword", default="")
    ap.add_argument("--secondary-keywords", default="")
    ap.add_argument("--topic-cluster", default="")
    ap.add_argument("--search-intent", default="")
    ap.add_argument("--funnel-stage", default="")
    ap.add_argument("--priority", default="")
    ap.add_argument("--owner", default="")
    ap.add_argument("--subtype", default="blog",
                    help="Override default subtype (blog). Use 'case-study' for case studies.")
    ap.add_argument("--apply", action="store_true",
                    help="Mutate the sheet. Default is --dry-run.")
    args = ap.parse_args()

    post = fetch_wp_post(args.wp_post_id)
    slug = post.get("slug", "")
    content_key = f"BLOG-{slug}"
    print(f"WP post {args.wp_post_id}: slug={slug!r} status={post.get('status')!r} title={post.get('title',{}).get('rendered','')[:60]!r}")

    wp_type = post.get("type") or "post"
    if wp_type != "post":
        print(f"ABORT: WP post {args.wp_post_id} has type={wp_type!r}, not 'post'. "
              f"This script only seeds blog rows. Use the matching post-type seeder instead.",
              file=sys.stderr)
        return 2
    candidate_url = post.get("link") or f"/{slug}/"
    try:
        assert_blog_post_url(candidate_url)
    except NonBlogURLError as exc:
        print(f"ABORT: {exc}", file=sys.stderr)
        return 2

    existing_row_num = find_row_by_content_key(content_key)
    existing_row = None
    if existing_row_num:
        existing_full = sheet_read(f"{TAB}!A{existing_row_num}:AA{existing_row_num}")
        existing_row = existing_full[0] if existing_full else None
        print(f"Existing row found at row {existing_row_num} (will UPDATE)")
    else:
        print("No existing row (will APPEND)")

    values = build_row_values(post, args, existing_row=existing_row)
    full_row = render_full_row(values, existing_row=existing_row)

    print()
    print("--- proposed row ---")
    for col, val in zip(COL_NAMES, full_row):
        marker = "    " if not val else "OK  "
        if col in REFRESH_COLS:
            marker = "skip"
        print(f"  {marker} {col:<24} {str(val)[:80]}")

    if not args.apply:
        print()
        print("DRY RUN. Re-run with --apply to mutate the sheet.")
        return 0

    if existing_row_num:
        rng = f"A{existing_row_num}:AA{existing_row_num}"
        sheet_update(rng, [full_row])
        print(f"Updated row {existing_row_num}.")
    else:
        sheet_append(full_row)
        print("Appended new row.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
