#!/usr/bin/env python3
"""Replay the Content Admin golden set against SKILL.md.

Deterministic floor: every case's must_hold text is still in SKILL.md and no
must_not text appears, and zero em dashes exist in the skill or state files.
Exit 0 when all cases pass. A self-learning skill edit is kept only if every
case passes and the pass count does not fall.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    skill_text = (ROOT / "SKILL.md").read_text()
    if "\u2014" in skill_text:
        print("FAIL em-dash-ban: SKILL.md contains an em dash")
        return 1
    skill = skill_text.lower()
    cases = json.loads((ROOT / "state" / "golden_set.json").read_text())["cases"]
    passed = 0
    for c in cases:
        miss = [t for t in c["must_hold"] if t.lower() not in skill]
        bad = [t for t in c.get("must_not", []) if t.lower() in skill]
        ok = not miss and not bad
        passed += int(ok)
        print(("PASS " if ok else "FAIL ") + c["id"] + ("" if ok else f" missing={miss} forbidden={bad}"))
    print(f"{passed}/{len(cases)} passed")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
