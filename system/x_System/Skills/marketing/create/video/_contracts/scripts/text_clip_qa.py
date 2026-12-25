#!/usr/bin/env python3
"""Text clipping / safe-area / occlusion gate (after a report of cropped text: "make sure this is run
through aggressive QA").

Why this exists: a comparison video shipped with a headline sliced by the left frame edge
(the scene rig drifted to 1.1x scale and pushed the headline out of frame) and a label cut by its own card
edge and covered by a pill. Every other gate passed, because none of them measured where the
actual glyphs land relative to the frame, their clipping ancestors, or the things drawn on top of them.

How it works (DOM geometry of the real glyph boxes, every sampled frame)
  1. Seeks the composition headless at --rate samples per second (default 8, i.e. every 0.125 s).
  2. For every visible text node (effective opacity >= 0.5, visibility visible) it takes the Range client rects of the
     glyphs themselves (transforms, scale drift and shakes included) and checks:
       a. frame: any glyph box outside the frame, or inside the --safe-pct margin (default 3% of the short side).
       b. clip: any glyph box outside an ancestor with overflow other than visible (the card it sits in).
       c. occlusion: points along the text's midline whose top hit-test element is an unrelated, opaque element
          (a pill, card or badge drawn over the words).
  3. A defect must persist for >= --min-hold seconds per element and kind, so a word flying in from off frame is not
     a failure, but anything that sits clipped is.
  Opt out for a deliberate effect with data-qa-allow="text_clip" on the element or an ancestor (e.g. a ticker that
  scrolls off frame by design). Never use it to silence a real crop.

Exit 0 = pass, 1 = HIGH findings, 2 = tool error.
Usage: text_clip_qa.py <project-dir> [--json-out F] [--rate 8] [--safe-pct 0.03] [--min-hold 0.25] [--frames-dir D]
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta  # noqa: E402

SCAN_JS = r"""
([W, H, safe]) => {
  const out = [];
  const effOp = (e) => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) { const cs = getComputedStyle(n); if (cs.display === 'none' || cs.visibility === 'hidden') return 0; o *= parseFloat(cs.opacity || '1'); } return o; };
  const allowed = (e) => !!e.closest('[data-qa-allow*="text_clip"]');
  const idOf = (e) => { if (!e.__qid) e.__qid = 'q' + (window.__qn = (window.__qn || 0) + 1); return e.__qid; };
  const walker = document.createTreeWalker(document.getElementById('root') || document.body, NodeFilter.SHOW_TEXT);
  let tn;
  while ((tn = walker.nextNode())) {
    const txt = tn.textContent.trim();
    if (txt.length < 2 || !/[A-Za-z0-9]/.test(txt)) continue;
    const e = tn.parentElement;
    if (!e || allowed(e)) continue;
    if (effOp(e) < 0.5) continue;
    const rg = document.createRange(); rg.selectNodeContents(tn);
    const rects = Array.from(rg.getClientRects()).filter(r => r.width > 1 && r.height > 1);
    if (!rects.length) continue;
    const L = Math.min(...rects.map(r => r.left)), T = Math.min(...rects.map(r => r.top));
    const R = Math.max(...rects.map(r => r.right)), B = Math.max(...rects.map(r => r.bottom));
    const issues = [];
    if (L < -1 || T < -1 || R > W + 1 || B > H + 1) issues.push(['frame', 'outside the frame']);
    else if (L < safe || T < safe || R > W - safe || B > H - safe) issues.push(['safe', 'inside the safe-area margin']);
    for (let a = e; a && a.id !== 'root' && a !== document.body; a = a.parentElement) {
      const cs = getComputedStyle(a);
      if (cs.overflow === 'visible' && cs.overflowX === 'visible' && cs.overflowY === 'visible') continue;
      const ar = a.getBoundingClientRect();
      if (ar.width < 2 || ar.height < 2) continue;
      const tol = 1.5;
      if (L < ar.left - tol || R > ar.right + tol || T < ar.top - tol || B > ar.bottom + tol) { issues.push(['clip', 'cut by its container edge']); break; }
    }
    // occlusion: sample midline points of each line box
    let occ = 0, tot = 0, by = '';
    for (const r of rects) {
      for (const f of [0.08, 0.3, 0.5, 0.7, 0.92]) {
        const x = r.left + r.width * f, y = r.top + r.height * 0.5;
        if (x < 0 || y < 0 || x >= W || y >= H) continue;
        tot++;
        const top = document.elementFromPoint(x, y);
        if (!top || top === e || e.contains(top) || top.contains(e)) continue;
        if (allowed(top)) continue;
        const scA = e.closest('.sc'), scB = top.closest('.sc');
        if (scA && scB && scA !== scB) continue;
        const ob = (top.closest('svg') || top).getBoundingClientRect();
        if (ob.width < 110 && ob.height < 110) continue; // a pointer/cursor or tiny icon passing over, not a covering object // a scene wipe in progress; transition_qa and vision judge wipes
        // walk up from the hit element to the first painted box that is not one of the text's own ancestors
        // (a menu row has no background of its own, but the menu panel it sits in does)
        let painter = null;
        for (let n = top; n && n.nodeType === 1 && !n.contains(e); n = n.parentElement) {
          const cs = getComputedStyle(n), bg = cs.backgroundColor;
          const opaqueBg = bg && bg !== 'transparent' && !/rgba\([^)]*,\s*0(\.0+)?\)$/.test(bg);
          if (opaqueBg || cs.backgroundImage !== 'none' || n.tagName === 'IMG' || n.tagName.toLowerCase() === 'svg') { painter = n; break; }
        }
        if (!painter) continue;
        if (effOp(top) < 0.6) continue;
        occ++; by = (top.textContent || top.className || top.tagName).toString().trim().slice(0, 40);
      }
    }
    if (tot && occ >= 2) issues.push(['occluded', 'covered by "' + by + '"']);
    if (issues.length) out.push({ id: idOf(e), text: txt.slice(0, 60), box: [Math.round(L), Math.round(T), Math.round(R), Math.round(B)], issues });
  }
  return out;
}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--json-out")
    ap.add_argument("--rate", type=float, default=8.0)
    ap.add_argument("--safe-pct", type=float, default=0.03)
    ap.add_argument("--min-hold", type=float, default=0.25)
    ap.add_argument("--frames-dir")
    a = ap.parse_args()
    index_html = os.path.join(a.project, "index.html")
    if not os.path.exists(index_html):
        print("no index.html in", a.project, file=sys.stderr); return 2
    try:
        from playwright.sync_api import sync_playwright
    except Exception as ex:
        print("tool error: playwright unavailable:", ex, file=sys.stderr); return 2
    meta = comp_meta(index_html)
    safe = round(min(meta["W"], meta["H"]) * a.safe_pct)
    dt = 1.0 / a.rate
    agg = {}
    if a.frames_dir:
        os.makedirs(a.frames_dir, exist_ok=True)
    srv = serve(a.project)
    n = 0
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": meta["W"], "height": meta["H"]}, device_scale_factor=1)
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts && document.fonts.ready")
            for i in range(int(meta["DUR"] * a.rate)):
                t = round(i * dt, 3)
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                n += 1
                for r in pg.evaluate(SCAN_JS, [meta["W"], meta["H"], safe]):
                    for kind, why in r["issues"]:
                        k = (r["id"], kind)
                        e = agg.setdefault(k, {"text": r["text"], "kind": kind, "why": why, "times": [], "box": r["box"]})
                        e["times"].append(t)
                        if a.frames_dir and "frame" not in e and len(e["times"]) == 2:
                            fp = os.path.join(a.frames_dir, "clip-%s-%s-%.2f.png" % (r["id"], kind, t))
                            pg.screenshot(path=fp); e["frame"] = fp
            b.close()
    finally:
        srv.shutdown()
    findings = []
    for e in agg.values():
        ts = e["times"]
        # longest run of consecutive samples
        best, run = 1, 1
        for x, y in zip(ts, ts[1:]):
            run = run + 1 if y - x <= dt * 1.5 else 1
            best = max(best, run)
        held = best * dt
        if held < a.min_hold:
            continue
        findings.append({"severity": "high", "kind": e["kind"], "text": e["text"], "t_range": [ts[0], ts[-1]],
                         "held_s": round(held, 2), "box": e["box"], "frame": e.get("frame"),
                         "msg": "%r %s for %.2fs (t=%.2f-%.2f, box %s)" % (e["text"], e["why"], held, ts[0], ts[-1], e["box"])})
    findings.sort(key=lambda f: f["t_range"][0])
    res = {"pass": not findings, "samples": n, "rate": a.rate, "safe_px": safe, "findings": findings}
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=1)
    print(("PASS" if res["pass"] else "FAIL") + " text_clip: %d samples at %g/s, %d finding(s)" % (n, a.rate, len(findings)))
    for f in findings:
        print("  HIGH", f["msg"])
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
