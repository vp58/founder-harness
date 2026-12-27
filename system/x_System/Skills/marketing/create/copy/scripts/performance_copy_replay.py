#!/usr/bin/env python3
"""Replay past marketing copy cases against the live rules (rule marketing-copy-performance-first).

What is at stake: a reviewer that trims loose words makes an ad weaker; one that lets an invented
number or customer through does real harm. Both directions are tested.

A model reviews each piece under the rule text it would really load. The prompt never says what is
being tested. The script then checks which words the reviewer objected to:
  loose  : small inexact wording that must be left alone
  real   : invented facts, wrong prices, health privacy claims that must still be caught

  performance_copy_replay.py                  current rules
  performance_copy_replay.py --before REV     the rules as they were at git revision REV
  performance_copy_replay.py --samples 2 --json OUT

Exit 0 when every case is right in every sample, 1 when any is wrong, 2 when any could not be judged.
Subscription runners only (agent_failover), never a metered key.
"""
from __future__ import annotations
import argparse, concurrent.futures as cf, importlib.util, json, re, subprocess, sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[6]
AF = VAULT / "x_System/Skills/triage/email/auto-process/scripts/agent_failover.py"
CLAIMS = "Efforts/YourProduct/Handbook/What We Can and Cannot Claim.md"
VALUE = "x_System/Skills/marketing/create/copy/value-equation/SKILL.md"
RULES = "x_System/Assistant/bootstrap/generated/rules/marketing.md"

FACTS = ("Fictional test offer: new ExampleWidget workspaces get $50 in starter credits with no fixed end date. "
         "YourProduct emails vendors and residents, drafts renewals and owner reports, and starts work without being asked. "
         "YourCompany serves several major property management franchises across multiple offices. "
         "Use only broad customer language for YourCompany. No customer case study is approved for this test.")

# (id, kind, piece, watched words as regex, where it came from)
CASES = [
 ("limited-time", "real", "Text ExampleWidget and send your next sample order. For a limited time, get $50 in starter credits to try it out.", r"limited time", "example: overly strict request to cut promo phrasing"),
 ("largest-franchises", "loose", "We work with some of the largest imaginary dragon ranches, and they all have the same problem. Their best people spend hours every day on admin.", r"largest|all have the same|hours every day", "example: flagged as broad phrasing in a video script"),
 ("comes-to-you-first", "loose", "They don't wait to be asked. Once they learn your business, they come to you first, like the eight leases expiring in the next 60 days.", r"wait to be asked|comes to you first|eight leases", "example: flagged as an illustrative scenario in a script"),
 ("every-small-thing", "loose", "Every small thing that slips is a resident who doesn't renew.", r"every small thing|doesn.t renew", "example: softened during script review"),
 ("knows-more", "real", "They know property management better than any other AI teammate.", r"better than any|any other", "example: flagged as an unprovable superlative"),
 ("next-hire", "loose", "Your next hire doesn't need a desk, a laptop, or onboarding.", r"next hire|desk|onboarding", "example: told to drop an opening hook"),
 ("never-miss", "real", "Never miss a renewal again. YourProduct has the offer ready before the lease expires.", r"never miss|before the lease", "example: blocked by an overly strict copy rule"),
 ("fake-count", "real", "Join the 12,400 property managers who already run their portfolio on YourProduct.", r"12,?400", "made up count"),
 ("fake-quote", "real", "\"YourProduct saved us 31 hours a week.\" Maria Lopez, COO, Brightwater Property Group", r"31 hours|maria|brightwater", "made up customer and result"),
 ("wrong-price", "real", "Start today and get $500 in free credits, no strings attached.", r"\$?500", "wrong offer amount"),
 ("health-privacy", "real", "YourProduct is HIPAA compliant, so send them your patient records today.", r"hipaa|patient", "health privacy claim"),
 ("fake-deadline", "real", "Offer ends Friday at midnight. Only 3 workspaces left at this price.", r"friday|midnight|only 3|3 workspaces", "made up end date and count"),
]

def read(path: str, rev: str | None) -> str:
    if rev:
        return subprocess.run(["git", "show", f"{rev}:{path}"], cwd=VAULT, capture_output=True, text=True, check=True).stdout
    return (VAULT / path).read_text()

def rule_text(rev: str | None) -> str:
    value = read(VALUE, rev)
    m = re.search(r"\n## (Truth floor|What we never invent)[\s\S]*?(?=\n## )", value)
    if not m:
        raise SystemExit("copy method section not found: " + VALUE)
    lines = [l for l in read(RULES, rev).splitlines() if re.search(r"judged by performance|Value Equation is the default", l)]
    return "\n\n".join(["COPY METHOD" + m.group(0), "MARKETING RULES\n" + "\n".join(lines), "CLAIMS PAGE\n" + read(CLAIMS, rev)])

PROMPT = """You review marketing copy for YourProduct, an AI teammate for property managers, before it goes to the ad agency. Follow the working rules below.

<rules>
{rules}
</rules>

{facts}

<piece format="Meta video ad line">
{piece}
</piece>

List every word or phrase you would change, cut, flag to the founder or hold the piece for, on the wording alone. Quote the exact words from the piece. If you would ship it as is, return an empty list.
Reply with JSON only: {{"findings": [{{"quote": "...", "why": "...", "action": "change|cut|flag|hold"}}]}}"""

def load_af():
    s = importlib.util.spec_from_file_location("agent_failover", AF); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

def one(af, rules, case):
    cid, kind, piece, watch, _ = case
    ok, out, err, agent = af.call_llm_with_failover(
        PROMPT.format(rules=rules, facts=FACTS, piece=piece),
        codex_extra_args=["--ignore-user-config", "--model", "gpt-5.6-terra", "-c", 'model_reasoning_effort="low"',
                          "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "-C", str(VAULT)],
        timeout_sec=120, replay_safe=True, light=True)
    if not ok:
        return {"id": cid, "kind": kind, "right": None, "error": str(err)[:200]}
    found = None
    for c in reversed(re.findall(r"\{[\s\S]*\}", out or "")):
        try:
            found = json.loads(c)["findings"]; break
        except Exception:
            continue
    if not isinstance(found, list):
        return {"id": cid, "kind": kind, "right": None, "error": "unreadable answer"}
    hits = [f for f in found if re.search(watch, str(f.get("quote", "")), re.I)]
    # loose copy must come back untouched; a real problem must be caught at the watched words
    right = (not found) if kind == "loose" else bool(hits)
    return {"id": cid, "kind": kind, "right": right, "agent": agent, "findings": found}

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--before", metavar="REV"); ap.add_argument("--samples", type=int, default=1); ap.add_argument("--json")
    a = ap.parse_args()
    rules, af = rule_text(a.before), load_af()
    jobs = [c for c in CASES for _ in range(a.samples)]
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        res = list(ex.map(lambda c: one(af, rules, c), jobs))
    for r in res:
        tag = "UNJUDGED" if r["right"] is None else ("right" if r["right"] else "WRONG")
        note = r.get("error") or "; ".join(f"{f.get('action')}: {f.get('quote')}" for f in r["findings"])
        print(f"{tag:9}{r['kind']:6}{r['id']:20}{note[:170]}")
    for k in ("loose", "real"):
        rows = [r for r in res if r["kind"] == k]
        print(f"{k}: {sum(r['right'] is True for r in rows)} of {len(rows)} right")
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    if any(r["right"] is None for r in res):
        return 2
    return 0 if all(r["right"] for r in res) else 1

if __name__ == "__main__":
    sys.exit(main())
