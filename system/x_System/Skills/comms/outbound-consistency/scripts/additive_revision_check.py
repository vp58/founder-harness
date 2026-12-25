#!/usr/bin/env python3
"""Additive revision check (rule iterative-feedback-is-additive).

When Owner asks for a change to a draft they are already reviewing, they are ADDING
scope. Removing material that was already in the draft needs an explicit
removal instruction from them. Example: a
revision that added the reviewer's main concern also silently dropped the paragraph on
what was tried, an open door, and supporting reasoning,
partly to satisfy checker flags, and the card never said what was removed.

This module finds the sentences of the previous version that no longer appear
(exactly or as a close paraphrase) in the new version.

Library:  dropped_sentences(old_texts, new_texts) -> list[str]
CLI:      additive_revision_check.py --old v9a.txt --old v9b.txt \
              --new v10a.txt --new v10b.txt [--removal-approved "<Owner quote>"]
          exit 0 = nothing dropped (or removal approved), 3 = sentences dropped.

request_approval.py calls find_prior_version() + dropped_sentences() and puts
a "Removed since the last version" block on the card, so a removal is never
silent. It warns; it never blocks a card (rule drafts-never-blocked).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PENDING_DIR = Path(__file__).resolve().parents[5] / "x_System/Assistant/discord-gateway/pending"
VOIDED_DIR = PENDING_DIR.parent / "voided"

_WORD_RE = re.compile(r"[a-z0-9$%']+")
_STOP = {"the", "a", "an", "and", "or", "to", "of", "in", "on", "it", "is", "that",
         "for", "so", "be", "we", "i", "you", "this", "with", "at", "as", "but"}


def _split_sentences(text: str) -> list[str]:
    out: list[str] = []
    for para in re.split(r"\n\s*\n|\n", text or ""):
        para = para.strip()
        if not para:
            continue
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"*(\[0-9])", para):
            s = s.strip()
            if s:
                out.append(s)
    return out


def _norm(s: str) -> str:
    return " ".join(_WORD_RE.findall(s.lower().replace("’", "'")))


def _content_words(s: str) -> set[str]:
    return {w for w in _WORD_RE.findall(s.lower()) if w not in _STOP}


def dropped_sentences(old_texts, new_texts, threshold: float = 0.6,
                      min_words: int = 4) -> list[str]:
    """Sentences in the old version with no exact or close match in the new one."""
    old = "\n\n".join(t for t in old_texts if t)
    new = "\n\n".join(t for t in new_texts if t)
    new_norm = _norm(new)
    new_sents = [_content_words(s) for s in _split_sentences(new)]
    dropped: list[str] = []
    for sent in _split_sentences(old):
        words = _content_words(sent)
        if len(_WORD_RE.findall(sent.lower())) < min_words or not words:
            continue
        if _norm(sent) and _norm(sent) in new_norm:
            continue
        best = 0.0
        for cand in new_sents:
            if not cand:
                continue
            # containment: how much of the old sentence survives in one new sentence
            best = max(best, len(words & cand) / len(words))
            if best >= threshold:
                break
        if best < threshold:
            dropped.append(sent)
    return dropped


def recipient_key(rec: dict) -> str:
    """Stable recipient identity for a card record or pending payload."""
    sl = rec.get("slack")
    if isinstance(sl, dict) and sl.get("channel"):
        return f"slack:{sl.get('channel')}:{sl.get('thread_ts') or ''}"
    em = rec.get("email") or rec.get("gmail")
    if isinstance(em, dict) and (em.get("to") or em.get("thread_id")):
        to = ",".join(sorted(x.strip().lower() for x in str(em.get("to", "")).split(",") if x.strip()))
        return f"email:{to}:{em.get('thread_id') or ''}"
    tm = rec.get("teams")
    if isinstance(tm, dict):
        return f"teams:{tm.get('team_id', '')}:{tm.get('channel_id', '')}:{tm.get('reply_to', '')}"
    return ""


def _record_text(rec: dict) -> str:
    for key in ("slack", "teams", "email", "gmail"):
        block = rec.get(key)
        if isinstance(block, dict):
            for f in ("text", "body", "message", "body_text"):
                if isinstance(block.get(f), str) and block[f].strip():
                    return block[f]
    return rec.get("draft_text", "") or ""


def _record_time(rec: dict, path: Path) -> float:
    raw = rec.get("created_at", "")
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except Exception:
        return path.stat().st_mtime


def _collect(channel_id, recipient, exclude_shas, max_age_days, pending_dir, voided_dir):
    now = time.time()
    rows = []
    for kind, d in (("voided", voided_dir or VOIDED_DIR), ("pending", pending_dir or PENDING_DIR)):
        if not d.is_dir():
            continue
        for p in d.glob("*.json*"):
            if p.name.endswith((".gate.json", ".approval.json")):
                continue
            try:
                rec = json.loads(p.read_text())
            except Exception:
                continue
            if not isinstance(rec, dict):
                continue
            if str(rec.get("discord_prompt_channel_id", "")) != str(channel_id):
                continue
            if rec.get("sha_prefix") in exclude_shas:
                continue
            if recipient and recipient_key(rec) != recipient:
                continue
            text = _record_text(rec)
            if not text:
                continue
            t = _record_time(rec, p)
            if now - t > max_age_days * 86400:
                continue
            rows.append((t, rec.get("sha_prefix", p.stem), kind, text))
    rows.sort(reverse=True)
    return rows


def prior_and_siblings(channel_id: str, recipient: str, part: int = 1, total: int = 1,
                       exclude_shas=(), max_age_days: float = 14, group_minutes: float = 45,
                       pending_dir: Path | None = None, voided_dir: Path | None = None):
    """Return (prior_version_texts, current_sibling_part_texts).

    For a multi-part draft staged as its final part, the earlier parts of the
    SAME version are the newest still-pending records to this recipient
    (total - 1 of them, staged within `group_minutes`). The prior version is
    the next newest group: records within `group_minutes` of its newest one.
    """
    rows = _collect(channel_id, recipient, set(exclude_shas), max_age_days, pending_dir, voided_dir)
    now = time.time()
    siblings, rest = [], []
    need = max(0, total - 1)
    for r in rows:
        if need and r[2] == "pending" and now - r[0] <= group_minutes * 60:
            siblings.append(r)
            need -= 1
        else:
            rest.append(r)
    prior = []
    if rest:
        newest = rest[0][0]
        prior = [r for r in rest if newest - r[0] <= group_minutes * 60]
    prior.sort()
    siblings.sort()
    return [r[3] for r in prior], [r[3] for r in siblings]


def find_prior_version(channel_id: str, recipient: str, exclude_shas=(), **kw) -> list[str]:
    """Texts (all parts) of the most recent earlier draft to this recipient in this thread."""
    return prior_and_siblings(channel_id, recipient, 1, 1, exclude_shas, **kw)[0]


def card_block(dropped: list[str], limit: int = 12) -> str:
    if not dropped:
        return ""
    lines = ["**Removed since the last version (check you asked for these cuts):**"]
    for s in dropped[:limit]:
        lines.append(f"- {s[:220]}")
    if len(dropped) > limit:
        lines.append(f"- ...and {len(dropped) - limit} more")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old", action="append", default=[], help="previous version file (repeat per part)")
    ap.add_argument("--new", action="append", default=[], help="new version file (repeat per part)")
    ap.add_argument("--removal-approved", default="", help="Owner's exact words asking for the removal")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    old = [Path(p).read_text() for p in a.old]
    new = [Path(p).read_text() for p in a.new]
    dropped = dropped_sentences(old, new)
    if a.json:
        print(json.dumps({"dropped": dropped, "removal_approved": a.removal_approved}, indent=2))
    else:
        for s in dropped:
            print(f"DROPPED: {s}")
        print(f"{len(dropped)} sentence(s) dropped")
    if dropped and not a.removal_approved.strip():
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
