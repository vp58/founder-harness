#!/usr/bin/env python3
"""Tool icon lint: every tool a video names must show its real icon at that moment.

Whenever a video mentions external tools, it must grab the real
icons of those tools and display them in the video. Rule: videos/yourco-studio-shared/ART-DIRECTION.md
"Tools get their real icons". Icon library: videos/yourco-studio-shared/icons (tools.json + ICONS.md).

What it checks, per project (16:9 and 9:16 are separate projects):
  spoken   every tool named in SCRIPT.md narration (lines like "4. **sync** (15.46s to 20.84s): ...") must have
           its library icon visible on screen at some sample from 0.5 s before the line starts to 1 s after it ends
  on-screen every tool named in visible on-screen text must have its icon visible within 1.5 s of that text
An icon counts when an <img> whose src is in assets/icons/ (or a toolIcon tile with data-tool) for that tool is
visible: inside the frame, effective opacity above 0.05, not visibility:hidden. Tools whose names are ordinary
words ("Make", "Box") are marked "lint": false in tools.json and are not matched. The tool's own app window ([data-ui][data-surface="slack"]) counts too.
Waive one element on purpose with
data-qa-allow="tool_icon" and say why in the source.

Usage: python3 tool_icon_qa.py <project> [<project> ...] [--rate 10] [--json-out f.json]
Exit 0 when every mention is covered, 1 otherwise. Runs headless on any computer; renders nothing.
"""
import argparse
import functools
import http.server
import json
import os
import re
import socketserver
import sys
import threading

VAULT = "__HARNESS_HOME__"
TOOLS = os.path.join(VAULT, "videos", "yourco-studio-shared", "icons", "tools.json")

PROBE_JS = r"""
(args) => {
  const W = args.W, H = args.H;
  function eff(e) { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) { const cs = getComputedStyle(n); if (cs.visibility === 'hidden' || cs.display === 'none') return 0; o *= parseFloat(cs.opacity || '1'); if (n.getAttribute && n.getAttribute('data-qa-allow') === 'tool_icon') return -1; } return o; }
  function inFrame(r) { return r.width > 2 && r.height > 2 && r.right > 0 && r.bottom > 0 && r.left < W && r.top < H; }
  const icons = [];
  document.querySelectorAll('img').forEach(im => {
    const src = im.getAttribute('src') || '';
    // The kit's official YourCompany marks (assets/img/yourco-icon-*.svg, yourco-logo-*.svg) are the real yourcompany
    // icon. Without this, every YourCompany video that says "YourCompany" failed once the registry gained a yourcompany
    // entry, although the official logo was on screen.
    const m = src.match(/assets\/icons\/([^\/.]+)\.\w+$/) || (/assets\/img\/yourco-(icon|logo)[\w-]*\.svg$/.test(src) ? [src, 'yourcompany'] : null); if (!m) return;
    const r = im.getBoundingClientRect(); const o = eff(im);
    if (o > 0.05 && inFrame(r)) icons.push(m[1]);
  });
  // the tool's own app window on screen shows the tool better than its icon does (feature_surface_qa checks the window)
  document.querySelectorAll('[data-ui][data-surface]').forEach(w => { if (eff(w) > 0.5 && inFrame(w.getBoundingClientRect())) icons.push(w.getAttribute('data-surface')); });
  const texts = [];
  const walker = document.createTreeWalker(document.getElementById('root') || document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = walker.nextNode())) {
    const s = (n.textContent || '').trim(); if (!s) continue;
    const e = n.parentElement; const o = eff(e); if (o === -1 || o <= 0.05) continue;
    const rg = document.createRange(); rg.selectNodeContents(n); const r = rg.getBoundingClientRect();
    if (!inFrame(r)) continue;
    texts.push(s);
  }
  return { icons: Array.from(new Set(icons)), text: texts.join(' ‖ ') };
}
"""


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def load_tools():
    reg = json.load(open(TOOLS))["tools"]
    pats = []
    # Edge case: "Jira" can match inside "Jira Service Management". A name never matches where it is only the
    # start of a LONGER registered tool name; that longer tool is matched (and needs its own icon) on its own.
    allnames = {x for t in reg for x in [t["name"]] + t.get("aliases", []) + t.get("lint_aliases", [])}
    for t in reg:
        if t.get("lint") is False:
            continue
        # lint_skip_aliases: aliases that are also ordinary words ("Monday" the weekday, e.g., a false positive on
        # "Starts Monday"); they still resolve icons elsewhere but never count as a tool mention here
        skip = set(t.get("lint_skip_aliases", []))
        names = [x for x in [t["name"]] + t.get("aliases", []) + t.get("lint_aliases", []) if x not in skip]
        def _alt(x):
            longer = sorted({y[len(x):] for y in allnames if y.startswith(x + " ") and y not in names}, key=len, reverse=True)
            # Edge case: "Guru" can match inside "Greenlight Guru". Same rule for a longer registered name that ENDS with this one
            pre = sorted({y[:-len(x)].strip() for y in allnames if y.endswith(" " + x) and y not in names})
            lb = "".join("(?<!" + r"\s".join(re.escape(w) for w in q.split()) + r"\s)" for q in pre)
            return lb + r"\s+".join(re.escape(w) for w in x.split()) + "".join("(?!" + r"\s+" + r"\s+".join(re.escape(w) for w in r.split()) + r"(?![A-Za-z0-9]))" for r in longer)   # \s also covers the kit's no-orphan non-breaking space
        rx = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(_alt(x) for x in sorted(set(names), key=len, reverse=True)) + r")(?![A-Za-z0-9])")
        pats.append((t["id"], t["name"], rx))
    return pats


def spoken_mentions(proj, pats):
    out = []
    p = os.path.join(proj, "SCRIPT.md")
    if not os.path.exists(p):
        base = re.sub(r"-vertical$", "", proj)
        p = os.path.join(base, "SCRIPT.md")
    if not os.path.exists(p):
        return out, "no SCRIPT.md"
    for line in open(p).read().splitlines():
        m = re.match(r"\s*\d+\.\s+\*\*[^*]+\*\*\s*\(([\d.]+)s to ([\d.]+)s\):\s*(.+)", line)
        if not m:
            continue
        a, b, text = float(m.group(1)), float(m.group(2)), m.group(3)
        for tid, name, rx in pats:
            if rx.search(text):
                out.append({"tool": tid, "name": name, "t0": a, "t1": b, "where": "voiceover", "text": text.strip()})
    return out, p


def meta(index_html):
    s = open(index_html).read()
    g = lambda k, d: float(re.search(k + r'="([\d.]+)"', s).group(1)) if re.search(k + r'="([\d.]+)"', s) else d
    return int(g("data-width", 1920)), int(g("data-height", 1080)), g("data-duration", 30.0)


def run(proj, rate, pats):
    from playwright.sync_api import sync_playwright
    W, H, DUR = meta(os.path.join(proj, "index.html"))
    handler = functools.partial(_Quiet, directory=proj)
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    samples = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page(viewport={"width": W, "height": H})
        pg.route(re.compile(r".*\.(mp3|wav|m4a|aac)(\?.*)?$"), lambda r: r.abort())
        pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
        pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
        n = int(DUR * rate)
        for i in range(n):
            t = round((i + 0.5) / rate, 3)
            pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
            samples.append((t, pg.evaluate(PROBE_JS, {"W": W, "H": H})))
        b.close()
    srv.shutdown()
    spoken, src = spoken_mentions(proj, pats)
    screen = []
    seen = set()
    for t, s in samples:
        for tid, name, rx in pats:
            if rx.search(s["text"]) and (tid, round(t)) not in seen:
                seen.add((tid, round(t)))
                screen.append({"tool": tid, "name": name, "t0": t, "t1": t, "where": "on screen", "text": rx.search(s["text"]).group(0)})
    findings, covered = [], []
    for m in spoken + screen:
        lo, hi = (m["t0"] - 0.5, m["t1"] + 1.0) if m["where"] == "voiceover" else (m["t0"] - 1.5, m["t1"] + 1.5)
        hit = [t for t, s in samples if lo <= t <= hi and m["tool"] in s["icons"]]
        (covered if hit else findings).append(dict(m, icon_at=hit[0] if hit else None))
    icons_used = sorted({i for _, s in samples for i in s["icons"]})
    return {"project": proj, "script": src, "mentions": len(spoken) + len(screen), "covered": covered,
            "missing": findings, "icons_on_screen": icons_used}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("projects", nargs="+")
    ap.add_argument("--rate", type=float, default=10)
    ap.add_argument("--json-out")
    a = ap.parse_args()
    pats = load_tools()
    res, bad = [], 0
    for pr in a.projects:
        # Per-project subject waiver: a comparison video (e.g., "Best Tool X Alternatives") names its title subject
        # in the headline and hook but by design never shows it on the shelf. look.json
        # "tool_icon_subject_waiver" (written in the project config from the video spec) lists those ids;
        # they are skipped for this project only, every other tool is still linted.
        waive = set()
        lp = os.path.join(os.path.abspath(pr), "look.json")
        if os.path.exists(lp):
            try:
                waive = set(json.load(open(lp)).get("tool_icon_subject_waiver") or [])
            except Exception:
                waive = set()
        if waive:
            print("tool_icon_qa: %s waives title-subject tools %s" % (os.path.basename(pr), ", ".join(sorted(waive))))
        r = run(os.path.abspath(pr), a.rate, [x for x in pats if x[0] not in waive])
        res.append(r)
        # collapse repeated on-screen samples into one line per tool
        miss = {}
        for m in r["missing"]:
            miss.setdefault((m["tool"], m["where"]), m)
        status = "PASS" if not miss else "FAIL"
        bad += bool(miss)
        print("%s %s: %d tool mentions, %d without an icon; icons on screen: %s" % (status, os.path.basename(pr), r["mentions"], len(miss), ", ".join(r["icons_on_screen"]) or "none"))
        for (tid, where), m in sorted(miss.items(), key=lambda x: x[1]["t0"]):
            print("   %6.2fs  %-9s %-18s no %s icon visible  | %s" % (m["t0"], where, m["name"], tid, m["text"][:90]))
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=1)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
