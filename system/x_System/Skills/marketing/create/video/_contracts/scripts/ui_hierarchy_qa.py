#!/usr/bin/env python3
"""App screens must look like real software, not a cartoon (oversized title and task fonts make app screens
look like a cartoon instead of a natural UI).

Why this exists: the first version of this check REQUIRED the main app text to be 1.4 times the rest, so builders set a
task name at 104 px in a 920 px panel, about three times the proportion of the real product. System: UI-SYSTEM.md. App
surfaces are built at real product sizes, then the whole surface is enlarged by one scale.

What it measures, on the rendered page, for every settled frame that shows an app surface (--min-hold seconds):
  real size  every app text run is 12 to 24 px before the camera scale
  app size   the largest app text is at most 3.4% of the frame width in 16:9, 5.2% in 9:16
  ratio      largest app text / median app text is at most 1.65 (3 or more runs)
  weight     no app text is 700 or heavier; at most 40% of runs are 600 (4 or more runs)
  headline   text outside the app surface is at most 4.2% of the frame width in 16:9, 7.4% in 9:16
  words      at most 40 words on screen, headline included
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

SCAN = r"""() => {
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
    const top = document.elementsFromPoint(x, y).find(q => !q.closest('svg') && !q.contains(e) && !e.contains(q) &&
      getComputedStyle(q).backgroundColor !== 'rgba(0, 0, 0, 0)' && +getComputedStyle(q).opacity > 0.9 &&
      (q.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_PRECEDING) && document.elementsFromPoint(x, y).indexOf(q) < document.elementsFromPoint(x, y).indexOf(e));
    if (top) continue;
    const k = e.offsetWidth > 0 ? e.getBoundingClientRect().width / e.offsetWidth : 1;
    out.push({ s, fs: Math.round(parseFloat(cs.fontSize) * k), px: parseFloat(cs.fontSize), w: +cs.fontWeight, ui: !!e.closest('[data-ui]'),
               ok: !!e.closest('[data-qa-allow*="ui_hierarchy"]') });
  }
  return out;
}"""


def judge(runs, portrait, width=None):
    """Findings for one settled frame. Pure, so the tests need no browser."""
    ui = [r for r in runs if r["ui"] and not r["ok"]]
    if not ui:
        return []
    width = width or (1080 if portrait else 1920)
    app_max, head_max = (0.052, 0.074) if portrait else (0.034, 0.042)
    out, sizes = [], sorted(r["fs"] for r in ui)
    words = sum(len(r["s"].split()) for r in runs if not r["ok"])
    if words > 40:
        out.append(("words", "%d words on screen, limit 40: delete what the action does not need" % words))
    for r in ui:
        if not 11.9 <= r.get("px", 15) <= 24.1:
            out.append(("real", "%r is set at %.0f px before the camera scale, real products use 12 to 24" % (r["s"][:30], r["px"])))
            break
    if sizes[-1] > app_max * width + 1:
        out.append(("size", "largest app text %d px is %.1f%% of the frame width, limit %.1f%%" % (sizes[-1], 100 * sizes[-1] / width, 100 * app_max)))
    if len(ui) >= 3 and sizes[-1] / statistics.median(sizes) > 1.65:
        out.append(("ratio", "largest app text is %.2fx the median, real products stay under 1.65x" % (sizes[-1] / statistics.median(sizes))))
    if any(r["w"] >= 700 for r in ui):
        out.append(("weight", "app text at weight 700 or more: use 400, 500 or 600"))
    elif len(ui) >= 4 and sum(r["w"] >= 600 for r in ui) / len(ui) > 0.4:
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
                samples.append((round(t, 2), pg.evaluate(SCAN))); t += step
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
            for kind, msg in judge(samples[j][1], portrait, meta["W"]):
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
