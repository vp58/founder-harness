#!/usr/bin/env python3
"""Deterministic checks every social post must pass before it is shown, staged or published.

Rules (owner decisions):
  no-utm-in-social-posts: never include UTM tracking in social posts; this is a vault-wide rule
  every-skill-before-social-post: never write a social post without following every
    relevant skill in the vault, including voice files and the skill files for the particular social
    platform, plus all the brand files and voice files.

Callers: voice_lab.py slop / slop_receipt_ok / paste_gate (Discord copy blocks), blotato-api post.py (every
platform, personal and company pages). Ads and emails are out of scope: they never call this module.

CLI: social_checks.py check --file <text>   exit 0 clean, 3 with problems (JSON on stdout).
"""
import argparse
import json
import re
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[4]

# Any tracking parameter: utm_source, utm_medium, utm_campaign, utm_term, utm_content, utm_id, utm_*.
UTM_RX = re.compile(r"[?&#](utm_[a-z_]+)=", re.I)
URL_RX = re.compile(r"https?://[^\s<>\"')\]]+", re.I)

# A line that speaks about a private conversation with the agent instead of to the reader. These are
# direction to the writer, never copy (rule their-wording-is-direction-not-copy). Example: a
# launch post once opened with a line lifted from the owner's
# instruction to a worker; readers were never in that conversation.
DIRECTION_RX = re.compile(
    r"^\s*(?:as\s+)?(?:we|i)\s+(?:talked|spoke|discussed|chatted)\s+about\b"
    r"|^\s*as\s+(?:we|i)\s+(?:discussed|mentioned|said)\b"
    r"|^\s*(?:like|as)\s+i\s+told\s+you\b",
    re.I,
)

# Platform skill and brand files a social draft must have loaded (recorded in the voice receipt).
PLATFORM_SKILLS = {
    "linkedin": ["x_System/Skills/marketing/create/linkedin/SKILL.md"],
    "facebook": ["x_System/Skills/marketing/create/linkedin/SKILL.md", "x_System/Skills/marketing/post/SKILL.md"],
    "instagram": ["x_System/Skills/marketing/create/instagram/SKILL.md"],
    "x": ["x_System/Skills/marketing/create/tweet/SKILL.md"],
    "threads": ["x_System/Skills/marketing/create/tweet/SKILL.md"],
}
SHARED_SOCIAL_SKILLS = [
    "x_System/Skills/marketing/create/writing-systems/SKILL.md",
    "x_System/Skills/marketing/post/SKILL.md",
    "x_System/Skills/utilities/api/blotato-api/SKILL.md",
]
BRAND_FILES = {
    "product": [
        "Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md",
        "Efforts/YourProduct/Brand/YourProduct - Brand Line.md",
        "Efforts/YourProduct/Brand/YourProduct Character Brief for Writers - 2026-09-13.md",
        "x_System/Skills/marketing/launch-playbook/SKILL.md",
    ],
}
PRODUCT_RX = re.compile(r"\byourproduct\b", re.I)


def required_files(channel, text=None, brand=None):
    files = list(PLATFORM_SKILLS.get(channel, [])) + SHARED_SOCIAL_SKILLS
    brands = set([brand] if brand else [])
    if text is not None and PRODUCT_RX.search(text):
        brands.add("product")
    for b in sorted(brands):
        files += BRAND_FILES.get(b, [])
    seen, out = set(), []
    for f in files:
        if f not in seen:
            seen.add(f)
            out.append(f)
    return out


def utm_hits(text):
    hits = []
    for url in URL_RX.findall(text or ""):
        if UTM_RX.search(url):
            hits.append(url)
    if not hits and re.search(r"\butm_[a-z_]+=", text or "", re.I):
        hits.append("utm_ parameter")
    return hits


def strip_utm(url):
    """Return the URL with every utm_* parameter removed (other parameters kept)."""
    m = re.match(r"([^?#]*)(\?[^#]*)?(#.*)?$", url)
    base, query, frag = m.group(1), (m.group(2) or "")[1:], m.group(3) or ""
    keep = [p for p in query.split("&") if p and not p.lower().startswith("utm_")]
    return base + ("?" + "&".join(keep) if keep else "") + frag


def direction_hits(text):
    return [l.strip() for l in (text or "").splitlines() if DIRECTION_RX.search(l)]


def problems(text):
    out = []
    for u in utm_hits(text):
        out.append({"rule": "no-utm-in-social-posts", "quote": u,
                    "fix": "use the clean link with no utm_ parameters: " + (strip_utm(u) if u.startswith("http") else "")})
    for l in direction_hits(text):
        out.append({"rule": "their-wording-is-direction-not-copy", "quote": l,
                    "fix": "this line talks about a private conversation; write the idea itself for a cold reader"})
    return out


def missing_skills(receipt, channel, text=None):
    """Files required for this channel/text that the voice receipt does not record as loaded."""
    loaded = {f.get("path") for f in (receipt or {}).get("skills_loaded") or []}
    return [f for f in required_files(channel, text) if f not in loaded]


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("check")
    c.add_argument("--file", required=True)
    a = ap.parse_args()
    text = Path(a.file).read_text()
    p = problems(text)
    print(json.dumps({"ok": not p, "problems": p}, indent=2))
    sys.exit(0 if not p else 3)


if __name__ == "__main__":
    main()
