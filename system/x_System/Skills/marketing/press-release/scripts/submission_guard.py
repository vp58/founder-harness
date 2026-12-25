#!/usr/bin/env python3
"""Single-shot guard for EIN Presswire submissions.

A press release credit is paid and a duplicate submission is not free to undo
(running the publish script twice can submit the same release twice,
requiring the duplicate to be reverted and the credit
refunded).

This module keeps a local sentinel keyed on the sha256 of the normalized
headline plus body. No network call, no login, so the guard runs even when EIN
is unreachable.

Lifecycle:
  1. claim(...)    written immediately BEFORE the final publish click,
                   status "in_flight".
  2. mark_submitted(...) rewrites the same file with status "submitted" and the
                   release id parsed from the confirmation page.

A rerun for the same headline finds either state and refuses. That is
deliberate: an "in_flight" sentinel means a previous run may have clicked
publish and died before it could read the confirmation, which is exactly the
case where a blind retry buys a duplicate.

CLI:
  python3 submission_guard.py check   --title-file T.txt [--body-file B.txt]
  python3 submission_guard.py claim   --title-file T.txt [--body-file B.txt]
  python3 submission_guard.py release --title-file T.txt [--body-file B.txt]
  python3 submission_guard.py list

Exit codes: 0 clear / recorded, 3 blocked by an existing sentinel.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import sys

STATE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "state",
    "submissions",
)

BLOCKED = 3


def normalize(text):
    return re.sub(r"\s+", " ", (text or "")).strip().lower()


def draft_sha(title, body=""):
    payload = normalize(title) + "\n" + normalize(body)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def sentinel_path(sha):
    return os.path.join(STATE_DIR, sha[:12] + ".json")


def read_sentinel(sha):
    path = sentinel_path(sha)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def find_same_title(title):
    """A recorded release with this headline blocks any body variant of it.

    If a release has multiple approved variants under
    one headline, submit only one variant.
    """
    if not os.path.isdir(STATE_DIR):
        return None
    for name in sorted(os.listdir(STATE_DIR)):
        if name.endswith(".json"):
            with open(os.path.join(STATE_DIR, name), encoding="utf-8") as fh:
                rec = json.load(fh)
            if normalize(rec.get("title", "")) == normalize(title):
                return rec
    return None


def check(title, body="", service="einpresswire"):
    """Return (ok, sha, existing). ok is False when a sentinel already exists."""
    sha = draft_sha(title, body)
    existing = read_sentinel(sha) or find_same_title(title)
    return (existing is None, sha, existing)


def describe(existing):
    rid = existing.get("release_id") or "unknown"
    return (
        "REFUSING TO SUBMIT: this headline was already submitted.\n"
        "  status:      {status}\n"
        "  release id:  {rid}\n"
        "  title:       {title}\n"
        "  recorded at: {ts}\n"
        "  sentinel:    {path}\n"
        "If the earlier submission was genuinely reverted or deleted at EIN, "
        "delete that sentinel file by hand and rerun. Do not pass a flag to "
        "skip this check without confirming the release list at "
        "https://www.einpresswire.com/press-releases first."
    ).format(
        status=existing.get("status", "unknown"),
        rid=rid,
        title=existing.get("title", ""),
        ts=existing.get("recorded_at", ""),
        path=sentinel_path(existing.get("sha", "")),
    )


def claim(title, body="", service="einpresswire", extra=None):
    """Write the in-flight sentinel. Raises SystemExit(3) if one already exists."""
    ok, sha, existing = check(title, body, service)
    if not ok:
        print(describe(existing), file=sys.stderr)
        raise SystemExit(BLOCKED)
    os.makedirs(STATE_DIR, exist_ok=True)
    record = {
        "sha": sha,
        "title": title.strip(),
        "service": service,
        "status": "in_flight",
        "release_id": None,
        "recorded_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if extra:
        record.update(extra)
    with open(sentinel_path(sha), "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2)
    return sha


def mark_submitted(sha, release_id=None, url=None):
    path = sentinel_path(sha)
    record = read_sentinel(sha) or {"sha": sha}
    record["status"] = "submitted"
    record["release_id"] = release_id
    if url:
        record["confirm_url"] = url
    record["submitted_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=2)
    return path


def release_claim(sha):
    """Remove a sentinel. Only for a run that aborted BEFORE clicking publish."""
    path = sentinel_path(sha)
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


def _read(path):
    if not path:
        return ""
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["check", "claim", "release", "list"])
    ap.add_argument("--title")
    ap.add_argument("--title-file")
    ap.add_argument("--body-file")
    ap.add_argument("--service", default="einpresswire")
    args = ap.parse_args()

    if args.command == "list":
        if not os.path.isdir(STATE_DIR):
            print("no sentinels")
            return 0
        for name in sorted(os.listdir(STATE_DIR)):
            if name.endswith(".json"):
                with open(os.path.join(STATE_DIR, name), encoding="utf-8") as fh:
                    rec = json.load(fh)
                print("{0}  {1:<10} {2:<10} {3}".format(
                    name, rec.get("status"), rec.get("release_id") or "-", rec.get("title", "")[:70]))
        return 0

    title = args.title or _read(args.title_file)
    if not title.strip():
        print("need --title or --title-file", file=sys.stderr)
        return 2
    body = _read(args.body_file)

    if args.command == "check":
        ok, sha, existing = check(title, body, args.service)
        if ok:
            print("CLEAR  sha={0}  no prior submission recorded".format(sha[:12]))
            return 0
        print(describe(existing), file=sys.stderr)
        return BLOCKED

    if args.command == "claim":
        sha = claim(title, body, args.service)
        print("CLAIMED sha={0} -> {1}".format(sha[:12], sentinel_path(sha)))
        return 0

    if args.command == "release":
        sha = draft_sha(title, body)
        print("released" if release_claim(sha) else "no sentinel for sha={0}".format(sha[:12]))
        return 0


if __name__ == "__main__":
    sys.exit(main())
