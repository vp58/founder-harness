#!/usr/bin/env python3
"""Block outbound drafts that promise to check, look into or come back on work an agent can do now.

Do available, authorized work before sending a reply
instead of promising to check later.
said "I'll check with the team on the partner page and come
back to you" when the agent could already add the requested links on our
own sites and say they were live.

Two layers, per the intelligent fan-out rule (a phrase never decides on its own):
1. screen(): a wide, recall-first net of deferral phrasings. No hit means pass.
2. judge(): two independent model samples read the draft and decide, for every
   deferral, whether an agent could do that work now (look something up, check a
   system or page, place a link, write or send a document, verify a fact, update a
   record) or whether it truly waits on a human decision or a third party. Any
   sample that fails, fails the draft. A judge that cannot answer holds the draft
   (fail closed), with the exact error.

Rule id: no-deferred-agent-work-in-outbound.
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
CACHE_DIR = Path.home() / ".cache/harness/deferred_action_check"
JUDGE_MODEL = os.environ.get("DEFERRED_ACTION_JUDGE_MODEL", os.environ.get("VOICE_JUDGE_MODEL", "gpt-5.6-terra"))
JUDGE_EFFORT = os.environ.get("DEFERRED_ACTION_JUDGE_REASONING", "low")
TIMEOUT_SEC = int(os.environ.get("DEFERRED_ACTION_JUDGE_TIMEOUT", "180"))
JUDGE_VERSION = "1"
SAMPLES = 2

_DEFERRAL_RES = [
    re.compile(r"\b(?:i'?ll|i\s+will|we'?ll|we\s+will|let\s+me|i'?m\s+going\s+to|we'?re\s+going\s+to|i\s+can|happy\s+to)\s+"
               r"(?:quickly\s+|also\s+|just\s+)?(?:check|look\s+into|look\s+at|find\s+out|confirm|verify|investigate|dig\s+into|"
               r"follow\s+up|circle\s+back|loop\s+back|get\s+back|come\s+back|revert|review|explore|see\s+(?:if|whether|what)|"
               r"ask\s+(?:the\s+team|around|internally)|sort\s+(?:it|this)\s+out|take\s+a\s+look|have\s+a\s+look)\b", re.I),
    re.compile(r"\b(?:get|come|circle|loop|revert)\s+back\s+to\s+you\b", re.I),
    re.compile(r"\b(?:check|confirm)\s+(?:with|internally\s+with)\s+(?:the|my|our)\s+team\b", re.I),
    re.compile(r"\b(?:will|i'?ll|we'?ll)\s+(?:let\s+you\s+know|keep\s+you\s+posted|update\s+you|send\s+(?:it|that|them)\s+(?:over\s+)?(?:shortly|soon|later|once))\b", re.I),
    re.compile(r"\bonce\s+(?:i|we)\s+(?:have\s+)?(?:checked|confirmed|looked\s+into|heard\s+back)\b", re.I),
]


def _unquoted(body: str) -> str:
    keep = []
    for line in (body or "").splitlines():
        if line.lstrip().startswith(">"):
            continue
        if re.match(r"\s*On .{5,120} wrote:\s*$", line):
            break
        keep.append(line)
    return "\n".join(keep)


def screen(body: str) -> list[str]:
    """Return the deferral sentences found in the unquoted body (recall-first)."""
    text = _unquoted(body)
    hits: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        s = sentence.strip()
        if s and any(rx.search(s) for rx in _DEFERRAL_RES) and s not in hits:
            hits.append(s[:240])
    return hits


def build_prompt(body: str, subject: str, hits: list[str]) -> str:
    return f"""You are reviewing an email draft an AI assistant wrote for the owner
before it is sent. Flag promises to check later when the assistant can
complete the work now with its existing permissions.

Assess only the tools and permissions actually available to the assistant. These may include email, messaging,
shared files, the owner's CRM, issue tracker, websites, web search,
read-only calendars, and a knowledge vault. Within those permissions, it can look things up, verify facts, check a page or system,
place a link on our own sites, write or attach a document, prepare a file and update records BEFORE the email goes out.

FAIL the draft if any sentence promises to check, look into, find out, confirm, verify, ask around, review, follow up,
or get back / come back later on something an agent could do or find out right now with that access, so the email
could instead state the result or say it is done. "I'll check with the team" FAILS when the answer is something the
agent could have looked up or done itself.

PASS a deferral only when it genuinely waits on something an agent cannot do: a decision only Owner or another named
person can make (pricing, legal terms, hiring, strategy, a commitment of money or time), a third party's action, or a
future event (for example "I'll send the recording after Thursday's call"). Also PASS polite closers that promise
nothing specific ("let me know if you have questions").

Flagged sentences (from a broad phrase screen; judge each on meaning, and also catch any the screen missed):
{json.dumps(hits, indent=1)}

Subject: {subject}
Draft:
<<<
{_unquoted(body)[:6000]}
>>>

Reply with JSON only:
{{"verdict": "pass" | "fail", "findings": [{{"sentence": "...", "why": "...", "do_now": "what the agent should do first and then state in the email"}}]}}
"""


def _load_failover():
    spec = _ilu.spec_from_file_location("agent_failover", _AF_PATH)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _parse(stdout: str) -> dict | None:
    for c in reversed(re.findall(r"\{.*\}", stdout or "", re.S)):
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
            "--ignore-user-config", "--model", JUDGE_MODEL,
            "-c", f'model_reasoning_effort="{JUDGE_EFFORT}"',
            "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "-C", str(VAULT),
        ],
        timeout_sec=TIMEOUT_SEC,
        replay_safe=True,
        light=True,
    )
    if not ok:
        return {"error": f"backend failure: {err}", "agent": agent}
    v = _parse(out)
    if v is None:
        return {"error": "unparseable judge output", "agent": agent}
    v["agent"] = agent
    return v


def judge(body: str, subject: str = "", hits: list[str] | None = None) -> dict:
    hits = screen(body) if hits is None else hits
    prompt = build_prompt(body, subject, hits)
    key = hashlib.sha256((JUDGE_VERSION + "\0" + prompt).encode()).hexdigest()
    cache_file = CACHE_DIR / f"{key}.json"
    if cache_file.exists():
        try:
            return {**json.loads(cache_file.read_text()), "cached": True}
        except Exception:
            pass
    with cf.ThreadPoolExecutor(max_workers=SAMPLES) as ex:
        samples = list(ex.map(lambda _: _one_sample(prompt), range(SAMPLES)))
    errors = [s["error"] for s in samples if "error" in s]
    answered = [s for s in samples if "error" not in s]
    real_fail = any(str(s.get("verdict", "")).lower() != "pass" for s in answered)
    status = "fail" if real_fail else ("unavailable" if errors else "pass")
    findings: list = []
    for s in answered:
        for f in s.get("findings") or []:
            if f not in findings:
                findings.append(f)
    res = {"status": status, "findings": findings[:6], "errors": errors, "hits": hits}
    if status == "pass" and not errors:  # only passes are cached
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(res))
    return res


def check_no_deferred_agent_work(body: str, subject: str = "", use_judge: bool = True) -> list[dict]:
    """Gate entry point. Returns email_qa_gate style findings."""
    hits = screen(body)
    if not hits:
        return []
    if not use_judge or os.environ.get("DEFERRED_ACTION_JUDGE_OFF") == "1":
        return [{"id": "deferred_agent_work_screen", "severity": "warn",
                 "msg": "Draft promises to check or come back later: " + " | ".join(hits[:3])
                        + ". If an agent can do it now, do it first and state the result."}]
    res = judge(body, subject, hits)
    if res["status"] == "pass":
        return []
    if res["status"] == "unavailable":
        return [{"id": "deferred_agent_work_unjudged", "severity": "block",
                 "msg": "Deferral line(s) found and the judge could not answer (" + "; ".join(res["errors"])[:200]
                        + "). Held, fail closed: " + " | ".join(hits[:3])}]
    detail = "; ".join(f"\"{f.get('sentence', '')[:100]}\" -> {f.get('do_now', '')[:120]}" for f in res["findings"][:3]
                       if isinstance(f, dict))
    return [{"id": "deferred_agent_work", "severity": "block",
             "msg": "Draft promises to check, look into or come back on work an agent can do now. Do it first, then "
                    "state the result (rule no-deferred-agent-work-in-outbound). " + detail}]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--body-file", required=True)
    ap.add_argument("--subject", default="")
    ap.add_argument("--screen-only", action="store_true")
    a = ap.parse_args()
    body = Path(a.body_file).read_text()
    if a.screen_only:
        print(json.dumps({"hits": screen(body)}, indent=1))
        return 0
    findings = check_no_deferred_agent_work(body, a.subject)
    print(json.dumps(findings, indent=1))
    return 1 if any(f["severity"] == "block" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
