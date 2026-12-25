#!/usr/bin/env python3
"""End a card's life the same way every time: void it, or replace it.

Prevent duplicate approval cards in a Discord
thread when a worker stages an email card, changes the draft, and stages a second
card. Nothing tied the two together, and there was no tool to void a card, so the
worker moved the record by hand and added one "[Voided]" line. The first card
kept its full draft text and its Approve and Reject buttons. The reply landed
under it and the second card under the reply, so the answer sat between two
email drafts.

What this module guarantees:
  1. One live card per send. When request_approval.py stages a card, every older
     live card in the same Discord thread for the same send (same Gmail thread,
     same Slack thread, same Teams reply, or the same recipients with a similar
     draft) is retired automatically (`after_stage`).
  2. A dead card never looks live. Retiring removes the buttons every time.
       - Owner has not written in the thread since the card posted: the card was
         worker churn they never answered, so its messages are deleted.
       - Owner has written since: they may have asked for the change, so the draft
         text stays as history (rule Draft Version History) with the buttons
         removed and a one-line label.
  3. One sanctioned void path for workers:
       card_lifecycle.py void --sha <prefix> --reason "<plain words>"
     Never edit a card message or move a pending file by hand.

It never changes a draft, a sha, a gate or an approval. It never touches a card
that was clicked, claimed, sent, part of a batch, or part of a multi-part
sequence. Best effort toward Discord: the record always moves to voided/ first,
so a dead card can never fire even if Discord cleanup fails.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import sys
import tempfile
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
GW = VAULT / "x_System/Assistant/discord-gateway"
PENDING = GW / "pending"
VOIDED = GW / "voided"
# A record here means a click, a send or a cancel already happened for that sha.
CLICKED_DIRS = [GW / "completed", GW / "failed", GW / "inflight", GW / "processed-markers",
                GW / "approvals", GW / "cancelled"]
API = "https://discord.com/api/v10"
OWNER_ID = "000000000000000000"
# A root Slack or Teams post, or a new email with no thread, has no thread id to
# prove two cards are one send. Then the drafts must also read alike.
SIMILARITY = float(os.environ.get("CARD_SUPERSEDE_SIMILARITY", "0.45"))


def _token() -> str:
    sys.path.insert(0, str(HERE))
    import send_message  # noqa: E402
    return send_message.load_token()


def _http(method: str, path: str, token: str, body: dict | None = None):
    req = urllib.request.Request(
        API + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bot {token}", "Content-Type": "application/json",
                 "User-Agent": "HarnessCardLifecycle/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read().decode()
        return json.loads(raw) if raw else {}


def _staged_at(d: dict) -> float:
    try:
        return datetime.fromisoformat(str(d.get("rearmed_at") or d.get("created_at"))).timestamp()
    except Exception:  # noqa: BLE001
        return 0.0


def _clicked(sha: str, since: float = 0.0) -> bool:
    """A click, send or cancel after the card was staged."""
    for d in CLICKED_DIRS:
        if not d.exists():
            continue
        for f in d.glob(sha + "*"):
            if d.name == "failed" and (f.suffix == ".resolved" or f.stat().st_mtime < since):
                continue
            return True
    return False


def _addresses(value: str) -> str:
    found = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", value or "")
    return ",".join(sorted({a.lower() for a in found}))


def _subject(value: str) -> str:
    return re.sub(r"^\s*((re|fwd?|aw)\s*:\s*)+", "", value or "", flags=re.I).strip().lower()


def draft_text(d: dict) -> str:
    for key, field in (("email", "body"), ("slack", "text"), ("teams", "text"),
                       ("whatsapp", "text")):
        if isinstance(d.get(key), dict):
            return str(d[key].get(field) or "")
    return ""


def intent_key(d: dict) -> tuple[str, bool]:
    """(key, needs_similar_text). Empty key: this card never replaces or is replaced."""
    if d.get("batch_full_sha") or d.get("sequence"):
        return "", False
    op = str(d.get("operation") or "")
    if op == "gmail_send":
        e = d.get("email") or {}
        acct = str(e.get("account") or "work").lower()
        if e.get("thread_id"):
            return f"gmail|{acct}|thread|{e['thread_id']}", False
        to = _addresses(str(e.get("to") or ""))
        return (f"gmail|{acct}|to|{to}", True) if to else ("", False)
    if op == "slack_post":
        s = d.get("slack") or {}
        if not s.get("channel"):
            return "", False
        if s.get("thread_ts"):
            return f"slack|{s['channel']}|{s['thread_ts']}", False
        return f"slack|{s['channel']}|root", True
    if op == "slack_update":
        s = d.get("slack") or {}
        if s.get("channel") and s.get("message_ts"):
            return f"slack_update|{s['channel']}|{s['message_ts']}", False
        return "", False
    if op == "teams_post":
        t = d.get("teams") or {}
        if not t.get("channel_id"):
            return "", False
        if t.get("reply_to"):
            return f"teams|{t.get('team_id')}|{t['channel_id']}|{t['reply_to']}", False
        return f"teams|{t.get('team_id')}|{t['channel_id']}|root", True
    if op == "whatsapp_send":
        w = d.get("whatsapp") or {}
        if not w.get("chat_jid"):
            return "", False
        return f"whatsapp|{w['chat_jid']}", True
    return "", False


def same_intent(new: dict, old: dict) -> bool:
    k_new, loose = intent_key(new)
    k_old, _ = intent_key(old)
    if not k_new or k_new != k_old:
        return False
    if not loose:
        return True
    if new.get("operation") == "gmail_send":
        s_new = _subject(str((new.get("email") or {}).get("subject") or ""))
        s_old = _subject(str((old.get("email") or {}).get("subject") or ""))
        if s_new and s_new == s_old:
            return True
    a = re.sub(r"\s+", " ", draft_text(new)).strip().lower()
    b = re.sub(r"\s+", " ", draft_text(old)).strip().lower()
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= SIMILARITY


def _load(path: Path) -> dict | None:
    try:
        d = json.loads(path.read_text())
        return d if isinstance(d, dict) else None
    except Exception:  # noqa: BLE001
        return None


def live_cards(channel_id: str, exclude_sha: str = "") -> list[tuple[Path, dict]]:
    """Posted, unclicked cards for one Discord thread."""
    out = []
    for p in sorted(PENDING.glob("*.json")):
        if p.name.count(".") != 1:  # skip .gate.json, .approval.json
            continue
        d = _load(p)
        if not d or str(d.get("discord_prompt_channel_id")) != str(channel_id):
            continue
        sha = str(d.get("sha_prefix") or p.stem)
        if sha == exclude_sha or d.get("claimed_at"):
            continue
        if not [i for i in (d.get("discord_prompt_message_ids") or []) if str(i).isdigit()]:
            continue  # no card in the thread yet (a stage in progress, or a batch member)
        if _clicked(sha, _staged_at(d)):
            continue
        out.append((p, d))
    return out


def owner_wrote_after(channel_id: str, message_id: str, approver_id: str, token: str) -> bool | None:
    """True or False when Discord answers; None when it cannot be read."""
    try:
        msgs = _http("GET", f"/channels/{channel_id}/messages?after={message_id}&limit=100", token)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(msgs, list):
        return None
    for m in msgs:
        author = m.get("author") or {}
        if str(author.get("id")) == str(approver_id) and not author.get("bot"):
            return True
    return False


def _write_voided(sha: str, rec: dict) -> None:
    VOIDED.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(VOIDED), prefix=".void-")
    with os.fdopen(fd, "w") as fh:
        json.dump(rec, fh, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, VOIDED / f"{sha}.json")


def clean_messages(channel_id: str, rec: dict, display: str, label: str, token: str) -> dict:
    """Remove a dead card from the thread. display: delete | history."""
    ids = [str(i) for i in (rec.get("discord_prompt_message_ids") or []) if str(i).isdigit()]
    btn = str(rec.get("discord_token_message_id") or (ids[-1] if ids else ""))
    done = {"display": display, "deleted": 0, "buttons_removed": False, "errors": []}
    if display == "history":
        try:
            _http("PATCH", f"/channels/{channel_id}/messages/{btn}", token,
                  {"content": f"**{label}**", "components": []})
            done["buttons_removed"] = True
            return done
        except Exception as exc:  # noqa: BLE001  fall through: a dead button must go
            done["errors"].append(f"label edit failed ({exc}); deleting the button message")
            ids = [btn]
    for i in ids:
        try:
            _http("DELETE", f"/channels/{channel_id}/messages/{i}", token)
            done["deleted"] += 1
            if i == btn:
                done["buttons_removed"] = True
        except Exception as exc:  # noqa: BLE001  already gone counts as clean
            if "404" in str(exc):
                done["deleted"] += 1
                done["buttons_removed"] = done["buttons_removed"] or i == btn
            else:
                done["errors"].append(f"{i}: {exc}")
    return done


def _leftover_of_sent(sha: str, cur: dict) -> bool:
    """This card is a second copy of a draft that already went out from an EARLIER card, and this
    copy was never tapped. Its live button could send the same thing twice,
    so it may be removed. Never true while a send is running."""
    done = _load(PENDING.parent / "completed" / f"{sha}.json")
    if not done or (PENDING.parent / "inflight" / f"{sha}.json").exists():
        return False
    tap = str((done.get("marker") or {}).get("message_id") or "")
    ids = [int(i) for i in (cur.get("discord_prompt_message_ids") or []) if str(i).isdigit()]
    return tap.isdigit() and bool(ids) and int(tap) < min(ids)


def retire(path: Path, rec: dict, reason: str, *, superseded_by: str = "",
           display: str = "auto", token: str | None = None) -> dict:
    """Void one live card: record to voided/ first, then clean the thread."""
    sha = str(rec.get("sha_prefix") or path.stem)
    cur = _load(path)
    if cur is None:
        return {"sha": sha, "status": "skip", "why": "pending record is gone"}
    leftover = not cur.get("claimed_at") and _leftover_of_sent(sha, cur)
    if cur.get("claimed_at") or (_clicked(sha, _staged_at(cur)) and not leftover):
        return {"sha": sha, "status": "skip", "why": "already clicked or sent; left alone"}
    if leftover:
        display = "delete"  # the sent card above is the record; this copy is only a risk
    channel = str(cur.get("discord_prompt_channel_id") or "")
    ids = [str(i) for i in (cur.get("discord_prompt_message_ids") or []) if str(i).isdigit()]
    token = token or _token()
    if display == "auto":
        wrote = owner_wrote_after(channel, max(ids, key=int), str(cur.get("approver_user_id") or OWNER_ID),
                                  token) if ids else False
        display = "delete" if wrote is False else "history"
    cur.update({
        "voided_at": datetime.now(timezone.utc).isoformat(),
        "void_reason": reason,
        "superseded_by": superseded_by,
        "void_display": display,
    })
    _write_voided(sha, cur)  # the card is dead from here, whatever Discord does next
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    label = ("Earlier version. Replaced by the newer card below. This one was not sent."
             if superseded_by else f"Voided: {reason.rstrip('.')}. Nothing sent.")
    out = {"sha": sha, "status": "retired", "superseded_by": superseded_by}
    if ids and channel:
        out.update(clean_messages(channel, cur, display, label, token))
    return out


def after_stage(new: dict, prev_same_sha_ids: list[str] | None = None,
                token: str | None = None) -> list[dict]:
    """Called right after a card posts. Leaves exactly one live card for this send."""
    channel = str(new.get("discord_prompt_channel_id") or "")
    sha = str(new.get("sha_prefix") or "")
    results: list[dict] = []
    if not channel or not sha:
        return results
    keep = {str(i) for i in (new.get("discord_prompt_message_ids") or [])}
    stale = [str(i) for i in (prev_same_sha_ids or []) if str(i).isdigit() and str(i) not in keep]
    if stale:
        # The same draft staged again: the old copy is a pure duplicate. Delete it.
        token = token or _token()
        res = clean_messages(channel, {"discord_prompt_message_ids": stale}, "delete", "", token)
        results.append({"sha": sha, "status": "old copy of the same draft removed", **res})
    for path, old in live_cards(channel, exclude_sha=sha):
        if not same_intent(new, old):
            continue
        token = token or _token()
        results.append(retire(path, old, "replaced by a newer card for the same send",
                              superseded_by=sha, token=token))
    return results


def void(sha: str, reason: str, display: str = "auto") -> dict:
    """Worker path. Also finishes the cleanup of a card someone voided by hand."""
    matches = [p for p in sorted(PENDING.glob(f"{sha}*.json")) if p.name.count(".") == 1]
    if len(matches) > 1:
        return {"sha": sha, "status": "error", "why": "sha prefix matches more than one card"}
    if matches:
        rec = _load(matches[0])
        if rec is None:
            return {"sha": sha, "status": "error", "why": "pending record unreadable"}
        return retire(matches[0], rec, reason, display=display)
    old = [p for p in sorted(VOIDED.glob(f"{sha}*.json")) if p.name.count(".") == 1]
    if len(old) != 1:
        return {"sha": sha, "status": "error", "why": "no pending or voided card with that sha"}
    rec = _load(old[0])
    if rec is None:
        return {"sha": sha, "status": "error", "why": "voided record unreadable"}
    full = str(rec.get("sha_prefix") or old[0].stem)
    if (PENDING / f"{full}.json").exists() or _clicked(full, _staged_at(rec)):
        return {"sha": sha, "status": "skip", "why": "that sha is live again or was clicked"}
    channel = str(rec.get("discord_prompt_channel_id") or "")
    ids = [str(i) for i in (rec.get("discord_prompt_message_ids") or []) if str(i).isdigit()]
    if not channel or not ids:
        return {"sha": sha, "status": "skip", "why": "voided record has no card messages"}
    token = _token()
    if display == "auto":
        display = "delete"  # already dead and already labelled once: remove the debris
    label = f"Voided: {reason.rstrip('.')}. Nothing sent."
    return {"sha": full, "status": "voided card cleaned up",
            **clean_messages(channel, rec, display, label, token)}


def sweep_dead(days: float = 3.0, pace: float = 0.4, limit: int = 400) -> dict:
    """Strip the buttons from cards that were voided the old way and still show
    them. Text is left as is. Skips batch cards and any sha that is live again."""
    import time
    cutoff = time.time() - days * 86400
    token = _token()
    out = {"checked": 0, "buttons_removed": 0, "already_clean": 0, "gone": 0, "errors": 0, "fixed": []}
    files = sorted((f for f in VOIDED.glob("*.json") if f.name.count(".") == 1 and f.stat().st_mtime >= cutoff),
                   key=lambda f: f.stat().st_mtime, reverse=True)[:limit]
    for f in files:
        rec = _load(f)
        if not rec or rec.get("batch_full_sha"):
            continue
        sha = str(rec.get("sha_prefix") or f.stem)
        channel = str(rec.get("discord_prompt_channel_id") or "")
        btn = str(rec.get("discord_token_message_id") or "")
        if not btn:
            ids = [str(i) for i in (rec.get("discord_prompt_message_ids") or []) if str(i).isdigit()]
            btn = ids[-1] if ids else ""
        if not channel or not btn or (PENDING / f"{sha}.json").exists():
            continue
        out["checked"] += 1
        try:
            msg = _http("GET", f"/channels/{channel}/messages/{btn}", token)
            if not (isinstance(msg, dict) and msg.get("components")):
                out["already_clean"] += 1
            else:
                _http("PATCH", f"/channels/{channel}/messages/{btn}", token, {"components": []})
                out["buttons_removed"] += 1
                out["fixed"].append(sha)
        except Exception as exc:  # noqa: BLE001
            if "404" in str(exc):
                out["gone"] += 1
            else:
                out["errors"] += 1
        time.sleep(pace)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Void or inspect approval cards")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("void", help="void one card and clean it out of the thread")
    v.add_argument("--sha", required=True, help="sha prefix shown on the card record")
    v.add_argument("--reason", required=True, help="plain words; shown on the card if its text stays")
    g = v.add_mutually_exclusive_group()
    g.add_argument("--delete", action="store_true", help="always delete the card messages")
    g.add_argument("--keep-text", action="store_true", help="keep the draft text, remove the buttons")
    ls = sub.add_parser("live", help="list live cards in one thread")
    ls.add_argument("--channel-id", required=True)
    sw = sub.add_parser("sweep-dead", help="remove buttons from recently voided cards that still show them")
    sw.add_argument("--days", type=float, default=3.0)
    a = ap.parse_args()
    if a.cmd == "sweep-dead":
        print(json.dumps(sweep_dead(a.days), indent=2))
        return 0
    if a.cmd == "void":
        display = "delete" if a.delete else "history" if a.keep_text else "auto"
        out = void(a.sha, a.reason, display)
        print(json.dumps(out, indent=2))
        return 0 if out.get("status") not in ("error",) else 1
    cards = [{"sha": str(d.get("sha_prefix") or p.stem), "operation": d.get("operation"),
              "intent": intent_key(d)[0], "created_at": d.get("created_at")}
             for p, d in live_cards(a.channel_id)]
    print(json.dumps(cards, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
