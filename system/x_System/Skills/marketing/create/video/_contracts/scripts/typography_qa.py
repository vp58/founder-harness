#!/usr/bin/env python3
"""Apple-grade typography and spacing gate (feedback: "the spacing around the font is not following apple
level best practices").

Why this exists: one cut packed two 54 px lines into a 140 px task row (about 4 px of air
above and below the text), set the "Group by" pill with a few px of vertical padding, and centred labels by line box
instead of by cap height. legibility_qa.py only measures size, so none of that failed a gate.

What it measures (DOM, headless, seeking the timeline at --rate samples/sec, settled text only):
  For every visible text run it finds its container: the nearest ancestor with a background, a border or a shadow
  that is smaller than 90% of the frame. Using Inter/Manrope metrics (cap height ~0.72 em, cap top ~0.24 em below the
  content-box top, baseline ~0.97 em) it derives the cap box of each line, then checks, per container:
    pad_v      top text cap top and bottom text baseline sit at least --pad-v (default 0.5) cap heights inside
    pad_h      leftmost/rightmost text sits at least --pad-h (default 0.75) cap heights inside (pills and cards)
    stack_gap  stacked lines in one container: upper baseline to lower cap top >= --stack-gap (0.35) cap heights
    optical    single-line pills/chips: cap centre within 8% of the pill height of its vertical centre
    tracking   text >= 72 px effective must not have positive letter-spacing (large type tracks tight, never loose)
    leading    multi-line display text (>= 72 px): line-height 1.05 to 1.35; body (< 72 px): at least 1.15
A finding must hold for --min-hold seconds (default 0.5) so mid-animation frames never fail the gate.

Opt-out: data-qa-allow containing "typography" on the element or an ancestor. Use sparingly.
Exit 0 = pass, 1 = HIGH findings, 2 = tool error.
Usage: typography_qa.py <project-dir> [--json-out F] [--rate 2] [--min-hold 0.5]
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta  # noqa: E402

SCAN_JS = r"""
() => {
  const W = window.innerWidth, H = window.innerHeight, out = [];
  const CAP = 0.72, CAPTOP = 0.24, BASE = 0.97;
  const visOp = (e) => { let op = 1, a = e; while (a && a.nodeType === 1) { op *= parseFloat(getComputedStyle(a).opacity || '1'); a = a.parentElement; } return op; };
  const isBox = (e) => { const cs = getComputedStyle(e);
    const bg = cs.backgroundColor && !/rgba\(0, 0, 0, 0\)|transparent/.test(cs.backgroundColor);
    const bd = parseFloat(cs.borderTopWidth) > 0 && parseFloat(cs.borderBottomWidth) > 0;
    const sh = cs.boxShadow && cs.boxShadow !== 'none';
    return bg || bd || sh; };
  const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n, id = 0; const cid = new Map();
  while ((n = tw.nextNode())) {
    const txt = (n.nodeValue || '').trim(); if (txt.length < 2) continue;
    const e = n.parentElement; if (!e || ['SCRIPT','STYLE','TITLE'].includes(e.tagName)) continue;
    if (e.closest('[data-qa-allow*="typography"]')) continue;
    const cs = getComputedStyle(e); if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    if (visOp(e) < 0.95) continue;
    const rg = document.createRange(); rg.selectNodeContents(n);
    const rects = Array.from(rg.getClientRects()).filter(r => r.width > 1 && r.height > 1);
    if (!rects.length) continue;
    const br = e.getBoundingClientRect();
    const sc = e.offsetHeight > 0 ? br.height / e.offsetHeight : 1;
    const k = isFinite(sc) && sc > 0 ? sc : 1;
    const fs = parseFloat(cs.fontSize) * k;
    const top = Math.min(...rects.map(r => r.top)), bot = Math.max(...rects.map(r => r.bottom));
    const left = Math.min(...rects.map(r => r.left)), right = Math.max(...rects.map(r => r.right));
    if (right < 0 || bot < 0 || left > W || top > H) continue;
    // line boxes: content area of each line ~1.21 em for Inter/Manrope; cap box from the first and last line
    const lines = []; rects.forEach(r => { if (!lines.some(y => Math.abs(y - r.top) < fs * 0.3)) lines.push(r.top); });
    lines.sort((a, b) => a - b);
    const contentH = fs * 1.21, lineTop0 = rects.find(r => Math.abs(r.top - lines[0]) < 1).top;
    const lead0 = (rects[0].height - contentH) / 2;
    const capTop = lines[0] + lead0 + fs * CAPTOP, baseline = lines[lines.length - 1] + lead0 + fs * BASE;
    let c = e; while (c && c !== document.body) { if (isBox(c)) { const r = c.getBoundingClientRect(); if (r.width < W * 0.9 || r.height < H * 0.9) break; } c = c.parentElement; }
    if (!c || c === document.body) continue;
    if (!cid.has(c)) cid.set(c, ++id);
    const cr = c.getBoundingClientRect(), ccs = getComputedStyle(c);
    const ls = cs.letterSpacing === 'normal' ? 0 : parseFloat(cs.letterSpacing) * k;
    const lh = cs.lineHeight === 'normal' ? 1.21 : parseFloat(cs.lineHeight) / parseFloat(cs.fontSize);
    out.push({ text: txt.slice(0, 40), fs, cap: fs * CAP, capTop, baseline, left, right, nlines: lines.length,
      ls, lh, c: cid.get(c), ct: cr.top, cb: cr.bottom, cl: cr.left, cr: cr.right, ch: cr.height,
      pill: parseFloat(ccs.borderTopLeftRadius) * k >= cr.height / 2 - 2 });
  }
  return out;
}
"""


def check(runs, a):
    found = []
    byc = {}
    for r in runs:
        byc.setdefault(r["c"], []).append(r)
        if r["fs"] >= 72 and r["ls"] > 0.5:
            found.append(("tracking", r["text"], "letter-spacing +%.1fpx at %.0fpx: large type tracks tight (<= 0)" % (r["ls"], r["fs"])))
        if r["nlines"] > 1 and r["fs"] >= 72 and not (1.05 <= r["lh"] <= 1.35):
            found.append(("leading", r["text"], "display line-height %.2f, want 1.05 to 1.35" % r["lh"]))
        if r["nlines"] > 1 and r["fs"] < 72 and r["lh"] < 1.15:
            found.append(("leading", r["text"], "body line-height %.2f, want >= 1.15" % r["lh"]))
    for c, rs in byc.items():
        cap = max(x["cap"] for x in rs)
        topr = min(rs, key=lambda x: x["capTop"]); botr = max(rs, key=lambda x: x["baseline"])
        pt, pb = topr["capTop"] - topr["ct"], botr["cb"] - botr["baseline"]
        need = a.pad_v * cap
        if pt < need - 1:
            found.append(("pad_v", topr["text"], "%.0fpx above the cap top, want >= %.0fpx (%.2f cap)" % (pt, need, a.pad_v)))
        if pb < need - 1:
            found.append(("pad_v", botr["text"], "%.0fpx below the baseline, want >= %.0fpx (%.2f cap)" % (pb, need, a.pad_v)))
        lr = min(rs, key=lambda x: x["left"]); rr = max(rs, key=lambda x: x["right"])
        needh = a.pad_h * cap
        pl, pr = lr["left"] - lr["cl"], rr["cr"] - rr["right"]
        # left inset is checked for every container; right inset only for pills (cards may hold right-aligned chips)
        if 0 <= pl < needh - 1:
            found.append(("pad_h", lr["text"], "%.0fpx left inset, want >= %.0fpx" % (pl, needh)))
        if rr["pill"] and 0 <= pr < needh - 1:
            found.append(("pad_h", rr["text"], "%.0fpx right inset in pill, want >= %.0fpx" % (pr, needh)))
        if len(rs) == 1 and rs[0]["pill"] and rs[0]["nlines"] == 1:
            r = rs[0]
            off = (r["capTop"] + r["baseline"]) / 2 - (r["ct"] + r["cb"]) / 2
            if abs(off) > 0.08 * r["ch"]:
                found.append(("optical", r["text"], "cap centre %+.0fpx off the pill centre (pill %.0fpx tall)" % (off, r["ch"])))
        srt = sorted(rs, key=lambda x: x["capTop"])
        for u, l in zip(srt, srt[1:]):
            if l["left"] > u["right"] or u["left"] > l["right"]:
                continue  # side by side, not stacked
            g = l["capTop"] - u["baseline"]
            if -0.2 * cap < g < a.stack_gap * cap - 1:
                found.append(("stack_gap", l["text"], "%.0fpx from %r baseline to this cap top, want >= %.0fpx" % (g, u["text"], a.stack_gap * cap)))
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--json-out")
    ap.add_argument("--rate", type=float, default=2.0)
    ap.add_argument("--min-hold", type=float, default=0.5)
    ap.add_argument("--pad-v", type=float, default=0.5)
    ap.add_argument("--pad-h", type=float, default=0.75)
    ap.add_argument("--stack-gap", type=float, default=0.35)
    a = ap.parse_args()
    index_html = os.path.join(a.project, "index.html")
    if not os.path.exists(index_html):
        print("no index.html in", a.project, file=sys.stderr); return 2
    try:
        from playwright.sync_api import sync_playwright
    except Exception as ex:
        print("tool error: playwright unavailable:", ex, file=sys.stderr); return 2
    meta = comp_meta(index_html)
    spans = {}
    srv = serve(a.project)
    step = 1.0 / a.rate
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": meta["W"], "height": meta["H"]})
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            for i in range(int(meta["DUR"] * a.rate)):
                t = round(i * step, 3)
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                for kind, text, msg in check(pg.evaluate(SCAN_JS), a):
                    key = (kind, text)
                    s = spans.get(key)
                    if s and t - s["last"] <= step * 1.5:
                        s["last"] = t
                    else:
                        if s and s["last"] - s["t0"] >= a.min_hold:
                            s["done"].append((s["t0"], s["last"], s["msg"]))
                        spans[key] = {"t0": t, "last": t, "msg": msg, "done": s["done"] if s else []}
            b.close()
    finally:
        srv.shutdown()
    findings = []
    for (kind, text), s in spans.items():
        done = list(s["done"])
        if s["last"] - s["t0"] >= a.min_hold:
            done.append((s["t0"], s["last"], s["msg"]))
        if done:
            findings.append({"severity": "high", "kind": kind, "text": text, "t_range": [done[0][0], done[-1][1]],
                             "msg": "%s %r: %s, t=%.1f-%.1f" % (kind, text, done[0][2], done[0][0], done[-1][1])})
    findings.sort(key=lambda f: (f["kind"], f["t_range"][0]))
    res = {"pass": not findings, "findings": findings}
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=2)
    if findings:
        print("TYPOGRAPHY: FAIL, %d finding(s)" % len(findings))
        for f in findings[:60]:
            print(" -", f["msg"])
        return 1
    print("TYPOGRAPHY: pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
