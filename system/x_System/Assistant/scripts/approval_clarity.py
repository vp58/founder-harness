#!/usr/bin/env python3
"""Approval asks Owner can act on cold (P0, rule approval-asks-stand-alone).

Approval requests must stand alone. The decision-maker must understand
the proposed action without needing earlier messages or internal context.
State exactly what approval authorizes, explain the reason,
present the strongest alternative or objection, and describe
the consequences of declining.

Two checks, one module:

1. ``check_manifest(text)``: deterministic. Every manifest behind a two-digit
   code (approval_code.py issue, live_page_gate.py request) must state, in
   plain words: the state before and after (Now / After lines, or JSON keys
   before / after), why it is asked (Why), the main case against or the
   alternative (Against), and what happens if they say no (If no). An "after"
   that is only machine tokens ("categories:43,44") fails.

2. ``check_message(text)``: model-judged. Any Discord message carrying
   "Type NN to approve" (or similar) is read by two independent judges as
   Owner would read it cold. Either FAIL blocks. A judge that cannot answer
   blocks (fail closed); verdicts are cached per exact message bytes.

CLI:
  approval_clarity.py manifest --file PATH
  approval_clarity.py message --file PATH [--no-model]
  approval_clarity.py replay            # replays the ledger and recent asks
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import importlib.util as ilu
import json
import os
import re
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[3]
CACHE = VAULT / "x_System/Assistant/state/approval-clarity/verdicts.json"
AF_PATH = VAULT / "x_System/Skills/triage/email/auto-process/scripts/agent_failover.py"
JUDGE_MODEL = os.environ.get("APPROVAL_CLARITY_JUDGE_MODEL",
                             os.environ.get("PRIOR_CONTEXT_JUDGE_MODEL", "gpt-5.6-terra"))
TIMEOUT = int(os.environ.get("APPROVAL_CLARITY_TIMEOUT", "75"))

FIELDS = {
    "before": r"before|now|today|current(?:ly)?|currently has|as is",
    "after": r"after|proposed|change(?:s)? to|change|becomes|new state|result|would become",
    "why": r"why|reason|because|purpose",
    "against": r"against|case against|alternative|alternatives|risk|downside|trade-?off",
    "if_no": r"if (?:you say )?no|if declined|if not approved|without approval|if you decline",
}
PLAIN_NAMES = {
    "before": "the state today (a 'Now:' line per item)",
    "after": "the exact state after, in plain words (an 'After:' line per item)",
    "why": "why it is being asked (a 'Why:' line)",
    "against": "the main case against or the alternative (an 'Against:' line)",
    "if_no": "what happens if they say no (an 'If no:' line)",
}
MACHINE_ONLY = re.compile(r"^[\s`\"']*(?:[a-z_]+:)?[\d,\s:;|/_-]*[`\"']*$", re.I)
CODE_ASK = re.compile(
    r"\b(?:type|reply|enter|send|say)\s+\**`?(\d{2})`?\**\s+(?:to|and)\s+(?:approve|confirm|go|proceed|run|apply)",
    re.I)


def _label_values(text: str, pattern: str) -> list[str]:
    rx = re.compile(rf"^\s*(?:[-*>]\s*|\d+[.)]\s*)?\**\s*(?:{pattern})\b[^:\n]{{0,40}}?\**\s*:\s*\**(.*)$",
                    re.I | re.M)
    return [m.group(1).strip() for m in rx.finditer(text)]


def _json_values(text: str) -> dict:
    try:
        obj = json.loads(text)
    except ValueError:
        return {}
    found: dict[str, list[str]] = {}

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                key = str(k).lower().replace("-", "_").replace(" ", "_")
                for field, pat in FIELDS.items():
                    if re.fullmatch(rf"(?:{pat.replace(' ', '_')})", key):
                        found.setdefault(field, []).append(v if isinstance(v, str) else json.dumps(v))
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return found


def check_manifest(text: str) -> tuple[bool, list[str]]:
    """Return (ok, missing). Deterministic floor for every code manifest."""
    jv = _json_values(text)
    missing: list[str] = []
    for field, pat in FIELDS.items():
        vals = jv.get(field) or _label_values(text, pat)
        vals = [v for v in vals if v and len(v.strip()) >= 2]
        if not vals:
            missing.append(PLAIN_NAMES[field])
            continue
        if field in ("before", "after") and all(MACHINE_ONLY.match(v) for v in vals):
            missing.append(PLAIN_NAMES[field] + ", not ids or machine values")
        if field == "why" and max(len(v.split()) for v in vals) < 5:
            missing.append("a real reason (the 'Why:' line is under five words)")
    return (not missing), missing


def manifest_error(missing: list[str]) -> str:
    return ("REFUSED, approval list is missing: " + "; ".join(missing) + ". (Rule approval-asks-stand-alone, "
            "The approver must understand the action, its purpose and the supporting argument.) Write each item "
            "as its plain name plus 'Now:' and 'After:', then 'Why:', 'Against:' and 'If no:' lines. "
            "Template: x_System/Skills/thinking/approval-asks/SKILL.md")


JUDGE_PROMPT = """You check one Discord message before it reaches Owner, a busy CEO, on their phone.
The message asks them to approve something by typing a two-digit code. They read it cold: they do
not remember earlier messages, ids, file names or internal labels.

The approver must be able to identify the decision, its purpose and the supporting
argument from the message alone.

PASS only if ALL of these are true from this message alone:
1. WHAT: it names each item the code covers in plain words (a title, page, person or thing,
   with a link when it is a web page), never only an id, code or internal label.
2. BEFORE AND AFTER: for each item it states what is true now and exactly what will be true
   after approval (e.g. "Categories now: Human Resources. After: Human Resources, Management").
3. WHY: it says why this is being asked and the case for it.
4. AGAINST: it gives the main case against, a risk, or the alternative.
5. IF NO: it says what happens if they say no or ignores it.
6. TIED: the code line clearly belongs to that ask; it is not buried after unrelated items so
   that it is unclear what the code approves.
Short is fine; every element can be one line. Do not fail for style. Fail only for a missing
element, an ambiguous scope, or a scope given only as ids or labels.

Return only JSON: {"verdict": "PASS" or "FAIL", "missing": ["..."], "reason": "one sentence"}

MESSAGE:
<<<
%s
>>>
"""


def _load_cache() -> dict:
    try:
        return json.loads(CACHE.read_text())
    except (OSError, ValueError):
        return {}


def _save_cache(c: dict) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(c, indent=1))
    tmp.replace(CACHE)


def _parse(out: str) -> dict | None:
    for cand in reversed(re.findall(r"\{.*?\}", out or "", re.S) + re.findall(r"\{.*\}", out or "", re.S)):
        try:
            obj = json.loads(cand)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("verdict") in ("PASS", "FAIL"):
            return obj
    return None


def _one_sample(prompt: str) -> dict:
    spec = ilu.spec_from_file_location("agent_failover", AF_PATH)
    af = ilu.module_from_spec(spec)
    spec.loader.exec_module(af)
    ok, out, err, agent = af.call_llm_with_failover(
        prompt,
        codex_extra_args=["--ignore-user-config", "--model", JUDGE_MODEL, "-c", 'model_reasoning_effort="low"',
                          "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "-C", str(VAULT)],
        timeout_sec=TIMEOUT, replay_safe=True)
    if not ok:
        return {"verdict": "ERROR", "reason": f"judge backend failure: {str(err)[:200]}"}
    v = _parse(out)
    return v or {"verdict": "ERROR", "reason": "unparseable judge output"}


def carries_code(text: str) -> bool:
    return bool(CODE_ASK.search(text or ""))


def check_message(text: str, use_model: bool = True) -> tuple[bool, str]:
    """Gate for a message carrying a code. Returns (ok, reason)."""
    if not carries_code(text):
        return True, "no approval code in message"
    sha = hashlib.sha256(text.encode()).hexdigest()
    cache = _load_cache()
    if cache.get(sha, {}).get("verdict") == "PASS":
        return True, "cached PASS"
    if not use_model:
        ok, missing = check_manifest(text)
        return ok, ("structure PASS" if ok else "structure FAIL: " + "; ".join(missing))
    prompt = JUDGE_PROMPT % text[:12000]
    with cf.ThreadPoolExecutor(max_workers=2) as ex:
        samples = list(ex.map(_one_sample, [prompt, prompt]))
    fails = [s for s in samples if s.get("verdict") != "PASS"]
    verdict = "PASS" if not fails else "FAIL"
    import fcntl
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with open(CACHE.with_suffix(".lock"), "a+") as lk:  # concurrent posters never drop verdicts
        fcntl.flock(lk, fcntl.LOCK_EX)
        cache = _load_cache()
        cache[sha] = {"verdict": verdict, "samples": samples}
        _save_cache(cache)
    if not fails:
        return True, "two judges PASS"
    why = "; ".join(f"{s.get('verdict')}: {s.get('reason','')} {s.get('missing','')}" for s in fails)
    return False, ("BLOCKED (rule approval-asks-stand-alone): Owner could not act on this approval ask cold. "
                   f"{why}. Rewrite it so it opens with the ask: each item by name with Now and After, Why, "
                   "Against or the alternative, If no, then the code line. "
                   "Template: x_System/Skills/thinking/approval-asks/SKILL.md")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("manifest")
    m.add_argument("--file", required=True)
    g = sub.add_parser("message")
    g.add_argument("--file", required=True)
    g.add_argument("--no-model", action="store_true")
    a = ap.parse_args()
    text = Path(a.file).read_text()
    if a.cmd == "manifest":
        ok, missing = check_manifest(text)
        print(json.dumps({"ok": ok, "missing": missing}))
        return 0 if ok else 1
    ok, why = check_message(text, use_model=not a.no_model)
    print(json.dumps({"ok": ok, "reason": why}))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
