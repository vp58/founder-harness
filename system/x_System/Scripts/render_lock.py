#!/usr/bin/env python3
"""Shared render pool: limits concurrent video renders per host to what the machine can carry (serial by default).

History
  - Unbounded parallel renders can saturate memory and swap, so video renders share a host-wide lock
    (one render at a time by default to keep memory pressure under control).
  - Raising RENDER_SLOTS turns the single lock into a pool of N
    parallel slots. A render starts immediately while a slot is free; only renders beyond N wait.

How it works
  - N slots (configured by RENDER_SLOTS, serial by default). Each slot is an flock'd file
    ~/.cache/harness/render-slot-<i>.lock, so a crashed runner frees its slot automatically.
  - A render that started WITHOUT the pool (an old runner) still counts against the N slots, so the total number of
    renders on the host stays at N or less. Nothing is paused or killed.
  - Each render runs at lower priority (nice 10) so interactive work, Discord, and the keychain stay responsive.
  - Each hyperframes render is capped at WORKERS_PER_RENDER capture workers (default 3) unless the caller already
    passed --workers, so N renders x 3 workers stays inside the CPU budget (HyperFrames' own "auto" picks 6 each).
  - Safety net, not a queue: a NEW render waits only while the host is in real trouble (1-minute load above 8x the
    CPU count, or swap more than 95% full with under 4 GB free RAM). Under normal load this never triggers.

Usage
  render_lock.py run --label "Demo video 16:9" -- npx --yes hyperframes@0.8.78 render -o out.mp4 .
  render_lock.py status
  Python: from render_lock import render_lock;  with render_lock("label"): subprocess.run([...])
  (the name render_lock is kept so existing runners need no change)
  - Renders queue serially by default: ONE render at a time
    per host, first in first out. Every render path (HyperFrames,
    Remotion, ffmpeg edit scripts, ElevenLabs reruns, and any scheduled YourProduct or YourCompany video crons) goes through
    `render_lock.py run` or `render_lock.py submit`. Waiters take a ticket in ~/.cache/harness/render-queue/
    and start strictly in ticket order. A render that started outside the queue (an old runner, a bare ffmpeg
    encode, an edit.py) counts as busy, so the queue waits for it to finish. Nothing is killed.
    Nested calls are free: a render already holding the queue sets RENDER_QUEUE_HELD=1 for its children.
    `adopt` serializes renders that were already running in parallel: it pauses all but the oldest (SIGSTOP,
    never kill) and resumes the next one when the current one exits.
    `submit` drops a job into ~/.cache/harness/render-queue/jobs/; the com.harness.render-queue
    LaunchAgent runs `drain` through run-cron.sh every minute and runs those jobs one at a time.
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is
import argparse, contextlib, fcntl, json, os, re, subprocess, sys, time

LOCK_DIR = os.path.expanduser(os.environ.get("RENDER_LOCK_DIR", "~/.cache/harness"))
# Serial by default. Do not raise without the owner's approval.
ON_MINI = os.uname().nodename.split(".")[0].lower() == "mac-mini"
SLOTS = 1 if ON_MINI else int(os.environ.get("RENDER_SLOTS", "1"))
QUEUE_DIR = os.path.join(LOCK_DIR, "render-queue")
JOBS_DIR = os.path.join(QUEUE_DIR, "jobs")
WORKERS_PER_RENDER = int(os.environ.get("RENDER_WORKERS", "3"))
NICE = int(os.environ.get("RENDER_NICE", "10"))
CPUS = os.cpu_count() or 8


def _say(msg):
    print("[render_pool %s] %s" % (time.strftime("%H:%M:%S"), msg), file=sys.stderr, flush=True)


def _ps():
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,command="], capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        a = line.strip().split(None, 2)
        # a process whose argv contains a newline spills onto extra ps lines; skip those continuations
        if len(a) == 3 and a[0].isdigit() and a[1].isdigit():
            rows.append((int(a[0]), int(a[1]), a[2]))
    return rows


_NOT_A_RENDER = re.compile(r"^(\S*/)?((ba|z)?sh\s+-c|claude\b|codex\b|grep\b|rg\b|ps\b|python\S*\s+-c\b)|claude -p|codex exec"
                           # Exclude router and agy text jobs whose prompt mentions a render so they do not pause real encodes
                           r"|/router/route\.py\s+run\b|^(\S*/)?agy\s|/agents/agy\.sh\s")


def _READ_ONLY(c):
    """an ffmpeg that only decodes a video into a raw pipe for a checker to read, never an encode.
    Counting QA decodes as renders deadlocks the queue: adopting and pausing them holds the slot shut while the gate
    waits for its paused decodes and every queued encode waits for the gate."""
    return bool(re.search(r"-f\s+(rawvideo|f32le|s16le|image2pipe)\s+(-|pipe:1?)\s*$", c)
                and not re.search(r"-c:v\b|-vcodec\b|libx26[45]|prores", c))


def _render_roots(rows):
    """top-level render processes (hyperframes, remotion, video ffmpeg encodes, video edit scripts), one per render.
    Agent processes (claude, codex) and shells whose argv merely mentions a render are never renders."""
    rows = [r for r in rows if not _NOT_A_RENDER.search(r[2])]
    # Remote render wrappers waiting for a slot and ssh sessions running a render
    # on another host carry "hyperframes ... render" in their args too. Counting them as local renders outside the pool
    # can deadlock local renders by reporting all slots busy when nothing is actually rendering locally.
    pids = {p for p, _, c in rows if "hyperframes" in c and re.search(r"\brender\b", c) and "render_lock.py" not in c
            and "chrome" not in c and not re.search(r"(^|/)render\.py\b|\brender\.py\s", c)
            and not re.match(r"^(\S*/)?ssh\s", c)}
    # Also count Remotion renders, video ffmpeg encodes, and video edit/build scripts so any render that
    # bypasses the queue still makes queued renders wait rather than running concurrently.
    for p, _, c in rows:
        if "render_lock.py" in c or "chrome" in c.lower():
            continue
        if re.search(r"remotion\b.*\brender\b", c) and not re.match(r"^(\S*/)?ssh\s", c):
            pids.add(p)
        elif re.match(r"^(\S*/)?ffmpeg\s", c) and re.search(r"(-c:v|-vcodec|libx26[45]|prores|\.(mp4|mov|webm)\b)", c) \
                and not re.search(r"-f\s+null|-frames:v\s+1\b|-vframes\s+1\b", c) and not _READ_ONLY(c):
            pids.add(p)
        elif re.search(r"videos/[^ ]+/(edit|render|build|assemble|master)[^ /]*\.py\b", c):
            pids.add(p)
    parent = {p: pp for p, pp, _ in rows}
    def _has_root_ancestor(p):
        x = parent.get(p)
        for _ in range(12):
            if x in pids:
                return True
            if not x:
                return False
            x = parent.get(x)
        return False
    return {p for p in pids if not _has_root_ancestor(p)}


def _pool_children(rows):
    """renders started through this pool (their ancestor is a render_lock.py process)"""
    parent = {p: pp for p, pp, _ in rows}
    pool = {p for p, _, c in rows if "render_lock.py" in c}
    out = set()
    for r in _render_roots(rows):
        x = parent.get(r)
        for _ in range(12):
            if x in pool:
                out.add(r); break
            if not x:
                break
            x = parent.get(x)
    return out


def _swap():
    try:
        s = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout
        tot = float(re.search(r"total = ([\d.]+)M", s).group(1)); used = float(re.search(r"used = ([\d.]+)M", s).group(1))
        vm = subprocess.run(["vm_stat"], capture_output=True, text=True).stdout
        page = int(re.search(r"page size of (\d+)", vm).group(1))
        free = sum(int(re.search(r"%s:\s+(\d+)" % k, vm).group(1)) for k in ("Pages free", "Pages inactive", "Pages speculative"))
        return (used / tot if tot else 0.0), free * page / 2**30
    except Exception:  # noqa: BLE001
        return 0.0, 99.0


def _host_in_trouble():
    load = os.getloadavg()[0]
    swap_frac, free_gb = _swap()
    # macOS load average counts threads waiting on disk too (e.g., iCloud sync or swap), so it sometimes
    # reads 100+ while the CPUs are half idle. Only an extreme reading counts as trouble; memory is the real limit.
    if load > 8.0 * CPUS:
        return "load %.0f above %d" % (load, 8 * CPUS)
    if swap_frac > 0.95 and free_gb < 4:
        return "memory: swap %d%% full and %.1f GB free" % (swap_frac * 100, free_gb)
    return None


def _alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _tickets_ahead(mine):
    """live tickets older than mine (FIFO). Dead waiters' tickets are swept."""
    n = 0
    base = os.path.basename(mine)
    for t in sorted(os.listdir(QUEUE_DIR)):
        if not t.endswith(".ticket") or t >= base:
            continue
        try:
            pid = int(t.rsplit("-", 1)[1].split(".")[0])
        except ValueError:
            continue
        if _alive(pid):
            n += 1
        else:
            try:
                os.remove(os.path.join(QUEUE_DIR, t))
            except OSError:
                pass
    return n


class _Handoff(Exception):
    pass


# Optional fleet handoff: a render waiting over 60s for a local slot can hand off to a computer labelled "render".
# Active only if the fleet helper script exists and RENDER_FLEET is not "0" (single-machine setups stay local).
# When fleet routing is configured, portable renders try the computers labelled "render" first (one at a time each). If none
# is free, they run on the local queue. remote_render.py owns that routing; set RENDER_FLEET=0 to force local-only.
FLEET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "remote_render.py")


# Stall alert: a render that
# waits longer than RENDER_STALL_ALERT_MIN minutes (default 15) for a slot posts one alert to the configured errors channel, then one
# more every RENDER_STALL_REPEAT_MIN minutes (default 60) while it is still waiting. Best effort, never blocks.
_STALL_SENT = {"n": 0}
SEND = (_HARNESS + "/x_System/Scripts/notify.py")
ERRORS_CHANNEL = "100000000007366903"


def _stall_alert(label, waited, trouble):
    first = float(os.environ.get("RENDER_STALL_ALERT_MIN", "15")) * 60
    repeat = float(os.environ.get("RENDER_STALL_REPEAT_MIN", "60")) * 60
    due = first + _STALL_SENT["n"] * repeat
    if waited < due:
        return
    _STALL_SENT["n"] += 1
    msg = ("Render stalled: %r has waited %d minutes for a render slot on %s%s. It has not started. "
           "Check `remote_render.py status` or move it to a free machine." % (
               label, waited // 60, os.uname().nodename, ("; " + trouble) if trouble else ""))
    _say(msg)
    try:
        subprocess.Popen([sys.executable, SEND, "--channel-id", ERRORS_CHANNEL, "--message", msg],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:  # alert is best effort; the render keeps waiting either way
        _say("stall alert could not be sent: %s" % type(e).__name__)


@contextlib.contextmanager
def render_lock(label="render", slots=None, poll=30, handoff_after=None):
    """Hold one of N render slots for the duration of the block."""
    if os.environ.get("RENDER_QUEUE_HELD") == "1":  # nested call inside a render that already holds the queue
        yield -1
        return
    slots = 1 if ON_MINI else (slots or SLOTS)
    os.makedirs(LOCK_DIR, exist_ok=True)
    os.makedirs(QUEUE_DIR, exist_ok=True)
    t0, said = time.time(), 0
    ticket = os.path.join(QUEUE_DIR, "%019d-%d.ticket" % (time.time_ns(), os.getpid()))
    json.dump({"label": label, "pid": os.getpid(), "since": time.time()}, open(ticket, "w"))
    fh = slot = None
    try:
      while fh is None:
        trouble = _host_in_trouble()
        rows = _ps()
        if os.environ.get("RENDER_IGNORE_OUTSIDE") == "1":
            outside = 0
        else:
            outside = len(_render_roots(rows) - _pool_children(rows))  # renders outside the queue still count
        ahead = _tickets_ahead(ticket)
        if not trouble and not ahead:
            for i in range(max(0, slots - outside)):
                f = open(os.path.join(LOCK_DIR, "render-slot-%d.lock" % i), "a+")
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    fh, slot = f, i
                    break
                except BlockingIOError:
                    f.close()
        if fh is None:
            if handoff_after and time.time() - t0 > handoff_after:
                raise _Handoff()
            if time.time() - said > 60:
                _say("queued %r: %d ahead in line, %d rendering outside the queue%s" % (
                    label, ahead, outside, ("; " + trouble) if trouble else ""))
                said = time.time()
            _stall_alert(label, time.time() - t0, trouble)
            time.sleep(poll)
    finally:
        try:
            os.remove(ticket)
        except OSError:
            pass
    # Transition from the morning's single lock: runners started before the pool existed hold (or wait for) an
    # exclusive flock on render.lock and pause any render that starts while they hold it. Taking a SHARED flock on
    # the same file makes a pool render wait out a still-running legacy holder instead of being paused by it, and
    # keeps legacy waiters from grabbing it underneath pool renders. Once no legacy process is left this is free.
    legacy = open(os.path.join(LOCK_DIR, "render.lock"), "a+")
    try:
        fcntl.flock(legacy, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        _say("waiting for a render started under the old single lock to finish")
        fcntl.flock(legacy, fcntl.LOCK_SH)
    json.dump({"label": label, "pid": os.getpid(), "since": time.time()}, open(os.path.join(LOCK_DIR, "render-slot-%d.json" % slot), "w"))
    _say("slot %d/%d for %r (waited %ds)" % (slot + 1, slots, label, time.time() - t0))
    prev_held = os.environ.get("RENDER_QUEUE_HELD")
    os.environ["RENDER_QUEUE_HELD"] = "1"
    try:
        yield slot
    finally:
        if prev_held is None:
            os.environ.pop("RENDER_QUEUE_HELD", None)
        else:
            os.environ["RENDER_QUEUE_HELD"] = prev_held
        try:
            os.remove(os.path.join(LOCK_DIR, "render-slot-%d.json" % slot))
        except OSError:
            pass
        fcntl.flock(legacy, fcntl.LOCK_UN)
        legacy.close()
        fcntl.flock(fh, fcntl.LOCK_UN)
        fh.close()
        _say("released slot %d (%r)" % (slot + 1, label))


def _with_worker_cap(argv):
    s = " ".join(argv)
    if "hyperframes" in s and re.search(r"\brender\b", s) and "--workers" not in s and "-w" not in argv:
        return argv + ["--workers", str(WORKERS_PER_RENDER)]
    return argv


def _warn_icloud_output(argv):
    """Storage policy: renders never write into iCloud (x_System/Attachments).

    iCloud can sync large renders to other devices and exhaust their storage.
    Warn loudly (not refuse, so an in-flight older job can finish) and point at
    ~/VideoWork via video_work_path.py. disk_watchdog.py reports what slips through.
    """
    for i, tok in enumerate(argv):
        out = None
        if tok in ("-o", "--output", "--out") and i + 1 < len(argv):
            out = argv[i + 1]
        elif tok.startswith("--output="):
            out = tok.split("=", 1)[1]
        if out and any(m in out or m in os.path.realpath(out) for m in ("Mobile Documents", "com~apple~CloudDocs", "x_System/Attachments")):
            _say("WARNING: render output %s is inside iCloud. New video work writes to ~/VideoWork "
                 "(x_System/Scripts/video_work_path.py scratch|master <job>); masters go to Drive." % out)


LINT = (_HARNESS + "/x_System/Skills/marketing/create/video/_contracts/scripts/vertical_layout_lint.py")


def _vertical_preflight(argv, cwd=None):
    """Preflight gate to prevent 9:16 layout failures: a 9:16 HyperFrames project must pass the layout lint
    (platform UI zones, off-frame cards, top-heavy frame, full bleed, end-hold motion) BEFORE it takes a render slot.
    Fails fast with the findings; no bypass flag. Non-vertical projects and non-render commands pass straight through."""
    s = " ".join(argv)
    if "hyperframes" not in s or not re.search(r"\brender\b", s) or not os.path.exists(LINT):
        return 0
    try:
        i = argv.index("render")
    except ValueError:
        return 0
    proj = next((x for x in argv[i + 1:] if not x.startswith("-")), None)
    if not proj:
        return 0
    if cwd and not os.path.isabs(proj):
        proj = os.path.join(cwd, proj)
    if not os.path.exists(os.path.join(proj, "index.html")):
        return 0
    rc = subprocess.call([sys.executable, LINT, proj])
    if rc == 1:
        _say("REFUSED %s: 9:16 layout lint failed (fix the layout, then render)" % proj)
        return 4
    return 0


def _submit(a):
    argv = a.argv[1:] if a.argv and a.argv[0] == "--" else a.argv
    if not argv:
        print("nothing to run", file=sys.stderr); return 2
    os.makedirs(JOBS_DIR, exist_ok=True)
    jid = "%019d-%s" % (time.time_ns(), re.sub(r"[^A-Za-z0-9_.-]+", "-", a.label)[:60])
    job = {"id": jid, "label": a.label, "cwd": a.cwd or os.getcwd(), "argv": argv, "state": "queued",
           "submitted": time.time(), "log": os.path.join(JOBS_DIR, jid + ".log")}
    tmp = os.path.join(JOBS_DIR, jid + ".json.tmp")
    json.dump(job, open(tmp, "w")); os.rename(tmp, os.path.join(JOBS_DIR, jid + ".json"))
    print(jid)
    return 0


def _drain():
    """Run every queued job, oldest first, one at a time. Safe to start every minute: a second drainer exits."""
    os.makedirs(JOBS_DIR, exist_ok=True)
    me = open(os.path.join(QUEUE_DIR, "drain.lock"), "a+")
    try:
        fcntl.flock(me, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("drain already running"); return 0
    ran = 0
    while True:
        queued = []
        for f in sorted(os.listdir(JOBS_DIR)):
            if f.endswith(".json"):
                try:
                    j = json.load(open(os.path.join(JOBS_DIR, f)))
                except Exception:  # noqa: BLE001
                    continue
                if j.get("state") == "queued":
                    queued.append((f, j))
        if not queued:
            print("render queue: ran %d job(s), queue empty" % ran); return 0
        f, j = queued[0]
        path = os.path.join(JOBS_DIR, f)
        j["state"] = "running"; j["started"] = time.time(); json.dump(j, open(path, "w"))
        with open(j["log"], "a") as lg:
            rc = subprocess.call([sys.executable, os.path.abspath(__file__), "run", "--label", j["label"],
                                  "--cwd", j["cwd"], "--"] + j["argv"], stdout=lg, stderr=subprocess.STDOUT)
        j["state"] = "done" if rc == 0 else "failed"; j["rc"] = rc; j["ended"] = time.time()
        json.dump(j, open(path, "w")); ran += 1
        print("render queue: %s rc=%d" % (j["label"], rc))


def _wait(jid):
    path = os.path.join(JOBS_DIR, jid + ".json")
    while True:
        try:
            j = json.load(open(path))
        except FileNotFoundError:
            print("no such job %s" % jid, file=sys.stderr); return 2
        except Exception:  # noqa: BLE001
            j = {}
        if j.get("state") in ("done", "failed"):
            return int(j.get("rc", 1))
        time.sleep(15)


def _tree(pid, rows):
    kids = {}
    for p, pp, _ in rows:
        kids.setdefault(pp, []).append(p)
    out, stack = [], [pid]
    while stack:
        x = stack.pop(); out.append(x); stack.extend(kids.get(x, []))
    return out


def _ages():
    """seconds each process has been running (pids wrap, so pid order is not start order)"""
    out = subprocess.run(["ps", "-axo", "pid=,etime="], capture_output=True, text=True).stdout
    ages = {}
    for line in out.split("\n"):
        a = line.split()
        if len(a) != 2 or not a[0].isdigit():
            continue
        t = a[1]; d = 0
        if "-" in t:
            d, t = t.split("-", 1); d = int(d)
        parts = [int(x) for x in t.split(":")]
        while len(parts) < 3:
            parts.insert(0, 0)
        ages[int(a[0])] = d * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]
    return ages


def _adopt(dry):
    """Renders already running side by side finish one at a time: keep the oldest running, pause (SIGSTOP) the rest,
    resume the next when the current one exits. Never kills anything. Exits when no outside render is left."""
    import signal
    paused = []

    def _resume_all(*_):
        rows = _ps()
        for p in paused:
            for x in _tree(p, rows):
                try: os.kill(x, signal.SIGCONT)
                except OSError: pass
        _say("adopt: stopped, resumed %d paused render(s)" % len(paused))
        sys.exit(0)

    signal.signal(signal.SIGTERM, _resume_all)
    signal.signal(signal.SIGINT, _resume_all)
    while True:
        rows = _ps()
        age = _ages()
        roots = sorted(_render_roots(rows) - _pool_children(rows), key=lambda p: -age.get(p, 0))  # oldest first
        if not roots:
            for p in paused:
                for x in _tree(p, rows):
                    try: os.kill(x, signal.SIGCONT)
                    except OSError: pass
            _say("adopt: no outside renders left"); return 0
        pooled = _pool_children(rows)
        cur = None if pooled else roots[0]  # a queued render is running: every outside render waits for it
        rest = roots if pooled else roots[1:]
        if dry:
            print("would keep %d running, pause %s" % (cur, rest)); return 0
        if cur is not None:
            for x in _tree(cur, rows):
                try: os.kill(x, signal.SIGCONT)
                except OSError: pass
        for r in rest:
            if r not in paused:
                for x in _tree(r, rows):
                    try: os.kill(x, signal.SIGSTOP)
                    except OSError: pass
                paused.append(r); _say("adopt: paused %d until %s finishes" % (r, cur or "the queued render"))
        paused = [p for p in paused if p in rest]
        time.sleep(10)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--label", default="render")
    r.add_argument("--slots", type=int)
    r.add_argument("--cwd")
    r.add_argument("argv", nargs=argparse.REMAINDER)
    sub.add_parser("status")
    sb = sub.add_parser("submit", help="queue a render for the LaunchAgent runner; prints the job id")
    sb.add_argument("--label", default="render")
    sb.add_argument("--cwd")
    sb.add_argument("argv", nargs=argparse.REMAINDER)
    sub.add_parser("drain", help="run queued jobs one at a time (LaunchAgent)")
    w = sub.add_parser("wait", help="block until a submitted job finishes; exit with its code")
    w.add_argument("job")
    ad = sub.add_parser("adopt", help="serialize renders already running in parallel (pause, never kill)")
    ad.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd == "submit":
        return _submit(a)
    if a.cmd == "drain":
        return _drain()
    if a.cmd == "wait":
        return _wait(a.job)
    if a.cmd == "adopt":
        return _adopt(a.dry_run)
    if a.cmd == "status":
        busy = []
        for i in range(SLOTS):
            try:
                busy.append(json.load(open(os.path.join(LOCK_DIR, "render-slot-%d.json" % i)))["label"])
            except Exception:  # noqa: BLE001
                pass
        rows = _ps()
        os.makedirs(QUEUE_DIR, exist_ok=True)
        waiting = [t for t in sorted(os.listdir(QUEUE_DIR)) if t.endswith(".ticket")]
        jobs = []
        if os.path.isdir(JOBS_DIR):
            for f in sorted(os.listdir(JOBS_DIR)):
                if f.endswith(".json"):
                    try:
                        j = json.load(open(os.path.join(JOBS_DIR, f)))
                        if j.get("state") in ("queued", "running"):
                            jobs.append("%s:%s" % (j["state"], j["label"]))
                    except Exception:  # noqa: BLE001
                        pass
        print("waiting in line %d, submitted jobs %s" % (len(waiting), jobs))
        print("slots %d, busy %d %s, renders outside the pool %d, load %.1f, trouble: %s" % (
            SLOTS, len(busy), busy, len(_render_roots(rows) - _pool_children(rows)), os.getloadavg()[0], _host_in_trouble()))
        return 0
    argv = a.argv[1:] if a.argv and a.argv[0] == "--" else a.argv
    if not argv:
        print("nothing to run", file=sys.stderr); return 2
    argv = _with_worker_cap(argv)
    _warn_icloud_output(argv)
    rc = _vertical_preflight(argv, a.cwd)
    if rc:
        return rc
    fleet = not ON_MINI and os.environ.get("RENDER_QUEUE_HELD") != "1" and os.path.exists(FLEET) and os.environ.get("RENDER_FLEET") != "0"
    if fleet:  # Portable renders prefer the secondary render host, then the local serial queue.
        _say("sending %r to the secondary renderer first (remote_render.py)" % a.label)
        return subprocess.call([sys.executable, FLEET, "--label", a.label] + (["--cwd", a.cwd] if a.cwd else []) + ["--"] + argv)
    try:
        with render_lock(a.label, a.slots, handoff_after=60 if fleet else None):
            return subprocess.call(argv, cwd=a.cwd, preexec_fn=lambda: os.nice(NICE))
    except _Handoff:
        _say("local render slots full for 60s; handing %r to the computers that render" % a.label)
        return subprocess.call([sys.executable, FLEET, "--label", a.label, "--"] + argv, cwd=a.cwd)


if __name__ == "__main__":
    sys.exit(main())
