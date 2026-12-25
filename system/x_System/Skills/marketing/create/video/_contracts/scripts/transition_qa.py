#!/usr/bin/env python3
"""Transition-spec gate (added after a spec miss).

Why this exists: a storyboard said "shape wipes only", but one cut shipped as a
plain opacity crossfade, which shows a muddy half-and-half frame. Only the vision gate spotted it. This gate
compares every scene change to the written spec, deterministically.

Spec: read from the project's STORYBOARD.md, BRIEF.md and art-direction notes. Any of these phrases turns on the
wipes-only rule: "shape wipes only", "wipes only", "every transition a ... wipe", "no crossfade(s)",
"never crossfade". (Pass --wipes-only to force it.) Without such a phrase the gate still reports crossfades as
INFO and passes.

Detection (runtime, headless): seeks the composition at --rate samples/sec (default 10) and looks at the engine's
scene layers (".sc" elements, or full-frame direct children of #root). A sample is a CROSSFADE when two or more
full-frame scenes are visible at once, at least one of them is partially transparent (opacity between 0.05 and
0.95 through its ancestor chain), and none of them is being revealed by a clip-path (which is what a shape wipe
is). Consecutive crossfade samples merge into one finding with its time range and the two scene ids.

Exit 0 = pass, 1 = a crossfade where the spec says wipes only, 2 = tool error.
Usage: transition_qa.py <project-dir> [--json-out F] [--rate 10] [--wipes-only]
"""
import argparse, glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta  # noqa: E402

SPEC_RX = re.compile(r"shape wipes only|wipes only|every transition (?:is )?an? [^.\n]{0,60}wipe|no cross-?fades?|never cross-?fade", re.I)

SCAN_JS = """
() => {
  const root = document.getElementById('root') || document.body;
  const W = window.innerWidth, H = window.innerHeight;
  let scenes = [...root.querySelectorAll('.sc')];
  if (!scenes.length) scenes = [...root.children].filter(e => { const r = e.getBoundingClientRect(); return r.width >= W * 0.95 && r.height >= H * 0.95; });
  const vis = [];
  for (const sc of scenes) {
    const cs = getComputedStyle(sc);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = sc.getBoundingClientRect();
    if (r.width < W * 0.95 || r.height < H * 0.95) continue;
    let op = 1, a = sc; while (a && a.nodeType === 1) { op *= parseFloat(getComputedStyle(a).opacity || '1'); a = a.parentElement; }
    if (op < 0.05) continue;
    const clip = (cs.clipPath && cs.clipPath !== 'none') || (cs.webkitClipPath && cs.webkitClipPath !== 'none') || (cs.maskImage && cs.maskImage !== 'none');
    vis.push({ id: sc.id || sc.dataset.scene || sc.className || 'scene', op: Math.round(op * 100) / 100, clip: !!clip });
  }
  return vis;
}
"""


def spec_says_wipes_only(proj):
    files = [os.path.join(proj, n) for n in ("STORYBOARD.md", "BRIEF.md", "ART-DIRECTION.md", "look.json")]
    main = re.sub(r"-(vertical|square|4x5|feed)$", "", proj.rstrip("/"))
    if main != proj:
        files += [os.path.join(main, n) for n in ("STORYBOARD.md", "BRIEF.md")]
    for f in files:
        if os.path.exists(f):
            m = SPEC_RX.search(open(f, errors="replace").read())
            if m:
                return os.path.basename(f), m.group(0)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--json-out")
    ap.add_argument("--rate", type=float, default=10.0)
    ap.add_argument("--wipes-only", action="store_true")
    a = ap.parse_args()
    proj = os.path.abspath(a.project)
    idx = os.path.join(proj, "index.html")
    if not os.path.exists(idx):
        print("no index.html in", proj, file=sys.stderr); return 2
    try:
        from playwright.sync_api import sync_playwright
    except Exception as ex:
        print("tool error: playwright unavailable:", ex, file=sys.stderr); return 2
    spec = ("--wipes-only", "forced") if a.wipes_only else spec_says_wipes_only(proj)
    meta = comp_meta(idx)
    events, cur = [], None
    srv = serve(proj)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": meta["W"], "height": meta["H"]})
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            step = 1.0 / a.rate
            for i in range(int(meta["DUR"] * a.rate)):
                t = round(i * step, 3)
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                vis = pg.evaluate(SCAN_JS)
                xfade = len(vis) >= 2 and any(0.05 < v["op"] < 0.95 for v in vis) and not any(v["clip"] for v in vis)
                if xfade:
                    pair = " + ".join(sorted({v["id"] for v in vis}))
                    if cur and t - cur["t1"] <= step * 1.5:
                        cur["t1"] = t
                    else:
                        cur = {"t0": t, "t1": t, "scenes": pair}
                        events.append(cur)
            b.close()
    finally:
        srv.shutdown()
    sev = "high" if spec else "info"
    findings = [{"severity": sev, "t_range": [e["t0"], e["t1"]], "scenes": e["scenes"],
                 "msg": "plain crossfade between %s at t=%.2f-%.2f%s" % (
                     e["scenes"], e["t0"], e["t1"], (" but %s says %r" % (spec[0], spec[1])) if spec else "")}
                for e in events]
    highs = [f for f in findings if f["severity"] == "high"]
    res = {"pass": not highs, "spec": spec, "findings": findings}
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=2)
    if highs:
        print("TRANSITIONS: FAIL, %d crossfade(s) where the spec says wipes only" % len(highs))
        for f in highs:
            print(" -", f["msg"])
        return 1
    print("TRANSITIONS: pass" + (" (%d crossfade(s), no wipes-only rule in the spec)" % len(findings) if findings else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
