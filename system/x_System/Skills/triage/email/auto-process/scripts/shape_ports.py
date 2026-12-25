"""Morning triage jobs handled by the shape runner.

The morning pulse uses the shape runner in place of the keyword
cascade. Run run-shape-triage.py to cover the three responsibilities of the
cascade, so they move here first:

  1. Phishing quarantine. deception_signals.assess on structural trust facts. It
     can only KEEP an email with a DO NOT CLICK brief line and block every side
     effect (filing, drafting). It never archives or trashes.
  2. File-and-clear. The judge decides a no-action document should be filed
     (judge fields, never a word list). The runner files it to Drive with
     file_and_clear.py and archives only when every upload verified. A notice with
     nothing to download goes to Notifications. A failed upload keeps the email.
  3. The "verify this was you" brief line. The judge flags a completed account or
     money change that is an account-takeover tripwire. The brief line is a
     highlighted verify callout, never a silent archive.

Plus a run lock so two triage runs can never touch the same inboxes at once.

Every helper here NEVER raises into the runner.
"""
from __future__ import annotations

import fcntl
import os
import time
from contextlib import contextmanager
from pathlib import Path

LOCK_PATH = Path(os.environ.get(
    "TRIAGE_LOCK_PATH",
    str(Path.home() / ".cache" / "harness" / "inbox-triage.lock"),
))
LOCK_WAIT_SEC = int(os.environ.get("TRIAGE_LOCK_WAIT_SEC", "1200"))

PHISHING_SECTION = "Suspected Phishing"
FILED_SECTION = "Auto-Filed Documents"
VERIFY_SECTION = "Payments & Billing"


class LockBusy(RuntimeError):
    pass


@contextmanager
def run_lock(path: Path | None = None, wait_sec: int | None = None):
    """Exclusive inbox-triage lock shared by every triage runner.

    Waits up to wait_sec for a running triage to finish, then raises LockBusy so
    the caller skips cleanly. The lock is an OS file lock, so it is released even
    if the process dies."""
    p = Path(path or LOCK_PATH)
    wait = LOCK_WAIT_SEC if wait_sec is None else wait_sec
    p.parent.mkdir(parents=True, exist_ok=True)
    fh = open(p, "a+")
    deadline = time.monotonic() + max(0, wait)
    try:
        while True:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise LockBusy(f"another inbox triage run holds {p}")
                time.sleep(5)
        fh.seek(0)
        fh.truncate()
        fh.write(f"{os.getpid()} {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        fh.flush()
        yield
    finally:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except Exception:
            pass
        fh.close()


def phishing_verdict(rap, ds, thread: dict, *, is_first_touch: bool | None,
                     owner_participated: bool):
    """Run the trust-axis detector on one thread, using the same structural facts
    the cascade's build_record computes. Returns the DeceptionVerdict, or None on
    any error (None never quarantines)."""
    try:
        msgs = thread.get("messages", [])
        if not msgs:
            return None
        last = rap.header_map(msgs[-1])
        from_email = rap.email_from_header(last.get("from", ""))
        reg = rap.registrable_domain(rap.domain_of(from_email))
        subject = last.get("subject", "")
        body = rap.extract_body_for_veto({"messages": [msgs[-1]]}) or ""
        raw_html, raw_plain = rap.extract_raw_parts(thread)
        to_header = (last.get("to") or "").strip()
        reply_to = rap.email_from_header(last.get("reply-to", ""))
        return_path = rap.email_from_header(last.get("return-path", ""))
        addressed = " ".join([to_header, last.get("cc", "")]).lower()
        list_headers = " ".join(
            [last.get("list-unsubscribe", ""), last.get("list-id", "")]).strip().lower()
        return ds.assess(
            body=body,
            subject=subject,
            sender_reg_domain=reg,
            links=tuple(ds.extract_links(raw_html, raw_plain))[:60],
            to_header=to_header,
            recipient_addresses=tuple(rap.ACCOUNT_EMAILS),
            bcc_delivered=not any(a in addressed for a in rap.ACCOUNT_EMAILS),
            reply_to_domain=rap.registrable_domain(rap.domain_of(reply_to)) if reply_to else "",
            return_path_domain=rap.registrable_domain(rap.domain_of(return_path)) if return_path else "",
            list_headers=list_headers,
            is_first_touch=bool(is_first_touch),
            owner_participated=bool(owner_participated),
            layout_gap_lines=ds.max_blank_run(raw_plain),
            quoted_thread_present=ds.has_quoted_thread(f"{raw_plain}\n{raw_html}"),
        )
    except Exception:
        return None


def phishing_brief_line(subject: str, link: str, sender: str, evidence: str, source: str) -> str:
    """Same wording as the cascade. Never repeats the snippet: the snippet is the lure."""
    return (
        f"- ⚠️ DO NOT CLICK: [{subject}]({link}) from {sender or 'unknown sender'} "
        f"looks like a credential/document lure. Why: {evidence}. Left in the inbox, "
        f"nothing was filed, downloaded or followed. Verify with the sender through a "
        f"channel you already trust before opening anything ({source})"
    )


def verify_brief_line(subject: str, link: str, sender: str, what: str, kept: bool,
                      source: str) -> str:
    where = "Left in the inbox" if kept else "Archived, not deleted"
    return (
        f"- ⚠️ **VERIFY this was you:** [{subject}]({link}) from {sender or 'unknown sender'}. "
        f"{what or 'An account or money change was reported'}. If you did not do this, act now. "
        f"{where} ({source})"
    )


def filed_brief_line(folder_path: str, files: list[dict], sender: str, subject: str) -> str:
    links = "; ".join(f"[{f.get('name')}]({f.get('link')})" for f in files)
    return (
        f"- Auto-filed to Drive {folder_path}: {links} (from {sender}, subject: "
        f"{subject[:80]}); cleared from inbox"
    )


def wants_filing(r: dict) -> bool:
    """The judge said this archive is a no-action document to file. Judge-decided,
    never a word list. Phishing suspects are never filed."""
    return bool(
        r.get("disposition") == "archive"
        and r.get("file_document")
        and r.get("shape") != "suspected-phishing"
    )
