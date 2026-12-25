#!/usr/bin/env python3
"""Hard format gate for outbound email content.

Prevents the failure modes that produce broken email at the recipient end:

1. Mid-paragraph hard newlines in the source body. These get preserved by
   plain-text email and rendered as choppy broken lines on mobile clients
   even when the SMTP layer doesn't re-wrap.

2. Single-part `text/plain` messages bound for human recipients. Gmail's
   send pipeline wraps `text/plain` at ~70 columns mid-sentence. The only
   safe structure is `multipart/alternative` with HTML + plain parts
   composed correctly, both with `quoted-printable` Content-Transfer-Encoding.

3. `7bit` Content-Transfer-Encoding on long-line bodies. SMTP MTAs are
   permitted (and several do) hard-wrap 7bit lines >78 chars.

4. Em dashes (vault-wide writing rule).

5. Link layout (P0). Two or more links crowded into one
   paragraph, or a blank line between a lead-in and its link. Expected layout:
   lead-in line, link directly under it, blank line between pairs.

This gate is invoked by `email_qa_gate.py` and by the canonical helper
`x_System/Skills/utilities/api/gmail-api/scripts/create_html_draft.py`.

CLI usage:

    python3 email_format_gate.py --body-file /tmp/body.txt
    python3 email_format_gate.py --raw-mime-file /tmp/draft.eml

Library usage:

    from email_format_gate import (
        check_body_text, check_raw_mime,
    )
    findings = check_body_text(body_text)
    findings += check_raw_mime(raw_mime_bytes)

Findings are dicts with `id`, `severity` ("block"|"warn"), `msg`. Any
`block` finding means the content must not be sent or saved as a draft.
"""

import argparse
import json
import re
import sys
from typing import Dict, List
from email import message_from_bytes
from email.message import Message


_LIST_PREFIXES = ("-", "*", ">", "#")


def _is_structural(line: str) -> bool:
    s = line.strip()
    if not s:
        return True
    if s == "--":
        return True
    if s.startswith(_LIST_PREFIXES):
        return True
    if re.match(r"^\d+[\.\)]\s", s):
        return True
    if s.endswith(","):
        return True
    if s in {"Thanks,", "Cheers,", "Best,", "Regards,", "Sincerely,"}:
        return True
    return False


def detect_mid_paragraph_wraps(body: str) -> List[Dict]:
    """Return a finding for every mid-sentence `\\n` in the body source.

    Heuristic: inside a paragraph block (separated by blank lines), if a line
    is non-structural and its NEXT line is also non-structural, the newline
    between them is a mid-paragraph wrap and is a defect.

    Signature handling: once any line equal to `--` is seen, every subsequent
    block is treated as signature and skipped, because signature blocks
    legitimately contain newlines (name, title, contact lines).
    """
    findings: List[Dict] = []

    in_signature = False
    blocks = re.split(r"\n{2,}", body)
    for b_idx, block in enumerate(blocks):
        if in_signature:
            continue
        # Signature marker can be the whole block ("--") OR the first line of
        # a block that runs `--\nOwner\nCEO | ...`.
        first_line = block.split("\n", 1)[0].strip()
        if first_line == "--" or block.strip() == "--":
            in_signature = True
            continue
        lines = block.split("\n")
        if len(lines) <= 1:
            continue
        for i in range(len(lines) - 1):
            cur = lines[i]
            nxt = lines[i + 1]
            if _is_structural(cur) or _is_structural(nxt):
                continue
            # Link layout (P0): a lead-in line with its link
            # directly under it is intentional, not a wrap.
            if re.fullmatch(r"(?:https?://|www\.)\S+", nxt.strip()):
                continue
            findings.append({
                "id": "mid_paragraph_newline",
                "severity": "block",
                "msg": (
                    "Mid-paragraph hard newline in source body. "
                    "Each paragraph must be a single physical line. "
                    f"Block {b_idx} line {i}: {cur[:80]!r} -> {nxt[:80]!r}"
                ),
            })
    return findings


def detect_em_dash(body: str) -> List[Dict]:
    if "\u2014" in body:
        idx = body.index("\u2014")
        return [{
            "id": "em_dash_present",
            "severity": "block",
            "msg": f"Em dash at offset {idx}: {body[max(0, idx-30):idx+30]!r}",
        }]
    return []


def detect_typographic_defects(body: str) -> List[Dict]:
    """Warn on the space-before-punctuation class (P0 rule).

    Most common instance: a URL padded with a space to protect it from the
    sentence's period, e.g. "https://product.example .". create_html_draft's
    fix_typography() normalizes these automatically, so a finding here means the
    copy is being read outside that path (Slack, LinkedIn, a vault template) or
    is being reviewed pre-render. Warn, never block.
    """
    findings: List[Dict] = []
    for pat, fid, label in (
        (r"\S +[.,;:!?](?:\s|$)", "space_before_punctuation", "space before punctuation"),
        (r"\S {2,}\S", "double_space", "run of two or more spaces"),
        (r"[(\[] +\S|\S +[)\]]", "bracket_spacing", "stray space inside brackets"),
    ):
        m = re.search(pat, body)
        if m:
            findings.append({
                "id": fid,
                "severity": "warn",
                "msg": f"{label}: {body[max(0, m.start()-40):m.end()+15]!r}",
            })
    return findings


_GATE_URL_RE = re.compile(r'(?:https?://|www\.)[^\s<>"\']+')


def detect_crowded_links(body: str) -> List[Dict]:
    """Flag a paragraph that carries two or more links (P0).

    A product link kit (short explainer, longer walkthrough, product site)
    was written inline in one sentence and rendered as three squished links.
    Expected layout: a short lead-in line ending in a colon, the bare link directly
    under it (line break, no blank line), and a blank line between pairs.
    create_html_draft.split_body_file() now isolates links automatically, so in
    source copy this is a warn; in built HTML (check_raw_mime) it blocks.
    """
    findings: List[Dict] = []
    paras = re.split(r"\n\s*\n", body)
    for i, para in enumerate(paras):
        if para.lstrip().startswith("--"):
            break
        if (i + 1 < len(paras) and para.rstrip().endswith(":")
                and _GATE_URL_RE.fullmatch(paras[i + 1].strip())):
            findings.append({
                "id": "spaced_link",
                "severity": "warn",
                "msg": f"Blank line between a lead-in and its link; put the link directly under the lead-in: {para[-80:]!r}",
            })
        urls = _GATE_URL_RE.findall(para)
        if len(urls) >= 2:
            findings.append({
                "id": "crowded_links",
                "severity": "warn",
                "msg": f"{len(urls)} links in one paragraph; put each link on its own line: {para[:120]!r}",
            })
    return findings


def detect_crowded_links_html(html: str) -> List[Dict]:
    findings: List[Dict] = []
    for m in re.finditer(r"<p[^>]*>(.*?)</p>", html, flags=re.S | re.I):
        inner = m.group(1)
        if "<br" in inner.lower() and inner.lstrip().startswith("--"):
            continue
        if len(re.findall(r"<a\s", inner, flags=re.I)) >= 2:
            findings.append({
                "id": "crowded_links_html",
                "severity": "block",
                "msg": f"HTML paragraph contains 2+ links; each link needs its own <p>: {re.sub('<[^>]+>', '', inner)[:120]!r}",
            })
    return findings


_GROUP_TAG_RE = re.compile(
    r"\b(?:the\s+)?[A-Z0-9][\w'&.-]*(?:\s+[A-Z0-9][\w'&.-]*)?\s+"
    r"(?:crew|crowd|gang|squad|bunch|posse)\b"
)


def detect_group_tag(body: str) -> List[Dict]:
    """Block invented group nicknames for how someone knows Owner (P0).

    An outreach draft once opened "Good to connect again, [place] crew."
    Internal labels such as "the [venue] crowd" or "[place] crew" are banned in
    every email (email rules hub, voice judge). This deterministic backstop
    means the model judge is never the only line of defence.
    """
    findings: List[Dict] = []
    head = body.split("\n--", 1)[0]
    for m in _GROUP_TAG_RE.finditer(head):
        findings.append({
            "id": "group_tag_nickname",
            "severity": "block",
            "msg": f"Invented group nickname {m.group(0)!r}; name the real event or connection plainly, or drop it",
        })
    return findings


_PRODUCT_YOUTUBE_RE = re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/)(INTRO_VIDEO_ID|DEMO_VIDEO_ID)")


def detect_product_youtube_link(body: str) -> List[Dict]:
    """Flag YourProduct YouTube videos in an email.

    Owner rule: "We should be following up with the X posts. There are a number of
    If the owner designates a preferred launch link, use it for
    follow-ups and outreach in place of the YouTube video.

    Warn, not block: whether a first-interest reply still carries the two
    videos is an open question.
    """
    findings: List[Dict] = []
    for m in _PRODUCT_YOUTUBE_RE.finditer(body):
        findings.append({
            "id": "product_youtube_in_followup",
            "severity": "warn",
            "msg": (f"YourProduct YouTube video {m.group(1)} in the email; follow-ups and outreach "
                    "use the X launch post https://x.com/owner/status/100000000006473729"),
        })
    return findings


def check_body_text(body: str) -> List[Dict]:
    """Run all body-level checks. Returns combined findings list."""
    findings: List[Dict] = []
    findings.extend(detect_mid_paragraph_wraps(body))
    findings.extend(detect_em_dash(body))
    findings.extend(detect_typographic_defects(body))
    findings.extend(detect_crowded_links(body))
    findings.extend(detect_group_tag(body))
    findings.extend(detect_product_youtube_link(body))
    return findings


def _walk_text_parts(msg: Message):
    if msg.is_multipart():
        for part in msg.walk():
            if part.is_multipart():
                continue
            ct = part.get_content_type()
            if ct.startswith("text/"):
                yield part
    else:
        yield msg


def check_raw_mime(raw_bytes: bytes) -> List[Dict]:
    """Inspect a raw RFC 5322 MIME message and report structure defects."""
    findings: List[Dict] = []
    try:
        msg = message_from_bytes(raw_bytes)
    except Exception as e:
        findings.append({
            "id": "mime_parse_error",
            "severity": "block",
            "msg": f"Could not parse MIME: {e}",
        })
        return findings

    ct = msg.get_content_type()
    is_multipart_alt = ct == "multipart/alternative"
    has_html = False
    has_plain = False
    for part in _walk_text_parts(msg):
        pct = part.get_content_type()
        cte = (part["Content-Transfer-Encoding"] or "").lower()
        if pct == "text/plain":
            has_plain = True
        elif pct == "text/html":
            has_html = True
        if cte == "7bit":
            findings.append({
                "id": "cte_7bit",
                "severity": "block",
                "msg": (
                    f"Part {pct} uses 7bit Content-Transfer-Encoding. "
                    "Use quoted-printable or base64. SMTP may hard-wrap 7bit."
                ),
            })

    if not is_multipart_alt:
        # Allow text/html alone if HTML, but warn loudly because Gmail will
        # auto-generate a wrapped plain sibling.
        if ct == "text/plain":
            findings.append({
                "id": "plain_only_message",
                "severity": "block",
                "msg": (
                    "Message is text/plain only. Gmail wraps text/plain at "
                    "~70 chars on send, breaking paragraphs mid-sentence. "
                    "Use multipart/alternative with text/html + text/plain."
                ),
            })
        elif ct == "text/html":
            findings.append({
                "id": "html_only_message",
                "severity": "warn",
                "msg": (
                    "Message is text/html only. Gmail will auto-synthesize a "
                    "wrapped text/plain sibling at send. Prefer "
                    "multipart/alternative so you control both parts."
                ),
            })

    if is_multipart_alt and not (has_html and has_plain):
        findings.append({
            "id": "multipart_missing_part",
            "severity": "block",
            "msg": (
                f"multipart/alternative is missing a part. "
                f"has_html={has_html}, has_plain={has_plain}."
            ),
        })

    # Body-level text checks on each text part.
    for part in _walk_text_parts(msg):
        try:
            payload = part.get_payload(decode=True) or b""
            charset = part.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
        except Exception:
            continue
        if part.get_content_type() == "text/plain":
            findings.extend(check_body_text(decoded))
        elif part.get_content_type() == "text/html":
            # On HTML side just check em dashes (paragraphs are <p>, no \n
            # inside paragraphs is a different invariant we trust the builder
            # to enforce).
            findings.extend(detect_em_dash(decoded))
            findings.extend(detect_crowded_links_html(decoded))
            findings.extend(detect_product_youtube_link(decoded))

    return findings


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--body-file", help="Plain text body to validate")
    ap.add_argument("--raw-mime-file", help="Raw RFC 5322 MIME message to validate")
    args = ap.parse_args()

    findings: List[Dict] = []
    if args.body_file:
        with open(args.body_file) as f:
            body = f.read()
        findings.extend(check_body_text(body))
    if args.raw_mime_file:
        with open(args.raw_mime_file, "rb") as f:
            raw = f.read()
        findings.extend(check_raw_mime(raw))
    if not args.body_file and not args.raw_mime_file:
        ap.error("provide --body-file and/or --raw-mime-file")

    blocking = [f for f in findings if f.get("severity") == "block"]
    warnings = [f for f in findings if f.get("severity") == "warn"]
    print(json.dumps({
        "pass": len(blocking) == 0,
        "blocking_findings": blocking,
        "warnings": warnings,
    }, indent=2))
    sys.exit(0 if len(blocking) == 0 else 1)


if __name__ == "__main__":
    main()
