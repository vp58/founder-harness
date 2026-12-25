#!/usr/bin/env python3
"""video_model.py: the one reader of ../video-model.json, the model that builds every video.

Owner decision: move video generation to the newer Codex model.
Build steps (concept, script, shot list, build code, review notes) run on Codex with the model in video-model.json,
when quota headroom allows. Picture checks stay on Claude. When Codex is above its headroom on this machine,
signed out or unavailable, the caller falls back to Claude.

  video_model.py model                 print the build model (name from config)
  video_model.py check --job NAME      exit 0 = prefer Codex for this video job now (prints CODEX_MODEL=...),
                                       exit 1 = not a video job or Codex has no headroom (prints why)
  video_model.py codex-cmd             print the codex exec argv as JSON (model and reasoning effort)
"""
import argparse, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(os.path.dirname(HERE), "video-model.json")
VAULT = os.path.abspath(os.path.join(HERE, *[".."] * 7))
SCOPES = os.path.join(VAULT, "x_System/Assistant/router/job-scopes.json")
VIDEO_NAME = re.compile(r"video|explainer|listicle|reel|render-build|ad-film", re.I)


def cfg():
    return json.load(open(CFG))["build"]


def model():
    return cfg()["model"]


def is_video_job(job):
    try:
        if (json.load(open(SCOPES)).get("jobs", {}).get(job) or {}).get("task_type") == "video":
            return True
    except Exception:  # noqa: BLE001
        pass
    return bool(job and VIDEO_NAME.search(job))


def codex_headroom(job="video-build"):
    """(ok, why). Live quota headroom check on this machine."""
    c = cfg()
    try:
        sys.path.insert(0, os.path.join(VAULT, "x_System/Assistant/scripts"))
        import codex_allowance
        blocked, snap = codex_allowance.is_blocked(job=job, alert=False)
        if blocked:
            return False, "codex allowance used up until %s" % snap.get("blocked_until")
        used = max([w.get("used_percent") or 0 for w in (snap.get("windows") or [])] or [0])
        if used >= c.get("headroom_pct", 85):
            return False, "codex %d%% used, over the %d%% headroom kept for other work" % (used, c["headroom_pct"])
        return True, "codex %d%% used" % used
    except Exception as e:  # noqa: BLE001
        return False, "codex allowance unreadable: %s" % type(e).__name__


def codex_cmd(sandbox="workspace-write"):
    c = cfg()
    return ["__HARNESS_HOME__/x_System/Assistant/scripts/agents/codex-worker-exec.sh", "exec", "--model", c["model"], "-c", "model_reasoning_effort=%s" % c.get("reasoning_effort", "medium"),
            "--sandbox", sandbox, "--skip-git-repo-check", "-"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("model")
    ch = sub.add_parser("check"); ch.add_argument("--job", default=os.environ.get("JOB_NAME", ""))
    sub.add_parser("codex-cmd")
    a = ap.parse_args()
    if a.cmd == "model":
        print(model()); return 0
    if a.cmd == "codex-cmd":
        print(json.dumps(codex_cmd())); return 0
    if cfg().get("engine") != "codex":
        print("video build engine is not codex"); return 1
    if not is_video_job(a.job):
        print("not a video job"); return 1
    ok, why = codex_headroom(a.job or "video-build")
    print(("CODEX_MODEL=%s" % model()) if ok else why)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
