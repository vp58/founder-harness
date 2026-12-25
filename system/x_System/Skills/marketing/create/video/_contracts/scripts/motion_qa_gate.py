#!/usr/bin/env python3
"""Motion QA gate for HTML video compositions (HyperFrames and the Studio kit).

Why this exists: a batch of studio cuts once shipped after 1 fps
frame review with text leaking out of cards, labels hidden under moving
objects, connector lines painting over the cards they join, and a building
running off frame. 1 fps sampling misses anything shorter than a second, and a
person scanning contact sheets does not see stacking order. This gate seeks the
paused timeline deterministically at a dense rate (default 10 samples/second)
and reads DOM geometry and paint order at every sample.

Two passes, one verdict:
  1. `hyperframes check` at dur*rate samples (text overflow, clipped text,
     text-on-text overlap, text hidden under opaque objects, canvas overflow,
     media out of frame, runtime errors, contrast). Findings where the two
     elements live in different scenes are dropped: that is a scene wipe, by
     design.
  2. Our own Playwright pass on the same seek grid:
     - connector_over_object: a stroked SVG path/line paints ON TOP of a card,
       image or text block it crosses (checked by real hit testing, so paint
       order is what the viewer sees).
     - text_leak: text wider/taller than its own box (scrollWidth/scrollHeight
       vs clientWidth/clientHeight), both clipped and spilling.
     - text_outside_safe: visible text past the frame edge or the safe margin.
     - object_off_frame: a card, image or illustration partly outside the frame.
     - empty_stretch: a run of frames with no visible text and almost no
       visible objects.
  A finding only counts when it HOLDS for --min-hold seconds (default 0.3 s),
  so entrance and exit transients do not gate, but anything a viewer can read
  does.

Exit code 0 = pass, 1 = defects (fail-closed), 2 = tool error.

Usage:
  motion_qa_gate.py <project-dir> [<project-dir> ...] [--rate 10] [--min-hold 0.3]
                    [--skip-hf] [--json-out report.json] [--quiet]

Waivers: mark an element (or its nearest wrapper) with data-qa-allow="<code>"
(comma list) when the layering is intentional, and say why in the source.
HyperFrames' own data-layout-allow-* attributes are respected by pass 1.
"""
import argparse, functools, http.server, json, math, os, re, socketserver, subprocess, sys, threading

HF_VERSION = os.environ.get("HYPERFRAMES_VERSION", "0.8.78")

AUDIT_JS = r"""
(args) => {
  const W = args.W, H = args.H, SAFE = args.safe;
  const out = [];
  const csCache = new Map();
  const cs = (e) => { let c = csCache.get(e); if (!c) { c = getComputedStyle(e); csCache.set(e, c); } return c; };
  const keyOf = (e) => {
    if (e.__qaKey) return e.__qaKey;
    const parts = []; let n = e;
    while (n && n.nodeType === 1 && n.id !== 'root') {
      if (n.id) { parts.unshift('#' + n.id); break; }
      const p = n.parentElement; if (!p) break;
      const i = Array.prototype.indexOf.call(p.children, n);
      parts.unshift((n.tagName || '').toLowerCase() + ':' + i);
      n = p;
    }
    e.__qaKey = parts.join('>'); return e.__qaKey;
  };
  const sceneOf = (e) => { const s = e.closest && e.closest('.sc, [data-scene], section'); return s ? (s.id || keyOf(s)) : ''; };
  const allowed = (e, code) => { const w = e.closest && e.closest('[data-qa-allow]'); if (!w) return false; const v = w.getAttribute('data-qa-allow'); return v === '*' || v.split(',').map(s => s.trim()).includes(code); };
  const ignored = (e) => !!(e.closest && e.closest('[data-layout-ignore]'));
  const alphaOf = (c) => { if (!c || c === 'transparent') return 0; const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return 1; const p = m[1].split(/[ ,\/]+/).filter(Boolean); return p.length >= 4 ? parseFloat(p[3]) : 1; };
  const opacityChain = (e) => {
    let o = 1, n = e;
    while (n && n.nodeType === 1) { const c = cs(n); if (c.display === 'none') return 0; o *= parseFloat(c.opacity || '1'); if (o < 0.02) return 0; n = n.parentElement; }
    return cs(e).visibility === 'visible' ? o : 0;
  };
  const text = (e) => { let s = ''; for (const c of e.childNodes) if (c.nodeType === 3) s += c.nodeValue; return s.trim(); };
  const inter = (a, b) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) * Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  const onScreen = (r) => r.width > 0 && r.height > 0 && r.right > 0 && r.bottom > 0 && r.left < W && r.top < H;
  // rect after clipping by overflow-hidden ancestors (the scene/frame itself is excluded, so off-frame still counts)
  const clipRect = (e, r) => {
    let l = r.left, t = r.top, rr = r.right, b = r.bottom, n = e;
    while (n && n.id !== 'root' && !(n.classList && n.classList.contains('sc'))) {
      const c = cs(n);
      if (/(hidden|clip)/.test(c.overflow + c.overflowX + c.overflowY)) { const q = n.getBoundingClientRect(); l = Math.max(l, q.left); t = Math.max(t, q.top); rr = Math.min(rr, q.right); b = Math.min(b, q.bottom); }
      n = n.parentElement;
    }
    return { left: l, top: t, right: rr, bottom: b, width: Math.max(0, rr - l), height: Math.max(0, b - t) };
  };
  const R = (r) => [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)];

  const root = document.getElementById('root') || document.body;
  const all = root.querySelectorAll('*');
  const texts = [], objs = [];
  let contentArea = 0, dimChars = 0;
  for (const e of all) {
    if (ignored(e)) continue;
    const tag = e.tagName.toLowerCase();
    if (tag === 'script' || tag === 'style' || tag === 'audio' || tag === 'video' && false) continue;
    if (e instanceof SVGElement && tag !== 'svg') continue;
    const c = cs(e);
    if (c.visibility !== 'visible' || c.display === 'none') continue;
    const t = text(e);
    if (t) {
      // glyph bounds, not the box: a centred full-width line has a frame-wide box but narrow ink
      let gl = 1e9, gt = 1e9, gr = -1e9, gb = -1e9;
      for (const c of e.childNodes) if (c.nodeType === 3 && c.nodeValue.trim()) { const rg = document.createRange(); rg.selectNodeContents(c); const q = rg.getBoundingClientRect(); if (q.width > 0) { gl = Math.min(gl, q.left); gt = Math.min(gt, q.top); gr = Math.max(gr, q.right); gb = Math.max(gb, q.bottom); } }
      if (gr < gl) continue;
      const r = clipRect(e, { left: gl, top: gt, right: gr, bottom: gb, width: gr - gl, height: gb - gt });
      if (!onScreen(r)) continue;
      const o = opacityChain(e); if (o < 0.15) continue;
      if (o >= 0.5) texts.push({ e, r, t, o }); else dimChars += t.length;
      continue;
    }
    const isImg = tag === 'img' || tag === 'canvas' || tag === 'svg' || (c.backgroundImage && c.backgroundImage !== 'none' && !/gradient/.test(c.backgroundImage));
    const bgA = alphaOf(c.backgroundColor);
    if (!isImg && bgA < 0.6) continue;
    const r = clipRect(e, e.getBoundingClientRect());
    const A = r.width * r.height;
    if (A < 2500 || A > 0.45 * W * H) continue;
    if (!onScreen(r)) continue;
    const o = opacityChain(e); if (o < 0.5) continue;
    objs.push({ e, r, img: isImg, o });
  }
  // coverage for emptiness
  for (const x of objs) contentArea += inter(x.r, { left: 0, top: 0, right: W, bottom: H });
  let textChars = 0; for (const x of texts) textChars += x.t.length;
  // a scene wipe is running when a visible scene is clipped (the next scene opening over the last one)
  const wipe = [...root.querySelectorAll('.sc')].some(sc => { const c = cs(sc); return c.visibility === 'visible' && c.clipPath && c.clipPath !== 'none'; });
  out.push({ code: '__stats', textChars: textChars + dimChars, contentFrac: contentArea / (W * H), wipe });

  // text leak / clip, safe area
  for (const x of texts) {
    const e = x.e, c = cs(e);
    const ow = e.scrollWidth - e.clientWidth, oh = e.scrollHeight - e.clientHeight;
    const clipped = /(hidden|clip)/.test(c.overflow + c.overflowX + c.overflowY);
    const fs = parseFloat(c.fontSize || '16');
    // horizontal spill > 3px is a leak; vertical only past 0.3em (ascenders/descenders legitimately exceed tight line-heights)
    if (x.t.length > 1 && e.children.length === 0 && e.clientWidth > 0 && (ow > 3 || oh > Math.max(4, fs * 0.3)) && !allowed(e, 'text_leak')) {
      const ell = c.textOverflow === 'ellipsis';
      out.push({ code: ell ? 'text_truncated' : 'text_leak', key: keyOf(e), scene: sceneOf(e), text: x.t.slice(0, 60), rect: R(x.r), detail: (ell ? 'cut with an ellipsis, ' : clipped ? 'clipped, ' : 'spills out, ') + Math.max(ow, oh) + 'px of text hidden' });
    }
    // text spilling out of a parent card/pill with a visible background
    let p = alphaOf(c.backgroundColor) >= 0.6 ? null : e.parentElement, depth = 0; // a text element with its own fill is its own container (badge, pill)
    while (p && depth < 4 && p.id !== 'root') {
      const pc = cs(p);
      if (alphaOf(pc.backgroundColor) >= 0.6) {
        const pr = p.getBoundingClientRect();
        const sp = Math.max(pr.left - x.r.left, x.r.right - pr.right, pr.top - x.r.top, x.r.bottom - pr.bottom);
        if (sp > 4 && pr.width * pr.height < 0.45 * W * H && !allowed(e, 'text_leak')) out.push({ code: 'text_leak', key: keyOf(e), scene: sceneOf(e), text: x.t.slice(0, 60), rect: R(x.r), detail: 'outside its card by ' + Math.round(sp) + 'px' });
        break;
      }
      p = p.parentElement; depth++;
    }
    if (x.r.width > W * 0.9) continue; // marquee / ticker strip, travels across the frame by design
    if (x.t.length === 1 && /[^A-Za-z0-9]/.test(x.t)) continue; // oversized decorative glyph (quote marks)
    const edge = Math.max(-x.r.left, x.r.right - W, -x.r.top, x.r.bottom - H);
    const safeB = Math.max(SAFE - x.r.left, x.r.right - (W - SAFE), SAFE - x.r.top, x.r.bottom - (H - SAFE));
    if (edge > 2 && !allowed(e, 'text_outside_safe')) out.push({ code: 'text_off_frame', key: keyOf(e), scene: sceneOf(e), text: x.t.slice(0, 60), rect: R(x.r), detail: 'past frame edge by ' + Math.round(edge) + 'px' });
    else if (safeB > 2 && !allowed(e, 'text_outside_safe')) out.push({ code: 'text_outside_safe', key: keyOf(e), scene: sceneOf(e), text: x.t.slice(0, 60), rect: R(x.r), detail: 'inside the ' + SAFE + 'px safe margin by ' + Math.round(safeB) + 'px' });
  }

  // objects leaving the frame (cards, images, illustrations that carry content)
  for (const x of objs) {
    const r = x.r;
    const out_ = Math.max(-r.left, r.right - W, -r.top, r.bottom - H);
    if (out_ <= 24) continue;
    const insideFrac = inter(r, { left: 0, top: 0, right: W, bottom: H }) / (r.width * r.height);
    if (insideFrac < 0.15) continue; // travelling in or out
    const carries = x.img || x.e.querySelector('img,svg,canvas') || (x.e.innerText || '').trim().length > 0;
    if (!carries || allowed(x.e, 'object_off_frame')) continue;
    out.push({ code: 'object_off_frame', key: keyOf(x.e), scene: sceneOf(x.e), text: (x.e.innerText || x.e.tagName).trim().slice(0, 40), rect: R(r), detail: Math.round(out_) + 'px outside the frame, ' + Math.round(insideFrac * 100) + '% visible' });
  }

  // connector candidates: a stroked path/line whose box crosses a card, image or text block and reaches outside it.
  // Paint order is then decided in Python by rendering the frame with and without those strokes and diffing the
  // pixels inside the target (hit testing is unreliable for SVG inside preserve-3d rigs, where z sorting paints).
  window.__qaS = []; window.__qaT = [];
  const strokes = [];
  for (const p of root.querySelectorAll('path, line, polyline')) {
    if (ignored(p) || allowed(p, 'connector_over_object')) continue;
    const c = cs(p);
    if (c.stroke === 'none' || !c.stroke || c.visibility !== 'visible') continue;
    if (parseFloat(c.strokeWidth || '0') < 1.5 || alphaOf(c.stroke) < 0.3) continue;
    if (opacityChain(p) * parseFloat(c.strokeOpacity || '1') < 0.3) continue;
    const pr = p.getBoundingClientRect(); if (!onScreen(pr) || Math.max(pr.width, pr.height) < 40) continue;
    strokes.push({ p, pr, c, scene: p.closest('.sc') });
  }
  const rgbOf = (col) => { const m = (col || '').match(/rgba?\(([^)]+)\)/); return m ? m[1].split(/[ ,\/]+/).filter(Boolean).slice(0, 3).map(parseFloat) : null; };
  const targets = objs.concat(texts.filter(t => t.r.width <= W * 0.9 && t.t.length > 1).map(t => ({ e: t.e, r: t.r, text: true })));
  const conn = [];
  for (const t of targets) {
    const r = t.r, tScene = t.e.closest('.sc');
    const bc = (!t.text && !t.img) ? rgbOf(cs(t.e).backgroundColor) : null;
    const cand = strokes.filter(s => {
      if (t.e.contains(s.p) || inter(s.pr, r) <= 0) return false;
      // a mark drawn wholly inside a card is decoration on the card
      if (!(s.pr.left < r.left - 10 || s.pr.right > r.right + 10 || s.pr.top < r.top - 10 || s.pr.bottom > r.bottom + 10)) return false;
      if (s.scene && tScene && s.scene !== tScene && cs(s.scene).clipPath !== 'none') return false; // incoming wipe over outgoing scene
      const sc = rgbOf(s.c.stroke);
      if (bc && sc && Math.hypot(sc[0] - bc[0], sc[1] - bc[1], sc[2] - bc[2]) < 40) return false; // same colour as the card: invisible
      return true;
    });
    if (!cand.length) continue;
    const ti = window.__qaT.push(t.e) - 1;
    const si = cand.map(s => { let k = window.__qaS.indexOf(s.p); if (k < 0) k = window.__qaS.push(s.p) - 1; return k; });
    conn.push({ ti, si, key: keyOf(t.e), scene: sceneOf(t.e), text: (t.text ? 'text "' + (text(t.e) || '').slice(0, 40) + '"' : ((t.e.innerText || t.e.tagName).trim().slice(0, 40) || t.e.tagName)), rect: [r.left, r.top, r.right, r.bottom], inset: t.text ? 1 : 12 });
  }
  out.push({ code: '__conn', conn });
  return out;
}
"""

SEVERITY = {
    "connector_over_object": "error", "text_leak": "error", "text_off_frame": "error",
    "object_off_frame": "warning", "empty_stretch": "error", "text_outside_safe": "warning", "text_truncated": "warning",
}


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class _Server(socketserver.ThreadingTCPServer):
    # Deeper backlog: the default listen backlog of 5 refused connections when the
    # page requested many large images at once on a loaded host, so key frames showed broken-image icons and empty avatar
    # circles that a real render never has. A deeper backlog lets every asset request through.
    request_queue_size = 128
    allow_reuse_address = True


def serve(directory):
    handler = functools.partial(_Quiet, directory=directory)
    srv = _Server(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def comp_meta(index_html):
    s = open(index_html).read()
    m = re.search(r'data-composition-id="main"[^>]*', s) or re.search(r'data-composition-id=[^>]*', s)
    tag = m.group(0) if m else ""
    g = lambda k, d: float(re.search(k + r'="([\d.]+)"', tag).group(1)) if re.search(k + r'="([\d.]+)"', tag) else d
    return {"W": int(g("data-width", 1920)), "H": int(g("data-height", 1080)), "DUR": g("data-duration", 30.0)}


def runs(samples, hold_n):
    """samples: sorted list of sample indices -> list of (i0, i1) runs of consecutive indices with length >= hold_n"""
    res, start, prev = [], None, None
    for i in samples:
        if start is None:
            start = prev = i
        elif i == prev + 1:
            prev = i
        else:
            if prev - start + 1 >= hold_n:
                res.append((start, prev))
            start = prev = i
    if start is not None and prev - start + 1 >= hold_n:
        res.append((start, prev))
    return res


def _shot(pg, W, H):
    import io
    import numpy as np
    from PIL import Image
    return np.asarray(Image.open(io.BytesIO(pg.screenshot(type="png"))).convert("RGB")).astype(np.int16)


def connector_paint_check(pg, conn, W, H):
    """Render the frame with and without the candidate strokes; pixels that change inside a target mean a line
    paints ON TOP of it. Each changed pixel is confirmed to belong to the target by hit testing the target itself."""
    if not conn:
        return []
    import numpy as np
    allS = sorted({k for c in conn for k in c["si"]})
    a = _shot(pg, W, H)
    pg.evaluate("(ix)=>{window.__qaHid=ix.map(k=>{const p=window.__qaS[k];const v=p.style.visibility;p.style.visibility='hidden';return [p,v];});}", allS)
    b = _shot(pg, W, H)
    out = []
    try:
        d = np.abs(a - b).max(axis=2) > 48
        for c in conn:
            l, t, r, bo = c["rect"]
            ins = c["inset"]
            x0, x1 = max(0, int(l + ins)), min(W, int(r - ins))
            y0, y1 = max(0, int(t + ins)), min(H, int(bo - ins))
            if x1 <= x0 or y1 <= y0:
                continue
            ys, xs = np.nonzero(d[y0:y1, x0:x1])
            if len(xs) < 12:
                continue
            idx = np.linspace(0, len(xs) - 1, min(24, len(xs))).astype(int)
            pts = [[int(xs[j] + x0), int(ys[j] + y0)] for j in idx]
            ok = pg.evaluate("([ti,pts])=>{const e=window.__qaT[ti];let n=0,f=null;for(const [x,y] of pts){const s=document.elementsFromPoint(x+0.5,y+0.5);if(s.some(q=>q===e||e.contains(q))){n++;if(!f)f=[x,y];}}return [n,f];}", [c["ti"], pts])
            if ok[0] >= 3:
                out.append({"code": "connector_over_object", "key": "lines over " + c["key"], "scene": c["scene"], "text": c["text"],
                            "rect": [round(l), round(t), round(r - l), round(bo - t)],
                            "detail": "a line paints on top of it at %d,%d (%d changed pixels)" % (ok[1][0], ok[1][1], len(xs))})
    finally:
        pg.evaluate("()=>{(window.__qaHid||[]).forEach(([p,v])=>{p.style.visibility=v;});window.__qaHid=[];}")
    return out


def dom_pass(proj, rate, min_hold):
    from playwright.sync_api import sync_playwright
    meta = comp_meta(os.path.join(proj, "index.html"))
    W, H, DUR = meta["W"], meta["H"], meta["DUR"]
    safe = round(min(W, H) * 0.035)
    n = int(math.floor(DUR * rate))
    times = [round((i + 0.5) / rate, 4) for i in range(n)]
    srv = serve(proj)
    port = srv.server_address[1]
    per = {}  # (code,key) -> {idx: finding}
    stats = []
    wipes = []  # sample times at which a scene wipe is running
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % port, wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts ? document.fonts.ready.then(()=>1) : 1")
            pg.add_style_tag(content="#root *{pointer-events:auto !important}")
            for i, t in enumerate(times):
                pg.evaluate("(t)=>{const tl=window.__timelines.main; tl.seek(t,false);}", t)
                res = pg.evaluate(AUDIT_JS, {"W": W, "H": H, "safe": safe})
                for f in res:
                    if f["code"] == "__stats":
                        stats.append((i, f["textChars"], f["contentFrac"]))
                        if f.get("wipe"):
                            wipes.append(t)
                        continue
                    if f["code"] == "__conn":
                        for g in connector_paint_check(pg, f["conn"], W, H):
                            per.setdefault((g["code"], g["key"]), {})[i] = g
                        continue
                    per.setdefault((f["code"], f["key"]), {})[i] = f
            b.close()
    finally:
        srv.shutdown()
    hold_n = max(1, int(round(min_hold * rate)))
    defects = []
    for (code, key), d in per.items():
        for i0, i1 in runs(sorted(d), hold_n):
            f = d[i0]
            sev = SEVERITY.get(code, "warning")
            detail = f.get("detail")
            if code in ("text_off_frame", "object_off_frame"):
                # travelling through the edge (a carousel, a fly-out) is motion, not a cut-off layout: it becomes a warning
                ra, rb = d[i0].get("rect") or [0, 0, 0, 0], d[i1].get("rect") or [0, 0, 0, 0]
                moved = max(abs(ra[0] - rb[0]), abs(ra[1] - rb[1]))
                worst = max(int(re.search(r"(\d+)px", x.get("detail") or "0px").group(1)) for x in (d[j] for j in range(i0, i1 + 1) if j in d))
                if moved > 40:
                    sev, detail = "warning", detail + " (moving through the edge)"
                elif code == "text_off_frame" and worst <= 8:
                    sev = "warning"
            defects.append({"source": "dom", "code": code, "severity": sev, "t0": times[i0], "t1": times[i1],
                            "scene": f.get("scene"), "what": f.get("text"), "detail": detail, "rect": f.get("rect"), "key": key})
    # empty stretches: no readable text and < 4% of frame in content objects, for >= 1s
    empty_idx = [i for i, tc, cf in stats if tc < 2 and cf < 0.04]
    for i0, i1 in runs(empty_idx, max(1, int(round(1.0 * rate)))):
        defects.append({"source": "dom", "code": "empty_stretch", "severity": "error", "t0": times[i0], "t1": times[i1],
                        "scene": "", "what": "near-empty frame", "detail": "no readable text and almost no objects for %.1fs" % (times[i1] - times[i0] + 1 / rate), "rect": None, "key": "frame"})
    meta["wipes"] = wipes
    return meta, defects


def scene_of_selector(sel):
    m = re.match(r"\s*#(s\d+|[\w-]+)", sel or "")
    return m.group(1) if m else ""


HF_GATING = {"text_occluded", "content_overlap", "clipped_text", "text_box_overflow", "frame_out_of_frame", "canvas_overflow"}
HF_IGNORE = {"composition_file_too_large", "text_not_painted", "gsap_repeated_fromto_without_baseline"}


# Optional: a helper script of your own can send heavy checks to other computers. While it exists, local
# headless-Chrome work is capped at 3. Delete _fleet() and its two call sites to revert.
FLEET = "__HOME__/VideoWork/render-helper/render.py"


def _fleet():
    if not os.path.exists(FLEET) or os.environ.get("RENDER_FLEET") == "0":
        return None
    import importlib.util
    sp = importlib.util.spec_from_file_location("fleet_render", FLEET)
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


def hf_pass(proj, dur, rate, min_hold, wipes=()):
    samples = max(9, int(math.ceil(dur * rate)))
    cmd = ["npx", "--yes", "hyperframes@" + HF_VERSION, "check", proj, "--json", "--samples", str(samples), "--max-issues", "50000", "--no-collapse-static",
           "--frame-check", "severity=error;seek=.1,.3,.5,.7,.9", "--timeout", "20000"]
    env = dict(os.environ)
    # Scaling timeout: a 3-minute video at 60 samples/s is 10,666 seeks, which took 1,474 to 1,553 s on a quiet
    # host and passed the fixed 1,800 s limit on both remote and local hosts under load, so the gate returned a tool error
    # instead of a verdict. The limit now scales with the sample count (about 0.35 s a sample, never under 1,800 s).
    # Degraded host override: on a heavily loaded host, a 160 s video at
    # 4,820 samples ran at about 0.49 s a sample alone (vs ~0.26 s normally) and hit the limit twice, so the gate
    # returned a tool error instead of a verdict. MOTION_QA_SEC_PER_SAMPLE raises only how long the check may run; what it
    # checks and what fails it are unchanged. Default stays 0.35.
    tmo = max(1800, int(samples * float(os.environ.get("MOTION_QA_SEC_PER_SAMPLE", "0.35"))))
    fr = _fleet()
    if fr:  # run the check on another computer, or locally behind a 3-slot lock
        rc, out, errt = fr.run_check(cmd, timeout=tmo)
        r = subprocess.CompletedProcess(cmd, rc, out, errt)
    else:
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=tmo)
    try:
        d = json.loads(r.stdout[r.stdout.find("{"):])
    except Exception:
        return None, "hyperframes check produced no JSON: " + (r.stderr or r.stdout)[-800:]
    defects = []
    for sect in ("lint", "runtime", "layout", "motion", "contrast"):
        for f in (d.get(sect) or {}).get("findings", []) or []:
            sev = f.get("severity")
            if sev not in ("error", "warning"):
                continue
            if f.get("code") in HF_IGNORE:
                continue
            if len((f.get("text") or "").strip()) == 1:
                continue  # one glyph of a kinetic headline; the line-level finding carries it
            if f.get("code") not in HF_GATING:
                sev = "warning"
            s1, s2 = scene_of_selector(f.get("selector")), scene_of_selector(f.get("containerSelector") or f.get("otherSelector") or "")
            if f.get("code") in ("text_occluded", "content_overlap") and s1 and s2 and s1 != s2:
                continue  # scene wipe: next scene opening over the last one, by design
            if f.get("code") in ("text_occluded", "content_overlap") and not (s1 and s2) and f.get("time") is not None \
                    and any(abs(f["time"] - w) <= 1.0 / rate for w in wipes):
                continue  # same scene-wipe rule when hyperframes' selector carries no scene id
            defects.append({"source": "hyperframes/" + sect, "code": f.get("code"), "severity": sev, "t0": f.get("time"), "t1": f.get("time"),
                            "scene": s1, "what": (f.get("text") or "")[:60], "detail": (f.get("message") or "")[:160],
                            "rect": f.get("rect") and [round(f["rect"].get("left", 0)), round(f["rect"].get("top", 0)), round(f["rect"].get("width", 0)), round(f["rect"].get("height", 0))],
                            "key": f.get("selector")})
    # merge consecutive hyperframes findings on the same element into one run
    groups = {}
    for f in defects:
        groups.setdefault((f["code"], f["key"], f["severity"]), []).append(f)
    merged = []
    for fs in groups.values():
        fs.sort(key=lambda f: f["t0"] or 0)
        cur = None
        for f in fs:
            if cur and f["t0"] is not None and cur["t1"] is not None and f["t0"] - cur["t1"] <= 1.5 / rate:
                cur["t1"] = f["t0"]
            else:
                cur = dict(f)
                merged.append(cur)
    # same persistence rule as the DOM pass: a finding must hold for min_hold seconds to count
    kept = [f for f in merged if (f["t1"] or 0) - (f["t0"] or 0) + 1.0 / rate >= min_hold - 1e-6]
    return kept, None


def gate(proj, rate, min_hold, skip_hf):
    proj = os.path.abspath(proj)
    fr = _fleet()
    hold = fr.local_slot() if fr else None  # local headless-Chrome concurrency cap while that helper is in use
    try:
        meta, dom = dom_pass(proj, rate, min_hold)
    finally:
        if hold:
            hold.close()
    hf, err = ([], None) if skip_hf else hf_pass(proj, meta["DUR"], rate, min_hold, meta.get("wipes", ()))
    defects = sorted(dom + (hf or []), key=lambda f: (f["t0"] or 0))
    errors = [f for f in defects if f["severity"] == "error"]
    return {"project": proj, "name": os.path.basename(proj), "meta": meta, "rate": rate, "min_hold": min_hold,
            "errors": len(errors), "warnings": len(defects) - len(errors), "tool_error": err,
            "pass": not errors and not err, "defects": defects}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("projects", nargs="+")
    ap.add_argument("--rate", type=float, default=10.0, help="samples per second (minimum 10 for delivery)")
    ap.add_argument("--min-hold", type=float, default=0.3, help="seconds a finding must persist to count")
    ap.add_argument("--skip-hf", action="store_true", help="skip the hyperframes check pass (iteration only, never for delivery)")
    ap.add_argument("--json-out")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    if a.rate < 10:
        print("warning: delivery requires --rate >= 10", file=sys.stderr)
    reports, bad = [], False
    for pj in a.projects:
        try:
            rep = gate(pj, a.rate, a.min_hold, a.skip_hf)
        except Exception as e:
            rep = {"project": pj, "name": os.path.basename(pj), "pass": False, "tool_error": repr(e), "errors": 0, "warnings": 0, "defects": []}
        reports.append(rep)
        bad = bad or not rep["pass"]
        print("%s %s: %d errors, %d warnings%s" % ("PASS" if rep["pass"] else "FAIL", rep["name"], rep["errors"], rep["warnings"],
                                                   (" TOOL ERROR " + rep["tool_error"]) if rep.get("tool_error") else ""))
        if not a.quiet:
            for f in rep["defects"]:
                if f["severity"] == "error":
                    print("  %5.2f-%5.2fs %-22s %-10s %s | %s" % (f["t0"] or 0, f["t1"] or 0, f["code"], f.get("scene") or "", (f.get("what") or "")[:50], f.get("detail") or ""))
    if a.json_out:
        json.dump(reports if len(reports) > 1 else reports[0], open(a.json_out, "w"), indent=1)
    sys.exit(2 if any(r.get("tool_error") for r in reports) and not any(r["errors"] for r in reports) else (1 if bad else 0))


if __name__ == "__main__":
    main()
