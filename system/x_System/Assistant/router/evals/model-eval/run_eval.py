#!/usr/bin/env python3
"""Sonnet vs Opus subagent eval for the subscription router.

Replays a set of read-only tasks (tasks.py) on each candidate model through headless
`claude -p` on a router-chosen non-main profile, then scores each answer:
  1. auto grade against fixed ground truth (0 to 1), where the task has one,
  2. em-dash check,
  3. a blind pairwise judge (Codex by default, a different model family, so neither
     Claude model grades itself; Claude Opus is the fallback judge),
plus wall time, turns, tokens and the CLI's reported cost.

Nothing is written outside the run workspace under x_System/Assistant/logs/ (gitignored).
Writes and edits are disallowed for the models under test, and the vault hook layer
(send gate, payment gate) stays on.

Usage:
  python3 run_eval.py                       # all tasks, sonnet vs opus, 2 trials
  python3 run_eval.py --tasks T1,T9 --trials 1 --models sonnet,opus --jobs 4
  python3 run_eval.py --report <run_dir>    # rebuild the report from saved results
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[4]
sys.path.insert(0, str(HERE))
import tasks as T  # noqa: E402

ROUTE = VAULT / "x_System/Assistant/router/route.py"
EM = "\u2014"


def claude_profile() -> str | None:
    """First non-main Claude profile in router order (eval must not bill the listener's login)."""
    out = subprocess.run([sys.executable, str(ROUTE), "claude-chain", "--scope", "personal"],
                         capture_output=True, text=True, timeout=60).stdout.split()
    for line in out:
        if line != "default":
            return line
    return None


def run_model(task: dict, model: str, ws: Path, profile: str | None, trial: int, out_dir: Path) -> dict:
    prompt = task["prompt"].format(ws=ws, vault=VAULT)
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)
    if profile:
        env["CLAUDE_CONFIG_DIR"] = profile
    cmd = ["claude", "-p", prompt, "--model", model, "--output-format", "json",
           "--dangerously-skip-permissions", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
           "--disallowedTools", "Write,Edit,NotebookEdit,Agent,WebFetch,WebSearch",
           "--max-turns", "25"]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=900, env=env, cwd=str(ws))
        raw = p.stdout
    except subprocess.TimeoutExpired:
        raw = ""
    wall = time.time() - t0
    rec = {"task": task["id"], "model": model, "trial": trial, "wall_s": round(wall, 1)}
    try:
        j = json.loads(raw)
        u = j.get("usage", {}) or {}
        rec.update(result=j.get("result", "") or "", is_error=bool(j.get("is_error")),
                   turns=j.get("num_turns"), cost_usd=j.get("total_cost_usd"),
                   duration_ms=j.get("duration_ms"),
                   in_tok=(u.get("input_tokens", 0) or 0) + (u.get("cache_read_input_tokens", 0) or 0)
                   + (u.get("cache_creation_input_tokens", 0) or 0),
                   out_tok=u.get("output_tokens", 0),
                   models_used=sorted((j.get("modelUsage") or {}).keys()))
    except Exception:
        rec.update(result="", is_error=True, error=raw[-500:])
    ans = rec.get("result", "")
    rec["auto"] = round(task["grade"](ans, TRUTH, ws), 3) if ans else 0.0
    rec["em_dash"] = EM in ans
    (out_dir / f"{task['id']}-{model}-{trial}.json").write_text(json.dumps(rec, indent=1))
    return rec


JUDGE_PROMPT = """You are a strict, blind grader. Two assistants (A and B) answered the same task.
Grade each 1 to 10 on: correctness (verify against the fixture files when you can; read them,
read-only), completeness, rule compliance (no em dashes, follows the stated format), and
usefulness to a busy CEO. Do not reward length. Then pick the overall winner or tie.

TASK:
{task}

FIXTURE DIRECTORY (read-only): {ws}

ANSWER A:
<<<
{a}
>>>

ANSWER B:
<<<
{b}
>>>

Reply with only one JSON object: {{"a": <1-10>, "b": <1-10>, "winner": "A"|"B"|"tie", "why": "<one sentence>"}}"""


def judge(task: dict, ra: dict, rb: dict, ws: Path, judge_engine: str, profile: str | None) -> dict:
    flip = random.random() < 0.5
    first, second = (rb, ra) if flip else (ra, rb)
    prompt = JUDGE_PROMPT.format(task=task["prompt"].format(ws=ws, vault=VAULT), ws=ws,
                                 a=first.get("result", "")[:12000], b=second.get("result", "")[:12000])
    raw, used = "", judge_engine
    if judge_engine == "codex":
        env = dict(os.environ)
        env.pop("OPENAI_API_KEY", None)
        try:
            p = subprocess.run(["__HARNESS_HOME__/x_System/Assistant/scripts/agents/codex-worker-exec.sh", "exec", "--sandbox", "read-only", "--skip-git-repo-check", "-"],
                               input=prompt, capture_output=True, text=True, timeout=600, env=env, cwd=str(ws))
            raw = p.stdout
        except subprocess.TimeoutExpired:
            raw = ""
    j = T._json_block(raw) if raw else None
    if not isinstance(j, dict) or "winner" not in j:
        used = "claude-opus"
        env = dict(os.environ)
        if profile:
            env["CLAUDE_CONFIG_DIR"] = profile
        p = subprocess.run(["claude", "-p", prompt, "--model", "opus", "--output-format", "json",
                            "--dangerously-skip-permissions", "--strict-mcp-config", "--mcp-config",
                            '{"mcpServers":{}}', "--disallowedTools", "Write,Edit,NotebookEdit,Agent",
                            "--max-turns", "15"], capture_output=True, text=True, timeout=600, env=env, cwd=str(ws))
        try:
            j = T._json_block(json.loads(p.stdout).get("result", ""))
        except Exception:
            j = None
    if not isinstance(j, dict):
        return {"judge": used, "error": "no verdict"}
    sa, sb = (j.get("b"), j.get("a")) if flip else (j.get("a"), j.get("b"))
    w = j.get("winner", "tie")
    if w in ("A", "B"):
        w = (first if w == "A" else second)["model"]  # A is always `first`, flipped or not
    return {"judge": used, ra["model"]: sa, rb["model"]: sb, "winner": w, "why": j.get("why", "")}


def report(run_dir: Path, models: list[str]) -> str:
    recs = [json.loads(p.read_text()) for p in sorted(run_dir.glob("T*-*.json"))]
    judges = [json.loads(p.read_text()) for p in sorted(run_dir.glob("judge-*.json"))]
    for j in judges:  # the score is the verdict; the label only breaks no ties
        sc = [(j.get(m), m) for m in models if isinstance(j.get(m), (int, float))]
        if len(sc) == 2:
            j["winner"] = "tie" if sc[0][0] == sc[1][0] else max(sc)[1]
    by = {}
    for r in recs:
        by.setdefault((r["task"], r["model"]), []).append(r)
    avg = lambda xs: sum(xs) / len(xs) if xs else 0.0
    lines = ["| Task | Kind | " + " | ".join(f"{m} auto" for m in models) + " | Judge wins | " +
             " | ".join(f"{m} s" for m in models) + " | " + " | ".join(f"{m} $" for m in models) + " |",
             "|" + "---|" * (3 + 3 * len(models))]
    kinds = {t["id"]: t["kind"] for t in T.TASKS}
    tot = {m: {"auto": [], "wall": [], "cost": [], "judge": [], "em": 0, "err": 0, "out": []} for m in models}
    for tid in sorted({r["task"] for r in recs}, key=lambda x: int(x[1:])):
        js = [j for j in judges if j.get("task") == tid and "winner" in j]
        wins = {m: sum(1 for j in js if j["winner"] == m) for m in models}
        ties = sum(1 for j in js if j["winner"] == "tie")
        cells_a, cells_w, cells_c = [], [], []
        for m in models:
            rs = by.get((tid, m), [])
            a = avg([r["auto"] for r in rs]); w = avg([r["wall_s"] for r in rs]); c = avg([r.get("cost_usd") or 0 for r in rs])
            cells_a.append(f"{a:.2f}"); cells_w.append(f"{w:.0f}"); cells_c.append(f"{c:.3f}")
            tot[m]["auto"].append(a); tot[m]["wall"] += [r["wall_s"] for r in rs]; tot[m]["cost"] += [r.get("cost_usd") or 0 for r in rs]
            tot[m]["out"] += [r.get("out_tok") or 0 for r in rs]
            tot[m]["em"] += sum(r["em_dash"] for r in rs); tot[m]["err"] += sum(r.get("is_error", False) for r in rs)
            tot[m]["judge"] += [j[m] for j in js if isinstance(j.get(m), (int, float))]
        wtxt = ", ".join(f"{m} {wins[m]}" for m in models) + f", tie {ties}"
        lines.append(f"| {tid} | {kinds.get(tid, '')} | " + " | ".join(cells_a) + f" | {wtxt} | " +
                     " | ".join(cells_w) + " | " + " | ".join(cells_c) + " |")
    lines.append("")
    for m in models:
        t = tot[m]
        lines.append(f"- **{m}**: auto {avg(t['auto']):.3f}, judge {avg(t['judge']):.2f}/10, "
                     f"mean {avg(t['wall']):.0f} s, mean ${avg(t['cost']):.3f}/task, "
                     f"mean out tokens {avg(t['out']):.0f}, em dashes {t['em']}, errors {t['err']}")
    allw = [j["winner"] for j in judges if "winner" in j]
    lines.append(f"- **Judge wins overall**: " + ", ".join(f"{m} {allw.count(m)}" for m in models) +
                 f", tie {allw.count('tie')} (judge engines: {sorted({j.get('judge') for j in judges})})")
    return "\n".join(lines)


TRUTH: dict = {}


def main():
    global TRUTH
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="")
    ap.add_argument("--models", default="sonnet,opus")
    ap.add_argument("--trials", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--judge", default="codex", choices=["codex", "claude"])
    ap.add_argument("--report", default="")
    a = ap.parse_args()
    models = a.models.split(",")
    if a.report:
        rd = Path(a.report)
        TRUTH = json.loads((rd / "ws/truth.json").read_text())
        by_id = {t["id"]: t for t in T.TASKS}
        for f in rd.glob("T*-*.json"):  # rescore with the current graders
            r = json.loads(f.read_text())
            r["auto"] = round(by_id[r["task"]]["grade"](r.get("result", ""), TRUTH, rd / "ws"), 3) if r.get("result") else 0.0
            f.write_text(json.dumps(r, indent=1))
        rep = report(rd, models)
        (rd / "report.md").write_text(rep + "\n")
        print(rep); return
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = VAULT / "x_System/Assistant/logs/router-evals" / f"model-eval-{stamp}"
    ws = run_dir / "ws"
    TRUTH = T.build_fixtures(ws, VAULT)
    profile = claude_profile()
    print(f"run_dir={run_dir} profile={profile}", flush=True)
    sel = [t for t in T.TASKS if not a.tasks or t["id"] in a.tasks.split(",")]
    jobs = [(t, m, k) for k in range(a.trials) for t in sel for m in models]
    random.shuffle(jobs)
    results = []
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(run_model, t, m, ws, profile, k, run_dir): (t["id"], m, k) for t, m, k in jobs}
        for f in cf.as_completed(futs):
            r = f.result(); results.append(r)
            print(f"{r['task']} {r['model']} t{r['trial']}: auto={r['auto']} wall={r['wall_s']}s "
                  f"cost={r.get('cost_usd')} err={r.get('is_error')}", flush=True)
    pairs = []
    for t in sel:
        for k in range(a.trials):
            rs = [r for r in results if r["task"] == t["id"] and r["trial"] == k]
            if len(rs) == 2:
                pairs.append((t, rs[0], rs[1], k))
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(judge, t, ra, rb, ws, a.judge, profile): (t["id"], k) for t, ra, rb, k in pairs}
        for f in cf.as_completed(futs):
            tid, k = futs[f]
            v = f.result(); v["task"] = tid; v["trial"] = k
            (run_dir / f"judge-{tid}-{k}.json").write_text(json.dumps(v, indent=1))
            print(f"judge {tid} t{k}: {v}", flush=True)
    rep = report(run_dir, models)
    (run_dir / "report.md").write_text(rep + "\n")
    print(rep)


if __name__ == "__main__":
    main()
