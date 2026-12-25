#!/usr/bin/env python3
"""Save a staged email Approve card as a real Gmail draft, in its thread.

Why (policy: all drafts are mirrored directly to Gmail):
every email draft staged as a Discord Approve card must also sit in Gmail as
an unsent draft at the same time, so Owner can open, edit or send it from
Gmail. It goes in its existing thread when one exists, one draft per thread,
and it does not wait on the card checker.

How: reads the staged card context (discord-gateway/pending/<sha>.json),
writes the exact same body, recipients and subject through
create_html_draft.py (which keeps one draft per thread), and records the
draft id back on the card as gmail_mirror_draft_id. The approval daemon
deletes that Gmail draft after the card sends, so no stale copy is left
that could go out twice.

Gates (creating a Gmail draft does not send
anything): create_html_draft's checks run as warnings only, so the
Gmail copy is always written; the send gate re-runs them fail closed after the
Approve tap (rule drafts-never-blocked-by-send-gates). Two documented exceptions are passed
because the Gmail copy must match the card byte for byte: no HubSpot Bcc when
the card carries none, and no second voice-judge pass on text the card
already holds (the card's own send gate still judges it at send time).

Transient failures (screen timeout, judge backend down) retry every
--interval seconds up to --retry-minutes. A real refusal stops at once.
With --channel-id the result (link or exact error) posts to that thread.

Usage:
  mirror_card_draft.py --heal-live [--dry-run]   (every live card keeps its Gmail copy;
      runs every 15 minutes from card_buttons.py sweep --recheck)
  mirror_card_draft.py --sha-prefix 532cae4ebbba [--sha-prefix ...]
      [--channel-id <discord thread>] [--retry-minutes 240] [--interval 300]
      [--dnc-override-reason "<Owner's words naming this person>"]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
PENDING = VAULT / "x_System/Assistant/discord-gateway/pending"
CREATE = HERE / "create_html_draft.py"
SEND_MSG = VAULT / "x_System/Scripts/notify.py"
SCRATCH = VAULT / "x_System/Assistant/logs/gmail-mirror"
HUBSPOT_BCC = "person@example.com"
ADDR = {"work": "you@company.example", "personal": "you@personal.example"}
TRANSIENT = re.compile(r"screen timeout|screen crash|unavailable|timed out|timeout|"
                       r"backend|interrupted|rate limit|429|50[0-4]|connection", re.I)


WARNINGS: dict[str, list[str]] = {}


def load(sha: str) -> dict:
    return json.loads((PENDING / f"{sha}.json").read_text())


def record(sha: str, draft_id: str, msg_id: str, thread_id: str) -> None:
    # Sidecar first: if Approve already moved pending/ to
    # inflight/, the daemon still finds the copy to delete after the send.
    side = PENDING.parent / "mirrors"
    side.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(side), prefix=f".{sha}.", suffix=".tmp")
    with os.fdopen(fd, "w") as fh:
        json.dump({"draft_id": draft_id, "message_id": msg_id, "thread_id": thread_id}, fh)
    os.replace(tmp, side / f"{sha}.json")
    path = PENDING / f"{sha}.json"
    if not path.exists():
        return
    data = json.loads(path.read_text())
    data["gmail_mirror_draft_id"] = draft_id
    data["gmail_mirror_message_id"] = msg_id
    data["gmail_mirror_thread_id"] = thread_id
    fd, tmp = tempfile.mkstemp(dir=str(PENDING), prefix=f".{sha}.", suffix=".tmp")
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh, indent=2)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def link(account: str, msg_id: str, thread_id: str = "") -> str:
    """Stable Gmail link. A draft's message id changes on every in-place update, so
    a draft link goes stale after the next edit.
    In a thread, link the thread: it always
    shows the current draft. New-thread drafts keep the compose link."""
    addr = ADDR.get(account, ADDR["work"]).replace("@", "%40")
    if thread_id:
        return f"https://mail.google.com/mail/?authuser={addr}#all/{thread_id}"
    return f"https://mail.google.com/mail/?authuser={addr}#drafts?compose={msg_id}"


def build_cmd(email: dict, body_file: Path, dnc_reason: str, only_if: str = "") -> list[str]:
    account = email.get("account") or "work"
    cmd = [sys.executable, str(CREATE), "--account", account,
           "--from", ADDR.get(account, ADDR["work"]),
           "--to", email["to"], "--subject", email["subject"], "--body-file", str(body_file),
           "--exact-text",
           "--skip-voice-judge-reason",
           "Gmail copy of an email Approve card staged in the same run (policy: "
           "all drafts are mirrored to Gmail); text is identical to the card"]
    if email.get("cc"):
        cmd += ["--cc", email["cc"]]
    if email.get("bcc"):
        cmd += ["--bcc", email["bcc"]]
    if HUBSPOT_BCC not in (email.get("bcc") or ""):
        cmd += ["--no-hubspot-bcc-reason",
                "Gmail copy of a staged Approve card that carries no HubSpot Bcc; kept identical to the card"]
    if email.get("thread_id"):
        cmd += ["--thread-id", email["thread_id"]]
        if email.get("message_id"):
            cmd += ["--in-reply-to-message-id", email["message_id"]]
        if email.get("source_account"):
            cmd += ["--source-account", email["source_account"]]
    else:
        cmd += ["--new-thread-confirmed", "--new-thread-reason",
                email.get("new_thread_reason") or "new outreach staged as a new-thread Approve card"]
    if str(email.get("allow_duplicate_send", "")).lower() == "true":
        cmd += ["--allow-duplicate-history"]
    if only_if:
        cmd += ["--only-if-message-id", only_if]
    if dnc_reason:
        cmd += ["--dnc-override-reason", dnc_reason]
    # Carry the card's attachments so the Gmail copy matches the card (otherwise
    # a draft with attachments is refused by the attachment gate because the
    # mirror dropped the file).
    for att in email.get("attachments") or []:
        p = Path(att)
        cmd += ["--attachment", str(p if p.is_absolute() else VAULT / p)]
    return cmd


def attempt(sha: str, dnc_reason: str, only_if: str = "") -> tuple[str, str]:
    """Returns (state, detail). state: done | transient | refused | gone.
    only_if: rewrite only while the Gmail draft is still at this message id."""
    try:
        pending = load(sha)
    except FileNotFoundError:
        return "gone", "the card is no longer pending (sent, voided or rejected)"
    if pending.get("operation") != "gmail_send":
        return "refused", f"not an email card (operation {pending.get('operation')})"
    email = pending.get("email") or {}
    state, detail, data = mirror_email(email, sha, dnc_reason, only_if=only_if)
    if state == "done":
        msg = data.get("message") or {}
        record(sha, data.get("id", ""), msg.get("id", ""), msg.get("threadId", ""))
        WARNINGS[sha] = [w.get("message", "") for w in data.get("gate_warnings") or []]
        # A do-not-contact flag (10 suppress, 11 not cleared) is owed at send, so
        # the tap re-runs the screen and refuses unless it clears (fail closed).
        if any(w.get("code") in (10, 11) for w in data.get("gate_warnings") or []):
            try:
                sys.path.insert(0, str(VAULT / "x_System/Skills/comms/outbound-consistency/scripts"))
                import send_time_checks as _stc
                _stc.append(pending.get("full_sha", ""), "dnc")
            except Exception as exc:  # noqa: BLE001
                WARNINGS[sha].append(f"could not record the do-not-contact re-check for send ({exc})")
            # The card is already live, so switch its Approve button off now
            # (rule ready-before-shown: otherwise a live card can be
            # tapped and refused when this flag lands after the card posts).
            # No greyed-out cards. A do-not-contact flag that
            # lands after the card posted takes the card down (buttons and text
            # removed) with one plain line saying why. A split verdict fails closed:
            # no tie-break re-run can clear a flag; treat late flags as
            # real blocks.
            try:
                sys.path.insert(0, str(VAULT / "x_System/Skills/utilities/api/discord-api/scripts"))
                import card_buttons as _cb
                _p = _cb.PENDING_DIR / f"{sha}.json"
                if _p.exists():
                    _rec = json.loads(_p.read_text())
                    _ready, _why = _cb.readiness(_rec)
                    if not _ready:
                        import card_lifecycle as _cl
                        _fails = [w.get("message", "") for w in data.get("gate_warnings") or []
                                  if w.get("code") in (10, 11) and w.get("message")] or [_why]
                        try:
                            sys.path.insert(0, str(VAULT / "x_System/Assistant/discord-gateway/scripts"))
                            import plain_reason as _pr
                            _plain = _pr.short_reason(str(_fails[0]))
                        except Exception:  # noqa: BLE001
                            _plain = "the do-not-contact screen flagged the recipient"
                        _cl.void(sha, f"held: {_plain}", display="delete")
                        _to = str(email.get("to") or "this person")
                        post(str(pending.get("discord_prompt_channel_id") or ""),
                                    f"I took down the draft to {_to}: {_plain}. Nothing was sent. "
                                    "The draft is still in Gmail.")
                        post("100000000007366903",
                                    f"mirror late do-not-contact flag voided card {sha} ({_to}): {'; '.join(_fails)[:900]}")
            except Exception as exc:  # noqa: BLE001
                WARNINGS[sha].append(f"could not settle the do-not-contact flag on the card ({exc})")
    return state, detail


def dnc_budget(email: dict, timeout: int) -> int:
    """Seconds each recipient's do-not-contact screen gets while the copy is written.
    The writer's own 90-second default can pull valid cards whenever the machine is busy,
    even after the
    card's full screen has passed. Same screen, same fail-closed result, more time.
    Recipients are screened one after another, so they share the writer's time limit."""
    people = len([a for a in f"{email.get('to') or ''},{email.get('cc') or ''}".split(",") if a.strip()])
    return max(90, min(420, (timeout - 120) // max(1, people)))


def mirror_email(email: dict, key: str, dnc_reason: str = "", timeout: int = 600,
                 only_if: str = "") -> tuple[str, str, dict]:
    """Write one email dict (account,to,cc,bcc,subject,body,thread_id,message_id)
    as a Gmail draft through create_html_draft.py. No pending card needed: the
    staging-failure path in request_approval.py calls this too, so a draft that
    could not become a card still lands in Gmail.
    Returns (state, detail, create_html_draft json)."""
    SCRATCH.mkdir(parents=True, exist_ok=True)
    body_file = SCRATCH / f"body-{key}.txt"
    body_file.write_text(email.get("body", ""))
    try:
        r = subprocess.run(build_cmd(email, body_file, dnc_reason, only_if), capture_output=True,
                           text=True, timeout=timeout,
                           env={"DNC_DRAFT_BUDGET_SEC": str(dnc_budget(email, timeout)), **os.environ})
    except subprocess.TimeoutExpired:
        return "transient", f"create_html_draft.py timed out after {timeout}s", {}
    out = (r.stdout or "") + "\n" + (r.stderr or "")
    if r.returncode == 0:
        m = re.search(r"\{.*\}", r.stdout or "", re.S)
        data = json.loads(m.group(0)) if m else {}
        msg = data.get("message") or {}
        # Checks that warned while the draft was written (they never block a
        # draft; the send re-checks). Carried so the thread post can show them.
        wm = re.search(r"^GATE_WARNINGS_JSON: (.*)$", r.stderr or "", re.M)
        try:
            data["gate_warnings"] = json.loads(wm.group(1)) if wm else []
        except Exception:  # noqa: BLE001
            data["gate_warnings"] = []
        if not email.get("thread_id"):
            data["superseded_drafts"] = supersede_new_thread_copies(email, data)
        return "done", link(email.get("account") or "work", msg.get("id", ""),
                            msg.get("threadId", "") or email.get("thread_id", "")), data
    err = error_line(out)
    return ("transient" if TRANSIENT.search(err) else "refused"), err, {}


def error_line(out: str) -> str:
    """The one line that says what broke: our own ERROR line, else the last
    exception line of a traceback, never a slice through the middle of one."""
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    hit = next((ln for ln in lines if ln.startswith("ERROR")), "")
    if not hit:
        hit = next((ln for ln in reversed(lines) if re.match(r"[A-Za-z_][\w.]*(Error|Exception|Expired)\b", ln)), "")
    return hit or (lines[-1] if lines else "no error text")


def plain_failure(sha: str, detail: str) -> str:
    """What the owner reads when a Gmail copy fails (never show
    a raw Python traceback). Who it is for and why in plain words; raw text goes to #errors."""
    try:
        email = load(sha).get("email") or {}
    except Exception:  # noqa: BLE001
        email = {}
    what = f"the email to {email.get('to') or 'this person'}"
    if email.get("subject"):
        what += f" (\"{email['subject']}\")"
    if re.search(r"attachments? total|too large|HTTP 413", detail, re.I):
        why = "its attachments are too big for Gmail"
    elif re.search(r"credential|token_|unverified", detail, re.I):
        why = "the Mac could not read the Gmail sign-in in time"
    elif TRANSIENT.search(detail):
        why = "Gmail did not answer in time"
    else:
        why = "of a fault on our side, which I logged in #errors"
    return f"I could not save {what} as a Gmail draft because {why}. Nothing was sent."


NEW_THREAD_LEDGER = SCRATCH / "new-thread-ledger.jsonl"


def _norm(s: str) -> str:
    return " ".join((s or "").lower().replace(" ", "").split(","))


def supersede_new_thread_copies(email: dict, data: dict, getter=None, deleter=None,
                                ledger: Path | None = None) -> list[str]:
    """One live Gmail copy per new-thread email (policy: remove superseded
    drafts whenever a draft is rewritten).

    A reply draft is kept to one per thread by create_html_draft.py. A NEW-thread
    draft opens a fresh Gmail thread on every write, so each restage or failed
    staging attempt would otherwise leave another duplicate copy.
    Every draft this script writes is logged
    in a ledger; after a new write, older ledger drafts for the same account,
    To and Subject are deleted, but only when Gmail still shows them as an unsent
    DRAFT (never SENT or TRASH) alone in their thread. Drafts not in the ledger
    (Owner's own) are never touched. Failures are returned, never raised."""
    ledger = ledger or NEW_THREAD_LEDGER
    account = email.get("account") or "work"
    msg = data.get("message") or {}
    new_id = data.get("id", "")
    key = (account, _norm(email.get("to", "")), (email.get("subject") or "").strip().lower())
    notes: list[str] = []
    entries = []
    try:
        if ledger.exists():
            entries = [json.loads(ln) for ln in ledger.read_text().splitlines() if ln.strip()]
    except Exception as exc:  # noqa: BLE001
        notes.append(f"ledger unreadable: {exc}")
    stale = [e for e in entries if (e.get("account"), e.get("to"), e.get("subject")) == key
             and e.get("draft_id") and e.get("draft_id") != new_id and not e.get("removed")]
    if stale:
        if getter is None or deleter is None:
            sys.path.insert(0, str(HERE))
            import thread_drafts as _td
            getter = getter or _td.draft_meta
            deleter = deleter or (lambda acct, ids: _td.delete_drafts(acct, ids))
        for e in stale:
            try:
                meta = getter(account, e["draft_id"])
            except Exception as exc:  # noqa: BLE001  (404 means already gone)
                e["removed"] = "gone" if "404" in str(exc) or "not found" in str(exc).lower() else ""
                if not e["removed"]:
                    notes.append(f"{e['draft_id']}: could not read ({str(exc)[:120]})")
                continue
            labels = meta.get("labels") or []
            if "DRAFT" not in labels or "SENT" in labels or "TRASH" in labels:
                e["removed"] = "not a live draft"
                continue
            if meta.get("threadId") and meta.get("threadId") != e.get("thread_id"):
                notes.append(f"{e['draft_id']}: moved thread, left in place")
                continue
            rc, out = deleter(account, [e["draft_id"]])
            if rc == 0:
                e["removed"] = f"superseded by {new_id}"
                notes.append(f"{e['draft_id']}: deleted (superseded)")
            else:
                notes.append(f"{e['draft_id']}: delete failed ({out[-160:]})")
    if new_id:
        entries.append({"account": key[0], "to": key[1], "subject": key[2], "draft_id": new_id,
                        "thread_id": msg.get("threadId", ""), "ts": time.time()})
    try:
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.write_text("".join(json.dumps(e) + "\n" for e in entries[-2000:]))
    except Exception as exc:  # noqa: BLE001
        notes.append(f"ledger write failed: {exc}")
    return notes


ERRORS_CHANNEL = "100000000007366903"


def post(channel: str, text: str) -> None:
    if channel:
        # Never moves a card (card_to_bottom) and never counts as a second card.
        subprocess.run([sys.executable, str(SEND_MSG), "--channel-id", channel, "--message", text],
                       capture_output=True, text=True, timeout=120,
                       env={**os.environ, "CARD_TO_BOTTOM_DISABLE": "1"})


def attach_link_to_card(sha: str, channel: str, line: str) -> bool:
    """Put the Gmail link ON the card instead of a separate post
    (no double posts). Edits the card's last draft chunk; False if it cannot."""
    try:
        rec = load(sha)
        mid = str(rec.get("discord_draft_message_id") or "")
        ch = str(rec.get("discord_prompt_channel_id") or channel)
        if not mid or not ch:
            return False
        sys.path.insert(0, str(SEND_MSG.parent))
        import send_message as _sm  # noqa: E402
        import urllib.request as _u
        tok = _sm.load_token()
        hdr = {"Authorization": f"Bot {tok}", "Content-Type": "application/json",
               "User-Agent": "HarnessGmailMirror/1.0"}
        with _u.urlopen(_u.Request(f"https://discord.com/api/v10/channels/{ch}/messages/{mid}",
                                   headers=hdr), timeout=15) as r:
            content = json.loads(r.read()).get("content", "")
        if "Gmail draft:" in content:
            return True
        new = content.rstrip() + "\n\n" + line
        if len(new) > 1990:
            return False
        req = _u.Request(f"https://discord.com/api/v10/channels/{ch}/messages/{mid}", method="PATCH",
                         data=json.dumps({"content": new, "flags": 4}).encode(), headers=hdr)  # no Gmail preview box
        with _u.urlopen(req, timeout=15):
            return True
    except Exception as exc:  # noqa: BLE001
        print(f"attach_link_to_card failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return False



HEAL_MAX = 1  # re-create a vanished copy once; a second disappearance is flagged, not fought


def _missing_err(exc: Exception) -> bool:
    t = str(exc).lower()
    return "404" in t or "not found" in t or "not_found" in t


def _set_fields(sha: str, fields: dict) -> None:
    path = PENDING / f"{sha}.json"
    if not path.exists():
        return
    data = json.loads(path.read_text())
    data.update(fields)
    fd, tmp = tempfile.mkstemp(dir=str(PENDING), prefix=f".{sha}.", suffix=".tmp")
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, path)


def _already_sent(rec: dict, gws) -> tuple[bool | None, str]:
    """True when the card's email already went out (from Gmail by hand, or the
    mirror draft was sent). None when it could not be read (fail closed: no
    re-create). Never trusts a search hit alone: reads the SENT label."""
    email = rec.get("email") or {}
    account = email.get("account") or "work"
    try:
        tid = rec.get("gmail_mirror_thread_id") or email.get("thread_id")
        if tid:
            try:
                th = gws(account, ("threads", "get"), {"id": tid, "format": "minimal"})
                created = rec.get("created_at", "")
                for m in th.get("messages") or []:
                    if "SENT" in (m.get("labelIds") or []) and "DRAFT" not in (m.get("labelIds") or []):
                        if not email.get("thread_id"):
                            return True, f"mirror thread {tid} holds a sent message"
                        # Reply thread: only a send after the card was staged counts.
                        from datetime import datetime
                        ts = datetime.fromisoformat(created).timestamp() if created else 0
                        if int(m.get("internalDate") or 0) / 1000 > ts:
                            return True, f"thread {tid} has a send after the card was staged"
            except Exception as exc:  # noqa: BLE001
                if not _missing_err(exc):
                    return None, f"could not read thread ({str(exc)[:120]})"
        to = (email.get("to") or "").split(",")[0].strip()
        subj = (email.get("subject") or "").replace('"', "")
        from datetime import datetime
        created = rec.get("created_at", "")
        after = int(datetime.fromisoformat(created).timestamp()) if created else 0
        q = f'in:sent to:{to} subject:"{subj}"' + (f" after:{after}" if after else "")
        r = gws(account, ("messages", "list"), {"q": q, "maxResults": 5})
        for m in r.get("messages") or []:
            g = gws(account, ("messages", "get"), {"id": m["id"], "format": "minimal"})
            labels = g.get("labelIds") or []
            if "SENT" in labels and "DRAFT" not in labels:
                return True, f"sent message {m['id']} found"
        return False, ""
    except Exception as exc:  # noqa: BLE001
        return None, f"could not check Sent ({str(exc)[:120]})"


def heal_live(dry: bool = False, gws=None, getter=None, attempter=None, poster=None) -> list[dict]:
    """Every live email card keeps its Gmail copy (policy: all staged drafts
    are mirrored to Gmail by default).

    For each pending gmail_send card: when its Gmail draft is missing (never
    written, or gone since), re-create it with the same body, recipients and
    thread, unless the email already went out (SENT label) or Sent could not be
    read. A copy re-created once that vanishes again is flagged to #errors, not
    re-created, because Owner may have deleted it on purpose."""
    if gws is None or getter is None:
        sys.path.insert(0, str(HERE))
        import thread_drafts as _td
        gws = gws or (lambda a, route, params: _td._gws(a, route, params))
        getter = getter or _td.draft_meta
    attempter = attempter or (lambda sha: attempt(sha, ""))
    poster = poster or post
    rows: list[dict] = []
    for path in sorted(PENDING.glob("*.json")):
        if path.name.count(".") != 1:
            continue
        try:
            rec = json.loads(path.read_text())
        except Exception:  # noqa: BLE001
            continue
        if rec.get("operation") != "gmail_send":
            continue
        sha = path.stem
        email = rec.get("email") or {}
        account = email.get("account") or "work"
        did = rec.get("gmail_mirror_draft_id") or ""
        if did:
            try:
                meta = getter(account, did)
                if "DRAFT" in (meta.get("labels") or []) and "TRASH" not in (meta.get("labels") or []):
                    rows.append({"sha": sha, "state": "ok"})
                    continue
            except Exception as exc:  # noqa: BLE001
                if not _missing_err(exc):
                    rows.append({"sha": sha, "state": "unknown", "detail": str(exc)[:160]})
                    continue
        sent, why = _already_sent(rec, gws)
        if sent is None:
            rows.append({"sha": sha, "state": "unknown", "detail": why})
            continue
        if sent:
            rows.append({"sha": sha, "state": "sent_elsewhere", "detail": why})
            if not rec.get("gmail_mirror_sent_flagged") and not dry:
                poster(ERRORS_CHANNEL, f"Card {sha[:6]} in <#{rec.get('discord_prompt_channel_id')}> "
                       f"is still live but its email already went out ({why}). Void it so it cannot send twice.")
                _set_fields(sha, {"gmail_mirror_sent_flagged": time.time()})
            continue
        heals = int(rec.get("gmail_mirror_heals") or 0)
        if heals >= HEAL_MAX:
            rows.append({"sha": sha, "state": "flagged", "detail": "copy vanished again after a re-create"})
            if not rec.get("gmail_mirror_heal_flagged") and not dry:
                poster(ERRORS_CHANNEL, f"Gmail copy of card {sha[:6]} (to {email.get('to')}) vanished again "
                       f"after being re-created once. Left missing: Owner may have deleted it on purpose.")
                _set_fields(sha, {"gmail_mirror_heal_flagged": time.time()})
            continue
        if dry:
            rows.append({"sha": sha, "state": "would_heal"})
            continue
        state, detail = attempter(sha)
        if state == "done":
            _set_fields(sha, {"gmail_mirror_heals": heals + 1, "gmail_mirror_healed_at": time.time()})
        rows.append({"sha": sha, "state": f"healed:{state}", "detail": detail})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sha-prefix", action="append", default=[])
    ap.add_argument("--heal-live", action="store_true",
                    help="Re-create the Gmail copy of every live email card whose draft is missing.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--channel-id", default="")
    ap.add_argument("--retry-minutes", type=int, default=240)
    ap.add_argument("--interval", type=int, default=300)
    ap.add_argument("--dnc-override-reason", default="")
    ap.add_argument("--quiet-first", action="store_true",
                    help="Do not post a result that lands on the first attempt (the caller reports it).")
    args = ap.parse_args()
    if args.heal_live:
        print(json.dumps(heal_live(args.dry_run), indent=1))
        return 0
    if not args.sha_prefix:
        ap.error("--sha-prefix or --heal-live is required")

    deadline = time.time() + args.retry_minutes * 60
    todo = list(dict.fromkeys(args.sha_prefix))
    results: dict[str, tuple[str, str]] = {}
    first = True
    while todo:
        nxt = []
        for sha in todo:
            state, detail = attempt(sha, args.dnc_override_reason)
            results[sha] = (state, detail)
            print(json.dumps({"sha": sha, "state": state, "detail": detail}), flush=True)
            if state == "transient":
                nxt.append(sha)
            elif state == "done" and not (first and args.quiet_first):
                to = (load(sha).get("email") or {}).get("to", "") if (PENDING / f"{sha}.json").exists() else ""
                warn = WARNINGS.get(sha) or []
                note = ("\nWarnings from the draft checks (the send re-checks before it goes):\n" + "\n".join(
                    f"- {w[:300]}" for w in warn[:4])) if warn else ""
                if not attach_link_to_card(sha, args.channel_id, f"Gmail draft: [{to}]({detail})"):
                    post(args.channel_id, f"Saved in Gmail as a draft too: [{to}]({detail}){note}")
            elif state == "refused":
                post(ERRORS_CHANNEL, f"Gmail mirror refused for card {sha[:6]} in <#{args.channel_id}>: {detail[:300]}")
                post(args.channel_id, plain_failure(sha, detail))
        first = False
        todo = nxt
        if todo and time.time() + args.interval > deadline:
            for sha in todo:
                post(ERRORS_CHANNEL, f"Gmail mirror gave up on card {sha[:6]} in <#{args.channel_id}> after "
                                     f"{args.retry_minutes} minutes: {results[sha][1][:300]}")
                post(args.channel_id, plain_failure(sha, results[sha][1]))
            return 1
        if todo:
            time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
