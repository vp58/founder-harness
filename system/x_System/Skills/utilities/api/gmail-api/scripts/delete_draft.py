#!/usr/bin/env python3
"""Delete Gmail drafts for good. Ask the owner first: Gmail has no way to bring one back.

  delete_draft.py --account work --dry-run --id r123 --id r456      shows what would go
  delete_draft.py --account work --id r123

Each draft is read again right before it is deleted, and left alone unless Gmail still marks it as a draft that was neither
sent nor trashed. Afterwards it is looked up once more. A draft that cannot be read counts as a failure, never as gone.
Passing faults, such as a slow key store, are tried again for up to 100 seconds.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from create_html_draft import _GWS_ACCT  # noqa: E402

EMAIL_HEADERS = ("to", "subject")
BUDGET_SEC = 100            # callers stop this script at 120 seconds
RETRY_WAITS = (3, 8, 15, 25)
TEMPORARY = ("system_credential_unavailable", "timed_out", "timed out",
             "google_request_failed", "google_operation_failed", "google_rate_limited", "unparsable response")
GONE = "google_asset_not_found"
_sleep = time.sleep         # patched in tests
_deadline = None


def _left():
    return BUDGET_SEC if _deadline is None else _deadline - time.monotonic()


def run_gws(cmd, timeout):
    """Run one Gmail call, retrying temporary errors. Returns (stdout, error)."""
    for wait in (*RETRY_WAITS, None):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True,
                                    timeout=max(1, min(timeout, _left())))
            if result.returncode == 0:
                return result.stdout or "", ""
            err = (result.stderr or "").strip() or "exit %d" % result.returncode
        except subprocess.TimeoutExpired:
            err = "gmail call timed out"
        if wait is None or not any(t in err for t in TEMPORARY) or _left() <= wait + 1:
            return None, err
        _sleep(wait)


def gws(account, route, params, timeout=60):
    cmd = [_GWS_ACCT, account, "gmail", "users", *route,
           "--params", json.dumps({"userId": "me", **params})]
    out, err = run_gws(cmd, timeout)
    if out is None:
        return None, err
    start = out.find("{")
    if start < 0:
        return None, "unparsable response"
    try:
        return json.loads(out[start:]), ""
    except ValueError:
        return None, "unparsable response"


def describe(account, draft_id):
    """Return (labels, to, subject) for a draft, or (None, ...) if unreadable."""
    data, err = gws(account, ("drafts", "get"), {"id": draft_id, "format": "metadata"})
    if data is None:
        return None, None, err or "unreadable"
    message = data.get("message", {})
    headers = {h["name"].lower(): h["value"]
               for h in message.get("payload", {}).get("headers", [])}
    return (message.get("labelIds") or []), headers.get("to", ""), headers.get("subject", "")


def main():
    global _deadline
    _deadline = time.monotonic() + BUDGET_SEC
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--account", choices=["work", "personal"], required=True)
    ap.add_argument("--id", dest="ids", action="append", required=True,
                    help="Draft id to delete. Repeatable.")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    plan, refused, gone, failed = [], [], [], []
    for draft_id in args.ids:
        labels, to, subject = describe(args.account, draft_id)
        if labels is None:
            if GONE in str(subject):
                gone.append(draft_id)
            else:
                failed.append((draft_id, "could not read draft: " + str(subject)))
            continue
        if "DRAFT" not in labels:
            refused.append((draft_id, "not a draft, labels " + ",".join(labels)))
            continue
        if "SENT" in labels or "TRASH" in labels:
            refused.append((draft_id, "already sent or trashed, labels " + ",".join(labels)))
            continue
        plan.append((draft_id, to, subject))

    for draft_id, to, subject in plan:
        print("WILL DELETE %-24s %-38s %s" % (draft_id, to[:38], subject[:60]))
    for draft_id, why in refused:
        print("REFUSED     %-24s %s" % (draft_id, why))
    for draft_id in gone:
        print("GONE        %-24s already not in Gmail" % draft_id)
    if args.dry_run:
        for draft_id, why in failed:
            print("FAILED      %-24s %s" % (draft_id, why))
        print("dry run: nothing deleted")
        return 1 if failed else 0

    deleted = []
    for draft_id, to, subject in plan:
        cmd = [_GWS_ACCT, args.account, "gmail", "users", "drafts", "delete",
               "--params", json.dumps({"userId": "me", "id": draft_id})]
        out, err = run_gws(cmd, 90)
        if out is None and GONE not in err:
            failed.append((draft_id, err))
            continue
        # Verify at the asset: Gmail must say the draft is not found. An unreadable
        # draft proves nothing.
        labels, _, why = describe(args.account, draft_id)
        if labels is not None:
            failed.append((draft_id, "still present after delete"))
        elif GONE not in str(why):
            failed.append((draft_id, "deleted, but could not confirm it is gone: " + str(why)))
        else:
            deleted.append((draft_id, to, subject))

    for draft_id, to, subject in deleted:
        print("DELETED     %-24s %-38s %s" % (draft_id, to[:38], subject[:60]))
    for draft_id, why in failed:
        print("FAILED      %-24s %s" % (draft_id, why))
    print("deleted %d, gone %d, refused %d, failed %d"
          % (len(deleted), len(gone), len(refused), len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
