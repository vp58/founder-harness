#!/usr/bin/env python3
"""ad_queue.py: build ads one at a time, each as its own headless Claude job.

Build ads for different
customer pain points following the system, queued one at a time.
One queue item is one ad. Item N starts only after item N-1 ended, so
only one ad is ever being built, and its renders go through render_lock.py as usual.

A queue is a folder:
  queue.json   settings plus the list of items (see REQUIRED below)
  brief.md     the per-ad prompt, with {{key}} placeholders filled from each item
  wrapup.md    optional prompt run once after the last item
  state.json   written by this script (status, attempts, timings per item)
  logs/        one log per attempt
  done/NN.json written by the ad job as its LAST step (proof the ad shipped)
  blocked/NN.json written by the ad job when it cannot finish (reason inside)
  STOP         touch this file to stop after the current ad

Commands:
  ad_queue.py start <queue_dir>    detach and run (supervised, restarts on a crash)
  ad_queue.py run <queue_dir>      run in the foreground
  ad_queue.py status <queue_dir>   counts, current ad, average time, projected end
  ad_queue.py stop <queue_dir>     stop after the current ad

Proof, not exit codes: an ad counts as done only when its done marker names two
master files that exist and ffprobe reads them at the expected sizes. A job that
exits 0 without that is a failed attempt. A usage-limit refusal is not a failed
attempt: the queue waits and tries the same ad again after the limit resets.
A failed ad is retried once, then again after the last ad;
it is never dropped silently (thread note plus #errors). Three failed ads in a row
stop the queue.
"""
import datetime, fcntl, json, os, signal, subprocess, sys, time

VAULT = os.environ.get("VAULT", "__HARNESS_HOME__")
CLAUDE_SH = os.environ.get("AD_QUEUE_CLAUDE_SH", f"{VAULT}/x_System/Assistant/scripts/agents/claude.sh")  # override for tests only
QUOTA = f"{VAULT}/x_System/Assistant/scripts/agent_quota.py"
SEND = f"{VAULT}/x_System/Scripts/notify.py"
REQUIRED = ("name", "thread_id", "errors_channel", "model", "items")
SIZES = {"master_916": (1080, 1920), "master_45": (1080, 1350)}


def now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def load(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


class Queue:
    def __init__(self, qdir):
        self.dir = os.path.abspath(qdir)
        self.q = load(f"{self.dir}/queue.json")
        if not self.q or any(k not in self.q for k in REQUIRED):
            sys.exit(f"ad_queue: {self.dir}/queue.json is missing or lacks one of {REQUIRED}")
        for d in ("logs", "done", "blocked"):
            os.makedirs(f"{self.dir}/{d}", exist_ok=True)
        self.state = load(f"{self.dir}/state.json", {"items": {}, "notes": []})
        self.total = len(self.q["items"])

    def st(self, n):
        return self.state["items"].setdefault(str(n), {"status": "queued", "attempts": 0, "limit_waits": 0})

    def flush(self):
        self.state["heartbeat"] = now()
        save(f"{self.dir}/state.json", self.state)

    def log(self, msg):
        line = f"{now()} {msg}"
        print(line, flush=True)
        self.state["notes"] = (self.state.get("notes", []) + [line])[-200:]
        self.flush()

    def post(self, channel, text):
        if os.environ.get("AD_QUEUE_NO_POST") == "1":  # tests only
            print(f"[no-post {channel}] {text}", flush=True)
            return
        try:
            r = subprocess.run([sys.executable, SEND, "--channel-id", str(channel), "--message", text],
                               capture_output=True, text=True, timeout=120, cwd=VAULT)
            if r.returncode != 0:
                self.log(f"post to {channel} failed: {(r.stdout + r.stderr)[-300:]}")
        except Exception as e:  # a failed note must never stop the queue
            self.log(f"post to {channel} raised: {e}")

    def thread(self, text):
        self.post(self.q["thread_id"], text)

    def errors(self, text):
        self.post(self.q["errors_channel"], f"[{self.q['name']}] {text}")

    # ---- proof ----
    def done_marker(self, n):
        return load(f"{self.dir}/done/{n:02d}.json")

    def verify(self, n):
        """Return (ok, reason). Reads the marker and the two masters themselves."""
        m = self.done_marker(n)
        if not m:
            return False, "no done marker"
        for k in ("title", "drive_916", "drive_45", "discord_message_id", "master_916", "master_45"):
            if not m.get(k):
                return False, f"done marker lacks {k}"
        for k, (w, h) in SIZES.items():
            p = os.path.expanduser(m[k])
            if not os.path.isfile(p) or os.path.getsize(p) < 500_000:
                return False, f"{k} missing or too small: {p}"
            try:
                out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                      "stream=width,height:format=duration", "-of", "json", p],
                                     capture_output=True, text=True, timeout=60).stdout
                info = json.loads(out)
                s = info["streams"][0]
                dur = float(info["format"]["duration"])
            except Exception as e:
                return False, f"ffprobe could not read {k}: {e}"
            if (s["width"], s["height"]) != (w, h):
                return False, f"{k} is {s['width']}x{s['height']}, expected {w}x{h}"
            if not 12 <= dur <= 60:
                return False, f"{k} runs {dur:.1f} s, outside 12 to 60"
        return True, "ok"

    def credits_used(self):
        tot = 0.0
        for it in self.q["items"]:
            m = self.done_marker(it["n"]) or {}
            try:
                tot += float(m.get("credits_used") or 0)
            except (TypeError, ValueError):
                pass
        return tot

    def last_balance(self):
        bal = None
        for it in self.q["items"]:
            m = self.done_marker(it["n"]) or {}
            if m.get("hf_balance_after") not in (None, ""):
                try:
                    bal = float(m["hf_balance_after"])
                except (TypeError, ValueError):
                    pass
        return bal

    # ---- one job ----
    def prompt(self, template, item):
        with open(f"{self.dir}/{template}") as brief:
            text = brief.read()
        if item:
            text += (
                "\nFor a Higgsfield blocker stop, do not switch providers. Write "
                "blocked/{{nn}}.json with reason, stop_queue true, provider higgsfield, "
                "failure outage or shortage only if confirmed (else other), and submission "
                "none only if confirmed (else pending or unknown). See video/_contracts/"
                "paid-generation-preflight.md, Google AI Ultra. No automatic dispatch."
            )
        vals = dict(item or {})
        vals.update({"total": self.total, "queue_dir": self.dir, "queue_name": self.q["name"],
                     "thread_id": self.q["thread_id"], "errors_channel": self.q["errors_channel"]})
        if item:
            vals["nn"] = f"{item['n']:02d}"
            vals["attempt"] = self.st(item["n"])["attempts"] + 1
        for k, v in vals.items():
            text = text.replace("{{" + k + "}}", str(v))
        return text

    def run_job(self, label, prompt, logpath):
        env = dict(os.environ)
        env.pop("CLAUDE_CONFIG_DIR", None)
        env.update({"VAULT": VAULT, "JOB_NAME": label, "JOB_SCOPE": "company", "AGENT_TASK_TYPE": "video",
                    "AGENT_CLAUDE_MODEL": self.q["model"], "AGENT_CLAUDE_MODEL_STRICT": "1",
                    "AGENT_MAX_TURNS": str(self.q.get("max_turns", 400))})
        if self.q.get("profile", "main") == "main":
            env["ROUTER_DISABLE"] = "1"  # stay on the primary profile without routing failover
        timeout = int(self.q.get("job_timeout_min", 120)) * 60
        with open(logpath, "w") as lf:
            p = subprocess.Popen([CLAUDE_SH, prompt], stdout=lf, stderr=subprocess.STDOUT, cwd=VAULT,
                                 env=env, start_new_session=True)
            self.state["current_pid"] = p.pid
            self.flush()
            try:
                return p.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                for sig in (signal.SIGTERM, signal.SIGKILL):
                    try:
                        os.killpg(p.pid, sig)
                    except ProcessLookupError:
                        break
                    time.sleep(10)
                return 124

    def limited(self, logpath):
        try:
            return subprocess.run([sys.executable, QUOTA, "rate-limited", "--file", logpath],
                                  capture_output=True, timeout=60).returncode == 0 and os.path.getsize(logpath) < 4000
        except Exception:
            return False

    def provider_hold(self, n):
        """Never treat a worker report as authorization or retry an unresolved shot."""
        path = f"{self.dir}/blocked/{n:02d}.json"
        if not os.path.exists(path):
            return None
        marker = load(path)
        if not isinstance(marker, dict) or not marker:
            return "unreadable blocker; verify original job before retry"
        if marker.get("provider") == "higgsfield":
            if marker.get("submission") != "none":
                return "reconcile possible Higgsfield submission before retry"
            if marker.get("failure") in ("outage", "shortage"):
                return ("check direct Google AI Ultra Flow/Veo for eligible shots only; "
                        "separate preflight and approval required, no switch made")
            return "resolve Higgsfield blocker before retry, no provider switch"
        if marker.get("stop_queue") or "submission" in marker:
            return "resolve existing blocker before retry"
        return None

    def run_item(self, item):
        n, s = item["n"], self.st(item["n"])
        while True:
            if os.path.exists(f"{self.dir}/STOP"):
                return "stopped"
            hold = self.provider_hold(n)
            if hold:
                s.update(status="blocked", reason=hold)
                return "stop_queue"
            s.update(status="running", started=now())
            self.state["current"] = n
            try:  # a blocker note from an earlier attempt must not speak for this one
                os.remove(f"{self.dir}/blocked/{n:02d}.json")
            except OSError:
                pass
            logpath = f"{self.dir}/logs/{n:02d}-attempt{s['attempts'] + 1}-{int(time.time())}.log"
            self.log(f"ad {n} of {self.total} ({item['pain']}) start, attempt {s['attempts'] + 1}")
            t0 = time.time()
            rc = self.run_job(f"{self.q['name']}-ad{n:02d}", self.prompt("brief.md", item), logpath)
            mins = (time.time() - t0) / 60
            ok, why = self.verify(n)
            if ok:
                s.update(status="done", ended=now(), minutes=round(mins, 1))
                self.log(f"ad {n} done in {mins:.0f} min: {self.done_marker(n).get('title')}")
                return "done"
            hold = self.provider_hold(n)
            if hold:
                s.update(status="blocked", reason=hold, ended=now())
                self.log(f"ad {n}: {hold}")
                return "stop_queue"
            if self.limited(logpath):
                s["limit_waits"] += 1
                s["status"] = "waiting on usage limit"
                if s["limit_waits"] == 1:
                    self.thread(f"Ad queue paused at ad {n} of {self.total}: the job runner hit its rate limit. "
                                "It restarts by itself when the limit resets. Nothing for you.")
                    self.errors(f"rate limit at ad {n}; retrying every 20 minutes. Log: {logpath}")
                if s["limit_waits"] > 72:
                    s["status"] = "failed"
                    s["reason"] = "usage limit for 24 hours"
                    return "failed"
                self.log(f"ad {n}: usage limit, wait 20 min (wait {s['limit_waits']})")
                time.sleep(int(os.environ.get("AD_QUEUE_LIMIT_WAIT", "1200")))
                continue
            s["attempts"] += 1
            blocked = load(f"{self.dir}/blocked/{n:02d}.json")
            reason = (blocked or {}).get("reason") or f"{why} (exit {rc}, {mins:.0f} min)"
            s.update(status="failed", reason=reason, ended=now())
            self.log(f"ad {n} attempt {s['attempts']} failed: {reason}")
            self.errors(f"ad {n} ({item['pain']}) attempt {s['attempts']} failed: {reason}. Log: {logpath}")
            if blocked and blocked.get("stop_queue"):
                return "stop_queue"
            if s["attempts"] < 2:
                continue  # one immediate retry; the brief tells the job to resume, never pay twice
            return "failed"

    def guard(self, n):
        """Credit guard before each ad. Returns a stop reason or None."""
        cap, floor = self.q.get("credit_cap_total"), self.q.get("credit_floor")
        used, bal = self.credits_used(), self.last_balance()
        if cap and used >= cap:
            return f"the set has used {used:.0f} Higgsfield plan credits, at its cap of {cap}"
        if floor and bal is not None and bal < floor:
            return (f"last Higgsfield balance {bal:.0f} below floor {floor}; "
                    "recheck live balance and prior jobs before a Google AI Ultra "
                    "preflight for eligible shots; no switch made")
        return None

    def run(self):
        lock = open(f"{self.dir}/runner.lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            sys.exit("ad_queue: another runner holds this queue")
        self.log(f"runner up, pid {os.getpid()}, {self.total} items")
        stop, streak = None, 0
        for pass_no in (1, 2):
            for item in self.q["items"]:
                n, s = item["n"], self.st(item["n"])
                if s["status"] == "done":
                    continue
                if self.verify(n)[0]:  # shipped by an earlier run
                    s["status"] = "done"
                    continue
                if pass_no == 2:
                    if s["attempts"] >= 3:
                        continue
                    self.log(f"ad {n}: end-of-queue retry")
                stop = self.provider_hold(n) or self.guard(n)
                if stop:
                    break
                res = self.run_item(item)
                if res in ("stopped", "stop_queue"):
                    stop = "stopped by hand" if res == "stopped" else f"ad {n}: {self.provider_hold(n) or 'queue blocker'}"
                    break
                streak = streak + 1 if res == "failed" else 0
                if res == "failed" and pass_no == 1:
                    self.thread(f"Ad {n} of {self.total} ({item['pain']}) did not finish after two tries. "
                                "The queue moved on and tries it once more at the end.")
                if streak >= 3:  # three ads in a row failing is a broken system, not three bad ads
                    stop = "three ads in a row failed, so the queue stopped instead of burning more runs"
                    break
            if stop:
                break
        done = [i for i in self.q["items"] if self.st(i["n"])["status"] == "done"]
        left = [i for i in self.q["items"] if self.st(i["n"])["status"] != "done"]
        self.state["current"] = None
        if stop and stop != "stopped by hand":
            self.thread(f"Ad queue stopped after {len(done)} of {self.total} ads: {stop}. "
                        f"{len(left)} ads are still queued. Nothing was bought.")
            self.errors(f"queue stopped: {stop}. Done {len(done)}, left {len(left)}.")
        if os.path.exists(f"{self.dir}/wrapup.md") and not self.state.get("wrapup_done") and stop != "stopped by hand":
            logpath = f"{self.dir}/logs/wrapup-{int(time.time())}.log"
            self.log("wrap-up job start")
            rc = self.run_job(f"{self.q['name']}-wrapup", self.prompt("wrapup.md", None), logpath)
            if os.path.exists(f"{self.dir}/done/wrapup.json"):
                self.state["wrapup_done"] = True
            else:
                lines = [f"Ad queue finished: {len(done)} of {self.total} ads are done and posted above."]
                lines += [f"Not done: ad {i['n']} ({i['pain']}): {self.st(i['n']).get('reason', 'not started')}" for i in left]
                self.thread("\n".join(lines))
                self.errors(f"wrap-up job left no marker (exit {rc}). Log: {logpath}")
        self.log(f"runner finished: done {len(done)}, not done {len(left)}")
        self.flush()

    def status(self):
        by = {}
        for it in self.q["items"]:
            by.setdefault(self.st(it["n"])["status"], []).append(it["n"])
        mins = [self.state["items"][k]["minutes"] for k in self.state["items"] if self.state["items"][k].get("minutes")]
        pid = load(f"{self.dir}/runner.pid", {}).get("pid")
        alive = False
        if pid:
            try:
                os.kill(pid, 0)
                alive = True
            except OSError:
                pass
        print(f"queue {self.q['name']}: runner {'alive' if alive else 'not running'} (pid {pid}), heartbeat {self.state.get('heartbeat')}")
        for k, v in by.items():
            print(f"  {k}: {len(v)} {v}")
        print(f"  current: {self.state.get('current')}, credits used {self.credits_used():.1f}, last balance {self.last_balance()}")
        if mins:
            avg = sum(mins) / len(mins)
            left = self.total - len(by.get("done", []))
            eta = datetime.datetime.now() + datetime.timedelta(minutes=avg * left)
            print(f"  average {avg:.0f} min an ad, {left} left, projected end {eta.strftime('%a %I:%M %p')}")


def daemonize(qdir):
    first = os.fork()
    if first:
        os.waitpid(first, 0)
        return
    os.setsid()
    if os.fork():
        os._exit(0)
    out = open(f"{qdir}/runner.log", "a")
    os.dup2(out.fileno(), 1)
    os.dup2(out.fileno(), 2)
    os.close(0)
    save(f"{qdir}/runner.pid", {"pid": os.getpid(), "started": now()})
    for attempt in range(6):  # supervise: restart the runner if it crashes
        rc = subprocess.run([sys.executable, os.path.abspath(__file__), "run", qdir]).returncode
        if rc == 0:
            break
        print(f"{now()} runner exited {rc}, restart {attempt + 1} of 5 in 60 s", flush=True)
        time.sleep(60)
    os._exit(0)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("start", "run", "status", "stop"):
        sys.exit(__doc__)
    cmd, qdir = sys.argv[1], os.path.abspath(sys.argv[2])
    # Routine pause (Owner instruction: "Slow down the pace of
    # creation of these."). While PAUSED.json
    # sits beside this script, no queue starts. Only Owner lifts it; delete the file on their word.
    pause = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PAUSED.json")
    if cmd in ("start", "run") and os.path.exists(pause):
        sys.exit(f"refused: ad queues are paused by Owner ({pause}). Start one only after they say to restart.")
    if cmd == "stop":
        open(f"{qdir}/STOP", "w").write(now())
        print("STOP written: the queue ends after the current ad")
    elif cmd == "status":
        Queue(qdir).status()
    elif cmd == "run":
        Queue(qdir).run()
    else:
        Queue(qdir)  # validate before detaching
        daemonize(qdir)
        time.sleep(2)
        print(f"started: {load(f'{qdir}/runner.pid')}")
