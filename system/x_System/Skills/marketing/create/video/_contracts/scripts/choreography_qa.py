#!/usr/bin/env python3
"""Choreography QA gate for HTML video compositions (HyperFrames and the YourCompany Studio kit).

Why this exists: animations can break when the wrong object moves
first, especially in short videos, so sub-second frame sampling is needed. The motion QA gate
(motion_qa_gate.py) samples at 10 fps and checks layout (text overflow, collisions, paint order). It never
asks WHEN each thing starts moving relative to the things it belongs to. This gate does.

How it works
  1. Reads the GSAP timeline itself (window.__timelines.main), walking nested timelines, staggers and
     keyframes, so every tween's exact start, end, target and animated properties are known. No guessing
     from pixels.
  2. Seeks the paused timeline at a dense uniform rate and records, for every animated element and every
     card, image and text block: its own effective opacity, its ancestors' opacity (scene gate), and its
     box. Default rate is EVERY FRAME (the composition's data-fps) for videos of 20 s or less, and 30 fps
     for longer ones. --rate overrides.
  3. Runs these rules (codes in brackets; waive one on purpose with data-qa-allow="<code>" on the element or
     a wrapper, and say why in the source):
     [mid_motion_reveal]    error  an element's tween starts while its scene or parent is still hidden, so
                                   it first appears already mid-move (the move "starts before the object").
     [label_before_object]  error  a label, pill or badge that sits ON an object (not its DOM child)
                                   appears before that object does. In one app window ([data-ui]), a pop-up or page
                                   drawn over the text is not an object it sits on.
     [line_before_source]   error  a connector or stroke starts drawing before the object it leaves from
                                   is visible.
     [effect_before_cause]  error  the object a connector points at appears or reacts before the line
                                   reaches it.
     [pop]                  error  a visible element appears in one frame with no transition, mid-scene
                                   (not on a scene cut or wipe).
     [jump]                 error  a visible element teleports: one-frame displacement or resize that is a
                                   spike against its neighbouring frames.
     [vanish]               warning  a visible element disappears in one frame mid-scene.
     [reading_order]        warning  a row or column of like siblings enters out of reading order
                                   (top to bottom, then left to right).
     [declared_order]       error  the storyboard's intended order is broken. Declare it either with
                                   data-beat="N" on elements (per scene, ascending) or with choreo.json in the
                                   project: {"beats": [{"select": "<css>", "label": "<beat>"}, ...]} in
                                   storyboard order. Each beat's onset must not precede the previous beat's.
  A finding is reported with its time, scene and both elements, so the fix in source is obvious.

Exit code 0 = pass, 1 = errors (fail-closed), 2 = tool error.

Usage:
  choreography_qa.py <project-dir> [<project-dir> ...] [--rate N] [--json-out report.json] [--quiet]
"""
import argparse, functools, http.server, json, math, os, re, socketserver, sys, threading

SETUP_JS = r"""
(args) => {
  const tl = window.__timelines.main;
  const root = document.getElementById('root') || document.body;
  const W = args.W, H = args.H;
  const META = new Set(['duration','ease','stagger','delay','onUpdate','onComplete','onStart','onRepeat','onReverseComplete','immediateRender','overwrite','transformOrigin','repeat','yoyo','repeatDelay','id','callbackScope','data','lazy','paused','runBackwards','startAt','parent','keyframes','inherit','onUpdateParams','onCompleteParams','onStartParams','force3D','defaults','smoothOrigin','svgOrigin','yoyoEase','reversed']);
  const canon = (e) => {
    let n = e;
    while (n.parentElement && n.tagName === 'SPAN' && n.parentElement.tagName === 'SPAN') n = n.parentElement;
    if (n.tagName === 'SPAN' && n.parentElement && n.parentElement !== root && [...n.parentElement.children].every(c => c.tagName === 'SPAN')) n = n.parentElement;
    return n;
  };
  const els = [], idx = new Map();
  const reg = (e) => { if (idx.has(e)) return idx.get(e); const k = els.push(e) - 1; idx.set(e, k); return k; };
  const tweens = [];
  const walk = (t, off) => {
    for (const ch of t.getChildren(false, true, true)) {
      const st = off + ch.startTime();
      if (typeof ch.targets !== 'function') { walk(ch, st); continue; }
      if (ch.timeline && ch.timeline.getChildren) { walk(ch.timeline, st); continue; }
      const v = ch.vars || {};
      const keys = [...new Set(Object.keys(v).concat(Object.keys(v.startAt || {})))].filter(k => !META.has(k) && typeof v[k] !== 'function');
      if (!keys.length) continue;
      const tg = [];
      for (const x of ch.targets()) if (x && x.nodeType === 1) tg.push(reg(canon(x)));
      if (!tg.length) continue;
      tweens.push({ s: +st.toFixed(4), d: +ch.totalDuration().toFixed(4), keys, tg });
    }
  };
  walk(tl, 0);
  // also track every card, image and text block inside the composition
  const cs = (e) => getComputedStyle(e);
  const alphaOf = (c) => { if (!c || c === 'transparent') return 0; const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return 1; const p = m[1].split(/[ ,\/]+/).filter(Boolean); return p.length >= 4 ? parseFloat(p[3]) : 1; };
  const ownText = (e) => { let s = ''; for (const c of e.childNodes) if (c.nodeType === 3) s += c.nodeValue; return s.trim(); };
  for (const e of root.querySelectorAll('*')) {
    const tag = e.tagName.toLowerCase();
    if (['script','style','audio','video','source'].includes(tag)) continue;
    if (e instanceof SVGElement && tag !== 'svg' && tag !== 'path' && tag !== 'line' && tag !== 'polyline') continue;
    const c = cs(e);
    const t = ownText(e);
    const isImg = tag === 'img' || tag === 'canvas' || (c.backgroundImage && c.backgroundImage !== 'none' && !/gradient/.test(c.backgroundImage));
    const card = alphaOf(c.backgroundColor) >= 0.6;
    if (t.length >= 2 || isImg || card) reg(canon(e));
    if (els.length > 1400) break;
  }
  const sceneSel = '.sc, [data-scene], section, [data-start]:not([data-composition-id])';
  const scenes = [...root.querySelectorAll(sceneSel)];
  const sIdx = new Map(scenes.map((s, i) => [s, i]));
  const keyOf = (e) => { const parts = []; let n = e; while (n && n.nodeType === 1 && n !== root) { if (n.id) { parts.unshift('#' + n.id); break; } const p = n.parentElement; if (!p) break; parts.unshift(n.tagName.toLowerCase() + ':' + [...p.children].indexOf(n)); n = p; } return parts.join('>'); };
  const order = new Map([...root.querySelectorAll('*')].map((e, i) => [e, i]));
  const info = els.map((e) => {
    const tag = e.tagName.toLowerCase();
    const c = cs(e);
    const sc = e.closest(sceneSel);
    let par = -1; for (let n = e.parentElement; n && n !== root; n = n.parentElement) if (idx.has(n)) { par = idx.get(n); break; }
    const tx = (e.textContent || '').trim().replace(/\s+/g, ' ');
    const bg = c.backgroundColor, rr = e.getBoundingClientRect();
    const shape = (tag === 'path' || tag === 'line' || tag === 'polyline') ? ('line/stroke ' + (c.stroke || '')) : ((alphaOf(bg) >= 0.6 ? 'shape ' + bg + ' ' : tag + ' ') + Math.round(rr.width) + 'x' + Math.round(rr.height) + (e.className && typeof e.className === 'string' ? ' .' + e.className : ''));
    const isImg = tag === 'img' || tag === 'canvas' || tag === 'svg' || (c.backgroundImage && c.backgroundImage !== 'none' && !/gradient/.test(c.backgroundImage));
    const aw = e.closest('[data-qa-allow]');
    const allow = aw ? aw.getAttribute('data-qa-allow').split(',').map(s => s.trim()) : [];
    const beatEl = e.closest('[data-beat]');
    return {
      key: keyOf(e), tag, par, ord: order.get(e), win: order.has(e.closest('[data-ui]')) ? order.get(e.closest('[data-ui]')) : -1, scene: sc ? (sc.id || keyOf(sc)) : '', sceneIdx: sc ? sIdx.get(sc) : -1,
      text: ownText(e).slice(0, 50), hasContent: !!(e.children.length > 0 || tx.length > 0),
      desc: ownText(e) ? ownText(e).slice(0, 50) : (tx && tx.length <= 50) ? tx : (tx && e.children.length > 0 && [...e.children].every(ch => ch.tagName === 'SPAN')) ? tx.slice(0, 50) : (tag === 'img' ? 'image ' + (e.getAttribute('src') || '').split('/').pop() : shape),
      isText: ownText(e).length >= 2 || (e.children.length > 0 && [...e.children].every(ch => ch.tagName === 'SPAN') && tx.length >= 2),
      isImg, isCard: alphaOf(c.backgroundColor) >= 0.6, isStroke: ['path','line','polyline'].includes(tag),
      allow, beat: beatEl && beatEl === e ? parseFloat(beatEl.getAttribute('data-beat')) : null,
    };
  });
  // ancestry matrix for tracked elements (i is ancestor of j)
  const anc = els.map((e) => { const a = []; for (let n = e.parentElement; n && n !== root; n = n.parentElement) if (idx.has(n)) a.push(idx.get(n)); return a; });
  window.__ch = { els, scenes };
  return { tweens, info, anc, nScenes: scenes.length, sceneIds: scenes.map(s => s.id || keyOf(s)) };
}
"""

FRAME_JS = r"""
() => {
  const E = window.__ch.els, S = window.__ch.scenes;
  const memo = new Map(), csm = new Map();
  const cs = (e) => { let c = csm.get(e); if (!c) { c = getComputedStyle(e); csm.set(e, c); } return c; };
  const opOf = (e) => { if (!e || e.nodeType !== 1) return 1; if (memo.has(e)) return memo.get(e); const c = cs(e); let v = c.display === 'none' ? 0 : parseFloat(c.opacity || '1'); if (v > 0.001) v *= opOf(e.parentElement); memo.set(e, v); return v; };
  const out = new Array(E.length * 6);
  for (let k = 0; k < E.length; k++) {
    const e = E[k], c = cs(e);
    const vis = c.visibility === 'visible';
    const r = e.getBoundingClientRect();
    out[k * 6] = vis ? +opOf(e).toFixed(3) : 0;
    out[k * 6 + 1] = vis ? +opOf(e.parentElement).toFixed(3) : 0;
    out[k * 6 + 2] = Math.round(r.left); out[k * 6 + 3] = Math.round(r.top); out[k * 6 + 4] = Math.round(r.width); out[k * 6 + 5] = Math.round(r.height);
  }
  const sv = S.map(s => cs(s).visibility === 'visible' && cs(s).display !== 'none' ? 1 : 0);
  const wipe = S.some(s => { const c = cs(s); return c.visibility === 'visible' && c.clipPath && c.clipPath !== 'none'; }) ? 1 : 0;
  return [out, sv, wipe];
}
"""

ENDPOINTS_JS = r"""
(ix) => ix.map((k) => {
  const p = window.__ch.els[k];
  try {
    const L = p.getTotalLength(); const m = p.getScreenCTM(); if (!m || !L) return null;
    const a = p.getPointAtLength(0), b = p.getPointAtLength(L);
    const A = new DOMPoint(a.x, a.y).matrixTransform(m), B = new DOMPoint(b.x, b.y).matrixTransform(m);
    return [A.x, A.y, B.x, B.y];
  } catch (e) { return null; }
})
"""

ENTER_KEYS = {"opacity", "autoAlpha", "scale", "scaleX", "scaleY", "x", "y", "xPercent", "yPercent", "rotation",
              "rotationX", "rotationY", "clipPath", "strokeDashoffset", "filter", "left", "top", "width", "height"}
STRUCT_KEYS = {"visibility", "zIndex", "display", "pointerEvents"}
SEVERITY = {"mid_motion_reveal": "error", "label_before_object": "error", "line_before_source": "error",
            "effect_before_cause": "error", "pop": "error", "jump": "error", "vanish": "warning",
            "reading_order": "warning", "declared_order": "error"}


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(directory):
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=directory))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def comp_meta(index_html):
    s = open(index_html).read()
    m = re.search(r'data-composition-id="main"[^>]*', s) or re.search(r'data-composition-id=[^>]*', s)
    tag = m.group(0) if m else ""
    g = lambda k, d: float(re.search(k + r'="([\d.]+)"', tag).group(1)) if re.search(k + r'="([\d.]+)"', tag) else d
    return {"W": int(g("data-width", 1920)), "H": int(g("data-height", 1080)), "DUR": g("data-duration", 30.0), "FPS": g("data-fps", 30.0)}


def capture(proj, rate):
    from playwright.sync_api import sync_playwright
    meta = comp_meta(os.path.join(proj, "index.html"))
    W, H, DUR = meta["W"], meta["H"], meta["DUR"]
    n = int(math.floor(DUR * rate))
    times = [round(i / rate, 5) for i in range(n)]
    srv = serve(proj)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": W, "height": H})
            pg.add_init_script("window.__timelines = window.__timelines || {};")  # the HyperFrames runtime normally provides this
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)
            pg.evaluate("document.fonts ? document.fonts.ready.then(()=>1) : 1")
            setup = pg.evaluate(SETUP_JS, {"W": W, "H": H})
            frames = []
            for t in times:
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                frames.append(pg.evaluate(FRAME_JS))
            # connector endpoints, read at the end of each draw tween
            ends = {}
            for tw in setup["tweens"]:
                if "strokeDashoffset" in tw["keys"]:
                    pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", min(DUR - 1e-3, tw["s"] + tw["d"]))
                    for k, e in zip(tw["tg"], pg.evaluate(ENDPOINTS_JS, tw["tg"])):
                        if e:
                            ends[(k, tw["s"])] = e
            # declared order from choreo.json selectors
            beats = []
            cj = os.path.join(proj, "choreo.json")
            if os.path.exists(cj):
                spec = json.load(open(cj))
                for i, bt in enumerate(spec.get("beats", [])):
                    ks = pg.evaluate("(sel)=>{const m=[];for(const e of document.querySelectorAll(sel)){let n=e;const E=window.__ch.els;let k=E.indexOf(n);while(k<0&&n.parentElement){n=n.parentElement;k=E.indexOf(n);}if(k>=0)m.push(k);}return m;}", bt["select"])
                    beats.append({"order": i, "label": bt.get("label") or bt["select"], "idx": ks})
            b.close()
    finally:
        srv.shutdown()
    return meta, times, setup, frames, ends, beats


def analyse(meta, times, setup, frames, ends, beats, rate):
    W, H = meta["W"], meta["H"]
    info, tweens, anc = setup["info"], setup["tweens"], setup["anc"]
    N, T = len(info), len(times)
    dt = 1.0 / rate
    op = [[frames[i][0][k * 6] for i in range(T)] for k in range(N)]
    aop = [[frames[i][0][k * 6 + 1] for i in range(T)] for k in range(N)]
    rect = [[frames[i][0][k * 6 + 2:k * 6 + 6] for i in range(T)] for k in range(N)]
    svis = [[frames[i][1][s] for i in range(T)] for s in range(setup["nScenes"])]
    wipe = [frames[i][2] for i in range(T)]
    ancset = [set(a) for a in anc]
    area = lambda r: max(0, r[2]) * max(0, r[3])
    onscreen = lambda r: r[2] > 0 and r[3] > 0 and r[0] + r[2] > 0 and r[1] + r[3] > 0 and r[0] < W and r[1] < H
    maxA = [max((area(rect[k][i]) for i in range(T) if op[k][i] >= 0.5), default=0) for k in range(N)]
    huge = [max((area(rect[k][i]) for i in range(T)), default=0) > 0.45 * W * H for k in range(N)]
    visible = lambda k, i: op[k][i] >= 0.5 and onscreen(rect[k][i])

    def vis_on(k):
        for i in range(T):
            if visible(k, i):
                return i
        return None

    VON = [vis_on(k) for k in range(N)]

    def scene_cut(k, i):
        s = info[k]["sceneIdx"]
        if s is not None and s >= 0 and (svis[s][i] != svis[s][max(0, i - 1)]):
            return True
        return bool(wipe[i] or wipe[max(0, i - 1)]) and s is not None and s >= 0 and svis[s][max(0, i - 2)] == 0

    def scene_on(k):
        s = info[k]["sceneIdx"]
        if s is None or s < 0:
            return 0
        for i in range(T):
            if svis[s][i]:
                return i
        return None

    allowed = lambda k, code: code in info[k]["allow"] or "*" in info[k]["allow"]
    def name(k):
        r = rect[k][VON[k]] if VON[k] is not None else rect[k][0]
        return '"%s" at %d,%d' % (info[k]["desc"] or info[k]["key"], r[0], r[1])
    finds = []

    def add(code, t0, k, detail, other=None, t1=None):
        if allowed(k, code) or (other is not None and allowed(other, code)):
            return
        f0 = int(round(t0 * rate))
        finds.append({"rect": rect[k][min(T - 1, f0)], "other_rect": rect[other][min(T - 1, f0)] if other is not None else None, "code": code, "severity": SEVERITY[code], "t0": round(t0, 3), "t1": round(t1 if t1 is not None else t0, 3),
                      "scene": info[k]["scene"], "what": name(k), "other": name(other) if other is not None else None,
                      "detail": detail, "key": info[k]["key"]})

    tw_by = {}
    for tw in tweens:
        for k in tw["tg"]:
            tw_by.setdefault(k, []).append(tw)

    # 1. mid_motion_reveal: own tween starts while the element's scene/parent is hidden and is still running when it appears
    for k, tws in tw_by.items():
        if huge[k]:
            continue
        g = next((i for i in range(T) if aop[k][i] >= 0.5), None)
        if g is None or g == 0:
            continue
        gt = times[g]
        for tw in tws:
            if tw["d"] < 0.15 or tw["d"] > 3.0 or not (set(tw["keys"]) & ENTER_KEYS):
                continue
            s, e = tw["s"], tw["s"] + tw["d"]
            if s < gt - 0.1 and e > gt + 0.1 and (gt - s) / tw["d"] >= 0.15:
                par = info[k]["par"]
                gate = "its parent " + name(par) if par >= 0 and VON[par] is not None and abs(VON[par] - g) <= 1 else "its scene"
                add("mid_motion_reveal", s, k, "starts moving %.2fs before %s is visible, so it first appears already %d%% through its move" %
                    (gt - s, gate, round(100 * (gt - s) / tw["d"])), t1=gt)
                break

    # 2. label_before_object: text/pill sitting ON an object it is not a child of, visible first
    objs = [k for k in range(N) if (info[k]["isImg"] or (info[k]["isCard"] and info[k]["hasContent"])) and not huge[k] and not info[k]["isText"] and VON[k] is not None]
    labels = [k for k in range(N) if info[k]["isText"] and not huge[k] and VON[k] is not None]
    for t in labels:
        for o in objs:
            if o == t or o in ancset[t] or t in ancset[o] or info[o]["sceneIdx"] != info[t]["sceneIdx"]:
                continue
            if VON[t] >= VON[o] - int(0.12 * rate):
                continue
            so = scene_on(o)
            if so is not None and VON[o] <= so + 1:
                continue
            # inside one app window: a pop-up or next page drawn over the text covers it, the text does not sit on it
            same = info[t]["win"] >= 0 and info[t]["win"] == info[o]["win"]
            if same and info[t]["ord"] < info[o]["ord"]:
                continue
            f = min(T - 1, VON[o] + int(0.6 * rate))
            if not (visible(t, f) and visible(o, f)):
                if same:  # the old page leaves as the new one arrives
                    continue
                f = VON[o]
                if not visible(t, f):
                    continue
            rt, ro = rect[t][f], rect[o][f]
            ix = max(0, min(rt[0] + rt[2], ro[0] + ro[2]) - max(rt[0], ro[0])) * max(0, min(rt[1] + rt[3], ro[1] + ro[3]) - max(rt[1], ro[1]))
            if area(rt) == 0 or ix / area(rt) < 0.6 or area(ro) < 1.2 * area(rt):
                continue
            # the object is not merely behind the label from the start of the label's life
            add("label_before_object", times[VON[t]], t, "appears %.2fs before the object it sits on" % ((VON[o] - VON[t]) * dt), other=o, t1=times[VON[o]])

    # 3. connectors: line_before_source / effect_before_cause
    def owner_at(pt, i, exclude):
        best, ba = None, 1e18
        for o in objs:
            if o in exclude or not visible(o, i):
                continue
            r = rect[o][i]
            if maxA[o] >= 900 and r[0] - 30 <= pt[0] <= r[0] + r[2] + 30 and r[1] - 30 <= pt[1] <= r[1] + r[3] + 30 and area(r) < ba:
                best, ba = o, area(r)
        return best

    for (k, s), e in ends.items():
        tw = next((x for x in tw_by.get(k, []) if x["s"] == s and "strokeDashoffset" in x["keys"]), None)
        if not tw or tw["d"] < 0.1:
            continue
        te = s + tw["d"]
        ie = min(T - 1, int(round(te * rate)))
        excl = set(anc[k]) | {k}
        src = owner_at((e[0], e[1]), ie, excl)
        dst = owner_at((e[2], e[3]), ie, excl)
        if src is not None and VON[src] is not None and times[VON[src]] > s + 0.1:
            add("line_before_source", s, k, "starts drawing %.2fs before the object it leaves from, %s, is visible" % (times[VON[src]] - s, name(src)), other=src, t1=times[VON[src]])
        if dst is not None and dst != src and VON[dst] is not None:
            vt = times[VON[dst]]
            if s + 0.05 < vt < te - 0.15:
                add("effect_before_cause", vt, dst, "appears %.2fs before the line reaches it" % (te - vt), other=k, t1=te)
            else:
                for rt in tw_by.get(dst, []):
                    if vt + 0.05 < rt["s"] and s <= rt["s"] < te - 0.15 and set(rt["keys"]) - STRUCT_KEYS:
                        add("effect_before_cause", rt["s"], dst, "reacts (%s) %.2fs before the line reaches it" % (",".join(rt["keys"][:3]), te - rt["s"]), other=k, t1=te)
                        break

    # 4. pops, vanishes and jumps
    tracked_min = lambda k: (info[k]["isText"] and len(info[k]["desc"]) >= 2) or area(rect[k][VON[k] or 0]) >= 900 or info[k]["isImg"]
    popped = {}
    for k in range(N):
        if huge[k] or VON[k] is None or not tracked_min(k):
            continue
        for i in range(1, T):
            if scene_cut(k, i):
                continue
            a, b_ = op[k][i - 1], op[k][i]
            if a < 0.1 and b_ >= 0.85 and onscreen(rect[k][i]):
                popped.setdefault(i, set()).add(k)
            elif a >= 0.85 and b_ < 0.1 and onscreen(rect[k][i - 1]) and not any(svis[s][i] != svis[s][i - 1] for s in range(len(svis))):
                if not any(p in range(N) and op[p][i - 1] >= 0.85 and op[p][i] < 0.1 for p in anc[k]):
                    add("vanish", times[i], k, "disappears in one frame mid-scene")
    for i, ks in popped.items():
        for k in ks:
            if any(p in ks for p in anc[k]):
                continue  # report the outermost element only
            add("pop", times[i], k, "appears in one frame with no transition (opacity 0 to %.2f)" % op[k][i])
    jumped = {}
    diag = math.hypot(W, H)
    for k in range(N):
        if huge[k] or VON[k] is None:
            continue
        c = [(r[0] + r[2] / 2, r[1] + r[3] / 2, r[2], r[3]) for r in rect[k]]
        d = [0.0] + [math.hypot(c[i][0] - c[i - 1][0], c[i][1] - c[i - 1][1]) for i in range(1, T)]
        dw = [0.0] + [max(abs(c[i][2] - c[i - 1][2]), abs(c[i][3] - c[i - 1][3])) for i in range(1, T)]
        for i in range(2, T - 1):
            if not (visible(k, i) and visible(k, i - 1)) or scene_cut(k, i) or scene_cut(k, i + 1):
                continue
            nb = max(d[i - 1], d[i + 1], 2.0)
            nbw = max(dw[i - 1], dw[i + 1], 2.0)
            sz = dw[i] / max(1, c[i - 1][2], c[i - 1][3])
            # a spike against both neighbouring frames is a teleport; a fast but smooth ease is not
            if (d[i] > max(40, 0.03 * diag) and d[i] > 4 * nb) or (dw[i] > 40 and sz > 0.3 and dw[i] > 4 * nbw):
                jumped.setdefault(i, {})[k] = (d[i], sz)
    for i, ks in jumped.items():
        for k, (dd, sz) in ks.items():
            if any(p in ks for p in anc[k]):
                continue
            add("jump", times[i], k, "jumps %dpx%s in one frame" % (dd, (" and resizes %d%%" % (sz * 100)) if sz > 0.3 else ""))

    # 5. reading order among like siblings (same parent, similar size, entering after the scene opens)
    groups = {}
    for k in range(N):
        if VON[k] is None or huge[k]:
            continue
        so = scene_on(k)
        if so is None or VON[k] <= so + int(0.05 * rate):
            continue
        r = rect[k][min(T - 1, VON[k] + int(0.8 * rate))]
        groups.setdefault((info[k]["par"], info[k]["sceneIdx"], info[k]["tag"], round(r[3] / 12)), []).append((k, r))
    for g, mem in groups.items():
        if len(mem) < 3:
            continue
        ws = [r[2] for _, r in mem]
        if max(ws) > 1.25 * max(1, min(ws)):
            continue
        h = max(1, sum(r[3] for _, r in mem) / len(mem))
        order = sorted(mem, key=lambda m: (round(m[1][1] / (h * 0.5)), m[1][0]))
        for (a, ra), (b, rb) in zip(order, order[1:]):
            if abs(ra[0] - rb[0]) < 0.5 * ra[2] and abs(ra[1] - rb[1]) < 0.5 * max(1, ra[3]):
                continue  # stacked on top of each other, not a row or column
            if VON[b] < VON[a] - int(0.1 * rate):
                add("reading_order", times[VON[b]], b, "enters %.2fs before %s, which comes before it in reading order" % ((VON[a] - VON[b]) * dt, name(a)), other=a)

    # 6. declared order (data-beat per scene, or choreo.json)
    def onset(ks):
        v = []
        for k in ks:
            ts = [tw["s"] for tw in tw_by.get(k, []) if set(tw["keys"]) & ENTER_KEYS]
            if VON[k] is not None:
                ts.append(times[VON[k]])
            if ts:
                v.append(min(ts))
        return min(v) if v else None

    declared = []
    per_scene = {}
    for k in range(N):
        if info[k]["beat"] is not None:
            per_scene.setdefault(info[k]["sceneIdx"], {}).setdefault(info[k]["beat"], []).append(k)
    for sc, bm in per_scene.items():
        declared.append([("beat %g" % b, bm[b]) for b in sorted(bm)])
    if beats:
        declared.append([(b["label"], b["idx"]) for b in sorted(beats, key=lambda b: b["order"])])
    for seq in declared:
        prev = None
        for lab, ks in seq:
            o = onset(ks)
            if o is None:
                continue
            if prev and o < prev[1] - 0.05:
                add("declared_order", o, ks[0], "storyboard beat \"%s\" starts %.2fs before the earlier beat \"%s\"" % (lab, prev[1] - o, prev[0]), other=prev[2][0])
            if not prev or o >= prev[1]:
                prev = (lab, o, ks)

    return finds, bool(declared)


def gate(proj, rate):
    proj = os.path.abspath(proj)
    meta = comp_meta(os.path.join(proj, "index.html"))
    if not rate:
        rate = meta["FPS"] if meta["DUR"] <= 20 else 30.0
    meta, times, setup, frames, ends, beats = capture(proj, rate)
    finds, declared = analyse(meta, times, setup, frames, ends, beats, rate)
    # merge repeated identical findings (same code, element, other) keeping the first time
    seen, merged = set(), []
    for f in sorted(finds, key=lambda f: f["t0"]):
        key = (f["code"], f["key"], f["other"])
        if key in seen:
            continue
        seen.add(key)
        merged.append(f)
    errors = [f for f in merged if f["severity"] == "error"]
    return {"project": proj, "name": os.path.basename(proj), "meta": meta, "rate": rate, "samples": len(times),
            "tweens": len(setup["tweens"]), "tracked": len(setup["info"]), "declared_order": declared,
            "errors": len(errors), "warnings": len(merged) - len(errors), "pass": not errors, "tool_error": None, "findings": merged}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("projects", nargs="+")
    ap.add_argument("--rate", type=float, default=0, help="samples per second (default: every frame for <=20s, 30 otherwise)")
    ap.add_argument("--json-out")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    reports, bad = [], False
    for pj in a.projects:
        try:
            rep = gate(pj, a.rate)
        except Exception as e:
            import traceback
            rep = {"project": pj, "name": os.path.basename(pj), "pass": False, "tool_error": repr(e) + " " + traceback.format_exc()[-600:], "errors": 0, "warnings": 0, "findings": []}
        reports.append(rep)
        bad = bad or not rep["pass"]
        print("%s %s: %d errors, %d warnings%s%s" % ("PASS" if rep["pass"] else "FAIL", rep["name"], rep["errors"], rep["warnings"],
              (" (%d samples at %g fps, %d tweens, %d elements%s)" % (rep["samples"], rep["rate"], rep["tweens"], rep["tracked"], ", storyboard order declared" if rep["declared_order"] else ", no declared storyboard order: heuristics only")) if rep.get("samples") else "",
              (" TOOL ERROR " + rep["tool_error"]) if rep.get("tool_error") else ""))
        if not a.quiet:
            for f in rep["findings"]:
                print("  %6.3fs %-8s %-20s %-6s %s | %s%s" % (f["t0"], f["severity"], f["code"], f.get("scene") or "", (f.get("what") or "")[:48], f["detail"],
                                                          (" | vs " + f["other"][:48]) if f.get("other") else ""))
    if a.json_out:
        json.dump(reports if len(reports) > 1 else reports[0], open(a.json_out, "w"), indent=1)
    sys.exit(2 if any(r.get("tool_error") for r in reports) else (1 if bad else 0))


# Batch render throttle: cap concurrent headless-Chrome QA at 3 while a batch render's render.py exists.
# Delete this block and the _m5_hold() call to revert.
def _m5_hold():
    import os as _o, importlib.util as _u
    f = "__HOME__/VideoWork/batch-render/render.py"
    if not _o.path.exists(f) or _o.environ.get("RENDER_FLEET") == "0":
        return None
    sp = _u.spec_from_file_location("fleet_render", f); m = _u.module_from_spec(sp); sp.loader.exec_module(m)
    return m.local_slot()


if __name__ == "__main__":
    _hold = _m5_hold()
    main()
