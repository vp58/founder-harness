#!/usr/bin/env python3
"""Per-channel branded YouTube description generator (research-backed spec).

Builds a YouTube description that follows current (2025/2026) discoverability
best practice, templated per channel from channels.json. Spec sources are cited
in SKILL.md ("Description generator").

The researched spec this implements:
  1. First ~150 chars are the ONLY above-the-fold / search-snippet text, so the
     opening sentence front-loads the primary keyword as a compelling hook (not a
     title-cap restatement). We hard-check the first sentence stays within 150
     chars and contains the primary keyword.
  2. 300-500 word body of genuine, topic-relevant context (no keyword stuffing):
     what the video covers, who it is for, the benefit, and (per channel) the
     product angle (e.g. site-b editable templates).
  3. Title-keyword tie-in: the lead keyword is the title's primary keyword.
  4. Chapters: only emitted if REAL timestamps are supplied and they pass the
     render rules (first chapter must be 00:00, at least 3 chapters, each at
     least 10s apart). If the supplied chapters fail, they are dropped, never
     faked. No chapters are ever invented.
  5. Hashtags: at most 3 DISPLAYED (only the first 3 show on YouTube), hard cap
     15 total or YouTube ignores all of them. Pulled per channel from the
     registry.
  6. 3-7 links + a clear CTA: the channel cta_lines from the registry.
  7. No em dashes anywhere.

Per-channel inputs come from channels.json (cta_lines, hashtags, tone, label,
homepage). Per-video inputs come from flags so this stays generalizable across
YourCompany and site-b and any future channel:

  --topic            the subject (required)
  --title            the chosen video title (drives the keyword tie-in)
  --primary-keyword  the primary keyword to front-load (defaults to topic)
  --audience         who it is for (e.g. "small business owners and operators")
  --benefits         semicolon list of concrete benefits/what is inside
  --summary          optional 1-2 sentence summary used inside the body
  --body             optional full body text used verbatim (overrides the
                     auto-built body; still gets hook + links + hashtags wrapped)
  --chapters         optional "0:00 Intro;1:20 The problem;..." (validated)
  --product-url      direct URL to the specific product page (e.g. the site-b
                     WooCommerce product page for this exact manual); inserted
                     near the top as a clearly-labeled direct product link

Output: plain-text description to stdout, or JSON with --json (also reports
first_150, word_count, hook_has_keyword, chapters_emitted for QA).

Usage:
  description.py --channel site-b \
    --topic "employee handbook template" \
    --title "Employee Handbook Template (Editable)" \
    --primary-keyword "employee handbook template" \
    --audience "small business owners, founders, and operations leads" \
    --benefits "ready-to-edit Word templates;core HR, finance, IT, and operations policies;step-by-step SOPs;forms and checklists"
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REGISTRY = Path(__file__).resolve().parent / "channels.json"

EM_DASHES = {"\u2014": ", ", "–": "-"}
HOOK_MAX = 150  # chars of above-the-fold / snippet text


def load_channel(channel: str) -> dict:
    reg = json.loads(REGISTRY.read_text())
    if channel not in reg:
        raise SystemExit(f"unknown channel '{channel}'. Known: "
                         f"{[k for k in reg if not k.startswith('_')]}")
    return reg[channel]


def _strip_em(text: str) -> str:
    for bad, good in EM_DASHES.items():
        text = text.replace(bad, good)
    return text


def _sentence_case(text: str) -> str:
    text = text.strip()
    return text[:1].upper() + text[1:] if text else text


# ---- 1. Keyword-front-loaded hook (first <=150 chars) -----------------------

def build_hook(channel_cfg: dict, primary_keyword: str, audience: str) -> str:
    """One compelling sentence, primary keyword first, within HOOK_MAX chars."""
    kw = primary_keyword.strip().rstrip(".")
    kw_cap = _sentence_case(kw)
    aud = audience.strip().rstrip(".")
    # Front-load the keyword; keep it concrete and benefit-led, not a title echo.
    if aud:
        hook = f"{kw_cap}: the ready-to-use set {aud} need to run operations consistently."
    else:
        hook = f"{kw_cap}: a ready-to-use set you can put to work right away."
    hook = _strip_em(hook).strip()
    # Hard-trim to HOOK_MAX without cutting mid-word; keep the keyword intact.
    if len(hook) > HOOK_MAX:
        cut = hook[:HOOK_MAX]
        cut = cut[:cut.rfind(" ")] if " " in cut else cut
        hook = cut.rstrip(",;: ") + "."
    return hook


# ---- 2. 300-500 word body ---------------------------------------------------

def build_body(channel_cfg: dict, topic: str, title: str, primary_keyword: str,
               audience: str, benefits: list[str], summary: str | None) -> str:
    label = channel_cfg.get("label", "this channel")
    homepage = channel_cfg.get("homepage", "")
    kw = primary_keyword.strip().rstrip(".")
    aud = audience.strip().rstrip(".") or "teams that want to operate consistently"
    paras: list[str] = []

    if summary and summary.strip():
        paras.append(_sentence_case(_strip_em(summary.strip())))

    # Why this matters (opening context).
    paras.append(
        f"Most small and growing organizations run on knowledge that lives in "
        f"someone's head. The moment that person is out, a new hire starts, or you "
        f"add a location, things break. Documented policies and procedures fix that. "
        f"They turn the way you work into something repeatable that anyone on the "
        f"team can follow without you in the room."
    )

    # What the video covers + product angle.
    paras.append(
        f"In this video we walk through the {label} {kw}, what it includes and how "
        f"to put it to work. The goal is simple: give {aud} a proven foundation so "
        f"you are not writing policies, procedures, and SOPs from a blank page. "
        f"Every section is already drafted by experts and structured the way an "
        f"auditor or a new manager expects to see it."
    )

    # Benefits / what is inside (drives the 300-500 word target with real content).
    if benefits:
        bullets = "\n".join(f"- {_sentence_case(_strip_em(b.strip()))}"
                            for b in benefits if b.strip())
        paras.append("Here is what you get:\n" + bullets)

    # Who it is for.
    paras.append(
        f"This is built for {aud}. Instead of guessing at structure or copying "
        f"generic templates that do not fit, you start from a complete, editable "
        f"baseline and tailor it to how you actually work. That cuts the time it "
        f"takes to document your operations from weeks to an afternoon, and it gives "
        f"every person on the team one clear source of truth to follow."
    )

    # How to use it.
    paras.append(
        f"Using it is straightforward. Open the templates, swap in your company "
        f"name and any details that are specific to you, delete what does not apply, "
        f"and add anything unique to your business. Because everything is in editable "
        f"Microsoft Word, there is no proprietary software to learn and no lock-in. "
        f"You can roll out a section a week or stand up the whole manual at once."
    )

    # Benefit / why it matters.
    paras.append(
        f"Consistent policies and procedures are what let a growing organization "
        f"scale without chaos. They make onboarding faster, keep quality steady as "
        f"you add people, protect you when something goes wrong, and keep you ready "
        f"for audits and reviews. Watch the full walkthrough to see how the {kw} is "
        f"organized and how quickly you can make it your own, then grab the manual "
        f"and start documenting your operations today."
    )

    body = "\n\n".join(p for p in paras if p.strip())
    body = _strip_em(body)
    return body


# ---- 4. Chapter validation (never fabricate) --------------------------------

_TS = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{2})$")


def _ts_to_secs(ts: str) -> int | None:
    m = _TS.match(ts.strip())
    if not m:
        return None
    h = int(m.group(1)) if m.group(1) else 0
    mm = int(m.group(2))
    ss = int(m.group(3))
    if ss >= 60 or mm >= 60:
        return None
    return h * 3600 + mm * 60 + ss


def build_chapters(chapters: str | None) -> tuple[str, bool, str]:
    """Return (block, emitted, reason). Only emit if YouTube render rules pass:
    first chapter 00:00, at least 3 chapters, each >= 10s apart. Never fabricate."""
    if not chapters or not chapters.strip():
        return "", False, "no chapters supplied"
    entries: list[tuple[int, str]] = []
    for chunk in chapters.split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = chunk.split(None, 1)
        if len(parts) < 2:
            return "", False, f"malformed chapter '{chunk}'"
        secs = _ts_to_secs(parts[0])
        if secs is None:
            return "", False, f"bad timestamp '{parts[0]}'"
        entries.append((secs, parts[1].strip()))
    if len(entries) < 3:
        return "", False, "fewer than 3 chapters"
    if entries[0][0] != 0:
        return "", False, "first chapter is not 00:00"
    for i in range(1, len(entries)):
        if entries[i][0] - entries[i - 1][0] < 10:
            return "", False, "chapters less than 10s apart"
    lines = ["Chapters:"]
    for secs, label in entries:
        h, rem = divmod(secs, 3600)
        m, s = divmod(rem, 60)
        ts = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
        lines.append(f"{ts} {label}")
    return _strip_em("\n".join(lines)), True, "ok"


# ---- 5. Hashtags (cap 3 displayed, hard cap 15) -----------------------------

def build_hashtags(channel_cfg: dict) -> str:
    tags = [t for t in (channel_cfg.get("hashtags") or []) if t.strip()]
    if not tags:
        return ""
    if len(tags) > 15:
        tags = tags[:15]
    displayed = tags[:3]  # only the first 3 render above the title
    return " ".join(displayed)


def build_description(channel_cfg: dict, topic: str, title: str,
                      primary_keyword: str, audience: str, benefits: list[str],
                      summary: str | None, body_override: str | None,
                      chapters: str | None,
                      product_url: str | None = None) -> dict:
    pk = (primary_keyword or topic).strip()
    hook = build_hook(channel_cfg, pk, audience)

    if body_override and body_override.strip():
        body = _strip_em(body_override.strip())
    else:
        body = build_body(channel_cfg, topic, title, pk, audience, benefits, summary)

    chapters_block, chapters_emitted, chapters_reason = build_chapters(chapters)

    parts = [hook]

    # Direct product link (required for site-b videos).
    # Placed immediately after the hook so it is above the fold / easy to find.
    if product_url and product_url.strip():
        clean_pk = _sentence_case(pk.rstrip("."))
        parts += ["", f"Get the {clean_pk} here: {product_url.strip()}"]

    parts += ["", body]
    if chapters_block:
        parts += ["", chapters_block]

    cta = channel_cfg.get("cta_lines") or []
    if cta:
        parts += [""] + [_strip_em(c) for c in cta]

    hashtags = build_hashtags(channel_cfg)
    if hashtags:
        parts += ["", hashtags]

    text = _strip_em("\n".join(parts).strip())

    first_150 = text[:HOOK_MAX]
    word_count = len(re.findall(r"\b\w+\b", body))
    hook_has_keyword = pk.lower().split()[0] in first_150.lower() if pk else False

    return {
        "description": text,
        "first_150": first_150,
        "word_count_body": word_count,
        "hook_has_keyword": hook_has_keyword,
        "chapters_emitted": chapters_emitted,
        "chapters_reason": chapters_reason,
        "hashtags_displayed": hashtags,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", required=True)
    ap.add_argument("--topic", required=True)
    ap.add_argument("--title", default="")
    ap.add_argument("--primary-keyword", default="")
    ap.add_argument("--audience", default="")
    ap.add_argument("--benefits", default="", help="semicolon-separated list")
    ap.add_argument("--summary", default=None)
    ap.add_argument("--body", default=None, help="verbatim body override")
    ap.add_argument("--chapters", default=None)
    ap.add_argument("--product-url", default=None,
                    help="direct URL to the specific product page (e.g. site-b "
                         "WooCommerce product page for this exact manual); inserted "
                         "near the top as a clearly-labeled direct product link")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    cfg = load_channel(args.channel)
    benefits = [b for b in (args.benefits.split(";") if args.benefits else []) if b.strip()]
    result = build_description(cfg, args.topic, args.title, args.primary_keyword,
                               args.audience, benefits, args.summary, args.body,
                               args.chapters, product_url=args.product_url)
    if args.json:
        result["channel"] = args.channel
        print(json.dumps(result, indent=2))
    else:
        print(result["description"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
