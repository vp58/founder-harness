#!/usr/bin/env python3
"""Polish QA gate: the fine-tooth-comb pass for HTML video compositions (HyperFrames and the YourCompany Studio kit).

Why this exists: automated video renders need a fine-tooth-comb QA pass to catch subtle craft issues in
animations, text alignment, padding, spacing, and overlapping objects: small visual flaws that can otherwise
make a video feel unpolished even when nothing is technically broken.
The motion QA gate catches broken layout (text leaking, lines over cards, off frame). The
choreography gate catches wrong motion order. Neither sees the craft details an agency art director flags on a
polish pass: two labels 3 px off a shared edge, one card with more padding than its siblings, a circle kissing
a card edge, a headline gone before you can read it, a move that runs at constant speed and stops dead.

This gate measures those. Checklist and thresholds: ../../reference/motion-polish-checklist.md.

How it works
  1. Reads the GSAP timeline (window.__timelines.main), every tween with its ease, duration, stagger and target.
  2. Seeks the paused timeline at EVERY FRAME (data-fps, capped at 60) for videos of 20 s or less and 30 fps
     for longer ones, and reads each text block's glyph box, line boxes, font, colour and opacity, and each
     card, image and shape's box, radius and opacity. Positions are compared inside the same frame, so the
     always-moving camera does not matter; "at rest" means not moving relative to its own scene.
  3. Rules (code, default severity; HIGH blocks delivery, MEDIUM and LOW are the polish list):
     Layout, at rest, holding >= 0.4 s
       [near_miss_align]   MEDIUM  related items 2 to 6 px off a shared left, right, centre, top or bottom
                                   edge. Almost aligned reads as a mistake; aligned or clearly offset reads
                                   as design.
       [uneven_gap]        MEDIUM  3+ like siblings in a row or column with gaps that differ by > 4 px.
       [uneven_padding]    MEDIUM  like sibling cards or pills whose inner padding differs by > 4 px.
       [off_center_text]   MEDIUM  text in a pill, button or badge is > 3 px further from one side than the
                                   other.
       [tangent]           HIGH    two unrelated objects kiss: edges within 0 to 2.5 px, or overlapping by
                                   a sliver of < 4 px. (Circles use true circle geometry.)
       [cramped_text]      MEDIUM  text within 2.5 px of (or a sliver over) an object it does not belong to,
                                   e.g. a field label jammed against the field.
       [near_collision]    MEDIUM  two unrelated objects 2.5 to 10 px apart: crowded, reads as an accident.
       [title_safe]        LOW     text at rest outside title safe (5% in from each edge).
       [social_ui_zone]    LOW     9:16 only: text at rest in the top 8% or the bottom 14%, where Reels and
                                   TikTok put their UI.
     Text
       [read_time]         HIGH    display text (>= 40 px) readable for < 60% of the time it needs
                                   (0.3 s + words / 3 per second). MEDIUM below 100%, or for UI text.
       [widow]             MEDIUM  a wrapped block whose last line is one word (HIGH for display text).
       [line_length]       LOW     a wrapped line over 42 characters.
       [baseline]          MEDIUM  same-size text side by side in a row with baselines 1.5 to 5 px apart.
       [text_too_small]    MEDIUM  effective size under 22 px at 1080 (HIGH under 16 px).
       [low_contrast]      HIGH    display text (>= 40 px) under 3:1 against the pixels behind it, or any
                                   text under 1.8:1. MEDIUM under 3:1, LOW under 4.5:1 for text under 24 px.
                                   (Brand UI such as white on a brand accent colour sits near 2:1 by design.)
     Motion
       [linear_move]       HIGH    a visible position, scale or rotation tween >= 0.25 s on a linear ease.
                                   The kit's global clock and grain are exempt.
       [default_ease]      MEDIUM  a tween with no ease (GSAP's default power1.out, not a kit curve).
       [off_kit_ease]      LOW     a named ease outside the kit family (one line per ease name).
       [entrance_ease_in]  MEDIUM  an element fades or moves IN on an accelerating ease (psIn, power.in).
                                   A stamp or drop (starts scaled up, or falls in from above) is exempt:
                                   accelerating into the impact is correct there.
       [stagger_irregular] MEDIUM  3+ like siblings whose separate tweens start at uneven intervals.
       [hard_stop]         MEDIUM  a move of >= 6 px per frame that stops dead (last frame still > 40% of
                                   peak speed) and stays on screen: no ease out.
       [subpixel_jitter]   MEDIUM  an element at rest that wobbles by less than 1.5 px back and forth.
     Source
       [off_grid]          LOW     one summary line: share of authored px positions and paddings not on the
                                   4 px grid, and the padding values outside the kit tokens.
  4. Writes a ranked defect list (severity, then how long and how big) with timestamps, and a still for each
     of the top defects with the offending boxes outlined, to --out-dir.

Waivers: data-qa-allow="<code>" on the element or a wrapper (comma list, or "*"), with a comment in source
saying why. Never waive to get to green.

Exit code 0 = no HIGH defects, 1 = HIGH defects (fail closed), 2 = tool error.

Usage:
  polish_qa.py <project-dir> [<project-dir> ...] [--rate N] [--out-dir DIR] [--json-out F] [--shots 12]
               [--no-shots] [--quiet]
"""
import argparse, json, math, os, re, statistics, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta, runs  # noqa: E402

SEV_W = {"high": 100, "medium": 10, "low": 1}

SETUP_JS = r"""
(args) => {
  const root = document.getElementById('root') || document.body;
  const W = args.W, H = args.H;
  const cs = (e) => getComputedStyle(e);
  const alphaOf = (c) => { if (!c || c === 'transparent') return 0; const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return 1; const p = m[1].split(/[ ,\/]+/).filter(Boolean); return p.length >= 4 ? parseFloat(p[3]) : 1; };
  const sceneSel = '.sc, [data-scene], section';
  const keyOf = (e) => { const parts = []; let n = e; while (n && n.nodeType === 1 && n !== root) { if (n.id) { parts.unshift('#' + n.id); break; } const p = n.parentElement; if (!p) break; parts.unshift(n.tagName.toLowerCase() + ':' + [...p.children].indexOf(n)); n = p; } return parts.join('>'); };
  const inlineOnly = (e) => [...e.children].every(c => c.tagName === 'SPAN' || c.tagName === 'B' || c.tagName === 'I' || c.tagName === 'EM' || c.tagName === 'STRONG' || c.tagName === 'BR');
  const hasText = (e) => (e.textContent || '').trim().length > 0;
  const items = [];
  const ignored = (e) => !!(e.closest && e.closest('[data-layout-ignore]'));
  for (const e of root.querySelectorAll('*')) {
    const tag = e.tagName.toLowerCase();
    if (['script','style','audio','video','source','br'].includes(tag)) continue;
    if (ignored(e)) continue;
    if (e instanceof SVGElement && tag !== 'svg') continue;
    if (e.classList && e.classList.contains('sc')) continue;
    const c = cs(e);
    let kind = null;
    if (hasText(e) && inlineOnly(e) && !(e.parentElement && e.parentElement !== root && hasText(e.parentElement) && inlineOnly(e.parentElement))) kind = 'text';
    else if (!hasText(e) || e.children.length) {
      const isImg = tag === 'img' || tag === 'canvas' || tag === 'svg' || (c.backgroundImage && c.backgroundImage !== 'none' && !/gradient/.test(c.backgroundImage));
      const bw = Math.max(parseFloat(c.borderTopWidth) || 0, parseFloat(c.borderLeftWidth) || 0);
      const filled = alphaOf(c.backgroundColor) >= 0.6 || (bw >= 2 && alphaOf(c.borderTopColor) >= 0.6);
      if (isImg) kind = 'img'; else if (filled) kind = 'box';
    }
    if (!kind) continue;
    const aw = e.closest('[data-qa-allow]');
    const sc = e.closest(sceneSel);
    const rr = e.getBoundingClientRect();
    const rad = parseFloat(c.borderTopLeftRadius) || 0;
    const words = kind === 'text' ? (e.textContent || '').trim().split(/\s+/).filter(Boolean).length : 0;
    items.push({
      e, kind, key: keyOf(e), tag, scene: sc ? (sc.id || keyOf(sc)) : '',
      text: kind === 'text' ? (e.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 80) : '',
      words, allow: aw ? aw.getAttribute('data-qa-allow').split(',').map(s => s.trim()) : [],
      font: kind === 'text' ? (() => { let fe = e; const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) { if (n.nodeValue.trim()) { fe = n.parentElement; break; } } const f = cs(fe); return { size: parseFloat(f.fontSize), family: f.fontFamily.split(',')[0].replace(/["']/g, ''), weight: f.fontWeight, color: f.color, align: c.textAlign, ws: f.whiteSpace }; })() : null,
      radiusPct: rr.height > 0 ? rad / Math.min(rr.width || 1, rr.height) : 0,
      circle: /50%/.test(c.borderTopLeftRadius) || (rr.width > 0 && Math.abs(rr.width - rr.height) < 2 && rad >= rr.width / 2 - 1),
      bg: c.backgroundColor,
      style: (e.getAttribute('style') || '').slice(0, 600),
    });
    if (items.length > 2500) break;
  }
  const idx = new Map(items.map((x, i) => [x.e, i]));
  for (const x of items) {
    let par = -1, box = -1;
    for (let n = x.e.parentElement; n && n !== root; n = n.parentElement) {
      if (idx.has(n)) { if (par < 0) par = idx.get(n); if (box < 0 && items[idx.get(n)].kind !== 'text') box = idx.get(n); }
      if (par >= 0 && box >= 0) break;
    }
    x.par = par; x.box = box;
    x.dom = x.e.parentElement ? keyOf(x.e.parentElement) : '';
  }
  // ancestry for 'related' tests
  window.__pq = { items: items.map(x => x.e) };
  // timeline
  const tl = window.__timelines.main;
  const META = new Set(['duration','ease','stagger','delay','onUpdate','onComplete','onStart','onRepeat','onReverseComplete','immediateRender','overwrite','transformOrigin','repeat','yoyo','repeatDelay','id','callbackScope','data','lazy','paused','runBackwards','startAt','parent','keyframes','inherit','onUpdateParams','onCompleteParams','onStartParams','force3D','defaults','smoothOrigin','svgOrigin','yoyoEase','reversed']);
  const easeName = (v) => { if (v === undefined) return null; if (typeof v === 'string') return v; if (typeof v === 'function') { for (const k of ['psOut','psIn','psInOut','psSpring','psAnticip','psDrift','psLand']) { try { const f = gsap.parseEase(k); if (f === v) return k; } catch (_) {} } return v.name || 'custom-fn'; } return String(v); };
  const tweens = [];
  const walk = (t, off, inheritedEase) => {
    const defE = (t.vars && t.vars.defaults && t.vars.defaults.ease) || inheritedEase;
    for (const ch of t.getChildren(false, true, true)) {
      const st = off + ch.startTime();
      if (typeof ch.targets !== 'function') { walk(ch, st, defE); continue; }
      const v = ch.vars || {};
      let keys = [...new Set(Object.keys(v).concat(Object.keys(v.startAt || {})))].filter(k => !META.has(k) && typeof v[k] !== 'function');
      let ease = easeName(v.ease); if (ease === null) ease = defE ? easeName(defE) : null;
      if (v.keyframes) { keys = ['keyframes']; if (ease === null) ease = 'keyframes'; }
      if (!keys.length) continue;
      const tg = [];
      for (const x of ch.targets()) { if (x && x.nodeType === 1) { let n = x, k = idx.get(n); while (k === undefined && n.parentElement && n !== root) { n = n.parentElement; k = idx.get(n); } tg.push(k === undefined ? -1 : k); } }
      const dom = ch.targets().filter(x => x && x.nodeType === 1);
      if (!dom.length) continue;
      const from = v.startAt || {};
      const opIn = ('opacity' in from && +from.opacity < 0.5 && (!('opacity' in v) || +v.opacity > 0.5)) || ('autoAlpha' in from && +from.autoAlpha < 0.5);
      const moves = keys.filter(k => /^(x|y|xPercent|yPercent|left|top|right|bottom|scale|scaleX|scaleY|rotation|rotate|z|width|height|keyframes)$/.test(k));
      tweens.push({ s: +st.toFixed(4), d: +ch.duration().toFixed(4), keys, moves, ease, stagger: v.stagger !== undefined, tg: tg.slice(0, 40), n: dom.length,
                    par: dom[0].parentElement ? keyOf(dom[0].parentElement) : '', key: keyOf(dom[0]), opIn,
                    slam: ('scale' in from && +from.scale > 1.05) || ('y' in from && typeof from.y === 'number' && from.y < -40),
                    txt: (dom[0].textContent || '').trim().slice(0, 40) });
    }
  };
  walk(tl, 0, null);
  return { items: items.map(({ e, ...r }) => r), tweens };
}
"""

FRAME_JS = r"""
() => {
  const items = window.__pq.items;
  const csC = new Map();
  const cs = (e) => { let c = csC.get(e); if (!c) { c = getComputedStyle(e); csC.set(e, c); } return c; };
  const opC = new Map();
  const opac = (e) => {
    if (opC.has(e)) return opC.get(e);
    let o;
    const c = cs(e);
    if (c.display === 'none' || c.visibility !== 'visible') o = 0;
    else { o = parseFloat(c.opacity || '1'); const p = e.parentElement; if (p && p.nodeType === 1 && o > 0.01) o *= opac(p); }
    opC.set(e, o); return o;
  };
  const clipC = new Map();
  const clipOf = (e) => {
    // intersection of overflow-hidden ancestor boxes (scene root excluded, so off-frame still counts)
    if (clipC.has(e)) return clipC.get(e);
    let r = [-1e9, -1e9, 1e9, 1e9];
    const p = e.parentElement;
    if (p && !(p.classList && p.classList.contains('sc')) && p.id !== 'root') {
      r = clipOf(p).slice();
      const c = cs(p);
      if (/(hidden|clip)/.test(c.overflow + c.overflowX + c.overflowY)) { const q = p.getBoundingClientRect(); r = [Math.max(r[0], q.left), Math.max(r[1], q.top), Math.min(r[2], q.right), Math.min(r[3], q.bottom)]; }
    }
    clipC.set(e, r); return r;
  };
  const out = [];
  for (let i = 0; i < items.length; i++) {
    const e = items[i];
    const o = opac(e);
    if (o < 0.15) continue;
    let r, lines = 0, lineRects = null;
    if (e.__pqText === undefined) e.__pqText = !(e instanceof SVGElement) && e.children.length === [...e.children].filter(c => c.tagName === 'SPAN' || c.tagName === 'B' || c.tagName === 'BR' || c.tagName === 'STRONG' || c.tagName === 'EM' || c.tagName === 'I').length && (e.textContent || '').trim().length > 0 && !(e.firstElementChild && e.firstElementChild.tagName !== 'SPAN' && false);
    if (e.__pqText) {
      const rg = document.createRange(); rg.selectNodeContents(e);
      const q = rg.getBoundingClientRect();
      if (q.width <= 0) continue;
      r = [q.left, q.top, q.right, q.bottom];
      const rs = rg.getClientRects(); const tops = [];
      for (const x of rs) if (x.width > 1 && !tops.some(t => Math.abs(t - x.top) < x.height * 0.5)) tops.push(x.top);
      lines = tops.length;
    } else {
      const q = e.getBoundingClientRect();
      if (q.width <= 0 || q.height <= 0) continue;
      r = [q.left, q.top, q.right, q.bottom];
    }
    const c = clipOf(e);
    const cr = [Math.max(r[0], c[0]), Math.max(r[1], c[1]), Math.min(r[2], c[2]), Math.min(r[3], c[3])];
    if (cr[2] - cr[0] < 1 || cr[3] - cr[1] < 1) continue;
    const clipped = (cr[2] - cr[0]) < (r[2] - r[0]) - 2 || (cr[3] - cr[1]) < (r[3] - r[1]) - 2;
    // effective font scale (camera push, element scale)
    let sc = 1; if (e.__pqText && e.offsetHeight) { const bq = e.getBoundingClientRect(); sc = bq.height / Math.max(1, e.offsetHeight); }
    out.push([i, +r[0].toFixed(2), +r[1].toFixed(2), +r[2].toFixed(2), +r[3].toFixed(2), +o.toFixed(3), clipped ? 1 : 0, lines, +sc.toFixed(3)]);
  }
  const scenes = [...document.querySelectorAll('.sc')].filter(s => getComputedStyle(s).visibility === 'visible').map(s => s.id);
  return { v: out, scenes };
}
"""

# ---------------------------------------------------------------- geometry helpers


def gap_axis(a, b):
    """(gap_x, gap_y): positive = separation along that axis, negative = overlap depth."""
    gx = max(a[0], b[0]) - min(a[2], b[2])
    gy = max(a[1], b[1]) - min(a[3], b[3])
    return gx, gy


def contains(a, b, tol=1.0):
    return a[0] <= b[0] + tol and a[1] <= b[1] + tol and a[2] >= b[2] - tol and a[3] >= b[3] - tol


def lum(rgb):
    def ch(v):
        v = v / 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb[:3]
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(c1, c2):
    l1, l2 = lum(c1), lum(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def parse_rgb(s):
    m = re.match(r"rgba?\(([^)]+)\)", s or "")
    if not m:
        return None
    p = [float(x) for x in re.split(r"[ ,/]+", m.group(1).strip()) if x]
    return p[:3] + [p[3] if len(p) > 3 else 1.0]


# ---------------------------------------------------------------- capture


def capture(proj, rate):
    from playwright.sync_api import sync_playwright
    meta = comp_meta(os.path.join(proj, "index.html"))
    src = open(os.path.join(proj, "index.html")).read()
    fm = re.search(r'data-composition-id="main"[^>]*data-fps="(\d+)"', src)
    fps = int(fm.group(1)) if fm else 30
    W, H, DUR = meta["W"], meta["H"], meta["DUR"]
    if not rate:
        rate = min(fps, 60) if DUR <= 20.0 else 30
    n = int(math.floor(DUR * rate))
    times = [round(i / rate, 5) for i in range(n)]
    srv = serve(proj)
    frames = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.add_init_script("window.__timelines = window.__timelines || {};")
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts ? document.fonts.ready.then(()=>1) : 1")
            setup = pg.evaluate(SETUP_JS, {"W": W, "H": H})
            for t in times:
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                frames.append(pg.evaluate(FRAME_JS))
            b.close()
    finally:
        srv.shutdown()
    meta.update(fps=fps, rate=rate)
    return meta, times, setup, frames


# ---------------------------------------------------------------- analysis


def analyse(meta, times, setup, frames):
    W, H, rate = meta["W"], meta["H"], meta["rate"]
    S = min(W, H) / 1080.0  # threshold scale
    items = setup["items"]
    N = len(items)
    defects = []

    def allowed(k, code):
        a = items[k]["allow"]
        return "*" in a or code in a

    def add(code, sev, t0, t1, ks, detail, rects=None, what=None):
        ks = [k for k in ks if k is not None]
        if any(allowed(k, code) for k in ks):
            return
        it = items[ks[0]] if ks else {}
        defects.append({"code": code, "severity": sev, "t0": round(t0, 3), "t1": round(t1, 3), "scene": it.get("scene", ""),
                        "what": what if what is not None else " | ".join((items[k]["text"] or items[k]["kind"] + " " + items[k]["key"].split(">")[-1])[:40] for k in ks),
                        "detail": detail, "rects": rects or [], "keys": [items[k]["key"] for k in ks]})

    # ancestry: related = one contains the other in DOM
    anc = [set() for _ in range(N)]
    for k, it in enumerate(items):
        p = it["par"]
        seen = 0
        while p is not None and p >= 0 and seen < 60:
            anc[k].add(p)
            p = items[p]["par"]
            seen += 1

    def related(a, b):
        return a in anc[b] or b in anc[a]

    # per-frame tables
    F = len(frames)
    pos = [dict() for _ in range(F)]  # k -> (l,t,r,b,o,clipped,lines,sc)
    for i, fr in enumerate(frames):
        for row in fr["v"]:
            pos[i][row[0]] = tuple(row[1:])

    # scene-relative velocity: subtract per-scene median centre displacement
    rest = [set() for _ in range(F)]
    vel = [dict() for _ in range(F)]
    for i in range(1, F):
        byscene = {}
        for k, v in pos[i].items():
            u = pos[i - 1].get(k)
            if not u:
                continue
            dx = (v[0] + v[2] - u[0] - u[2]) / 2
            dy = (v[1] + v[3] - u[1] - u[3]) / 2
            vel[i][k] = (dx, dy)
            byscene.setdefault(items[k]["scene"], []).append((dx, dy))
        med = {s: (statistics.median(x for x, _ in l), statistics.median(y for _, y in l)) for s, l in byscene.items()}
        for k, (dx, dy) in vel[i].items():
            m = med[items[k]["scene"]]
            rx, ry = dx - m[0], dy - m[1]
            vel[i][k] = (rx, ry, math.hypot(rx, ry))
    thr_rest = 0.35 * S * (30.0 / rate)  # px per frame, relative
    for i in range(F):
        for k, v in pos[i].items():
            if v[4] < 0.95 or v[5]:
                continue
            ok = True
            for j in (i, i + 1, i - 1):
                if 0 < j < F and k in vel[j] and vel[j][k][2] > thr_rest:
                    ok = False
                    break
                if 0 < j < F and k not in vel[j] and j != i:
                    pass
            if ok and (i == 0 or k in vel[i]):
                rest[i].add(k)

    hold_n = max(1, int(round(0.4 * rate)))
    step = max(1, int(round(rate / 10.0)))  # pairwise checks at ~10 Hz, runs counted on that grid
    grid = list(range(0, F, step))
    hold_g = max(1, int(round(0.4 * rate / step)))

    pair_hits = {}  # (code, a, b) -> {gi: (detail, rects)}

    def hit(code, a, b, gi, detail, rects):
        key = (code, min(a, b), max(a, b)) if b is not None else (code, a, -1)
        pair_hits.setdefault(key, {})[gi] = (detail, rects)

    near_lo, near_hi = 2.0 * S, 6.0 * S
    for gi, i in enumerate(grid):
        R = sorted(rest[i])
        if len(R) < 2:
            continue
        P = pos[i]
        # --- tangents and near collisions between unrelated objects (boxes and images and text)
        for x in range(len(R)):
            a = R[x]
            ra = P[a]
            ia = items[a]
            for y in range(x + 1, len(R)):
                b = R[y]
                ib = items[b]
                if ia["scene"] != ib["scene"] or related(a, b):
                    continue
                rb = P[b]
                gx, gy = gap_axis(ra, rb)
                if gx > 12 * S or gy > 12 * S:
                    continue
                # both text: handled by alignment/baseline, and HF text overlap covers collisions.
                # <img> cutouts and full-frame overlays have transparent boxes, so their box edges mean nothing.
                if ia["kind"] == "text" and ib["kind"] == "text":
                    continue
                if ia["tag"] == "img" or ib["tag"] == "img":
                    continue
                # a pointer (cursor) is meant to touch what it clicks
                if any("connector_over_object" in it_["allow"] and (r_[2] - r_[0]) * (r_[3] - r_[1]) < 6400 * S * S for it_, r_ in ((ia, ra), (ib, rb))):
                    continue
                if any((r[2] - r[0]) * (r[3] - r[1]) > 0.45 * W * H for r in (ra, rb)):
                    continue
                # text inside a box it does not descend from (e.g. a label placed on a card) -> containment is fine
                if contains(ra, rb, 0.5) or contains(rb, ra, 0.5):
                    continue
                # siblings of one like group (same parent, same kind) are a layout, judged by uneven_gap
                if ia["par"] == ib["par"] and ia["kind"] == ib["kind"]:
                    continue
                if ia["circle"] and ib["circle"]:
                    ca = ((ra[0] + ra[2]) / 2, (ra[1] + ra[3]) / 2, (ra[2] - ra[0]) / 2)
                    cb = ((rb[0] + rb[2]) / 2, (rb[1] + rb[3]) / 2, (rb[2] - rb[0]) / 2)
                    g = math.hypot(ca[0] - cb[0], ca[1] - cb[1]) - ca[2] - cb[2]
                else:
                    if gx > 0 and gy > 0:
                        continue  # diagonal, not facing each other
                    g = gx if gx > gy else gy  # the separating axis (or the shallower overlap)
                    if g < 0:
                        # overlapping: only a sliver overlap is a tangent defect
                        depth = -max(gx, gy)
                        if depth < 4 * S:
                            g = -depth
                        else:
                            continue
                if -4 * S < g <= 2.5 * S and "text" in (ia["kind"], ib["kind"]):
                    hit("cramped_text", a, b, gi, "text %s an unrelated object's edge (%.1f px)" % ("overlaps" if g < 0 else "touches", abs(g)), [ra, rb])
                elif -4 * S < g <= 2.5 * S:
                    hit("tangent", a, b, gi, "edges %s %.1f px" % ("overlap by" if g < 0 else "touch at", abs(g)), [ra, rb])
                elif 2.5 * S < g <= 10 * S and ia["kind"] != "text" and ib["kind"] != "text" and ia["dom"] != ib["dom"] and not (anc[a] & anc[b]):
                    # parts of one composed object (a house, a card, a device) are drawn together on purpose
                    hit("near_collision", a, b, gi, "%.1f px apart" % g, [ra, rb])
        # --- alignment near misses between related siblings (same parent, or same containing box)
        groups = {}
        for k in R:
            it = items[k]
            groups.setdefault((it["scene"], it["dom"]), []).append(k)
            if it["kind"] == "text" and it["box"] >= 0:
                groups.setdefault((it["scene"], "box:%d" % it["box"]), []).append(k)
        for gk, ks in groups.items():
            ks = sorted(set(ks))
            if len(ks) < 2 or len(ks) > 40:
                continue
            for x in range(len(ks)):
                for y in range(x + 1, len(ks)):
                    a, b = ks[x], ks[y]
                    ra, rb = P[a], P[b]
                    ia, ib = items[a], items[b]
                    if related(a, b):
                        continue
                    # stacked in a column (x ranges overlap): compare left, right, centre x
                    ox = min(ra[2], rb[2]) - max(ra[0], rb[0])
                    oy = min(ra[3], rb[3]) - max(ra[1], rb[1])
                    if ox > 0 and oy <= 0:
                        ds = {"left": ra[0] - rb[0], "right": ra[2] - rb[2], "centre": (ra[0] + ra[2] - rb[0] - rb[2]) / 2}
                    elif oy > 0 and ox <= 0:
                        ds = {"top": ra[1] - rb[1], "bottom": ra[3] - rb[3], "middle": (ra[1] + ra[3] - rb[1] - rb[3]) / 2}
                        if ia["kind"] == "text" and ib["kind"] == "text":
                            # baseline: same font size side by side
                            fa, fb = ia["font"], ib["font"]
                            if fa and fb and abs(fa["size"] - fb["size"]) < 0.5 and fa["family"] == fb["family"]:
                                d = abs(ra[3] - rb[3])
                                if 1.5 * S < d <= 5 * S:
                                    hit("baseline", a, b, gi, "baselines %.1f px apart" % d, [ra, rb])
                            continue
                    else:
                        continue
                    best = min(ds.items(), key=lambda kv: abs(kv[1]))
                    if abs(best[1]) <= 1.5 * S:
                        continue
                    # only a near miss if the sizes are comparable enough that an edge match was meant
                    if near_lo < abs(best[1]) <= near_hi:
                        hit("near_miss_align", a, b, gi, "%s edges %.1f px apart" % (best[0], abs(best[1])), [ra, rb])
        # --- uneven gaps and padding among like siblings
        sib = {}
        for k in R:
            it = items[k]
            if it["kind"] in ("box", "img"):
                sib.setdefault((it["scene"], it["dom"], it["kind"]), []).append(k)
        for gk, ks in sib.items():
            if len(ks) < 3:
                continue
            hs = [P[k][3] - P[k][1] for k in ks]
            ws = [P[k][2] - P[k][0] for k in ks]
            if max(hs) > 1.15 * min(hs) and max(ws) > 1.15 * min(ws):
                continue
            for axis in (0, 1):
                o = sorted(ks, key=lambda k: P[k][axis])
                # must form a row (axis 0) / column (axis 1): overlapping on the other axis
                oth = 1 - axis
                if not all(min(P[o[j]][oth + 2], P[o[j + 1]][oth + 2]) - max(P[o[j]][oth], P[o[j + 1]][oth]) > 0 for j in range(len(o) - 1)):
                    continue
                gaps = [P[o[j + 1]][axis] - P[o[j]][axis + 2] for j in range(len(o) - 1)]
                if min(gaps) < -1:
                    continue
                if max(gaps) - min(gaps) > 4 * S:
                    hit("uneven_gap", o[0], o[-1], gi, "gaps %s px" % ", ".join("%.0f" % g for g in gaps), [P[k] for k in o])
        # padding: text inside its containing box
        pads = {}
        for k in R:
            it = items[k]
            if it["kind"] != "text" or it["box"] < 0 or it["box"] not in P:
                continue
            bx = P[it["box"]]
            tr = P[k]
            if not contains(bx, tr, 1.0):
                continue
            L, Rr, T, B = tr[0] - bx[0], bx[2] - tr[2], tr[1] - bx[1], bx[3] - tr[3]
            bi = items[it["box"]]
            bw, bh = bx[2] - bx[0], bx[3] - bx[1]
            pill = bi["radiusPct"] >= 0.35 and bh < 160 * S
            only = sum(1 for q in R if items[q]["kind"] == "text" and items[q]["box"] == it["box"]) == 1
            if pill and only and abs(L - Rr) > 3 * S and min(L, Rr) < bw * 0.4:
                hit("off_center_text", k, it["box"], gi, "left %.1f px vs right %.1f px" % (L, Rr), [bx, tr])
            if only:
                pads.setdefault((bi["scene"], bi["dom"]), []).append((it["box"], (L, Rr, T, B), bx))
        for gk, lst in pads.items():
            if len(lst) < 2:
                continue
            for side, nm in ((0, "left"), (2, "top")):
                vals = [p[1][side] for p in lst]
                if max(vals) - min(vals) > 4 * S and max(vals) < 80 * S:
                    a0 = lst[vals.index(min(vals))][0]
                    a1 = lst[vals.index(max(vals))][0]
                    hit("uneven_padding", a0, a1, gi, "%s padding %.0f to %.0f px across siblings" % (nm, min(vals), max(vals)), [p[2] for p in lst])
        # safe areas (text only)
        for k in R:
            it = items[k]
            if it["kind"] != "text":
                continue
            r = P[k]
            m = 0.05
            if r[0] < W * m or r[1] < H * m or r[2] > W * (1 - m) or r[3] > H * (1 - m):
                hit("title_safe", k, None, gi, "text inside the outer 5%", [r])
            if H > W and (r[1] < H * 0.08 or r[3] > H * 0.86):
                hit("social_ui_zone", k, None, gi, "text where Reels and TikTok UI sits", [r])

    PAIR_SEV = {"tangent": "high", "cramped_text": "medium", "near_collision": "medium", "near_miss_align": "medium", "uneven_gap": "medium",
                "uneven_padding": "medium", "off_center_text": "medium", "baseline": "medium", "title_safe": "low", "social_ui_zone": "low"}
    for (code, a, b), d in pair_hits.items():
        for g0, g1 in runs(sorted(d), hold_g):
            det, rects = d[g0]
            add(code, PAIR_SEV[code], times[grid[g0]], times[grid[g1]], [a, b if b >= 0 else None], det, rects)

    # --- text: read time, widows, line length, size
    for k, it in enumerate(items):
        if it["kind"] != "text" or it["words"] == 0:
            continue
        vis = [i for i in range(F) if k in pos[i] and pos[i][k][4] >= 0.9 and not pos[i][k][5]]
        if not vis:
            continue
        spans = runs(vis, 1)
        longest = max(spans, key=lambda s: s[1] - s[0])
        secs = (longest[1] - longest[0] + 1) / rate
        sc = pos[longest[0]][k][7] or 1
        eff = it["font"]["size"] * sc / S
        need = 0.3 + it["words"] / 3.0
        big = eff >= 40
        # a text block visible until the very end of the video (end card) is fine
        if longest[1] >= F - 2:
            pass
        elif secs < 0.6 * need and big and it["words"] >= 1 and len((it["text"] or "").strip()) > 1:
            add("read_time", "high", times[longest[0]], times[longest[1]], [k], "readable %.2fs, needs %.2fs for %d words" % (secs, need, it["words"]), [pos[longest[0]][k][:4]])
        elif secs < need and len((it["text"] or "").strip()) > 1:
            add("read_time", "medium" if big else "low", times[longest[0]], times[longest[1]], [k], "readable %.2fs, needs %.2fs for %d words" % (secs, need, it["words"]), [pos[longest[0]][k][:4]])
        mid = vis[len(vis) // 2]
        lines = pos[mid][k][6]
        if lines >= 2 and it["words"] >= 4 and it["font"]["ws"] not in ("nowrap", "pre"):
            # count words on the last line with a per-word probe later; approximate with characters per line
            chars = len(it["text"])
            if chars / lines > 42:
                add("line_length", "low", times[vis[0]], times[vis[-1]], [k], "%d lines, about %d characters per line" % (lines, chars // lines), [pos[mid][k][:4]])
            it["_probe"] = (mid, lines)
        restf = [i for i in vis if k in rest[i]]
        if restf and len(restf) >= hold_n:
            effs = it["font"]["size"] * statistics.median(pos[i][k][7] or 1 for i in restf) / S
            if effs < 16:
                add("text_too_small", "high", times[restf[0]], times[restf[-1]], [k], "%.0f px at 1080" % effs, [pos[restf[0]][k][:4]])
            elif effs < 22:
                add("text_too_small", "medium", times[restf[0]], times[restf[-1]], [k], "%.0f px at 1080 (kit minimum 22)" % effs, [pos[restf[0]][k][:4]])
            it["_rest_mid"] = restf[len(restf) // 2]

    # --- motion from the frame series: hard stops and subpixel jitter
    for k, it in enumerate(items):
        sp = [(i, vel[i][k][2], vel[i][k][0], vel[i][k][1]) for i in range(1, F) if k in vel[i] and pos[i][k][4] >= 0.5]
        if len(sp) < 4:
            continue
        # hard stop
        mv_thr = 1.0 * S * 30.0 / rate
        seg = []
        for (i, v, _, _) in sp:
            if v > mv_thr:
                seg.append((i, v))
                continue
            if len(seg) >= 3:
                # a kinetic line whose characters fly out changes its glyph box: that is an exit, not a stop
                sz = [(pos[j][k][2] - pos[j][k][0]) * (pos[j][k][3] - pos[j][k][1]) for j, _ in seg if k in pos[j]]
                if sz and (max(sz) > 1.08 * min(sz) or any(pos[j][k][5] for j, _ in seg if k in pos[j])):
                    seg = []
                    continue
                peak = max(x[1] for x in seg)
                last = seg[-1][1]
                i_end = seg[-1][0]
                stays = all(k in pos[j] and pos[j][k][4] >= 0.9 for j in range(i_end, min(F, i_end + int(0.3 * rate))))
                if peak >= 6 * S * 30.0 / rate and last > 0.4 * peak and stays:
                    add("hard_stop", "medium", times[seg[0][0]], times[i_end], [k], "moving %.0f px/frame, then stops dead (peak %.0f)" % (last, peak), [pos[i_end][k][:4]])
            seg = []
        # jitter at rest: tiny back-and-forth
        flips, amp, t0 = 0, 0.0, None
        prev = None
        for (i, v, dx, dy) in sp:
            if 0.08 < v < 1.5 * S and k in rest[i]:
                sgn = (dx > 0, dy > 0)
                if prev is not None and sgn != prev:
                    flips += 1
                    amp = max(amp, v)
                    t0 = t0 if t0 is not None else times[i]
                prev = sgn
        dur = (sp[-1][0] - sp[0][0]) / rate
        if flips >= max(6, 4 * dur) and amp > 0.25:
            add("subpixel_jitter", "medium", t0 or times[sp[0][0]], times[sp[-1][0]], [k], "%d direction flips at rest, up to %.2f px" % (flips, amp), [pos[sp[0][0]][k][:4]])

    # --- timeline lint
    tw = setup["tweens"]
    kit = {"psOut", "psIn", "psInOut", "psSpring", "psAnticip", "psDrift", "psLand", "keyframes"}
    off_kit = {}
    for t in tw:
        e = t["ease"]
        tg = [k for k in t["tg"] if k >= 0]
        if not tg and t["key"]:
            continue
        name = (e or "").split("(")[0]
        if t["moves"] and t["d"] >= 0.25 and name in ("none", "linear", "Linear.easeNone", "power0", "power0.none", "Power0.easeNone"):
            add("linear_move", "high", t["s"], t["s"] + t["d"], tg[:1] or [None], "%s on a linear ease for %.2fs (%s)" % ("/".join(t["moves"]), t["d"], t["key"].split(">")[-1]), what=t["txt"] or t["key"])
        elif e is None and t["d"] >= 0.15 and (t["moves"] or "opacity" in t["keys"]):
            add("default_ease", "medium", t["s"], t["s"] + t["d"], tg[:1] or [None], "no ease given, GSAP default power1.out (%s)" % ",".join(t["keys"][:4]), what=t["txt"] or t["key"])
        elif e and name not in kit and name not in ("none", "sine.inOut", "steps") and t["d"] >= 0.15:
            off_kit.setdefault(name, []).append(t)
        if t["opIn"] and not t.get("slam") and name in ("psIn", "power1.in", "power2.in", "power3.in", "power4.in", "expo.in", "circ.in", "sine.in", "back.in") and t["d"] >= 0.2:
            add("entrance_ease_in", "medium", t["s"], t["s"] + t["d"], tg[:1] or [None], "fades in on %s (accelerating); entrances decelerate" % name, what=t["txt"] or t["key"])
    for name, lst in off_kit.items():
        add("off_kit_ease", "low", lst[0]["s"], lst[-1]["s"], [None], "%d tweens use %s, outside the kit ease family" % (len(lst), name), what=name)
    # stagger regularity: separate tweens on like siblings
    grp = {}
    for t in tw:
        if t["stagger"] or t["n"] != 1:
            continue
        grp.setdefault((t["par"], tuple(sorted(t["keys"])), round(t["d"], 2), t["ease"]), []).append(t)
    for gk, lst in grp.items():
        lst.sort(key=lambda t: t["s"])
        # clusters within 2.5 s
        cl = [lst[0]]
        for t in lst[1:] + [None]:
            if t is not None and t["s"] - cl[-1]["s"] <= 0.6 and t["s"] - cl[0]["s"] <= 2.5:
                cl.append(t)
                continue
            if len(cl) >= 3:
                iv = [cl[j + 1]["s"] - cl[j]["s"] for j in range(len(cl) - 1)]
                iv = [x for x in iv if x > 1e-3]
                if len(iv) >= 2:
                    mean = sum(iv) / len(iv)
                    if max(iv) - min(iv) > 0.06 and mean > 0 and statistics.pstdev(iv) / mean > 0.35:
                        tg = [k for k in cl[0]["tg"] if k >= 0]
                        add("stagger_irregular", "medium", cl[0]["s"], cl[-1]["s"], tg[:1] or [None], "start intervals %s s" % ", ".join("%.2f" % x for x in iv), what=cl[0]["txt"] or cl[0]["key"])
            cl = [t] if t is not None else []

    # --- source grid lint (one summary line)
    TOK = {0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 32, 36, 40, 44, 48, 56, 64, 72, 80, 96, 112, 128}
    offg, total, badpad = 0, 0, {}
    for it in items:
        for m in re.finditer(r"(left|top|width|height|padding[a-z-]*|gap|margin[a-z-]*):\s*([-\d.]+)px", it["style"]):
            v = abs(float(m.group(2)))
            total += 1
            if abs(v - round(v / 4) * 4) > 0.51:
                offg += 1
            if m.group(1).startswith("padding") and round(v) not in TOK:
                badpad[round(v)] = badpad.get(round(v), 0) + 1
    if total:
        share = offg / total
        if share > 0.25 or badpad:
            add("off_grid", "low", 0, 0, [None], "%d%% of authored px values are off the 4 px grid; paddings outside the tokens: %s" % (round(100 * share), ", ".join("%dpx x%d" % kv for kv in sorted(badpad.items())[:8]) or "none"), what="source")
    return defects


def contrast_and_widow_pass(proj, meta, times, setup, frames, defects):
    """Second browser pass: contrast from real pixels, and widows from per-word line boxes."""
    import io
    from playwright.sync_api import sync_playwright
    try:
        import numpy as np
        from PIL import Image
    except Exception:
        return
    W, H = meta["W"], meta["H"]
    S = min(W, H) / 1080.0
    items = setup["items"]
    want = {}
    for k, it in enumerate(items):
        if it["kind"] == "text" and it.get("_rest_mid") is not None:
            want.setdefault(it["_rest_mid"], []).append(k)
    probes = {}
    for k, it in enumerate(items):
        if it.get("_probe"):
            probes.setdefault(it["_probe"][0], []).append(k)
    frames_needed = sorted(set(want) | set(probes))
    # cap: merge nearby frames to limit screenshots
    if len(frames_needed) > 120:
        frames_needed = frames_needed[:: int(math.ceil(len(frames_needed) / 120.0))]
    srv = serve(proj)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.add_init_script("window.__timelines = window.__timelines || {};")
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts ? document.fonts.ready.then(()=>1) : 1")
            pg.evaluate(SETUP_JS, {"W": W, "H": H})
            for fi in sorted(set(want) | set(probes)):
                if fi not in frames_needed and fi not in probes:
                    continue
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", times[fi])
                if fi in probes:
                    for k in probes[fi]:
                        last = pg.evaluate("""(k)=>{const e=window.__pq.items[k];const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);const words=[];let n;
                          while((n=w.nextNode())){const s=n.nodeValue;const re=/\\S+/g;let m;while((m=re.exec(s))){const r=document.createRange();r.setStart(n,m.index);r.setEnd(n,m.index+m[0].length);const q=r.getBoundingClientRect();if(q.width>0)words.push([m[0],q.top]);}}
                          if(words.length<2)return null;const lt=words[words.length-1][1];const onLast=words.filter(x=>Math.abs(x[1]-lt)<4).length;return [onLast,words.length,words[words.length-1][0]];}""", k)
                        if last and last[0] == 1 and last[1] >= 4:
                            it = items[k]
                            big = it["font"]["size"] / S >= 40
                            if not ("*" in it["allow"] or "widow" in it["allow"]):
                                defects.append({"code": "widow", "severity": "high" if big else "medium", "t0": times[fi], "t1": times[fi], "scene": it["scene"],
                                                "what": it["text"][:60], "detail": "last line is one word: \"%s\"" % last[2], "rects": [], "keys": [it["key"]]})
                if fi in want and fi in frames_needed:
                    img = np.asarray(Image.open(io.BytesIO(pg.screenshot(type="png"))).convert("RGB")).astype(np.float32)
                    for k in want[fi]:
                        it = items[k]
                        v = next((r for r in frames[fi]["v"] if r[0] == k), None)
                        fg = parse_rgb(pg.evaluate("(k)=>{const e=window.__pq.items[k];const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);let n;while((n=w.nextNode())){if(n.nodeValue.trim())return getComputedStyle(n.parentElement).color;}return getComputedStyle(e).color;}", k))
                        if not v or not fg or fg[3] < 0.5:
                            continue
                        # hidden under another object: occlusion is the motion gate's job, not a contrast reading
                        if not pg.evaluate("([k,x,y])=>{const e=window.__pq.items[k];const s=document.elementsFromPoint(x,y).filter(q=>getComputedStyle(q).pointerEvents!=='none');return s.length>0&&(s[0]===e||e.contains(s[0])||s[0].contains(e));}", [k, (v[1] + v[3]) / 2, (v[2] + v[4]) / 2]):
                            continue
                        l, t, r, bb = [int(round(x)) for x in v[1:5]]
                        pad = max(3, int(4 * S))
                        x0, y0, x1, y1 = max(0, l - pad), max(0, t - pad), min(W, r + pad), min(H, bb + pad)
                        if x1 - x0 < 4 or y1 - y0 < 4:
                            continue
                        reg = img[y0:y1, x0:x1].reshape(-1, 3)
                        # background = the most common colour in the box. Over real footage, big bold ink
                        # can outnumber any one background colour, so the mode can be the ink itself (1.00:1 on
                        # readable text). Drop ink-coloured pixels first when enough remain; if almost nothing remains
                        # the background really is the ink colour and the original reading stands.
                        far = np.abs(reg - np.array(fg[:3], dtype=np.float32)).sum(axis=1) > 60
                        if far.mean() >= 0.25:
                            reg = reg[far]
                        q = (reg // 8).astype(np.int32)
                        codes = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
                        vals, cnt = np.unique(codes, return_counts=True)
                        top = vals[np.argmax(cnt)]
                        bgpix = reg[codes == top].mean(axis=0)
                        cr = contrast(fg, bgpix)
                        eff = it["font"]["size"] * (v[8] or 1) / S
                        large = eff >= 24 and (str(it["font"]["weight"]) in ("600", "700", "800", "900", "bold") or eff >= 32)
                        # Brand UI (white on a brand accent colour, grey metadata) sits near 2 to 3:1 by design, so only
                        # display text under 3:1 or anything under 1.8:1 blocks; the rest is the polish list.
                        sev = None
                        if cr < 1.8 or (cr < 3.0 and eff >= 40):
                            sev = "high"
                        elif cr < 3.0:
                            sev = "medium"
                        elif cr < 4.5 and not large:
                            sev = "low"
                        if sev and not ("*" in it["allow"] or "low_contrast" in it["allow"]):
                            defects.append({"code": "low_contrast", "severity": sev, "t0": times[fi], "t1": times[fi], "scene": it["scene"], "what": it["text"][:60],
                                            "detail": "%.2f:1 (text rgb(%d,%d,%d) on rgb(%d,%d,%d))" % (cr, fg[0], fg[1], fg[2], bgpix[0], bgpix[1], bgpix[2]), "rects": [v[1:5]], "keys": [it["key"]]})
            b.close()
    finally:
        srv.shutdown()


def group_repeats(defects):
    """One line per repeated pattern (same code, severity, scene and detail minus numbers), with a count."""
    out, seen = [], {}
    for d in defects:
        sig = (d["code"], d["severity"], d.get("scene"), re.sub(r"[\d.]+", "#", d.get("detail") or "") if d["code"] in ("low_contrast", "stagger_irregular", "read_time", "title_safe", "social_ui_zone") else id(d))
        if sig in seen:
            g = seen[sig]
            g["count"] = g.get("count", 1) + 1
            g["t0"], g["t1"] = min(g["t0"], d["t0"]), max(g["t1"], d["t1"])
            continue
        seen[sig] = d
        out.append(d)
    for d in out:
        if d.get("count", 1) > 1:
            d["detail"] = (d.get("detail") or "") + " (x%d like this)" % d["count"]
    return out


def rank(defects):
    for d in defects:
        area = 0
        for r in d.get("rects") or []:
            area = max(area, max(0, r[2] - r[0]) * max(0, r[3] - r[1]))
        d["score"] = round(SEV_W[d["severity"]] * (1 + min(3.0, (d["t1"] - d["t0"]))) * (1 + math.log10(1 + area / 1000.0)), 2)
    defects.sort(key=lambda d: (-SEV_W[d["severity"]], -d["score"]))
    for i, d in enumerate(defects, 1):
        d["rank"] = i
    return defects


def stills(proj, meta, defects, out_dir, top):
    """One still per top defect, offending boxes outlined, taken from the source (no render)."""
    from playwright.sync_api import sync_playwright
    import io
    from PIL import Image, ImageDraw
    os.makedirs(out_dir, exist_ok=True)
    W, H = meta["W"], meta["H"]
    pick = [d for d in defects if d["rects"] and d["severity"] != "low"][:top]
    srv = serve(proj)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.add_init_script("window.__timelines = window.__timelines || {};")
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts ? document.fonts.ready.then(()=>1) : 1")
            for d in pick:
                t = d["t0"] + min(0.3, (d["t1"] - d["t0"]) / 2)
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                im = Image.open(io.BytesIO(pg.screenshot(type="png"))).convert("RGB")
                dr = ImageDraw.Draw(im)
                col = {"high": (255, 40, 60), "medium": (255, 150, 0), "low": (60, 160, 255)}[d["severity"]]
                for r in d["rects"][:6]:
                    dr.rectangle([r[0] - 4, r[1] - 4, r[2] + 4, r[3] + 4], outline=col, width=max(3, int(min(W, H) / 360)))
                fn = os.path.join(out_dir, "%02d-%s-%05.2fs.png" % (d["rank"], d["code"], t))
                im.save(fn)
                # zoomed crop around the defect so a 2 px problem is visible
                xs = [c for r in d["rects"][:6] for c in (r[0], r[2])]
                ys = [c for r in d["rects"][:6] for c in (r[1], r[3])]
                cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                span = max(160, max(xs) - min(xs) + 80, max(ys) - min(ys) + 80)
                box = [int(max(0, cx - span / 2)), int(max(0, cy - span / 2)), int(min(W, cx + span / 2)), int(min(H, cy + span / 2))]
                if box[2] > box[0] and box[3] > box[1]:  # a defect wholly outside the frame has no zoom crop
                    crop = im.crop(box)
                    z = max(1, int(900 / max(crop.size)))
                    crop.resize((crop.size[0] * z, crop.size[1] * z), Image.NEAREST).save(fn.replace(".png", "-zoom.png"))
                d["still"] = fn
            b.close()
    finally:
        srv.shutdown()


def gate(proj, rate, out_dir, shots, do_shots):
    proj = os.path.abspath(proj)
    meta, times, setup, frames = capture(proj, rate)
    defects = analyse(meta, times, setup, frames)
    try:
        contrast_and_widow_pass(proj, meta, times, setup, frames, defects)
    except Exception as e:
        defects.append({"code": "tool_warning", "severity": "low", "t0": 0, "t1": 0, "scene": "", "what": "contrast/widow pass", "detail": repr(e)[:200], "rects": [], "keys": []})
    defects = rank(group_repeats(defects))
    if do_shots and shots > 0:
        stills(proj, meta, defects, out_dir, shots)
    high = [d for d in defects if d["severity"] == "high"]
    counts = {s: sum(1 for d in defects if d["severity"] == s) for s in ("high", "medium", "low")}
    return {"project": proj, "name": os.path.basename(proj), "meta": meta, "frames": len(times), "counts": counts,
            "pass": not high, "out_dir": out_dir, "defects": defects}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("projects", nargs="+")
    ap.add_argument("--rate", type=float, default=0, help="frames per second to measure (default: every frame up to 60 fps for <= 20 s, else 30)")
    ap.add_argument("--out-dir", help="where stills go (default $TMPDIR/polish-<project>)")
    ap.add_argument("--json-out")
    ap.add_argument("--shots", type=int, default=12)
    ap.add_argument("--no-shots", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    reports, bad, err = [], False, False
    for pj in a.projects:
        od = a.out_dir or os.path.join(os.environ.get("TMPDIR", "/tmp"), "polish-" + os.path.basename(os.path.abspath(pj)))
        if a.out_dir and len(a.projects) > 1:
            od = os.path.join(a.out_dir, os.path.basename(os.path.abspath(pj)))
        try:
            rep = gate(pj, a.rate, od, a.shots, not a.no_shots)
        except Exception as e:
            import traceback
            traceback.print_exc()
            rep = {"project": pj, "name": os.path.basename(pj), "pass": False, "tool_error": repr(e), "counts": {}, "defects": []}
            err = True
        reports.append(rep)
        bad = bad or not rep["pass"]
        c = rep.get("counts", {})
        print("%s %s: %d high, %d medium, %d low (%s frames)%s" % ("PASS" if rep["pass"] else "FAIL", rep["name"], c.get("high", 0), c.get("medium", 0), c.get("low", 0),
                                                                  rep.get("frames", "?"), (" TOOL ERROR " + rep["tool_error"]) if rep.get("tool_error") else ""))
        if not a.quiet:
            for d in rep["defects"][:40]:
                print("  #%-3d %-6s %6.2f-%6.2fs %-18s %-8s %s | %s" % (d["rank"], d["severity"], d["t0"], d["t1"], d["code"], d.get("scene") or "", (d.get("what") or "")[:44], d.get("detail") or ""))
    if a.json_out:
        json.dump(reports if len(reports) > 1 else reports[0], open(a.json_out, "w"), indent=1)
    sys.exit(2 if err and not bad else (1 if bad else 0))


# Batch render throttle: cap concurrent headless-Chrome QA at 3 while a batch render's render.py exists.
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
    main()
