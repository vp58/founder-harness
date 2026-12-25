#!/usr/bin/env python3
"""Universal deception (phishing / BEC / credential-lure) detector for inbox triage.

WHY THIS EXISTS (separating trust from obligation in email
triage). An obligation-only pipeline asks one question of every email: *does it
carry an unmet obligation Owner must personally discharge?* That is the obligation
axis, and it is a question about EFFORT, not about TRUST. It silently assumes every
sender is telling the truth about who they are and what the email is.

A credential-harvest lure answers the obligation question with a confident YES ("open
your documents"), so it can be routed like legitimate work, pinned eyes-on,
summarised in the brief as a genuine request, and left sitting in the
inbox looking like a genuine business obligation. A routing table in
SKILL.md may contain a `Phishing -> trash` row and `rules.md` may contain a
phishing rule, but neither helps unless the deterministic pipeline actually
assigns that section. A keyword search may only identify emails
ABOUT phishing (such as security alerts) while missing phishing attempts.

THE STRUCTURAL GAP, stated generally: an email has two independent axes.

    obligation axis  ->  does this need work from Owner?      (already implemented)
    trust axis       ->  is this email what it claims to be?  (this module)

They are orthogonal. Improvements confined to the obligation axis
cannot reliably detect a lure, because a lure scores HIGH on obligation.
This module adds the missing second axis.

DESIGN CONSTRAINTS (P0 governance, "universal rules first, sender-specific last"):

  * NOTHING here names a sender, a domain, a company, a country, or a document type.
    There is no sender-domain blocklist.
  * Every signal is a STRUCTURAL CONSISTENCY CHECK: an internal contradiction between
    what the email CLAIMS and what it STRUCTURALLY IS. Contradiction is what makes
    something a lie, and it generalises to every brand, host, and sender that will
    ever exist. A new phishing campaign using a brand and a host we have never seen
    trips the identical checks with zero edits here.
  * The brand table below is a CLAIM VOCABULARY, not an allow/block list. It maps
    "what the email says delivered it" to "where that would actually resolve". Adding
    a brand widens what we can catch a LIE about; it is not a rule per sender.

AUTHENTICATION IS DELIBERATELY NOT AN INPUT, AND MUST NOT BECOME ONE.
A malicious email can pass SPF, DKIM and DMARC and use a trusted relay if it
comes from a compromised mailbox at a familiar organisation. Domain
reputation, auth results and "we have corresponded before" are therefore all
EXCULPATORY-LOOKING AND WORTHLESS against the dominant modern threat (account
takeover / thread hijack). A future reader will be tempted to add
`if dmarc == "pass": return clean` as a false-positive fix. That single line would
allow compromised accounts to bypass detection. `tests/test_deception_signals.py` asserts a
fully-authenticated message still quarantines, so the build fails if anyone tries.

THE ONLY POWER THIS MODULE HAS IS TO QUARANTINE.
Mirroring the LLM veto's design, the detector's sole possible effect is the SAFE
action: pin an email eyes-on in the inbox, attach a visible evidence line to the
brief, and hard-block every downstream automation (archive, Drive filing, link
following, attachment download, task creation, drafting, Attio enrichment). It can
NEVER archive, trash, delete or hide an email.

  * False positive  -> a real email keeps a warning line in the brief. Nothing lost.
  * False negative  -> exactly today's behaviour. Nothing made worse.

It deliberately does NOT auto-trash despite `rules.md` saying phishing goes to trash.
Trash is a destructive, human-confirmed verdict; a heuristic gets to say "suspected",
never "confirmed". See the updated phishing rule in `rules.md`.

Pure and I/O-free by construction: no network, no clock, no filesystem. Same contract
as `classify_record`, so it cannot be flipped by a rate limit or a 401.
"""

from __future__ import annotations

import re
from typing import NamedTuple, Sequence

# ---------------------------------------------------------------------------
# Group 1: the LURE. A necessary precondition, never sufficient on its own.
# ---------------------------------------------------------------------------
# The shape phishing needs in order to work at all: "follow this link to reach a
# gated resource". Legitimate mail has this shape constantly (real CompanyA, real
# bank statements, real invoices), which is exactly why the lure alone must never
# quarantine anything. It only opens the door for the contradiction checks below.

_LURE_OBJECT_TERMS = (
    "document", "documents", "proposal", "invoice", "statement", "contract",
    "agreement", "file", "files", "attachment", "purchase order", "remittance",
    "payment", "quote", "quotation", "receipt", "report", "voicemail", "fax",
    "scan", "package", "shared folder", "secure message", "encrypted message",
)

_LURE_VERB_TERMS = (
    "view", "open", "access", "review", "download", "retrieve", "sign",
    "e-sign", "esign", "unlock", "release", "click below", "link below",
    "click here", "follow the link", "use the link",
)

# Anchor text a credential CTA button carries. Used to pick the ACTION link out of
# the message's link set (a signature image, a social icon and an unsubscribe link
# are all links too, and none of them are the ask).
_ACTION_ANCHOR_TERMS = (
    "view", "open", "access", "download", "review", "sign", "read",
    "document", "documents", "proposal", "invoice", "statement", "file",
    "click here", "get started", "continue", "verify", "confirm", "retrieve",
    "log in", "login", "sign in", "pay", "release",
)

# Links that are never the ask. Excluded from candidate CTA links so their presence
# cannot mask a divergence, and their absence cannot fake one.
_BOILERPLATE_LINK_HOSTS = (
    "facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com",
    "youtube.com", "tiktok.com", "threads.net", "bsky.app", "mastodon.social",
    "apple.com", "play.google.com", "itunes.apple.com",
)

_BOILERPLATE_LINK_PATH_TERMS = (
    "unsubscribe", "optout", "opt-out", "preferences", "privacy", "terms",
    "manage-subscription", "email-preferences", "view-in-browser", "webversion",
)


# ---------------------------------------------------------------------------
# Group 2, signal D1: BRAND CLAIM vs LINK HOST divergence.
# ---------------------------------------------------------------------------
# A CLAIM VOCABULARY, not a sender list. Left column: the delivery platform the
# email's own body says handed Owner this document. Right column: where a link from
# that platform would actually resolve. The MECHANISM is the mismatch function, so
# every brand added here is caught by the same code, and a brand nobody has added
# yet is still caught by D2/D3/D4/D5 below.
#
# The mismatch this catches: a footer claiming delivery through PandaDoc
# printed directly under a button that goes to a raw file on an object store. That
# footer can imitate a real product's email, which makes
# the lure credible, and it is precisely what convicts it.
_BRAND_CLAIM_DOMAINS: dict[str, tuple[str, ...]] = {
    "pandadoc": ("pandadoc.com",),
    "docusign": ("docusign.com", "docusign.net"),
    "hellosign": ("hellosign.com", "dropbox.com"),
    "dropbox sign": ("dropbox.com", "hellosign.com"),
    "dropbox": ("dropbox.com", "dropboxusercontent.com"),
    "adobe sign": ("adobe.com", "echosign.com", "adobesign.com"),
    "echosign": ("adobe.com", "echosign.com"),
    "acrobat": ("adobe.com",),
    "docsend": ("docsend.com",),
    "signnow": ("signnow.com",),
    "eversign": ("eversign.com",),
    "zoho sign": ("zoho.com", "zohosign.com"),
    "sharefile": ("sharefile.com", "citrix.com"),
    "wetransfer": ("wetransfer.com",),
    "sharepoint": ("sharepoint.com", "microsoft.com", "office.com", "office365.com"),
    "onedrive": ("onedrive.com", "live.com", "microsoft.com", "office.com"),
    "microsoft 365": ("microsoft.com", "office.com", "office365.com"),
    "google drive": ("google.com", "googleusercontent.com"),
    "google docs": ("google.com", "googleusercontent.com"),
    "box.com": ("box.com",),
    "notion": ("notion.so", "notion.site", "notion.com"),
    "smallpdf": ("smallpdf.com",),
    "quickbooks": ("intuit.com", "quickbooks.com"),
    "xero": ("xero.com",),
    "bill.com": ("bill.com",),
    "stripe": ("stripe.com",),
    "paypal": ("paypal.com",),
    "ironclad": ("ironcladapp.com",),
    "concord": ("concordnow.com",),
    "juro": ("juro.com",),
}

# The brand must be presented as the DELIVERY MECHANISM, not merely mentioned. This
# is what separates a phishing footer from a colleague writing "I put it in Dropbox".
_BRAND_MECHANISM_PATTERNS = (
    r"\buse\s+{b}\b",
    r"\b(?:sent|shared|signed|delivered|powered|generated)\s+(?:securely\s+)?"
    r"(?:via|with|by|through|using|on)\s+{b}\b",
    r"\b{b}\s+(?:document|documents|envelope|agreement|account|notification|e-?sign)",
    r"\bvia\s+{b}\b",
    r"\bon\s+{b}\b",
)


# ---------------------------------------------------------------------------
# Group 2, signal D2: ANONYMOUS-HOSTING CTA.
# ---------------------------------------------------------------------------
# A CLASS of hosts, not a list of bad actors: infrastructure where ANY anonymous
# party can publish arbitrary HTML in minutes under a host name that borrows the
# provider's reputation. An organisation that genuinely runs a document portal
# serves it from its own product domain. Serving "your proposal" from a raw object
# in a storage bucket or a free static-site host is the structural contradiction.
#
# Matched by SUFFIX, so every present and future bucket/subdomain under these
# providers is covered without enumerating any of them.
_ANONYMOUS_HOSTING_SUFFIXES = (
    # Object storage / raw file hosting
    "amazonaws.com", "s3.amazonaws.com", "digitaloceanspaces.com",
    "storage.googleapis.com", "blob.core.windows.net", "core.windows.net",
    "backblazeb2.com", "b-cdn.net", "wasabisys.com", "linodeobjects.com",
    "r2.dev", "ipfs.io", "dweb.link", "pinata.cloud", "filebase.io",
    # Free application / static-site hosting
    "pages.dev", "workers.dev", "web.app", "firebaseapp.com", "netlify.app",
    "vercel.app", "github.io", "gitlab.io", "glitch.me", "repl.co", "replit.app",
    "herokuapp.com", "onrender.com", "fly.dev", "surge.sh", "neocities.org",
    "appspot.com", "azurewebsites.net", "cloudfunctions.net",
    # Free site builders / form hosts commonly used to host credential pages
    "weebly.com", "wixsite.com", "square.site", "webflow.io", "godaddysites.com",
    "yolasite.com", "000webhostapp.com", "sites.google.com", "typeform.com",
    "jotform.com", "formstack.com", "canva.site", "framer.website",
    # Dynamic-DNS / tunnel hosts
    "duckdns.org", "ngrok.io", "ngrok-free.app", "trycloudflare.com",
    "loca.lt", "serveo.net", "no-ip.org", "hopto.org",
)

# Link shorteners hide the destination entirely, which is its own contradiction when
# the email claims a named platform delivered the document.
_SHORTENER_SUFFIXES = (
    "bit.ly", "tinyurl.com", "goo.gl", "t.co", "ow.ly", "buff.ly", "rebrand.ly",
    "cutt.ly", "is.gd", "shorturl.at", "rb.gy", "tiny.cc", "s.id", "lnkd.in",
)

# A raw document-shaped object rather than an application route. `/proposal.html`
# on a storage host is a static page someone uploaded; a real portal serves
# `/documents/8a91c/view`.
_RAW_OBJECT_PATH_RE = re.compile(r"\.(?:html?|php|zip|rar|htm|svg)(?:$|[?#])", re.I)


# ---------------------------------------------------------------------------
# Group 2, signals D4-D8: envelope, pretext and provenance contradictions.
# ---------------------------------------------------------------------------

# D4. Prose written to ONE person, addressed to NO ONE.
_ONE_TO_ONE_PROSE_TERMS = (
    "good morning", "good afternoon", "good evening", "good day", "hi ", "hello ",
    "dear ", "your proposal", "your document", "your invoice", "your account",
    "your statement", "your payment", "you requested", "as discussed", "as agreed",
    "per our conversation",
)

# D5. Asserting a prior request that never happened. The load-bearing sentence of
# most credential lures: it manufactures consent and short-circuits suspicion.
_CLAIMED_PRIOR_REQUEST_PATTERNS = tuple(
    re.compile(p, re.I) for p in (
        r"\byou\s+(?:have\s+)?requested\b",
        r"\byou\s+recently\s+requested\b",
        r"\bas\s+(?:you\s+)?requested\b",
        r"\bas\s+per\s+your\s+request\b",
        r"\bper\s+your\s+request\b",
        r"\bfollowing\s+your\s+request\b",
        r"\byour\s+requested\s+\w+",
        r"\bthe\s+\w+\s+you\s+asked\s+for\b",
    )
)

# D8. An opaque high-entropy reference token welded onto a natural-language subject.
# Campaign uniquifiers / filter-evasion tokens; real correspondence carries a real
# reference (an invoice number, a ticket id) inside its own sentence, not an
# 8+ character random string bolted to the end of a human subject line.
_OPAQUE_REF_RE = re.compile(
    r"\b(?:ref|reference|id|ticket|case|doc)\s*[:#]\s*([A-Z0-9]{8,})\b", re.I
)


class DeceptionVerdict(NamedTuple):
    """The detector's output. `quarantine` is the ONLY field that changes routing,
    and it can only ever cause the SAFE action (pin eyes-on + warn)."""
    quarantine: bool
    score: int
    signals: tuple[str, ...]      # machine-readable signal ids, e.g. "brand-link-divergence"
    evidence: tuple[str, ...]     # human-readable one-liners for the brief
    cta_host: str                 # the host the primary call-to-action resolves to

    @property
    def summary(self) -> str:
        return "; ".join(self.evidence)


# Quarantine requires the lure AND a real contradiction. Either a single
# HIGH-PRECISION structural divergence (D1/D2, weight 3: the email's own claims
# contradict its own links), or an accumulation of weaker independent tells.
QUARANTINE_THRESHOLD = 3


def _host_of(url: str) -> str:
    m = re.match(r"\s*(?:https?:)?//([^/?#]+)", url, re.I)
    if not m:
        m = re.match(r"\s*https?://([^/?#]+)", url, re.I)
    if not m:
        return ""
    host = m.group(1).lower()
    host = host.split("@")[-1]          # strip any userinfo@ obfuscation
    host = host.split(":")[0]           # strip port
    return host.strip(".")


def _host_matches(host: str, suffixes: Sequence[str]) -> bool:
    """Suffix match on a DOT BOUNDARY, so `evil-dropbox.com` never matches
    `dropbox.com` and `bucket.s3.us-east-2.amazonaws.com` does match
    `amazonaws.com`."""
    if not host:
        return False
    for suf in suffixes:
        s = suf.lower().strip(".")
        if host == s or host.endswith("." + s):
            return True
    return False


def _is_boilerplate_link(url: str, anchor: str) -> bool:
    host = _host_of(url)
    if _host_matches(host, _BOILERPLATE_LINK_HOSTS):
        return True
    low = url.lower()
    if any(t in low for t in _BOILERPLATE_LINK_PATH_TERMS):
        return True
    if low.startswith("mailto:") or low.startswith("tel:"):
        return True
    return False


def _contains_any(text: str, terms: Sequence[str]) -> bool:
    return any(t in text for t in terms)


def has_lure(text: str) -> bool:
    """True iff the email's ask is 'follow this link to reach a gated resource'.

    Necessary, never sufficient. Requires BOTH a gated OBJECT and an ACCESS verb, so
    "here are my thoughts, see the link" is not a lure and "your invoice is attached"
    (no link verb) is not a lure."""
    t = text.lower()
    return _contains_any(t, _LURE_OBJECT_TERMS) and _contains_any(t, _LURE_VERB_TERMS)


def _brand_claims(text: str) -> list[str]:
    """Brands the body presents as the DELIVERY MECHANISM for this document.

    A bare mention never counts; the brand must sit in a mechanism phrase ("use X",
    "sent via X", "X document"). That is what distinguishes a spoofed product footer
    from a human writing 'I dropped it in Dropbox'."""
    t = text.lower()
    found = []
    for brand in _BRAND_CLAIM_DOMAINS:
        if brand not in t:
            continue
        b = re.escape(brand)
        if any(re.search(p.replace("{b}", b), t) for p in _BRAND_MECHANISM_PATTERNS):
            found.append(brand)
    return found



_CONFUSABLE_MAP = str.maketrans({"0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "9": "g"})


def _base_label(domain: str) -> str:
    """The registrable domain's own name, without its public suffix."""
    return (domain or "").split(".")[0].lower()


def _normalise_label(label: str) -> str:
    """Fold the characters phishers swap to build lookalikes, e.g. 0 for o."""
    return label.translate(_CONFUSABLE_MAP).replace("rn", "m")


def _is_lookalike(other_domain: str, sender_reg_domain: str) -> bool:
    """True when `other_domain` impersonates `sender_reg_domain`.

    A HIGH-PRECISION contradiction, and the one thing that separates a real
    business-email-compromise domain from ordinary delegated sending. A relay
    provider's domain is UNRELATED to the sender's (salesforce.com carrying
    company.example mail, adobesign.com carrying an accountant's e-signature). A lure's
    domain is DELIBERATELY SIMILAR (realvend0r-finance.com for realvendor.com).

    An exact label match on a different public suffix (example.net beside
    example.com) can indicate a separate bounce domain and is
    explicitly NOT a lookalike under this rule."""
    mine = _base_label(sender_reg_domain)
    theirs = _base_label(other_domain)
    if not mine or not theirs or len(mine) < 5:
        return False
    if mine == theirs:
        return False
    n_mine, n_theirs = _normalise_label(mine), _normalise_label(theirs)
    if n_mine == n_theirs:
        # Same name, only confusable characters differ: a pure homoglyph swap.
        return True
    # The sender's name embedded, after folding, inside a longer decorated label
    # ("realvendor" inside "realvend0r-finance") while the raw labels differ.
    return n_mine in n_theirs and mine not in theirs


def assess(
    *,
    body: str,
    subject: str = "",
    sender_reg_domain: str = "",
    links: Sequence[tuple[str, str]] = (),   # (url, anchor_text)
    to_header: str = "",
    recipient_addresses: Sequence[str] = (),
    bcc_delivered: bool = False,
    reply_to_domain: str = "",
    return_path_domain: str = "",
    list_headers: str = "",
    is_first_touch: bool = False,
    owner_participated: bool = False,
    layout_gap_lines: int = 0,
    quoted_thread_present: bool = False,
) -> DeceptionVerdict:
    """Score one email on the TRUST axis. Pure; no I/O, no clock, no network.

    Every argument is a structural fact about the message. None of them is an
    identity, so no verdict here can ever be about WHO sent the mail, only about
    whether the message contradicts itself."""
    text = f"{subject}\n{body}".lower()
    signals: list[str] = []
    evidence: list[str] = []
    score = 0
    # Declared list mail is intentionally delivered through third-party campaign
    # infrastructure. In that envelope, an off-domain CTA, a delegated Return-Path,
    # and a tracking/shortening redirect are EXPECTED properties, not independent
    # contradictions. They must not add up to a phishing verdict by themselves.
    #
    # This is not an allowlist or an authentication bypass. A declared campaign is
    # still quarantined by the high-precision contradictions below, such as a named
    # delivery platform whose link goes elsewhere or a CTA on anonymous hosting.
    declared_list_mail = bool((list_headers or "").strip())

    # ---- Precondition: is this even the shape phishing needs? ----------------
    if not has_lure(text):
        return DeceptionVerdict(False, 0, (), (), "")

    # ---- Pick the call-to-action link out of the message's link set ----------
    real_links = [(u, a) for (u, a) in links if u and not _is_boilerplate_link(u, a)]
    anchored = [
        (u, a) for (u, a) in real_links
        if a and _contains_any(a.lower(), _ACTION_ANCHOR_TERMS)
    ]
    cta_links = anchored or real_links
    cta_hosts = [_host_of(u) for (u, _) in cta_links]
    cta_hosts = [h for h in cta_hosts if h]
    primary_host = cta_hosts[0] if cta_hosts else ""

    def _is_self_hosted(host: str) -> bool:
        """A link back to the sender's own registrable domain is internally
        CONSISTENT and can never be evidence of a lie."""
        return bool(sender_reg_domain) and (
            host == sender_reg_domain or host.endswith("." + sender_reg_domain)
        )

    # ---- D1: claimed delivery brand does not match any link (weight 3) -------
    claims = _brand_claims(text)
    if claims and cta_hosts:
        for brand in claims:
            expected = _BRAND_CLAIM_DOMAINS[brand]
            if not any(_host_matches(h, expected) for h in cta_hosts):
                score += 3
                signals.append("brand-link-divergence")
                evidence.append(
                    f"claims delivery via {brand} but no link resolves to "
                    f"{expected[0]} (goes to {primary_host or 'an unrelated host'})"
                )
                break

    # ---- D2: the CTA is hosted where anyone can publish anonymously (3) ------
    for url, _anchor in cta_links:
        host = _host_of(url)
        if _is_self_hosted(host):
            continue
        if _host_matches(host, _ANONYMOUS_HOSTING_SUFFIXES):
            score += 3
            signals.append("anonymous-hosted-cta")
            evidence.append(
                f"document link is hosted on anonymous file/site hosting ({host}), "
                "not on the sender's or any named platform's own domain"
            )
            if _RAW_OBJECT_PATH_RE.search(url):
                score += 1
                signals.append("raw-object-cta")
                evidence.append("link points at a raw uploaded page/file, not an application route")
            break
        if _host_matches(host, _SHORTENER_SUFFIXES):
            # Redirectors are routine click-tracking infrastructure in declared
            # campaigns. Keep the signal for observability, but make it weak in
            # that structural context; it cannot convict a newsletter alone.
            score += 1 if declared_list_mail else 2
            signals.append("shortened-cta")
            evidence.append(f"document link is hidden behind a URL shortener ({host})")
            break

    # ---- DELEGATED-SENDING INFRASTRUCTURE (D3 + D7), correlated, capped ------
    #
    # AVOID DOUBLE COUNTING. D3 (no link on the sender's own
    # domain) and D7 (Reply-To / Return-Path on another domain) could be scored as two
    # INDEPENDENT contradictions worth 1 + 2 = 3, which is exactly
    # QUARANTINE_THRESHOLD. The pair alone would trigger quarantine with no high-precision
    # signal anywhere. But they are not independent and they are not evidence of a
    # lie: they are the DEFINING shape of ordinary delegated sending. Every
    # transactional relay can exhibit both. Legitimate examples include
    # dashboard digests sent through a reporting platform,
    # notifications with a third-party Return-Path,
    # e-signature notices delivered through a document service,
    # and replies in an existing
    # vendor thread with a separate bounce domain. Beyond
    # noise, a false warning can obscure a genuine signature request. The
    # quarantine branch suppresses task creation, drafting and filing, so a real
    # obligation may be overlooked.
    #
    # THE INVARIANT. Delegated-sending facts are ONE weak family, capped BELOW the
    # threshold, so they can never convict alone. A quarantine now requires at least
    # one high-precision contradiction (D1 brand-link divergence, D2 anonymous
    # hosting, D4 hidden blast, D5 unrequested-request claim, D6 pretext padding).
    # This is category-level and sender-agnostic: no allowlist, no per-vendor entry.
    #
    # RELATIONSHIP OVERRIDE. Prior correspondence is the signal that separates a
    # familiar sender from a stranger, so when Owner has actually participated in a
    # thread with this sender the delegated-infrastructure family is dropped
    # entirely rather than merely capped. It can still be quarantined by any
    # high-precision signal above, so a compromised known mailbox is not waved
    # through.
    infra_score = 0
    established_relationship = bool(owner_participated)

    if (
        not declared_list_mail
        and not established_relationship
        and cta_hosts
        and not any(_is_self_hosted(h) for h in cta_hosts)
    ):
        infra_score += 1
        signals.append("offsite-cta")
        evidence.append(f"no action link belongs to the sender's own domain ({sender_reg_domain or 'unknown'})")

    # ---- D4: 1:1 prose delivered as a hidden blast (weight 2) ---------------
    # Legitimate mass mail DECLARES itself (List-Unsubscribe, List-Id, Precedence).
    # A message written to one person, addressed to nobody, delivered by Bcc, with
    # no list headers at all, is hiding its recipient list.
    to_low = (to_header or "").lower()
    addressed_to_recipient = any(
        addr and addr.lower() in to_low for addr in recipient_addresses
    )
    undisclosed = ("undisclosed-recipient" in to_low) or not to_low.strip()
    if (
        (undisclosed or (bcc_delivered and not addressed_to_recipient))
        and not list_headers.strip()
        and _contains_any(text, _ONE_TO_ONE_PROSE_TERMS)
    ):
        score += 2
        signals.append("hidden-blast")
        evidence.append(
            "written as a personal 1:1 note but delivered by Bcc to undisclosed "
            "recipients with no mailing-list headers (a hidden blast)"
        )

    # ---- D5: asserts a request Owner never made (weight 2) ------------------
    if any(p.search(text) for p in _CLAIMED_PRIOR_REQUEST_PATTERNS):
        if is_first_touch or not owner_participated:
            score += 2
            signals.append("unrequested-request-claim")
            evidence.append(
                "claims Owner requested this, but there is no prior thread with this sender"
            )

    # ---- D6: pretext padding hiding a quoted thread (weight 2) --------------
    # A short generic top-post, dozens of blank lines, then a long genuine quoted
    # conversation. The padding exists solely to push the borrowed context out of
    # the preview so the lure reads as the whole message.
    if layout_gap_lines >= 15 and quoted_thread_present:
        score += 2
        signals.append("pretext-padding")
        evidence.append(
            f"{layout_gap_lines} blank lines pad a short lure above a long quoted "
            "thread, hiding the borrowed context from the preview"
        )

    # ---- D7: replies would go somewhere else (delegated-infra family) ------
    for label, dom in (("Reply-To", reply_to_domain), ("Return-Path", return_path_domain)):
        if declared_list_mail or established_relationship:
            break
        if dom and sender_reg_domain and dom != sender_reg_domain and not dom.endswith("." + sender_reg_domain):
            infra_score += 2
            signals.append("reply-path-divergence")
            evidence.append(f"{label} points to {dom}, not the sender's domain {sender_reg_domain}")
            break

    # ---- D9: a domain built to be mistaken for the sender's (weight 3) ------
    # Unlike the weak family above, impersonation of the sender's OWN name is never
    # a property of legitimate delegated sending. This is what convicts the classic
    # business-email-compromise shape that the capped family deliberately no longer
    # convicts on its own.
    for label, dom in (
        ("Reply-To", reply_to_domain),
        ("Return-Path", return_path_domain),
        ("the action link", primary_host),
    ):
        if dom and _is_lookalike(dom, sender_reg_domain):
            score += 3
            signals.append("lookalike-domain")
            evidence.append(
                f"{label} uses {dom}, a domain built to be mistaken for the "
                f"sender's own {sender_reg_domain}"
            )
            break

    # ---- D8: opaque reference token bolted onto a human subject (weak) ------
    # Also a routine property of transactional relay mail (ticket ids, envelope
    # ids, document references), so it joins the weak family rather than topping
    # it up over the line.
    if _OPAQUE_REF_RE.search(subject or ""):
        infra_score += 1
        signals.append("opaque-reference-token")
        evidence.append("subject carries a bolted-on opaque reference code")

    # The whole weak family contributes strictly less than the quarantine
    # threshold, so it can corroborate a real contradiction but never manufacture
    # one on its own.
    score += min(infra_score, QUARANTINE_THRESHOLD - 1)

    quarantine = score >= QUARANTINE_THRESHOLD
    return DeceptionVerdict(
        quarantine=quarantine,
        score=score,
        signals=tuple(signals),
        evidence=tuple(evidence),
        cta_host=primary_host,
    )


def extract_links(html: str, plain: str) -> list[tuple[str, str]]:
    """(url, anchor_text) pairs from an HTML part plus bare URLs from a text part.

    Lives here rather than in the runner because it is the detector's own input
    contract. `extract_body_for_veto` strips HTML to text and therefore DESTROYS
    every href, which is why the trust axis could not have been built on the
    existing body field: the single most convicting fact about a phishing email is
    where its button actually goes."""
    links: list[tuple[str, str]] = []
    seen: set[str] = set()
    if html:
        for m in re.finditer(
            r"<a\b[^>]*?href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>",
            html, re.I | re.S,
        ):
            url = m.group(1).strip()
            anchor = re.sub(r"<[^>]+>", " ", m.group(2))
            anchor = re.sub(r"\s+", " ", anchor).strip()
            if url and url not in seen:
                seen.add(url)
                links.append((url, anchor))
    if plain:
        for m in re.finditer(r"https?://[^\s<>\"')\]]+", plain):
            url = m.group(0).rstrip(".,;:")
            if url not in seen:
                seen.add(url)
                links.append((url, ""))
    return links


def max_blank_run(text: str) -> int:
    """Longest run of consecutive blank lines. The padding tell for D6.

    Must be measured on the RAW body: the runner's whitespace-collapsed body field
    reduces sixty blank lines to a single space."""
    if not text:
        return 0
    best = run = 0
    for line in text.splitlines():
        if line.strip():
            run = 0
        else:
            run += 1
            best = max(best, run)
    return best


_QUOTED_THREAD_RE = re.compile(
    r"(-{2,}\s*forwarded message\s*-{2,}|^\s*on .{5,80}\bwrote:|^\s*>\s?\w|^\s*from:\s.+@)",
    re.I | re.M,
)


def has_quoted_thread(text: str) -> bool:
    return bool(_QUOTED_THREAD_RE.search(text or ""))
