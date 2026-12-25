#!/usr/bin/env python3
"""Watchdog: no demand page may sit unpublished for long.

Belt and braces behind the wrapper's failsafe trap. If the whole machine is
rebooted, the wrapper is SIGKILLed, or a future edit re-introduces a path that
strands a page, this detects it within one interval after the grace period.

A page is considered STRANDED when all of these hold:
  * WP status is draft and its template is demand.php
  * a pre-refresh backup bundle exists for that post id whose source_status is
    publish (proof it was live before the refresh touched it)
  * the live URL returns something other than 200
  * it has been in that state longer than --grace-minutes

Stranded pages are restored from their newest backup via ensure_page_live.py,
which alerts #errors on both success and failure.

Read-only by default; pass --apply to restore.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

import requests

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
WP_BASE = "https://company.example/wp-json/wp/v2"
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
BACKUP_DIR = VAULT / "Efforts/YourCompany/Marketing/Demand Refresh Backups"
ENSURE = Path(__file__).with_name("ensure_page_live.py")
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


# Bounded, labelled credential read (see credential_read.py). A failed read
# raises CredentialUnavailable with a constant category, never a bare
# CalledProcessError, and never exposes a value.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from credential_read import CredentialUnavailable, get_secret  # noqa: E402

def backup_index() -> dict[int, Path]:
    idx: dict[int, tuple[float, Path]] = {}
    for f in BACKUP_DIR.glob("*.md"):
        try:
            head = f.read_text(errors="ignore")[:3000]
        except Exception:
            continue
        m = re.search(r"source_post_id:\s*(\d+)", head)
        s = re.search(r"source_status:\s*(\S+)", head)
        if not m or not s or s.group(1).strip('"') != "publish":
            continue
        pid = int(m.group(1))
        mtime = f.stat().st_mtime
        if pid not in idx or mtime > idx[pid][0]:
            idx[pid] = (mtime, f)
    return {k: v[1] for k, v in idx.items()}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--grace-minutes", type=int, default=45)
    args = ap.parse_args()

    try:
        auth = (get_secret("yourco-wp-username"), get_secret("yourco-wp-app-password"))
    except CredentialUnavailable as exc:
        # Bounded, labelled failure; exit 3 = credential unavailable (no value exposed).
        print(str(exc), file=sys.stderr)
        return 3
    backups = backup_index()

    drafts: list[dict] = []
    page = 1
    while True:
        r = requests.get(
            f"{WP_BASE}/pages",
            auth=auth,
            params={
                "status": "draft",
                "per_page": 100,
                "page": page,
                "_fields": "id,slug,status,modified_gmt,template",
            },
            timeout=60,
        )
        if r.status_code != 200:
            break
        batch = r.json()
        drafts.extend([p for p in batch if p.get("template") == "demand.php"])
        if len(batch) < 100:
            break
        page += 1

    now = dt.datetime.now(dt.timezone.utc)
    stranded = []
    for p in drafts:
        if p["id"] not in backups:
            continue
        try:
            mod = dt.datetime.fromisoformat(p["modified_gmt"]).replace(
                tzinfo=dt.timezone.utc
            )
        except Exception:
            continue
        if (now - mod).total_seconds() < args.grace_minutes * 60:
            continue
        url = f"https://company.example/{p['slug']}/"
        try:
            code = requests.get(url, headers=UA, timeout=30, allow_redirects=True).status_code
        except Exception:
            code = 0
        if code == 200:
            continue
        stranded.append({"id": p["id"], "slug": p["slug"], "url": url, "http": code,
                         "backup": str(backups[p["id"]]), "modified_gmt": p["modified_gmt"]})

    print(json.dumps({"stranded": len(stranded), "pages": stranded}, indent=1))

    if not stranded or not args.apply:
        return 0

    failed = 0
    for s in stranded:
        rc = subprocess.run(
            [
                "python3", str(ENSURE),
                "--post-id", str(s["id"]),
                "--backup-path", s["backup"],
                "--url", s["url"],
                "--content-from-backup",
                "--reason", f"draft_watchdog: stranded in draft since {s['modified_gmt']}Z, live HTTP {s['http']}",
            ],
            capture_output=True, text=True,
        )
        print(s["slug"], rc.returncode, rc.stdout.strip()[:200])
        if rc.returncode != 0:
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
