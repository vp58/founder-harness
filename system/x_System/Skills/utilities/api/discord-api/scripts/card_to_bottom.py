#!/usr/bin/env python3
"""Keep a fresh approval card at the BOTTOM of its thread.

Why: a worker stages
its card (request_approval.py) and then posts its reply, so the reply lands
below the card and Owner has to scroll up to find the Approve button. Rule
`drafts-always-staged-with-approve-button`: the Approve button sits at the
bottom of the thread.

What it does, after any send_message.py post in a channel:
  1. Finds pending cards for that channel staged in the last WINDOW_MIN minutes,
     not claimed, approved, voided or already moved twice.
  2. If every message of the card is older than the message just posted, it
     re-posts the same card messages (exact same draft text, same sha, same
     Approve/Reject buttons) below, and records the new ids as the anchor the
     same way the daemon's re-arm path does.
  3. The old copy is deleted once the new one is recorded (no
     duplicate cards). Both carry the same sha and the daemon's claim lock, so a
     click on the old copy mid-move still sends at most once.

It never changes the draft, the sha, the gate or the approval rule. Best
effort: any error prints a line and exits 0, so a reply is never blocked.
Usage: card_to_bottom.py --channel-id <id> --after-message-id <id>
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
GW = VAULT / "x_System/Assistant/discord-gateway"
PENDING = GW / "pending"
DONE_DIRS = [GW / "completed", GW / "failed", GW / "inflight", GW / "processed-markers",
             GW / "approvals", GW / "voided", GW / "cancelled"]
WINDOW_MIN = int(os.environ.get("CARD_TO_BOTTOM_WINDOW_MIN", "30"))
MAX_MOVES = 3
API = "https://discord.com/api/v10"


def _button_payload(sha: str) -> dict:
    """Same button rule as request_approval: Approve off on a not-ready card
    (card_buttons.py, rule ready-before-shown)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import card_buttons  # noqa: E402
    ready, why = card_buttons.is_ready_by_sha(sha[:12])
    return card_buttons.button_payload(sha, ready, why)


def _token() -> str:
    sys.path.insert(0, str(HERE))
    import send_message  # noqa: E402
    return send_message.load_token()


def _http(method: str, path: str, token: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        API + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bot {token}", "Content-Type": "application/json",
                 "User-Agent": "HarnessCardToBottom/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode() or "{}")


def _settled(sha: str, since: float = 0.0) -> bool:
    """A click, send, void or cancel AFTER the card was staged. An older failed/ record
    (a send that failed and was then restaged) does not count."""
    for d in DONE_DIRS:
        if not d.exists():
            continue
        for f in d.glob(sha + "*"):
            # Same for an older void of the same bytes: the identical draft, voided in one
            # thread and restaged in another, keeps its sha (e.g. a restaged approval card).
            if d.name in ("failed", "voided") and f.stat().st_mtime < since:
                continue
            # A .resolved marks an OLD failure as handled (often written right after the
            # restage); it says nothing about the fresh card.
            if d.name == "failed" and f.suffix == ".resolved":
                continue
            return True
    return False


def _staged_at(d: dict) -> float:
    try:
        return datetime.fromisoformat(str(d.get("rearmed_at") or d.get("created_at"))).timestamp()
    except Exception:  # noqa: BLE001
        return 0.0


def candidates(channel_id: str, after_id: int, now: float | None = None) -> list[tuple[Path, dict]]:
    now = now or time.time()
    out = []
    for p in sorted(PENDING.glob("*.json")):
        if p.name.count(".") != 1:  # skip .gate.json / .approval.json / .voided*
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:  # noqa: BLE001
            continue
        if str(d.get("discord_prompt_channel_id")) != str(channel_id):
            continue
        if d.get("claimed_at") or int(d.get("moved_to_bottom_count") or 0) >= MAX_MOVES:
            continue
        ids = [int(i) for i in (d.get("discord_prompt_message_ids") or []) if str(i).isdigit()]
        if not ids or max(ids) >= after_id:
            continue
        try:
            created = datetime.fromisoformat(str(d.get("moved_to_bottom_at") or d.get("created_at"))).timestamp()
        except Exception:  # noqa: BLE001
            continue
        if now - created > WINDOW_MIN * 60:
            continue
        sha = str(d.get("sha_prefix") or p.stem)
        if _settled(sha, _staged_at(d)):
            continue
        out.append((p, d))
    # Re-post in staging order, newest staged card last. Sorting by
    # file name (the draft hash) put cards in random order, so a card a worker just
    # restaged to sit at the bottom could land above an older one.
    out.sort(key=lambda pd: (str(pd[1].get("created_at") or ""), pd[0].name))
    return out


def _tapped(channel_id: str, d: dict, token: str) -> bool:
    """True when the owner already tapped this card (Approve or Reject), even if the
    daemon has not claimed it yet. In a rate-limited
    thread, taps queue 30 seconds apart for WhatsApp, so a tapped card sits in
    pending/ unclaimed; a verified note posted meanwhile re-posted the tapped
    card with a live button. Two signals, either one is enough:
      1. the router stripped the buttons from the clicked button message;
      2. a durable "Approved/Rejected via button ... sha:<prefix>" record sits
         in the thread after the card.
    Any read error counts as tapped: never re-post a card we cannot prove is untouched."""
    sha = str(d.get("sha_prefix") or "")
    ids = [int(i) for i in (d.get("discord_prompt_message_ids") or []) if str(i).isdigit()]
    btn = str(d.get("discord_token_message_id") or "")
    try:
        if btn:
            m = _http("GET", f"/channels/{channel_id}/messages/{btn}", token)
            if not m.get("components"):
                return True
        if ids:
            msgs = _http("GET", f"/channels/{channel_id}/messages?after={min(ids)}&limit=100", token)
            for m in msgs if isinstance(msgs, list) else []:
                c = str(m.get("content") or "")
                if f"sha:{sha}" in c and "via button" in c:
                    return True
    except Exception:  # noqa: BLE001  fail closed: leave the card where it is
        return True
    return False


def move(p: Path, d: dict, channel_id: str, token: str) -> str:
    sha = str(d.get("sha_prefix") or p.stem)
    if _tapped(channel_id, d, token):
        return f"skip: card {sha} was already tapped; left in place"
    token_id = str(d.get("discord_token_message_id") or "")
    draft_ids = [str(i) for i in d.get("discord_prompt_message_ids") or [] if str(i) != token_id]
    contents = [_http("GET", f"/channels/{channel_id}/messages/{i}", token).get("content", "") for i in draft_ids]
    if not all(contents):
        return "skip: could not read every card message"
    new_ids: list[str] = []
    try:
        for c in contents:
            # flags 4: no Gmail link preview boxes on the card.
            new_ids.append(_http("POST", f"/channels/{channel_id}/messages", token, {"content": c, "flags": 4})["id"])
        btn = _http("POST", f"/channels/{channel_id}/messages", token, _button_payload(sha))["id"]
    except Exception as exc:  # noqa: BLE001
        # Button or nothing: remove the half-posted copy.
        for i in new_ids:
            try:
                _http("DELETE", f"/channels/{channel_id}/messages/{i}", token)
            except Exception:  # noqa: BLE001
                pass
        return f"skip: repost failed, rolled back {len(new_ids)} messages ({exc})"
    # Re-read right before writing: if a click claimed it meanwhile, leave the record alone.
    cur = json.loads(p.read_text())
    if cur.get("claimed_at") or _settled(sha, _staged_at(cur)) or _tapped(channel_id, cur, token):
        # A tap landed on the old copy mid-move: remove the new copy so no live
        # duplicate button exists for a card that is already decided.
        for i in new_ids + [btn]:
            try:
                _http("DELETE", f"/channels/{channel_id}/messages/{i}", token)
            except Exception:  # noqa: BLE001
                pass
        return "posted, but a tap landed first; new copy removed, record unchanged"
    old_ids = [str(i) for i in (cur.get("discord_prompt_message_ids") or [])]
    cur.update({
        "discord_prompt_message_id": new_ids[-1] if new_ids else btn,
        "discord_draft_message_id": new_ids[-1] if new_ids else btn,
        "discord_token_message_id": btn,
        # Only the live copy is the card. The old copy is deleted below, so Owner
        # never sees two cards for one draft (duplicate cards are not allowed).
        # Both the old and new copy carry the same sha and the
        # daemon's claim lock, so a click on the old copy mid-move is still safe.
        "discord_prompt_message_ids": new_ids + [btn],
        "discord_retired_message_ids": list(cur.get("discord_retired_message_ids") or []) + old_ids,
        "moved_to_bottom_at": datetime.now(timezone.utc).isoformat(),
        "moved_to_bottom_count": int(cur.get("moved_to_bottom_count") or 0) + 1,
    })
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".ctb-")
    with os.fdopen(fd, "w") as fh:
        json.dump(cur, fh, indent=2)
    os.chmod(tmp, p.stat().st_mode & 0o777)
    os.replace(tmp, p)
    deleted = 0
    for i in old_ids:
        try:
            _http("DELETE", f"/channels/{channel_id}/messages/{i}", token)
            deleted += 1
        except Exception:  # noqa: BLE001  already gone or not ours
            pass
    return f"moved card {sha} below message, new button {btn}, deleted {deleted} old messages"


def batch_members(batch_full: str, channel_id: str) -> list[tuple[Path, dict]]:
    """Every pending member of one batch card in this channel."""
    out = []
    for p in sorted(PENDING.glob("*.json")):
        if p.name.count(".") != 1:
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:  # noqa: BLE001
            continue
        if (str(d.get("batch_full_sha") or "").lower() == batch_full
                and str(d.get("discord_prompt_channel_id")) == str(channel_id)):
            out.append((p, d))
    return out


def move_batch(batch_full: str, channel_id: str, token: str) -> str:
    """Move a batch card. A single-card move would re-post the batch text
    with ONE member's button, causing a tap to send one email while the card shows many. A batch
    card moves whole: same text, one `send sha:<batch>` button, every member re-anchored."""
    b12 = batch_full[:12]
    try:
        rec = json.loads((GW / "batches" / f"{b12}.json").read_text())
    except Exception as exc:  # noqa: BLE001
        return f"skip: batch record {b12} unreadable ({exc})"
    if str(rec.get("batch_full_sha") or "").lower() != batch_full:
        return f"skip: batch record {b12} does not match"
    members = batch_members(batch_full, channel_id)
    if len(members) != len(rec.get("members") or []):
        return f"skip: batch {b12} has members already claimed or missing; left in place"
    for p, d in members:
        sha = str(d.get("sha_prefix") or p.stem)
        if d.get("claimed_at") or _settled(sha, _staged_at(d)):
            return f"skip: batch {b12} already clicked; left in place"
    first = members[0][1]
    token_id = str(first.get("discord_token_message_id") or "")
    old_ids = [str(i) for i in first.get("discord_prompt_message_ids") or []]
    if any([str(i) for i in d.get("discord_prompt_message_ids") or []] != old_ids for _p, d in members):
        return f"skip: batch {b12} members point at different card messages; left in place"
    if int(first.get("moved_to_bottom_count") or 0) >= MAX_MOVES:
        return f"skip: batch {b12} already moved {MAX_MOVES} times"
    draft_ids = [i for i in old_ids if i != token_id]
    contents = [_http("GET", f"/channels/{channel_id}/messages/{i}", token).get("content", "") for i in draft_ids]
    if not draft_ids or not all(contents):
        return "skip: could not read every batch card message"
    new_ids: list[str] = []

    def _rollback() -> None:
        for i in new_ids:
            try:
                _http("DELETE", f"/channels/{channel_id}/messages/{i}", token)
            except Exception:  # noqa: BLE001
                pass

    try:
        for c in contents:
            new_ids.append(_http("POST", f"/channels/{channel_id}/messages", token, {"content": c, "flags": 4})["id"])
        btn = _http("POST", f"/channels/{channel_id}/messages", token, _button_payload(b12))["id"]
    except Exception as exc:  # noqa: BLE001
        _rollback()
        return f"skip: batch repost failed, rolled back {len(new_ids)} messages ({exc})"
    # Re-read right before writing: a click that landed meanwhile keeps the old anchors.
    fresh = batch_members(batch_full, channel_id)
    if len(fresh) != len(members) or any(d.get("claimed_at") for _p, d in fresh):
        new_ids.append(btn)
        _rollback()
        return f"skip: a click landed on batch {b12} first; old card kept"
    now_iso = datetime.now(timezone.utc).isoformat()
    for p, cur in fresh:
        cur.update({
            "discord_prompt_message_id": new_ids[-1],
            "discord_draft_message_id": new_ids[-1],
            "discord_token_message_id": btn,
            "discord_prompt_message_ids": new_ids + [btn],
            "discord_retired_message_ids": list(cur.get("discord_retired_message_ids") or []) + old_ids,
            "moved_to_bottom_at": now_iso,
            "moved_to_bottom_count": int(cur.get("moved_to_bottom_count") or 0) + 1,
        })
        fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".ctb-")
        with os.fdopen(fd, "w") as fh:
            json.dump(cur, fh, indent=2)
        os.chmod(tmp, p.stat().st_mode & 0o777)
        os.replace(tmp, p)
    deleted = 0
    for i in old_ids:
        try:
            _http("DELETE", f"/channels/{channel_id}/messages/{i}", token)
            deleted += 1
        except Exception:  # noqa: BLE001  already gone or not ours
            pass
    return (f"moved batch card {b12} ({len(fresh)} members) below message, new button {btn}, "
            f"deleted {deleted} old messages")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel-id", required=True)
    ap.add_argument("--after-message-id", required=True)
    a = ap.parse_args()
    try:
        cands = candidates(a.channel_id, int(a.after_message_id))
        if not cands:
            return 0
        tok = _token()
        done_batches: set[str] = set()
        for p, d in cands:
            batch = str(d.get("batch_full_sha") or "").lower()
            if batch:
                # One card, many members (request_batch_approval.py). Move it once,
                # as a batch, so its single Approve still sends every member.
                if batch not in done_batches:
                    done_batches.add(batch)
                    print("card_to_bottom:", move_batch(batch, a.channel_id, tok))
                continue
            print("card_to_bottom:", move(p, d, a.channel_id, tok))
    except Exception as e:  # noqa: BLE001
        print(f"card_to_bottom: skipped ({type(e).__name__}: {e})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
