#!/usr/bin/env python3
"""Look after drafts: one per conversation, and never lose one.

  thread_drafts.py check                 conversations with two or more drafts
  thread_drafts.py sent-dupes            drafts that repeat an email already sent
  thread_drafts.py visible               drafts whose original email sits in Spam or Trash

These only look. Two of them can change something, and only when the owner said yes:

  thread_drafts.py dedupe --delete       keeps the newest draft in each conversation and deletes the others for good
  thread_drafts.py sent-dupes --delete   deletes those drafts for good
  thread_drafts.py visible --move-to-inbox   takes the original out of Spam, once someone checked who it is from
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
_GWS_ACCT = str(HERE.parents[4] / "Scripts" / "gws-acct")


def _gws(account, route, params, timeout=60):
    cmd = [_GWS_ACCT, account, "gmail", "users", *route,
           "--params", json.dumps({"userId": "me", **params})]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    out = r.stdout or ""
    start = out.find("{")
    if r.returncode != 0 or start < 0:
        raise RuntimeError(f"gws {'.'.join(route)} failed: {(r.stderr or out).strip()[:300]}")
    return json.loads(out[start:])


def list_drafts(account, q=None):
    """Return [{id, threadId}] for every draft (paged)."""
    out, token = [], None
    while True:
        params = {"maxResults": 500}
        if q:
            params["q"] = q
        if token:
            params["pageToken"] = token
        data = _gws(account, ("drafts", "list"), params)
        for d in data.get("drafts", []) or []:
            out.append({"id": d["id"], "threadId": d.get("message", {}).get("threadId")})
        token = data.get("nextPageToken")
        if not token:
            return out


def draft_meta(account, draft_id):
    data = _gws(account, ("drafts", "get"), {"id": draft_id, "format": "metadata"})
    m = data.get("message", {})
    h = {x["name"].lower(): x["value"] for x in m.get("payload", {}).get("headers", [])}
    return {"id": draft_id, "threadId": m.get("threadId"), "labels": m.get("labelIds") or [],
            "internalDate": int(m.get("internalDate") or 0), "to": h.get("to", ""),
            "subject": h.get("subject", ""), "snippet": m.get("snippet", "")}


def _live(meta):
    return "DRAFT" in meta["labels"] and "SENT" not in meta["labels"] and "TRASH" not in meta["labels"]


def drafts_on_thread(account, thread_id, lister=None, getter=None):
    """Live drafts on one thread, newest first. Raises on read failure (fail closed)."""
    if not thread_id:
        return []
    lister = lister or list_drafts
    getter = getter or draft_meta
    ids = [d["id"] for d in lister(account) if d.get("threadId") == thread_id]
    metas = [getter(account, i) for i in ids]
    metas = [m for m in metas if _live(m) and m.get("threadId") == thread_id]
    return sorted(metas, key=lambda m: m["internalDate"], reverse=True)


# The same people and the same subject: often the same email written twice, sometimes not. The caller decides.
import email.utils as _eu
import re as _re


def _addr_set(value):
    return frozenset(a.strip().lower() for _n, a in _eu.getaddresses([value or ""]) if a.strip())


def _norm_subject(value):
    return _re.sub(r"\s+", " ", _re.sub(r"^(?:\s*(?:re|fwd?|fw)\s*:\s*)+", "", value or "", flags=_re.I)).strip().lower()


def drafts_to_same_people(account, to_value, subject, lister=None, getter=None):
    """Live drafts whose To set and subject match, newest first. Raises on read failure."""
    exact = lambda v: _re.sub(r"\s+", " ", v or "").strip().lower()  # a "Re:" draft is a different email
    want_to, want_subj = _addr_set(to_value), exact(subject)
    if not want_to or not want_subj:
        return []
    lister = lister or list_drafts
    getter = getter or draft_meta
    q = " ".join(f"to:{a}" for a in sorted(want_to))
    metas = [getter(account, d["id"]) for d in lister(account, q=q)]
    metas = [m for m in metas if _live(m) and _addr_set(m["to"]) == want_to
             and exact(m["subject"]) == want_subj]
    return sorted(metas, key=lambda m: m["internalDate"], reverse=True)


def sent_duplicate_drafts(account, days=14, lister=None, getter=None, sent_lookup=None):
    """Live drafts whose recipients already got a SENT email with the same subject in
    the last `days` days. Sending one from Gmail would repeat that email."""
    lister = lister or list_drafts
    getter = getter or draft_meta
    if sent_lookup is None:
        def sent_lookup(acct, to_set, subj):
            q = " ".join(f"to:{a}" for a in sorted(to_set)) + f" in:sent newer_than:{days}d"
            data = _gws(acct, ("messages", "list"), {"q": q, "maxResults": 20})
            hits = []
            for m in data.get("messages", []) or []:
                md = _gws(acct, ("messages", "get"), {"id": m["id"], "format": "metadata"})
                labels = md.get("labelIds") or []
                h = {x["name"].lower(): x["value"] for x in md.get("payload", {}).get("headers", [])}
                if "SENT" in labels and "DRAFT" not in labels and _norm_subject(h.get("subject")) == subj:
                    hits.append({"id": m["id"], "threadId": m.get("threadId"), "date": h.get("date", "")})
            return hits
    out = []
    for d in lister(account):
        m = getter(account, d["id"])
        if not _live(m):
            continue
        to_set, subj = _addr_set(m["to"]), _norm_subject(m["subject"])
        if not to_set or not subj or _re.match(r"\s*(re|fwd?|fw)\s*:", m["subject"] or "", _re.I):
            continue  # a reply or forward is a new message in a conversation, not a repeat
        hits = [h for h in sent_lookup(account, to_set, subj) if h.get("threadId") != m.get("threadId")]
        if hits:
            out.append({**m, "already_sent": hits})
    return out


# A reply goes under the newest real message in the conversation, whoever sent it, read fresh each time.
_SKIP_LABELS = {"DRAFT", "SPAM", "TRASH"}


def pick_anchor(messages):
    """Newest non-draft, non-spam, non-trash message dict from a threads.get list."""
    real = [m for m in messages or [] if not (_SKIP_LABELS & set(m.get("labelIds") or []))]
    if not real:
        return None
    return max(real, key=lambda m: int(m.get("internalDate") or 0))


def newest_anchor(account, thread_id, getter=None):
    """Return the reply anchor for a thread, read fresh.

    {gmail_id, rfc_id, references, from, to, cc, date} where references is the
    full chain to put in the reply (anchor's own References plus its Message-ID).
    None when the thread has no real message. Raises on read failure.
    """
    if not thread_id:
        return None
    if getter is None:
        def getter(acct, tid):
            return _gws(acct, ("threads", "get"), {"id": tid, "format": "metadata"})
    data = getter(account, thread_id)
    m = pick_anchor(data.get("messages", []))
    if not m:
        return None
    h = {x["name"].lower(): x["value"] for x in m.get("payload", {}).get("headers", [])}
    rfc = (h.get("message-id") or "").strip()
    chain = (h.get("references") or h.get("in-reply-to") or "").split()
    if rfc and rfc not in chain:
        chain.append(rfc)
    return {"gmail_id": m.get("id"), "rfc_id": rfc, "references": " ".join(chain),
            "from": h.get("from", ""), "to": h.get("to", ""), "cc": h.get("cc", ""),
            "date": h.get("date", ""), "internalDate": int(m.get("internalDate") or 0)}


def anchor_check(account, thread_id, given_id, getter=None):
    """(anchor, reason). reason is "" when given_id already is the newest message,
    else a plain sentence saying which message the reply must attach to instead."""
    a = newest_anchor(account, thread_id, getter=getter)
    if not a or not given_id:
        return a, ""
    if given_id in (a["gmail_id"], a["rfc_id"]):
        return a, ""
    return a, (f"reply target {given_id} is not the newest message in the conversation; "
               f"the newest is {a['gmail_id']} from {a['from']} ({a['date']}). "
               "A reply attaches to the newest message.")


def duplicate_groups(account, lister=None, getter=None):
    lister = lister or list_drafts
    getter = getter or draft_meta
    by_thread = {}
    for d in lister(account):
        if d.get("threadId"):
            by_thread.setdefault(d["threadId"], []).append(d["id"])
    groups = {}
    for tid, ids in by_thread.items():
        if len(ids) < 2:
            continue
        metas = [m for m in (getter(account, i) for i in ids) if _live(m)]
        if len(metas) >= 2:
            groups[tid] = sorted(metas, key=lambda m: m["internalDate"], reverse=True)
    return groups


def delete_drafts(account, ids):
    if not ids:
        return 0, ""
    cmd = [sys.executable, str(HERE / "delete_draft.py"), "--account", account]
    for i in ids:
        cmd += ["--id", i]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    return r.returncode, (r.stdout + r.stderr).strip()


HIDDEN_LABELS = ("SPAM", "TRASH")


def hidden_originals(account, thread_id, getter=None):
    """Non-draft messages on the thread that Gmail hides from the conversation.

    Returns [{"id", "labels"}]. Raises on read failure."""
    if not thread_id:
        return []
    if getter is None:
        def getter(acct, tid):
            return _gws(acct, ("threads", "get"), {"id": tid, "format": "minimal"})
    data = getter(account, thread_id)
    out = []
    for m in data.get("messages", []) or []:
        labels = m.get("labelIds") or []
        if "DRAFT" in labels:
            continue
        if any(x in labels for x in HIDDEN_LABELS):
            out.append({"id": m["id"], "labels": labels})
    return out


def _modify_message(account, message_id, add, remove):
    cmd = [_GWS_ACCT, account, "gmail", "users", "messages", "modify",
           "--params", json.dumps({"userId": "me", "id": message_id}),
           "--json", json.dumps({"addLabelIds": list(add), "removeLabelIds": list(remove)})]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"gws messages modify failed: {(r.stderr or r.stdout).strip()[:300]}")


def reveal_originals(account, thread_id, getter=None, modifier=None, dry_run=True):
    """Move SPAM originals of a reply draft's thread to the Inbox.

    Returns {"moved": [ids], "trashed": [ids]}. Trash is reported only."""
    modifier = modifier or _modify_message
    moved, trashed = [], []
    for m in hidden_originals(account, thread_id, getter=getter):
        if "TRASH" in m["labels"]:
            trashed.append(m["id"])
            continue
        if not dry_run:
            modifier(account, m["id"], ["INBOX"], ["SPAM"])
        moved.append(m["id"])
    return {"moved": moved, "trashed": trashed}


def visible_sweep(account, dry_run=True, lister=None, getter=None, modifier=None):
    """Every live draft's thread: reveal SPAM originals. Returns {thread_id: result}."""
    lister = lister or list_drafts
    report = {}
    failed = []
    for tid in sorted({d["threadId"] for d in lister(account) if d.get("threadId")}):
        try:
            res = reveal_originals(account, tid, getter=getter, modifier=modifier, dry_run=dry_run)
        except RuntimeError as exc:
            # A draft sent or deleted between the listing and this read leaves a dead
            # thread ID. One bad thread must not end the whole sweep.
            failed.append((tid, exc))
            continue
        if res["moved"] or res["trashed"]:
            report[tid] = res
    if failed:
        # Not found is harmless only when the draft really is gone: list again to tell.
        live = {d.get("threadId") for d in lister(account)}
        real = [(t, e) for t, e in failed if t in live or "google_asset_not_found" not in str(e)]
        if real:
            raise RuntimeError("; ".join(f"{t}: {e}" for t, e in real))
    return report


def _accounts(arg):
    """The Gmail accounts in owner.yaml, or the one that was named."""
    if arg != "all":
        return [arg]
    sys.path.insert(0, str(HERE.parents[4] / "Scripts"))
    import owner_settings as owner
    found = [a for a, key in (("work", "work_email"), ("personal", "personal_email")) if owner.get(key)]
    if not found:
        print("No Gmail account is set up. Nothing was checked. "
              "Add one: x_System/Scripts/harness owner work_email=<address>", file=sys.stderr)
        sys.exit(3)
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "dedupe", "visible", "sent-dupes"])
    ap.add_argument("--account", choices=["work", "personal", "all"], default="all",
                    help="default: every account in owner.yaml")
    ap.add_argument("--delete", action="store_true", help="with dedupe or sent-dupes: delete for good. Ask the owner first")
    ap.add_argument("--move-to-inbox", action="store_true", help="with visible: take the originals out of Spam. Ask the owner first")
    ap.add_argument("--dry-run", action="store_true", help="only look, which is also what happens without the options above")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    a.dry_run = a.dry_run or not (a.move_to_inbox if a.cmd == "visible" else a.delete)
    report, bad = {}, 0
    if a.cmd == "sent-dupes":
        for acct in _accounts(a.account):
            rows = sent_duplicate_drafts(acct)
            report[acct] = rows
            for m in rows:
                bad += 1
                if not a.json:
                    print(f"[{acct}] draft {m['id']} to {m['to']!r} ({m['subject']!r}) repeats "
                          f"a sent email: {m['already_sent'][0]['date']}")
                if not a.dry_run:
                    rc, out = delete_drafts(acct, [m["id"]])
                    print(f"    delete rc={rc}: {out[-300:]}")
        if a.json:
            print(json.dumps(report, indent=2))
        elif not bad:
            print("OK: no draft repeats an email already sent to the same people.")
        sys.exit(1 if (bad and a.dry_run) else 0)
    if a.cmd == "visible":
        for acct in _accounts(a.account):
            rep = visible_sweep(acct, dry_run=a.dry_run)
            report[acct] = rep
            for tid, res in rep.items():
                if res["moved"] and a.dry_run:
                    bad += 1
                if res["trashed"]:
                    bad += 1
                if not a.json:
                    what = "in Spam" if a.dry_run else "moved from Spam to the Inbox"
                    print(f"[{acct}] conversation {tid}: {len(res['moved'])} {what}, {len(res['trashed'])} in Trash (left alone)")
        if a.json:
            print(json.dumps(report, indent=2))
        elif not bad:
            print("OK: every reply draft's original is visible in its conversation.")
        sys.exit(1 if bad else 0)
    for acct in _accounts(a.account):
        groups = duplicate_groups(acct)
        report[acct] = groups
        for tid, metas in groups.items():
            bad += 1
            keep, extra = metas[0], metas[1:]
            if not a.json:
                print(f"[{acct}] thread {tid}: {len(metas)} drafts, keep {keep['id']} "
                      f"({keep['subject']!r} to {keep['to']!r})")
                for m in extra:
                    print(f"    stale {m['id']}: {m['snippet'][:120]!r}")
            if a.cmd == "dedupe" and not a.dry_run:
                rc, out = delete_drafts(acct, [m["id"] for m in extra])
                print(f"    delete rc={rc}: {out[-400:]}")
    if a.json:
        print(json.dumps(report, indent=2))
    if not bad and not a.json:
        print("OK: no thread holds more than one draft.")
    sys.exit(1 if (bad and a.cmd == "check") else 0)


if __name__ == "__main__":
    main()
