"""Legal / contract review detector.

WHY THIS EXISTS
---------------
A legal review request can arrive
as a short message asking for approval
before a document is circulated, with
a draft attached as a reply inside
a long-running legal thread.

Even when triage correctly keeps the message, the
daily brief can bury it as one undifferentiated bullet in a
flat "## Important" list alongside routine notifications.


So the gap was never classification. The classifier's vocabulary had no concept of
PRIORITY at all: every kept message is equally kept, and the brief has no tier above
"Important". A document from counsel awaiting approval rendered exactly
like a routine account statement.

WHAT THIS MODULE DOES
---------------------
It answers ONE deterministic question about a message: does this look like a legal or
contractual document that needs Owner's review, approval, signature or turn? If yes,
the message is pinned KEEP at priority "urgent" with shape "legal-review", and the
runner surfaces it in its own top brief section instead of burying it.

THREE DESIGN CONSTRAINTS
1. IT MUST FIRE INSIDE AN EXISTING THREAD. A request can arrive deep in a long
   thread. Any rule keyed on first-touch, thread position or unread-ness would have
   missed it again. Nothing here reads thread position.
2. IT CANNOT DEPEND ON A COUNSEL ALLOWLIST. When we redline with a customer, OPPOSING
   counsel is BY DEFINITION a domain we have never seen. So the primary detector is
   the SHAPE OF THE ARTIFACT (a contract/redline/execution attachment, e-signature
   routing, negotiation language), and sender identity is only a corroborating
   booster. The known-counsel set below is a booster, never a gate: deleting it
   entirely must not stop a redline from firing, and there is a test that asserts so.
3. IT FAILS OPEN. Every ambiguous case surfaces. A false surface costs one line in a
   brief section Owner reads; a missed contract costs a contract. Any exception in
   here returns "fires", not "does not fire".

This is a PRIORITY signal, not an archive decision. It can only ever ADD urgency and
force a keep. It can never cause an archive, so it cannot lose mail.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# SIGNAL FAMILIES.
#
# These are artifact-shape and negotiation-language patterns, not a topic lexicon and
# not a sender list. They describe what a contract, a redline and a signature routing
# LOOK like, which is stable across counterparties that do not exist yet.
# ---------------------------------------------------------------------------

# A legal instrument or corporate/commercial document, by filename.
_INSTRUMENT = re.compile(
    r"(agreement|contract|\bmsa\b|\bsow\b|statement[ _-]?of[ _-]?work|\bnda\b|"
    r"non[ _-]?disclosure|\bdpa\b|data[ _-]?processing|\bloi\b|letter[ _-]?of[ _-]?intent|"
    r"term[ _-]?sheet|amendment|addendum|side[ _-]?letter|exhibit|schedule[ _-]?[a-z0-9]|"
    r"consent|proxy|waiver|release|engagement[ _-]?letter|order[ _-]?form|"
    r"purchase[ _-]?agreement|subscription[ _-]?agreement|stock[ _-]?(purchase|option)|"
    r"option[ _-]?(grant|pool|plan)|equity[ _-]?incentive|\beip\b|cap[ _-]?table|"
    r"capitali[sz]ation|pro[ _-]?forma|charter|bylaw|certificate[ _-]?of[ _-]?incorporation|"
    r"board[ _-]?consent|stockholder|shareholder|indemnit|licen[cs]e[ _-]?agreement|"
    r"\bmou\b|terms[ _-]?(of[ _-]?service|and[ _-]?conditions)|\btos\b|\bsla\b|"
    r"settlement|assignment|deed|lease|promissory|convertible|safe[ _-]?note)",
    re.I,
)

# Redline / negotiation / execution artifacts, by filename. This is the customer
# redline path: opposing counsel sends "MSA_redline_v3.docx" or a comparison document.
_REDLINE = re.compile(
    r"(redline|red[ _-]line|blackline|black[ _-]line|mark[ _-]?up|marked[ _-]?up|"
    r"tracked[ _-]?changes|track[ _-]?changes|compar(e|ison)|\bcompared\b|\bcf\b[ _-]|"
    r"clean[ _-]?(copy|version)?|execution[ _-]?(copy|version)|conform(ed)?|"
    r"countersign|counter[ _-]?signed|signature[ _-]?page|for[ _-]?signature|"
    r"\bv[0-9]+\b|\brev[ _-]?[0-9]+\b|\bdraft\b|\bfinal\b|turn[ _-]?[0-9]+)",
    re.I,
)

# Document containers a contract actually travels in. A .docx or .pdf is the vehicle;
# an inline image or calendar invite is not.
_DOC_EXT = re.compile(r"\.(docx?|pdf|rtf|xlsx?|odt|pages|numbers)$", re.I)

# Inline signature-block / tracking images that ride along on every corporate email
# and must never count as a document.
_NOISE_ATTACHMENT = re.compile(
    r"(^image\d*\.(png|jpe?g|gif)$|^(logo|banner|signature|spacer|pixel)\b|\.(ics|vcf|p7s|asc)$)",
    re.I,
)

# E-signature and contract-lifecycle routing platforms. Structural: these systems only
# exist to move documents that need a signature.
_ESIGN = re.compile(
    r"(docusign|dse\.docusign|adobesign|echosign|adobe[ _-]?sign|hellosign|dropbox[ _-]?sign|"
    r"pandadoc|signnow|eversign|contractbook|juro|ironclad|concord(now)?|"
    r"conga|icertis|agiloft|linksquares|signeasy|\bsignwell\b|oneflow|scrive|"
    r"clm\.|contractpod)",
    re.I,
)

# Law-firm / counsel morphology. Generic shape, so it covers firms that have never
# emailed us. Matched against the sender domain AND the display name AND the message
# signature block, because most firm domains (examplefirm.com, otherfirm.example) contain no such word.
_COUNSEL_MORPH = re.compile(
    r"(\bllp\b|\bl\.l\.p\b|\bpllc\b|\battorneys?\b|\battorney[ _-]at[ _-]law\b|"
    r"\bcounsel\b|\bsolicitors?\b|\badvocates?\b|\bbarrister|\besq\b|\besquire\b|"
    r"\blaw[ _-]?(firm|group|office|offices|partners)\b|\blawyers?\b|"
    r"\blegal[ _-]?(counsel|department|team|ops)\b|\bgeneral[ _-]counsel\b|"
    r"\bpartner\s*\||\bassociate\s*\|)",
    re.I,
)

# A firm-name shape: "ExampleFirm", "Example LLP", "Smith,
# Harlow & Finch". Two capitalised surnames joined by an ampersand.
#
# ON ITS OWN THIS IS WEAK EVIDENCE, NOT PROOF. "Two
# capitalised words joined by an ampersand" is also every marketing footer in
# existence. It was reading "Terms & Conditions" on a plumbing estimate,
# "Product & Feature" in a vendor newsletter's own subject line, and
# "Advantage & Value" in a social-network suggestion blurb as outside counsel
# asking the owner to sign something, then pinning all three in the inbox marked
# urgent. Ten of the twenty six messages left after a triage run were held by
# this one regex, and eight of the ten were plainly not legal.
#
# So the pair must now be CORROBORATED: a genuine firm signature block always
# carries other counsel morphology close by (LLP, P.C., Attorneys, Law Offices,
# Associates, Counsel). An uncorroborated ampersand pair establishes nothing.
# The strong routes are untouched: an attached instrument, a redline, a known
# counsel domain and e-signature routing all still fire on their own.
_FIRM_NAME_SHAPE = re.compile(r"\b[A-Z][a-z]{2,}\s*&\s*[A-Z][a-z]{2,}\b")

# Corroboration for an ampersand pair, looked for in a window around the match.
_FIRM_CORROBORATION = re.compile(
    r"(\bllp\b|\bl\.l\.p\b|\bpllc\b|\bp\.?c\.?\b|\bltd\b|\bchartered\b|"
    r"\battorneys?\b|\battorney[ _-]at[ _-]law\b|\bcounsel\b|\bsolicitors?\b|"
    r"\badvocates?\b|\bbarrister|\besq\b|\besquire\b|\blawyers?\b|"
    r"\bassociates\b|\blaw\b)",
    re.I,
)
_FIRM_CORROBORATION_WINDOW = 200

# Automated broadcast senders. A no-reply robot is not a named lawyer personally
# asking them to review a contract, so body morphology alone cannot make it one.
# This never disables the strong routes: a real instrument attached to a vendor
# or e-signature notice still fires, and so does a known counsel domain.
_AUTOMATED_LOCALPART = re.compile(
    r"^(no[-_.]?reply|do[-_.]?not[-_.]?reply|donotreply|.*[-_.]no[-_.]?reply|"
    r"no[-_.]?reply[-_.].*|notifications?|notify|mailer|mail|bounces?|automated|"
    r"alerts?|updates?|newsletter|news|digest|messages[-_.]noreply)$",
    re.I,
)


def is_automated_broadcast(from_email: str = "", from_header: str = "",
                           bulk_mail: bool = False) -> bool:
    """True for list mail and no-reply robots. Header evidence first."""
    if bulk_mail:
        return True
    local = (from_email or "").split("@")[0].strip().lower()
    return bool(local and _AUTOMATED_LOCALPART.match(local))


def _corroborated_firm_name(text: str) -> bool:
    """An ampersand pair only counts with counsel morphology beside it."""
    for m in _FIRM_NAME_SHAPE.finditer(text or ""):
        lo = max(0, m.start() - _FIRM_CORROBORATION_WINDOW)
        hi = min(len(text), m.end() + _FIRM_CORROBORATION_WINDOW)
        if _FIRM_CORROBORATION.search(text[lo:hi]):
            return True
    return False

# BOOSTER ONLY, never a gate. Example counsel domains. Deleting this set must not
# change whether a redline fires; test_legal_review.py asserts exactly that.
KNOWN_COUNSEL_DOMAINS = {
    "examplefirm.com",   # example outside counsel
    "otherfirm.example",
    "examplelaw.com",    # example law firm
}

# Negotiation / review language. A request to look at, turn, approve or sign a document.
_REVIEW_LANG = re.compile(
    r"(please\s+(review|confirm|sign|execute|countersign|approve|advise|comment)|"
    r"for\s+your\s+(review|signature|approval|records\s+and\s+signature)|"
    r"if\s+this\s+looks\s+good|look(s)?\s+good\s+to\s+you|"
    r"attached\s+(is|are|please\s+find)|please\s+(see|find)\s+(the\s+)?attach|"
    r"our\s+(comments|redline|mark[ _-]?up|revisions)|revised\s+draft|"
    r"tracked\s+changes|redline|black[ _-]?line|mark(ed)?[ _-]?up|"
    r"execution\s+(copy|version)|ready\s+for\s+signature|signature\s+page|"
    r"turn\s+the\s+(draft|document)|clean\s+(copy|version)|"
    r"let\s+us\s+know\s+(if|whether)\s+you\s+have\s+(any\s+)?(comments|edits|changes)|"
    r"any\s+(comments|edits|changes)\s+(on|to)\s+the\s+(draft|attached)|"
    r"counter[ _-]?sign|fully\s+executed|before\s+we\s+(send|circulate|file))",
    re.I,
)

# Contract subject-matter language in the body, used only to corroborate.
_CONTRACT_LANG = re.compile(
    r"(agreement|contract|amendment|addendum|term\s+sheet|redline|"
    r"stockholder|shareholder|board\s+consent|charter|indemnit|"
    r"statement\s+of\s+work|master\s+service|order\s+form|\bmsa\b|\bnda\b|\bdpa\b|"
    r"pro\s+forma|cap\s+table|option\s+pool|equity\s+incentive)",
    re.I,
)


@dataclass
class LegalReview:
    """Deterministic verdict on whether a message is a legal/contract review item."""
    fires: bool = False
    signals: list[str] = field(default_factory=list)
    documents: list[str] = field(default_factory=list)
    counsel_sender: bool = False

    @property
    def basis(self) -> str:
        return "; ".join(self.signals) if self.signals else ""

    def as_facts(self) -> str:
        if not self.fires:
            return "- Legal/contract review item: no"
        docs = ", ".join(self.documents) if self.documents else "none"
        return (
            "- Legal/contract review item: YES (URGENT)\n"
            f"- Legal signals: {self.basis}\n"
            f"- Document attachments: {docs}"
        )


def _clean_attachments(attachments) -> list[str]:
    """Real document filenames only. Inline signature images are not documents."""
    out = []
    for a in attachments or []:
        name = (a if isinstance(a, str) else (a or {}).get("filename", "")) or ""
        name = name.strip()
        if not name or _NOISE_ATTACHMENT.search(name):
            continue
        out.append(name)
    return out


def detect(
    *,
    from_email: str = "",
    from_header: str = "",
    subject: str = "",
    body: str = "",
    attachments=None,
    bulk_mail: bool = False,
) -> LegalReview:
    """Pure, deterministic, I/O-free. NEVER raises: any error fails OPEN (fires).

    Fires when ANY of these hold, which is deliberately generous:
      A. A document attachment whose filename reads as a legal instrument.
      B. A document attachment whose filename carries a redline / execution /
         versioning marker, i.e. the negotiation path.
      C. A counsel-shaped sender (domain, display name, or signature block) who is
         asking them to review, approve, sign or comment.
      D. E-signature / CLM routing together with a live request.
      E. A document attachment plus contract language plus review language, which is
         the customer legal-ops / procurement path where the sender is an ordinary
         business domain and no law firm is involved at all.
    """
    try:
        lr = LegalReview()
        subject = subject or ""
        body = body or ""
        from_email = (from_email or "").lower()
        from_header = from_header or ""
        domain = from_email.split("@")[-1] if "@" in from_email else ""

        names = _clean_attachments(attachments)
        docs = [n for n in names if _DOC_EXT.search(n)]
        lr.documents = docs

        # Counsel identity. Three independent routes, none of them required.
        sig_zone = body[-4000:] if len(body) > 4000 else body
        if domain and domain in KNOWN_COUNSEL_DOMAINS:
            lr.counsel_sender = True
            lr.signals.append(f"known outside counsel domain ({domain})")
        elif _COUNSEL_MORPH.search(domain) or _COUNSEL_MORPH.search(from_header):
            lr.counsel_sender = True
            lr.signals.append("law-firm morphology in sender")
        elif not is_automated_broadcast(from_email, from_header, bulk_mail) and (
            _COUNSEL_MORPH.search(sig_zone) or _corroborated_firm_name(sig_zone)
        ):
            lr.counsel_sender = True
            lr.signals.append("law-firm signature block in body")

        review_ask = bool(_REVIEW_LANG.search(subject) or _REVIEW_LANG.search(body))
        contract_lang = bool(_CONTRACT_LANG.search(subject) or _CONTRACT_LANG.search(body))
        esign = bool(
            _ESIGN.search(from_email) or _ESIGN.search(from_header)
            or _ESIGN.search(subject) or _ESIGN.search(body)
        )

        # A. instrument attachment
        inst = [n for n in docs if _INSTRUMENT.search(n)]
        if inst:
            lr.signals.append(f"legal instrument attached ({inst[0]})")
            lr.fires = True

        # B. redline / execution / versioned document attachment
        red = [n for n in docs if _REDLINE.search(n)]
        if red:
            lr.signals.append(f"redline/execution artifact attached ({red[0]})")
            lr.fires = True

        # C. counsel asking for a review, with or without an attachment
        if lr.counsel_sender and (review_ask or contract_lang):
            lr.signals.append("counsel requesting review/approval")
            lr.fires = True

        # D. e-signature or CLM routing with a live ask
        if esign and (review_ask or contract_lang or docs):
            lr.signals.append("e-signature/CLM routing with an open request")
            lr.fires = True

        # E. customer legal-ops / procurement path: ordinary business domain, a
        #    document, and both contract and review language.
        if docs and contract_lang and review_ask:
            lr.signals.append("contract document sent for review by counterparty")
            lr.fires = True

        # F. subject-line negotiation markers even with no attachment we could read
        #    (some senders link to a CLM instead of attaching). Fail open.
        if not lr.fires and _REDLINE.search(subject) and contract_lang:
            lr.signals.append("redline/negotiation marker in subject")
            lr.fires = True

        return lr
    except Exception as exc:  # pragma: no cover - fail OPEN by construction
        return LegalReview(
            fires=True,
            signals=[f"legal detector errored, failing open: {exc}"],
        )


__all__ = ["LegalReview", "detect", "KNOWN_COUNSEL_DOMAINS"]
