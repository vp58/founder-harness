#!/usr/bin/env python3
"""Fail-safe: guarantee a demand page is LIVE (status=publish, URL 200).

Failure mode this prevents:
The refresh pipeline should edit the LIVE page in place and keep it published
throughout the refresh. Availability is the highest priority
for the duration of the run. A failed refresh can otherwise
leave a page in draft and cause the live URL to return HTTP 404.
Always verify the public URL before reporting that the prior
version remains available.

This script is the guaranteed restore. It is called:
  * from the wrapper's EXIT/ERR trap (any failure, timeout, or kill), and
  * from the standalone draft watchdog LaunchAgent (belt and braces).

Behaviour:
  1. GET the page. If status == publish AND the live URL returns 200, exit 0
     (nothing to do, no noise).
  2. Otherwise restore: if a backup bundle is given and parses, PATCH the full
     pre-refresh payload back (content, title, slug, featured_media, meta) with
     status=publish. If no usable backup, PATCH status=publish only, so the
     page is at least live with its current (possibly mid-refresh) content.
  3. Re-verify the live URL is 200 with the expected slug.
  4. Alert #errors either way (restored, or could not restore). Silence is the
     failure mode we are eliminating, so this alert is not optional.

Exit codes: 0 = page is live, 1 = page is NOT live (loud alert sent).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
WP_BASE = "https://company.example/wp-json/wp/v2"
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
SEND_MSG = VAULT / "x_System/Scripts/notify.py"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"}


# Bounded, labelled credential read (see credential_read.py). A failed read
# raises CredentialUnavailable with a constant category, never a bare
# CalledProcessError, and never exposes a value.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from credential_read import CredentialUnavailable, get_secret  # noqa: E402

def alert(message: str) -> None:
    """Post to #errors. Never raises; alerting must not break the restore."""
    import os as _os
    if _os.environ.get("DP_SUPPRESS_ALERT") == "1":
        # Bulk backfill mode: the caller posts one summary instead of N alerts.
        return
    try:
        env = {"SUPPRESS_AGENT_NOTIFICATIONS": "0"}
        import os

        e = dict(os.environ)
        e.update(env)
        subprocess.run(
            [
                "python3",
                str(SEND_MSG),
                "--channel-id",
                "errors",
                "--mention-owner",
                "--message",
                message,
            ],
            capture_output=True,
            text=True,
            timeout=60,
            env=e,
        )
    except Exception:
        pass


def load_backup_payload(backup_path: str) -> dict | None:
    try:
        text = Path(backup_path).read_text()
    except Exception:
        return None
    m = re.search(r"## Restore Payload\s+```json\n(.*?)\n```", text, re.DOTALL)
    if not m:
        return None
    try:
        payload = json.loads(m.group(1))
    except Exception:
        return None
    payload["status"] = "publish"
    # date/date_gmt are informational in the bundle; re-sending them is safe but
    # unnecessary and occasionally rejected. Drop them.
    payload.pop("date", None)
    payload.pop("date_gmt", None)
    return payload


def live_status(url: str) -> int:
    try:
        r = requests.get(url, headers=UA, timeout=30, allow_redirects=True)
        return r.status_code
    except Exception:
        return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--post-id", required=True)
    ap.add_argument("--post-type", default="pages", choices=["pages", "posts"],
                    help="WP REST collection; blog-refresh operates on posts")
    ap.add_argument("--backup-path", default="")
    ap.add_argument("--reason", default="unspecified")
    ap.add_argument("--url", default="")
    ap.add_argument(
        "--content-from-backup",
        action="store_true",
        help="restore the full pre-refresh content, not just status=publish",
    )
    args = ap.parse_args()

    pid = args.post_id
    try:
        auth = (get_secret("yourco-wp-username"), get_secret("yourco-wp-app-password"))
    except CredentialUnavailable as exc:
        # Bounded failure: the restore cannot run, so say
        # so loudly with a constant category instead of dying on a traceback.
        # The public live check needs no credential, so still report it.
        code = live_status(args.url) if args.url else 0
        print(str(exc), file=sys.stderr)
        alert(
            ":warning: **Demand page FAILSAFE COULD NOT RUN (credential read failed)**\n"
            f"**Page:** {args.url or 'post ' + str(pid)}\n"
            f"**Post id:** {pid}\n"
            f"**Trigger:** {args.reason}\n"
            f"**Credential:** `{exc.name}` category `{exc.category}` on host `{exc.host}`\n"
            f"**Public live check:** HTTP {code or 'not checked'}\n"
            f"**Content rollback:** NOT performed. Backup: `{args.backup_path or 'none'}`\n"
            "The page may still carry this run's partial content. "
            + ("host_disk_full means free disk on that host first; the credential itself is not the fault."
               if exc.category == "host_disk_full" else
               "Diagnose per credential-access/SKILL.md; never route around the reader.")
        )
        print(json.dumps({"ok": code == 200, "action": "credential_unavailable",
                          "category": exc.category, "post_id": pid, "http": code}))
        return 0 if code == 200 else 1

    r = requests.get(
        f"{WP_BASE}/{args.post_type}/{pid}",
        auth=auth,
        params={"context": "edit", "_fields": "id,status,slug,link"},
        timeout=30,
    )
    r.raise_for_status()
    page = r.json()
    slug = page.get("slug", "")
    url = args.url or f"https://company.example/{slug}/"

    # Short-circuit ONLY when we are not being asked to roll content back.
    # When pipelines edit published pages in place, the page is normally
    # already live when a run fails; the thing that still needs undoing is the
    # half-written CONTENT. Short-circuiting on status alone would have made
    # this failsafe a no-op in exactly the case it now exists for.
    restore_content = bool(args.content_from_backup and args.backup_path)
    if page.get("status") == "publish" and not restore_content:
        code = live_status(url)
        if code == 200:
            print(json.dumps({"ok": True, "action": "none", "post_id": pid, "url": url}))
            return 0

    # --- restore ---
    payload = None
    if restore_content:
        payload = load_backup_payload(args.backup_path)
    if payload is None:
        payload = {"status": "publish"}

    pr = requests.post(f"{WP_BASE}/{args.post_type}/{pid}", auth=auth, json=payload, timeout=60)
    ok_patch = pr.status_code < 300

    time.sleep(5)
    code = live_status(url)
    # one retry: WP object caches can lag a few seconds
    if code != 200:
        time.sleep(15)
        code = live_status(url)

    mode = "full pre-refresh content" if len(payload) > 1 else "status=publish only"
    if ok_patch and code == 200:
        alert(
            ":shield: **Demand page FAILSAFE RESTORE fired**\n"
            f"**Page:** {url}\n"
            f"**Post id:** {pid}\n"
            f"**Trigger:** {args.reason}\n"
            f"**Restored:** {mode}\n"
            "**Live check:** HTTP 200 confirmed. The page is back up.\n"
            "The refresh run itself failed. Investigate the run, not the page."
        )
        print(json.dumps({"ok": True, "action": "restored", "post_id": pid, "url": url}))
        return 0

    alert(
        ":rotating_light: **DEMAND PAGE IS DOWN AND THE FAILSAFE COULD NOT RESTORE IT**\n"
        f"**Page:** {url}\n"
        f"**Post id:** {pid}\n"
        f"**Trigger:** {args.reason}\n"
        f"**PATCH ok:** {ok_patch} (HTTP {pr.status_code})\n"
        f"**Live check:** HTTP {code}\n"
        f"**Backup:** `{args.backup_path or 'none'}`\n"
        "MANUAL ACTION REQUIRED: this URL is serving a 404 to real traffic."
    )
    print(
        json.dumps(
            {"ok": False, "action": "restore_failed", "post_id": pid, "url": url, "http": code}
        )
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
