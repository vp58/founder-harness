#!/usr/bin/env python3
"""Queue picker for the YourCompany daily video system.

Reads the "Content Queue" tab of the configured YouTube video Google Sheet.
Mirrors marketing/websites/site-b/product-refresh/scripts/product_picker.py
(same gws read/update pattern, configured account) but drives video production instead
of product refresh.

Subcommands:
  next                       Pick the next eligible video (priority asc, due_date
                             asc), claim it (status=in-progress), return row JSON.
  peek                       Same pick as next, but read-only (no claim). Dry runs use it.
  set <video_id> <col> <val> Set any tracking column (master_status, yt_status,
                             yt_url, shorts_status, ... per-channel publish state).
  complete <video_id>        status=published, clear due_date.
  fail <video_id> [reason]   status=failed (eligible to retry).
  status <video_id>          Print the row JSON.
  sync                       Cache all rows locally (no writes).

Eligibility for `next`:
  status in {'', 'ready', 'pending', 'failed'}
  AND (due_date <= today OR due_date empty)

Sort: priority asc (P0..P3, nulls last), then due_date asc.

WORK ACCOUNT ONLY. Never Zapier. Secrets stay in Keychain (none needed here).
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
import re
import subprocess
import time
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
SKILL_DIR = VAULT / "x_System/Skills/marketing/channels/youtube/automation/yourco-daily"
PROD_CFG = SKILL_DIR / "scripts/production.json"
QUEUE_CACHE = VAULT / "Efforts/YourCompany/Marketing/yourco-video-queue.json"

GWS_ENV = {"GOOGLE_WORKSPACE_CLI_CONFIG_DIR": str(Path.home() / ".config/gws-work")}

_cfg = json.loads(PROD_CFG.read_text())
SHEET_ID = _cfg["sheet_id"]
SHEET_TAB = _cfg["sheet_tab_queue"]

# Column letters for the Content Queue tab (header row 1, data from row 2).
COL = {
    "video_id": "A", "topic": "B", "feature": "C", "composition": "D",
    "embed_url": "E", "status": "F", "priority": "G", "due_date": "H",
    "script_status": "I", "master_status": "J", "derivatives_status": "K",
    "yt_status": "L", "yt_url": "M", "shorts_status": "N", "reels_status": "O",
    "tiktok_status": "P", "facebook_status": "Q", "linkedin_status": "R",
    "x_status": "S", "notes": "T",
    # Stale-claim reaper stamp. Without a reaper, a row marked
    # "in-progress" was never eligible again, so a crashed or killed run
    # stranded the row forever and blocked queue progress.

    "claimed_at": "U",
}
ORDER = list(COL.keys())  # column order A..U

EXIT_NO_ELIGIBLE = 3   # empty queue, a normal outcome, NOT a failure
STALE_HOURS = 8
UNKNOWN_AGE = -1.0
EASTERN = ZoneInfo(_owner_settings.time_zone())


def now_et_iso() -> str:
    return dt.datetime.now(EASTERN).isoformat(timespec="seconds")


def age_hours(value: str) -> float:
    """Hours since an ISO-8601 claimed_at stamp. Blank, date-only or
    unparseable returns UNKNOWN_AGE, which callers treat as stale, never as
    a silent permanent skip (fail-open, matching the sibling pickers)."""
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


def _claim_is_stale(row: dict) -> bool:
    age = age_hours(row.get("claimed_at", ""))
    return age == UNKNOWN_AGE or age > STALE_HOURS


# --- Bounded transient retry -------------------------------
# Sibling pickers already retry transient errors in gws_fallback.gws_run
# so a successful publish cannot lose its status update to a
# single Google timeout on the post-publish sheet write. These pickers call gws
# directly and were still single-attempt, so the same one blip could still turn
# a good publish into a false failure. Only transient conditions retry; a 400,
# a refused route or a missing credential returns immediately.
_TRANSIENT = ("timed out", "timeout", "deadline", "temporarily unavailable",
              "rate limit", "ratelimitexceeded", "backenderror", "internal error",
              "connection reset", "connection aborted", "503", "500", "429")


def _is_transient(text: str) -> bool:
    low = (text or "").lower()
    return any(s in low for s in _TRANSIENT)


def _gws_attempts(fn, attempts: int = 3, waits=(2, 6)):
    last = None
    for i in range(attempts):
        try:
            return fn()
        except _Transient as exc:
            last = exc
            if i == attempts - 1:
                break
            time.sleep(waits[min(i, len(waits) - 1)])
    raise SystemExit(str(last))


class _Transient(Exception):
    pass


def _gws_once(cmd: list[str], json_payload: str | None = None, params: str | None = None) -> dict:
    env = {**os.environ, **GWS_ENV}
    args = ["__HARNESS_HOME__/x_System/Scripts/gws"] + cmd
    if params:
        args += ["--params", params]
    if json_payload is not None:
        args += ["--json", json_payload]
    proc = subprocess.run(args, capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        # Important: stdout carries the real Google API error; stderr is
        # usually just the "Using keyring backend: keyring" banner. Reporting
        # stderr first can mask a Sheets 400 as a credential failure
        # during debugging, so stdout must be inspected first.
        detail = (proc.stdout or "").strip()
        noise = (proc.stderr or "").strip()
        if noise.splitlines() == ["Using keyring backend: keyring"]:
            noise = ""
        _msg = "gws failed rc=%d: %s" % (
            proc.returncode,
            (detail + (" | stderr: " + noise if noise else "")) or "no error text")
        raise (_Transient(_msg) if _is_transient(_msg) else SystemExit(_msg))
    m = re.search(r"(\{.*\})", proc.stdout, re.DOTALL)
    if not m:
        raise SystemExit(f"could not parse gws output: {proc.stdout[:300]}")
    return json.loads(m.group(1))


def gws(cmd: list[str], json_payload: str | None = None, params: str | None = None) -> dict:
    """Bounded-retry wrapper over a single gws invocation. See _gws_attempts."""
    return _gws_attempts(lambda: _gws_once(cmd, json_payload=json_payload, params=params))



def read_rows() -> list[dict]:
    result = gws(["sheets", "+read", "--spreadsheet", SHEET_ID,
                  "--range", f"{SHEET_TAB}!A2:U"])
    rows = []
    for r in result.get("values", []):
        padded = (r + [""] * len(ORDER))[:len(ORDER)]
        rows.append(dict(zip(ORDER, padded)))
    return rows


def find_row_index(video_id: str) -> int:
    rows = read_rows()
    for i, r in enumerate(rows, start=2):
        if str(r.get("video_id", "")).strip() == str(video_id):
            return i
    return 0


def update_cell(row_idx: int, col_letter: str, value: str) -> None:
    if row_idx < 2:
        raise SystemExit(f"invalid row index {row_idx}")
    range_ = f"{SHEET_TAB}!{col_letter}{row_idx}"
    body = json.dumps({"majorDimension": "ROWS", "values": [[value]]})
    params = json.dumps({"spreadsheetId": SHEET_ID, "range": range_,
                         "valueInputOption": "USER_ENTERED"})
    gws(["sheets", "spreadsheets", "values", "update"], json_payload=body, params=params)


def cmd_next(claim: bool = True) -> int:
    rows = read_rows()
    today = dt.date.today().isoformat()
    eligible = []
    for i, r in enumerate(rows, start=2):
        if not (r.get("video_id") or "").strip():
            continue
        status = (r.get("status") or "").strip().lower()
        if status == "in-progress":
            # Stale-claim reaper: an orphaned claim from a crashed or killed
            # run returns to the pool instead of sitting stranded forever.
            if not _claim_is_stale(r):
                continue
        elif status not in ("", "ready", "pending", "failed"):
            continue
        due = (r.get("due_date") or "").strip()
        if due and due > today:
            continue
        eligible.append((i, r))
    if not eligible:
        # An empty queue is a DIFFERENT outcome from a failed sheet read.
        # Both used to exit 1, so the runner could not tell "nothing to do"
        # from "I am blind" and silently fell through to the evergreen path.
        print(json.dumps({"error": "no eligible rows"}))
        return EXIT_NO_ELIGIBLE

    def sort_key(item):
        i, r = item
        pri_raw = (r.get("priority") or "").strip().upper()
        pri = {"P0": 0, "P1": 1, "P2": 2, "P3": 3}.get(pri_raw, 9)
        due = (r.get("due_date") or "9999-99-99").strip() or "9999-99-99"
        return (pri, due)

    eligible.sort(key=sort_key)
    row_idx, row = eligible[0]
    out = {k: row.get(k, "") for k in ORDER}
    if claim:
        update_cell(row_idx, COL["status"], "in-progress")
        update_cell(row_idx, COL["claimed_at"], now_et_iso())
        out["status"] = "in-progress"
    else:
        out["_peek"] = True
    out["row_index"] = row_idx
    print(json.dumps(out))
    return 0


def cmd_set(vid: str, col: str, value: str) -> int:
    if col not in COL:
        raise SystemExit(f"unknown column {col!r}. Valid: {', '.join(COL)}")
    idx = find_row_index(vid)
    if not idx:
        raise SystemExit(f"video {vid} not in queue tab")
    update_cell(idx, COL[col], value)
    print(f"set: {vid} (row {idx}) {col}={value}")
    return 0


def cmd_complete(vid: str) -> int:
    idx = find_row_index(vid)
    if not idx:
        raise SystemExit(f"video {vid} not in queue tab")
    update_cell(idx, COL["status"], "published")
    update_cell(idx, COL["due_date"], "")
    print(f"completed: {vid} (row {idx})")
    return 0


def cmd_fail(vid: str, reason: str) -> int:
    idx = find_row_index(vid)
    if not idx:
        raise SystemExit(f"video {vid} not in queue tab")
    update_cell(idx, COL["status"], "failed")
    if reason:
        update_cell(idx, COL["notes"], f"failed: {reason}"[:500])
    print(f"failed: {vid} (row {idx})")
    return 0


def cmd_status(vid: str) -> int:
    rows = read_rows()
    for r in rows:
        if str(r.get("video_id", "")).strip() == str(vid):
            print(json.dumps(r, indent=2))
            return 0
    print(f"video {vid} not in queue tab")
    return 1


def cmd_sync() -> int:
    rows = read_rows()
    QUEUE_CACHE.parent.mkdir(parents=True, exist_ok=True)
    QUEUE_CACHE.write_text(json.dumps(rows, indent=2))
    print(f"cached {len(rows)} rows -> {QUEUE_CACHE}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("next")
    sub.add_parser("peek")
    p = sub.add_parser("set"); p.add_argument("video_id"); p.add_argument("col"); p.add_argument("value")
    p = sub.add_parser("complete"); p.add_argument("video_id")
    p = sub.add_parser("fail"); p.add_argument("video_id"); p.add_argument("reason", nargs="?", default="")
    p = sub.add_parser("status"); p.add_argument("video_id")
    sub.add_parser("sync")
    args = ap.parse_args()

    if args.cmd == "next":
        return cmd_next()
    if args.cmd == "peek":
        return cmd_next(claim=False)
    if args.cmd == "set":
        return cmd_set(args.video_id, args.col, args.value)
    if args.cmd == "complete":
        return cmd_complete(args.video_id)
    if args.cmd == "fail":
        return cmd_fail(args.video_id, args.reason)
    if args.cmd == "status":
        return cmd_status(args.video_id)
    if args.cmd == "sync":
        return cmd_sync()
    return 1


if __name__ == "__main__":
    sys.exit(main())
