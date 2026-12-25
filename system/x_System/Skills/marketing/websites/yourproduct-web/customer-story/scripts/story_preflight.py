#!/usr/bin/env python3
"""Preflight for a YourProduct customer story, run before Owner sees a draft.

Checks the working note (voice receipt, permission ledger, real assets) and then runs the
product-website story gate (titles, evergreen time, small-team wording, committed assets,
in-scene hero alt, share image). Exit 0 only when every check passes.

Usage:
  story_preflight.py --note "<working note .md>" [--repo <product-website checkout>]
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[7]
sys.path.insert(0, str(VAULT / "x_System/Skills/marketing/voice-lab/scripts"))


def check_note(text: str) -> list[str]:
    errs = []
    m = re.search(r"voice_receipt:\s*([A-Za-z0-9_-]+)", text)
    if not m:
        errs.append("no voice_receipt in the note: run voice_lab.py voice --channel customer-story and record the id")
    else:
        try:
            from voice_lab import voice_receipt  # type: ignore
            ok = voice_receipt(m.group(1), "customer-story")
            if not ok:
                errs.append(f"voice receipt {m.group(1)} is missing, expired or for another channel")
        except SystemExit as e:
            errs.append(f"voice receipt {m.group(1)} rejected: {e}")
        except Exception as e:  # report, never pass silently
            errs.append(f"could not verify voice receipt {m.group(1)}: {e}")
    low = text.lower()
    if not re.search(r"^#+ .*(approved|permission)", text, re.I | re.M):
        errs.append("no permission ledger section (approved versus used) in the note")
    for need, why in (("logo", "the customer's logo source"), ("headshot", "the headshot source and identity check")):
        if need not in low:
            errs.append(f"note does not record {why}")
    if not re.search(r"^#+ .*lines left out", text, re.I | re.M):
        errs.append("no '## Lines left out' list (each vivid line marked 'in the ask' or 'principle 2') in the note")
    if not re.search(r"^#+ .*editor pass", text, re.I | re.M):
        errs.append("no '## Editor pass' section (wrong and missing lists) in the note")
    if not re.search(r"\b(where|location|city)\b", low):
        errs.append("note does not record the customer's location")
    return errs


def _strings(block: str, field: str) -> list[str]:
    return [m.replace("\\'", "'") for m in re.findall(field + r"\s*:\s*'((?:[^'\\]|\\.)*)'", block)]


def check_story(repo: str, slug: str, name: str) -> list[str]:
    """Name repetition, scene length and search title for one entry in customer-stories.ts."""
    src = (Path(repo) / "src/data/customer-stories.ts").read_text()
    start = src.find(f"slug: '{slug}'")
    if start < 0:
        return [f"story {slug} not found in customer-stories.ts"]
    nxt = src.find("\n  {\n    slug:", start)
    block = src[start: nxt if nxt > 0 else len(src)]
    errs = []
    headline = (_strings(block, "headline") or [""])[0]
    seo = (_strings(block, "seoTitle") or [""])[0]
    if headline and seo != f"{headline} | YourProduct":
        errs.append(f'search title must be the headline plus " | YourProduct": "{seo}" vs "{headline}"')
    sections = block.split("eyebrow:")[1:] or [block]
    openers = []
    for sec in sections:
        paras = []
        pm = re.search(r"paragraphs:\s*\[(.*?)\]", sec, re.S)
        if pm:
            paras = _strings(pm.group(1), r"(?:^|,|\[)\s*") or re.findall(r"'((?:[^'\\]|\\.)*)'", pm.group(1))
        heading = (_strings(sec, "heading") or ["?"])[0]
        words = sum(len(p.split()) for p in paras)
        if words < 60:
            errs.append(f'section "{heading}" has {words} words of prose: write at least one full scene (60+ words)')
        for p in paras:
            n = len(re.findall(rf"\b{re.escape(name)}\b", p))
            if n > 1:
                errs.append(f'"{name}" appears {n} times in one paragraph of "{heading}": use the pronoun after the first')
            sents = re.split(r"(?<=[.!?])\s+", p)
            for a, b in zip(sents, sents[1:]):
                if a.startswith(name) and b.startswith(name):
                    errs.append(f'two sentences in a row open with "{name}" in "{heading}"')
        first = paras[0] if paras else ""
        openers.append(first.startswith(name))
    for i in range(1, len(openers)):
        if openers[i] and openers[i - 1]:
            errs.append(f'two sections in a row open with "{name}"')
    return errs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--note", required=True)
    ap.add_argument("--repo")
    ap.add_argument("--story", help="slug in customer-stories.ts (needs --repo)")
    ap.add_argument("--name", help="the customer's first name, for the repetition check")
    a = ap.parse_args()
    note = Path(a.note)
    errs = check_note(note.read_text()) if note.exists() else [f"note not found: {note}"]
    if a.repo and a.story and a.name:
        errs += check_story(a.repo, a.story, a.name)
    if a.repo:
        r = subprocess.run(["node", "scripts/validate-customer-stories.mjs"], cwd=a.repo, capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip()
        if r.returncode != 0:
            errs.append("site gate failed:\n    " + out.replace("\n", "\n    "))
        else:
            print(out)
    if errs:
        print("PREFLIGHT FAIL")
        for e in errs:
            print(" -", e)
        return 1
    print("PREFLIGHT PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
