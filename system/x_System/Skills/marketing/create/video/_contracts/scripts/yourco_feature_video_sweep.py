#!/usr/bin/env python3
"""Weekly agentic sweep: find newly released YourCompany features and propose (or build) videos.

Request: "set up a launch agent to run a sweep across slack each week for any new product features
and to propose videos to create." Follow-up: "run a weekly sweep ... and generate videos and add them to the sheet."

Design (fan-out system design rule): "the idea of the entire routine being some
script that just triggers on one keyword or one channel instantly breaks it." The earlier versions of this file
matched launch keywords, then a single channel plus blocklists; both failed. Now:

1. DISCOVER. An agent run (run-cron.sh, Claude first, Codex fallback) follows _contracts/yourco-feature-sweep-agent.md:
   it fans out across every reachable source (help center release notes, all Slack conversations, #announcements,
   every Teams channel, both Gmail accounts, community, GitHub, existing videos), then runs further rounds generated
   from what it found (new feature names, channels, people, systems), and writes a ledger of every search with why it
   ran, every candidate with evidence, and every coverage gap.
2. CHECK COVERAGE. A ledger with fewer than 3 rounds, fewer than 5 source families or fewer than 20 searches fails
   closed: nothing is proposed or built, and the run reports why.
3. JUDGE. yourco_feature_judge.py decides every candidate on its evidence: veto first, two independent judge samples must
   both say FEATURE at high confidence, then an adversarial auditor tries to break each approval. No keyword decides.
   The judge's golden set (real history, both directions) runs first; a regression stops the run.
4. REPORT and, with --make, BUILD each approved feature through yourco-feature-video-build-brief.md.

Propose only by default. Never sends to Slack, Teams, email or YouTube. A failure posts what it has and exits non-zero
so run-cron.sh alerts #errors.

Usage: yourco_feature_video_sweep.py [--days 7] [--dry-run] [--no-state] [--make] [--max-builds 3]
                                 [--ledger existing.json] [--skip-selftest]
"""
import argparse, json, os, re, subprocess, sys, time
from datetime import datetime
from pathlib import Path

VAULT = Path(__file__).resolve().parents[7]
HERE = Path(__file__).resolve().parent
SEND = VAULT / "x_System/Scripts/notify.py"
THREAD = "100000000009775192"  # the feature video thread
RUN_CRON = VAULT / "x_System/Assistant/scripts/run-cron.sh"
AGENT_BRIEF = HERE.parent / "yourco-feature-sweep-agent.md"
BRIEF = HERE.parent / "yourco-feature-video-build-brief.md"
JUDGE = HERE / "yourco_feature_judge.py"
SOURCES = HERE / "yourco_feature_sources.py"
RUNS = Path.home() / ".local/state/harness/yourco-feature-sweep/runs"
STATE = Path.home() / ".local/state/harness/yourco-feature-video-sweep.json"
BUILD_TIMEOUT = 14400  # an earlier build died at the old 2 hour limit with its last render still running
STARTED = time.time()
MIN_ROUNDS, MIN_FAMILIES, MIN_SEARCHES = 3, 5, 20
MUST_READ = ("help", "slack-channel", "linear")  # release notes, launch posts, and what engineering finished
CHECKPOINT = VAULT / "x_System/Assistant/scripts/job_checkpoint.py"
JOB = "yourco-feature-video-sweep"


class Checkpoint:
    """Same-day resume through job_checkpoint.py. Active only under run-cron (JOB_OCCURRENCE_DATE set)."""

    def __init__(self, enabled):
        self.on = bool(enabled and os.environ.get("JOB_OCCURRENCE_DATE") and CHECKPOINT.exists())
        self.steps = {}
        if self.on:
            p = subprocess.run([sys.executable, str(CHECKPOINT), "status", JOB, "--json"], capture_output=True, text=True, timeout=30)
            try:
                self.steps = (json.loads(p.stdout or "{}") or {}).get("steps", {}) if p.returncode == 0 else {}
            except ValueError:
                self.steps = {}
            self.on = p.returncode == 0

    def done(self, step):
        return self.on and self.steps.get(step, {}).get("status") == "done"

    def artifact(self, step):
        path = self.steps.get(step, {}).get("artifact") if self.done(step) else None
        return Path(path) if path and Path(path).exists() else None

    def mark(self, step, status, artifact=None, note=None):
        if not self.on:
            return
        cmd = [sys.executable, str(CHECKPOINT), status, JOB, step]
        if artifact:
            cmd += ["--artifact", str(artifact)]
        if note:
            cmd += ["--note", note]
        subprocess.run(cmd, capture_output=True, text=True, timeout=30)


def window_days(asked):
    """A week whose sweep failed must not lose its features: reach back to the last clean run, plus two days of overlap."""
    last = None
    for f in sorted(RUNS.glob("receipt-*.json"), reverse=True):
        try:
            last = datetime.strptime(json.loads(f.read_text())["date"], "%Y-%m-%d")
            break
        except (ValueError, KeyError, OSError):
            continue
    if last is None:
        return asked
    return max(asked, min(45, (datetime.now() - last).days + 2))


def unfinished_builds():
    """Approved features whose video was started and never delivered. A folder or a zero exit code is not a video."""
    p = subprocess.run([sys.executable, str(SOURCES), "existing"], capture_output=True, text=True, timeout=60)
    try:
        return [r for r in json.loads(p.stdout)["records"] if r["source"] == "unfinished build"]
    except (ValueError, KeyError):
        return []


def discover(days, ledger):
    prompt = ("Read %s and follow it exactly.\nWindow: the last %d days (today is %s).\nWrite the ledger JSON to: %s\n"
              % (AGENT_BRIEF, days, datetime.now().strftime("%A %B %-d, %Y"), ledger))
    env = dict(os.environ, JOB_TIMEOUT_SECS="5400", AGENT_MAX_TURNS=os.environ.get("AGENT_MAX_TURNS", "600"))
    p = subprocess.run([str(RUN_CRON), "yourco-feature-sweep-discovery", prompt], env=env, cwd=str(VAULT))
    return p.returncode


def coverage_problems(led):
    rounds = led.get("rounds") or []
    searches = [s for r in rounds for s in r.get("searches", [])]
    families = {s.get("adapter", "").split()[0] for s in searches if s.get("adapter")}
    probs = []
    if len(rounds) < MIN_ROUNDS:
        probs.append("only %d search rounds (need %d)" % (len(rounds), MIN_ROUNDS))
    if len(families) < MIN_FAMILIES:
        probs.append("only %d source families searched (need %d)" % (len(families), MIN_FAMILIES))
    if len(searches) < MIN_SEARCHES:
        probs.append("only %d searches (need %d)" % (len(searches), MIN_SEARCHES))
    missing = [m for m in MUST_READ if m not in families]
    if missing:
        probs.append("never read: " + ", ".join(missing))
    bad = [c.get("id") for c in led.get("candidates", []) if not any(e.get("url") and e.get("quote") for e in c.get("evidence", []))]
    if bad:
        probs.append("candidates without a cited source: " + ", ".join(map(str, bad)))
    return probs, rounds, searches, families


def summary_lines(led, rounds, searches, families):
    terms = set()
    for s in searches:
        m = re.search(r"--(?:terms|search|query)\s+(?:\"([^\"]+)\"|'([^']+)'|(\S+))", s.get("args", ""))
        if m:
            terms |= {t.strip().lower() for t in (m.group(1) or m.group(2) or m.group(3)).split(",") if t.strip()}
    learned = sum(1 for s in searches if s.get("derived_from") not in (None, "", "seed"))
    return ["**Searched:** %d searches over %d rounds, %d source types, %d distinct terms. %d searches came from leads found mid-run."
            % (len(searches), len(rounds), len(families), len(terms), learned),
            "**Sources:** " + ", ".join(led.get("sources_covered", [])),
            ] + (["**Gaps:** " + "; ".join(led["coverage_gaps"])] if led.get("coverage_gaps") else [])


def sanitize_error_detail(text, limit=400):
    """Strip local paths, raw tracebacks, and raw JSON before posting an error to Discord."""
    raw = str(text or "").strip()
    if not raw:
        return "no error output captured"
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if any(ln.startswith("Traceback (most recent call last)") for ln in lines):
        lines = [lines[-1]]
    cleaned = " ".join(lines)
    cleaned = re.sub(r"/Users/[^\s\"'`,;)]+", "<local-path>", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[-limit:]


def format_selftest_failure(stdout, stderr):
    """Turn selftest output into a clean human-readable Discord note (never raw JSON or empty body)."""
    header = "**The weekly feature sweep stopped: the judge failed its own test on past cases.**"
    try:
        data = json.loads(stdout or "")
    except ValueError:
        data = None
    if isinstance(data, dict) and data.get("failures"):
        lines = [header, ""]
        lines.append("%d of %d past cases missed:" % (len(data["failures"]), data.get("cases") or len(data["failures"])))
        for f in data["failures"]:
            reason = sanitize_error_detail(f.get("reason") or "no reason given", limit=320)
            lines.append("- **%s**: expected %s, got %s (%s)" % (f.get("id", "unknown"), f.get("expected", "?"), f.get("got", "?"), reason))
        return "\n".join(lines)[:1800]
    detail = sanitize_error_detail(stderr or stdout or "no output from judge", limit=600)
    return "%s\n\nJudge error: %s" % (header, detail)


def write_receipt(date_str, ledger, verdicts_path, candidates_count, approved_titles, built_titles, posted):
    """Atomic end-asset receipt read by job-verify.d/yourco-feature-video-sweep so weekly-catchup does not refire."""
    RUNS.mkdir(parents=True, exist_ok=True)
    receipt = RUNS / ("receipt-%s.json" % date_str)
    tmp = receipt.with_suffix(".tmp")
    payload = {
        "job": JOB,
        "date": date_str,
        "finished_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "ledger": str(ledger),
        "verdicts": str(verdicts_path),
        "candidates": candidates_count,
        "approved": list(approved_titles),
        "built": list(built_titles),
        "posted": bool(posted),
        "errors": [],
    }
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, receipt)
    return receipt


def post(msg, dry):
    if dry:
        print(msg)
        return 0
    p = subprocess.run([sys.executable, str(SEND), "--channel-id", THREAD, "--message", msg], capture_output=True, text=True)
    print(p.stdout[-300:])
    if p.returncode:
        print(p.stderr[-500:], file=sys.stderr)
    return p.returncode


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-state", action="store_true")
    ap.add_argument("--make", action="store_true", help="build, QA, catalog and queue each approved feature video")
    ap.add_argument("--max-builds", type=int, default=3)
    ap.add_argument("--ledger", help="reuse an existing discovery ledger instead of running discovery")
    ap.add_argument("--skip-selftest", action="store_true")
    a = ap.parse_args()
    RUNS.mkdir(parents=True, exist_ok=True)
    # A same-day retry reuses the finished self-test, discovery, verdicts and report instead of rerunning them.
    ck = Checkpoint(not (a.dry_run or a.no_state or a.ledger))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    errors = []

    if not a.skip_selftest and not ck.done("selftest"):
        ck.mark("selftest", "start")
        st = subprocess.run([sys.executable, str(JUDGE), "--selftest"], capture_output=True, text=True, timeout=3600)
        if st.returncode:
            msg = format_selftest_failure(st.stdout, st.stderr)
            post(msg, a.dry_run)
            return 2
        ck.mark("selftest", "done")

    ledger = Path(a.ledger) if a.ledger else (ck.artifact("discover") or RUNS / ("ledger-%s.json" % stamp))
    if not a.ledger and not ck.artifact("discover"):
        ck.mark("discover", "start")
        rc = discover(window_days(a.days), ledger)
        if rc or not ledger.exists():
            errors.append("discovery run failed (rc %s)" % rc)
    try:
        led = json.loads(ledger.read_text())
    except FileNotFoundError:
        why = "; ".join(errors) if errors else "discovery exited without saving the ledger"
        post("**The weekly feature sweep stopped before judging.** Discovery did not finish writing its ledger (%s)." % sanitize_error_detail(why, 240), a.dry_run)
        return 2
    except Exception as e:
        post("**The weekly feature sweep stopped before judging.** Discovery wrote an unreadable ledger (%s)." % sanitize_error_detail(type(e).__name__, 240), a.dry_run)
        return 2
    probs, rounds, searches, families = coverage_problems(led)
    head = summary_lines(led, rounds, searches, families)
    if probs:
        post("\n".join(["**The weekly feature sweep stopped: discovery was too narrow to trust.**", ""] + ["- " + p for p in probs] + [""] + head), a.dry_run)
        return 2
    if not errors:
        ck.mark("discover", "done", artifact=ledger, note="%d candidates" % len(led.get("candidates", [])))

    state = {} if a.no_state or not STATE.exists() else json.loads(STATE.read_text())
    seen, told = set(state.get("proposed", [])), set(state.get("held_told", []))
    saved = ck.artifact("judge")
    # Reused verdicts were judged before this run's state save, so they are not re-filtered by it.
    cands = [] if saved else [c for c in led.get("candidates", []) if c.get("id") not in seen]
    cpath = RUNS / ("candidates-%s.json" % stamp)
    if not saved:
        cpath.write_text(json.dumps(cands, ensure_ascii=False, indent=1))
    vpath = saved or RUNS / ("verdicts-%s.json" % stamp)
    verdicts = json.loads(vpath.read_text()) if saved else []
    if cands:
        ck.mark("judge", "start")
        j = subprocess.run([sys.executable, str(JUDGE), "--candidates", str(cpath), "--out", str(vpath)], capture_output=True, text=True, timeout=3600)
        if j.returncode or not vpath.exists():
            post("**The weekly feature sweep failed at the judge.** Nothing was proposed.\n\nReason: " + sanitize_error_detail(j.stderr or j.stdout, 400), a.dry_run)
            return 2
        verdicts = json.loads(vpath.read_text())
    if not saved:
        ck.mark("judge", "done", artifact=vpath, note="%d verdicts" % len(verdicts))
    yes = [v for v in verdicts if v["decision"] == "FEATURE"]
    no = [v for v in verdicts if v["decision"] != "FEATURE"]
    # Candidate ids change between runs, so a borderline feature is remembered by its first source link.
    first_url = lambda v: next((e["url"] for e in v.get("evidence") or [] if e.get("url")), v["id"])
    held = [v for v in no if v.get("held") and first_url(v) not in told]
    stuck = [] if a.dry_run or a.no_state else unfinished_builds()

    lines = [("**%d new YourCompany features passed the judge.**" % len(yes)) if yes else "**No new YourCompany feature passed the judge this week.**", ""]
    for v in yes:
        url = next((e["url"] for e in v.get("evidence") or [] if e.get("url")), "")
        lines.append("**[%s](%s)**\n%s" % (v["title"], url, v["reason"]))
        lines.append("")
    if held:
        lines.append("**Borderline, your call.** Reply \"make\" plus the name and I build it.")
        lines += ["- [%s](%s)" % (v["title"], first_url(v)) for v in held] + [""]
    if stuck:
        lines.append("**Approved earlier, video never finished:** " + ", ".join(r["title"].replace("yourco-feat-", "").replace("-", " ") for r in stuck) + (". Finishing up to %d now." % a.max_builds if a.make else "."))
        lines.append("")
    lines += head + ["**Judged and dropped:** %d of %d candidates. Reasons are in the run log." % (len(no), len(verdicts)), ""]
    build, later = (yes[:a.max_builds], yes[a.max_builds:]) if a.make else ([], yes)
    # Never rebuild a feature an earlier attempt already handed to the builder.
    build = [v for v in build if v.get("id") not in seen]
    if build:
        lines.append("Building %d now. Each one reports here when it is made, QA'd and in the email queue. Nothing gets sent." % len(build))
    if later and yes:
        lines.append("%d left for next week's run." % len(later) if a.make else 'Reply "make" plus the feature name. I make nothing until you ask.')
    if errors:
        lines += ["", "**Partial sweep:** " + " ".join(errors)]
    if a.dry_run:
        print("\n".join(lines))
        print(json.dumps({"ledger": str(ledger), "verdicts": str(vpath)}))
        return 1 if errors else 0
    # Posting is an outside effect: a retry never posts the same report twice.
    posted = ck.done("post")
    if (yes or errors or held or stuck) and not posted:
        ck.mark("post", "start")
        if post("\n".join(lines), False):
            return 2
        ck.mark("post", "done")
        posted = True
    # Finish what was already approved before starting anything new. Both share the --max-builds cap.
    resume = stuck[:a.max_builds] if a.make else []
    build = build[:max(0, a.max_builds - len(resume))]
    if not a.no_state:
        save_state(seen | {v["id"] for v in (build if a.make else yes)}, told | {first_url(v) for v in held})
    built_titles = []
    for r in resume:
        rc = resume_one(r)
        print(json.dumps({"resumed": r["title"], "rc": rc}))
        if rc:
            errors.append("Could not finish %s (rc %s)" % (r["title"], rc))
    for v in build:
        rc = build_one(v)
        print(json.dumps({"built": v["title"], "rc": rc}))
        if rc:
            errors.append("Build failed for %s (rc %s)" % (v["title"], rc))
        else:
            built_titles.append(v["title"])
    if not errors:
        occ_date = os.environ.get("JOB_OCCURRENCE_DATE") or datetime.now().strftime("%Y-%m-%d")
        write_receipt(occ_date, ledger, vpath, len(led.get("candidates", [])), [v["title"] for v in yes], built_titles, posted)
    return 1 if errors else 0


def save_state(keys, told=()):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"proposed": sorted(keys), "held_told": sorted(told)}))
    os.replace(tmp, STATE)


def resume_one(r):
    return run_build("Read %s. You are FINISHING an approved build that was never delivered, in %s. Do not re-judge it.\n"
                     "Read its CLAIMS.md, STORYBOARD.md and HOLD.md if present. Look for finished renders in ~/VideoWork/masters/%s and reuse them.\n"
                     "If HOLD.md names a blocker, check whether it has cleared. If it has not, change nothing, post nothing and exit 0.\n"
                     "Otherwise run whichever of steps 3 to 7 are missing.\n" % (BRIEF, r["url"], r["title"]))


def build_one(v):
    ev = "\n".join("- %s %s" % (e.get("source"), e.get("url")) for e in v.get("evidence") or [])
    prompt = ("Read %s and follow it exactly for this one YourCompany feature.\n"
              "Feature: %s\nJudge verdict: FEATURE. %s\nEvidence:\n%s\n"
              "Do step 2b first: the video title comes from the Ahrefs keyword lookup, never a template.\n" % (BRIEF, v["title"], v["reason"], ev))
    return run_build(prompt)


def run_build(prompt):
    # Stay inside the job's own time limit, so a build is never killed half way through a render.
    left = int(os.environ.get("JOB_TIMEOUT_SECS") or 10**6) - (time.time() - STARTED) - 300
    if left < 3600:
        print("not enough time left for another build; it resumes on the next run")
        return 75
    # A full build needs far more than claude.sh's default 100 turns (an earlier build died at the cap).
    env = dict(os.environ, JOB_TIMEOUT_SECS=str(int(min(BUILD_TIMEOUT, left))), AGENT_MAX_TURNS=os.environ.get("AGENT_MAX_TURNS", "800"))
    return subprocess.run([str(RUN_CRON), "yourco-feature-video-build", prompt], env=env, cwd=str(VAULT)).returncode


if __name__ == "__main__":
    sys.exit(main())
