#!/usr/bin/env python3
"""
triage-auto-process-rollback.py

Re-applies the INBOX label to every Gmail thread that was auto-processed on a
given date, undoing an auto-triage run.

Reversal mechanism:
  Every auto-processed item is labeled BEFORE archive. Newer runs use a dated
  label, `triage/auto-processed-YYYY-MM-DD`. Older runs used the single static
  label `triage/auto-processed`. This script prefers the dated label for the
  requested day and falls back to the static label, then pushes INBOX back onto
  each matched thread on both accounts (personal + work). Dated labels are not
  additionally filtered by received date because the label itself scopes the
  run.

Date-window note:
  The day-scoping uses Gmail's `after:/before:` operators, which filter on the
  message's internal received date, not the auto-process run date. For the
  common case (auto-process archives same-day inbox arrivals) these align. A
  thread whose newest message predates the run day will not be caught by the
  window; re-run with an adjusted date or roll back without the window if you
  need every thread carrying the static label.

Usage:
  python3 triage-auto-process-rollback.py 2026-05-25
  python3 triage-auto-process-rollback.py 2026-05-25 --dry-run
  python3 triage-auto-process-rollback.py 2026-05-25 --account personal
  python3 triage-auto-process-rollback.py 2026-05-25 --account work

Exit codes:
  0  success (all reachable threads restored)
  1  argument error
  2  gws CLI / API failure on at least one account
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable

STATIC_LABEL = "triage/auto-processed"
DATED_LABEL_TEMPLATE = "triage/auto-processed-{date}"

GWS = "__HARNESS_HOME__/x_System/Scripts/gws"
PERSONAL_CONFIG_DIR = os.path.expanduser("~/.config/gws-personal")
WORK_CONFIG_DIR = os.path.expanduser("~/.config/gws-work")

VAULT = Path("__HARNESS_HOME__")
STATE_FILE = VAULT / "x_System/Assistant/triage/_state.json"
LOG_DIR = VAULT / "x_System/Assistant/logs"


def log(msg: str) -> None:
    ts = datetime.now(tz=__import__("datetime").timezone.utc).isoformat()
    print(f"[{ts}] {msg}", flush=True)


def parse_date(arg: str) -> str:
    try:
        d = datetime.strptime(arg, "%Y-%m-%d").date()
        return d.isoformat()
    except ValueError:
        sys.exit(f"argument must be YYYY-MM-DD, got: {arg}")


def _gws_env(config_dir: str) -> dict:
    env = os.environ.copy()
    env["GOOGLE_WORKSPACE_CLI_CONFIG_DIR"] = config_dir
    return env


def run_gws_list(config_dir: str, params: dict) -> dict:
    """Invoke gws gmail users threads list with the given params."""
    cmd = [
        GWS,
        "gmail",
        "users",
        "threads",
        "list",
        "--params",
        json.dumps(params),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=_gws_env(config_dir))
    if proc.returncode != 0:
        raise RuntimeError(
            f"gws threads list failed (config={config_dir}): {proc.stderr.strip() or proc.stdout.strip()}"
        )
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"gws returned non-JSON (config={config_dir}): {exc}") from exc


def run_gws(config_dir: str, args: list[str], body: dict | None = None) -> dict:
    cmd = [GWS, "gmail", *args]
    if body is not None:
        cmd.extend(["--json", json.dumps(body)])
    proc = subprocess.run(cmd, capture_output=True, text=True, env=_gws_env(config_dir))
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


def label_id_for_name(config_dir: str, label_name: str) -> str | None:
    data = run_gws(config_dir, ["users", "labels", "list", "--params", json.dumps({"userId": "me"})])
    for label in data.get("labels", []) or []:
        if label.get("name") == label_name:
            return label.get("id")
    return None


def label_map(config_dir: str) -> dict[str, str]:
    data = run_gws(config_dir, ["users", "labels", "list", "--params", json.dumps({"userId": "me"})])
    return {label.get("name"): label.get("id") for label in data.get("labels", []) or []}


def candidate_labels(target_date: str) -> list[str]:
    return [DATED_LABEL_TEMPLATE.format(date=target_date), STATIC_LABEL]


def build_query(label_name: str, target_date: str | None) -> str:
    """Build a Gmail search query for the static label, optionally day-scoped.

    When target_date (YYYY-MM-DD) is given, the query is windowed to that single
    day using Gmail `after:/before:` (after: inclusive of the day, before: the
    next day). Gmail's date operators match on the message's received date.
    """
    q = f"label:\"{label_name}\""
    if target_date:
        day = datetime.strptime(target_date, "%Y-%m-%d").date()
        nxt = day + timedelta(days=1)
        q += f" after:{day.strftime('%Y/%m/%d')} before:{nxt.strftime('%Y/%m/%d')}"
    return q


def list_threads_with_label(config_dir: str, label_name: str, target_date: str | None = None) -> list[str]:
    """Return thread IDs in `config_dir` carrying `label_name`, day-scoped if given."""
    thread_ids: list[str] = []
    page_token: str | None = None
    query = build_query(label_name, target_date)
    while True:
        params: dict = {
            "userId": "me",
            "maxResults": 500,
            "q": query,
        }
        if page_token:
            params["pageToken"] = page_token
        data = run_gws_list(config_dir, params)
        for t in data.get("threads", []) or []:
            tid = t.get("id")
            if tid:
                thread_ids.append(tid)
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return thread_ids


def modify_thread(config_dir: str, thread_id: str, add_labels: Iterable[str], remove_labels: Iterable[str]) -> None:
    body = {
        "addLabelIds": list(add_labels),
        "removeLabelIds": list(remove_labels),
    }
    cmd = [
        GWS,
        "gmail",
        "users",
        "threads",
        "modify",
        "--params",
        json.dumps({"userId": "me", "id": thread_id}),
        "--json",
        json.dumps(body),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=_gws_env(config_dir))
    if proc.returncode != 0:
        raise RuntimeError(
            f"gws threads modify failed (config={config_dir}, thread={thread_id}): "
            f"{proc.stderr.strip() or proc.stdout.strip()}"
        )


def rollback_account(config_dir: str, target_date: str, dry_run: bool) -> tuple[int, int, bool]:
    """Returns (threads_found, threads_restored, account_ok)."""
    account = Path(config_dir).name
    log(f"  [{account}] resolving rollback label for {target_date}...")
    try:
        labels = label_map(config_dir)
        label_name = next((name for name in candidate_labels(target_date) if name in labels), None)
        if not label_name:
            log(f"  [{account}] no dated/static auto-process label found for {target_date}")
            return (0, 0, True)
        label_id = labels.get(label_name)
        dated_label = DATED_LABEL_TEMPLATE.format(date=target_date)
        query_date = None if label_name == dated_label else target_date
        log(f"  [{account}] querying threads labeled \"{label_name}\" on {target_date}...")
        ids = list_threads_with_label(config_dir, label_name, query_date)
    except RuntimeError as exc:
        log(f"  [{account}] FAILED: {exc}")
        return (0, 0, False)
    log(f"  [{account}] found {len(ids)} threads")
    if dry_run:
        return (len(ids), 0, True)
    restored = 0
    for tid in ids:
        try:
            remove = [label_id] if label_id else []
            modify_thread(config_dir, tid, add_labels=["INBOX"], remove_labels=remove)
            restored += 1
        except RuntimeError as exc:
            log(f"  [{account}] skip {tid}: {exc}")
    log(f"  [{account}] restored {restored}/{len(ids)} threads to INBOX")
    return (len(ids), restored, True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("date", help="YYYY-MM-DD date to roll back")
    parser.add_argument("--dry-run", action="store_true", help="Show counts only, no writes")
    parser.add_argument(
        "--account",
        choices=["personal", "work", "both"],
        default="both",
        help="Which account to roll back (default: both)",
    )
    args = parser.parse_args()

    target_date = parse_date(args.date)
    labels = ", ".join(candidate_labels(target_date))
    log(f"rollback target labels: {labels} (day-scoped to {target_date} via after:/before:)")
    if args.dry_run:
        log("DRY RUN: no writes will occur")

    if not shutil.which(GWS):
        log("gws CLI not found in PATH; cannot proceed")
        return 2

    found_total = 0
    restored_total = 0
    had_error = False
    accounts = []
    if args.account in ("personal", "both"):
        accounts.append(PERSONAL_CONFIG_DIR)
    if args.account in ("work", "both"):
        accounts.append(WORK_CONFIG_DIR)

    for cfg_dir in accounts:
        found, restored, ok = rollback_account(cfg_dir, target_date, args.dry_run)
        found_total += found
        restored_total += restored
        had_error = had_error or not ok

    if had_error:
        log("rollback incomplete because at least one account failed")
        return 2

    if found_total == 0:
        log(f"no threads found with dated/static auto-process labels dated {target_date} on requested account(s)")
        return 0

    if args.dry_run:
        log(f"DRY RUN complete: would restore {found_total} threads")
        return 0

    log(f"DONE: restored {restored_total}/{found_total} threads to INBOX")
    return 0 if restored_total == found_total else 2


if __name__ == "__main__":
    sys.exit(main())
