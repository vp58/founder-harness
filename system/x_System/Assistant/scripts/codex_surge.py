#!/usr/bin/env python3
"""codex_surge.py: time-boxed Codex-first routing window for cron jobs.

Only when enabled by the owner, use spare Codex subscription allowance first for a set
window, but only on non-video, non-design work. run-cron.sh calls
`codex_surge.py check --job NAME`; exit 0 means "prefer codex for this job".
The window lives in router/codex-surge.json and expires on its own at
active_until. Nothing here touches quota: codex eligibility (including the
100 percent never-credits guard in codex_allowance.py) is still decided by
job_outcome.py quota-status, and claude stays the in-run fallback.

  codex_surge.py check --job NAME   exit 0 prefer codex, 1 no surge for job
  codex_surge.py status             JSON: active, until, exclusions
"""
import argparse, json, os, re, sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROUTER = os.path.join(os.path.dirname(HERE), "router")
SURGE = os.environ.get("CODEX_SURGE_FILE", os.path.join(ROUTER, "codex-surge.json"))
SCOPES = os.path.join(ROUTER, "job-scopes.json")


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None


def active(cfg, ref=None):
    if not cfg or not cfg.get("active_until"):
        return False
    try:
        until = datetime.fromisoformat(cfg["active_until"].replace("Z", "+00:00"))
    except Exception:
        return False
    return (ref or datetime.now(timezone.utc)) < until


def decide(job, cfg, ref=None):
    if not active(cfg, ref):
        return False, "no active surge window"
    job = job or ""
    task_type = ((load(SCOPES) or {}).get("jobs", {}).get(job) or {}).get("task_type")
    if task_type and task_type in cfg.get("excluded_task_types", []):
        return False, "excluded task_type " + task_type
    pat = cfg.get("excluded_name_pattern")
    if pat and re.search(pat, job, re.I):
        return False, "excluded by job name"
    return True, "surge active until " + cfg["active_until"]


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check"); c.add_argument("--job", default=os.environ.get("JOB_NAME", ""))
    sub.add_parser("status")
    a = p.parse_args()
    cfg = load(SURGE)
    if a.cmd == "status":
        print(json.dumps({"active": active(cfg), "active_until": (cfg or {}).get("active_until"),
                          "excluded_task_types": (cfg or {}).get("excluded_task_types")}))
        return 0
    ok, why = decide(a.job, cfg)
    print(why)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
