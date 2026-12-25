"""Urgency qualifier for the brief's top section.

WHY THIS EXISTS
---------------
Keep routine items out of the daily brief's "Legal & Contracts (URGENT)" section.
Examples include a hospitality brochure, a rental due back today, a HelloSign "everyone has
signed" notice plus two reminders for the SAME already-signed agreement, an internal
discussion thread that merely mentioned e-signing, a new-device sign-in alert, a
routine payroll approval, and one genuine gating approval from outside counsel. Only that single
item was actually urgent; the rest was routine inbox noise.

Three things combined to produce that:
  1. legal_review.detect fires on ANY single artifact-shape signal and fails OPEN,
     and classify() hard-pins every firing at priority "urgent". That module was
     built to guarantee a contract is never ARCHIVED, and it does that well. It was
     never a definition of urgency, but the runner treated it as one.
  2. The judge prompt offered "priority":"urgent"|"normal" with no definition at
     all, so the judge called anything with a date or a fee urgent.
  3. run-shape-triage put everything with priority urgent or shape legal-review in
     the top section, with no deadline requirement, no dedup and no cap.

WHAT THIS MODULE DOES
---------------------
It separates KEEP from URGENT. Keeping stays exactly as generous as before (nothing
here can archive or un-keep anything). URGENT is now a narrow, grounded claim:

  URGENT means Owner personally must act within roughly 48 hours or something
  material breaks. Concretely, one of:
    A. a hard deadline stated in the source by a real counterparty, on a legal,
       financial or principal matter;
    B. counsel (or a principal) asking for their approval or signature on a gating
       corporate instrument (board consent, stockholder consent, charter amendment, 409A,
       term sheet, closing set);
    C. an open signature request on a named agreement they have committed to, not yet
       reported complete;
    D. money or access at risk NOW (fraud, unauthorised, suspended, past due,
       final notice), where they must act;
    E. the judge declared urgency AND gave a reason AND a deadline that is actually
       present in the source text.

  Every urgent item must carry a concrete reason. A stated deadline is recorded
  verbatim when present. Items with no grounded reason go BELOW the fold ("Legal &
  Contracts" or "For Your Awareness"), one line each. Completed signature routings
  are never urgent, and any reminder for a document that another message in the same
  run reports complete is demoted too. Routine recurring approvals (payroll, rental
  returns, statements, device sign-in notices) are never urgent on their own.

  FAIL CLOSED, in the P0 sense: a "you must act now" assertion the system cannot
  ground in the source is suppressed to awareness, never promoted. Any exception in
  here demotes. A hard cap keeps the section a handful of lines and a test fails if
  more than MAX_URGENT_WITHOUT_DATE undated items would land there.

This is a SECTION-PLACEMENT decision only. It never changes disposition.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Hard caps on the top section. Beyond these, dated items win and the rest go below
# the fold with an explicit "over cap" note, so nothing silently disappears.
MAX_URGENT = 5
MAX_URGENT_WITHOUT_DATE = 3

# ---------------------------------------------------------------------------
# Signal families. These describe what an urgent obligation LOOKS like in text.
# ---------------------------------------------------------------------------

# Routing is finished: nothing left for them to do on this document.
_COMPLETED = re.compile(
    r"(everyone has signed|all parties have signed|has been (?:fully )?(?:signed|executed|completed)|"
    r"fully executed|completed by all (?:parties|signers)|signing (?:is )?complete|"
    r"is now complete|countersigned copy (?:is )?attached|thank you for signing|"
    r"document (?:has been|is) completed)",
    re.I,
)

_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DAY = r"(?:this |next )?(?:mon|tues|wednes|thurs|fri|satur|sun)day"
# An explicit deadline stated in the text, captured verbatim.
_DEADLINE = re.compile(
    r"(?:\b(?:by|before|no later than|until|due(?: on| by)?|deadline(?: is| of)?|"
    r"expires?(?: on)?|closes?(?: on)?|must be (?:signed|approved|returned|submitted|received)(?: by)?|"
    r"needs? to be (?:signed|approved|returned|submitted)(?: by)?|"
    r"(?:sign|approve|respond|reply|confirm)(?: this| it)?(?: back)? by)\s+"
    r"(today|tomorrow|tonight|end of (?:day|business|the week|week|month)|eod|eow|cob|"
    + _DAY + r"|" + _MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?|"
    r"\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH + r"|\d{1,2}/\d{1,2}(?:/\d{2,4})?))",
    re.I,
)
_WINDOW = re.compile(
    r"(within (?:the next )?(?:24|48) hours|in the next (?:24|48) hours|by close of business|"
    r"by end of (?:day|business) today)",
    re.I,
)

# Corporate or transactional instruments where their approval/signature is the gate.
_GATING_INSTRUMENT = re.compile(
    r"(board consent|stockholder consent|shareholder consent|written consent|unanimous consent|"
    r"option (?:grant|repric|pool)|repricing|409a|pro[ -]?forma|term sheet|stock purchase|financing documents|"
    r"closing (?:set|documents|deliverables|binder)|signature page|counter-?sign|"
    r"execution (?:copy|version))",
    re.I,
)

# A live ask on them.
_LIVE_ASK = re.compile(
    r"(awaiting your (?:signature|approval|review|response|sign-?off)|"
    r"please (?:sign|approve|review and approve|confirm|let (?:me|us) know)|"
    r"for your (?:signature|approval|review and approval|sign-?off)|if this looks good|"
    r"let (?:me|us) know if (?:this|these|it|that) (?:looks?|works?)|"
    r"(?:need|require)s? your (?:signature|approval|sign-?off)|"
    r"your approval is (?:needed|required)|signature (?:is )?(?:required|requested)|"
    r"ready for (?:your )?signature|requested by|"
    r"(?:sent you a document|a document) to (?:review and )?sign|complete with docusign|"
    r"to review and sign|for your review and signature)",
    re.I,
)

# Money or access at risk right now, not a routine notice.
_AT_RISK = re.compile(
    r"(fraud|unauthori[sz]ed|compromised|suspended|locked out|"
    r"will be (?:terminated|cancell?ed|suspended|disabled|shut off|deactivated)|"
    r"past due|final notice|overdue|service interruption|account (?:will be )?closed|"
    r"chargeback|dispute (?:window|deadline))",
    re.I,
)

# Routine recurring operational approvals and notices. Never urgent on their own.
_ROUTINE = re.compile(
    r"(payroll is ready|payroll approval|payroll number|invoice (?:is )?ready|"
    r"statement (?:is )?(?:ready|available)|renewal notice|auto-?renew|"
    r"rental (?:is )?due|due back today|new sign-?in|sign-?in (?:to|from)|"
    r"new (?:device|login)|verification code|wedding|brochure|"
    # Account-security notices incl. login approvals are notifications.
    r"approve (?:or (?:reject|deny) )?(?:this |the |a )?(?:new )?(?:device|sign-?in|login)|"
    r"login approval|device approval|security alert|one-time passcode)",
    re.I,
)

# Subject noise stripped before grouping duplicates of the same document.
_SUBJECT_NOISE = re.compile(
    r"^(?:re|fw|fwd|reminder|action required|completed|signed)\s*:\s*|"
    r"\s*(?:-|:|–)?\s*(?:is awaiting your signature|signature requested by .*|"
    r"reminder|completed|everyone has signed)\s*$",
    re.I,
)


@dataclass
class Urgency:
    urgent: bool = False
    category: str = ""            # A..E above, or "" when not urgent
    reason: str = ""              # concrete, grounded, one line
    deadline: str = ""            # verbatim stated deadline, "" when none stated
    dated: bool = False
    demoted_because: str = ""     # why it went below the fold
    completed: bool = False       # this message reports the routing finished
    doc_key: str = ""             # normalised document/subject key for dedup
    signals: list[str] = field(default_factory=list)

    def as_line_suffix(self) -> str:
        if self.urgent:
            when = self.deadline if self.dated else "no date stated"
            return f"Why urgent: {self.reason}. Deadline: {when}."
        return f"Not urgent: {self.demoted_because}."


def _doc_key(subject: str, documents) -> str:
    docs = [d for d in (documents or []) if d]
    base = docs[0] if docs else (subject or "")
    base = re.sub(r"\.(docx?|pdf|xlsx?)$", "", base, flags=re.I)
    base = _SUBJECT_NOISE.sub("", base)
    base = _SUBJECT_NOISE.sub("", base)
    base = re.sub(r"[^a-z0-9]+", " ", base.lower()).strip()
    return base[:80]


def qualify(
    *,
    subject: str = "",
    body: str = "",
    from_email: str = "",
    from_header: str = "",
    legal=None,
    verdict: dict | None = None,
    documents=None,
) -> Urgency:
    """Pure and deterministic. NEVER raises: any error demotes (fail closed).

    `legal` is the legal_review.LegalReview for the message (may be None).
    `verdict` is the classify() output (may be None): asked_of_him, priority,
    urgent_reason, urgent_deadline are read.
    """
    u = Urgency()
    try:
        subject = subject or ""
        body = body or ""
        verdict = verdict or {}
        text = f"{subject}\n{body}"
        docs = list(documents or (getattr(legal, "documents", None) or []))
        u.doc_key = _doc_key(subject, docs)
        legal_fires = bool(getattr(legal, "fires", False))
        counsel = bool(getattr(legal, "counsel_sender", False))
        legal_signals = list(getattr(legal, "signals", []) or [])
        asked = bool((verdict.get("asked_of_him") or "").strip()) or legal_fires

        if _COMPLETED.search(text):
            u.completed = True
            u.demoted_because = "signature routing reported complete; nothing left to sign"
            return u

        if not asked:
            u.demoted_because = "nothing is asked of them"
            return u

        m = _DEADLINE.search(text) or _WINDOW.search(text)
        if m:
            u.deadline = m.group(0).strip()
            u.dated = True

        at_risk = _AT_RISK.search(text)
        routine = _ROUTINE.search(text)
        if routine and not at_risk:
            u.demoted_because = f"routine notice or recurring approval ({routine.group(0).lower()}), no risk language"
            return u

        instrument = _GATING_INSTRUMENT.search(text) or next(
            (d for d in docs if _GATING_INSTRUMENT.search(d)), None
        )
        instrument_name = (instrument.group(0) if hasattr(instrument, "group") else instrument) or ""
        live_ask = bool(_LIVE_ASK.search(text)) or "counsel requesting review/approval" in legal_signals
        # Open e-signature routing means a signing PLATFORM or explicit signature-
        # pending language, not the word "signature" somewhere in prose.
        esign_open = bool(re.search(
            r"docusign|hellosign|dropbox sign|pandadoc|ironclad|adobe sign|signnow|"
            r"awaiting your signature|signature requested|is awaiting your|please sign",
            f"{from_email}\n{from_header}\n{text}", re.I,
        ))
        agreement_named = bool(docs) or bool(re.search(r"\b(agreement|contract|amendment|consent)\b", subject, re.I))

        # B. counsel or principal asking for approval or signature on a gating instrument.
        if counsel and instrument_name and live_ask:
            u.urgent, u.category = True, "B"
            u.reason = f"{instrument_name.strip().lower()} from counsel awaiting their approval or signature"
            u.signals.append("counsel + gating instrument + live ask")
            return u

        # A. a hard deadline stated by a real counterparty on a legal, financial or principal matter.
        if u.dated and (counsel or instrument_name or at_risk or (legal_fires and live_ask)):
            u.urgent, u.category = True, "A"
            what = instrument_name.strip().lower() if instrument_name else ("this document" if legal_fires else "this")
            u.reason = f"stated deadline on {what}: {u.deadline}"
            u.signals.append("stated deadline + material matter")
            return u

        # C. an open signature request on a named agreement they have committed to.
        if esign_open and agreement_named and live_ask:
            u.urgent, u.category = True, "C"
            what = (docs[0] if docs else subject).strip()
            u.reason = f"their signature is still open on {what[:90]}"
            u.signals.append("open e-signature on named agreement")
            return u

        # D. money or access at risk now, where they must act.
        if at_risk and asked:
            u.urgent, u.category = True, "D"
            u.reason = f"money or access at risk ({at_risk.group(0).lower()}) and they must act"
            u.signals.append("at-risk language + ask")
            return u

        # E. judge-declared urgency, accepted ONLY when reason and deadline are grounded.
        if verdict.get("priority") == "urgent":
            jr = (verdict.get("urgent_reason") or "").strip()
            jd = (verdict.get("urgent_deadline") or "").strip()
            grounded = bool(jd) and (jd.lower() in text.lower() or u.dated)
            if jr and grounded:
                u.urgent, u.category = True, "E"
                u.reason = jr[:160]
                if not u.dated:
                    u.deadline, u.dated = jd[:60], True
                u.signals.append("judge urgency with grounded reason and deadline")
                return u
            u.demoted_because = "judge said urgent without a reason and a deadline grounded in the source"
            return u

        u.demoted_because = (
            "legal or contract document kept for review, but no deadline, counsel ask or open signature"
            if legal_fires else "kept eyes-on, but no grounded deadline or blocking ask"
        )
        return u
    except Exception as exc:  # pragma: no cover - fail closed toward awareness
        return Urgency(demoted_because=f"urgency qualifier errored, kept below the fold: {exc}")


def dedupe_and_cap(items: list[tuple[dict, Urgency]]) -> tuple[list[tuple[dict, Urgency]], list[tuple[dict, Urgency]]]:
    """Split (record, Urgency) pairs into (urgent, below_the_fold).

    * Any document that ANY item in the batch reports complete demotes every other
      item with the same doc_key (the HelloSign reminder-after-completion case).
    * Duplicates of the same document keep one urgent line only.
    * At most MAX_URGENT items, at most MAX_URGENT_WITHOUT_DATE of them undated.
      Dated items win. Overflow goes below the fold with an explicit note.
    NEVER raises: on error everything goes below the fold.
    """
    try:
        completed_keys = {u.doc_key for _, u in items if u.completed and u.doc_key}
        urgent: list[tuple[dict, Urgency]] = []
        below: list[tuple[dict, Urgency]] = []
        seen: set[str] = set()
        for r, u in items:
            if u.urgent and u.doc_key and u.doc_key in completed_keys:
                u.urgent = False
                u.demoted_because = "another message in this run reports this document fully signed"
            if u.urgent and u.doc_key and u.doc_key in seen:
                u.urgent = False
                u.demoted_because = "duplicate notice for a document already listed as urgent"
            if u.urgent:
                seen.add(u.doc_key)
                urgent.append((r, u))
            else:
                below.append((r, u))
        urgent.sort(key=lambda p: (not p[1].dated,))
        kept: list[tuple[dict, Urgency]] = []
        undated = 0
        for r, u in urgent:
            if len(kept) >= MAX_URGENT or (not u.dated and undated >= MAX_URGENT_WITHOUT_DATE):
                u.urgent = False
                u.demoted_because = "over the urgent cap for today; listed below for awareness"
                below.append((r, u))
                continue
            if not u.dated:
                undated += 1
            kept.append((r, u))
        return kept, below
    except Exception as exc:  # pragma: no cover
        for _, u in items:
            u.urgent = False
            u.demoted_because = f"urgency cap errored, kept below the fold: {exc}"
        return [], list(items)


__all__ = ["Urgency", "qualify", "dedupe_and_cap", "MAX_URGENT", "MAX_URGENT_WITHOUT_DATE"]
