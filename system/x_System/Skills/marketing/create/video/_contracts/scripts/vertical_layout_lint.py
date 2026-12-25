#!/usr/bin/env python3
"""Pre-render 9:16 layout lint.

Why this exists: many final-gate runs on 9:16 cuts failed, mostly on findings a
DOM check can see BEFORE a 20 minute render: copy in the Reels/Shorts/TikTok caption band, cards past the frame edge
or outside a wipe, a top-heavy frame whose lower half is empty (a 16:9 layout stacked into 9:16), and an end card
that stops moving in its last second. Each one used to cost a full render plus a vision call to find.

What it checks (headless seek of index.html at --rate samples per second; only on 9:16 compositions, H > W):
  ui_zone     visible text glyphs or UI cards ([data-ui], img) inside the platform UI zones from
              ../vertical-safe-zones.json: the top band, the bottom caption band, and (text only) the right
              action rail. Held >= 0.3 s.
  off_frame   a visible UI card or image straddling the frame edge for >= 0.5 s (exits must finish inside the
              frame or be fully covered by the wipe).
  top_heavy   all visible content sits in the upper part of the frame (content bottom above min_bottom_frac and
              content top above top_heavy_top_frac) for >= min_hold_s: an unrecomposed 16:9 layout.
  not_full_bleed  the visible scene background does not cover the whole frame (bars, crop or a floating panel).
  end_static  nothing on screen moves in the last end_hold.window_s seconds (the end card hold needs subtle motion).
Opt out for a deliberate effect with data-qa-allow="ui_zone" on the element or an ancestor. Never use it to silence
a real collision.

Exit 0 = pass (or not a 9:16 composition), 1 = findings, 2 = tool error.
Usage: vertical_layout_lint.py <project-dir> [--json-out F] [--rate 4]
"""
import argparse, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from motion_qa_gate import serve, comp_meta  # noqa: E402

ZONES = json.load(open(os.path.join(HERE, "..", "vertical-safe-zones.json")))

SCAN_JS = r"""
([W, H, Z]) => {
  const sx = W / Z.frame[0], sy = H / Z.frame[1];
  const TOL = (Z.tolerance_px || 0) * sy;   // glyph line boxes run a few px past the ink, and a camera push moves them a few px
  const TOPB = Z.top_band_px * sy - TOL, BOTB = H - Z.bottom_band_px * sy + TOL;
  const RX = W - Z.rail.width_px * sx + TOL, RY0 = Z.rail.y_from_px * sy, RY1 = Z.rail.y_to_px * sy;
  const effOp = (e) => { let o = 1; for (let n = e; n && n.nodeType === 1; n = n.parentElement) { const cs = getComputedStyle(n); if (cs.display === 'none' || cs.visibility === 'hidden') return 0; o *= parseFloat(cs.opacity || '1'); } return o; };
  const allowed = (e) => !!e.closest('[data-qa-allow*="ui_zone"]');
  const idOf = (e) => { if (!e.__vid) e.__vid = 'v' + (window.__vn = (window.__vn || 0) + 1); return e.__vid; };
  const root = document.getElementById('root') || document.body;
  // clip a box by every overflow-hidden ancestor (a scene mid-wipe is clipped by its own mask)
  const clipBox = (e, b) => { let [L, T, R, B] = b; for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) { const cs = getComputedStyle(a); if (cs.overflow === 'visible' && cs.clipPath === 'none') continue; const r = a.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue; L = Math.max(L, r.left); T = Math.max(T, r.top); R = Math.min(R, r.right); B = Math.min(B, r.bottom); } return [L, T, R, B]; };
  const out = { items: [], content: null, sceneCover: true, sig: [] };
  const push = (e, kind, why, b) => out.items.push({ id: idOf(e), kind, why, text: (e.textContent || e.getAttribute('alt') || e.tagName).trim().slice(0, 50), box: b.map(Math.round) });
  let cL = 1e9, cT = 1e9, cR = -1e9, cB = -1e9;
  const grow = (b) => { cL = Math.min(cL, b[0]); cT = Math.min(cT, b[1]); cR = Math.max(cR, b[2]); cB = Math.max(cB, b[3]); };
  // text glyphs
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let tn;
  while ((tn = walker.nextNode())) {
    const txt = tn.textContent.trim();
    if (txt.length < 2 || !/[A-Za-z0-9]/.test(txt)) continue;
    const e = tn.parentElement; if (!e || effOp(e) < 0.5) continue;
    const rg = document.createRange(); rg.selectNodeContents(tn);
    const rs = Array.from(rg.getClientRects()).filter(r => r.width > 1 && r.height > 1); if (!rs.length) continue;
    let b = [Math.min(...rs.map(r => r.left)), Math.min(...rs.map(r => r.top)), Math.max(...rs.map(r => r.right)), Math.max(...rs.map(r => r.bottom))];
    b = clipBox(e, b); if (b[2] - b[0] < 2 || b[3] - b[1] < 2) continue;
    if (b[2] < 0 || b[0] > W || b[3] < 0 || b[1] > H) continue;
    grow(b); out.sig.push(b.map(v => Math.round(v * 2) / 2).join(','));
    if (allowed(e)) continue;
    if (b[1] < TOPB) push(e, 'ui_zone', 'text in the top platform band (y < ' + Math.round(TOPB) + ')', b);
    else if (b[3] > BOTB) push(e, 'ui_zone', 'text in the bottom caption band (y > ' + Math.round(BOTB) + ')', b);
    else if (b[2] > RX && b[3] > RY0 && b[1] < RY1) push(e, 'ui_zone', 'text under the right action rail (x > ' + Math.round(RX) + ')', b);
  }
  // UI cards and images
  root.querySelectorAll('[data-ui], img').forEach((e) => {
    if (effOp(e) < 0.5) return;
    const r = e.getBoundingClientRect(); if (r.width < 80 || r.height < 60) return;
    if (r.width >= W * 0.9 && r.height >= H * 0.9) return; // full-frame background art
    let b = clipBox(e, [r.left, r.top, r.right, r.bottom]); if (b[2] - b[0] < 2 || b[3] - b[1] < 2) return;
    if (b[2] < 0 || b[0] > W || b[3] < 0 || b[1] > H) return;
    grow(b); out.sig.push(b.map(v => Math.round(v * 2) / 2).join(','));
    if (allowed(e)) return;
    if (b[0] < -1 || b[1] < -1 || b[2] > W + 1 || b[3] > H + 1) push(e, 'off_frame', 'card or image straddles the frame edge', b);
    else if (b[1] < TOPB - 1) push(e, 'ui_zone', 'card in the top platform band', b);
    else if (b[3] > BOTB + 1) push(e, 'ui_zone', 'card in the bottom caption band', b);
  });
  if (cR > cL) out.content = [cL, cT, cR, cB].map(Math.round);
  // full bleed: the union of visible scene backgrounds must cover the frame corners and edge midpoints
  const pts = [[2, 2], [W - 3, 2], [2, H - 3], [W - 3, H - 3], [W / 2, 2], [W / 2, H - 3], [2, H / 2], [W - 3, H / 2]];
  for (const [x, y] of pts) { const top = document.elementFromPoint(x, y); if (!top || top === document.body || top === document.documentElement || top.id === 'root') { out.sceneCover = false; break; } }
  return out;
}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--json-out")
    ap.add_argument("--rate", type=float, default=4.0)
    a = ap.parse_args()
    idx = os.path.join(a.project, "index.html")
    if not os.path.exists(idx):
        print("no index.html in", a.project, file=sys.stderr); return 2
    meta = comp_meta(idx)
    W, H, DUR = meta["W"], meta["H"], meta["DUR"]
    if not H > W:
        print("PASS vertical_layout: %dx%d is not a 9:16 composition, nothing to lint" % (W, H)); return 0
    try:
        from playwright.sync_api import sync_playwright
    except Exception as ex:  # noqa: BLE001
        print("tool error: playwright unavailable:", ex, file=sys.stderr); return 2
    dt = 1.0 / a.rate
    times = [round(i * dt, 3) for i in range(int(DUR * a.rate))]
    ew = ZONES["end_hold"]["window_s"]
    end_ts = [round(max(0, DUR - ew), 3), round(DUR - ew / 2, 3), round(DUR - 0.05, 3)]
    agg, heavy, bars, end_sig = {}, [], [], []
    cf = ZONES["content_fill"]
    srv = serve(a.project)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts && document.fonts.ready")
            for t in times + end_ts:
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                r = pg.evaluate(SCAN_JS, [W, H, ZONES])
                if t in end_ts and t not in times:
                    end_sig.append(sorted(r["sig"])); continue
                for it in r["items"]:
                    e = agg.setdefault((it["id"], it["kind"], it["why"]), {"text": it["text"], "times": [], "box": it["box"]})
                    e["times"].append(t)
                c = r["content"]
                if c and 0.6 < t < DUR - 0.6 and c[3] < H * cf["min_bottom_frac"] and c[1] < H * cf["top_heavy_top_frac"]:
                    heavy.append((t, c))
                if not r["sceneCover"] and 0.2 < t < DUR - 0.2:
                    bars.append(t)
            b.close()
    finally:
        srv.shutdown()

    def runs(ts):
        out, cur = [], []
        for x in ts:
            if cur and x - cur[-1] > dt * 1.5:
                out.append(cur); cur = []
            cur.append(x)
        if cur:
            out.append(cur)
        return out

    findings = []
    for (eid, kind, why), e in agg.items():
        need = 0.5 if kind == "off_frame" else 0.3
        for rn in runs(e["times"]):
            held = len(rn) * dt
            if held >= need:
                findings.append({"kind": kind, "t_range": [rn[0], rn[-1]], "held_s": round(held, 2), "text": e["text"], "box": e["box"],
                                 "msg": "%s: %r %s for %.2fs (t=%.2f-%.2f, box %s)" % (kind, e["text"], why, held, rn[0], rn[-1], e["box"])})
                break
    for rn in runs([x for x, _ in heavy]):
        if len(rn) * dt >= cf["min_hold_s"]:
            c = dict(heavy)[rn[0]]
            findings.append({"kind": "top_heavy", "t_range": [rn[0], rn[-1]], "held_s": round(len(rn) * dt, 2), "box": c,
                             "msg": "top_heavy: all content sits in the top %d%% of the frame (content box %s) for %.2fs at t=%.2f-%.2f; recompose for vertical, carry the lower frame" % (round(100 * c[3] / H), c, len(rn) * dt, rn[0], rn[-1])})
    for rn in runs(bars):
        if len(rn) * dt >= 0.5:
            findings.append({"kind": "not_full_bleed", "t_range": [rn[0], rn[-1]], "held_s": round(len(rn) * dt, 2),
                             "msg": "not_full_bleed: no scene background at a frame edge for %.2fs at t=%.2f-%.2f (bars or a floating panel)" % (len(rn) * dt, rn[0], rn[-1])})
    if len(end_sig) == 3 and end_sig[0] == end_sig[1] == end_sig[2] and end_sig[0]:
        findings.append({"kind": "end_static", "t_range": end_ts[::2], "held_s": ew,
                         "msg": "end_static: nothing moves in the last %.1fs of the end card; keep a subtle drift running to the final frame" % ew})
    findings.sort(key=lambda f: f["t_range"][0])
    res = {"pass": not findings, "samples": len(times), "rate": a.rate, "zones": ZONES, "findings": findings}
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=1)
    print(("PASS" if res["pass"] else "FAIL") + " vertical_layout: %d samples at %g/s, %d finding(s)" % (len(times), a.rate, len(findings)))
    for f in findings[:40]:
        print("  HIGH", f["msg"])
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
