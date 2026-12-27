#!/usr/bin/env python3
"""Write Grok trigger files (one per active skill) from the vault.

A legacy generator can invoke this script as a compatibility shim so the
"Daily skill trigger-file sync" routine keeps working. Curated phrases, synonyms, subjects
and aliases live in skill_subjects.yaml. Default output is the Grok skill folder; trigger
files stay out of the vault.

  python3 x_System/Assistant/bootstrap/build_triggers.py [--out DIR]
"""
from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../.."))      # this folder, wherever it is

import argparse
import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import skill_routing as sr  # noqa: E402

DEFAULT_OUT = Path((_HARNESS + "/agent-data/workflows/vault-skill-triggers/triggers"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    a = ap.parse_args()
    today = datetime.date.today().isoformat()
    idx = sr.trigger_index()
    low = []
    for r in sr.active():
        path = r["path"]
        terms = idx[path]
        subj = sr.subjects_for(r)
        canon = sr.canonical(path)
        f = a.out / (path + ".md")
        f.parent.mkdir(parents=True, exist_ok=True)
        head = [f"skill: {r['name']}", f"skill_path: x_System/Skills/{path}/SKILL.md", f"subjects: [{', '.join(subj)}]"]
        if canon != path:
            head.append(f"canonical: x_System/Skills/{canon}/SKILL.md")
        head.append(f"generated: {today}")
        if f.exists() and "\ngenerated: " not in f.read_text(encoding="utf-8", errors="replace"):
            print(f"left alone, not made by this script: {f}")
            continue
        f.write_text("---\n" + "\n".join(head) + "\n---\n\n" + "\n".join(terms) + f"\n\nView skill here: x_System/Skills/{canon}/SKILL.md\n", encoding="utf-8")
        if len(terms) < 15:
            low.append((path, len(terms)))
    print(f"wrote {len(idx)} trigger files to {a.out}; under 15 phrases: {low}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
