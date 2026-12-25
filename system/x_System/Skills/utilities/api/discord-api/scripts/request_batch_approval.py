#!/usr/bin/env python3
"""ONE approval for a batch of staged sends.

Review the complete manifest and authorize all staged sends with a
single approval. This script is the batch twin of request_approval.py. It never
sends anything and never calls a send wrapper.

Flow:
  1. Stage every member first with
     `request_approval.py --batch-stage-only --send-operation ... ` . Each member
     runs the full per-send preflight (the exact daemon argv with
     --validate-only) and is written to pending/<sha>.json with an EMPTY prompt
     anchor, so the daemon fail-closes on it.
  2. Run this script with every member's sha prefix and a manifest file that
     lists the exact recipients, subjects and bodies.
     - batch_full_sha = sha256(manifest bytes + sorted member full shas), so the
       one tap is tied to the exact manifest and the exact staged bytes.
     - Writes discord-gateway/batches/<batch12>.json (members + batch sha) BEFORE
       posting anything.
     - Posts the manifest summary and ONE token message `send sha:<batch12>`
       with one Approve / Reject button row.
     - Fills each member's anchor plus batch_full_sha.
  3. Owner taps Approve once. The router records the click; the marker-watcher
     matches the batch token for every member listed in the batch record (and
     only those), and executes each member through its unchanged gate.

Identity, expiry, claim and verification rules are the daemon's, unchanged.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import request_approval as ra  # noqa: E402

BATCHES_DIR = ra.PENDING_DIR.parent / "batches"


def pace_line(n: int, gap: int) -> str:
    """Card wording for a fixed drip: first email on the tap, then one per gap."""
    g = f"{gap // 60} minutes" if gap % 60 == 0 and gap != 60 else ("minute" if gap == 60 else f"{gap} seconds")
    total = max(1, round((n - 1) * gap / 60))
    return (f"**One tap sends all {n}: the first goes the moment you tap Approve, then one every {g}. "
            f"The last one goes about {total} minutes after your tap.** ")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--channel-id", required=True)
    p.add_argument("--manifest-file", required=True,
                   help="Exact human-readable manifest (every recipient, subject, body).")
    p.add_argument("--summary-file", required=True,
                   help="Short Discord packet text (what the batch is, counts, link to the full manifest).")
    p.add_argument("--members-file", required=True, help="One staged sha prefix per line.")
    p.add_argument("--action", default="batch email send")
    p.add_argument("--attach-manifest", action="store_true",
                   help="Upload the manifest file into the thread before the token message.")
    p.add_argument("--not-before", default="",
                   help="ISO time with UTC offset (2026-12-09T09:30:00-05:00). An Approve tap before it "
                        "never sends; the send daemon enforces it. A re-run keeps an existing hold.")
    p.add_argument("--pace-window-sec", type=int, default=0,
                   help="Paced release: one tap sends every member spread evenly over "
                        "this many seconds, with a live count, alerts, a watchdog and a final summary "
                        "(discord-gateway/batch_release.py). 0 keeps the plain batch behaviour. A re-run "
                        "keeps an existing pace.")
    p.add_argument("--pace-gap-sec", type=int, default=0,
                   help="Fixed drip: use a fixed interval between consecutive emails. "
                        "The first email goes the moment Approve "
                        "is tapped, then one every this many seconds. Implies a paced release. A re-run "
                        "keeps an existing gap.")
    args = p.parse_args()

    manifest = Path(args.manifest_file).read_bytes()
    summary = Path(args.summary_file).read_text()
    ra.scan_banned_dashes(summary, manifest.decode("utf-8", "replace"))
    prefixes = [l.strip() for l in Path(args.members_file).read_text().splitlines() if l.strip()]
    if not prefixes:
        raise SystemExit("No members.")
    # Repeated text across destinations can collapse separate sends into
    # one record. The token sha covers the text only, so identical texts
    # share one pending record and only one post can go out. Refuse any
    # batch with repeated members; each destination needs its own text.
    dupes = sorted({p[:12] for p in prefixes if [q[:12] for q in prefixes].count(p[:12]) > 1})
    if dupes:
        raise SystemExit(
            "Batch has repeated members " + ", ".join(dupes) + ": identical text for different "
            "destinations collapses into one pending record and only one would send. Give each "
            "destination its own text (greet the team or person by name).")
    members = []
    for pre in prefixes:
        path = ra.PENDING_DIR / f"{pre[:12]}.json"
        if not path.exists():
            raise SystemExit(f"Member {pre} is not staged in pending/.")
        pend = json.loads(path.read_text())
        if pend.get("discord_prompt_message_id"):
            raise SystemExit(f"Member {pre} already has its own prompt; refusing to re-anchor.")
        full = str(pend.get("full_sha", "")).lower()
        if not re.fullmatch(r"[a-f0-9]{64}", full):
            raise SystemExit(f"Member {pre} has no valid full_sha.")
        members.append((path, pend, full))

    h = hashlib.sha256(manifest)
    for full in sorted(m[2] for m in members):
        h.update(b"\n" + full.encode())
    batch_full = h.hexdigest()
    batch12 = batch_full[:ra.APPROVAL_PREFIX_LEN]

    BATCHES_DIR.mkdir(parents=True, exist_ok=True)
    rec_path = BATCHES_DIR / f"{batch12}.json"
    # Exclusive ownership check: refuse to post a batch card
    # if any other live (unretired, unfinished, unrejected) batch still owns any member.
    # Stale unstarted batches whose members were already cleared/re-staged are retired first.
    member_shas = [m[2] for m in members]
    gw_dir = str(BATCHES_DIR.parent)
    if gw_dir not in sys.path:
        sys.path.insert(0, gw_dir)
    import batch_release as br  # noqa: E402
    overlaps = br.overlapping_live_batches(batch_full, member_shas)
    for ov in overlaps:
        if ov["started"] or ov["still_owned"]:
            raise SystemExit(
                f"Refusing to stage batch {batch12}: live batch {ov['batch']} still owns "
                f"{len(ov['still_owned']) or len(ov['shared'])} shared member(s) "
                f"({', '.join((ov['still_owned'] or ov['shared'])[:5])}). Retire or void it first."
            )
        br.retire_batch(ov["batch"], "replaced_by_new_batch", replaced_by=batch12)
    # A release hold is never dropped by a re-run (card moved to the bottom,
    # repaired): keep the stored one unless a new time is given.
    not_before = args.not_before.strip()
    if not not_before and rec_path.exists():
        try:
            not_before = str(json.loads(rec_path.read_text()).get("not_before") or "")
        except Exception:  # noqa: BLE001
            raise SystemExit(f"Existing batch record {rec_path.name} is unreadable; refusing to overwrite it.")
    pace = int(args.pace_window_sec or 0)
    if not pace and rec_path.exists():
        try:
            pace = int((json.loads(rec_path.read_text()).get("release") or {}).get("window_sec") or 0)
        except Exception:  # noqa: BLE001
            pace = 0
    gap = int(args.pace_gap_sec or 0)
    if not gap and rec_path.exists():
        try:
            gap = int((json.loads(rec_path.read_text()).get("release") or {}).get("gap_sec") or 0)
        except Exception:  # noqa: BLE001
            gap = 0
    if gap and not pace:
        pace = gap * max(1, len(members))  # window kept for the watchdog; the gap sets the pace
    hold_line = ""
    if not_before:
        from datetime import datetime
        from zoneinfo import ZoneInfo
        try:
            when = datetime.fromisoformat(not_before)
        except ValueError:
            raise SystemExit(f"--not-before is not an ISO time: {not_before}")
        if when.tzinfo is None:
            raise SystemExit("--not-before needs a UTC offset, for example 2026-12-09T09:30:00-05:00")
        when_et = when.astimezone(ZoneInfo(_owner_settings.time_zone())).strftime("%a %b %-d, %-I:%M %p ET")
        hold_line = (f"**HOLD until {when_et}.** A tap before then sends nothing and does not count later. "
                     "Tap Approve once the launch post is live.\n\n")
    record = {
        "batch_full_sha": batch_full,
        "members": [m[2] for m in members],
        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
        "manifest_file": str(Path(args.manifest_file).resolve()),
        "action": args.action,
        "channel_id": args.channel_id,
    }
    if not_before:
        record["not_before"] = not_before
    if pace:
        record["release"] = {"mode": "paced", "window_sec": pace}
        if gap:
            record["release"]["gap_sec"] = gap
    ra.atomic_write_json_fsync(rec_path, record)

    body = (f"**Approval requested: {args.action} ({len(members)} items, one tap)**\n\n"
            + hold_line + summary.strip() + "\n\n"
            + (pace_line(len(members), gap) +
               "Within seconds of your tap a Started note appears here with a live count. "
               "I ping you here if any email fails or the sending stalls, and again when it is done, "
               "with a list of every recipient.\n" if gap else
               f"**One tap sends all {len(members)}, spread over {max(1, round(pace / 60))} minutes.** "
               "Within seconds of your tap a Started note appears here with a live count. "
               "I ping you here if any email fails or the sending stalls, and again when it is done, "
               "with a list of every recipient.\n" if pace else
               "All per-email pre-send checks already passed. One click on Approve sends every "
               "item in this manifest and nothing else.\n")
            +
            f"Fallback: reply `send sha:{batch12}` to approve or `reject sha:{batch12}` to reject all.")
    # Atomic posting: the batch text and its Approve
    # button post as one unit, or every posted chunk is deleted.
    draft_ids, token_id = ra.post_card_atomically(args.channel_id, ra.split_message(body), batch12)
    if args.attach_manifest:
        import os
        import subprocess
        res = subprocess.run([sys.executable, str(ra.SEND_MESSAGE), "--channel-id", args.channel_id,
                              "--message", "Full manifest (every email, verbatim):",
                              "--files", str(Path(args.manifest_file).resolve())],
                             capture_output=True, text=True, timeout=60,
                             env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})
        if res.returncode != 0:
            print(f"Manifest upload failed (card is live): {res.stderr.strip() or res.stdout.strip()}",
                  file=sys.stderr)

    for path, pend, _full in members:
        pend["discord_prompt_channel_id"] = args.channel_id
        pend["discord_prompt_message_id"] = draft_ids[-1]
        pend["discord_draft_message_id"] = draft_ids[-1]
        pend["discord_token_message_id"] = token_id
        pend["discord_prompt_message_ids"] = draft_ids + [token_id]
        pend["batch_full_sha"] = batch_full
        ra.atomic_write_json_fsync(path, pend)

    print(json.dumps({"status": "batch-staged", "batch_full_sha": batch_full, "batch_prefix": batch12,
                      "members": len(members), "token_message_id": token_id,
                      "prompt_message_ids": draft_ids + [token_id]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
