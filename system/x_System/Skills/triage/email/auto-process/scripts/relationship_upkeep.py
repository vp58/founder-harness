#!/usr/bin/env python3
"""Working-relationship upkeep for inbox triage.

Goal: triage should actively manage active external agencies and vendors.
In practice this means drafting responses, advancing requested work,
filing their documents into the appropriate Google Drive folders, and
keeping Attio up to date with relevant facts and call notes, including
pulling call notes into Attio whenever they live in another tool.
The broader principle is to continuously drive value from every active
working relationship instead of passively listing inbound vendor mail.

The stake: someone we work with wrote, and the run listed the email and left it.
Owner then had to point at it themselves. A listed email from a working relationship
is a failed run.

How it decides (principle, not keywords): a model reads the whole email plus the
record we hold on the sender (vault company note, our own sent history) and
answers, twice, independently:

  stage    engaged     a signed agreement, a payment, or Owner's own words engaging them
           evaluating  live calls or proposals with Owner, nothing signed or paid
           pitching    they want our business and we never engaged
           none        not a working relationship (person, customer, newsletter...)
  outcome  reply_card | do_work | decision | nothing_owed
  upkeep   documents to file, facts and call notes for Attio, what each side owes

Both samples must agree on the stage for "engaged" or "evaluating"; any
disagreement, error or timeout falls back to "none" so the existing reply-owed
path handles the email (fail closed toward the old behaviour, never toward an
outbound draft). This module never sends, drafts, pays or files anything itself:
it returns a verdict and a worker brief. The triage run dispatches one upkeep
worker per working relationship, and that worker does the filing, Attio and call
notes and stages any reply as an Approve card under every existing gate.

Subscriptions only: calls go through agent_failover (Codex subscription first,
Claude subscription fallback), never a metered key.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime
from email.utils import parseaddr
from pathlib import Path

import agent_failover as af
from contact_context import FREEMAIL

VAULT = Path(__file__).resolve().parents[6]
COMPANIES = VAULT / "Atlas/Companies"
LEDGER = VAULT / "Atlas/Reference/Working Relationships Ledger.md"
DISPATCH = VAULT / "x_System/Assistant/conversations/scripts/dispatch_headless.py"
TRIAGE_SESSION = "00000000-0000-4000-8000-750881057847"
TRIAGE_THREAD = "100000000002840057"
TRIAGE_CONVO = VAULT / "x_System/Assistant/conversations/active" / f"{TRIAGE_SESSION}.md"

# "account:thread_id" -> the inbound Gmail message an upkeep worker was last launched for.
LAUNCHED = VAULT / "x_System/Assistant/triage/upkeep-launched.json"

STAGES = ("engaged", "evaluating", "pitching", "none")
OUTCOMES = ("reply_card", "do_work", "decision", "nothing_owed")

PROMPT = """You are the chief of staff for the owner, CEO of YourCompany and YourProduct.
Read this email thread and the record we hold on the sender. Decide what our
relationship with the sender is, and what a strong chief of staff does with it.

Stage, judged ONLY on evidence in the record or thread:
- engaged: we signed an agreement with them, paid them, or Owner in their own words engaged them.
- evaluating: Owner held calls or received proposals from them, but nothing is signed or paid.
- pitching: they want our business and we never engaged; their own enthusiasm is not evidence.
- none: not a vendor, agency, contractor, partner, advisor or lawyer relationship.

Outcome for this email:
- reply_card: they asked or said something that deserves Owner's written reply now.
- do_work: they asked for something an agent can do or move (send a file, fill a form, give access we already agreed to, chase a deliverable).
- decision: only Owner can answer (money, scope, a new package, a renewal, a public statement in their name, their time).
- nothing_owed: informational, already answered, or a thank-you.

Hard limits: never treat a pitch as engaged. Anything adding scope, spend, renewal or a new engagement is a decision, never a reply_card.

Return ONLY JSON:
{{"stage": "...", "stage_evidence": "one line citing the record or thread",
  "outcome": "...", "their_ask": "one line, empty if none",
  "documents": ["attachment or linked doc names worth filing"],
  "attio_facts": ["facts worth recording on their Attio record"],
  "call_notes_elsewhere": "where call notes live if not Attio, empty if none",
  "they_owe_us": "one line", "we_owe_them": "one line"}}

SENDER: {sender}
SUBJECT: {subject}
OWNER HAS WRITTEN TO THEM BEFORE: {known}

RECORD WE HOLD (vault company note, may be empty):
{record}

THREAD (oldest to newest, trimmed):
{thread}
"""


def real_sender(from_header: str, reply_to: str = "") -> str:
    """The person behind relayed mail. "Alex via Docusign <person@example.com>"
    is Alex, and Reply-To carries their address. The relay is never the party."""
    if re.search(r"\bvia\b", parseaddr(from_header or "")[0], re.I) and "@" in parseaddr(reply_to or "")[1]:
        return reply_to
    return from_header or ""


def party_key(sender: str) -> str:
    """One key per organisation: the domain, or the full address on a free mail host."""
    addr = (parseaddr(sender or "")[1] or sender or "").lower()
    domain = addr.rpartition("@")[2]
    return addr if not domain or domain in FREEMAIL else domain


def load_launched() -> dict:
    """Raises on an unreadable file: guessing "nothing launched yet" would relaunch everything."""
    return json.loads(LAUNCHED.read_text()) if LAUNCHED.exists() else {}


def already_launched(r: dict, launched: dict) -> bool:
    """True when a worker already took this exact inbound message.

    An email stays in the inbox while its card awaits the owner's response.
    Avoid launching duplicate workers on subsequent runs. Only
    a new message from the other side is new work. No anchor means unknown, so launch.
    """
    anchor = r.get("anchor_message_id")
    return bool(anchor) and (launched.get(f'{r["account"]}:{r["thread_id"]}') or {}).get("anchor") == anchor


def mark_launched(items: list[dict]) -> None:
    data = load_launched()
    for r in items:
        data[f'{r["account"]}:{r["thread_id"]}'] = {
            "anchor": r.get("anchor_message_id", ""), "at": datetime.now().isoformat(timespec="seconds"),
            # What the worker left with Owner, so later runs can still say it is open.
            "outcome": (r.get("upkeep") or {}).get("outcome", ""),
            "ask": " ".join(str((r.get("upkeep") or {}).get("their_ask") or "").split())[:140]}
    tmp = LAUNCHED.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True))
    tmp.replace(LAUNCHED)


def still_open_lines(items: list[dict], launched: dict) -> list[str]:
    """Emails an earlier run worked that still wait on Owner, newest first, one per party.

    An earlier run listed routine "Replies awaiting you" and omitted high-stakes
    pricing and contract decisions, because a worker had already
    taken them. Worked is not answered. An email leaves this list when their reply is
    the newest message with no draft waiting, when it leaves the inbox, or when nothing
    was owed. An outcome we did not record counts as open.
    """
    rows = []
    for r in items:
        if not r.get("upkeep_done"):
            continue
        rec = launched.get(f'{r["account"]}:{r["thread_id"]}') or {}
        shape = r.get("_shape")
        answered = (getattr(shape, "latest_from_owner", False)
                    and not getattr(shape, "has_pending_draft", False))
        if rec.get("outcome") == "nothing_owed" or answered:
            continue
        rows.append((rec.get("at", ""), r, rec))
    lines, seen = [], set()
    for at, r, rec in sorted(rows, key=lambda x: x[0], reverse=True):
        sender = r.get("party") or r.get("from", "")
        key = party_key(sender)
        if key in seen:
            continue
        seen.add(key)
        name = parseaddr(sender)[0] or parseaddr(sender)[1] or sender
        what = {"reply_card": "your reply is not sent", "decision": "your decision",
                "do_work": "not answered yet"}.get(rec.get("outcome", ""), "not answered yet")
        ask = f". They asked: {rec['ask'].rstrip('.')}" if rec.get("ask") else ""
        try:
            since = f" (in this thread since {datetime.fromisoformat(at).strftime('%-d %B')})"
        except ValueError:
            since = ""
        lines.append(f"- {name}, {r.get('subject', '')[:70]}: {what}{ask}{since}")
    return lines


def company_record(sender: str) -> str:
    """The vault note for the sender's company, found by domain or name inside notes."""
    m = re.search(r"@([\w.-]+)", sender or "")
    if not m:
        return ""
    domain = m.group(1).lower()
    root = domain.split(".")[-2] if domain.count(".") >= 1 else domain
    if domain in FREEMAIL:  # "gmail" matches unrelated notes; only their own address is evidence
        domain = root = parseaddr(sender)[1].lower() or sender.lower()
    try:
        out = subprocess.run(["/usr/bin/grep", "-ril", "-e", domain, "-e", root, str(COMPANIES)],
                             capture_output=True, text=True, timeout=15).stdout.split("\n")
    except Exception:
        return ""
    for path in [p for p in out if p.endswith(".md")][:2]:
        try:
            return Path(path).read_text(errors="ignore")[:3500]
        except OSError:
            continue
    return ""


def _one_sample(prompt: str, timeout_sec: int) -> dict | None:
    try:
        ok, out, _err, agent = af.call_llm_with_failover(
            prompt,
            codex_extra_args=["--ignore-user-config", "--sandbox", "read-only",
                              "--skip-git-repo-check", "--ephemeral", "-C", str(VAULT)],
            timeout_sec=timeout_sec,
            replay_safe=True,  # read-only judge, no effects
        )
        if not ok or not out:
            return None
        m = re.search(r"\{.*\}", out, re.DOTALL)
        if not m:
            return None
        v = json.loads(m.group(0))
        if v.get("stage") not in STAGES or v.get("outcome") not in OUTCOMES:
            return None
        v["_agent"] = agent
        return v
    except Exception:
        return None


def judge(*, sender: str, subject: str, thread_text: str, known: bool,
          record: str | None = None, timeout_sec: int = 120) -> dict:
    """Two independent samples. Agreement on stage is required for a working relationship."""
    rec = company_record(sender) if record is None else record
    prompt = PROMPT.format(sender=sender[:160], subject=subject[:200], known="yes" if known else "no",
                           record=rec or "(none)", thread=(thread_text or "")[-6000:])
    a = _one_sample(prompt, timeout_sec)
    b = _one_sample(prompt, timeout_sec)
    if not a or not b:
        return {"stage": "none", "outcome": "nothing_owed", "agreed": False,
                "reason": "judge unavailable, fell back to the reply-owed path"}
    if a["stage"] != b["stage"]:
        return {"stage": "none", "outcome": "nothing_owed", "agreed": False,
                "reason": f"samples disagreed ({a['stage']} vs {b['stage']}), fell back"}
    # The weaker outcome wins on disagreement: decision beats reply_card beats do_work.
    rank = {"decision": 0, "reply_card": 1, "do_work": 2, "nothing_owed": 3}
    outcome = a["outcome"] if rank[a["outcome"]] <= rank[b["outcome"]] else b["outcome"]
    return dict(a, outcome=outcome, agreed=True)


def is_working(v: dict) -> bool:
    return bool(v.get("agreed")) and v.get("stage") in ("engaged", "evaluating")


def worker_brief(*, sender: str, subject: str, link: str, v: dict) -> str:
    """The brief handed to one upkeep worker. Every send, spend and purchase gate stays in force."""
    return (
        f"Triage agency upkeep (rule working-relationship-upkeep). "
        f"Sender: {sender}. Email: {subject} ({link}). Stage: {v.get('stage')} "
        f"({v.get('stage_evidence', '')}). Their ask: {v.get('their_ask') or 'none'}.\n"
        "Do, in this run: (1) file their documents to the right Drive folder by the filing rule, "
        "screened so nothing private goes into a shared folder; (2) record the facts and any call "
        "notes on their Attio record, sweeping every call source first; (3) update their row in "
        "Atlas/Reference/Working Relationships Ledger.md (they owe us, we owe them, next date, value so far); "
        f"(4) outcome {v.get('outcome')}: reply_card means stage ONE Approve card in this thread with its story; "
        "do_work means do the agreed work and report it; decision means one plain yes or no for Owner "
        "with our pick. Never draft purchase intent, new scope, spend or a renewal; never offer their time; "
        "never drive LinkedIn or Meta in a browser; nothing published under their name. "
        "If another worker already owns this sender today, do the upkeep only and stage no card."
    )


def group_brief(items: list[dict]) -> str:
    """One brief for one party. Each item carries party, subject, link and upkeep verdict."""
    brief = worker_brief(sender=items[0]["party"], subject=items[0]["subject"],
                         link=items[0]["link"], v=items[0]["upkeep"])
    if len(items) == 1:
        return brief
    more = "\n".join(f'- {r["subject"]} ({r["link"]}). Outcome {r["upkeep"].get("outcome")}. '
                     f'Their ask: {r["upkeep"].get("their_ask") or "none"}.' for r in items[1:])
    return (f"{brief}\nThe same party also sent these. Handle all of them in this one run, "
            f"with one reply to Owner and at most one card:\n{more}")


def dispatch_command(brief: str, *, title: str) -> list[str]:
    return ["/usr/bin/python3", str(DISPATCH), "--session-id", TRIAGE_SESSION,
            "--thread-id", TRIAGE_THREAD, "--convo-path", str(TRIAGE_CONVO),
            "--title", title[:80], "--message", brief, "--on-busy", "parallel"]


def dispatch_worker(brief: str, *, title: str) -> tuple[bool, str]:
    """Launch one headless upkeep worker into the triage thread. Returns (started, why not). Never raises.

    Keep the specific failure reason in the alert so a missing argument such as
    --convo-path is visible when a worker fails to start.
    """
    try:
        r = subprocess.run(dispatch_command(brief, title=title), capture_output=True, text=True, timeout=60)
    except Exception as e:  # noqa: BLE001
        return False, type(e).__name__
    if r.returncode == 0:
        return True, ""
    lines = ((r.stderr or "").strip() or (r.stdout or "").strip()).splitlines()
    return False, f"exit {r.returncode}: {lines[-1][:200] if lines else 'no output'}"


def report_line(sender: str, subject: str, v: dict, dispatched: bool) -> str:
    what = {"reply_card": "reply card coming", "do_work": "their request is being done",
            "decision": "one decision for you coming", "nothing_owed": "filed and recorded"}[v["outcome"]]
    tail = "" if dispatched else " (worker did not start, see the errors channel)"
    return f"- {sender}, {subject[:70]}: {v['stage']}, {what}{tail}"
