#!/usr/bin/env python3
"""Queue manager for demand-page refresh rows in the master Demand Pages tab.

The only human-required trigger is the ``refresh_due_date`` column. Everything
else should be treated as optional and inferred
where possible so blank metadata does not block the cron.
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

SHEET_ID = os.environ.get("DP_REFRESH_SHEET_ID", "GOOGLE_FILE_ID")
TAB = os.environ.get("DP_REFRESH_TAB", "Demand Pages")
RANGE_READ = f"{TAB}!A1:BZ5000"
EASTERN = ZoneInfo(_owner_settings.time_zone())

# --- Writeback outcomes ---------------------------------------
# A run has three possible endings, not two, and they must be reported
# differently:
#   0  everything worked.
#   9  the page PUBLISHED but the post-publish sheet writeback failed. This is
#      a bookkeeping problem, not a crash. The row is never marked failed and
#      no crash alert is warranted; the live URL is named so a human can see
#      the content really is up.
#   1  the real work failed. Genuine failure, alert as such.
# A successful publish can be misreported as a crash when a
# Google timeout on the writeback is indistinguishable from the job
# dying. Exit 9 is what makes the difference legible to the wrapper.
EXIT_WRITEBACK_FAILED = 9

# Pending writebacks are journalled locally so the NEXT run can reconcile the
# row without a human hand-correcting the sheet.
JOURNAL_DIR = os.path.join(
    os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")),
    "harness", "sheet-writeback")
JOURNAL_PATH = os.path.join(JOURNAL_DIR, "demand-page-refresh.json")


class WritebackFailed(Exception):
    """The content work succeeded; only the sheet write did not."""


def _journal_load() -> list[dict[str, Any]]:
    try:
        with open(JOURNAL_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _journal_save(entries: list[dict[str, Any]]) -> None:
    try:
        os.makedirs(JOURNAL_DIR, exist_ok=True)
        tmp = JOURNAL_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(entries, handle, indent=2)
        os.replace(tmp, JOURNAL_PATH)
    except OSError as exc:
        print(f"[writeback] could not persist journal: {exc}", file=sys.stderr)


def journal_pending(row_number: int, updates: dict[str, str], url: str, reason: str) -> None:
    """Record a writeback that must be replayed on the next run."""
    entries = [e for e in _journal_load() if e.get("row_number") != row_number]
    entries.append({
        "row_number": row_number,
        "updates": updates,
        "url": url,
        "reason": reason[:400],
        "recorded_at": now_et(),
    })
    _journal_save(entries)


def replay_pending_writebacks() -> list[dict[str, Any]]:
    """Self-heal: re-apply any writeback a previous run could not land.

    Best effort and never fatal. An entry that still cannot be written stays
    in the journal for the run after this one.
    """
    entries = _journal_load()
    if not entries:
        return []
    remaining: list[dict[str, Any]] = []
    healed: list[dict[str, Any]] = []
    for entry in entries:
        row_number = entry.get("row_number")
        updates = entry.get("updates") or {}
        if not isinstance(row_number, int) or not updates:
            continue
        try:
            for column_name, value in updates.items():
                update_cell_if_present(row_number, column_name, value)
            healed.append(entry)
            print(f"[writeback] reconciled row {row_number} from journal "
                  f"({entry.get('url', '')})", file=sys.stderr)
        except (SystemExit, Exception) as exc:  # noqa: BLE001 - never fatal
            entry["last_replay_error"] = str(exc)[:400]
            remaining.append(entry)
            print(f"[writeback] row {row_number} still unreconciled: {exc}", file=sys.stderr)
    if len(remaining) != len(entries):
        _journal_save(remaining)
    return healed



def now_et() -> str:
    return dt.datetime.now(EASTERN).strftime("%Y-%m-%d %H:%M:%S %Z")


def today_et() -> dt.date:
    return dt.datetime.now(EASTERN).date()


# --- Stale-claim reaper -------------------------------------------------
# Use 8 hours
# here because the runner watchdog wall is 180 minutes, so 8h is safely
# above any legitimate in-flight run.
#
# A row stuck in a mid-flight claim state (running / phase1_complete) whose
# last_updated is older than STALE_HOURS returns to the eligible
# pool. A row whose last_updated is blank, malformed, or legacy date-only is
# ALSO reclaimed: every mutation path stamps an ISO last_updated, so a
# mid-flight row without one is by construction an orphan. Skipping those
# can leave rows permanently claimed when the timestamp is
# unavailable.
STALE_HOURS = 8
# Sentinel age for a missing or malformed last_updated. Treated as stale so a
# row with no usable timestamp is reclaimed rather than silently skipped.
UNKNOWN_AGE = -1.0
MIDFLIGHT_STATUSES = {"running", "phase1_complete"}


def age_hours(value: str) -> float:
    """Hours since an ISO-8601 last_updated stamp.

    Returns UNKNOWN_AGE for blank, unparseable, or date-only values. Callers
    must treat UNKNOWN_AGE as stale, not as fresh. Returning 0.0 here can
    silently strand a mid-flight row whose stamp is
    missing or malformed because the row would appear fresh
    indefinitely.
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
        # No usable timestamp: reclaim rather than skip. Skipping can cause
        # permanent silent stalls.
        return True
    return age > STALE_HOURS


def now_et_iso() -> str:
    """Timestamp written to `last_updated` on every row mutation.

    ISO-8601 with a UTC offset so the stale-claim reaper can compute a real
    age in hours. Legacy date-only values are still accepted on read and are
    treated as not-stale (see age_hours).
    """
    return dt.datetime.now(EASTERN).replace(microsecond=0).isoformat()


def touch(row_number: int) -> None:
    """Stamp `last_updated` on a row. Every mutation path must call this."""
    update_cell_if_present(row_number, "last_updated", now_et_iso())


def read_tab() -> list[list[str]]:
    proc = gws_run(
        ["sheets", "spreadsheets", "values", "get", "--params",
         json.dumps({"spreadsheetId": SHEET_ID, "range": RANGE_READ, "majorDimension": "ROWS"})],
        timeout=120,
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


def update_cell(row_number: int, column_name: str, value: str) -> None:
    rows = read_tab()
    headers = header_map(rows)
    if column_name not in headers:
        raise SystemExit(f"missing column: {column_name}")
    cell = cell_for(headers[column_name], row_number)
    params = json.dumps({"spreadsheetId": SHEET_ID, "range": cell, "valueInputOption": "RAW"})
    body = json.dumps({"values": [[value]]})
    proc = gws_run(
        ["sheets", "spreadsheets", "values", "update", "--params", params, "--json", body],
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gws update failed for {column_name}: {proc.stderr.strip()}")


def update_cell_if_present(row_number: int, column_name: str, value: str) -> None:
    rows = read_tab()
    headers = header_map(rows)
    if column_name not in headers:
        return
    cell = cell_for(headers[column_name], row_number)
    params = json.dumps({"spreadsheetId": SHEET_ID, "range": cell, "valueInputOption": "RAW"})
    body = json.dumps({"values": [[value]]})
    proc = gws_run(
        ["sheets", "spreadsheets", "values", "update", "--params", params, "--json", body],
        timeout=60,
    )
    if proc.returncode != 0:
        raise SystemExit(f"gws update failed for {column_name}: {proc.stderr.strip()}")


def update_existing_cells(row_number: int, updates: dict[str, str]) -> None:
    rows = read_tab()
    headers = header_map(rows)
    for column_name, value in updates.items():
        if column_name in headers:
            update_cell(row_number, column_name, value)


def row_dicts() -> list[dict[str, Any]]:
    rows = read_tab()
    if not rows:
        return []
    headers = rows[0]
    out = []
    for row_number, row in enumerate(rows[1:], start=2):
        item = {headers[i]: row[i] if i < len(row) else "" for i in range(len(headers))}
        item["row_number"] = row_number
        out.append(item)
    return out


def parse_iso_date(value: str) -> dt.date | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        pass
    for fmt in ("%m/%d/%Y", "%-m/%-d/%Y"):
        try:
            return dt.datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def priority_key(value: str) -> tuple[int, str]:
    v = (value or "").strip().upper()
    if v.startswith("P") and v[1:].isdigit():
        return (int(v[1:]), v)
    return (9, v)


def normalize_slug(row: dict[str, Any]) -> str:
    for key in ("slug", "target_slug"):
        raw = (row.get(key) or "").strip().strip("/")
        if raw:
            return raw
    for key in ("url", "live_url", "published_url", "canonical_url"):
        raw = (row.get(key) or "").strip()
        if raw.startswith("http://") or raw.startswith("https://"):
            tail = raw.split("://", 1)[1].split("/", 1)
            if len(tail) == 2:
                return tail[1].split("?", 1)[0].split("#", 1)[0].strip("/")
    return ""


def normalize_url(row: dict[str, Any]) -> str:
    for key in ("url", "live_url", "published_url", "canonical_url"):
        raw = (row.get(key) or "").strip()
        if raw:
            return raw
    slug = normalize_slug(row)
    return f"https://company.example/{slug}/" if slug else ""


def inferred_refresh_updates(row: dict[str, Any], run_id: str) -> dict[str, str]:
    slug = normalize_slug(row)
    url = normalize_url(row)
    updates = {
        "refresh_status": "running",
        "last_run_id": run_id,
        "last_updated": now_et_iso(),
    }
    if slug and not (row.get("slug") or "").strip():
        updates["slug"] = slug
    if url and not (row.get("url") or "").strip():
        updates["url"] = url
    if slug and not (row.get("target_slug") or "").strip():
        updates["target_slug"] = f"/{slug}/"
    if slug and not (row.get("primary_keyword") or "").strip():
        updates["primary_keyword"] = slug.replace("-", " ")
    if not (row.get("refresh_reason") or "").strip():
        top_problem = (row.get("top_problem") or row.get("notes") or "").strip()
        recommended = (row.get("recommended_action") or "").strip()
        fallback = top_problem or recommended or "due for scheduled refresh"
        updates["refresh_reason"] = fallback
    return updates


def hydrated_row(row: dict[str, Any]) -> dict[str, Any]:
    slug = normalize_slug(row)
    url = normalize_url(row)
    out = dict(row)
    if slug:
        out.setdefault("slug", slug)
        if not (out.get("target_slug") or "").strip():
            out["target_slug"] = f"/{slug}/"
    if url:
        if not (out.get("url") or "").strip():
            out["url"] = url
        if not (out.get("live_url") or "").strip():
            out["live_url"] = url
    if not (out.get("primary_keyword") or "").strip() and slug:
        out["primary_keyword"] = slug.replace("-", " ")
    if not (out.get("refresh_reason") or "").strip():
        out["refresh_reason"] = (
            (out.get("top_problem") or out.get("notes") or "").strip()
            or (out.get("recommended_action") or "").strip()
            or "due for scheduled refresh"
        )
    if not (out.get("wp_object_id") or "").strip():
        out["wp_object_id"] = (out.get("page_id") or "").strip()
    return out


# --- Phantom / dead-URL handling ----------------------------------------
# A published row can point to a missing page that returns HTTP 404 or
# 410. Without a preflight check, the runner may try to refresh
# a page that is not there. Those rows burn a full cron slot and then land
# in `failed`, which looks like a content problem and is not.
#
# `dead_url` is a distinct terminal refresh_status with the reason recorded
# in refresh_reason, so a phantom is never confused with a genuine failure
# and is never re-claimed. Nothing is deleted. Recovery is the normal
# `release` verb once the page is restored or the row is repointed.
DEAD_URL_STATUS = "dead_url"
DEAD_STATUS_CODES = {404, 410}
TERMINAL_STATUSES = {"completed", "failed", DEAD_URL_STATUS}


def url_status(url: str, timeout: int = 15) -> int:
    """HTTP status for a URL. HEAD first, GET on 405. 0 means unreachable.

    0 is deliberately NOT a dead-URL verdict: a network blip must never
    mark a live page phantom.
    """
    if not url:
        return 0
    req = request.Request(url, method="HEAD", headers={"User-Agent": "yourco-refresh-preflight/1.0"})
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            return int(getattr(resp, "status", 0))
    except error.HTTPError as exc:
        if exc.code == 405:
            try:
                with request.urlopen(
                    request.Request(url, headers={"User-Agent": "yourco-refresh-preflight/1.0"}),
                    timeout=timeout,
                ) as resp:
                    return int(getattr(resp, "status", 0))
            except error.HTTPError as inner:
                return int(inner.code)
            except Exception:
                return 0
        return int(exc.code)
    except Exception:
        return 0


def cmd_dead_url(row_number: int, reason: str) -> int:
    update_cell(row_number, "refresh_status", DEAD_URL_STATUS)
    existing = ""
    rows = read_tab()
    headers = header_map(rows)
    idx = headers.get("refresh_reason")
    if idx is not None and 0 <= row_number - 1 < len(rows):
        row = rows[row_number - 1]
        existing = (row[idx] if idx < len(row) else "") or ""
    note = reason.strip() or "published_url is not live"
    update_cell_if_present(
        row_number, "refresh_reason", f"{existing} | {note}".strip(" |") if existing else note
    )
    touch(row_number)
    append_log(row_number, f"{DEAD_URL_STATUS}: {note}")
    print(json.dumps({"row_number": row_number, "refresh_status": DEAD_URL_STATUS, "reason": note}))
    return 0


def cmd_preflight(row_number: int, apply_changes: bool) -> int:
    """Verify a row's live URL BEFORE the runner commits to a refresh.

    Exit 0  = URL is live, proceed.
    Exit 4  = URL is dead (404/410); marked dead_url when --apply is given.
              The runner must skip the row instead of failing it.
    Exit 5  = could not verify (network/other status). Fail closed: the
              caller should skip this fire rather than mark anything.
    """
    row = next((r for r in row_dicts() if r["row_number"] == row_number), None)
    if not row:
        print(json.dumps({"row_number": row_number, "error": "row not found"}), file=sys.stderr)
        return 1
    url = normalize_url(hydrated_row(row))
    code = url_status(url)
    result = {"row_number": row_number, "url": url, "status_code": code}
    if code in DEAD_STATUS_CODES:
        result["verdict"] = DEAD_URL_STATUS
        if apply_changes:
            cmd_dead_url(row_number, f"preflight HTTP {code} at {url}")
            result["marked"] = True
        print(json.dumps(result))
        return 4
    if code == 200:
        result["verdict"] = "live"
        print(json.dumps(result))
        return 0
    result["verdict"] = "unverified"
    print(json.dumps(result))
    return 5


def cmd_scan_dead(limit: int | None, apply_changes: bool) -> int:
    """Read-only phantom report. Writes dead_url only with --apply.

    Defaults to a report so suspected missing pages can be reviewed before any
    row is touched. Never deletes a row.
    """
    rows = row_dicts()
    checked = 0
    dead: list[dict[str, Any]] = []
    unverified: list[dict[str, Any]] = []
    for row in rows:
        status = (row.get("refresh_status") or "").strip().lower()
        if status == DEAD_URL_STATUS:
            continue
        url = normalize_url(hydrated_row(row))
        if not url or not (row.get("published_url") or row.get("url") or row.get("live_url") or "").strip():
            continue
        if limit is not None and checked >= limit:
            break
        checked += 1
        code = url_status(url)
        entry = {"row_number": row["row_number"], "url": url, "status_code": code}
        if code in DEAD_STATUS_CODES:
            dead.append(entry)
            if apply_changes:
                cmd_dead_url(row["row_number"], f"scan HTTP {code} at {url}")
        elif code != 200:
            unverified.append(entry)
    print(json.dumps({
        "checked": checked,
        "dead": dead,
        "dead_count": len(dead),
        "unverified_count": len(unverified),
        "applied": bool(apply_changes),
    }, indent=2))
    return 0


def pick_next() -> dict[str, Any] | None:
    rows = row_dicts()
    today = today_et()
    eligible = []
    for r in rows:
        status = (r.get("refresh_status") or "").strip().lower()
        # Skip rows that are mid-flight, completed for this cycle, awaiting
        # Phase 2/3, or failed in a prior cycle. Failed rows would otherwise
        # cause a doom loop where the picker re-claims the same broken row
        # on every scheduled run, repeatedly encountering the
        # same unresolved issue, such as invalid outbound links.
        # To retry a failed row, clear its refresh_status manually.
        if status in MIDFLIGHT_STATUSES:
            # Stale-claim reaper: an orphan from a crashed run returns to the
            # pool once its last_updated is older than STALE_HOURS.
            if not claim_is_stale(r):
                continue
        elif status in TERMINAL_STATUSES:
            # `dead_url` rows are phantoms (live URL 404/410). Skipping them
            # stops the runner burning a cron slot on a page that is gone.
            continue
        scheduled = parse_iso_date(r.get("refresh_due_date", ""))
        if not scheduled or scheduled > today:
            continue
        eligible.append(hydrated_row(r))
    if not eligible:
        return None
    eligible.sort(key=lambda r: r["row_number"])
    return eligible[0]


# --- Refresh re-queue (SHIPS DISABLED) ----------------------------------
# If `completed` remains terminal, a page cannot enter another
# refresh cycle. A completed row whose refresh completed more
# than REQUEUE_INTERVAL_DAYS ago becomes eligible again: refresh_status is
# cleared and refresh_due_date is set to today.
#
# Use 180 days as the default interval. Check that the total row count
# divided by sustainable daily throughput fits the interval. A shorter cycle
# can queue work faster than the runner can drain it.
#
# HARD GATE: this is OFF unless --enable-requeue is passed or
# DP_REFRESH_ENABLE_REQUEUE=1 is set in the environment, AND it promotes at
# most REQUEUE_DAILY_CAP rows per day, which is below the cron's throughput
# to limit queue growth. It does not mass-reset stalled or
# completed rows. Bulk releases require a deliberate operator action.
REQUEUE_INTERVAL_DAYS = 180
REQUEUE_DAILY_CAP = 3
REQUEUE_LOG_TAG = "auto-requeued"


def requeue_enabled(flag: bool = False) -> bool:
    if flag:
        return True
    return (os.environ.get("DP_REFRESH_ENABLE_REQUEUE", "") or "").strip().lower() in {"1", "true", "yes", "on"}


def last_refresh_date(row: dict[str, Any]) -> dt.date | None:
    """Best available completion date for a completed refresh row."""
    for key in ("refresh_completed_on", "last_refresh_at", "last_updated", "published_date"):
        parsed = parse_iso_date((row.get(key) or "").strip()[:10])
        if parsed:
            return parsed
    return None


def requeue_candidate(row: dict[str, Any], today: dt.date) -> bool:
    """True when a completed row is past its refresh interval."""
    if (row.get("refresh_status") or "").strip().lower() != "completed":
        return False
    done = last_refresh_date(row)
    if not done:
        # No verifiable completion date. Fail closed: never promote.
        return False
    return (today - done).days >= REQUEUE_INTERVAL_DAYS


def requeued_today_count(rows: list[dict[str, Any]], today: dt.date) -> int:
    """How many rows this mechanism already promoted today, read from the log."""
    marker = f"[{today.isoformat()}"
    count = 0
    for row in rows:
        log = (row.get("log") or "")
        for line in log.splitlines():
            if line.startswith(marker) and REQUEUE_LOG_TAG in line:
                count += 1
                break
    return count


def cmd_requeue(enable: bool, apply_changes: bool, limit: int | None) -> int:
    today = today_et()
    rows = row_dicts()
    candidates = [r for r in rows if requeue_candidate(r, today)]
    candidates.sort(key=lambda r: ((last_refresh_date(r) or today).isoformat(), r["row_number"]))

    already = requeued_today_count(rows, today)
    cap = min(REQUEUE_DAILY_CAP if limit is None else limit, REQUEUE_DAILY_CAP)
    budget = max(0, cap - already)
    selected = candidates[:budget]

    summary = {
        "enabled": requeue_enabled(enable),
        "apply": bool(apply_changes),
        "interval_days": REQUEUE_INTERVAL_DAYS,
        "daily_cap": REQUEUE_DAILY_CAP,
        "already_requeued_today": already,
        "candidates_total": len(candidates),
        "would_promote": [r["row_number"] for r in selected],
    }

    if not requeue_enabled(enable) or not apply_changes:
        summary["action"] = "dry-run" if requeue_enabled(enable) else "disabled"
        print(json.dumps(summary))
        return 0

    promoted = []
    for row in selected:
        rn = row["row_number"]
        update_cell(rn, "refresh_status", "")
        update_cell_if_present(rn, "refresh_due_date", today.isoformat())
        touch(rn)
        done = last_refresh_date(row)
        append_log(
            rn,
            f"{REQUEUE_LOG_TAG}: last refresh {done.isoformat() if done else 'unknown'}, "
            f"interval {REQUEUE_INTERVAL_DAYS}d",
        )
        promoted.append(rn)
    summary["action"] = "applied"
    summary["promoted"] = promoted
    print(json.dumps(summary))
    return 0


def cmd_next(run_id: str, enable_requeue: bool = False) -> int:
    # Self-heal before claiming anything: reconcile any row a previous run
    # published but could not mark, so a Google blip never needs a human.
    replay_pending_writebacks()
    if requeue_enabled(enable_requeue):
        cmd_requeue(enable=True, apply_changes=True, limit=None)
    row = pick_next()
    if not row:
        return 0
    update_existing_cells(row["row_number"], inferred_refresh_updates(row, run_id))
    append_log(row["row_number"], f"run {run_id} claimed row")
    print(json.dumps(row))
    return 0


def append_log(row_number: int, message: str) -> None:
    rows = read_tab()
    headers = header_map(rows)
    idx = headers.get("log")
    if idx is None:
        return
    existing = ""
    if 0 <= row_number - 1 < len(rows):
        row = rows[row_number - 1]
        if idx < len(row):
            existing = row[idx] or ""
    stamp = now_et()
    value = (existing + ("\n" if existing else "") + f"[{stamp}] {message}").strip()
    update_cell(row_number, "log", value)


def cmd_success(row_number: int, backup_path: str, draft_url: str, live_url: str = "") -> int:
    """Mark a verified publish complete.

    The page is ALREADY live by the time this runs, so a failure here is a
    bookkeeping failure, never a failed refresh. Whatever cannot be written is
    journalled for the next run to reconcile and the command exits
    EXIT_WRITEBACK_FAILED so the wrapper can say "published, writeback failed"
    instead of "crashed".
    """
    today_iso = dt.datetime.now(EASTERN).date().isoformat()
    updates: dict[str, str] = {"refresh_status": "completed"}
    if backup_path:
        updates["backup_path"] = backup_path
    if draft_url:
        updates["draft_url"] = draft_url
    updates["last_refresh_at"] = today_iso
    updates["refresh_completed_on"] = today_iso
    updates["last_updated"] = now_et_iso()

    written: list[str] = []
    try:
        update_cell(row_number, "refresh_status", updates["refresh_status"])
        written.append("refresh_status")
        for column_name in ("backup_path", "draft_url", "last_refresh_at",
                            "refresh_completed_on", "last_updated"):
            if column_name in updates:
                update_cell_if_present(row_number, column_name, updates[column_name])
                written.append(column_name)
        append_log(row_number, f"completed{', draft_url=' + draft_url if draft_url else ''}")
    except BaseException as exc:  # noqa: BLE001 - SystemExit included on purpose
        if isinstance(exc, KeyboardInterrupt):
            raise
        pending = {k: v for k, v in updates.items() if k not in written}
        url = live_url or draft_url
        journal_pending(row_number, pending, url, str(exc))
        print(
            "WRITEBACK_FAILED: the page PUBLISHED successfully; only the sheet "
            f"writeback failed for row {row_number}"
            + (f" ({url})" if url else "")
            + f". Fields still unwritten: {', '.join(pending) or 'none'}. "
            "Journalled for reconciliation on the next run. "
            f"Underlying error: {exc}",
            file=sys.stderr,
        )
        return EXIT_WRITEBACK_FAILED
    return 0


def cmd_fail(row_number: int, reason: str, backup_path: str) -> int:
    update_cell(row_number, "refresh_status", "failed")
    if backup_path:
        update_cell_if_present(row_number, "backup_path", backup_path)
    update_cell_if_present(row_number, "notes", reason)
    touch(row_number)
    append_log(row_number, f"failed: {reason}")
    return 0


PHASE1_RETRY_CAP = 3


def cmd_phase1_complete(row_number: int, reason: str, backup_path: str) -> int:
    """Phase 1 editorial done; inline images deferred to Phase 2.

    Auto-retry policy: up to PHASE1_RETRY_CAP attempts.
    Each defer counts the existing 'phase1_complete' log entries; if under
    the cap, the row's status is RESET to 'queued' so the picker re-claims
    it on the next fire and the wrapper resumes at Phase 2 via the existing
    /tmp cache + draft detection. At the cap, status is set to terminal
    'phase1_complete' and a human must clear it manually.

    A refresh can be deferred
    when an agent emits the slot plan inside ```json fences and the
    wrapper's json.load fails, setting SLOT_COUNT=0 and skipping Phase 2+3.
    Stripping fences in run-demand-page-refresh.sh addresses this case, while
    retry adds defense in depth for other transient Phase-2-skip causes.
    """
    rows = read_tab()
    headers = header_map(rows)
    log_idx = headers.get("log")
    prior_defers = 0
    if log_idx is not None and 0 <= row_number - 1 < len(rows):
        log_text = (rows[row_number - 1][log_idx] if log_idx < len(rows[row_number - 1]) else "") or ""
        # Only count defers AFTER the most recent manual release (if any), so a
        # human-cleared cap-stuck row gets a fresh PHASE1_RETRY_CAP budget.
        last_release = log_text.rfind("released back to queued:")
        relevant_log = log_text[last_release:] if last_release >= 0 else log_text
        prior_defers = relevant_log.count("phase1_complete:")

    attempt_no = prior_defers + 1
    if attempt_no < PHASE1_RETRY_CAP:
        # Auto-retry: leave row claimable so the next cron fire re-picks it.
        # The wrapper's RESUME-from-cached-slot-plan path runs Phase 2 only.
        update_cell(row_number, "refresh_status", "queued")
        msg = f"phase1_complete: {reason} [auto-retry {attempt_no}/{PHASE1_RETRY_CAP}]"
    else:
        update_cell(row_number, "refresh_status", "phase1_complete")
        msg = f"phase1_complete: {reason} [cap {PHASE1_RETRY_CAP} reached; manual re-queue needed]"
    if backup_path:
        update_cell_if_present(row_number, "backup_path", backup_path)
    update_cell_if_present(row_number, "notes", reason)
    today_iso = dt.datetime.now(EASTERN).date().isoformat()
    update_cell_if_present(row_number, "last_refresh_at", today_iso)
    touch(row_number)
    append_log(row_number, msg)
    return 0


def cmd_backup(row_number: int, backup_path: str) -> int:
    update_cell_if_present(row_number, "backup_path", backup_path)
    touch(row_number)
    append_log(row_number, f"backup saved: {backup_path}")
    return 0


def cmd_log(row_number: int, message: str) -> int:
    append_log(row_number, message)
    return 0


def cmd_release(row_number: int, note: str) -> int:
    update_cell(row_number, "refresh_status", "queued")
    update_cell_if_present(row_number, "last_run_id", "")
    touch(row_number)
    append_log(row_number, f"released back to queued: {note}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_next = sub.add_parser("next")
    p_next.add_argument("--run-id", required=True)
    p_next.add_argument(
        "--enable-requeue",
        action="store_true",
        help="Opt in to promoting completed rows past the 180-day refresh interval "
             "(max 3/day). OFF by default.",
    )

    p_success = sub.add_parser("success")
    p_success.add_argument("row_number", type=int)
    p_success.add_argument("backup_path")
    p_success.add_argument("draft_url")
    p_success.add_argument("--live-url", default="",
                           help="Published URL, named in the writeback-failure message.")

    p_fail = sub.add_parser("fail")
    p_fail.add_argument("row_number", type=int)
    p_fail.add_argument("reason")
    p_fail.add_argument("--backup-path", default="")

    p_phase1 = sub.add_parser("phase1_complete")
    p_phase1.add_argument("row_number", type=int)
    p_phase1.add_argument("reason")
    p_phase1.add_argument("--backup-path", default="")

    p_backup = sub.add_parser("backup")
    p_backup.add_argument("row_number", type=int)
    p_backup.add_argument("backup_path")

    p_log = sub.add_parser("log")
    p_log.add_argument("row_number", type=int)
    p_log.add_argument("message")

    p_requeue = sub.add_parser(
        "requeue",
        help="Promote completed rows past the refresh interval back into the pool. "
             "Dry-run unless both --enable-requeue and --apply are given.",
    )
    p_requeue.add_argument("--enable-requeue", action="store_true")
    p_requeue.add_argument("--apply", action="store_true")
    p_requeue.add_argument("--limit", type=int, default=None)

    p_preflight = sub.add_parser(
        "preflight",
        help="HEAD/GET the row's live URL before refreshing. Exit 4 = dead_url, 5 = unverified.",
    )
    p_preflight.add_argument("row_number", type=int)
    p_preflight.add_argument("--apply", action="store_true", help="Mark the row dead_url when the URL 404s.")

    p_dead = sub.add_parser("dead_url", help="Mark a row phantom (live URL is gone). Never deletes.")
    p_dead.add_argument("row_number", type=int)
    p_dead.add_argument("reason", nargs="?", default="")

    p_scan = sub.add_parser("scan-dead", help="Report phantom rows. Read-only unless --apply.")
    p_scan.add_argument("--limit", type=int, default=None)
    p_scan.add_argument("--apply", action="store_true")

    sub.add_parser(
        "reconcile",
        help="Replay any journalled writeback from a run that published but "
             "could not mark its row. Read-then-write, no claim, safe to re-run.",
    )

    p_release = sub.add_parser("release")
    p_release.add_argument("row_number", type=int)
    p_release.add_argument("note")

    if (args := ap.parse_args()).cmd == "next":
        return cmd_next(args.run_id, args.enable_requeue)
    if args.cmd == "success":
        return cmd_success(args.row_number, args.backup_path, args.draft_url,
                           args.live_url)
    if args.cmd == "fail":
        return cmd_fail(args.row_number, args.reason, args.backup_path)
    if args.cmd == "phase1_complete":
        return cmd_phase1_complete(args.row_number, args.reason, args.backup_path)
    if args.cmd == "backup":
        return cmd_backup(args.row_number, args.backup_path)
    if args.cmd == "log":
        return cmd_log(args.row_number, args.message)
    if args.cmd == "reconcile":
        healed = replay_pending_writebacks()
        print(json.dumps({"reconciled": [e["row_number"] for e in healed],
                          "pending": [e["row_number"] for e in _journal_load()]}))
        return 0
    if args.cmd == "release":
        return cmd_release(args.row_number, args.note)
    if args.cmd == "preflight":
        return cmd_preflight(args.row_number, args.apply)
    if args.cmd == "dead_url":
        return cmd_dead_url(args.row_number, args.reason)
    if args.cmd == "scan-dead":
        return cmd_scan_dead(args.limit, args.apply)
    if args.cmd == "requeue":
        return cmd_requeue(args.enable_requeue, args.apply, args.limit)
    return 1


if __name__ == "__main__":
    sys.exit(main())
