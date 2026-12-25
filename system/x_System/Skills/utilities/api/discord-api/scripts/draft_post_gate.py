#!/usr/bin/env python3
"""Block a Discord post that carries a draft body with no matching card.

Rule drafts-always-staged-with-approve-button (P0).
Always stage a draft with a live approval card.
For Gmail drafts, also update the draft in Gmail before presenting it.


send_message.py calls check(channel_id, text) before every post. A message
"looks like a draft" when it holds either:
  * header lines for an email (To: and Subject:), or
  * a greeting line (Hi X, / Hey X, / Hello / Dear ...) followed later by a
    sign-off line (Thanks, / Best, / Cheers, / Regards, ...),
including quoted (> ) or code-fenced copies. Such a post passes only when a
fresh pending Approve card for the SAME channel holds that same text (word
overlap of at least 60 percent). A pending record without its button never
counts. Otherwise it is refused with the exact
staging command to run instead.

request_approval.py posts its card (draft chunks plus Approve button, atomically)
by direct Discord API, not through send_message.py. There is no override flag:
a draft goes to Owner as a card or not at all.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

VAULT = Path(__file__).resolve().parents[6]
PENDING = VAULT / "x_System/Assistant/discord-gateway/pending"
FRESH_SEC = 24 * 3600
MATCH_RATIO = 0.6

_GREETING = re.compile(
    r"^(hi|hey|hello|dear|good (morning|afternoon|evening)|greetings)\b[^\n]{0,60}[,!]?\s*$",
    re.I)
_SIGNOFF = re.compile(
    r"^(thanks( so much| again)?|thank you( so much)?|many thanks|best( regards| wishes)?|"
    r"kind regards|warm regards|warmly|regards|cheers|talk soon|all the best|sincerely|"
    r"appreciate it|--|owner)[,.!]?\s*$", re.I)
# Slack drafts usually open with a mention instead of a greeting.
_SLACK_OPEN = re.compile(r"^(<@[UW][A-Z0-9]+>|@[a-z][\w.-]+)\s+\S", re.I)
_TO = re.compile(r"^\**to:?\**:?\s*\S+@", re.I)
_TO_LOOSE = re.compile(r"^\**to\**\s*[:|]", re.I)
_SUBJECT = re.compile(r"^\**subject\**\s*[:|]", re.I)


def _lines(text: str) -> list[str]:
    out = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        while line.startswith(">"):
            line = line[1:].strip()
        line = line.strip("`*_ ")
        out.append(line)
    return out


def find_draft(text: str) -> tuple[str, str]:
    """Return (reason, draft_block) or ("", "") when the text holds no draft."""
    lines = _lines(text)
    has_to = any(_TO.match(l) or _TO_LOOSE.match(l) for l in lines)
    subj_idx = next((i for i, l in enumerate(lines) if _SUBJECT.match(l)), -1)
    if has_to and subj_idx >= 0:
        return "email header lines (To and Subject)", "\n".join(lines[subj_idx:])
    for i, line in enumerate(lines):
        if not line or not _GREETING.match(line):
            continue
        for j in range(i + 1, min(len(lines), i + 80)):
            if _SIGNOFF.match(lines[j]) and j - i >= 2:
                return "greeting plus sign-off block", "\n".join(lines[i:j + 1])
    # A quoted or fenced Slack draft that opens with a mention (<@U...> or @name)
    # and runs 25+ words is a draft too.
    in_quote = [l for raw, l in zip((text or "").splitlines(), lines)
                if raw.strip().startswith(">")]
    fenced = re.findall(r"```(?:\w+)?\n(.*?)```", text or "", re.S)
    for block in ["\n".join(in_quote)] + fenced:
        bl = [l for l in _lines(block) if l]
        if bl and _SLACK_OPEN.match(bl[0]) and len(" ".join(bl).split()) >= 25:
            return "quoted chat draft opening with a mention", "\n".join(bl)
    return "", ""


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9']+", (text or "").lower()) if len(w) > 2}


def _record_texts(d: dict) -> list[str]:
    out = []
    for key, field in (("email", "body"), ("slack", "text"), ("teams", "message"),
                       ("teams", "text"), ("whatsapp", "text")):
        v = d.get(key)
        if isinstance(v, dict) and v.get(field):
            out.append(str(v[field]))
    for key in ("draft_text", "text"):
        if d.get(key):
            out.append(str(d[key]))
    return out


def matching_card(channel_id: str, block: str, pending_dir: Path = PENDING,
                  now: float | None = None) -> str:
    """Return the sha prefix of a fresh card in this channel holding this text."""
    now = now or time.time()
    want = _words(block)
    if not want or not pending_dir.exists():
        return ""
    for p in pending_dir.glob("*.json"):
        if p.name.count(".") > 1:  # gate.json / approval.json side files
            continue
        try:
            if now - p.stat().st_mtime > FRESH_SEC:
                continue
            d = json.loads(p.read_text())
        except Exception:
            continue
        if str(d.get("discord_prompt_channel_id", "")) != str(channel_id):
            continue
        if not d.get("discord_token_message_id"):
            continue  # anchorless: no button, not a card
        for t in _record_texts(d):
            have = _words(t)
            if have and len(want & have) / len(want) >= MATCH_RATIO:
                return str(d.get("sha_prefix") or p.stem)
    return ""


def check(channel_id: str, text: str, env: dict | None = None,
          pending_dir: Path = PENDING) -> tuple[bool, str]:
    # No env-flag override. The
    # card itself posts by direct API in request_approval.post_card_atomically,
    # never through send_message.py, so no worker can pass a draft by setting a flag.
    env = os.environ if env is None else env
    reason, block = find_draft(text)
    if not reason:
        return True, ""
    if matching_card(channel_id, block, pending_dir):
        return True, ""
    return False, (
        "BLOCKED (drafts-always-staged-with-approve-button, P0): this post carries a draft body "
        f"({reason}) and channel {channel_id} has no live Approve card with that text. "
        "Stage the approval card and, for Gmail drafts, update the draft in Gmail. "
        "Stage it with: request_approval.py --no-wait "
        "--send-operation gmail_send|slack_post|teams_post ... (it posts the card and starts the "
        "Gmail mirror). If staging fails, request_approval.py writes the Gmail draft, reports the "
        "error to #errors only and starts stage_when_ready.py itself. Then post your reply "
        "without the draft text and without any staging error.")


if __name__ == "__main__":
    import sys
    body = sys.stdin.read()
    ok, why = check(sys.argv[1] if len(sys.argv) > 1 else "0", body)
    print(why or "ok")
    sys.exit(0 if ok else 3)
