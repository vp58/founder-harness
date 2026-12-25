#!/usr/bin/env python3
"""Send-time re-run of the checks a draft card did not clear at staging.

Why (Owner, in an earlier thread: "All you're doing is
creating a draft in Gmail. You're not sending anything"): a Gmail draft and its
Approve card are not a send. The employment, relationship, prior-context,
provenance and YourProduct do-not-contact checks used to refuse the card and the Gmail
draft at staging, so a slow Slack sweep or an unreadable source meant Owner got
no draft at all. Now request_approval.py always stages the card and shows any
check that did not pass as a warning, and records the checks still owed here.
The send gate runs them again after the Approve tap and refuses the send unless
every one passes. Fail closed: an unreadable record, a crash, a timeout or an
unavailable judge all block the send. Rule drafts-never-blocked-by-send-gates.

Record: x_System/Assistant/discord-gateway/send-time-checks/<full_sha>.json
  {"checks": ["employment", ...], "account", "to", "cc", "subject", "body",
   "thread_id", "topic", "created_at"}
Every email card staged after this change gets a record, even with no checks
owed, and its pending context carries send_time_checks_recorded=true. A missing
record for such a card blocks the send (lost or deleted record, fail closed).
No record and no such marker means a card staged before this change or a send
that is not a card, which is the behaviour from before.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
RECORD_DIR = VAULT / "x_System/Assistant/discord-gateway/send-time-checks"
GATEWAY = VAULT / "x_System/Assistant/discord-gateway"
CONTEXT_DIRS = ("pending", "inflight", "failed", "completed")
KNOWN = ("employment", "relationship", "prior_context", "provenance", "dnc")
INTERNAL = ("company.example", "product.example", "yourcompany.com")
_EMAIL = re.compile(r"[\w.+&=%'-]+@[\w-]+(?:\.[\w-]+)+")
DNC_SEND_BUDGET_SEC = 180  # the daemon allows 300 s for the whole send
# A check cleared ahead of the tap (preclear below) counts for this long. After
# that it is owed again and the send gate re-runs it.
PRECLEAR_MAX_AGE_HOURS = 72
# The card-readiness sweep re-runs a cleared check once it is this old, so a
# card they have not tapped yet never drifts into owing a slow check after the tap
# (Owner asked how quickly approve buttons expire). Same check,
# same bytes; a fail moves it back to owed and the Approve button goes dark.
PRECLEAR_REFRESH_AFTER_HOURS = 60


def refresh_due(rec: dict) -> list[str]:
    """Cleared checks old enough to re-run ahead of the tap (bad date counts as due)."""
    due = []
    now = dt.datetime.now(dt.timezone.utc)
    for item in rec.get("cleared") or []:
        name = item.get("check")
        if name not in KNOWN or name in (rec.get("checks") or []) or name in due:
            continue
        try:
            age = (now - dt.datetime.fromisoformat(str(item.get("at")))).total_seconds()
        except Exception:  # noqa: BLE001
            age = float("inf")
        if age >= PRECLEAR_REFRESH_AFTER_HOURS * 3600:
            due.append(name)
    return due


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"stc_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    spec.loader.exec_module(mod)
    return mod


def record_path(full_sha: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{64}", full_sha or ""):
        raise ValueError("full sha must be 64 lowercase hex characters")
    return RECORD_DIR / f"{full_sha}.json"


def product_scope(subject: str, body: str) -> bool:
    return bool(re.search(r"\byourproduct\b", f"{subject}\n{body}", re.I))


def external(to: str, cc: str = "") -> list[str]:
    out = []
    for a in _EMAIL.findall(f"{to},{cc}"):
        if a.split("@")[-1].lower() not in INTERNAL and a.lower() not in out:
            out.append(a.lower())
    return out


def write(full_sha: str, checks: list[str], ctx: dict) -> Path:
    """Record the checks still owed for this exact draft (an empty list is recorded too)."""
    unknown = [c for c in checks if c not in KNOWN]
    if unknown:
        raise ValueError(f"unknown send-time checks {unknown}")
    checks = list(dict.fromkeys(checks))
    path = record_path(full_sha)
    RECORD_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"checks": checks, "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
               **{k: ctx.get(k, "") or "" for k in
                  ("account", "to", "cc", "subject", "body", "thread_id", "topic")}}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2))
    tmp.replace(path)
    return path


def append(full_sha: str, check: str) -> bool:
    """Add one owed check to an existing card record (the Gmail mirror uses this
    when its do-not-contact screen flags the recipient). False when no record."""
    if check not in KNOWN:
        raise ValueError(f"unknown send-time check {check!r}")
    path = record_path(full_sha)
    if not path.exists():
        return False
    rec = json.loads(path.read_text())
    if check not in rec.get("checks", []):
        rec["checks"] = list(rec.get("checks", [])) + [check]
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, indent=2))
        tmp.replace(path)
    return True


def _one(check: str, rec: dict, dnc_budget_sec: int = DNC_SEND_BUDGET_SEC) -> str:
    """Return "" when the check passes, else the refusal reason."""
    if check == "employment":
        m = _load("employment_check")
        res = m.check(rec.get("account") or "work", rec["to"], rec.get("cc", ""))
        return "" if res.get("ok") else m.failure_message(res)
    if check == "relationship":
        m = _load("relationship_check")
        res = m.check(rec["to"], rec.get("cc", ""))
        return "" if res.get("ok") else m.failure_message(res)
    if check == "prior_context":
        m = _load("prior_context_check")
        res = m.check(rec["to"], rec.get("cc", ""), rec.get("body", ""),
                      thread_id=rec.get("thread_id", ""), topic=rec.get("topic", ""),
                      subject=rec.get("subject", ""))
        return "" if res.get("status") == "pass" else m.failure_message(res)
    if check == "provenance":
        m = _load("provenance_leak_judge")
        res = m.judge(rec.get("body", ""), "email")
        if res.get("status") == "pass":
            return ""
        return "provenance judge: " + (res.get("status") or "fail") + ": " + " | ".join(
            res.get("leaks") or res.get("errors") or ["see judge"])
    if check == "dnc":
        if not product_scope(rec.get("subject", ""), rec.get("body", "")):
            return ""
        m = _load("product_contact_screen")
        addrs = list(external(rec["to"], rec.get("cc", "")))
        ctx = f"Draft subject: {rec.get('subject', '')}\n{rec.get('body', '')}"
        # Screen every recipient at the same time to avoid cumulative delays.
        # Sequential checks can exceed the card's
        # readiness cap, so a clean draft showed NOT READY). Each screen is still
        # bounded and fails closed; the verdicts are read in recipient order.
        import concurrent.futures as _cf
        with _cf.ThreadPoolExecutor(max_workers=max(1, min(len(addrs), 6))) as ex:
            verdicts = list(ex.map(lambda a: m.screen_bounded(a, ctx, budget_sec=dnc_budget_sec), addrs))
        for addr, v in zip(addrs, verdicts):
            if v.get("verdict") in ("error", "suppress"):
                return (f"YourProduct do-not-contact screen {v.get('verdict')} for {addr}: "
                        f"{v.get('category')}: {v.get('reason')}")
        return ""
    return f"unknown send-time check {check!r}"


# AI reviewers (code 31, Owner,
# their words: "31"). After Owner has seen a card, the send step does not re-run
# these unless the draft, recipients or thread changed. The two that live here
# are prior_context (repeats-old-news) and provenance (claim check); the other
# two (answered-asks, promises-later) live in email_qa_gate.py and are skipped
# there with --skip-ai-reviewers. A reviewer still OWED (never passed) always
# runs. Every other check is untouched. Rule ai-reviewers-not-rerun-after-card.
AI_REVIEWERS = ("prior_context", "provenance")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def record_ai_review(full_sha: str, snapshot: dict) -> bool:
    """Mark that every AI reviewer passed on this exact draft, with the Gmail
    snapshot taken before they ran. Only called for a card that is ready."""
    if not (isinstance(snapshot, dict) and snapshot.get("ok")):
        return False
    path = record_path(full_sha)
    if not path.exists():
        return False
    rec = json.loads(path.read_text())
    if rec.get("checks"):
        return False  # something is still owed: not cleared, nothing recorded
    rec["ai_reviewed"] = {
        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "full_sha": full_sha,
        **{k: rec.get(k, "") or "" for k in ("account", "to", "cc", "subject", "thread_id")},
        "body": _norm(rec.get("body", "")),
        "snapshot": snapshot,
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=2))
    tmp.replace(path)
    return True


def ai_review_current(full_sha: str, account: str, to: str, cc: str, subject: str,
                      body: str, thread_id: str, _capture=None) -> tuple[bool, str]:
    """(skip, reason). True only when the reviewers cleared these exact bytes,
    recipients and thread, and a fresh Gmail read shows nothing new in the thread
    or with any recipient since. Any doubt returns False (reviewers re-run)."""
    try:
        path = record_path(full_sha)
        if not path.exists():
            return False, "no card record"
        rec = json.loads(path.read_text())
        ar = rec.get("ai_reviewed")
        if not isinstance(ar, dict) or ar.get("full_sha") != full_sha:
            return False, "reviewers were not recorded as cleared for this draft"
        if rec.get("checks"):
            return False, "a check is still owed"
        acct = account if account in ("work", "personal") else ""
        now_vals = {"account": acct or ar.get("account", ""), "to": to or "", "cc": cc or "",
                    "subject": subject or "", "thread_id": thread_id or "", "body": _norm(body)}
        for k, v in now_vals.items():
            if (ar.get(k) or "") != v:
                return False, f"{k} changed since the reviewers ran"
        cap = _capture
        if cap is None:
            cap = _load("reviewer_fingerprint").capture_bounded
        snap_before = ar.get("snapshot") or {}
        snap_now = cap(snap_before.get("account") or now_vals["account"], thread_id or "", to or "", cc or "")
        same, why = _load("reviewer_fingerprint").compare(snap_before, snap_now)
        return (True, "unchanged") if same else (False, why)
    except Exception as exc:  # noqa: BLE001  fail closed: reviewers re-run
        return False, f"could not tell ({exc})"


def _card_expects_record(full_sha: str) -> bool:
    """True when this sha's card context says a record was written at staging."""
    for d in CONTEXT_DIRS:
        for cand in (GATEWAY / d).glob(f"{full_sha[:12]}*.json"):
            try:
                if json.loads(cand.read_text()).get("send_time_checks_recorded"):
                    return True
            except Exception:  # noqa: BLE001
                continue
    return False


def run(full_sha: str, skip_ai: bool = False) -> tuple[bool, list[str]]:
    """Run every owed check for this draft. (ok, failures). Fails closed.

    skip_ai (code 31): the caller proved with ai_review_current that nothing
    changed since the AI reviewers cleared this card, so a cleared reviewer is
    not re-run for age. A check still owed always runs, AI or not."""
    try:
        path = record_path(full_sha)
    except ValueError:
        return True, []  # not a card send; nothing recorded for it
    if not path.exists():
        if _card_expects_record(full_sha):
            return False, ["send-time check record is missing for a card that was staged with one; "
                           "restage the card"]
        return True, []
    try:
        rec = json.loads(path.read_text())
        checks = list(rec["checks"])
    except Exception as exc:  # noqa: BLE001
        return False, [f"send-time check record unreadable ({exc})"]
    # A precleared check that is too old is owed again (fail closed on a bad date).
    for item in rec.get("cleared") or []:
        try:
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(str(item.get("at")))
            fresh = age.total_seconds() < PRECLEAR_MAX_AGE_HOURS * 3600
        except Exception:  # noqa: BLE001
            fresh = False
        if skip_ai and item.get("check") in AI_REVIEWERS:
            continue
        if not fresh and item.get("check") in KNOWN and item.get("check") not in checks:
            checks.append(item["check"])
    failures = []
    for check in checks:
        try:
            why = _one(check, rec)
        except Exception as exc:  # noqa: BLE001
            why = f"{check} check could not run ({exc})"
        if why:
            failures.append(f"{check}: {why}")
    return (not failures), failures


def preclear(full_sha: str, dnc_budget_sec: int = 1500) -> dict:
    """Run the checks this draft still owes NOW, ahead of the Approve tap, with
    the time they need. The prior-context sweep and the YourProduct do-not-contact screen can take
    many minutes, and the send daemon stops a send after 300 seconds, so a draft
    that owes them is refused after the tap however clean it is.

    The same check runs on the same recorded bytes. One that passes moves from
    `checks` to `cleared` with the time, exactly as if it had passed at staging,
    and counts for PRECLEAR_MAX_AGE_HOURS. One that fails, cannot read a source
    or crashes stays owed, so the send gate still refuses that draft. Nothing is
    sent and no gate is skipped.
    """
    path = record_path(full_sha)
    rec = json.loads(path.read_text())
    owed = list(rec.get("checks") or [])
    refreshing = [c for c in refresh_due(rec) if c not in owed]
    owed += refreshing
    still, failures, newly = [], [], []
    for check in owed:
        try:
            why = _one(check, rec, dnc_budget_sec=dnc_budget_sec)
        except Exception as exc:  # noqa: BLE001
            why = f"{check} check could not run ({exc})"
        if why:
            still.append(check)
            failures.append(f"{check}: {why}")
        else:
            newly.append({"check": check, "at": dt.datetime.now(dt.timezone.utc).isoformat(), "by": "preclear"})
    # A refreshed check that no longer passes is owed again (fail closed).
    regressed = [c for c in still if c in refreshing]
    if newly or regressed:
        # Re-read: the Gmail mirror may have appended a check while this ran.
        latest = json.loads(path.read_text())
        done = {n["check"] for n in newly}
        latest["checks"] = [c for c in latest.get("checks") or [] if c not in done]
        latest["checks"] += [c for c in regressed if c not in latest["checks"]]
        latest["cleared"] = [c for c in latest.get("cleared") or [] if c.get("check") not in done] + newly
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(latest, indent=2))
        tmp.replace(path)
    return {"full_sha": full_sha, "to": rec.get("to", ""), "owed_before": owed, "cleared": [n["check"] for n in newly],
            "still_owed": still, "failures": failures}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("full_sha")
    ap.add_argument("--preclear", action="store_true",
                    help="Run the owed checks now, ahead of the tap, and record the ones that pass.")
    a = ap.parse_args()
    if a.preclear:
        res = preclear(a.full_sha)
        print(json.dumps(res, indent=2))
        sys.exit(0 if not res["still_owed"] else 1)
    ok, fails = run(a.full_sha)
    print(json.dumps({"ok": ok, "failures": fails}, indent=2))
    sys.exit(0 if ok else 1)
