#!/usr/bin/env python3
"""
Meet Recordings folder reader.

Lists Google Meet recordings (video/mp4) and their Gemini-generated notes
(Google Docs) from the shared-drive "Meet Recordings" folder. This is an
ADDITIONAL call-recording source alongside any configured sources such as Attio, Gong, HubSpot and Zoom.

Folders scanned (both roots, recursively):
  "Meet Recordings"  GOOGLE_FILE_ID  (legacy flat folder)
  "Google Meet"      GOOGLE_FILE_ID  (current location; Google now
                     files each meeting into a per-meeting subfolder such as
                     "YourProduct Daily (recurring)")
  owner  you@company.example (WORK account, /u/1/ in the share URL)
  supportsAllDrives flags are mandatory.

A name-based allDrives sweep runs alongside the folder walk so Gemini Docs owned by a
colleague and shared with Owner (which have no parent Owner can list) are still found.

Do not rely on the legacy folder alone. A Google Drive
layout change can make meetings appear missing and trigger false P0 access alerts.

Naming pattern inside the folder:
  "<Meeting Title> - YYYY/MM/DD HH:MM TZ - Recording"      (video/mp4)
  "<Meeting Title> - YYYY/MM/DD HH:MM TZ - Notes by Gemini" (Google Doc transcript/summary)

Usage:
  python3 meet_recordings.py list [--hours 24] [--since YYYY-MM-DD]
  python3 meet_recordings.py list --json

Notes:
- Always uses the WORK gws config dir (the folder is owned by the work account).
- Prefer the "Notes by Gemini" Doc for transcript/summary text; the .mp4 is the raw video.
- Read a Doc's text via:
    python3 x_System/Skills/utilities/api/google-drive-api/scripts/docs_to_md.py <doc-id> --account work
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

# Canonical source of truth: sources.json in the call-recordings skill folder
# lists every call/meeting recording source and its identifiers. We READ the
# gmeet folder id + work account from there so adding/changing a source is one
# edit and this script never drifts from the canonical list. See CALL_SOURCES.md.
_SOURCES_JSON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sources.json")

# Fallback defaults (used only if sources.json is missing/unreadable). Keep in
# sync with sources.json gmeet entry.
FOLDER_IDS = ["GOOGLE_FILE_ID", "GOOGLE_FILE_ID"]
FOLDER_NAMES = ["Meet Recordings", "Google Meet"]
FOLDER_ID = FOLDER_IDS[0]
FOLDER_NAME = FOLDER_NAMES[0]
GWS_CONFIG = os.path.expanduser("~/.config/gws-work")
NAME_SWEEP_TERMS = ["Notes by Gemini", "- Recording"]
# Drive reads go through the reviewed token supplier plus the Drive
# v3 REST API, sequentially, following the pattern in google_scan.py for Gmail
# and Calendar. Avoid running multiple `gws-acct` subprocesses
# at once. Concurrent reads of the System keychain bundle
# can lose the lock and return
# system_credential_unavailable, degrading coverage.
# Use one credential read per run (cached token), one retry if that read is
# contended, one kept-alive HTTPS connection, bounded per-request retries, and
# an overall run budget so callers (meeting-prep allows 90 s) never hang.
QUERY_TIMEOUT = 45          # kept for compatibility; per-request bound lives in google_scan
MAX_PARALLEL = 1            # sequential by design; google_scan's token/connection cache is not thread-safe
RUN_BUDGET_SECS = 75
CREDENTIAL_RETRY_SECS = 3
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.readonly"   # OAuth scope requested by the reader
DRIVE_FILES_URL = "https://www.googleapis.com/drive/v3/files"
_VAULT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))))
_SCRIPTS = os.path.join(_VAULT, "x_System", "Scripts")
GWS_ACCT = os.path.join(_SCRIPTS, "gws-acct")  # no longer used for listing; kept for reference
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
import google_scan  # noqa: E402  reviewed read-only REST reader (token supplier inside)

def _load_gmeet_config():
    """Read the gmeet source identifiers from the canonical sources.json.

    Returns (folder_id, folder_name, gws_config_dir). Falls back to the module
    constants if the file is missing or malformed, so behavior is identical even
    if the config cannot be read.
    """
    global FOLDER_ID, FOLDER_NAME, FOLDER_IDS, FOLDER_NAMES, GWS_CONFIG
    try:
        with open(_SOURCES_JSON) as fh:
            data = json.load(fh)
        for src in data.get("sources", []):
            if src.get("tag") == "gmeet":
                ids = src.get("identifiers", {})
                FOLDER_IDS = ids.get("drive_folder_ids") or [ids.get("drive_folder_id", FOLDER_ID)]
                FOLDER_NAMES = ids.get("drive_folder_names") or [ids.get("folder_name", FOLDER_NAME)]
                FOLDER_ID = FOLDER_IDS[0]
                FOLDER_NAME = FOLDER_NAMES[0]
                cfg = ids.get("gws_config_dir")
                if cfg:
                    GWS_CONFIG = os.path.expanduser(cfg)
                break
    except Exception:
        pass  # keep fallback constants
    return FOLDER_IDS, FOLDER_NAMES, GWS_CONFIG


_load_gmeet_config()


_credential_error = None


def _ensure_token():
    """Read the work credential once for this run, in the main thread.

    google_scan caches the token, so every later query reuses it with no further
    keychain read. If this single read is contended by another job reading the
    keychain at the same moment, wait briefly and try exactly once more. Any
    other failure (missing/expired bundle, scope) is final and is reported, never
    retried in a loop. Raises RuntimeError with a short, secret-free reason.
    """
    global _credential_error
    if _credential_error:
        raise RuntimeError(_credential_error)  # already failed this run; do not re-read
    last = ""
    for attempt in range(2):
        try:
            google_scan.token("work", DRIVE_SCOPE)
            return
        except google_scan.Unavailable as exc:
            last = str(exc)
            if "system_credential_unavailable" not in last or attempt == 1:
                break
            time.sleep(CREDENTIAL_RETRY_SECS)
    _credential_error = f"drive credential unavailable: {last[:200]}"
    raise RuntimeError(_credential_error)


def _drive_query(q, timeout=QUERY_TIMEOUT):
    """Run one Drive files.list query against the work account and return files.

    Read-only GET through google_scan.get (System-keychain token supplier, no UI,
    account proved by userinfo; token never printed). Transport errors and
    408/429/5xx are retried with backoff inside google_scan; auth errors fail fast.
    """
    params = {
        "q": q,
        "fields": "files(id,name,mimeType,modifiedTime,createdTime,webViewLink,parents,owners(emailAddress))",
        "pageSize": 200,
        "orderBy": "modifiedTime desc",
        "supportsAllDrives": "true",
        "includeItemsFromAllDrives": "true",
        "corpora": "allDrives",
    }
    try:
        data = google_scan.get(DRIVE_FILES_URL, "work", DRIVE_SCOPE, query=params)
    except google_scan.Unavailable as exc:
        raise RuntimeError(f"drive list failed: {str(exc)[:300]}") from None
    return data.get("files", [])


_run_deadline = None


def _drive_query_many(queries):
    """Run several Drive queries sequentially. Returns (files, errors).

    Sequential on purpose (see header). In-process REST over one kept-alive
    connection costs well under a second per query, unlike the old per-call CLI
    startup that once hung sweeps. A failed query, or one skipped because the run
    budget ran out, is collected as an error, never swallowed and never fatal, so
    coverage is reported as degraded rather than a false empty.
    """
    files, errors = [], []
    if not queries:
        return files, errors
    try:
        _ensure_token()
    except RuntimeError as exc:
        return files, [str(exc)] * len(queries)
    for q in queries:
        if _run_deadline is not None and time.monotonic() > _run_deadline:
            errors.append(f"drive list skipped: run budget {RUN_BUDGET_SECS}s exhausted: {q[:120]}")
            continue
        try:
            files.extend(_drive_query(q))
        except Exception as exc:  # noqa: BLE001 - reported, not swallowed
            errors.append(str(exc))
    return files, errors


def _child_folder_ids(parent_ids):
    """One level of subfolders under the given parents, queried concurrently."""
    queries = [f"'{pid}' in parents and trashed = false and "
               "mimeType = 'application/vnd.google-apps.folder'" for pid in parent_ids]
    found, _errors = _drive_query_many(queries)
    return [f["id"] for f in found]


def _gws_list(since_iso=None, max_depth=2):
    """Walk both Meet roots (recursively) plus a name-based sweep, deduped by file id.

    Returns (files, errors). Errors are the exact failed/timed-out queries so a
    caller can disclose degraded coverage instead of reporting a false empty.
    """
    seen, files, errors = set(), [], []

    def add(items):
        for f in items:
            if f["id"] not in seen:
                seen.add(f["id"])
                files.append(f)

    level = list(FOLDER_IDS)
    for _ in range(max_depth):
        if not level:
            break
        queries = []
        for pid in level:
            q = f"'{pid}' in parents and trashed = false"
            if since_iso:
                q += f" and modifiedTime > '{since_iso}'"
            queries.append(q)
        found, errs = _drive_query_many(queries)
        add(found)
        errors.extend(errs)
        try:
            level = _child_folder_ids(level)
        except RuntimeError as exc:
            errors.append(str(exc))
            break

    # Name sweep: catches artifacts owned by a colleague and shared with Owner,
    # which live under a parent Owner cannot list.
    sweep = []
    for term in NAME_SWEEP_TERMS:
        q = f"name contains '{term}' and trashed = false"
        if since_iso:
            q += f" and modifiedTime > '{since_iso}'"
        sweep.append(q)
    found, errs = _drive_query_many(sweep)
    add(found)
    errors.extend(errs)

    return files, errors


def list_recordings(hours=24, since=None):
    if since:
        since_iso = f"{since}T00:00:00Z"
    else:
        start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
        since_iso = start.strftime("%Y-%m-%dT%H:%M:%SZ")
    global _run_deadline, _credential_error
    _credential_error = None
    _run_deadline = time.monotonic() + RUN_BUDGET_SECS
    files, errors = _gws_list(since_iso)
    recordings, notes, other = [], [], []
    for f in files:
        name = f.get("name", "")
        mt = f.get("mimeType", "")
        if mt == "video/mp4" or name.endswith("- Recording"):
            recordings.append(f)
        elif "Notes by Gemini" in name or mt == "application/vnd.google-apps.document":
            notes.append(f)
        else:
            other.append(f)
    return {"folder": " + ".join(FOLDER_NAMES), "folder_id": FOLDER_ID, "folder_ids": FOLDER_IDS,
            "account": "work (you@company.example)",
            "since": since_iso, "recordings": recordings, "notes": notes, "other": other,
            "errors": errors, "coverage": "complete" if not errors else "degraded"}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    lp = sub.add_parser("list")
    lp.add_argument("--hours", type=int, default=24)
    lp.add_argument("--since", default=None, help="YYYY-MM-DD (overrides --hours)")
    lp.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.cmd == "list":
        res = list_recordings(hours=args.hours, since=args.since)
        if args.json:
            print(json.dumps(res, indent=2))
            return
        print(f"Google Meet artifacts, folders {res['folder']} ({res['account']}), since {res['since']}")
        print(f"  recordings (mp4): {len(res['recordings'])}")
        print(f"  notes (Gemini Docs): {len(res['notes'])}")
        if res["errors"]:
            print(f"  coverage: DEGRADED, {len(res['errors'])} query failures")
            for msg in res["errors"]:
                print(f"    ! {msg}")
        for f in res["recordings"]:
            print(f"  [REC]  {f['name']}  ({f['modifiedTime']})  {f.get('webViewLink','')}")
        for f in res["notes"]:
            print(f"  [NOTE] {f['name']}  ({f['modifiedTime']})  {f.get('webViewLink','')}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
