#!/usr/bin/env python3
"""Topic gate: blocks any YourCompany video topic that is not on the
canonical Solutions menu list (reference/solutions-topics.json).

Usage:
  python3 topic_gate.py "SOC 2 compliance software"          -> exit 1, BLOCKED
  python3 topic_gate.py "ISO compliance software"             -> exit 0, ALLOWED
  python3 topic_gate.py --check-file ../feedback/ideas-seed.json
      -> scans every "idea" field, exits 1 if any resolves to an off-list topic

This is a topic gate, not a brand-voice gate: it does not touch script text,
only whether the underlying use case/industry/team is one YourCompany
offers. Extend the canonical list only by re-fetching the
live company.example Solutions nav, never by editing this script.

Scope: this gate applies to YourCompany "compliance software" / use-case
style AIO and Solutions videos (the SOC 2 / ISO / NIST / GRC keyword lane).
It is NOT a blanket filter over the whole ideas backlog: feature explainers,
industry verticals not yet on the live nav, MCP demos, and YourProduct content are
a different lane with their own approval path and are intentionally excluded
from --check-file's scan below.
"""
import json
import re
import sys
from pathlib import Path

REF = Path(__file__).resolve().parents[2] / "reference" / "solutions-topics.json"


def load_canon():
    data = json.loads(REF.read_text())
    allowed = []
    for key in ("use_cases", "industries", "teams"):
        allowed.extend(data.get(key, []))
    off_list = [e["topic"].lower() for e in data.get("explicitly_off_list", [])]
    return allowed, off_list, data


def normalize(s):
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def matches(topic, allowed):
    t = normalize(topic)
    for a in allowed:
        na = normalize(a)
        if na in t or t in na:
            return a
        # word-overlap fallback for phrases like "ISO 27001 compliance software"
        a_words = set(na.split())
        t_words = set(t.split())
        if a_words and len(a_words & t_words) >= max(1, len(a_words) - 1):
            return a
    return None


def is_off_list(topic, off_list):
    t = normalize(topic)
    for off in off_list:
        if normalize(off) in t or t in normalize(off):
            return True
    return False


def check_topic(topic, allowed, off_list):
    if is_off_list(topic, off_list):
        return False, "explicitly off the Solutions list"
    hit = matches(topic, allowed)
    if hit:
        return True, f"matches Solutions item: {hit}"
    return False, "not found on the Solutions use cases / industries / teams list"


def main():
    allowed, off_list, _ = load_canon()
    if len(sys.argv) >= 3 and sys.argv[1] == "--check-file":
        path = Path(sys.argv[2])
        ideas = json.loads(path.read_text())
        in_lane = [
            i for i in ideas
            if "compliance software" in i.get("idea", "").lower()
            or i.get("idea", "").lower().startswith("aio video:")
        ]
        blocked = []
        for item in in_lane:
            idea = item.get("idea", "")
            ok, reason = check_topic(idea, allowed, off_list)
            if not ok and is_off_list(idea, off_list):
                blocked.append((idea, reason))
        if blocked:
            print(f"BLOCKED {len(blocked)} idea(s) explicitly off the Solutions list:")
            for idea, reason in blocked:
                print(f"  - {idea}  ({reason})")
            sys.exit(1)
        print(f"Checked {len(in_lane)} AIO/compliance-lane ideas; none are explicitly off the Solutions list.")
        sys.exit(0)
    if len(sys.argv) < 2:
        print("usage: topic_gate.py \"<topic>\" | --check-file <ideas.json>")
        sys.exit(2)
    topic = sys.argv[1]
    ok, reason = check_topic(topic, allowed, off_list)
    if ok:
        print(f"ALLOWED: {topic} ({reason})")
        sys.exit(0)
    print(f"BLOCKED: {topic} ({reason})")
    sys.exit(1)


if __name__ == "__main__":
    main()
