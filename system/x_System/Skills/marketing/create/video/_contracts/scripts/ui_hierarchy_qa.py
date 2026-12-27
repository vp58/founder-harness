#!/usr/bin/env python3
"""App screens must look like real software, not a cartoon (oversized titles and item labels make
product mockups look unnatural and cartoonish).

Why this exists: the first version of this check REQUIRED the main app text to be 1.4 times the rest, so builders set a
task name at 104 px in a 920 px panel, about three times the proportion of the real product. System: UI-SYSTEM.md. App
surfaces are built at real product sizes, then the whole surface is enlarged by one scale.
A subsequent version passed a Slack window
drawn 562 px wide, less than half a real one, because it compared text with the frame and never with the window. Every
size limit now comes from videos/yourco-studio-shared/ui-sizes.json, and the window itself is measured.

What it measures, on the rendered page, for every settled frame that shows an app surface (--min-hold seconds):
  real size  every app text run is 12 to 24 px before the camera scale
  app size   the largest app text is at most max_text px for its kind: a whole window (data-window) or a sheet
  window     real width = drawn width / camera scale, measured from the page, not declared. A whole window, or any app
             surface over max_area of the frame, must be at least min_real_width px wide
  ratio      largest app text / median app text is at most 1.65 (3 or more runs)
  weight     no app text is 700 or heavier; at most 40% of runs are 600 (4 or more runs). Another company's app that
             really uses bold (Slack) keeps it, inside its own declared window (other_app.py)
  headline   text outside the app surface is at most 4.2% of the frame width in 16:9, 7.4% in 9:16
  top_title  (design rule: omit floating titles above product UI
             so the screen fills the frame) after the opening title slide, product-UI
             scenes must be pure screen and UI with no floating title, "Before:" / "Now" caption, window label, or
             numbered step header above an app window or UI screen (editorial plan/admin slides with a grayscale
             person cutout and a small inset < 38% area stay allowed)
  words      at most 40 words on screen, headline included. In a whole window only the words marked read or focus count
App text is visible text inside a [data-ui] surface. Text covered by another layer does not count.

Scope: YourCompany feature videos (folder yourco-feat-*). The folders in LEGACY predate the system and are skipped unless
--force is passed. LEGACY is closed: never add a new video to it.
Opt-out for one element: data-qa-allow containing "ui_hierarchy", with the reason in STORYBOARD.md.
Exit 0 pass or skipped, 1 findings, 2 tool error.
Usage: ui_hierarchy_qa.py <project-dir> [--json-out F] [--force] [--rate 2] [--from S --to S]
"""
import argparse, json, os, re, statistics, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta  # noqa: E402

LEGACY = set("""add-workflow add-workflow-std chatgpt-plugin chatgpt-plugin-std chatgpt-plugin-v2
forms-api forms-api-std official-items page-comments page-comments-std
page-markdown page-markdown-api reports-form-field-filter revision-compare run-comments run-comments-std
schedule-disable slack-app-updates slack-app-updates-std team-overdue unified-search workflow-revision-compare
workflow-secrets workflow-secrets-std""".split())

SIZES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../../../../videos/yourco-studio-shared/ui-sizes.json")))

# every app surface on screen: share of the frame it covers, and its width in the app's own pixels (drawn width / text scale)
SURF = r"""() => {
  const W = innerWidth, H = innerHeight, out = [];
  for (const u of document.querySelectorAll('[data-ui]')) {
    if (u.parentElement.closest('[data-ui]')) continue;
    let op = 1, a = u; while (a && a.nodeType === 1) { const c = getComputedStyle(a); if (c.display === 'none' || c.visibility === 'hidden') op = 0; op *= +c.opacity; a = a.parentElement; }
    const r = u.getBoundingClientRect(), w = Math.min(W, r.right) - Math.max(0, r.left), h = Math.min(H, r.bottom) - Math.max(0, r.top);
    if (op < 0.5 || w < 2 || h < 2) continue;
    const ks = []; let wide = r.width;
    for (const e of u.querySelectorAll('*')) {
      if (e.closest('svg') || !e.offsetWidth) continue;
      const b = e.getBoundingClientRect().width; wide = Math.max(wide, b);
      if ([...e.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim())) ks.push(b / e.offsetWidth);
    }
    if (!ks.length) continue;
    ks.sort((x, y) => x - y); const k = ks[ks.length >> 1];
    out.push({ win: u.hasAttribute('data-window'), area: w * h / (W * H), real: Math.round(wide / k), k: Math.round(k * 100) / 100,
               left: Math.round(Math.max(0, r.left)), top: Math.round(Math.max(0, r.top)), right: Math.round(Math.min(W, r.right)), bottom: Math.round(Math.min(H, r.bottom)),
               ok: !!u.closest('[data-qa-allow*="ui_hierarchy"]') });
  }
  const visImg = sel => [...document.querySelectorAll(sel)].some(im => {
    const r = im.getBoundingClientRect(); if (r.width < 20 || r.height < 20 || r.right <= 0 || r.bottom <= 0 || r.left >= W || r.top >= H) return false;
    let op = 1, a = im; while (a && a.nodeType === 1) { const c = getComputedStyle(a); if (c.display === 'none' || c.visibility === 'hidden') return false; op *= +c.opacity; a = a.parentElement; }
    return op >= 0.5;
  });
  return { surfs: out, has_logo: visImg('img[src*="yourco-logo-2026"]'), has_person: visImg('img[style*="grayscale"]') };
}"""

SCAN = r"""(others) => {
  const W = innerWidth, H = innerHeight, out = [], tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = tw.nextNode())) {
    const s = (n.nodeValue || '').replace(/[\u200b\s]+/g, ' ').trim(), e = n.parentElement;
    if (!s || !e || ['SCRIPT', 'STYLE', 'TITLE'].includes(e.tagName)) continue;
    const cs = getComputedStyle(e);
    if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    let op = 1, a = e; while (a && a.nodeType === 1) { op *= +getComputedStyle(a).opacity; a = a.parentElement; }
    if (op < 0.5) continue;
    const g = document.createRange(); g.selectNodeContents(n); const r = g.getBoundingClientRect();
    if (r.width < 2 || r.right <= 0 || r.bottom <= 0 || r.left >= W || r.top >= H) continue;
    const x = Math.min(W - 1, Math.max(1, r.left + r.width / 2)), y = Math.min(H - 1, Math.max(1, r.top + r.height / 2));
    const wn = e.closest('[data-window]'), wr = wn && wn.getBoundingClientRect();
    if (wr && (x < wr.left || x > wr.right || y < wr.top || y > wr.bottom)) continue;  // outside the camera's view, nobody sees it
    const top = document.elementsFromPoint(x, y).find(q => !q.closest('svg') && !q.contains(e) && !e.contains(q) &&
      getComputedStyle(q).backgroundColor !== 'rgba(0, 0, 0, 0)' && +getComputedStyle(q).opacity > 0.9 &&
      (q.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_PRECEDING) && document.elementsFromPoint(x, y).indexOf(q) < document.elementsFromPoint(x, y).indexOf(e));
    if (top) continue;
    const k = e.offsetWidth > 0 ? e.getBoundingClientRect().width / e.offsetWidth : 1;
    out.push({ s, fs: Math.round(parseFloat(cs.fontSize) * k), px: parseFloat(cs.fontSize), w: +cs.fontWeight, ui: !!e.closest('[data-ui]'), win: !!e.closest('[data-window]'), read: !!e.closest('[data-ui-role="read"],[data-ui-role="focus"]'),
               left: Math.round(r.left), top: Math.round(r.top), right: Math.round(r.right), bottom: Math.round(r.bottom),
               title_slide: !!e.closest('[data-title-slide]'),
               other: others.includes((e.closest('[data-surface]') || { getAttribute: () => '' }).getAttribute('data-surface')),
               ok: !!e.closest('[data-qa-allow*="ui_hierarchy"]') });
  }
  return out;
}"""


STEP_OR_STATE_TITLE = re.compile(r"^(?:\d+\.\s|before[:\s]|now\s)", re.I)


def judge_top_titles(runs, surfs, portrait, width=None, height=None, scene_start_t=10.0, has_logo=False, has_person=False):
    """Fail floating titles, step headers, or window labels above product-UI scenes. Pure."""
    active_surfs = [s for s in (surfs or []) if not s.get("ok")]
    if not active_surfs or scene_start_t < 1.5 or has_logo:
        return []
    outside = [r for r in runs if not r.get("ui") and not r.get("ok") and not r.get("title_slide")]
    if not outside:
        return []
    for r in outside:
        txt = (r.get("s") or "").strip()
        fs = r.get("fs") or 0
        if fs >= 26 and STEP_OR_STATE_TITLE.match(txt):
            return [("top_title", "floating title %r on a product UI scene: product UI scenes must be pure screen and UI with no step or Before/Now title (UI-SYSTEM.md v4)" % txt[:40])]
    for r in outside:
        txt = (r.get("s") or "").strip()
        fs = r.get("fs") or 0
        if fs < 26:
            continue
        for s in active_surfs:
            # Editorial plan/availability slide (e.g., person cutout + small inset < 38% of frame) is allowed
            if has_person and s.get("area", 0) < 0.38:
                continue
            if "top" in r and "top" in s:
                horiz = min(r["right"], s["right"]) > max(r["left"], s["left"])
                if horiz and r["bottom"] <= s["top"] + 28:
                    return [("top_title", "floating title %r sits above app UI (%d px gap): remove top titles so product UI fills the frame cleanly (UI-SYSTEM.md v4)" % (txt[:40], max(0, s["top"] - r["bottom"])))]
            if s.get("win") and s.get("area", 0) >= 0.42 and fs >= 36:
                return [("top_title", "floating headline %r alongside a whole app window (%.0f%% of frame): product UI scenes must be pure screen and UI (UI-SYSTEM.md v4)" % (txt[:40], 100 * s["area"]))]
    return []


def judge_surfaces(surfs, portrait):
    """A whole app window squeezed until its text is huge. Pure."""
    z, out = SIZES["window"]["9:16" if portrait else "16:9"], []
    for s in surfs:
        big = s["area"] > SIZES["sheet"]["max_area"]
        if not s["ok"] and (s["win"] or big) and s["real"] < z["min_real_width"]:
            out.append(("window", "app screen covers %.0f%% of the frame but is only %d px wide in its own pixels, a real window is at least %d: draw it at real width and move the camera" % (100 * s["area"], s["real"], z["min_real_width"])))
    return out[:1]


def judge(runs, portrait, width=None):
    """Findings for one settled frame. Pure, so the tests need no browser."""
    ui = [r for r in runs if r["ui"] and not r["ok"]]
    if not ui:
        return []
    width = width or (1080 if portrait else 1920)
    shape, unit, head_max = ("9:16", width / 1080, 0.074) if portrait else ("16:9", width / 1920, 0.042)
    kind_max = lambda r: SIZES["window" if r.get("win") else "sheet"][shape]["max_text"] * unit
    out, sizes = [], sorted(r["fs"] for r in ui)
    words = sum(len(r["s"].split()) for r in runs if not r["ok"] and (not r.get("win") or r.get("read")))
    if words > 40:
        out.append(("words", "%d words on screen, limit 40: delete what the action does not need" % words))
    for r in ui:
        if not 11.9 <= r.get("px", 15) <= 24.1:
            out.append(("real", "%r is set at %.0f px before the camera scale, real products use 12 to 24" % (r["s"][:30], r["px"])))
            break
    over = max(ui, key=lambda r: r["fs"] - kind_max(r))
    if over["fs"] > kind_max(over) + 1:
        out.append(("size", "app text %r is %d px on the frame, limit %d for %s" % (over["s"][:30], over["fs"], kind_max(over), "a whole window" if over.get("win") else "a sheet")))
    if len(ui) >= 3 and sizes[-1] / statistics.median(sizes) > 1.65:
        out.append(("ratio", "largest app text is %.2fx the median, real products stay under 1.65x" % (sizes[-1] / statistics.median(sizes))))
    ours = [r for r in ui if not r.get("other")]
    if any(r["w"] >= 700 for r in ours):
        out.append(("weight", "app text at weight 700 or more: use 400, 500 or 600"))
    elif len(ours) >= 4 and sum(r["w"] >= 600 for r in ours) / len(ours) > 0.4:
        out.append(("weight", "over 40% of app text is semibold"))
    heads = [r["fs"] for r in runs if not r["ui"] and not r["ok"]]
    if heads and max(heads) > head_max * width + 1:
        out.append(("headline", "headline %d px is %.1f%% of the frame width, limit %.1f%%" % (max(heads), 100 * max(heads) / width, 100 * head_max)))
    return out


def skipped(project):
    name = re.sub(r"-vertical$", "", os.path.basename(os.path.normpath(project)))
    if not name.startswith("yourco-feat-"):
        return "not a YourCompany feature video"
    return "made before the UI system" if name[len("yourco-feat-"):] in LEGACY else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project"); ap.add_argument("--json-out"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--rate", type=float, default=2.0); ap.add_argument("--min-hold", type=float, default=1.0)
    ap.add_argument("--from", dest="t0", type=float, default=0.0); ap.add_argument("--to", dest="t1", type=float)
    a = ap.parse_args()
    why = skipped(a.project)
    if why and not a.force:
        print("ui_hierarchy: SKIP (%s)" % why); return 0
    index = os.path.join(a.project, "index.html")
    if not os.path.exists(index):
        print("tool error: no index.html in", a.project, file=sys.stderr); return 2
    try:
        from playwright.sync_api import sync_playwright
    except Exception as ex:
        print("tool error: playwright unavailable:", ex, file=sys.stderr); return 2
    from other_app import looks
    others = sorted(looks(a.project))
    meta, step, samples = comp_meta(index), 1.0 / a.rate, []
    srv = serve(a.project)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": meta["W"], "height": meta["H"]})
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda r: r.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=90000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=90000)
            t, end = a.t0, min(meta["DUR"], a.t1 or meta["DUR"])
            while t < end:
                pg.evaluate("t => { window.__timelines.main.seek(t, false); }", t)
                samples.append((round(t, 2), pg.evaluate(SCAN, others), pg.evaluate(SURF))); t += step
            b.close()
    except Exception as ex:
        print("tool error:", str(ex)[:300], file=sys.stderr); return 2
    finally:
        srv.shutdown()
    portrait, found, i, frames = meta["H"] > meta["W"], [], 0, 0
    key = lambda rs: sorted((r["s"], r["fs"] // 4) for r in rs if r["ui"])
    while i < len(samples):
        j = i
        while j + 1 < len(samples) and key(samples[j + 1][1]) == key(samples[i][1]):
            j += 1
        if key(samples[i][1]) and samples[j][0] - samples[i][0] >= a.min_hold - 1e-6:
            frames += 1
            surf_info = samples[j][2]
            surfs = surf_info["surfs"] if isinstance(surf_info, dict) else surf_info
            has_logo = surf_info.get("has_logo", False) if isinstance(surf_info, dict) else False
            has_person = surf_info.get("has_person", False) if isinstance(surf_info, dict) else False
            for kind, msg in (judge(samples[j][1], portrait, meta["W"])
                              + judge_surfaces(surfs, portrait)
                              + judge_top_titles(samples[j][1], surfs, portrait, meta["W"], meta["H"],
                                                 scene_start_t=samples[i][0], has_logo=has_logo, has_person=has_person)):
                found.append({"kind": kind, "from": samples[i][0], "to": samples[j][0], "msg": msg})
        i = j + 1
    res = {"project": a.project, "settled_frames": frames, "findings": found}
    if a.json_out:
        json.dump(res, open(a.json_out, "w"), indent=1)
    for f in found:
        print("HIGH %-8s %5.1f to %5.1f s  %s" % (f["kind"], f["from"], f["to"], f["msg"]))
    print("ui_hierarchy: %s (%d settled app frames, %d findings)" % ("FAIL" if found else "PASS", frames, len(found)))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
