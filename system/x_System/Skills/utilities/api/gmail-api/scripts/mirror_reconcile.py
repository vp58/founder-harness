#!/usr/bin/env python3
"""Keep Approve cards and their Gmail copies in step so staged
drafts stay aligned with the actual mailbox.

One source of truth: Gmail. Every email Approve card has a Gmail copy
(mirror_card_draft.py). This step compares each live card with its copy, both ways:

  ok        the unsent copy passed the To, Cc, subject and body comparison.
  spacing   the copy differs from the card ONLY in spacing: same letters, case, links,
            formatting, recipients and attachment names. The copy is rewritten from the
            approved card and checked again (spacing-only drift is
            cleaned up automatically to keep the copy consistent).
            The comparison itself is not loosened: the card stays held until the
            rewritten copy passes it.
  differs   the comparison detected an edit in Gmail. The card is
            marked `gmail_mirror_differs`, the send daemon refuses it, the approval interface
            hides the Send action, and the owner is notified once in the card's thread.
  sent      the copy is gone and the thread (or Sent) holds a send after the card
            was staged. The card is voided so it can never send twice.
  missing   the copy is gone with no send. mirror_card_draft.py --heal-live
            re-creates it once; a second disappearance is left alone.
  unknown   Gmail could not be read. Nothing changes; the send daemon refuses
            (fail closed) until a read works.

Then the leftover copies: a Gmail draft written for a card that is no longer live
(sent, voided or replaced). It is deleted ONLY when provably stale: the email went
out, or a newer draft sits on the same thread. A readable copy is saved first at
~/.local/state/feed-bridge/deleted-drafts/ (same place the app's Delete uses).
Anything else stays and is listed. Never sends anything.

  mirror_reconcile.py                 report only (JSON)
  mirror_reconcile.py --apply         make the repairs above
Runs every 5 minutes inside card_buttons.py sweep --recheck. The send daemon refuses a
card carrying `gmail_mirror_differs` for anything but spacing.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
GATEWAY = VAULT / "x_System/Assistant/discord-gateway"
LIFECYCLE = VAULT / "x_System/Skills/utilities/api/discord-api/scripts/card_lifecycle.py"
SEND_MSG = VAULT / "x_System/Scripts/notify.py"
COPIES = Path(os.path.expanduser("~/.local/state/feed-bridge/deleted-drafts"))
ERRORS_CHANNEL = "100000000007366903"
ACCOUNT_USER = {"work": "owner%40company.example", "personal": "owner%40gmail.com"}
LEFTOVER_ALERT_SEC = 30 * 60     # a sent email's copy still here after this: tell Owner once


def _gws_default(account, route, params):
    sys.path.insert(0, str(HERE))
    import thread_drafts as _td
    return _td._gws(account, route, params)


# ---------- text compare ----------

def flat(text: str) -> str:
    t = re.sub(r"(?is)<(style|script).*?</\1>", " ", text or "")
    t = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"(?m)^\s*>.*$", " ", t)              # quoted history Gmail adds to replies
    t = re.sub(r"(?s)\bOn [^\n]{5,200}wrote:.*$", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def norm(text: str) -> str:
    return flat(text).lower()


def addrs(value) -> list:
    return sorted(set(x.lower() for x in re.findall(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+", str(value or ""))))


def subj(s: str) -> str:
    return re.sub(r"^(re|fwd?):\s*", "", norm(s)).strip()


def compare(email: dict, copy: dict) -> list:
    """Differences detected in To, Cc, normalized subject and body. An empty list does not establish an exact match."""
    diffs = []
    for f in ("to", "cc"):
        if addrs(email.get(f)) != addrs(copy.get(f)):
            diffs.append(f)
    if subj(email.get("subject", "")) != subj(copy.get("subject", "")):
        diffs.append("subject")
    a, b = norm(email.get("body", "")), norm(copy.get("body", ""))
    # The copy may carry a signature or quoted text the card body lacks; the card's own
    # words must all be there, in order, and nothing of substance added.
    if a and (a not in b or len(b) - len(a) > max(400, len(a) // 2)):
        diffs.append("body")
    return diffs


def _markup(rich: str) -> tuple:
    """Links and formatting in an HTML body, so a repair never undoes one they changed."""
    links = sorted(html.unescape(u) for u in re.findall(r"""(?i)<a\b[^>]*?\bhref=["']([^"']+)""", rich or ""))
    marks = sorted(t.lower() for t in re.findall(r"(?i)<(b|strong|i|em|u|s|strike|font|img|table|h[1-6])\b", rich or ""))
    return links, marks


def spacing_only(email: dict, copy: dict, diffs: list) -> bool:
    """True when the copy is the card's text with nothing but spacing changed.

    Stricter than compare() on everything else: any other sign of an edit in Gmail
    (a letter, a capital, a link, bold, a Bcc, an attachment) means their version wins."""
    if diffs != ["body"] or not copy.get("html"):
        return False
    a, b = (re.sub(r"\s+", "", flat(x.get("body", ""))) for x in (email, copy))
    if not a or a != b or addrs(email.get("bcc")) != addrs(copy.get("bcc")):
        return False
    if sorted(Path(f).name for f in email.get("attachments") or []) != sorted(copy.get("files") or []):
        return False
    sys.path.insert(0, str(HERE))
    import create_html_draft as _chd
    blocks, signature = _chd.split_body_file(email["body"])
    return _markup(_chd.build_html_body(blocks, signature_block=signature)) == _markup(copy["html"])


def _parts(payload) -> tuple:
    """(plain text, html, attachment names) of a Gmail message payload."""
    plain, rich, files = [], [], []

    def walk(part):
        mime = part.get("mimeType", "")
        if part.get("filename"):
            files.append(part["filename"])
            return
        data = (part.get("body") or {}).get("data")
        if data:
            raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
            (plain if mime == "text/plain" else rich if mime == "text/html" else []).append(raw)
        for p in part.get("parts") or []:
            walk(p)
    walk(payload or {})
    return "\n".join(plain), "\n".join(rich), files


def _text(payload) -> str:
    plain, rich, _ = _parts(payload)
    return plain or rich


def read_copy(account, draft_id, gws) -> dict | None:
    """The Gmail draft as {to, cc, subject, body, labels, thread_id}; None when gone."""
    try:
        data = gws(account, ("drafts", "get"), {"id": draft_id, "format": "full"})
    except Exception as exc:  # noqa: BLE001
        if re.search(r"404|not ?found|notFound|asset_not_found|Requested entity was not found", str(exc), re.I):
            return None
        raise
    m = data.get("message") or {}
    h = {x["name"].lower(): x["value"] for x in (m.get("payload") or {}).get("headers", [])}
    labels = m.get("labelIds") or []
    if "DRAFT" not in labels or "TRASH" in labels:
        return None
    plain, rich, files = _parts(m.get("payload"))
    return {"to": h.get("to", ""), "cc": h.get("cc", ""), "bcc": h.get("bcc", ""),
            "subject": h.get("subject", ""), "body": plain or rich, "html": rich, "files": files, "labels": labels, "thread_id": m.get("threadId", ""),
            "message_id": m.get("id", ""), "internal_ms": int(m.get("internalDate") or 0)}


def _ts(iso: str) -> float:
    try:
        return dt.datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return 0.0


def sent_after(account, thread_id, since: float, gws) -> bool:
    if not thread_id:
        return False
    th = gws(account, ("threads", "get"), {"id": thread_id, "format": "minimal"})
    for m in th.get("messages") or []:
        lb = m.get("labelIds") or []
        if "SENT" in lb and "DRAFT" not in lb and int(m.get("internalDate") or 0) / 1000 > since:
            return True
    return False


def card_email(rec: dict) -> dict:
    e = dict(rec.get("email") or {})
    if not e.get("body") and e.get("body_file"):
        try:
            e["body"] = Path(e["body_file"]).read_text()
        except OSError:
            pass
    return e


def mirror_id(sha: str, rec: dict) -> str:
    did = rec.get("gmail_mirror_draft_id") or ""
    if not did:
        try:
            did = json.loads((GATEWAY / "mirrors" / f"{sha}.json").read_text()).get("draft_id", "")
        except (OSError, ValueError):
            did = ""
    return did


def card_state(rec: dict, gws=None, sha: str = "", present=None) -> dict:
    """Where one email card stands against its Gmail copy. Never raises."""
    gws = gws or _gws_default
    if rec.get("operation") != "gmail_send":
        return {"status": "ok", "detail": "not an email"}
    did = mirror_id(sha or str(rec.get("sha_prefix") or ""), rec)
    if not did:
        return {"status": "no_mirror", "detail": "no Gmail copy recorded"}
    email = card_email(rec)
    account = email.get("account") or "work"
    try:
        listed = (present or {}).get(account)
        copy = None if (listed is not None and did not in listed) else read_copy(account, did, gws)
        if copy is not None:
            diffs = compare(email, copy)
            if diffs:
                if spacing_only(email, copy, diffs):
                    return {"status": "spacing", "diffs": diffs, "draft_id": did,
                            "message_id": copy.get("message_id", ""),
                            "detail": "the Gmail copy differs from the card only in spacing"}
                return {"status": "differs", "diffs": diffs, "draft_id": did,
                        "detail": "the Gmail copy was changed: " + ", ".join(diffs)}
            return {"status": "ok", "draft_id": did, "detail": "Gmail comparison passed for To, Cc, subject and body"}
        tid = rec.get("gmail_mirror_thread_id") or email.get("thread_id") or ""
        if sent_after(account, tid, _ts(rec.get("created_at", "")), gws):
            return {"status": "sent", "draft_id": did, "detail": "already sent from Gmail"}
        return {"status": "missing", "draft_id": did, "detail": "the Gmail copy is gone and nothing was sent"}
    except Exception as exc:  # noqa: BLE001
        return {"status": "unknown", "draft_id": did, "detail": f"could not read Gmail: {str(exc)[:160]}"}


# ---------- record writes ----------

def _set(path: Path, fields: dict, drop=()):
    data = json.loads(path.read_text())
    data.update(fields)
    for k in drop:
        data.pop(k, None)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.replace(tmp, path)


def _post(channel, text):
    if channel:
        subprocess.run([sys.executable, str(SEND_MSG), "--channel-id", str(channel), "--message", text],
                       capture_output=True, text=True, timeout=180)


def _void(sha, reason):
    r = subprocess.run([sys.executable, str(LIFECYCLE), "void", "--sha", sha, "--reason", reason],
                       capture_output=True, text=True, timeout=180)
    return r.returncode == 0, (r.stdout + r.stderr)[-300:]


def save_copy(account, draft_id, copy, why) -> Path:
    COPIES.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(COPIES, 0o700)
    p = COPIES / f"reconcile-{account}-{draft_id}.json"
    data = {"account": account, "gmail_draft_id": draft_id, "thread_id": copy.get("thread_id", ""),
            "to": copy.get("to"), "cc": copy.get("cc"), "subject": copy.get("subject"),
            "body": copy.get("body"), "why": why, "saved_at": dt.datetime.now(dt.timezone.utc).isoformat()}
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, ensure_ascii=False)
    return p


def _delete(account, draft_id):
    r = subprocess.run([sys.executable, str(HERE / "delete_draft.py"), "--account", account, "--id", draft_id],
                       capture_output=True, text=True, timeout=180)
    return r.returncode == 0, (r.stdout + r.stderr)[-300:]


def _rewrite(sha, message_id):
    """Write the approved card's text over its Gmail copy (mirror_card_draft.py), only if
    the copy is still the one just compared."""
    sys.path.insert(0, str(HERE))
    import mirror_card_draft as _mcd
    return _mcd.attempt(sha, "", only_if=message_id)


SPACING_TRIES = 3  # then it is reported like any other difference, never looped on


def heal_spacing(path: Path, rec: dict, st: dict, gws, rewriter) -> tuple:
    """Rewrite a spacing-only copy and check it again. Returns (new state, action)."""
    sha, tries = path.stem, int(rec.get("gmail_mirror_spacing_tries") or 0)
    if tries >= SPACING_TRIES:
        return {**st, "status": "differs"}, f"still not matching after {tries} rewrites"
    # Held until the rewritten copy passes the standard comparison.
    _set(path, {"gmail_mirror_differs": {"at": time.time(), "diffs": ["spacing"]}})
    state, detail = rewriter(sha, st.get("message_id", ""))
    if not path.exists():
        return st, "card no longer pending"
    if state != "transient":  # a busy sign-in is not a failed repair
        _set(path, {"gmail_mirror_spacing_tries": tries + 1})
    if state != "done":
        return st, f"spacing repair will retry: {str(detail)[:160]}"
    new = card_state(json.loads(path.read_text()), gws, sha)
    if new["status"] == "ok":
        _set(path, {}, drop=("gmail_mirror_differs", "gmail_mirror_spacing_tries"))
        return new, "spacing cleaned, Gmail comparison passed"
    return new, "" if new["status"] == "differs" else "rewritten, not confirmed yet"


# ---------- the pass ----------

def live_cards(gateway=GATEWAY):
    for p in sorted((gateway / "pending").glob("*.json")):
        if p.name.count(".") != 1:
            continue
        try:
            rec = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get("operation") == "gmail_send":
            yield p, rec


def leftover_copies(gateway=GATEWAY):
    """Mirror sidecars whose card is no longer live: (sha, where, card record, sidecar)."""
    for p in sorted((gateway / "mirrors").glob("*.json")):
        sha = p.stem
        if (gateway / "pending" / p.name).exists() or (gateway / "inflight" / p.name).exists():
            continue
        try:
            side = json.loads(p.read_text())
        except (OSError, ValueError):
            continue
        for where in ("completed", "voided", "cancelled", "failed"):
            f = gateway / where / p.name
            if f.exists():
                try:
                    rec = json.loads(f.read_text())
                except (OSError, ValueError):
                    rec = {}
                yield sha, where, rec, side
                break


def reconcile(apply=False, gws=None, gateway=GATEWAY, voider=None, deleter=None, poster=None,
              lister=None, rewriter=None) -> list:
    gws = gws or _gws_default
    voider = voider or _void
    deleter = deleter or _delete
    poster = poster or _post
    rewriter = rewriter or _rewrite
    rows = []
    # List each mailbox once; only drafts still there are read in full.
    if lister is None:
        sys.path.insert(0, str(HERE))
        import thread_drafts as _td
        lister = _td.list_drafts
    present, threads = {}, {}
    for acct in ("work", "personal"):
        try:
            got = lister(acct)
            present[acct] = {d["id"] for d in got}
            threads[acct] = {d["id"]: d.get("threadId") for d in got}
        except Exception as exc:  # noqa: BLE001
            present[acct] = None
            rows.append({"sha": "", "status": "unknown", "detail": f"could not list {acct} drafts: {str(exc)[:160]}"})
    for path, rec in live_cards(gateway):
        sha = path.stem
        st = card_state(rec, gws, sha, present)
        row = {"sha": sha[:12], "to": (rec.get("email") or {}).get("to", ""), **st}
        if apply:
            if st["status"] == "spacing":
                st, action = heal_spacing(path, rec, st, gws, rewriter)
                row.update(st)
                if action:
                    row["action"] = action
                rec = json.loads(path.read_text()) if path.exists() else rec
            if st["status"] == "sent":
                ok, out = voider(sha, "Already sent from Gmail, so this card can never send it twice")
                row["action"] = "voided" if ok else f"void failed: {out}"
            elif st["status"] == "differs":
                if (rec.get("gmail_mirror_differs") or {}).get("diffs") in (None, ["spacing"]):
                    _set(path, {"gmail_mirror_differs": {"at": time.time(), "diffs": st["diffs"]}})
                    poster(rec.get("discord_prompt_channel_id"),
                           f"Your Gmail draft to {row['to']} no longer matches its card "
                           f"({', '.join(st['diffs'])} changed). Your Gmail version wins: the card will not send. "
                           "Send it from Gmail, or ask here for a new card.")
                    row["action"] = "flagged"
            elif st["status"] == "ok" and rec.get("gmail_mirror_differs"):
                _set(path, {}, drop=("gmail_mirror_differs",))
                row["action"] = "flag cleared"
        rows.append(row)
    # leftover Gmail copies of cards that are no longer live
    for sha, where, rec, side in leftover_copies(gateway):
        did = side.get("draft_id")
        # completed records nest the card under "pending"
        account = ((rec.get("email") or (rec.get("pending") or {}).get("email") or {}).get("account")
                   or "work")
        if not did or present.get(account) is None or did not in present[account]:
            continue
        try:
            copy = read_copy(account, did, gws)
        except Exception as exc:  # noqa: BLE001
            rows.append({"sha": sha[:12], "status": "leftover_unknown", "detail": str(exc)[:160]})
            continue
        if copy is None:
            continue
        tid = copy.get("thread_id") or side.get("thread_id", "")
        why = ""
        try:
            if where == "completed" or sent_after(account, tid, copy["internal_ms"] / 1000, gws):
                why = "the email already went out"
            elif where in ("voided", "cancelled") and tid:
                others = [d for d, t in (threads.get(account) or {}).items() if t == tid and d != did]
                newer = [read_copy(account, d, gws) for d in others]
                if any(c and c["internal_ms"] > copy["internal_ms"] for c in newer):
                    why = "the card was replaced and a newer draft sits on the same thread"
        except Exception as exc:  # noqa: BLE001
            rows.append({"sha": sha[:12], "status": "leftover_unknown", "detail": str(exc)[:160]})
            continue
        row = {"sha": sha[:12], "status": "leftover_stale" if why else "leftover_kept", "where": where,
               "to": copy.get("to"), "subject": copy.get("subject"), "draft_id": did, "account": account,
               "detail": why or f"card {where}: {str(rec.get('void_reason') or '')[:120]}"}
        if apply and why:
            kept = save_copy(account, did, copy, why)
            ok, out = deleter(account, did)
            row["action"] = f"deleted, copy kept at {kept.name}" if ok else f"delete failed: {out}"
            done = _ts(rec.get("completed_at", ""))
            if not ok and where == "completed" and done and not side.get("leftover_told") \
                    and time.time() - done > LEFTOVER_ALERT_SEC:
                link = f"https://mail.google.com/mail/?authuser={ACCOUNT_USER[account]}#all/{tid}"
                poster((rec.get("pending") or {}).get("discord_prompt_channel_id") or ERRORS_CHANNEL,
                       f"Your email to {copy.get('to')} was sent, but [its old draft](<{link}>) is still in "
                       "Gmail after 30 minutes of delete retries. Please don't press Send on it. "
                       "The retries continue every 5 minutes.")
                _set(gateway / "mirrors" / f"{sha}.json", {"leftover_told": time.time()})
        rows.append(row)
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    rows = reconcile(apply=args.apply)
    print(json.dumps(rows, indent=1, default=str))
    bad = [r for r in rows if r.get("status") in ("differs", "spacing", "sent", "missing", "unknown", "leftover_stale",
                                                   "leftover_unknown") and not r.get("action")]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
