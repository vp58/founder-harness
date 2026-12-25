#!/usr/bin/env python3
"""Judge every feature-sweep candidate on its evidence. No keyword, channel or blocklist decides anything here.

Lesson: "When all the results come back, you need to intelligently analyze each result and understand if
it's actually a new feature, not just post blindly because it's got a keyword in it." Built on the judge-based gate
principle (judge-based outbound gates): veto first, approval needs two independent
judge samples that both say FEATURE at high confidence with evidence for every check, then an adversarial auditor
tries to break each approval and removes it on disagreement. Any error, doubt or disagreement means no video.

Input: a candidates JSON file, a list of {"id", "title", "summary", "evidence": [{"source", "url", "when", "quote"}]}.
Output: verdicts JSON (stdout or --out) with per-candidate decision, both samples, the audit and reasons. Every
decision is appended to the decision log for drift audits.

Usage:
  yourco_feature_judge.py --candidates c.json [--out v.json]
  yourco_feature_judge.py --selftest     # run the golden set from real history, both directions
"""
import argparse, json, os, random, re, subprocess, sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[6]
ROUTER = VAULT / "x_System/Assistant/router/route.py"
GOLDEN = HERE.parent / "yourco-feature-golden.json"
LOG = Path.home() / ".local/state/feature-sweep/decisions.jsonl"
MIN_CONF = 0.7  # both samples must clear it; the adversarial auditor still checks every approval


def resolve_claude_model():
    """Query the central model router for the video-lane Claude model (no hardcoded pin)."""
    override = os.environ.get("YOURCO_FEATURE_JUDGE_MODEL", "").strip()
    if override:
        return override
    if ROUTER.exists():
        try:
            r = subprocess.run(
                [sys.executable, str(ROUTER), "model-for", "--launcher", "claude",
                 "--task-type", "video", "--job", "yourco-feature-video-sweep"],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0].strip()
        except Exception:
            pass
    return None


MODEL = resolve_claude_model()

DEFINITION = """You decide whether each candidate deserves a YourCompany feature video.

A candidate is a FEATURE only when ALL of these are established from the evidence:
1. Released: customers can use it in the YourCompany product now. Not upcoming, not "once X is live", not a beta
   or early-access invite, not a plan, not a request. A YourCompany #announcements or help-center launch post
   describing a capability in present tense (for example "Now a workflow can...", "You can now...", "Open X and...")
   establishes that it is released without needing a literal "live for everyone" footer, unless the post or thread
   states it is internal-only, beta, waiting on approval, or restricted to one customer.
2. Broadly available: offered to YourCompany customers generally, not a rollout or custom build for one customer.
   A capability inside a paid plan or add-on (for example an add-on that is switched on per org when bought) still
   counts as broadly available when it is announced for every customer who has that plan or add-on. "One customer"
   means a build, flag or fix made for a named customer and not announced to the rest.
3. New capability: it lets a customer do something they could not do before, in a way customers using that part of
   the product would notice and care about. Dedicated new product or security capabilities (such as a dedicated security capability that replaces a risky manual workaround) ARE new
   capabilities. Bug fixes, restored behaviour, speed-ups, "smoother" or reworded versions of existing things, and
   settings tweaks are not new capabilities. Weigh developer-only surfaces (public API endpoints, MCP tools) on their
   merits: it is a feature only if it opens a genuinely new use, not just programmatic access to something customers
   already do in the app. Use the precedents below.
4. YourCompany product: not YourProduct or yourproduct, not an internal tool or internal process, not a website, pricing,
   billing, analytics-tracking, award, hiring or people update.
5. Not already covered: no existing video in the EXISTING VIDEOS list covers the same capability.

Veto first: for each candidate, answer what would rule it out before what would justify it. Quote or cite the evidence
URL for every check. If the evidence is thin or conflicting, say UNSURE. A borderline case resolving to no video is
the system working.

Precedents from past rulings (examples, not keyword rules):
{precedents}
"""

PROMPT = DEFINITION + """
EXISTING VIDEOS (already made):
{existing}

CANDIDATES:
{cands}

Return ONLY a JSON array, one object per candidate, in any order:
[{{"id": "...", "vetoes_considered": "...", "checks": {{"released": "yes|no|unclear + evidence url", "broadly_available": "...",
"new_capability": "...", "yourcompany_product": "...", "not_already_covered": "..."}},
"verdict": "FEATURE|NOT_FEATURE|UNSURE", "confidence": 0.0, "reason": "one plain sentence"}}]
"""

AUDIT = DEFINITION + """
You are the AUDITOR. Two independent judges approved the candidates below as new features. Your job is to check each
approval critically and overturn it ONLY when the evidence shows a concrete failure of rules 1 to 5: unreleased or
internal-only, single-customer rollout, bug fix or minor tweak, thin API wrapper around an existing in-app feature,
YourProduct or non-yourcompany item, or already covered by an existing video. Do not overturn a present-tense
#announcements or help-center launch merely because it lacks a boilerplate "live for everyone" footer, and do not
dismiss a dedicated new product or security capability inside a paid add-on when rule 2 and rule 3 explicitly allow it.
Uphold approvals that satisfy all five rules.

EXISTING VIDEOS (already made):
{existing}

APPROVED CANDIDATES WITH THE JUDGES' REASONS:
{cands}

Return ONLY a JSON array: [{{"id": "...", "uphold": true|false, "reason": "one plain sentence"}}]
"""


def precedents():
    try:
        g = json.loads(GOLDEN.read_text())
    except Exception:
        return "(none loaded)"
    return "\n".join("- %s: %s. %s" % (c["title"], c["expected"], c.get("ruling", "")) for c in g.get("cases", []) if c.get("precedent"))


def _parse_json_array(text):
    m = re.search(r"\[.*\]", text or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, list) else None
    except ValueError:
        return None


def ask(prompt, label):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ai_account import hit_limit, run_claude, run_codex_judge  # central model router (video/company lane)
    cmd = ["claude", "-p", "--allowedTools", "Read", "--output-format", "text"]
    if MODEL:
        cmd[2:2] = ["--model", MODEL]
    try:
        r = run_claude(cmd, scope="company", input=prompt, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        raise RuntimeError("%s timed out" % label)
    parsed = _parse_json_array(r.stdout) if r.returncode == 0 else None
    if parsed is not None:
        return parsed
    combined = "%s\n%s" % (r.stdout or "", r.stderr or "")
    # If the primary Claude judge is unavailable or rate-limited, fail over to the Codex fallback judge.
    if r.returncode == 78 or hit_limit(combined[-4000:]):
        rc, txt = run_codex_judge(prompt, str(VAULT), timeout=900, job="yourco-feature-video-sweep")
        if rc == 0:
            parsed = _parse_json_array(txt)
            if parsed is not None:
                return parsed
        raise RuntimeError("%s failed on Claude (rc=%s) and Codex fallback (rc=%s): %s"
                           % (label, r.returncode, rc, (txt or combined)[-300:]))
    raise RuntimeError("%s failed rc=%s: %s" % (label, r.returncode, (r.stderr or r.stdout)[-300:]))


def existing_text():
    p = subprocess.run([sys.executable, str(HERE / "yourco_feature_sources.py"), "existing"], capture_output=True, text=True, timeout=60)
    try:
        recs = json.loads(p.stdout)["records"]
    except Exception:
        return "(could not list existing videos: treat not_already_covered as unclear)"
    lines = []
    for r in recs:
        title = re.search(r'Title:\s*"?([^"\n]+)', r["text"])
        lines.append("- %s: %s" % (r["title"], title.group(1) if title else r["text"][:160].replace("\n", " ")))
    return "\n".join(lines)


def render(cands):
    return json.dumps([{k: c.get(k) for k in ("id", "title", "summary", "evidence")} for c in cands], ensure_ascii=False, indent=1)


def judge(cands, existing=None):
    existing = existing if existing is not None else existing_text()
    prec = precedents()
    by_id = {c["id"]: c for c in cands}
    samples = []
    for n in range(2):  # two independent samples, different candidate order
        order = cands[:]
        random.Random(n + 7).shuffle(order)
        samples.append({v["id"]: v for v in ask(PROMPT.format(precedents=prec, existing=existing, cands=render(order)), "judge sample %d" % (n + 1))})
    approved = [c for c in cands if all(s.get(c["id"], {}).get("verdict") == "FEATURE" and float(s.get(c["id"], {}).get("confidence", 0)) >= MIN_CONF for s in samples)]
    audit = {}
    if approved:
        payload = [dict(c, judge_reasons=[s[c["id"]]["reason"] for s in samples]) for c in approved]
        audit = {a["id"]: a for a in ask(AUDIT.format(precedents=prec, existing=existing, cands=json.dumps(payload, ensure_ascii=False, indent=1)), "auditor")}
    results = []
    for cid, c in by_id.items():
        a, b = samples[0].get(cid, {}), samples[1].get(cid, {})
        au = audit.get(cid)
        if c in approved and au and au.get("uphold") is True:
            decision, why = "FEATURE", a.get("reason")
        elif c in approved:
            decision, why = "NOT_FEATURE", "auditor overturned: " + str((au or {}).get("reason", "no audit answer"))
        elif a.get("verdict") == b.get("verdict") == "FEATURE":
            decision, why = "NOT_FEATURE", "both judges said FEATURE but confidence %s/%s is under %s: %s" % (a.get("confidence"), b.get("confidence"), MIN_CONF, a.get("reason"))
        elif a.get("verdict") != b.get("verdict"):
            decision, why = "NOT_FEATURE", "judges disagreed (%s vs %s): %s" % (a.get("verdict"), b.get("verdict"), a.get("reason") or b.get("reason"))
        else:
            decision, why = "NOT_FEATURE", a.get("reason") or "no verdict returned"
        # Borderline: at least one judge said FEATURE and neither said NOT_FEATURE. Never built without Owner, but always
        # shown to them. A past borderline case was later requested by the owner after the confidence floor had held it.
        votes = {a.get("verdict"), b.get("verdict")}
        held = decision != "FEATURE" and c not in approved and "FEATURE" in votes and votes <= {"FEATURE", "UNSURE"}
        results.append({"id": cid, "title": c.get("title"), "decision": decision, "held": held, "reason": why, "sample_a": a, "sample_b": b, "audit": au,
                        "evidence": c.get("evidence")})
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a") as f:
        for r in results:
            f.write(json.dumps(dict(r, at=datetime.now().isoformat(timespec="seconds"), model=MODEL), ensure_ascii=False) + "\n")
    return results


def selftest():
    g = json.loads(GOLDEN.read_text())
    cases = g["cases"]
    # Runs the deployed judge, precedents included. Cases marked precedent are the owner's own rulings and check the judge
    # applies them; every other case is unseen by the judge and is the honest test of its reasoning.
    cands = [{"id": c["id"], "title": c["title"], "summary": c["summary"], "evidence": c["evidence"]} for c in cases]
    res = {r["id"]: r for r in judge(cands, existing="(none, treat every candidate as not yet covered)")}
    fails = [(c["id"], c["expected"], res[c["id"]]["decision"], res[c["id"]]["reason"]) for c in cases if res[c["id"]]["decision"] != c["expected"]]
    print(json.dumps({"cases": len(cases), "failures": [dict(zip(("id", "expected", "got", "reason"), f)) for f in fails]}, indent=1))
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates")
    ap.add_argument("--out")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    cands = json.loads(Path(a.candidates).read_text())
    if isinstance(cands, dict):
        cands = cands.get("candidates", [])
    res = judge(cands) if cands else []
    text = json.dumps(res, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
