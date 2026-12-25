#!/usr/bin/env python3
"""Save a rollback bundle for a live YourCompany demand page before refresh.

The bundle is the canonical rollback source for the demand-page refresh loop.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import requests

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
WP_BASE = "https://company.example/wp-json/wp/v2"
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
BACKUP_DIR = VAULT / "Efforts/YourCompany/Marketing/Demand Refresh Backups"


# Bounded, labelled credential read (see credential_read.py). A failed read
# raises CredentialUnavailable with a constant category, never a bare
# CalledProcessError, and never exposes a value.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from credential_read import CredentialUnavailable, get_secret  # noqa: E402

def fetch_page(post_id: int, auth: tuple[str, str]) -> dict:
    r = requests.get(
        f"{WP_BASE}/pages/{post_id}",
        auth=auth,
        params={"context": "edit"},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def fetch_media(media_id: int, auth: tuple[str, str]) -> dict | None:
    if not media_id:
        return None
    r = requests.get(f"{WP_BASE}/media/{media_id}", auth=auth, timeout=30)
    if r.status_code != 200:
        return None
    return r.json()


def sanitize_slug(value: str) -> str:
    return value.strip().strip("/")


def build_restore_payload(page: dict) -> dict:
    payload = {
        "title": page.get("title", {}).get("raw") or page.get("title", {}).get("rendered", ""),
        "slug": page.get("slug", ""),
        "status": page.get("status", "publish"),
        "content": page.get("content", {}).get("raw") or "",
        "featured_media": page.get("featured_media", 0),
        "excerpt": page.get("excerpt", {}).get("raw") or "",
        "date": page.get("date"),
        "date_gmt": page.get("date_gmt"),
        "template": page.get("template") or "demand.php",
    }
    if "meta" in page:
        payload["meta"] = page.get("meta")
    return payload


def dump_json(value: object) -> str:
    return json.dumps(value, indent=2, ensure_ascii=True, sort_keys=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--post-id", type=int, required=True)
    ap.add_argument("--run-id", default="")
    ap.add_argument("--sheet-row", default="")
    args = ap.parse_args()

    try:
        auth = (get_secret("yourco-wp-username"), get_secret("yourco-wp-app-password"))
    except CredentialUnavailable as exc:
        # Bounded, labelled failure; exit 3 = credential unavailable (no value exposed).
        print(str(exc), file=sys.stderr)
        return 3
    page = fetch_page(args.post_id, auth)
    slug = sanitize_slug(page.get("slug", f"page-{args.post_id}"))
    today = dt.date.today().isoformat()
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = BACKUP_DIR / f"{today} {slug}.md"

    media = fetch_media(page.get("featured_media", 0), auth)
    restore_payload = build_restore_payload(page)
    source_url = page.get("link") or f"https://company.example/{slug}/"
    content_raw = page.get("content", {}).get("raw") or ""

    seo_snapshot = {
        k: v
        for k, v in page.items()
        if "seo" in k.lower() or "yoast" in k.lower() or k.lower().startswith("aioseo")
    }

    lines = [
        "---",
        f'title: "{slug} original demand-page backup"',
        f"date: {today}",
        f"source_url: {source_url}",
        f"source_post_id: {page.get('id')}",
        f"source_status: {page.get('status')}",
        f"source_slug: {slug}",
        f"source_template: {page.get('template') or 'demand.php'}",
        f"source_featured_media: {page.get('featured_media', 0)}",
        f'run_id: "{args.run_id}"',
        f'sheet_row: "{args.sheet_row}"',
        "backup_type: demand-page-original",
        f"source_seo_json: '{json.dumps(seo_snapshot, ensure_ascii=True)}'",
        "---",
        "",
        f"# Demand Page Original Backup: {slug}",
        "",
        "This file is the pre-refresh rollback source.",
        "",
        "## Source Summary",
        "",
        f"- URL: {source_url}",
        f"- Page ID: {page.get('id')}",
        f"- Status: {page.get('status')}",
        f"- Template: {page.get('template') or 'demand.php'}",
        f"- Featured media: {page.get('featured_media', 0)}",
        "",
        "## Raw HTML",
        "",
        "```html",
        content_raw,
        "```",
        "",
        "## Restore Payload",
        "",
        "```json",
        dump_json(restore_payload),
        "```",
        "",
        "## Featured Media Snapshot",
        "",
        "```json",
        dump_json(media or {}),
        "```",
        "",
        "## Source Page Snapshot",
        "",
        "```json",
        dump_json(page),
        "```",
        "",
    ]

    backup_path.write_text("\n".join(lines))

    result = {
        "ok": True,
        "backup_path": str(backup_path.resolve()),
        "post_id": page.get("id"),
        "slug": slug,
        "source_url": source_url,
    }
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

