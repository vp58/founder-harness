#!/usr/bin/env python3
"""Render queue must run ONE render at a time, first in first out (serial-queue policy:
renders are queued rather than run in parallel).

Fails if a render starts while another is running, if renders start out of submission order,
or if a nested render call deadlocks against its own parent.
Runs against a private lock dir, so it never waits on or touches real renders.
"""
import json, os, subprocess, sys, tempfile, time, unittest

LOCK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "render_lock.py")


def _env(lockdir):
    e = dict(os.environ, RENDER_LOCK_DIR=lockdir, RENDER_IGNORE_OUTSIDE="1", RENDER_FLEET="0",
             RENDER_STALL_ALERT_MIN="999")
    e.pop("RENDER_SLOTS", None)
    e.pop("RENDER_QUEUE_HELD", None)
    return e


def _job(log, name, secs):
    return [sys.executable, "-c",
            "import time,sys;open(sys.argv[1],'a').write('start %s %%f\\n'%%time.time());time.sleep(%s);"
            "open(sys.argv[1],'a').write('end %s %%f\\n'%%time.time())" % (name, secs, name), log]


def _intervals(log):
    ev = {}
    for line in open(log):
        kind, name, t = line.split()
        ev.setdefault(name, {})[kind] = float(t)
    return ev


def _can_list_processes():
    try:
        return subprocess.run(["ps", "-axo", "pid="], capture_output=True).returncode == 0
    except OSError:
        return False


@unittest.skipUnless(_can_list_processes(), "the queue looks for other renders with ps, which is not allowed here")
class RenderQueueTest(unittest.TestCase):
    def test_run_is_serial_and_fifo(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "events.log")
            procs = []
            for i in range(3):
                procs.append(subprocess.Popen([sys.executable, LOCK, "run", "--label", "t%d" % i, "--"] +
                                              _job(log, "r%d" % i, 1.5), env=_env(d),
                                              stderr=subprocess.DEVNULL))
                time.sleep(0.3)  # distinct ticket order
            for p in procs:
                self.assertEqual(p.wait(timeout=120), 0)
            ev = _intervals(log)
            order = sorted(ev, key=lambda n: ev[n]["start"])
            self.assertEqual(order, ["r0", "r1", "r2"], "renders must start in submission order")
            for a, b in zip(order, order[1:]):
                self.assertGreaterEqual(ev[b]["start"], ev[a]["end"],
                                        "render %s started while %s was still running" % (b, a))

    def test_nested_call_does_not_deadlock(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "events.log")
            inner = [sys.executable, LOCK, "run", "--label", "inner", "--"] + _job(log, "inner", 0.2)
            rc = subprocess.call([sys.executable, LOCK, "run", "--label", "outer", "--"] + inner,
                                 env=_env(d), timeout=60, stderr=subprocess.DEVNULL)
            self.assertEqual(rc, 0)
            self.assertIn("inner", _intervals(log))

    def test_submit_and_drain_are_serial(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "events.log")
            for i in range(3):
                out = subprocess.run([sys.executable, LOCK, "submit", "--label", "q%d" % i, "--"] + _job(log, "q%d" % i, 0.8),
                                     env=_env(d), capture_output=True, text=True, check=True)
                self.assertTrue(out.stdout.strip())
                time.sleep(0.01)
            # two drainers at once: the second must exit and not run anything in parallel
            a = subprocess.Popen([sys.executable, LOCK, "drain"], env=_env(d), stdout=subprocess.DEVNULL)
            time.sleep(0.2)
            b = subprocess.run([sys.executable, LOCK, "drain"], env=_env(d), capture_output=True, text=True)
            self.assertIn("already running", b.stdout)
            self.assertEqual(a.wait(timeout=120), 0)
            ev = _intervals(log)
            order = sorted(ev, key=lambda n: ev[n]["start"])
            self.assertEqual(order, ["q0", "q1", "q2"])
            for x, y in zip(order, order[1:]):
                self.assertGreaterEqual(ev[y]["start"], ev[x]["end"], "queued render %s overlapped %s" % (y, x))
            jobs = [json.load(open(os.path.join(d, "render-queue", "jobs", f)))
                    for f in os.listdir(os.path.join(d, "render-queue", "jobs")) if f.endswith(".json")]
            self.assertTrue(all(j["state"] == "done" for j in jobs))

    def test_default_is_one_slot(self):
        src = open(LOCK).read()
        self.assertIn('os.environ.get("RENDER_SLOTS", "1")', src, "serial is the default; do not raise it")

    def test_read_only_decodes_are_not_renders(self):
        """Read-only QA decodes into a pipe must not be treated as renders or hold a render slot."""
        sys.path.insert(0, os.path.dirname(LOCK))
        import render_lock
        reads = ["ffmpeg -v error -i /a/My cut.mp4 -vf scale=192:108,format=gray -f rawvideo -",
                 "ffmpeg -v error -i /a/x.mp4 -vn -ac 1 -ar 8000 -f f32le -",
                 "ffmpeg -v error -i /a/x.mp4 -f rawvideo pipe:1"]
        encodes = ["ffmpeg -y -i /a/x.mp4 -c:v libx264 -crf 20 /a/out.mp4",
                   "ffmpeg -y -f rawvideo -s 1920x1080 -i - /a/out.mp4",
                   "ffmpeg -i /a/x.mp4 -c:v libx264 -f rawvideo -"]
        self.assertEqual(render_lock._render_roots([(100 + i, 1, c) for i, c in enumerate(reads)]), set())
        self.assertEqual(render_lock._render_roots([(100 + i, 1, c) for i, c in enumerate(encodes)]), {100, 101, 102})


if __name__ == "__main__":
    unittest.main()
