#!/usr/bin/env python3
"""Text clipping, safe-area, UI area visibility, chrome integrity, and occlusion gate.

History:
  - Check headline and card title boundaries.
    Keep headline text inside the left frame edge and
    card titles inside their card edges.
  - Check window corners, especially the top left.
    Verify that no text is cut off near window corners and all UI areas and screens stay
    fully visible.
    A product-UI video shipped with the browser address bar, top nav,
    sidebar items, and browser tab labels sliced
    in half at the top-left of the browser window when camera zoom panned past the window's top-left chrome.
    Existing QA missed it because appWin() put a blanket data-qa-allow="text_clip" on the window viewport
    clip element and [data-scroll] skipped vertical clipping checks.

What it checks (real rendered DOM geometry after all CSS transforms/scales/camera moves, every sampled frame):
  1. No blanket exemption on [data-window] / [data-ui] viewports: a window-level data-qa-allow="text_clip"
     never hides partially cut-off text, clipped UI areas, or cropped window chrome.
  2. Visible text nodes (Range.getClientRects(), transforms and camera zooms included):
       a. frame: visible glyphs extending outside the video frame [0, W] x [0, H] (any edge).
       b. safe: non-window text inside the --safe-pct frame margin (default 3% of short side).
       c. clip: visible glyphs sliced/cut off at ANY edge (top, left, right, bottom) of ANY clipping
          ancestor (overflow != visible or clip-path != none), including [data-window] viewports and
          [data-scroll] boxes, and including visible text behind a translucent [data-shade] layer.
       d. occluded: midline points covered by an unrelated opaque element (e.g., a cutout or pill
          covering a button/label inside a window). Text behind an open [data-shade] modal stays exempt
          from modal occlusion, never from edge slicing.
  3. UI screen and area visibility:
       a. screen_frame: every visible [data-ui] window/sheet must sit fully inside [0, W] x [0, H].
       b. area_clip: visible interactive UI panels/controls (.md, .panel, .code, .outbox, .ac, .bt,
          .go, .in, .tabs) inside an active view must not be sliced off at any clipping edge.
       c. chrome_clip: visible app window chrome (.ts, .bar, .nav, .col on web browsers; .rail, .top
          on other app windows) must not be partially cropped at the window edge, and a YourCompany
          web browser window ([data-surface="web"]) must keep its browser top/left chrome fully visible.
  4. A defect must persist for >= --min-hold seconds (default 0.25s) per element and kind, so brief
     entrances or transitions do not trigger false alarms while any held cut-off fails HIGH.

Opt out ONLY for a specific deliberate effect (e.g., a scrolling ticker) with data-qa-allow="text_clip"
on that specific non-window element. Never place text_clip allowlists on a whole [data-window] or [data-ui].

Exit 0 = pass, 1 = HIGH findings, 2 = tool error.
Usage: text_clip_qa.py <project-dir> [--json-out F] [--rate 8] [--safe-pct 0.03] [--min-hold 0.25] [--frames-dir D]
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta  # noqa: E402

SCAN_JS = r"""
([W, H, safe]) => {
  const out = [];
  const tol = 1.5;
  const areaTol = 2.0;
  const effOp = (e) => {
    let o = 1;
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden') return 0;
      o *= parseFloat(cs.opacity || '1');
    }
    return o;
  };
  const isWinViewport = (n) => {
    if (!n || n.nodeType !== 1) return false;
    if (n.hasAttribute('data-window') || n.hasAttribute('data-ui')) return true;
    const p = n.parentElement;
    return !!(p && p.hasAttribute('data-window'));
  };
  // Only allow explicit per-element opt-outs, never a blanket opt-out on a whole [data-window] or its viewport clip.
  const allowedText = (e) => {
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      const al = n.getAttribute('data-qa-allow') || '';
      if (al.indexOf('text_clip') !== -1 && !isWinViewport(n)) return true;
    }
    return false;
  };
  const allowedArea = (e) => {
    for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      const al = n.getAttribute('data-qa-allow') || '';
      if (al.indexOf('screen_clip') !== -1 || al.indexOf('area_clip') !== -1) return true;
    }
    return false;
  };
  const idOf = (e, prefix) => {
    const k = prefix ? ('__qid_' + prefix) : '__qid';
    if (!e[k]) e[k] = (prefix || 'q') + (window.__qn = (window.__qn || 0) + 1);
    return e[k];
  };
  const behindShade = (e) => {
    const win = e.closest('[data-ui]');
    if (!win) return false;
    return Array.from(win.querySelectorAll('[data-shade]')).some(
      d => effOp(d) > 0.5 && (d.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_PRECEDING)
    );
  };
  const clipAncestors = (e) => {
    const list = [];
    for (let a = e.parentElement; a && a.id !== 'root' && a !== document.body && a.nodeType === 1; a = a.parentElement) {
      const cs = getComputedStyle(a);
      const clipX = cs.overflowX !== 'visible' || cs.clipPath !== 'none';
      const clipY = cs.overflowY !== 'visible' || cs.clipPath !== 'none';
      if (!clipX && !clipY) continue;
      const ar = a.getBoundingClientRect();
      if (ar.width < 2 || ar.height < 2) continue;
      list.push({ el: a, ar, clipX, clipY });
    }
    return list;
  };
  const visibleRect = (L, T, R, B, ancs) => {
    let vL = Math.max(0, L), vT = Math.max(0, T), vR = Math.min(W, R), vB = Math.min(H, B);
    for (const c of ancs) {
      if (c.clipX) { vL = Math.max(vL, c.ar.left); vR = Math.min(vR, c.ar.right); }
      if (c.clipY) { vT = Math.max(vT, c.ar.top); vB = Math.min(vB, c.ar.bottom); }
    }
    return [vL, vT, vR, vB];
  };
  const clippedEdges = (L, T, R, B, ancs, margin) => {
    const edges = [];
    for (const c of ancs) {
      if (c.clipX) {
        if (L < c.ar.left - margin && R > c.ar.left + margin) edges.push('left');
        if (R > c.ar.right + margin && L < c.ar.right - margin) edges.push('right');
      }
      if (c.clipY) {
        if (T < c.ar.top - margin && B > c.ar.top + margin) edges.push('top');
        if (B > c.ar.bottom + margin && T < c.ar.bottom - margin) edges.push('bottom');
      }
      if (edges.length) break;
    }
    return edges;
  };

  const root = document.getElementById('root') || document.body;

  // 1. Every visible text node, checked after all active transforms/scales/camera moves
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let tn;
  while ((tn = walker.nextNode())) {
    const txt = tn.textContent.trim();
    if (txt.length < 2 || !/[A-Za-z0-9]/.test(txt)) continue;
    const e = tn.parentElement;
    if (!e || ['SCRIPT', 'STYLE', 'TITLE'].includes(e.tagName) || allowedText(e)) continue;
    if (effOp(e) < 0.5) continue;
    const rg = document.createRange();
    rg.selectNodeContents(tn);
    const rects = Array.from(rg.getClientRects()).filter(r => r.width > 1 && r.height > 1);
    if (!rects.length) continue;
    const L = Math.min(...rects.map(r => r.left)), T = Math.min(...rects.map(r => r.top));
    const R = Math.max(...rects.map(r => r.right)), B = Math.max(...rects.map(r => r.bottom));
    const ancs = clipAncestors(e);
    const [vL, vT, vR, vB] = visibleRect(L, T, R, B, ancs);
    const visW = vR - vL, visH = vB - vT;
    const inWin = !!e.closest('[data-window]');
    const inScroll = !!e.closest('[data-scroll]');
    const shaded = behindShade(e);

    // Non-window [data-scroll] list: rows scrolled up or down vertically are allowed; left/right cuts still fail.
    if (!inWin && inScroll) {
      const scr = e.closest('[data-scroll]');
      const sb = scr && scr.getBoundingClientRect();
      if (sb && L >= sb.left - tol && R <= sb.right + tol && (T < sb.top - tol || B > sb.bottom + tol)) continue;
    }

    // Completely clipped out of view inside a camera-framed window or scroll container:
    // invisible pixels are not sliced glyphs.
    if ((inWin || inScroll) && (visW <= 1 || visH <= 1)) continue;

    const issues = [];
    if (inWin) {
      // Inside a [data-window], any visible text straddling the frame or any clipping edge is cut off.
      if (L < -1 || T < -1 || R > W + 1 || B > H + 1) {
        issues.push(['frame', 'cut off at the video frame edge']);
      }
      const edges = clippedEdges(L, T, R, B, ancs, tol);
      if (edges.length) {
        issues.push(['clip', 'cut off at ' + edges.join('/') + ' edge of its window/container']);
      }
    } else {
      // Non-window text: skip only if completely scrolled vertically outside [data-scroll] (handled above)
      if (L < -1 || T < -1 || R > W + 1 || B > H + 1) issues.push(['frame', 'outside the frame']);
      else if (L < safe || T < safe || R > W - safe || B > H - safe) issues.push(['safe', 'inside the safe-area margin']);
      for (const c of ancs) {
        const ar = c.ar;
        const cutX = c.clipX && (L < ar.left - tol || R > ar.right + tol);
        const cutY = c.clipY && (T < ar.top - tol || B > ar.bottom + tol);
        if (cutX || cutY) {
          const es = [];
          if (c.clipX && L < ar.left - tol) es.push('left');
          if (c.clipX && R > ar.right + tol) es.push('right');
          if (c.clipY && T < ar.top - tol) es.push('top');
          if (c.clipY && B > ar.bottom + tol) es.push('bottom');
          issues.push(['clip', 'cut by its container ' + (es.join('/') || 'edge')]);
          break;
        }
      }
    }

    // Occlusion: check visible midline points (skip behind an open [data-shade] modal, which intentionally dims behind)
    if (!shaded && visW > 1 && visH > 1) {
      let occ = 0, tot = 0, by = '';
      for (const r of rects) {
        for (const f of [0.08, 0.3, 0.5, 0.7, 0.92]) {
          const x = r.left + r.width * f, y = r.top + r.height * 0.5;
          if (x < vL + 1 || x > vR - 1 || y < vT + 1 || y > vB - 1) continue;
          tot++;
          const top = document.elementFromPoint(x, y);
          if (!top || top === e || e.contains(top) || top.contains(e)) continue;
          if (allowedText(top)) continue;
          const scA = e.closest('.sc'), scB = top.closest('.sc');
          if (scA && scB && scA !== scB) continue;
          const ob = (top.closest('svg') || top).getBoundingClientRect();
          if (ob.width < 110 && ob.height < 110) continue; // pointer/cursor or small icon passing over
          let painter = null;
          for (let n = top; n && n.nodeType === 1 && !n.contains(e); n = n.parentElement) {
            const cs = getComputedStyle(n), bg = cs.backgroundColor;
            const opaqueBg = bg && bg !== 'transparent' && !/rgba\([^)]*,\s*0(\.0+)?\)$/.test(bg);
            if (opaqueBg || cs.backgroundImage !== 'none' || n.tagName === 'IMG' || n.tagName.toLowerCase() === 'svg') {
              painter = n;
              break;
            }
          }
          if (!painter) continue;
          if (effOp(top) < 0.6) continue;
          occ++;
          by = (top.textContent || top.getAttribute('alt') || top.className || top.tagName).toString().trim().slice(0, 40);
        }
      }
      if (tot && occ >= 2) issues.push(['occluded', 'covered by "' + by + '"']);
    }

    if (issues.length) {
      out.push({
        id: idOf(e),
        text: txt.slice(0, 60),
        box: [Math.round(L), Math.round(T), Math.round(R), Math.round(B)],
        issues
      });
    }
  }

  // 2. UI screens, interactive areas, and window chrome must be fully visible and uncropped
  root.querySelectorAll('[data-ui]').forEach((u) => {
    if (u.parentElement && u.parentElement.closest('[data-ui]')) return;
    if (effOp(u) < 0.5 || allowedArea(u)) return;
    const ur = u.getBoundingClientRect();
    if (ur.width < 20 || ur.height < 20) return;
    const uAncs = clipAncestors(u);
    const [uvL, uvT, uvR, uvB] = visibleRect(ur.left, ur.top, ur.right, ur.bottom, uAncs);
    if (uvR - uvL <= 2 || uvB - uvT <= 2) return;

    // 2a. Whole [data-ui] screen must sit fully inside the video frame [0, W] x [0, H]
    if (ur.left < -areaTol || ur.top < -areaTol || ur.right > W + areaTol || ur.bottom > H + areaTol) {
      const es = [];
      if (ur.left < -areaTol) es.push('left');
      if (ur.top < -areaTol) es.push('top');
      if (ur.right > W + areaTol) es.push('right');
      if (ur.bottom > H + areaTol) es.push('bottom');
      out.push({
        id: idOf(u, 'scr'),
        text: 'UI screen [' + (u.getAttribute('data-surface') || 'ui') + ']',
        box: [Math.round(ur.left), Math.round(ur.top), Math.round(ur.right), Math.round(ur.bottom)],
        issues: [['screen_frame', 'UI screen extends past the ' + es.join('/') + ' frame edge']]
      });
    }

    // 2b. Interactive UI areas inside active views must not be cut off at any clipping edge
    const areaSel = '.md, .panel, .code, .outbox, .ac, .bt, .go, .in, .tabs > span';
    u.querySelectorAll(areaSel).forEach((aEl) => {
      if (effOp(aEl) < 0.5 || allowedArea(aEl) || behindShade(aEl)) return;
      const ar = aEl.getBoundingClientRect();
      if (ar.width < 12 || ar.height < 12) return;
      const ancs = clipAncestors(aEl);
      const [vL, vT, vR, vB] = visibleRect(ar.left, ar.top, ar.right, ar.bottom, ancs);
      if (vR - vL <= 2 || vB - vT <= 2) return;
      const edges = clippedEdges(ar.left, ar.top, ar.right, ar.bottom, ancs, areaTol);
      if (edges.length) {
        const label = (aEl.textContent || aEl.className || aEl.tagName).trim().replace(/\s+/g, ' ').slice(0, 48);
        out.push({
          id: idOf(aEl, 'area'),
          text: label || aEl.className,
          box: [Math.round(ar.left), Math.round(ar.top), Math.round(ar.right), Math.round(ar.bottom)],
          issues: [['area_clip', 'UI area/control cut off at ' + edges.join('/') + ' edge of its window/container']]
        });
      }
    });

    // 2c. App window chrome integrity (.ts, .bar, .nav, .col on web browsers; .rail, .top on other windows)
    if (u.hasAttribute('data-window')) {
      const surface = u.getAttribute('data-surface') || '';
      const vpEl = Array.from(u.children).find(ch => {
        const cs = getComputedStyle(ch);
        return cs.overflow !== 'visible' || cs.overflowX !== 'visible' || cs.overflowY !== 'visible';
      }) || u;
      const vp = vpEl.getBoundingClientRect();
      if (surface === 'web') {
        const chromeEls = u.querySelectorAll('.ts, .bar, .nav, .col');
        chromeEls.forEach((cEl) => {
          if (effOp(cEl) < 0.5 || allowedArea(cEl)) return;
          const cr = cEl.getBoundingClientRect();
          if (cr.width < 12 || cr.height < 12) return;
          const isBar = cEl.classList.contains('ts') || cEl.classList.contains('bar') || cEl.classList.contains('nav');
          const es = [];
          if (cr.left < vp.left - areaTol) es.push('left');
          if (cr.right > vp.right + areaTol) es.push('right');
          if (cr.top < vp.top - areaTol) es.push('top');
          if (cr.bottom > vp.bottom + areaTol) es.push('bottom');
          if (isBar && (cr.right <= vp.left + areaTol || cr.bottom <= vp.top + areaTol)) {
            out.push({
              id: idOf(cEl, 'chr'),
              text: 'browser ' + cEl.className,
              box: [Math.round(cr.left), Math.round(cr.top), Math.round(cr.right), Math.round(cr.bottom)],
              issues: [['chrome_clip', 'browser chrome bar pushed off screen (top/left area missing)']]
            });
          } else if (es.length) {
            out.push({
              id: idOf(cEl, 'chr'),
              text: 'browser ' + cEl.className,
              box: [Math.round(cr.left), Math.round(cr.top), Math.round(cr.right), Math.round(cr.bottom)],
              issues: [['chrome_clip', 'browser chrome/sidebar cropped at ' + es.join('/') + ' window edge']]
            });
          }
        });
      } else {
        // Non-web app window (e.g. Slack): left app rail must stay intact horizontally, and top chrome must not be half-sliced
        const rail = u.querySelector('.rail');
        if (rail && effOp(rail) >= 0.5 && !allowedArea(rail)) {
          const rr = rail.getBoundingClientRect();
          if (rr.left < vp.left - areaTol) {
            out.push({
              id: idOf(rail, 'chr'),
              text: surface + ' left rail',
              box: [Math.round(rr.left), Math.round(rr.top), Math.round(rr.right), Math.round(rr.bottom)],
              issues: [['chrome_clip', 'app left rail cropped at left window edge']]
            });
          }
        }
        const topBar = u.querySelector('.top');
        if (topBar && effOp(topBar) >= 0.5 && !allowedArea(topBar)) {
          const tr = topBar.getBoundingClientRect();
          // Partially sliced vertically (visible sliver sticking in from top) or cropped left/right while visible
          const visTop = tr.bottom > vp.top + areaTol && tr.top < vp.bottom - areaTol;
          if (visTop && (tr.top < vp.top - areaTol || tr.left < vp.left - areaTol)) {
            out.push({
              id: idOf(topBar, 'chr'),
              text: surface + ' top bar',
              box: [Math.round(tr.left), Math.round(tr.top), Math.round(tr.right), Math.round(tr.bottom)],
              issues: [['chrome_clip', 'app top bar partially sliced at window edge']]
            });
          }
        }
      }
    }
  });

  return out;
}
"""


def judge_text_box(box, frame, clip_box=None, safe_px=0, in_window=False, tol=1.5):
    """Pure geometry check for one text box (used by unit tests and docs).

    box: (L, T, R, B) rendered client rect after all CSS transforms/scales.
    frame: (W, H) video frame dimensions.
    clip_box: optional (cL, cT, cR, cB) clipping ancestor rect (e.g. [data-window] viewport).
    Returns list of (kind, why) tuples.
    """
    L, T, R, B = box
    W, H = frame
    cL, cT, cR, cB = clip_box if clip_box is not None else (0, 0, W, H)
    vL, vT = max(0, L, cL), max(0, T, cT)
    vR, vB = min(W, R, cR), min(H, B, cB)
    vis = (vR - vL > 1) and (vB - vT > 1)
    if in_window and not vis:
        return []
    issues = []
    if L < -1 or T < -1 or R > W + 1 or B > H + 1:
        issues.append(("frame", "cut off at the video frame edge" if in_window else "outside the frame"))
    elif not in_window and (L < safe_px or T < safe_px or R > W - safe_px or B > H - safe_px):
        issues.append(("safe", "inside the safe-area margin"))
    if clip_box is not None:
        edges = []
        if in_window:
            if L < cL - tol and R > cL + tol:
                edges.append("left")
            if R > cR + tol and L < cR - tol:
                edges.append("right")
            if T < cT - tol and B > cT + tol:
                edges.append("top")
            if B > cB + tol and T < cB - tol:
                edges.append("bottom")
        else:
            if L < cL - tol:
                edges.append("left")
            if R > cR + tol:
                edges.append("right")
            if T < cT - tol:
                edges.append("top")
            if B > cB + tol:
                edges.append("bottom")
        if edges:
            issues.append(("clip", "cut off at %s edge of its window/container" % "/".join(edges)))
    return issues


def judge_chrome_box(box, viewport, surface="web", is_bar=True, tol=2.0):
    """Pure geometry check for an app window chrome/sidebar bar against its window viewport."""
    L, T, R, B = box
    vL, vT, vR, vB = viewport
    if surface == "web":
        if is_bar and (R <= vL + tol or B <= vT + tol):
            return [("chrome_clip", "browser chrome bar pushed off screen (top/left area missing)")]
        edges = []
        if L < vL - tol:
            edges.append("left")
        if R > vR + tol:
            edges.append("right")
        if T < vT - tol:
            edges.append("top")
        if B > vB + tol:
            edges.append("bottom")
        if edges:
            return [("chrome_clip", "browser chrome/sidebar cropped at %s window edge" % "/".join(edges))]
        return []
    # Non-web app window
    vis = B > vT + tol and T < vB - tol
    if vis and (T < vT - tol or L < vL - tol):
        return [("chrome_clip", "app chrome bar partially sliced at window edge")]
    return []


def aggregate_findings(agg, dt, min_hold):
    """Convert raw per-(id, kind) timestamp hits into sorted HIGH findings held >= min_hold."""
    findings = []
    for e in agg.values():
        ts = e["times"]
        best, run = 1, 1
        for x, y in zip(ts, ts[1:]):
            run = run + 1 if y - x <= dt * 1.5 else 1
            best = max(best, run)
        held = best * dt
        if held < min_hold:
            continue
        findings.append({
            "severity": "high",
            "kind": e["kind"],
            "text": e["text"],
            "t_range": [ts[0], ts[-1]],
            "held_s": round(held, 2),
            "box": e["box"],
            "frame": e.get("frame"),
            "msg": "%r %s for %.2fs (t=%.2f-%.2f, box %s)" % (e["text"], e["why"], held, ts[0], ts[-1], e["box"]),
        })
    findings.sort(key=lambda f: f["t_range"][0])
    return findings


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
    findings = aggregate_findings(agg, dt, a.min_hold)
    res = {"pass": not findings, "samples": n, "rate": a.rate, "safe_px": safe, "findings": findings}
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=1)
    print(("PASS" if res["pass"] else "FAIL") + " text_clip: %d samples at %g/s, %d finding(s)" % (n, a.rate, len(findings)))
    for f in findings:
        print("  HIGH", f["msg"])
    return 0 if res["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
