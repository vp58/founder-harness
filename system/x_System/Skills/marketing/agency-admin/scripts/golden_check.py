#!/usr/bin/env python3
"""Replay the agency-admin golden set against SKILL.md.

Deterministic floor: every case's must_hold text is still in the skill and no
must_not text appears. The daily agent also asks a model to judge each case
against the skill (see SKILL.md Step 0); this script is the check that never
needs a model and runs on every commit.

Exit 0 when all cases pass. Prints the pass count so a skill edit can be kept
only if the count does not fall.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def main() -> int:
    skill = (ROOT / "SKILL.md").read_text().lower()
    cases = json.loads((ROOT / "state" / "golden_set.json").read_text())["cases"]
    passed = 0
    for c in cases:
        miss = [t for t in c["must_hold"] if t.lower() not in skill]
        bad = [t for t in c.get("must_not", []) if t.lower() in skill]
        ok = not miss and not bad
        passed += ok
        print(("PASS " if ok else "FAIL ") + c["id"] + ("" if ok else f" missing={miss} forbidden={bad}"))
    print(f"{passed}/{len(cases)} passed")
    return 0 if passed == len(cases) else 1

if __name__ == "__main__":
    sys.exit(main())
