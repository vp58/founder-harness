#!/usr/bin/env python3
"""critique_stills.py <project-dir> <out-dir> t1 t2 ... : seek a HyperFrames project's registered GSAP timeline
(window.__timelines.main) and screenshot each time at 1080x1920, in seconds, no full render. Feeds the scored critique
loop in ../../SKILL.md section 4c. Change the viewport for 16:9 projects with CRIT_W/CRIT_H env vars.
Gotcha: a GSAP timeline is a thenable, so never return it from page.evaluate (it awaits the paused timeline forever)."""
import http.server, os, sys, threading, functools
from playwright.sync_api import sync_playwright

proj, out = os.path.abspath(sys.argv[1]), sys.argv[2]
times = [float(t) for t in sys.argv[3:]]
os.makedirs(out, exist_ok=True)
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


H = functools.partial(Q, directory=proj)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    pg = b.new_page(viewport={"width": int(os.environ.get("CRIT_W", 1080)), "height": int(os.environ.get("CRIT_H", 1920))})
    pg.goto("http://127.0.0.1:%d/index.html" % port)
    pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=60000)
    pg.evaluate("document.fonts.ready.then(() => 1)")
    pg.wait_for_timeout(1500)
    for t in times:
        pg.evaluate("t => { window.__timelines.main.seek(t, true); return 1; }", t)
        pg.wait_for_timeout(120)
        pg.screenshot(path=os.path.join(out, "t%05.2f.png" % t))
    b.close()
srv.shutdown()
print("ok", len(times))
