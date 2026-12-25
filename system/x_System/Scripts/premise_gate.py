#!/usr/bin/env python3
"""Premise gate for proactive suggestions (proactive-skill-design principle 16).

Every suggestion a proactive job brings Owner must carry `premises`: a list of
{claim, source, holds}. The gate refuses a run whose suggestions lack that
record, name no source, or rest on a premise that failed. It judges nothing by
keyword: the job states its premises and where it checked; the gate makes sure
that happened and that nothing failed got through.

Usage:
  premise_gate.py check suggestions.json   # exit 1 if any suggestion fails
  premise_gate.py golden                   # replay the golden set
"""
import json, sys, pathlib

GOLDEN = pathlib.Path(__file__).with_name("premise_golden.json")


def verdict(s):
    prem = s.get("premises") or []
    if not prem:
        return "block", "no premises checked record"
    for p in prem:
        if not str(p.get("source", "")).strip():
            return "block", f"premise '{p.get('claim')}' names no source"
        if p.get("holds") is not True:
            return "block", f"premise failed or unverified: {p.get('claim')}"
    return "pass", "; ".join(f"{p['claim']} ({p['source']})" for p in prem)


def check(path):
    items = json.loads(pathlib.Path(path).read_text())
    items = items.get("suggestions", items) if isinstance(items, dict) else items
    bad = 0
    for s in items:
        v, why = verdict(s)
        print(f"{v.upper():5} {s.get('suggestion','?')}: {why}")
        bad += v == "block"
    return 1 if bad else 0


def golden():
    cases = json.loads(GOLDEN.read_text())["cases"]
    wrong = [c["id"] for c in cases if verdict(c)[0] != c["expect"]]
    stopped = sum(1 for c in cases if c["expect"] == "block")
    print(f"{len(cases)} cases: {stopped} stopped, {len(cases)-stopped} passed, {len(wrong)} wrong")
    for w in wrong:
        print("WRONG", w)
    return 1 if wrong else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["golden"]:
        sys.exit(golden())
    if a[:1] == ["check"] and len(a) == 2:
        sys.exit(check(a[1]))
    print(__doc__); sys.exit(2)
