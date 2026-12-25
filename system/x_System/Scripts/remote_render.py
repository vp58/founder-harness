#!/usr/bin/env python3
"""Send a video render to whichever of your computers is free, or run it here.

With one computer nothing changes: the render joins the local queue (render_lock.py, one at a time).
With more, give the label "render" to each computer that may render and an SSH address to reach it.
Each render then goes to the first of them that is free. If none is free, reachable or labelled, it runs here.

Busy is a real lock, not a guess: a lock here so two jobs never pick the same computer, a lock held on that
computer for the whole render, and a look at its running processes for a render started some other way.
A crashed render frees both locks by itself.

Safety: this computer opens every connection, only to an address you gave, with SSH keys you already set up.
It never prompts, never accepts an unknown host key and never forwards your SSH agent. The other computer
gets no way back in. Files named .env or ending in .pem or .key are not copied.

Only HyperFrames renders (`... hyperframes ... render <project> -o <out>`) can move: the project folder is
copied over, rendered, and the video copied back to the same -o path. Other render commands read local
paths, so they stay in the local queue.

Usage (same tail as render_lock.py run):
  remote_render.py --label "launch 16:9" -- npx --yes hyperframes render <project_dir> -o <out.mp4>
  remote_render.py status      # one line per computer: free, busy or unreachable
Env: RENDER_FLEET=0 renders here only. RENDER_NO_LOCAL=1 waits for a labelled computer instead of rendering here.
"""
import base64, fcntl, os, re, shlex, subprocess, sys, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import network  # noqa: E402

LOCKS = os.path.expanduser("~/.cache/harness")
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ForwardAgent=no",
       "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=30"]
RPATH = "export PATH=/opt/homebrew/bin:/usr/local/bin:$PATH; export FFMPEG_ENCODE_TIMEOUT_MS=5400000"
LOCAL_LOCK = os.path.join(HERE, "render_lock.py")
SEND = os.path.join(HERE, "notify.py")
SKIP = ["--exclude", ".env*", "--exclude", "*.pem", "--exclude", "*.key"]
BUSY = 75  # the guard's exit code when that computer is already rendering

# Runs ON THE OTHER COMPUTER. argv[1] = "probe" or "run"; for "run", argv[2] = folder, argv[3:] = command.
GUARD = r'''
import fcntl, os, re, subprocess, sys
d = os.path.expanduser("~/.cache/harness"); os.makedirs(d, exist_ok=True)
f = open(os.path.join(d, "render-remote.lock"), "a+")
try:
    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    print("BUSY lock"); sys.exit(75)
ps = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout
me = os.getpid()
for line in ps.splitlines():
    p = line.strip().split(None, 1)
    if len(p) < 2 or int(p[0]) == me or "python" in p[1].split()[0] or re.match(r"^(\S*/)?(ssh|bash|zsh|sh|grep)\b", p[1]):
        continue
    c = p[1]
    if (("hyperframes" in c or "remotion" in c) and re.search(r"\brender\b", c) and "chrome" not in c.lower()) or \
       (re.match(r"^(\S*/)?ffmpeg\s", c) and re.search(r"libx26[45]|-c:v|prores", c)):
        print("BUSY process"); sys.exit(75)
if sys.argv[1] == "probe":
    print("FREE"); sys.exit(0)
os.chdir(os.path.expanduser(sys.argv[2]))
sys.exit(subprocess.call(sys.argv[3:]))
'''
_G64 = base64.b64encode(GUARD.encode()).decode()


def say(m):
    print("[remote_render %s] %s" % (time.strftime("%H:%M:%S"), m), file=sys.stderr, flush=True)


def alert(msg):
    say(msg)
    try:
        subprocess.Popen([sys.executable, SEND, "--channel-id", "errors", "--message", msg],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as e:
        say("could not send the alert: %s" % type(e).__name__)


def renderers():
    """[(name, address)] of the other computers that may render. Empty on a single computer."""
    out = []
    for name in network.with_label("render"):
        addr = "" if network.is_this(name) else network.address(name)
        if addr and not addr.startswith("-"):
            out.append((name, addr))
    return out


def guard_cmd(mode, cwd=None, argv=()):
    tail = " ".join(shlex.quote(x) for x in ([mode] + ([cwd] if cwd else []) + list(argv)))
    return "%s; python3 -c \"import base64;exec(base64.b64decode('%s'))\" %s" % (RPATH, _G64, tail)


def probe(addr):
    """'free', 'busy' or 'unreachable: <why>'"""
    try:
        r = subprocess.run(SSH + [addr, guard_cmd("probe")], capture_output=True, text=True, timeout=40)
    except subprocess.TimeoutExpired:
        return "unreachable: no answer in 40 seconds"
    if r.returncode == 0 and "FREE" in r.stdout:
        return "free"
    if r.returncode == BUSY:
        return "busy"
    return "unreachable: ssh exit %d %s" % (r.returncode, (r.stderr or r.stdout).strip()[:200])


def local(label, cmd, cwd=None):
    return subprocess.call([sys.executable, LOCAL_LOCK, "run", "--label", label] + (["--cwd", cwd] if cwd else []) + ["--"] + cmd,
                           env=dict(os.environ, RENDER_FLEET="0"))


def parse(cmd):
    """(project index or None, out index) for a HyperFrames render, else None."""
    if "render" not in cmd or not any("hyperframes" in x for x in cmd):
        return None
    ri = cmd.index("render")
    oi = next((i for i, x in enumerate(cmd) if x in ("-o", "--output")), None)
    if oi is None or oi + 1 >= len(cmd):
        return None
    has_project = ri + 1 < len(cmd) and not cmd[ri + 1].startswith("-")
    return (ri + 1 if has_project else None), oi + 1


def reserve(targets):
    """The first free computer as (name, address, lock file), or None. Also returns every state seen."""
    states = {}
    for name, addr in targets:
        lock = open(os.path.join(LOCKS, "render-send-%s.lock" % re.sub(r"[^\w.-]", "_", name)), "a+")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            states[name] = "busy"
            lock.close()
            continue
        states[name] = probe(addr)
        if states[name] == "free":
            return (name, addr, lock), states
        lock.close()
    return None, states


def send(name, addr, cmd, where, base):
    """Render on one other computer. Raises RuntimeError with the reason when it does not work."""
    pi, oi = where
    proj = os.path.abspath(os.path.join(base, cmd[pi] if pi else "."))
    out = os.path.abspath(os.path.join(base, cmd[oi]))
    rid = "rr/%s-%s" % (time.strftime("%H%M%S"), uuid.uuid4().hex[:6])
    rcmd = list(cmd)
    rcmd[oi] = "out.mp4"
    if pi:
        rcmd[pi] = "project"
    else:
        rcmd.insert(cmd.index("render") + 1, "project")
    try:
        if subprocess.call(SSH + [addr, "mkdir -p VideoWork/%s/project" % rid]) != 0:
            raise RuntimeError("could not make a work folder")
        if subprocess.call(["rsync", "-aL", "--delete"] + SKIP + ["-e", " ".join(SSH), proj + "/", "%s:VideoWork/%s/project/" % (addr, rid)]) != 0:
            raise RuntimeError("could not copy the project over")
        rc = subprocess.call(SSH + [addr, guard_cmd("run", "~/VideoWork/%s" % rid, rcmd)])
        if rc != 0:
            raise RuntimeError("it started another render first" if rc == BUSY else "the render stopped with exit code %d" % rc)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if subprocess.call(["rsync", "-a", "-e", " ".join(SSH), "%s:VideoWork/%s/out.mp4" % (addr, rid), out]) != 0:
            raise RuntimeError("could not copy the video back")
        return out
    finally:
        subprocess.call(SSH + [addr, "rm -rf VideoWork/%s" % rid], stderr=subprocess.DEVNULL)


def main():
    a = sys.argv[1:]
    if a[:1] == ["status"]:
        targets = renderers()
        for name, addr in targets:
            print("%s: %s" % (name, probe(addr)))
        if not targets:
            print("no other computer is set up to render; renders run on %s" % network.this())
        return 0
    label, cwd = "render", None
    while len(a) > 1 and a[0] in ("--label", "--cwd"):
        if a[0] == "--label":
            label = a[1]
        else:
            cwd = a[1]
        a = a[2:]
    cmd = a[1:] if a[:1] == ["--"] else a
    if not cmd:
        print("nothing to run", file=sys.stderr)
        return 2
    where, targets = parse(cmd), renderers()
    if os.environ.get("RENDER_FLEET") == "0" or not where or not targets:
        return local(label, cmd, cwd)
    wait = os.environ.get("RENDER_NO_LOCAL") == "1"
    os.makedirs(LOCKS, exist_ok=True)
    while True:
        got, states = reserve(targets)
        if got:
            break
        seen = "; ".join("%s is %s" % x for x in states.items())
        if all(s.startswith("unreachable") for s in states.values()):
            alert("Render %r could not leave this computer: %s. %s" % (label, seen, "It did not run, because RENDER_NO_LOCAL=1." if wait else "Rendering here instead."))
            return 1 if wait else local(label, cmd, cwd)
        if not wait:
            say("%s; rendering %r here" % (seen, label))
            return local(label, cmd, cwd)
        say("%s; waiting" % seen)
        time.sleep(30)
    name, addr, lock = got
    t0 = time.time()
    say("rendering %r on %s" % (label, name))
    try:
        out = send(name, addr, cmd, where, cwd or os.getcwd())
        say("done on %s in %ds -> %s" % (name, time.time() - t0, out))
        return 0
    except (RuntimeError, OSError) as e:
        alert("Render %r failed on %s: %s. %s" % (label, name, e, "Not tried here, because RENDER_NO_LOCAL=1." if wait else "Rendering here instead."))
    finally:
        lock.close()
    return 1 if wait else local(label, cmd, cwd)


if __name__ == "__main__":
    sys.exit(main())
