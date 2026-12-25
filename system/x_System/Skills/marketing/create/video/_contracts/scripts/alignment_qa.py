#!/usr/bin/env python3
"""Alignment / centering gate for symbols inside circular containers.

Example: an animated scene has an "=" that flips to a "not equal" sign inside a round
badge. Flexbox centering can pass a layout check,
but the rendered glyph can still sit visibly low. This gate addresses two common causes:
  1. The first version only inspected round containers with exactly ONE child ELEMENT. The badge put its glyph in a
     bare text node, so the gate never looked at it at all.
  2. It estimated ink position from font metrics with a guessed factor. Font metrics describe the line box, not
     where the ink actually lands, which is the whole defect class.

How it works now (pixel truth, not metrics)
  1. Seeks the composition headless across sample times (10/sec by default).
  2. At each sample, finds every visible ROUND container (circle or near-circle, width ~= height, border-radius >= 40%)
     that has visible content: a direct text node, or one or more visible child elements. Effective opacity is the
     product of the element's and all its ancestors' opacity, and must be >= 0.95 so fades and wipes are skipped.
     Compound badges with 2+ separate text runs (a label stacked over a number) are skipped, and an element inside
     data-qa-allow="off_center" is skipped for a deliberate off-center composition.
  3. Screenshots exactly that container and measures the INK in pixels: the background is the median colour of a
     thin ring just inside the container's edge; ink is every pixel inside 0.8 of the radius that differs clearly from
     that background. If under 97% of the ring is that one colour (something is passing over the badge) the sample is skipped.
  4. Compares the ink bounding-box center to the container's geometric center. HIGH finding if the offset exceeds
     max(2px, 3% of the container's diameter) on either axis.
  5. Each container is measured at most once per 0.5 s of timeline; repeat findings are merged into one per element
     with its worst offset and the time range it was off. A finding needs >= 2 off-center measurements (--min-hits),
     so a single mid-animation sample (a check mark drawing on, a badge popping in) is not a failure.

The durable fix for a symbol in a badge is to DRAW it (rects/SVG positioned on the geometric center), not type it.
This gate catches any typed glyph, initials, icon or drawn mark that still ends up off-center.

Exit 0 = no HIGH findings, 1 = HIGH findings, 2 = tool error.

Usage: alignment_qa.py <project-dir> [--json-out F] [--rate 10] [--tolerance-px 2] [--tolerance-pct 0.03]
       [--t0 S] [--t1 S] [--frames-dir D]   (frames-dir saves a crop of every flagged container for review)
"""
import argparse, io, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta  # noqa: E402

SCAN_JS = """
() => {
  const out = [];
  const W = window.innerWidth, H = window.innerHeight;
  let nextId = window.__aqNext || 1;
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 24 || r.height < 24) continue;
    const minDim = Math.min(r.width, r.height);
    if (Math.abs(r.width - r.height) > minDim * 0.06) continue;
    const brRaw = cs.borderTopLeftRadius || '0px';
    const br = brRaw.includes('%') ? parseFloat(brRaw) / 100 * minDim : parseFloat(brRaw);
    if (!(br >= minDim * 0.4)) continue;
    if (r.left < 0 || r.top < 0 || r.right > W || r.bottom > H) continue;
    // effective opacity through the ancestor chain
    let op = 1, a = el;
    while (a && a.nodeType === 1) { op *= parseFloat(getComputedStyle(a).opacity || '1'); a = a.parentElement; }
    if (op < 0.95) continue;
    const ownText = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim();
    const kids = [...el.children].filter(k => {
      const kcs = getComputedStyle(k);
      if (kcs.display === 'none' || kcs.visibility === 'hidden' || parseFloat(kcs.opacity || '1') < 0.6) return false;
      const kr = k.getBoundingClientRect();
      return kr.width > 0 && kr.height > 0;
    });
    if (!ownText && kids.length === 0) continue;
    // compound badges (a small label over a big number, e.g. "RPN" over "173") are laid out on purpose as a stack;
    // this gate is about ONE mark centered in its circle, so skip containers with 2+ separate text runs
    const textRuns = [...el.querySelectorAll('*')].filter(d => [...d.childNodes].some(c => c.nodeType === 3 && c.nodeValue.trim())).length + (ownText ? 1 : 0);
    if (textRuns > 1) continue;
    if (el.closest('[data-qa-allow*="off_center"]')) continue;
    if (!el.dataset.aqid) { el.dataset.aqid = String(nextId++); }
    const label = (ownText || (el.textContent || '').trim() || (kids[0].tagName + (kids.length > 1 ? 'x' + kids.length : ''))).slice(0, 12);
    out.push({ id: el.dataset.aqid, label, tag: el.tagName + '.' + String(el.className || '').slice(0, 30),
               x: r.left, y: r.top, w: r.width, h: r.height });
  }
  window.__aqNext = nextId;
  return out;
}
"""


def measure_ink(img):
    """img: PIL RGB crop of exactly the container box. Returns (dx, dy, ok) of ink-bbox center vs geometric center."""
    w, h = img.size
    px = img.load()
    cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
    R = min(w, h) / 2.0
    ring, inner = [], []
    for y in range(h):
        for x in range(w):
            d = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 / R
            if 0.84 <= d <= 0.92:
                ring.append(px[x, y])
            elif d < 0.8:
                inner.append((x, y, px[x, y]))
    if len(ring) < 20 or not inner:
        return None
    bg = tuple(sorted(c[i] for c in ring)[len(ring) // 2] for i in range(3))
    dist = lambda c: abs(c[0] - bg[0]) + abs(c[1] - bg[1]) + abs(c[2] - bg[2])
    uniform = sum(1 for c in ring if dist(c) < 40) / float(len(ring))
    if uniform < 0.97:
        return None  # something is passing over the badge (wipe, overlap): not a fair sample
    ink = [(x, y) for x, y, c in inner if dist(c) > 90]
    if len(ink) < 6:
        return None
    xs = [p[0] for p in ink]; ys = [p[1] for p in ink]
    icx = (min(xs) + max(xs)) / 2.0; icy = (min(ys) + max(ys)) / 2.0
    return icx - cx, icy - cy


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--json-out")
    ap.add_argument("--rate", type=float, default=10.0)
    ap.add_argument("--tolerance-px", type=float, default=2.0)
    ap.add_argument("--tolerance-pct", type=float, default=0.03)
    ap.add_argument("--t0", type=float, default=0.0)
    ap.add_argument("--t1", type=float, default=None)
    ap.add_argument("--frames-dir")
    ap.add_argument("--min-hits", type=int, default=2, help="flag only if off-center in >= N measurements (0.5s apart)")
    a = ap.parse_args()

    index_html = os.path.join(a.project, "index.html")
    if not os.path.exists(index_html):
        print("no index.html in", a.project, file=sys.stderr)
        return 2
    try:
        from playwright.sync_api import sync_playwright
        from PIL import Image
    except Exception as ex:
        print("tool error: playwright/PIL unavailable:", ex, file=sys.stderr)
        return 2

    meta = comp_meta(index_html)
    t_end = min(meta["DUR"], a.t1) if a.t1 is not None else meta["DUR"]
    by_key, last_measured, measured_n = {}, {}, 0
    if a.frames_dir:
        os.makedirs(a.frames_dir, exist_ok=True)
    srv = serve(a.project)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": meta["W"], "height": meta["H"]}, device_scale_factor=1)
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts && document.fonts.ready")

            i0, i1 = int(a.t0 * a.rate), int(t_end * a.rate)
            for i in range(i0, i1):
                t = round(i / a.rate, 3)
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                cands = pg.evaluate(SCAN_JS)
                for c in cands:
                    if t - last_measured.get(c["id"], -99) < 0.5:
                        continue
                    last_measured[c["id"]] = t
                    clip = {"x": round(c["x"]), "y": round(c["y"]), "width": round(c["w"]), "height": round(c["h"])}
                    img = Image.open(io.BytesIO(pg.screenshot(clip=clip, animations="disabled"))).convert("RGB")
                    measured_n += 1
                    m = measure_ink(img)
                    if m is None:
                        continue
                    dx, dy = m
                    tol = max(a.tolerance_px, min(c["w"], c["h"]) * a.tolerance_pct)
                    if abs(dx) <= tol and abs(dy) <= tol:
                        continue
                    key = c["id"]
                    e = by_key.setdefault(key, {"tag": c["tag"], "text": c["label"], "t0": t, "t1": t, "max_dx": 0.0,
                                                "max_dy": 0.0, "tolerance": round(tol, 1), "diameter": round(c["w"])})
                    e["t1"] = t
                    e["hits"] = e.get("hits", 0) + 1
                    if abs(dx) > abs(e["max_dx"]):
                        e["max_dx"] = round(dx, 1)
                    if abs(dy) > abs(e["max_dy"]):
                        e["max_dy"] = round(dy, 1)
                    if a.frames_dir and not e.get("frame"):
                        fp = os.path.join(a.frames_dir, "align-%s-%.2f.png" % (key, t))
                        img.save(fp)
                        e["frame"] = fp
            b.close()
    finally:
        srv.shutdown()

    findings = []
    for e in by_key.values():
        if e.get("hits", 0) < a.min_hits:
            continue  # one-sample blip: a pop-in or draw-on mid-animation, not a resting off-center mark
        findings.append({
            "severity": "high", "element": e["tag"], "text": e["text"], "t_range": [e["t0"], e["t1"]],
            "offset_px": {"dx": e["max_dx"], "dy": e["max_dy"]}, "tolerance_px": e["tolerance"],
            "diameter_px": e["diameter"], "frame": e.get("frame"),
            "msg": "%r (%s, %dpx round) ink off-center by dx=%.1f dy=%.1f px (tolerance %.1fpx) between t=%.2f-%.2f" % (
                e["text"], e["tag"], e["diameter"], e["max_dx"], e["max_dy"], e["tolerance"], e["t0"], e["t1"]),
        })
    result = {"pass": len(findings) == 0, "measured": measured_n, "findings": findings}
    if a.json_out:
        json.dump(result, open(a.json_out, "w"), indent=2)
    if findings:
        print("ALIGNMENT: FAIL, %d finding(s) (%d containers measured)" % (len(findings), measured_n))
        for f in findings:
            print(" -", f["msg"])
        return 1
    print("ALIGNMENT: pass (%d containers measured)" % measured_n)
    return 0


# Batch rendering: cap concurrent headless-Chrome QA jobs at 3 while the run's render.py exists.
# Delete this block and the _m5_hold() call to revert.
def _m5_hold():
    import os as _o, importlib.util as _u
    f = "__HOME__/VideoWork/batch-run/render.py"
    if not _o.path.exists(f) or _o.environ.get("RENDER_FLEET") == "0":
        return None
    sp = _u.spec_from_file_location("fleet_render", f); m = _u.module_from_spec(sp); sp.loader.exec_module(m)
    return m.local_slot()


if __name__ == "__main__":
    _hold = _m5_hold()
    sys.exit(main())
