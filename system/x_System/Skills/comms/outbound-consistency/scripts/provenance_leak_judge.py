#!/usr/bin/env python3
"""Judge-based check: does an outbound draft leak internal provenance?

It protects private source details and never hides who, or what, wrote a message.

Per the no-rule-bandages principle this is a model judge, not a keyword list:
"recorded" or "transcript" are often legitimate ("the recording of our call is
here"). The question is whether a detail about HOW the message was produced, or
WHICH internal source an idea came from, helps the recipient act. If not, it is
noise that also exposes Owner's private workflow.

Design (mirrors email_voice_judge.py):
- Two independent samples; both must pass. Any disagreement, parse error or
  backend failure is a FAIL (fail closed). Exit 3 means judge unavailable.
- Allowed: shared context the recipient was part of or needs (a call they were
  on, a doc being linked, a public source), and AI as the SUBJECT (YourProduct is an AI
  teammate).

CLI:
  provenance_leak_judge.py --body-file F [--channel slack|email|teams]
Exit codes: 0 pass, 1 leak found, 3 judge unavailable (treat as fail).
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import importlib.util as _ilu
import json
import os
import re
import sys
from pathlib import Path

VAULT = Path(__file__).resolve().parents[5]
_AF_PATH = VAULT / "x_System/Skills/triage/email/auto-process/scripts/agent_failover.py"
CACHE_DIR = Path.home() / ".cache/harness/provenance_leak_judge"
JUDGE_VERSION = "v2-2026-12-12"
def _default_judge_model() -> str:
    env_model = (os.environ.get("PROVENANCE_JUDGE_MODEL") or os.environ.get("VOICE_JUDGE_MODEL") or "").strip()
    if env_model:
        return env_model
    try:
        m = _load_failover().router_model("codex", job="provenance-leak-judge")
        if m:
            return m
    except Exception:
        pass
    return "gpt-5.6-terra"


JUDGE_MODEL = None  # resolved lazily via _default_judge_model() from central router
JUDGE_EFFORT = os.environ.get("PROVENANCE_JUDGE_REASONING", "low")
TIMEOUT_SEC = int(os.environ.get("PROVENANCE_JUDGE_TIMEOUT", "180"))
SAMPLES = 2


def build_prompt(body: str, channel: str) -> str:
    return f"""You are reviewing a {channel} message that an assistant drafted for the owner to send under their own name.
Your only job: does the draft reveal INTERNAL PROVENANCE that the recipient does not need?

Internal provenance means any detail about how Owner or their assistant produced the message, or which private
source an idea came from, for example:
- "from a voice note I just recorded", "I dictated this", "per my voice memo", "from a recording I made"
An honest statement that AI helped, or credit to a person, is never a leak. Always pass it.
- naming internal tooling or storage: their vault, notes app, Obsidian, a task tracker entry, a transcript file
- "from my notes", "from a transcript of my call with someone else", "our CRM shows", "I was reminded by"
- narrating the brief: "you asked me to", "as instructed", "I was told to send this"

Owner's correction: the recipient doesn't need to know it came from a voice note. A message should
present ideas and asks as Owner's own, directly. Where an idea came from inside their workflow is noise to the
recipient and exposes their private process.

NOT a leak (pass these):
- Shared context the recipient was part of or will act on: "as we discussed on our call", "the recording of our
  session is here", "attached is the doc", "per your email".
- A public or shared source the recipient needs to evaluate the point: an article, a report, a link being shared.
- AI as the SUBJECT of the message: the product is an AI teammate, a script about AI consultants, and so on.
- Plain first-person framing: "One more idea for the script", "I've been thinking about".
- Copy the recipient is handed to publish word for word (a social post or caption inside a code block or quote,
  labeled Instagram, Threads, LinkedIn and so on). That text is Owner's own public post: its subject may be theirs
  agents, their drafts or their workflow, and the public reads it. Judge only the wrapper message around it.
  (Example: a daily ask to their assistant to publish their caption about their post agent failed as
  provenance; the caption is the published content, not a note on how the message was made.)

--- DRAFT ---
{body.strip()}
--- END DRAFT ---

Step 1: quote every phrase that reveals internal provenance as defined above. If none, return an empty list.
Step 2: for each quoted phrase, decide whether it is genuinely useful to THIS recipient. Keep only the ones that are not.
Verdict is "pass" only if no non-useful provenance phrase remains.
Reply with ONLY one JSON object, no prose before or after:
{{"leaks": ["exact phrase", "..."], "verdict": "pass" or "fail", "rewrite_hint": "one sentence on how to fix, empty if pass"}}
"""


def _load_failover():
    spec = _ilu.spec_from_file_location("agent_failover", _AF_PATH)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse(stdout: str) -> dict | None:
    for c in reversed(re.findall(r"\{.*?\}(?=\s*$|\s*\n)", stdout or "", re.S) + re.findall(r"\{.*\}", stdout or "", re.S)):
        try:
            obj = json.loads(c)
        except Exception:
            continue
        if isinstance(obj, dict) and "verdict" in obj:
            return obj
    return None


def _one_sample(prompt: str) -> dict:
    af = _load_failover()
    ok, out, err, agent = af.call_llm_with_failover(
        prompt,
        codex_extra_args=[
            "--ignore-user-config", "--model", JUDGE_MODEL or _default_judge_model(),
            "-c", f'model_reasoning_effort="{JUDGE_EFFORT}"',
            "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral",
            "-C", str(VAULT),
        ],
        timeout_sec=TIMEOUT_SEC,
        replay_safe=True,
    )
    if not ok:
        return {"error": f"backend failure: {err}", "agent": agent}
    v = _parse(out)
    if v is None:
        return {"error": "unparseable judge output", "agent": agent, "raw_tail": (out or "")[-400:]}
    v["agent"] = agent
    return v


def judge(body: str, channel: str = "slack", use_cache: bool = True) -> dict:
    key = hashlib.sha256((JUDGE_VERSION + "\0" + channel + "\0" + body).encode()).hexdigest()
    cache_file = CACHE_DIR / f"{key}.json"
    if use_cache and cache_file.exists():
        try:
            res = json.loads(cache_file.read_text())
            res["cached"] = True
            return res
        except Exception:
            pass
    prompt = build_prompt(body, channel)
    with cf.ThreadPoolExecutor(max_workers=SAMPLES) as ex:
        samples = list(ex.map(lambda _: _one_sample(prompt), range(SAMPLES)))
    errors = [s["error"] for s in samples if "error" in s]
    passed = [("error" not in s and str(s.get("verdict", "")).lower() == "pass" and not s.get("leaks"))
              for s in samples]
    # A sample that answered and did not pass is a real finding. A sample that
    # errored (timeout, backend down) is not. If one sample times out and
    # the other passes, report the unavailable sample separately from any finding.
    # caller printed "draft reveals internal provenance" for what was a timeout.
    # Both outcomes still block staging (fail closed); only the label is honest now.
    real_fail = any("error" not in s and not ok for s, ok in zip(samples, passed))
    if real_fail:
        status = "fail"
    elif errors:
        status = "unavailable"
    else:
        status = "pass"
    leaks: list[str] = []
    for s in samples:
        for f in s.get("leaks") or []:
            if f and f not in leaks:
                leaks.append(str(f))
    hints = [s.get("rewrite_hint") for s in samples if s.get("rewrite_hint")]
    res = {
        "status": status,
        "samples_passed": sum(passed),
        "samples": SAMPLES,
        "leaks": leaks[:8],
        "rewrite_hint": hints[0] if hints else "",
        "errors": errors,
        "judge_version": JUDGE_VERSION,
    }
    if status in ("pass", "fail") and not errors:
        try:
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(res))
        except Exception:
            pass
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--body-file")
    g.add_argument("--body")
    ap.add_argument("--channel", choices=["slack", "email", "teams"], default="slack")
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args()
    body = Path(a.body_file).read_text() if a.body_file else a.body
    res = judge(body, a.channel, use_cache=not a.no_cache)
    print(json.dumps(res, indent=2))
    sys.exit({"pass": 0, "fail": 1}.get(res["status"], 3))


if __name__ == "__main__":
    main()
