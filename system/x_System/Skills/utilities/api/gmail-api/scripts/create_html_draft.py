#!/usr/bin/env python3
"""Create or update a Gmail draft as multipart/alternative (HTML + plain text).

CLI:
    python3 create_html_draft.py --account work --from <work-address> \\
        --to a@b,c@d --cc e@f --subject "S" --body-file /tmp/body.txt \\
        [--draft-id r-12345]

In-thread reply (DEFAULT for any response to an existing conversation):
    python3 create_html_draft.py --account work --from <work-address> \\
        --to a@b --subject "Re: S" --body-file /tmp/body.txt \\
        --thread-id <gmail_thread_id> \\
        --in-reply-to-message-id <gmail_message_id_being_replied_to> \\
        [--source-account work]

    Passing --thread-id + --in-reply-to-message-id stitches the draft INTO the
    existing Gmail thread: it sets the API threadId AND resolves the original
    RFC Message-ID so In-Reply-To / References headers are present. This is the
    required default when replying to someone. Only omit them for genuinely new
    outreach that has no prior thread. See `x_System/Skills/comms/email/SKILL.md`
    "Reply In-Thread By Default".

Body file: paragraphs separated by blank lines. A line containing only `--`
marks the signature. Rationale for the MIME structure is in
`x_System/Skills/comms/email/SKILL.md`.
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../../../.."))      # this folder, wherever it is

import argparse
import base64
import html as html_lib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# The wording checks belong to the operator-style pack. When it is off, they find nothing and the draft is still saved.
import types as _types
_style = Path(__file__).resolve().parents[4] / "comms/outbound-consistency/scripts"
for _name in ("email_qa_gate", "price_agreement_guard", "placement_price_policy"):
    if not (_style / f"{_name}.py").is_file():
        _off = _types.ModuleType(_name)
        _off.__getattr__ = lambda _attr: (lambda *_a, **_k: [])
        sys.modules[_name] = _off
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import charset as email_charset


# Force quoted-printable encoding for both text parts. Default for utf-8 in
# email lib is base64 which works but quoted-printable is more readable and
# survives Gmail's compose-and-edit roundtrip more cleanly.
_QP_CHARSET = email_charset.Charset("utf-8")
_QP_CHARSET.body_encoding = email_charset.QP


# Strict guard: any single \n inside a paragraph block is a defect.
def assert_no_midparagraph_newlines(blocks):
    """Raise if any paragraph block contains a \\n. Bullet blocks are exempt."""
    for i, b in enumerate(blocks):
        if isinstance(b, dict):
            if b.get("type") == "paragraph" and "\n" in b.get("text", ""):
                raise ValueError(
                    f"Paragraph {i} contains a newline. "
                    f"Paragraphs must be single physical lines. "
                    f"Offending text: {b['text']!r}"
                )
        else:
            # Legacy string paragraph
            if "\n" in b:
                raise ValueError(
                    f"Paragraph {i} contains a newline. "
                    f"Paragraphs must be single physical lines. "
                    f"Offending text: {b!r}"
                )


def assert_no_em_dashes(*texts):
    """Only for an owner who turned the operator-style pack on. Otherwise their punctuation is their own."""
    if "operator-style" not in _owner.packs():
        return
    for t in texts:
        if t and "\u2014" in t:
            raise ValueError(f"Em dash detected in: {t[:80]!r}")


def _normalize_block(b):
    """Accept legacy string paragraphs. Return a dict block."""
    if isinstance(b, dict):
        return b
    return {"type": "paragraph", "text": b}


def blocks_to_text(blocks):
    """Plain text of body blocks (extracting values, not keys, from dict blocks)."""
    out = []
    for b in blocks:
        b = _normalize_block(b)
        if b["type"] == "paragraph":
            out.append(b.get("text", ""))
        else:
            out.append("\n".join(b.get("items", [])))
    return "\n\n".join(out)


def _flat_text_for_em_dash_check(blocks, signature_block):
    parts = []
    for b in blocks:
        b = _normalize_block(b)
        if b["type"] == "paragraph":
            parts.append(b.get("text", ""))
        elif b["type"] in ("bullets", "lines"):
            parts.extend(b.get("items", []))
    if signature_block:
        parts.append(signature_block)
    return parts


# --- Typography + linkification ----------------------------------------------
# Rule: a URL in prose is never padded with a space to protect it from the
# sentence's punctuation. The HTML part emits a real <a href> whose href stops
# before the trailing punctuation, so the period sits outside the link in every
# client and no defensive space is needed.

_URL_RE = re.compile(r'(?<![\w@.])((?:https?://|www\.)[^\s<>"\']+)')
_TRAILING_PUNCT = '.,;:!?'


# Set by --exact-text: the text was already approved, so nothing in it may change.
EXACT_TEXT = False


def fix_typography(text):
    """Normalize spacing and punctuation for consistent formatting.

    Collapses runs of spaces, removes a space before sentence punctuation
    (including the space-before-period after a URL), and removes stray spaces
    just inside brackets.
    """
    if not text or EXACT_TEXT or "operator-style" not in _owner.packs():      # spacing rules differ by language
        return text
    text = re.sub(r'[ \t]{2,}', ' ', text)
    # Not before a smiley: "see you soon :)" became "see you soon:)".
    text = re.sub(r' +(?![:;]-?[)(DP](?:\W|$))([.,;:!?])', r'\1', text)
    text = re.sub(r'([(\[]) +', r'\1', text)
    text = re.sub(r' +([)\]])', r'\1', text)
    return text


def _split_trailing_punct(url):
    """Return (href_url, trailing) with sentence punctuation moved out of the URL."""
    trailing = ''
    while url and url[-1] in _TRAILING_PUNCT:
        trailing = url[-1] + trailing
        url = url[:-1]
    # Balance a closing paren that is part of the sentence, not the URL.
    while url.endswith(')') and url.count(')') > url.count('('):
        trailing = ')' + trailing
        url = url[:-1]
    return url, trailing


def escape_and_linkify(text):
    """HTML-escape text and turn bare URLs into real anchors."""
    out = []
    pos = 0
    for m in _URL_RE.finditer(text):
        out.append(html_lib.escape(text[pos:m.start()]))
        url, trailing = _split_trailing_punct(m.group(1))
        href = url if url.startswith('http') else 'https://' + url
        out.append(
            '<a href="%s">%s</a>' % (html_lib.escape(href, quote=True),
                                     html_lib.escape(url))
        )
        out.append(html_lib.escape(trailing))
        pos = m.end()
    out.append(html_lib.escape(text[pos:]))
    return ''.join(out)


# The owner's signature: name and signature_title in x_System/Assistant/owner.yaml. Nothing else is ever added.
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner
GMAIL_SIG_COMPANY_LINE = _owner.get("signature_title") or ""      # your title line (owner.yaml); blank adds none
GMAIL_SIG_LINKS = [
    # ("Your company", "https://your-site.example/"),      add your own links here; with none, your title line stays as it is
]


def _names():
    """The owner's full name and first name, lower case, for spotting a sign-off that is already there."""
    full = (_owner.get("name") or "").strip()
    return {full.lower(), full.split(" ")[0].lower()} - {""}


def owner_signature(signature, blocks=()):
    """Close a draft that has no `--` signature with the owner's own name and title. Lines already there are not repeated."""
    lines = [ln.strip() for ln in (signature or "").split("\n") if ln.strip()]
    last = _normalize_block(blocks[-1]).get("text", "").strip() if blocks else ""
    signed = any(ln.lower() in _names() for ln in lines) or last.lower() in _names()
    out = (signature or "").rstrip("\n")
    if _owner.get("name") and not signed:
        out = (out + "\n" if out else "") + _owner.get("name")
    if GMAIL_SIG_COMPANY_LINE and GMAIL_SIG_COMPANY_LINE not in lines:
        out = (out + "\n" if out else "") + GMAIL_SIG_COMPANY_LINE
    return out or None


def _gmail_sig_line_html(line):
    if GMAIL_SIG_LINKS and line.strip() == GMAIL_SIG_COMPANY_LINE:
        return " | ".join(
            f'<a href="{url}" target="_blank">{html_lib.escape(name)}</a>'
            for name, url in GMAIL_SIG_LINKS
        )
    return html_lib.escape(line)


def build_html_body(paragraphs, signature_block=None):
    """Wrap paragraphs in <p>, bullet blocks in <ul><li>. Signature in <p> with <br>.

    HTML escapes are applied. No <br> inside paragraphs.
    """
    blocks = paragraphs
    assert_no_midparagraph_newlines(blocks)
    assert_no_em_dashes(*_flat_text_for_em_dash_check(blocks, signature_block))

    parts = []
    for b in blocks:
        b = _normalize_block(b)
        if b["type"] == "paragraph":
            text = b.get("text", "").strip()
            if not text:
                continue
            parts.append(f"<p>{escape_and_linkify(fix_typography(text))}</p>")
        elif b["type"] == "bullets":
            items = [it.strip() for it in b.get("items", []) if it.strip()]
            if not items:
                continue
            li = "".join(f"<li>{escape_and_linkify(fix_typography(it))}</li>" for it in items)
            parts.append(f"<ul>{li}</ul>")
        elif b["type"] == "lines":
            # Link block (P0): lead-in line, then the link
            # directly under it with a line break, no blank line between them.
            items = [it.strip() for it in b.get("items", []) if it.strip()]
            if items:
                parts.append("<p>" + "<br>".join(escape_and_linkify(fix_typography(it)) for it in items) + "</p>")

    if signature_block:
        sig_html = "<br>".join(
            _gmail_sig_line_html(line) for line in signature_block.split("\n")
        )
        parts.append(f"<p>{sig_html}</p>")

    return (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"></head><body>"
        + "".join(parts)
        + "</body></html>"
    )


def build_plain_body(paragraphs, signature_block=None):
    """Plain-text counterpart. Paragraphs become single lines. Bullet blocks become

    one '- item' line per item, joined by single newlines, with blank lines
    between blocks. Quoted-printable encoding soft-wraps long lines at 76 chars
    so recipients reassemble cleanly.
    """
    blocks = paragraphs
    assert_no_midparagraph_newlines(blocks)
    assert_no_em_dashes(*_flat_text_for_em_dash_check(blocks, signature_block))

    rendered = []
    for b in blocks:
        b = _normalize_block(b)
        if b["type"] == "paragraph":
            text = fix_typography(b.get("text", "").strip())
            if text:
                rendered.append(text)
        elif b["type"] == "bullets":
            items = [fix_typography(it.strip()) for it in b.get("items", []) if it.strip()]
            if items:
                rendered.append("\n".join(f"- {it}" for it in items))
        elif b["type"] == "lines":
            items = [fix_typography(it.strip()) for it in b.get("items", []) if it.strip()]
            if items:
                rendered.append("\n".join(items))

    body = "\n\n".join(rendered)
    if signature_block:
        body = body + "\n\n" + signature_block.rstrip("\n")
    return body


# A draft that says a file is attached must carry one. Without this, the owner sends it and the file is missing.
_ATTACH_CLAIM_RE = re.compile(
    r"\b(attached|attaching|attachments?|enclosed|enclosing|ci-joint(?:e|s|es)?|pi[èe]ces? jointes?|en annexe)\b", re.IGNORECASE)


def attachment_claim_gate(body_text, attachments):
    """Return an error string when the body claims an attachment but none is
    supplied, or when a supplied attachment is missing or empty. None if OK."""
    for path in attachments or []:
        fp = Path(path)
        if not fp.is_file():
            return f"attachment not found: {path}"
        if fp.stat().st_size == 0:
            return f"attachment is empty: {path}"
    if not attachments:
        m = _ATTACH_CLAIM_RE.search(body_text or "")
        if m:
            return (f"body says '{m.group(0)}' but no --attachment was given. "
                    "Pass --attachment <file> so the draft carries the file, or "
                    "remove the attachment wording.")
    return None


def attachment_keys(attachments):
    """(what a file holds that looks like a key, what could not be searched). Never the value itself."""
    if not attachments:
        return "", ""
    try:
        import secret_scan
        found, unread = secret_scan.scan_items(secret_scan.read_paths([str(p) for p in attachments]))
    except Exception as exc:  # not searched is said, never taken for clean
        return "", f"the search did not run ({type(exc).__name__})"
    return ", ".join(sorted({f"{f['file']}: {f['kind']}" for f in found})), "; ".join(unread)


def attach_files(msg, attachments):
    """Wrap a multipart/alternative message in multipart/mixed carrying files."""
    if not attachments:
        return msg
    import mimetypes
    from email.mime.base import MIMEBase
    from email import encoders
    mixed = MIMEMultipart("mixed")
    for key in ("From", "To", "Cc", "Bcc", "Subject", "In-Reply-To", "References"):
        if msg[key]:
            mixed[key] = msg[key]
            del msg[key]
    mixed.attach(msg)
    for path in attachments:
        fp = Path(path)
        ctype, _ = mimetypes.guess_type(fp.name)
        maintype, subtype = (ctype or "application/octet-stream").split("/", 1)
        part = MIMEBase(maintype, subtype)
        part.set_payload(fp.read_bytes())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", "attachment", filename=fp.name)
        mixed.attach(part)
    return mixed


def build_message(from_addr, to, subject, paragraphs, cc=None, bcc=None,
                  signature_block=None, in_reply_to=None, references=None):
    """Build a multipart/alternative message ready for Gmail API.

    Returns an email.message.Message object whose `as_bytes()` can be base64
    URL-safe encoded and submitted as `raw` to drafts.create / drafts.update /
    messages.send.
    """
    html_body = build_html_body(paragraphs, signature_block=signature_block)
    plain_body = build_plain_body(paragraphs, signature_block=signature_block)

    def _addrs(value):
        """Accept a list/tuple of addresses OR a single comma separated string.

        Guard: ", ".join("person@example.com") joins the STRING CHARACTER
        BY CHARACTER and produces a mangled To header, which Gmail rejects with
        an opaque operation error. Callers passing a bare string used to hit
        that silently.
        """
        from email.utils import formataddr, getaddresses
        value = [value] if isinstance(value, str) else [str(v) for v in value]
        pairs = getaddresses(value)
        if all("@" in addr for _, addr in pairs):
            # Only the name is encoded, so an accent never makes the address unreadable.
            return ", ".join(formataddr(pair) for pair in pairs)
        return ", ".join(part.strip() for v in value for part in v.split(",") if part.strip())

    msg = MIMEMultipart("alternative")
    msg["From"] = from_addr
    msg["To"] = _addrs(to)
    if cc:
        msg["Cc"] = _addrs(cc)
    if bcc:
        msg["Bcc"] = _addrs(bcc)
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = references or in_reply_to

    plain_part = _build_qp_text_part(plain_body, "plain")
    html_part = _build_qp_text_part(html_body, "html")

    msg.attach(plain_part)
    msg.attach(html_part)
    return msg


def _build_qp_text_part(body_text, subtype):
    """Build a text/<subtype> part with quoted-printable Content-Transfer-Encoding.

    Pure-ASCII bodies default to 7bit which permits MTAs to hard-wrap at 78
    chars. We force quoted-printable so SMTP soft-wraps with `=` and recipients
    reassemble the original lines.
    """
    import quopri
    from email.message import Message

    part = Message()
    part["Content-Type"] = f"text/{subtype}; charset=\"utf-8\""
    part["Content-Transfer-Encoding"] = "quoted-printable"
    encoded = quopri.encodestring(body_text.encode("utf-8"), quotetabs=False).decode("ascii")
    part.set_payload(encoded)
    return part


_GWS_ACCT = str(Path(__file__).resolve().parents[5] / "Scripts" / "gws-acct")


_RFC_MSGID_RE = re.compile(r"^<?[^<>\s@]+@[^<>\s@]+>?$")


def _as_rfc_message_id(value):
    """If value is already an RFC 2822 Message-ID (has an @, the form a Gmail API
    id never takes), return it angle-bracketed, else "". A caller that passes the
    header value itself needs no messages.get (passing an address or Message-ID
    like person@example.com causes messages.get to reject it as
    google_request_invalid and the draft lost its In-Reply-To)."""
    v = (value or "").strip()
    if "@" not in v or not _RFC_MSGID_RE.match(v):
        return ""
    v = v.strip("<>")
    return f"<{v}>"


def resolve_rfc_message_id(source_account, gmail_message_id):
    """Resolve the RFC 2822 Message-ID header for a Gmail message.

    Returns (message_id_header, error_detail). The header is the angle-bracketed
    `<person@example.com>` string used for In-Reply-To / References so the reply
    threads on the recipient's side, not just Owner's. source_account is the
    mailbox that HOLDS the original message being replied to.

    NOTE: do not pass metadataHeaders. The gws CLI strips all headers when
    metadataHeaders is supplied, so the lookup silently returns nothing and
    threading breaks. Request format=metadata (all headers) and filter here.
    Mirrors send_with_gate._get_message_id_header.
    """
    direct = _as_rfc_message_id(gmail_message_id)
    if direct:
        return direct, ""
    if source_account not in ("work", "personal"):
        return "", f"unknown source account '{source_account}'"
    cmd = [
        _GWS_ACCT, source_account, "gmail", "users", "messages", "get",
        "--params", json.dumps({
            "userId": "me",
            "id": gmail_message_id,
            "format": "metadata",
        }),
    ]
    # Bounded with a timeout and retried so reads cannot hang indefinitely.
    result = None
    for _attempt in range(1, 4):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired:
            result = subprocess.CompletedProcess(cmd, 124, "", "gws get timed out after 90s")
        if result.returncode == 0:
            break
        if _attempt < 3:
            _gws_sleep(3 * _attempt)
    if result.returncode != 0:
        stderr = (result.stderr or "").strip().splitlines()
        tail = stderr[-1] if stderr else f"exit {result.returncode}"
        return "", f"gws get returned non-zero: {tail}"
    try:
        stdout = result.stdout
        if stdout.startswith("Using keyring"):
            stdout = "\n".join(stdout.split("\n")[1:])
        data = json.loads(stdout)
        for h in data.get("payload", {}).get("headers", []):
            if h["name"].lower() == "message-id":
                return h["value"], ""
        return "", "no Message-ID header in payload (wrong mailbox?)"
    except json.JSONDecodeError as exc:
        return "", f"could not parse gws response: {exc}"
    except Exception as exc:
        return "", f"unexpected error: {exc}"


_GWS_READ_ATTEMPTS = int(os.environ.get("CREATE_DRAFT_GWS_READ_ATTEMPTS", "3"))
_gws_sleep = time.sleep  # patched in tests


def _gws_json(account, args, timeout=90):
    """Run a gws gmail users READ call for an account, return parsed JSON or None.

    Retried with backoff so a transient credential
    or network blip does not cause the in-thread rule to fail closed
    when reading prior history. Every caller is a read (list/get),
    so a retry is safe. Still returns None after the last attempt, and callers
    still fail closed.
    """
    if account not in ("work", "personal"):
        return None
    for attempt in range(1, _GWS_READ_ATTEMPTS + 1):
        try:
            result = subprocess.run([_GWS_ACCT, account, "gmail", "users"] + args,
                                    capture_output=True, text=True, timeout=timeout)
            out = result.stdout or ""
            start = out.find("{")
            if result.returncode == 0 and start >= 0:
                return json.loads(out[start:])
        except Exception:
            pass
        if attempt < _GWS_READ_ATTEMPTS:
            _gws_sleep(3 * attempt)
    return None


def _plain_text_of(msg_payload):
    """Best-effort plain text of a full-format Gmail message payload."""
    def walk(part):
        try:
            if part.get("mimeType", "").startswith("text/plain") and part.get("body", {}).get("data"):
                return base64.urlsafe_b64decode(part["body"]["data"] + "==").decode("utf-8", "ignore")
            for sp in part.get("parts") or []:
                t = walk(sp)
                if t:
                    return t
            if part.get("body", {}).get("data"):
                return base64.urlsafe_b64decode(part["body"]["data"] + "==").decode("utf-8", "ignore")
        except Exception:
            pass
        return ""
    return walk(msg_payload or {})


_FOUNDER_INTRO_PATTERNS = (
    r"\bmy name is\b",
    r"\bi(?:'?m| am) (?:the|a|one of the) (?:co-?)?(?:founders?|owners?|ceo|managing director)\b",
    r"\blet me introduce myself\b",
)

_KNOWN_RELATIONSHIP_MARKERS = (
    "do not reintroduce",
    "already knows",
)


def research_brief_gate(body_text, brief_file):
    """YOURPRODUCT OUTREACH RESEARCH BRIEF GATE (P0).

    Rule: If the sender already knows a recipient from an existing group,
    they already know who the sender is. Do not repeat background
    they already know; research each recipient thoroughly
    before drafting the email.

    If --relationship-brief is passed, read it. When the brief marks the
    relationship as already known (contains one of _KNOWN_RELATIONSHIP_MARKERS,
    e.g. "do not reintroduce"), refuse any draft body whose text matches a
    founder-intro pattern (re-explaining who Owner is to someone who already
    knows). Returns "" to proceed, else a refusal string.
    """
    if not brief_file:
        return ""
    import os
    if not os.path.exists(brief_file):
        return f"--relationship-brief points to a missing file: {brief_file}. FAIL CLOSED."
    brief_text = open(brief_file, encoding="utf-8").read().lower()
    known = any(marker in brief_text for marker in _KNOWN_RELATIONSHIP_MARKERS)
    if not known:
        return ""
    body_lower = (body_text or "").lower()
    for pat in _FOUNDER_INTRO_PATTERNS:
        if re.search(pat, body_lower):
            return (
                f"FOUNDER-INTRO BLOCKED: the brief at {brief_file} says this recipient "
                "already knows the owner, but the draft body "
                "re-explains it anyway. Cut the intro; open with something specific and "
                "current to them instead."
            )
    return ""


def predraft_history_gate(account, to_addrs, thread_id, body_text,
                           new_thread_confirmed=False):
    """PRE-DRAFT THREAD HISTORY GATE (P0, universal enforcement).

    Never create a draft without reading the prior history with the recipient.
    Canonical rule: x_System/Skills/comms/outbound-consistency/SKILL.md section 2e.
    Example failure mode: several recipients received the same follow-up
    twice because per-message pipelines drafted without reading the thread.

    Returns "" when the draft may proceed, otherwise a human-readable refusal.
    FAIL CLOSED: if history cannot be read, the draft is refused (use
    --allow-duplicate-history only for a deliberate, human-approved exception).

    Checks, per recipient:
      1. Duplicate content: last 60d of Sent to that recipient (this account),
         plain-text similarity >= 0.70 against the new body = refuse.
      2. Newsletter/bulk thread: when replying into a thread, the latest inbound
         message must not carry List-Unsubscribe or Precedence bulk/list;
         broadcasts never get templated replies.
      3. Unthreaded reply to a known contact (P0, reply in-thread
         by default): if no --thread-id was passed, and this recipient has ANY
         prior non-bulk mail (sent OR received, any age) with this account,
         refuse. A "cold new outreach" draft with no thread-id to someone we
         have already exchanged real mail with is exactly the defect class
         that produced unthreaded outreach drafts to existing contacts
         (where prior context existed in another thread) reaching Owner for
         review with no idea who the person was or why the email existed.
         Pass --new-thread-confirmed only when a human has verified there is
         genuinely no relevant prior thread to reply into (e.g. the only prior
         mail is an unrelated calendar invite or newsletter).
    """
    import difflib
    new_norm = re.sub(r"\s+", " ", (body_text or "")).strip().lower()
    if not new_norm:
        return "empty body, nothing to compare; refusing (fail closed)"

    self_addrs = set(_SELF_ADDRS)
    for addr in to_addrs or []:
        a = addr.strip().lower()
        m = re.search(r"[\w.+'&=-]+@[\w.-]+", a)
        if not m:
            continue
        a = m.group(0)
        if a in self_addrs:
            continue
        listing = _gws_json(account, ["messages", "list", "--params",
                                     json.dumps({"userId": "me",
                                                 "q": f"in:sent to:{a} newer_than:60d",
                                                 "maxResults": 5})])
        if listing is None:
            return (f"could not read Sent history for {a}; FAIL CLOSED, no draft "
                    "without reading the prior history (retry, or pass "
                    "--allow-duplicate-history for a deliberate exception)")
        for ref in listing.get("messages", [])[:5]:
            full = _gws_json(account, ["messages", "get", "--params",
                                       json.dumps({"userId": "me", "id": ref["id"],
                                                   "format": "full"})])
            if full is None:
                return (f"could not read a prior sent message to {a}; FAIL CLOSED, "
                        "no draft without reading the prior history")
            prior = re.sub(r"\s+", " ", _plain_text_of(full.get("payload"))).strip().lower()
            if not prior:
                continue
            ratio = difflib.SequenceMatcher(None, new_norm[:6000], prior[:6000]).ratio()
            if ratio >= 0.70:
                return (f"DUPLICATE BLOCKED: this draft is {ratio:.0%} similar to a message "
                        f"already SENT to {a} (gmail id {ref['id']}). It never makes sense "
                        "to send the same message twice. Read the thread and write a reply "
                        "that responds to what they actually said, or pass "
                        "--allow-duplicate-history only if Owner explicitly approved a resend.")

    if thread_id:
        th = _gws_json(account, ["threads", "get", "--params",
                                 json.dumps({"userId": "me", "id": thread_id,
                                             "format": "metadata"})])
        if th is None:
            return ("could not read the thread before drafting; FAIL CLOSED, no draft "
                    "without reading the thread (retry, or --allow-duplicate-history "
                    "for a deliberate exception)")
        inbound = [m for m in th.get("messages", [])
                   if "SENT" not in (m.get("labelIds") or [])
                   and "DRAFT" not in (m.get("labelIds") or [])]
        human_from_recipient = False
        for _m in inbound:
            _h = {h["name"]: h["value"] for h in _m.get("payload", {}).get("headers", [])}
            for _a in _addr_list(to_addrs):
                if _a in _addr_list(_h.get("From", "")) and not is_bulk_or_calendar(_h):
                    human_from_recipient = True
        if inbound and not human_from_recipient:
            hdrs = {h["name"].lower(): h["value"]
                    for h in inbound[-1].get("payload", {}).get("headers", [])}
            if hdrs.get("list-unsubscribe") or hdrs.get("precedence", "").lower() in ("bulk", "list"):
                return ("BULK/NEWSLETTER THREAD BLOCKED: the latest inbound message in this "
                        "thread carries List-Unsubscribe or Precedence bulk/list. It is a "
                        "broadcast, not a person writing to Owner; broadcasts never get "
                        "replies from a pipeline. Pass --allow-duplicate-history only for a "
                        "deliberate, human-approved exception.")
    # Unthreaded-reply enforcement is handled by thread_reply_guard() (hard rule).
    return ""


# --- Hard rule: replies are always nested in the original thread -------------
# Hard rule: every reply to a contact must be nested in
# the original thread. If the recipient has a real 1:1 exchange with this
# mailbox in the last 12 months (they emailed us, or we emailed them directly),
# the draft or send MUST carry that thread's threadId and the In-Reply-To /
# References of its last message. The only escape is an explicit, documented
# --new-thread-reason (for example a genuinely new topic Owner asked for).
_CAL_SUBJECT_RE = re.compile(
    r"^(invitation|updated invitation|accepted|declined|tentatively accepted|"
    r"canceled event|cancelled event|new event)\b", re.IGNORECASE)
# & and = are allowed (e.g., Substack reply addresses contain them; truncating an
# address would run checks on the wrong recipient).
_EMAIL_RE = re.compile(r"[\w.+'&=-]+@[\w-]+(?:\.[\w-]+)+")
def _load_self_addrs():
    """The owner's own addresses: work_email and personal_email in owner.yaml, plus any extra ones in the
    HARNESS_SELF_ADDRS setting or ~/.config/harness/self_addrs.txt (one per line)."""
    addrs = {a.strip().lower() for a in (_owner.get("work_email"), _owner.get("personal_email")) if a and "@" in a}
    for a in os.environ.get("HARNESS_SELF_ADDRS", "").split(","):
        if a.strip():
            addrs.add(a.strip().lower())
    path = os.path.expanduser("~/.config/harness/self_addrs.txt")
    try:
        with open(path) as fh:
            for line in fh:
                if "@" in line:
                    addrs.add(line.strip().lower())
    except OSError:
        pass
    return addrs


_SELF_ADDRS = _load_self_addrs()


def _addr_list(value):
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        value = ",".join(value)
    return [a.lower() for a in _EMAIL_RE.findall(value)]


def is_bulk_or_calendar(headers):
    """True for broadcasts and calendar notices, which never define a thread."""
    h = {k.lower(): v for k, v in headers.items()}
    if h.get("list-unsubscribe") or h.get("precedence", "").lower() in ("bulk", "list", "junk"):
        return True
    if _CAL_SUBJECT_RE.match(h.get("subject", "").strip()):
        return True
    return False


def is_direct_exchange(headers, addr):
    """A real 1:1 exchange: the recipient wrote to us, or we wrote to them in To (not group mail)."""
    if is_bulk_or_calendar(headers):
        return False
    h = {k.lower(): v for k, v in headers.items()}
    frm = _addr_list(h.get("from", ""))
    to = _addr_list(h.get("to", ""))
    everyone = set(frm + to + _addr_list(h.get("cc", "")))
    # Group mail (2+ other people besides us and them) is not a 1:1 thread to
    # nest into: per outbound-consistency 2f the reply starts a new 1:1 thread
    # that names the group.
    if len(everyone - _SELF_ADDRS - {addr}) >= 2:
        return False
    if addr in frm:
        return True
    if any(a in _SELF_ADDRS for a in frm) and addr in to:
        return True
    return False


def find_direct_threads(account, addr, lister=None):
    """Return thread ids (newest first) holding a direct exchange with addr in the last 12 months.

    Returns None when history cannot be read (callers fail closed).
    """
    lister = lister or _gws_json
    listing = lister(account, ["messages", "list", "--params", json.dumps({
        "userId": "me", "q": f"(from:{addr} OR to:{addr}) newer_than:1y -in:drafts -in:chats",
        "maxResults": 25})])
    if listing is None:
        return None
    threads = []
    for ref in listing.get("messages", []):
        if ref.get("threadId") in threads:
            continue
        full = lister(account, ["messages", "get", "--params", json.dumps({
            "userId": "me", "id": ref["id"], "format": "metadata"})])
        if full is None:
            return None
        hdrs = {x["name"]: x["value"] for x in full.get("payload", {}).get("headers", [])}
        if is_direct_exchange(hdrs, addr):
            threads.append(ref.get("threadId"))
    return threads


def addr_wrote_in_thread(account, thread_id, addr, lister=None):
    """True when addr sent a message in thread_id (group threads included).

    Replying in the thread the recipient wrote in IS nesting in the original
    thread, even when it is group mail and the recipient also has an unrelated
    1:1 thread with us (e.g. a contact's reply in a
    group thread was once flagged because they also had a separate 1:1 thread with us).
    Unreadable history returns False, so the guard still fails closed.
    """
    if not thread_id:
        return False
    lister = lister or _gws_json
    full = lister(account, ["threads", "get", "--params", json.dumps({
        "userId": "me", "id": thread_id, "format": "metadata"})])
    if not full:
        return False
    for msg in full.get("messages", []):
        hdrs = {x["name"].lower(): x["value"] for x in msg.get("payload", {}).get("headers", [])}
        if addr in _addr_list(hdrs.get("from", "")):
            return True
    return False


def thread_reply_guard(account, to_addrs, thread_id, in_reply_to_message_id,
                       new_thread_reason="", lister=None):
    """Enforce the in-thread hard rule. Returns "" to proceed, else a refusal."""
    if new_thread_reason and new_thread_reason.strip():
        return ""
    for addr in _addr_list(to_addrs):
        if addr in _SELF_ADDRS:
            continue
        threads = find_direct_threads(account, addr, lister=lister)
        if threads is None:
            return (f"could not read prior history with {addr}; FAIL CLOSED. Retry, or pass "
                    "--new-thread-reason if Owner asked for a genuinely new thread.")
        if not threads:
            continue
        if not thread_id:
            return (f"UNTHREADED REPLY BLOCKED (hard rule): {addr} has a direct exchange with this "
                    f"mailbox in the last 12 months (thread {threads[0]}). Replies are always nested "
                    "in the original thread: pass --thread-id and --in-reply-to-message-id for that "
                    "thread, or --new-thread-reason '<why Owner wants a new thread>'.")
        if thread_id not in threads and not addr_wrote_in_thread(account, thread_id, addr, lister=lister):
            return (f"WRONG THREAD BLOCKED (hard rule): --thread-id {thread_id} holds no direct "
                    f"exchange with {addr}, but thread {threads[0]} does. Reply in that thread, or "
                    "pass --new-thread-reason.")
        if not in_reply_to_message_id:
            return ("IN-REPLY-TO MISSING (hard rule): a reply in an existing thread must pass "
                    "--in-reply-to-message-id (the last message) so In-Reply-To and References "
                    "are set and it nests on the recipient's side too.")
    return ""


def create_or_update_draft(account, msg, draft_id=None, thread_id=None):
    """Create or update a Gmail draft via gws CLI."""
    if account not in ("work", "personal"):
        raise ValueError(f"unknown account: {account}")

    raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii").rstrip("=")
    # Too long for one command argument: upload it over HTTPS instead.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import gmail_upload
    if gmail_upload.too_big_for_gws(raw_b64):
        result = gmail_upload.upload("update" if draft_id else "create", account, msg.as_bytes(),
                                     thread_id=thread_id or "", draft_id=draft_id or "")
        if result.returncode:
            print(f"ERROR: Gmail draft write failed: {result.stderr}", file=sys.stderr)
        return result
    body = {"message": {"raw": raw_b64}}
    if thread_id:
        body["message"]["threadId"] = thread_id

    if draft_id:
        body["id"] = draft_id
        cmd = [
            _GWS_ACCT, account, "gmail", "users", "drafts", "update",
            "--params", json.dumps({"userId": "me", "id": draft_id}),
            "--json", json.dumps(body),
            "--format", "json",
        ]
    else:
        cmd = [
            _GWS_ACCT, account, "gmail", "users", "drafts", "create",
            "--params", json.dumps({"userId": "me"}),
            "--json", json.dumps(body),
            "--format", "json",
        ]

    return subprocess.run(cmd, capture_output=True, text=True)



def _bare_url(text):
    m = _URL_RE.fullmatch(text.strip())
    return bool(m)


def isolate_links(text):
    """Lay out a paragraph that carries two or more links the way Owner does.

    P0: each link gets a short
    lead-in line ending in a colon with the bare link DIRECTLY under it (a line
    break, no blank line), and a blank line between one lead-in/link pair and
    the next. Never inline several links in one sentence (squished), and never
    put a blank line between a lead-in and its link (too much space).

    Returns a list of blocks: prose before the first link's sentence as a
    paragraph, then one {"type": "lines", "items": [lead_in, url]} block per
    link, then any trailing prose. A paragraph with 0 or 1 URL is returned as a
    single paragraph block unchanged.
    """
    matches = list(_URL_RE.finditer(text))
    if len(matches) < 2:
        return [{"type": "paragraph", "text": text}]
    out = []
    first = matches[0].start()
    cut = max(text.rfind(". ", 0, first), text.rfind("? ", 0, first), text.rfind("! ", 0, first))
    if cut >= 0:
        lead = text[:cut + 1].strip()
        if lead:
            out.append({"type": "paragraph", "text": lead})
        pos = cut + 2
    else:
        pos = 0
    for m in matches:
        url, _trail = _split_trailing_punct(m.group(1))
        intro = text[pos:m.start()]
        intro = re.sub(r"^[\s,.;]+", "", intro)
        intro = re.sub(r"^(and|or)\s+", "", intro, flags=re.IGNORECASE).strip()
        items = []
        if intro:
            intro = intro[0].upper() + intro[1:]
            intro = intro.rstrip(" ,;")
            if not intro.endswith(":"):
                intro += ":"
            items.append(intro)
        items.append(url)
        out.append({"type": "lines", "items": items})
        pos = m.start() + len(url)
    tail = re.sub(r"^[\s,.;:!?]+", "", text[pos:]).strip()
    if tail:
        out.append({"type": "paragraph", "text": tail[0].upper() + tail[1:]})
    return out


def _merge_leadin_link_pairs(blocks):
    """Join 'Lead-in:' paragraph + bare-URL paragraph into one lines block."""
    out = []
    for b in blocks:
        if (out and b.get("type") == "paragraph" and _bare_url(b["text"])
                and out[-1].get("type") == "paragraph"
                and out[-1]["text"].rstrip().endswith(":")
                and not _URL_RE.search(out[-1]["text"])):
            prev = out.pop()
            out.append({"type": "lines", "items": [prev["text"].strip(), b["text"].strip()]})
        else:
            out.append(b)
    return out


def split_body_file(text):
    """Split a plain text file into (blocks, signature_block).

    Blocks are dicts: {"type": "paragraph", "text": ...} or {"type": "bullets",
    "items": [...]}. A block where every non-empty line begins with "- " or
    "* " is treated as a bullet list and rendered as <ul><li>. Otherwise the
    block becomes a single-line paragraph (internal whitespace collapsed).

    A closing sign-off block ("Thanks,\\nOwner" or similar) immediately before
    the signature separator is merged into the signature so its line breaks
    are preserved.

    The signature is everything after a line containing only `--`.
    """
    if "\n--\n" in text:
        body_part, _, sig_part = text.partition("\n--\n")
        # Preserve a leading blank line in the signature (the blank line that
        # separates `--` from the formal signature block in canonical style).
        signature = "--\n" + sig_part.rstrip("\n")
    elif text.rstrip().endswith("--"):
        body_part = text.rstrip()[:-2].rstrip()
        signature = "--"
    else:
        body_part = text
        signature = None

    raw_blocks = re.split(r"\n\s*\n", body_part)

    # Detect closing sign-off as the last non-empty block. Merge into signature
    # so internal newlines render as line breaks rather than collapsed spaces.
    closing_pattern = re.compile(
        r"^(Thanks|Thank you|Cheers|Best|Regards|(?:Kind|Best|Warm) (?:regards|wishes)|Many thanks|Sincerely|Warmly)\b[\s,]*\n",
        re.IGNORECASE,
    )

    def signs_off(block):
        """A sign-off in any language: the owner's own closing words, or two to four short lines that end with their name."""
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        own = {s.rstrip(",").lower() for s in _owner.sign_offs()}
        return bool(2 <= len(lines) <= 4 and max(map(len, lines)) < 60
                    and (lines[-1].lower() in _names() or lines[0].rstrip(",").lower() in own))
    while raw_blocks and not raw_blocks[-1].strip():
        raw_blocks.pop()
    if raw_blocks:
        last = raw_blocks[-1].strip()
        if closing_pattern.match(last) or signs_off(last):
            raw_blocks.pop()
            if signature:
                signature = last + "\n\n" + signature
            else:
                signature = last

    blocks = []
    bullet_line_re = re.compile(r"^\s*[-*]\s+")
    for block in raw_blocks:
        if not block.strip():
            continue
        lines = [ln for ln in block.split("\n") if ln.strip()]
        if lines and all(bullet_line_re.match(ln) for ln in lines):
            items = [bullet_line_re.sub("", ln).strip() for ln in lines]
            blocks.append({"type": "bullets", "items": items})
        elif (len(lines) > 1 and not bullet_line_re.match(lines[0])
              and all(bullet_line_re.match(ln) for ln in lines[1:])):
            # Heading line directly above a bullet list ("Wins" then "- ...").
            # Without this the whole block collapsed into one run-on paragraph
            # (e.g. a periodic status update draft previously rendered
            # "Wins - item - item" on one line).
            blocks.append({"type": "paragraph", "text": lines[0].strip()})
            items = [bullet_line_re.sub("", ln).strip() for ln in lines[1:]]
            blocks.append({"type": "bullets", "items": items})
        else:
            if len(lines) > 1 and (EXACT_TEXT or "operator-style" not in _owner.packs() or any(_bare_url(ln) for ln in lines)):
                # Author already laid the block out line by line (lead-in,
                # link under it). Keep the line breaks.
                blocks.append({"type": "lines", "items": [ln.strip() for ln in lines]})
                continue
            joined = block.strip("\r\n") if EXACT_TEXT or "operator-style" not in _owner.packs() else re.sub(r"\s+", " ", block).strip()
            # Laying links out one per line is a house style. Approved text, and every other owner's text, stays as written.
            blocks.extend(isolate_links(joined) if "operator-style" in _owner.packs() and not EXACT_TEXT else [{"type": "paragraph", "text": joined}])
    house = "operator-style" in _owner.packs() and not EXACT_TEXT
    return (_merge_leadin_link_pairs(blocks) if house else blocks), signature


def _judge_kind_for(args):
    """Pick the voice-judge kind.

    A "Re:" draft answering a message WE sent (the recipient never wrote back)
    is a nudge, not a reply. Judging it as a reply demanded that it thank the
    recipient, which produced forced callbacks such as "thanks again for asking
    about that topic". Any lookup failure falls back to "auto" (reply rules).
    """
    if not args.in_reply_to_message_id:
        return "auto"
    src = args.source_account or args.account
    gid = args.in_reply_to_message_id
    if _as_rfc_message_id(gid):
        found = _gws_json(src, ["messages", "list", "--params", json.dumps(
            {"userId": "me", "q": f"rfc822msgid:{gid.strip().strip('<>')}", "maxResults": 1})])
        msgs = (found or {}).get("messages") or []
        if not msgs:
            return "auto"
        gid = msgs[0].get("id")
    data = _gws_json(src, ["messages", "get", "--params", json.dumps(
        {"userId": "me", "id": gid, "format": "metadata"})])
    if not data:
        return "auto"
    headers = {h["name"].lower(): h["value"] for h in data.get("payload", {}).get("headers", [])}
    ours = set(_addr_list(args.from_addr)) | set(_SELF_ADDRS)
    sender = set(_addr_list(headers.get("from", "")))
    return "nudge" if sender and sender <= ours else "auto"


# DRAFTS ARE NEVER BLOCKED BY SEND GATES (policy rule:
# creating a draft in Gmail does not send
# anything). A Gmail draft is not a send (drafts need no
# approval or code). Every content, history, contact and voice check below runs
# as a WARNING by default and the draft is still written. The send stays fail
# closed: send_with_gate.py and the Approve-card send re-run the checks at the
# tap (rule drafts-never-blocked-by-send-gates). --strict-gates (or env
# CREATE_DRAFT_STRICT_GATES=1) restores refusal for a caller that wants it.
# Structural failures still exit: an empty body, an unreadable draft list on the
# thread (one draft per thread) and a failed duplicate cleanup.
GATE_WARNINGS: list = []
STRICT_GATES = os.environ.get("CREATE_DRAFT_STRICT_GATES", "") == "1"


def gate_refuse(code, message):
    """Refuse in strict mode; otherwise record a warning and keep drafting."""
    if STRICT_GATES:
        print(f"ERROR: {message}", file=sys.stderr)
        sys.exit(code)
    GATE_WARNINGS.append({"code": code, "message": message})
    print(f"WARNING, fix this before the owner sends, because nothing may check it again: {message}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--account", choices=["work", "personal"], required=True)
    ap.add_argument("--from", dest="from_addr", required=True)
    ap.add_argument("--to", required=True, help="Comma-separated recipients")
    ap.add_argument("--cc", default="")
    ap.add_argument("--bcc", default="")
    ap.add_argument("--subject", required=True)
    ap.add_argument("--body-file", required=True)
    ap.add_argument("--draft-id", default=None, help="Existing draft id to update")
    ap.add_argument("--thread-id", default=None,
                    help=("Gmail threadId to attach this draft to. Pass this "
                          "(with --in-reply-to-message-id) whenever replying to "
                          "an existing conversation so the draft is stitched "
                          "in-thread, never a standalone new email."))
    ap.add_argument("--in-reply-to-message-id", default=None,
                    help=("Gmail message id of the message being replied to. "
                          "Its RFC Message-ID is resolved and set as In-Reply-To "
                          "/ References so the reply threads on the recipient's "
                          "side too."))
    ap.add_argument("--source-account", default=None, choices=["work", "personal"],
                    help=("Mailbox that HOLDS the message referenced by "
                          "--in-reply-to-message-id. Defaults to --account. Set "
                          "explicitly for cross-account replies."))
    ap.add_argument("--allow-duplicate-history", action="store_true",
                    help=("Override the pre-draft thread-history/duplicate gate. Only for a "
                          "deliberate, Owner-approved resend or a broadcast-thread exception."))
    ap.add_argument("--new-thread-confirmed", action="store_true",
                    help=("DEPRECATED: no longer bypasses anything. Use "
                          "--new-thread-reason."))
    ap.add_argument("--new-thread-reason", default="",
                    help=("Documented exception to the in-thread hard rule: why Owner wants a "
                          "brand-new thread to someone we already have a direct exchange with "
                          "(e.g. a genuinely new topic they asked for). Logged in the output."))
    ap.add_argument("--skip-voice-judge-reason", default="",
                    help="Documented reason to skip the email voice judge (logged). Only for "
                         "non-relationship mail such as forms or admin notices, or when Owner "
                         "explicitly says to. Never to get a cold draft past the judge.")
    ap.add_argument("--allow-self-intro-opener", action="store_true",
                    help="Override the self-centred opener gate. Only when Owner explicitly asked for that opener.")
    ap.add_argument("--no-hubspot-bcc-reason", default="",
                    help="Documented reason a YourProduct email from the work mailbox skips the HubSpot Bcc (logged).")
    ap.add_argument("--attachment", action="append", default=[],
                    help=("File to attach to the draft (repeatable). Required "
                          "whenever the body says something is attached."))
    ap.add_argument("--relationship-brief", default=None,
                    help=("Path to the per-recipient research brief for a YourProduct outreach "
                          "draft (research every person before drafting). "
                          "If the brief marks the relationship as already known (contains "
                          "'do not reintroduce' or similar), the draft is refused if it "
                          "still re-explains who Owner is. See research_brief_gate()."))
    ap.add_argument("--dnc-override-reason", default="",
                    help=("Skip the YourProduct do-not-contact screen. Only when Owner named this exact "
                          "person for this message; quote their words and date."))
    ap.add_argument("--strict-gates", action="store_true",
                    help=("Refuse the draft when a check fails (old behaviour). Default: checks "
                          "warn and the draft is created."))
    ap.add_argument("--only-if-message-id", default="",
                    help="Write only while the existing draft is still at this Gmail message id "
                         "(it changes on every edit), so an edit made meanwhile is never overwritten.")
    ap.add_argument("--exact-text", action="store_true",
                    help="Write the body as given, with no spacing clean-up (Gmail copy of an Approve card).")
    args = ap.parse_args()
    global EXACT_TEXT
    EXACT_TEXT = args.exact_text
    global STRICT_GATES
    STRICT_GATES = STRICT_GATES or args.strict_gates

    with open(args.body_file) as f:
        text = f.read()

    paragraphs, signature = split_body_file(text)
    if not paragraphs:
        print("ERROR: no paragraphs found in body file", file=sys.stderr)
        sys.exit(2)
    if "\n--\n" not in text and not args.exact_text:
        signature = owner_signature(signature, paragraphs)

    to = [a.strip() for a in args.to.split(",") if a.strip()]
    cc = [a.strip() for a in args.cc.split(",") if a.strip()] if args.cc else None
    bcc = [a.strip() for a in args.bcc.split(",") if a.strip()] if args.bcc else None

    # In-thread reply is the DEFAULT for any response to an existing
    # conversation. When --in-reply-to-message-id is provided, resolve the RFC
    # Message-ID from the source mailbox and set In-Reply-To / References so the
    # draft threads on the recipient's side, not just Owner's. --thread-id
    # attaches the draft to the Gmail thread. Fail loudly if resolution fails
    # rather than silently creating a broken standalone draft.
    in_reply_to = None
    references = None
    anchor_refs = None
    # Reply anchor (P0): a reply attaches to the NEWEST real
    # message in the conversation at drafting time, whoever sent it. The id a
    # caller passes (often from a task, card or the last inbound) is only a hint:
    # read the thread fresh and re-anchor when it is stale. Unreadable thread:
    # keep the caller's id and say so (the send re-anchors and checks again).
    if args.thread_id:
        try:
            _here = str(Path(__file__).resolve().parent)
            if _here not in sys.path:
                sys.path.insert(0, _here)
            from thread_drafts import anchor_check
            _anchor, _why = anchor_check(args.source_account or args.account,
                                         args.thread_id, args.in_reply_to_message_id)
            if _anchor and (_why or not args.in_reply_to_message_id):
                print(f"NOTE: re-anchored reply to the newest message: "
                      f"{_why or 'no reply target was given'}", file=sys.stderr)
                args.in_reply_to_message_id = _anchor["gmail_id"]
            if _anchor and _anchor.get("rfc_id"):
                anchor_refs = _anchor["references"]
        except Exception as exc:
            print(f"WARNING: could not read the thread to check the reply anchor ({exc}); "
                  "kept the given reply target.", file=sys.stderr)
    if args.in_reply_to_message_id:
        source_account = args.source_account or args.account
        in_reply_to, err = resolve_rfc_message_id(
            source_account, args.in_reply_to_message_id
        )
        if err or not in_reply_to:
            gate_refuse(3,
                "could not resolve RFC Message-ID for "
                f"--in-reply-to-message-id={args.in_reply_to_message_id} in "
                f"source account '{source_account}': {err}. The draft sits in the Gmail "
                "thread but carries no In-Reply-To, so the other person may see it as a new conversation. Run it again.")
            in_reply_to = None
        references = anchor_refs if (anchor_refs and in_reply_to and in_reply_to in anchor_refs) else in_reply_to

    # Guard: a "Re:" subject or a thread-id implies a reply. If neither
    # threading input is present, warn (do not block, to preserve existing
    # callers) so the default in-thread behavior is not silently skipped.
    looks_like_reply = args.subject.lower().startswith("re:") or bool(args.thread_id)
    if looks_like_reply and not args.in_reply_to_message_id:
        print(
            "WARNING: subject/thread indicates a reply but "
            "--in-reply-to-message-id was not provided. This draft will not "
            "carry In-Reply-To / References headers and may appear as a "
            "standalone thread on the recipient side. Replies to an existing "
            "conversation should pass --thread-id and --in-reply-to-message-id.",
            file=sys.stderr,
        )

    msg = build_message(
        from_addr=args.from_addr,
        to=to, cc=cc, bcc=bcc,
        subject=args.subject,
        paragraphs=paragraphs,
        signature_block=signature,
        in_reply_to=in_reply_to,
        references=references,
    )

    _att_err = attachment_claim_gate(blocks_to_text(paragraphs), args.attachment)
    if _att_err:
        gate_refuse(9, f"attachment gate: {_att_err}")
    _keys, _unread = attachment_keys(args.attachment)
    if _keys:
        print(f"ERROR: an attachment holds something that looks like a key or password ({_keys}), so nothing was written. "
              "Take it out of the file, or let the owner attach the file by hand.", file=sys.stderr)
        sys.exit(9)
    if _unread:
        gate_refuse(9, f"an attachment was not fully searched for keys and passwords, so the owner looks at it first: {_unread}")
    msg = attach_files(msg, args.attachment)

    try:
        _guard = thread_reply_guard(args.account, to, args.thread_id,
                                    args.in_reply_to_message_id, args.new_thread_reason)
    except Exception as exc:  # unreadable history is a warning at draft time
        _guard = f"could not run the in-thread check ({exc})"
    if _guard:
        gate_refuse(6, f"in-thread hard rule: {_guard}")
    if args.new_thread_reason:
        print(f"NOTE: new thread by documented exception: {args.new_thread_reason}", file=sys.stderr)

    if not args.allow_duplicate_history:
        _plain_preview = blocks_to_text(paragraphs)
        try:
            _block = predraft_history_gate(args.account, to, args.thread_id, _plain_preview,
                                           new_thread_confirmed=False)
        except Exception as exc:
            _block = f"could not read thread history ({exc})"
        if _block:
            gate_refuse(4, f"pre-draft thread-history gate: {_block}")

    _plain_preview2 = blocks_to_text(paragraphs)
    _brief_block = research_brief_gate(_plain_preview2, args.relationship_brief)
    if _brief_block:
        gate_refuse(5, f"research-brief gate: {_brief_block}")

    # Self-centred opener gate: open with the recipient and
    # the connection, never "I am / I'm the founder of YourCompany".
    if not args.allow_self_intro_opener:
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "comms" / "outbound-consistency" / "scripts"))
            from email_qa_gate import check_self_intro_opener
            _opener = check_self_intro_opener(_plain_preview2, args.subject)
        except Exception as exc:  # fail closed only on a real finding, not an import problem
            print(f"WARNING: self-intro opener check unavailable: {exc}", file=sys.stderr)
            _opener = []
        _blocking = [f for f in _opener if f.get("severity") == "block"]
        if _blocking:
            gate_refuse(6, f"self-intro opener gate: {_blocking[0]['msg']}")
        for f in _opener:
            print(f"WARNING: {f['msg']}", file=sys.stderr)

    # Email voice gate (comms/email/VOICE.md): deterministic
    # greeting check, followed by a review against the configured writing guidelines.
    # A failed or unavailable judge refuses the draft (fail closed); rewrite the
    # draft to address the findings, preserving its substance.
    _oc_scripts = str(Path(__file__).resolve().parents[4] / "comms" / "outbound-consistency" / "scripts")
    if _oc_scripts not in sys.path:
        sys.path.insert(0, _oc_scripts)
    from email_qa_gate import check_greeting, check_hubspot_bcc, check_product_channel_positioning, check_product_launch_claim, check_product_no_credit_card_claim, check_product_approval_headline, check_yourco_customer_count, check_yourco_rebuild_claim, check_swap_list_includes_iss
    _pos = check_product_channel_positioning(_plain_preview2, args.subject)
    if _pos:
        gate_refuse(7, f"YourProduct positioning gate: {_pos[0]['msg']}")
    _launch = check_product_launch_claim(_plain_preview2, args.subject)
    if _launch:
        gate_refuse(7, f"YourProduct launch-claim gate: {_launch[0]['msg']}")
    _nocard = check_product_no_credit_card_claim(_plain_preview2, args.subject)
    if _nocard:
        gate_refuse(7, f"YourProduct no-credit-card gate: {_nocard[0]['msg']}")
    _pscount = check_yourco_customer_count(_plain_preview2, args.subject)
    if _pscount:
        gate_refuse(7, f"YourCompany customer-count gate: {_pscount[0]['msg']}")
    _psrebuild = check_yourco_rebuild_claim(_plain_preview2, args.subject)
    if _psrebuild:
        gate_refuse(7, f"YourCompany rebuild-claim gate: {_psrebuild[0]['msg']}")
    _apprlead = check_product_approval_headline(_plain_preview2, args.subject)
    if _apprlead:
        gate_refuse(7, f"YourProduct approval-headline gate: {_apprlead[0]['msg']}")
    _isswap = check_swap_list_includes_iss(_plain_preview2, args.subject)
    if _isswap:
        gate_refuse(7, f"outreach-list gate: {_isswap[0]['msg']}")
    # Do-the-work-first gate (policy): a reply may never promise
    # unfinished future work or carry a [HOLD: pending] subject. Refused at DRAFT
    # time, not only at send, so no "we'll add it" draft ever reaches Owner.
    from email_qa_gate import check_no_future_link_promise
    _futlink = check_no_future_link_promise(_plain_preview2, args.subject)
    if _futlink:
        gate_refuse(7, f"future-work-promise gate: {_futlink[0]['msg']}")
    # No counter after an agreed price (once a price has been agreed in the thread,
    # never follow up with a lower counter-offer). Refused at
    # DRAFT time so a reneging counter never reaches a card.
    if args.thread_id:
        try:
            from price_agreement_guard import check_thread as _price_thread_check
            _agreed = _price_thread_check(args.account, args.thread_id, _plain_preview2, args.subject)
        except Exception as exc:  # a crash is a warning here; the send re-runs it fail closed
            _agreed = [{"msg": f"agreed-price check could not run ({exc})"}]
        if _agreed:
            gate_refuse(7, f"agreed-price gate: {_agreed[0]['msg']}")
    # Budget cap rule: enforces configured target and hard-maximum spend limits
    # and tier criteria for outbound pricing offers. Warns at draft time
    # (strict mode refuses); the send gate re-runs it fail closed.
    try:
        from placement_price_policy import check_placement_price as _price_policy
        _pp = [f for f in _price_policy(_plain_preview2, args.subject, ",".join(to + (cc or [])))
               if f.get("severity") == "block"]
    except Exception as exc:
        _pp = [{"msg": f"budget cap check could not run ({exc})"}]
    if _pp:
        gate_refuse(7, f"budget-cap gate: {_pp[0]['msg']}")
    # YourProduct do-not-contact gate runs an LLM-based pre-outreach screen to make
    # sure drafts do not go to people who should not be contacted (context-aware, not
    # merely keyword-based). Every YourProduct draft to an outside address is screened by the
    # judge in comms/outbound-consistency/scripts/product_contact_screen.py, which reads
    # HubSpot, Attio, both inboxes and the vault. Suppress refuses the draft; review
    # warns. Override only when Owner named this person themselves, with their words.
    _product_scope = re.search(r"\byourproduct\b", f"{args.subject}\n{_plain_preview2}", re.I)
    _ext = [a for a in to + (cc or []) if a.split("@")[-1].lower().strip(">") not in
            ("company.example", "product.example", "yourcompany.com")]
    if _product_scope and _ext and args.dnc_override_reason:
        print(f"NOTE: YourProduct do-not-contact screen skipped by documented exception: {args.dnc_override_reason}", file=sys.stderr)
    elif _product_scope and _ext and (_style / "product_contact_screen.py").is_file():
        # Bounded with a timeout so screening cannot hang this tool.
        # Lawyers and internal recipients are skipped inside screen_bounded.
        from product_contact_screen import screen_bounded as _dnc_screen
        for _addr in _ext:
            _m = _EMAIL_RE.search(_addr)
            if not _m:
                continue
            try:
                # Draft time gets a short budget (warning only); the send re-runs it
                # fail closed with the full budget and reuses any cached verdict.
                _v = _dnc_screen(_m.group(0), f"Draft subject: {args.subject}\n{_plain_preview2}",
                                 budget_sec=None if STRICT_GATES else int(os.environ.get("DNC_DRAFT_BUDGET_SEC", "90")))
            except Exception as exc:
                _v = {"verdict": "error", "category": "screen error", "reason": str(exc)}
            if _v.get("verdict") == "error":
                gate_refuse(11, f"YourProduct do-not-contact screen could not clear {_m.group(0)} yet: "
                                f"{_v.get('category')}: {_v.get('reason')} The send re-runs it and refuses "
                                f"unless it clears.")
                continue
            if _v.get("verdict") == "suppress":
                for _e in _v.get("evidence", [])[:5]:
                    print(f"  evidence: {_e}", file=sys.stderr)
                gate_refuse(10, f"YourProduct do-not-contact screen says do not contact {_m.group(0)}: "
                                f"{_v.get('category')}: {_v.get('reason')}")
                continue
            if _v.get("verdict") == "review":
                print(f"WARNING: YourProduct do-not-contact screen flagged {_m.group(0)} for review: "
                      f"{_v.get('category')}: {_v.get('reason')}", file=sys.stderr)
            else:
                print(f"NOTE: YourProduct do-not-contact screen cleared {_m.group(0)}.", file=sys.stderr)
    if args.no_hubspot_bcc_reason:
        print(f"NOTE: HubSpot Bcc skipped by documented exception: {args.no_hubspot_bcc_reason}", file=sys.stderr)
    else:
        _hs = check_hubspot_bcc(_plain_preview2, args.subject, bcc or [], args.from_addr, to)
        if _hs:
            gate_refuse(8, f"HubSpot Bcc gate: {_hs[0]['msg']}")
    _greet = check_greeting(_plain_preview2, args.subject)
    _greet_block = [f for f in _greet if f.get("severity") == "block"]
    if _greet_block:
        gate_refuse(7, f"greeting gate: {_greet_block[0]['msg']}")
    for f in _greet:
        print(f"WARNING: {f['msg']}", file=sys.stderr)
    if not (_style / "email_voice_judge.py").is_file():
        pass      # the reviewer that scores wording comes with the operator-style pack
    elif args.skip_voice_judge_reason:
        print(f"NOTE: voice judge skipped by documented exception: {args.skip_voice_judge_reason}",
              file=sys.stderr)
    else:
        from email_voice_judge import judge as _voice_judge
        _vj_kind = _judge_kind_for(args)
        try:
            _vj = _voice_judge(args.subject, _plain_preview2, kind=_vj_kind)
        except Exception as exc:  # judge crash: warning at draft time
            _vj = {"status": "unavailable", "samples_passed": 0, "samples": 2, "problems": [],
                   "errors": [f"judge crashed: {exc}"]}
        # Backend retry: retry when no judge model answers instead of
        # refusing drafts immediately as unavailable. Only when every
        # non-passing sample was a backend error, never when a sample judged the
        # voice and failed it. Still two passing samples required; still exit 7.
        if (_vj["status"] != "pass" and _vj.get("errors")
                and _vj["samples_passed"] + len(_vj["errors"]) >= _vj["samples"]):
            print(f"NOTE: voice judge backend error ({'; '.join(map(str, _vj['errors']))[:200]}); retrying once.",
                  file=sys.stderr)
            time.sleep(int(os.environ.get("VOICE_JUDGE_RETRY_SLEEP", "20")))
            try:
                _vj = _voice_judge(args.subject, _plain_preview2, kind=_vj_kind, use_cache=False)
            except Exception as exc:
                _vj = {"status": "unavailable", "samples_passed": 0, "samples": 2, "problems": [],
                       "errors": [f"judge crashed: {exc}"]}
        if _vj["status"] != "pass":
            for _p in _vj["problems"]:
                print(f"  - {_p}", file=sys.stderr)
            if _vj.get("rewrite_hint"):
                print(f"  hint: {_vj['rewrite_hint']}", file=sys.stderr)
            for _e in _vj.get("errors", []):
                print(f"  judge error: {_e}", file=sys.stderr)
            gate_refuse(7, "email voice judge "
                           f"({_vj['status']}, {_vj['samples_passed']}/{_vj['samples']} samples passed). "
                           "Revise using the writing guidelines (x_System/Skills/comms/email/VOICE.md).")
        else:
            print(f"NOTE: email voice judge passed ({_vj['samples_passed']}/{_vj['samples']}).", file=sys.stderr)

    # One draft per conversation: an existing draft there is updated, after a copy of it is kept. Nothing is ever deleted here.
    try:
        draft_id, older_ids = resolve_thread_draft(args.account, args.thread_id, args.draft_id)
        if draft_id and not args.draft_id and not saved_here(args.account, draft_id):
            print(f"ERROR: this conversation already holds draft {draft_id}, which the owner wrote or changed, so nothing was written. "
                  "Show the owner that draft and yours. To replace it after their yes, add --draft-id with that id.", file=sys.stderr)
            sys.exit(12)
        if draft_id:
            kept_copy = keep_copy(args.account, draft_id)
            print(f"NOTE: draft {draft_id} is there already, so it is updated. What it said before is in {kept_copy}.", file=sys.stderr)
    except Exception as exc:
        print(f"ERROR: could not read the draft that is there already, so nothing was written: {exc}", file=sys.stderr)
        sys.exit(12)
    if not args.thread_id and not args.draft_id:
        # Same people and same subject may still be a different email, so this only tells.
        try:
            twins = drafts_like(args.account, args.to, args.subject)
        except Exception:
            twins = []
        if twins:
            print(f"NOTE: there is already a draft to the same people with this subject: {', '.join(twins)}. This one is saved beside it. "
                  "To replace that one instead, use --draft-id.", file=sys.stderr)

    if args.only_if_message_id:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import thread_drafts as _td
        try:
            now_at = (_td._gws(args.account, ("drafts", "get"),
                               {"id": draft_id, "format": "minimal"}).get("message") or {}).get("id")
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: could not re-read the draft before writing; unavailable: {exc}", file=sys.stderr)
            sys.exit(14)
        if now_at != args.only_if_message_id:
            print("ERROR: the Gmail draft was edited meanwhile; left as it is", file=sys.stderr)
            sys.exit(14)

    result = create_or_update_draft(
        account=args.account,
        msg=msg,
        draft_id=draft_id,
        thread_id=args.thread_id,
    )
    print("STDOUT:", result.stdout)
    print("STDERR:", result.stderr)
    if result.returncode == 0:
        remember_draft(args.account, result.stdout)
    if result.returncode == 0 and older_ids:
        print(f"NOTE: this conversation also holds older drafts: {', '.join(older_ids)}. They were left alone. Ask the owner before removing them.", file=sys.stderr)
    if result.returncode == 0 and args.thread_id:
        # Gmail does not show mail in Spam or Trash next to a reply. Where the owner's mail sits is theirs to change.
        try:
            from thread_drafts import hidden_originals
            if hidden_originals(args.account, args.thread_id):
                print("WARNING: the email this answers is in Spam or Trash. Tell the owner, and check who it is really from before anyone replies.", file=sys.stderr)
        except Exception as exc:
            print(f"WARNING: could not check whether the email this answers is in Spam: {exc}", file=sys.stderr)
    if GATE_WARNINGS:
        print("GATE_WARNINGS_JSON: " + json.dumps(GATE_WARNINGS), file=sys.stderr)
    sys.exit(result.returncode)


SAVED = Path(_HARNESS) / "x_System/Assistant/state/gmail-drafts-saved.json"


def _version(account, draft_id):
    """Gmail gives a draft a new message id each time anybody changes it."""
    from thread_drafts import _gws
    return _gws(account, ("drafts", "get"), {"id": draft_id, "format": "minimal"})["message"]["id"]


def saved_here(account, draft_id):
    """True when this script saved that draft and nobody changed it since."""
    try:
        known = json.loads(SAVED.read_text()).get(draft_id)
    except (OSError, ValueError, AttributeError):
        return False
    return bool(known) and known == _version(account, draft_id)


def remember_draft(account, answer):
    """Note the version just saved. When that fails, the next run asks instead of writing over it."""
    try:
        draft_id = json.loads(answer)["id"]
        known = json.loads(SAVED.read_text()) if SAVED.is_file() else {}
        known[draft_id] = _version(account, draft_id)
        SAVED.parent.mkdir(parents=True, exist_ok=True)
        half = SAVED.with_suffix(".half")
        half.write_text(json.dumps(dict(list(known.items())[-2000:])))
        os.replace(half, SAVED)
    except Exception as exc:
        print(f"NOTE: could not note this draft as ours: {exc}", file=sys.stderr)


def keep_copy(account, draft_id):
    """Save a draft as it is now, before it is changed. Returns the file. Raises when it cannot be read."""
    import base64
    from thread_drafts import _gws
    raw = _gws(account, ("drafts", "get"), {"id": draft_id, "format": "raw"})["message"]["raw"]
    path = Path(_HARNESS) / "x_System/Assistant/logs/replaced-drafts" / f"{time.strftime('%Y%m%d-%H%M%S')}-{re.sub(r'[^A-Za-z0-9_-]', '', draft_id)}.eml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    path.chmod(0o600)
    return path


def drafts_like(account, to_value, subject, finder=None):
    """Ids of drafts to the same people with the same subject, newest first."""
    if finder is None:
        from thread_drafts import drafts_to_same_people as finder
    return [m["id"] for m in finder(account, to_value, subject)]


def resolve_thread_draft(account, thread_id, draft_id=None, finder=None):
    """(the draft to write, other drafts in the same conversation). A draft named with --draft-id wins, else the newest one there."""
    if not thread_id:
        return draft_id, []
    if finder is None:
        from thread_drafts import drafts_on_thread as finder
    existing = [m["id"] for m in finder(account, thread_id)]
    target = draft_id or (existing[0] if existing else None)
    return target, [i for i in existing if i != target]


REFUSAL_LEDGER = Path(os.environ.get(
    "GMAIL_DRAFT_REFUSAL_LEDGER",
    (_HARNESS + "/x_System/Assistant/logs/gmail-draft-refusals.jsonl")))


class _ErrorTee:
    """Pass stderr through unchanged and keep the ERROR lines for the ledger."""

    def __init__(self, inner):
        self.inner, self.errors = inner, []

    def write(self, text):
        for line in str(text).splitlines():
            if line.startswith(("ERROR", "Traceback")) or "Error:" in line[:60]:
                self.errors.append(line[:600])
        return self.inner.write(text)

    def flush(self):
        return self.inner.flush()

    def __getattr__(self, name):
        return getattr(self.inner, name)


def _record_refusal(code, errors, started):
    """One JSON line per failed draft so direct worker
    failures are visible centrally, not only in each worker's own log. Best effort, never raises."""
    try:
        argv = sys.argv[1:]

        def flag(name):
            return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else ""
        row = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "rc": code, "seconds": round(time.time() - started, 1),
               "account": flag("--account"), "to": flag("--to"), "thread_id": flag("--thread-id"),
               "subject": flag("--subject")[:120], "error": (errors[-1] if errors else "")[:600],
               "caller_ppid": os.getppid()}
        REFUSAL_LEDGER.parent.mkdir(parents=True, exist_ok=True)
        with open(REFUSAL_LEDGER, "a") as fh:
            fh.write(json.dumps(row) + "\n")
    except Exception:
        pass


if __name__ == "__main__":
    _started = time.time()
    _tee = _ErrorTee(sys.stderr)
    sys.stderr = _tee
    try:
        main()
    except SystemExit as _exit:
        _code = _exit.code if isinstance(_exit.code, int) else (0 if _exit.code is None else 1)
        if _code:
            _record_refusal(_code, _tee.errors, _started)
        raise
    except BaseException:
        import traceback
        _record_refusal(1, _tee.errors + traceback.format_exc().splitlines()[-1:], _started)
        raise
