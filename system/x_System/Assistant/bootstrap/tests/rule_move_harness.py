#!/usr/bin/env python3
"""Rule move harness.
Proves, by replaying real messages, that moving a rule out of the compact
core (CLAUDE.md) into a task module never drops it from an agent that needed it.

For every candidate rule it builds a golden set of real past cases where that rule applied, then
checks, per runtime, whether the agent still receives the rule's full text after the move:
  claude-hook   compact core + the modules the prompt hook selects for the message
  compaction    worst case: only the modules this message matched
  subagent      the parent's matched modules + the default set
  codex-grok    the full rule set in generated/codex parts (a move never changes it)
  cron          claude -p in the vault runs the same hook on the job's prompt
A case is LOST when the rule applied and the agent would not receive its full text.

Usage: python3 rule_move_harness.py --rules ready-before-shown,push-through [--home rule=module] [--json out]
Exit 1 when any case is lost.
"""
from __future__ import annotations

import argparse
import json
import plistlib
import re
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(VAULT / ".claude/hooks"))
import rule_modules as rm  # noqa: E402

CONV = VAULT / "x_System/Assistant/conversations/active"
PLISTS = VAULT / "x_System/Assistant/launchagents"
JOBS = VAULT / "Efforts/Tasks/Jobs"
TURN = re.compile(r"^### (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) [A-Z]+, (user|claude)\s*$", re.M)

# When a rule applied, judged from what the agent did in the reply that followed (evidence, not
# trigger words). None = a broad behaviour rule that applies on every turn of every agent.
CARD = re.compile(r"approve (card|button)|\bthe card\b|\ba card\b|\bcards?\b[^.\n]{0,60}\bstag|"
                  r"stag\w* (a|the|one|an) [^.\n]{0,30}(card|draft)|restag\w*|no card posted|request_approval",
                  re.I)
APPLIES = {"ready-before-shown": CARD}
# Astra F4: the hook matches a cx-chat worker on everything between the listener's two markers, which
# includes fixed wrapper words (the thread-context line). Historical thread context is not stored, so
# this runtime uses the fixed words only (a lower bound on what the real hook saw).
WRAP = (rm.WORKER_START + "\n---\n{msg}\n---\n\nThread context the listener inferred (orient with this, "
        "but VERIFY it against the conversation file, which is authoritative): \n\n" + rm.WORKER_END)


def turns():
    for f in sorted(CONV.glob("*.md")):
        text = f.read_text(encoding="utf-8", errors="replace")
        ms = list(TURN.finditer(text))
        for i, m in enumerate(ms):
            if m.group(2) != "user":
                continue
            body = text[m.end(): ms[i + 1].start() if i + 1 < len(ms) else len(text)].strip()
            reply = ""
            if i + 1 < len(ms) and ms[i + 1].group(2) == "claude":
                reply = text[ms[i + 1].end(): ms[i + 2].start() if i + 2 < len(ms) else len(text)]
            yield {"src": f"{f.stem}@{m.group(1)}", "msg": body, "reply": reply}


def cron_prompts():
    """Every scheduled job's command line (the prompt claude -p receives, or the script it runs)."""
    for p in sorted(PLISTS.glob("*.plist")):
        try:
            d = plistlib.loads(p.read_bytes())
        except Exception:
            continue
        args = " ".join(str(a) for a in d.get("ProgramArguments", []))
        yield {"src": p.name, "msg": args, "reply": args}


def stages_cards(job_cmd: str) -> bool:
    """A job stages cards when its job note or its command names the staging script or Approve cards."""
    m = re.search(r"run-cron\.sh\s+(\S+)", job_cmd)
    note = JOBS / f"Job - {m.group(1)}.md" if m else None
    text = job_cmd + (note.read_text(encoding="utf-8", errors="replace") if note and note.exists() else "")
    return bool(CARD.search(text))


def run(rule_ids, home_of):
    idx = rm.load_index()
    defaults = set(rm.defaults(idx))
    cases, crons = list(turns()), list(cron_prompts())
    report = {}
    for rid in rule_ids:
        home, pat = home_of[rid], APPLIES.get(rid)
        golden = [c for c in cases if pat is None or pat.search(c["reply"])]
        cron_g = [c for c in crons if pat is None or stages_cards(c["msg"])]
        lost = {"claude-hook": [], "cx-chat-worker": [], "compaction": [], "subagent": [], "codex-grok": [], "cron": []}
        for c in golden:
            if home not in set(rm.select(WRAP.format(msg=c["msg"]), idx)):
                lost["cx-chat-worker"].append(c["src"])
            sel = set(rm.select(c["msg"], idx))
            if home not in sel:
                lost["claude-hook"].append(c["src"])
                lost["compaction"].append(c["src"])
            if home not in (sel | defaults):
                lost["subagent"].append(c["src"])
        for c in cron_g:
            if home not in set(rm.select(c["msg"], idx)):
                lost["cron"].append(c["src"])
        report[rid] = {"home": home, "cases": len(golden), "cron_cases": len(cron_g),
                       "lost": {k: len(v) for k, v in lost.items()},
                       "lost_examples": {k: v[:10] for k, v in lost.items() if v}}
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules", required=True)
    ap.add_argument("--home", required=True, help="rule=module,... one entry per rule (Astra F3)")
    ap.add_argument("--json")
    a = ap.parse_args()
    ids = a.rules.split(",")
    home_of = {}
    for kv in filter(None, a.home.split(",")):
        k, v = kv.split("=")
        home_of[k] = v
    mods = rm.load_index()["modules"]
    bad = [i for i in ids if home_of.get(i) not in mods]
    if bad:
        ap.error("every rule needs --home rule=<existing module>; missing or unknown for: " + ", ".join(bad))
    rep = run(ids, home_of)
    empty = [i for i, r in rep.items() if not r["cases"]]
    if empty:
        ap.error("no applicable cases for: " + ", ".join(empty))
    out = json.dumps(rep, indent=1)
    print(out)
    if a.json:
        Path(a.json).write_text(out, encoding="utf-8")
    return 1 if any(sum(r["lost"].values()) for r in rep.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
