#!/usr/bin/env python3
"""Every reply answers everything the other person asked.

Principle:
Every draft must read the full thread and consider every question, custom request, and
piece of information the other party asked for, answering each one intelligently.
The check is built on judgment and principles rather than brittle keyword rules.

What is at stake: a reply that skips or brushes off what someone asked makes them ask again,
stalls the deal or relationship, and tells them we did not read their message. It cannot be
undone once sent. Example failure: a counterpart asked two follow-up questions in
their latest email. The staged reply sent one requested item and gave a vague deferral
for the new questions, while completely ignoring two earlier questions
they had asked two days earlier in the same thread.

How it works (no keyword lists, a model reads the whole conversation):
1. Read the Gmail thread (sent and received, drafts excluded, quoted text stripped).
2. Two independent model samples list every question, request and piece of information the
   other side asked for that our earlier sent messages have not already answered, then judge
   whether the draft answers each one. An ask counts as answered only when the draft gives the
   information, delivers the thing, or gives a specific, true reason it cannot be met plus what
   is known now. A vague deferral ("I'll get back to you", "I'll send that separately") is not
   an answer.
3. Any sample that finds a missed ask fails the draft, naming each missed ask. A judge that
   cannot answer, or a thread that cannot be read, holds the draft (fail closed).

Rule id: answer-every-ask.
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

HERE = Path(__file__).resolve().parent
VAULT = Path(__file__).resolve().parents[5]
_AF_PATH = VAULT / "x_System/Skills/triage/email/auto-process/scripts/agent_failover.py"
CACHE_DIR = Path.home() / ".cache/harness/ask_coverage_check"
JUDGE_MODEL = os.environ.get("ASK_COVERAGE_JUDGE_MODEL", os.environ.get("VOICE_JUDGE_MODEL", "gpt-5.6-terra"))
JUDGE_EFFORT = os.environ.get("ASK_COVERAGE_JUDGE_REASONING", "low")
TIMEOUT_SEC = int(os.environ.get("ASK_COVERAGE_JUDGE_TIMEOUT", "75"))
JUDGE_VERSION = "2"
SAMPLES = 2
MAX_THREAD_CHARS = 14000


def _unquoted(body: str) -> str:
    keep = []
    for line in (body or "").splitlines():
        if line.lstrip().startswith(">"):
            continue
        if re.match(r"\s*On .{5,160}\bwrote:?\s*$", line):
            break
        keep.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip()


def render_thread(history: list[dict]) -> str:
    """Chronological, sender-labelled, quoted text removed. Newest messages kept if too long."""
    parts = []
    for m in history:
        who = "US (Owner, sent)" if m.get("from_us") else "THEM"
        parts.append(f"--- {who} | {m.get('date', '')}\n{_unquoted(m.get('text', ''))}")
    text = "\n\n".join(parts)
    return text[-MAX_THREAD_CHARS:]


def build_prompt(thread: str, body: str, subject: str) -> str:
    return f"""You are reviewing an email reply an AI assistant drafted for the owner (CEO of YourCompany)
before it is sent. Principle: consider every question, custom request, and piece of information
the other party asked for in the thread and answer each one intelligently.

Step 1. Read the whole conversation below. List every question, request, ask for information, ask for a document,
file, number, confirmation or decision that THEM made and that no earlier US message already answered. Include asks
from older messages that were never answered, not only the latest message. If THEM later narrowed what they still
need (for example "to finish our side, two things"), earlier asks they dropped are no longer open. Ignore pure
pleasantries.

Step 2. For each open ask, decide whether the DRAFT answers it. Answered means the draft gives the information,
delivers or links the thing, makes the decision, or gives a specific, true reason it cannot be met today together
with everything known now (for example a partial number, the years, what the export contains). NOT answered: the
ask is skipped, or the draft only defers ("I don't have that yet", "I'll send that separately", "I'll get back to you")
without giving what is known. A yes/no question needs a direct yes or no. When a number truly needs a step only a
named person can take (for example an admin-only export), the draft answers it if it names that step, gives every
related fact already known, and says when the number follows. Do not invent facts; you are only judging coverage, not accuracy.

Reply "pass" only if every open ask is answered. Otherwise "fail" and list each missed ask.

Subject: {subject}
Conversation (oldest first):
<<<
{thread}
>>>

DRAFT reply:
<<<
{_unquoted(body)[:6000]}
>>>

Reply with JSON only:
{{"verdict": "pass" | "fail", "open_asks": ["..."], "missed": [{{"ask": "...", "from_message_date": "...", "why": "..."}}]}}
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


def judge(history: list[dict], body: str, subject: str = "") -> dict:
    thread = render_thread(history)
    prompt = build_prompt(thread, body, subject)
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
    missed: list = []
    for s in answered:
        for f in s.get("missed") or []:
            if f not in missed:
                missed.append(f)
    res = {"status": status, "missed": missed[:8], "errors": errors}
    if status == "pass" and not errors:  # only passes are cached
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(res))
    return res


def check_asks_answered(account: str, thread_id: str, body: str, subject: str = "",
                        history: list[dict] | None = None) -> list[dict]:
    """Gate entry point. Returns email_qa_gate style findings. Replies only (needs a thread)."""
    if not thread_id and history is None:
        return []
    if os.environ.get("ASK_COVERAGE_JUDGE_OFF") == "1":
        return [{"id": "ask_coverage_unjudged", "severity": "warn",
                 "msg": "Ask-coverage judge switched off; confirm the reply answers everything asked."}]
    if history is None:
        sys.path.insert(0, str(HERE))
        from price_agreement_guard import fetch_history
        history, err = fetch_history(account, thread_id)
        if history is None:
            history, err = fetch_history(account, thread_id)
        if history is None:
            return [{"id": "ask_coverage_unjudged", "severity": "block",
                     "msg": f"Could not read the thread to check the reply answers every ask ({err[:160]}). Held, fail closed."}]
    if not any(not m.get("from_us") for m in history):
        return []  # nothing inbound, nothing asked
    res = judge(history, body, subject)
    if res["status"] == "pass":
        return []
    if res["status"] == "unavailable":
        return [{"id": "ask_coverage_unjudged", "severity": "block",
                 "msg": "The ask-coverage judge could not answer (" + "; ".join(res["errors"])[:200]
                        + "). Held, fail closed."}]
    detail = "; ".join(f"\"{str(m.get('ask', ''))[:140]}\"" for m in res["missed"][:6] if isinstance(m, dict))
    return [{"id": "ask_not_answered", "severity": "block",
             "msg": "The reply does not answer everything they asked. Do the work, then answer each one "
                    "(rule answer-every-ask). Missed: " + detail}]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--body-file", required=True)
    ap.add_argument("--subject", default="")
    ap.add_argument("--account", default="work", choices=["work", "personal"])
    ap.add_argument("--thread-id", required=True)
    a = ap.parse_args()
    findings = check_asks_answered(a.account, a.thread_id, Path(a.body_file).read_text(), a.subject)
    print(json.dumps(findings, indent=1))
    return 1 if any(f["severity"] == "block" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
