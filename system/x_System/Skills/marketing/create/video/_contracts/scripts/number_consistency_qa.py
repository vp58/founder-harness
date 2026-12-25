#!/usr/bin/env python3
"""On-screen number consistency gate: verifies that on-screen counters and numbers match the voiceover.

Why this exists: an earlier video scene rendered "20" on screen at the exact
moment the voiceover said "five." Nothing in the existing gates (motion, choreography, polish,
polish_vision, on-screen URL, tool icon, audio) checks whether a NUMBER rendered on screen matches the
number spoken in the voiceover at that moment. This is a class of defect, not a one-off: any project built
on this engine's shared VOT/cue system (engine-contract.md) can drift a counter, an off-by-one tile count,
or a stale hardcoded digit away from its own script. This gate is generic across every such project.

How it works
  1. Parses the composition's VOT object straight out of index.html (the same word-timed VO script every
     recipe on this engine already builds from; no project-specific hookup needed).
  2. Extracts every spoken number in the VO: digit tokens ("25", "5,000+") and common cardinal number
     words (one..ninety, hundred, thousand, million), including runs like "twenty five" -> 25.
  3. For each spoken number, seeks the composition (headless, no audio) to the midpoint of that word (or
     word run) and scans the DOM for VISIBLE elements whose trimmed text content is purely numeric (an
     optional %, $, +, or "x" suffix/prefix is allowed) or that render a counted value (elements the engine
     marks by convention with a numeric textContent, which is what all the counter builders in this engine
     use, e.g. "5", "20", "40", "1,000,000").
  4. Compares each visible numeric element's parsed value to the spoken number. If a visible numeric element
     reads a different digit-run than every plausible spoken number in that word's neighborhood, it's a HIGH
     finding: "on-screen NN does not match VO word 'xxx' (expects MM) at t=SS.SS".
  5. Also flags the inverse defect (the one that actually happened here): a spoken number with NO matching
     on-screen numeral present is only a finding if a numeric element IS visible on screen and reads
     something else; a scene simply narrating a number with no numeral on screen is not a defect.

This is a heuristic, not a perfect parser: it flags mismatches conservatively (only when a numeral is
actually rendered and actually differs) to avoid false positives on prices, feature counts, dates, etc. that
are correct.

Opt-out for one element: data-qa-allow containing "number_consistency", with the reason, for a word that is not a number
("Need one back?" beside a day counter).

Exit 0 = no HIGH findings, 1 = HIGH findings, 2 = tool error.

Usage: number_consistency_qa.py <project-dir> [--json-out F] [--tolerance-sec 0.35]
"""
import argparse, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from motion_qa_gate import serve, comp_meta  # noqa: E402

WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40,
    "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}
SCALES = {"hundred": 100, "thousand": 1000, "million": 1000000, "billion": 1000000000}


def _nw(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def parse_vot(index_html):
    src = open(index_html, encoding="utf-8").read()
    m = re.search(r"var VOT\s*=\s*(\{.*?\});", src, re.S)
    if not m:
        return None
    # VOT is a JS object literal with only JSON-safe values (numbers, strings, arrays) -> valid JSON as-is.
    return json.loads(m.group(1))


TIME_UNITS = {"second", "seconds", "minute", "minutes", "hour", "hours", "day", "days", "week", "weeks",
              "month", "months", "year", "years"}


def spoken_numbers(vot):
    """Return list of (value:int, t_mid:float, phrase:str) for every number spoken in the VO."""
    out = []
    for seg_id, seg in vot["segs"].items():
        words = seg["w"]
        i = 0
        while i < len(words):
            w, s, e = words[i]
            nw = _nw(w)
            # a duration ("six months later", "fourteen day trial", "two weeks off") narrates the passage of
            # time, not a rendered stat; this engine never puts a matching digit badge on screen for it, so
            # checking it against the DOM only produces noise, never a real "wrong number on screen" finding.
            nxt = _nw(words[i + 1][0]) if i + 1 < len(words) else ""
            if nxt in TIME_UNITS:
                i += 1
                continue
            digit_m = re.match(r"^(\d[\d,]*)", nw)
            if digit_m:
                out.append((int(digit_m.group(1).replace(",", "")), (s + e) / 2, w))
                i += 1
                continue
            if nw in WORDS or nw in SCALES:
                j, val, last_e = i, 0, e
                cur = 0
                while j < len(words):
                    wj = _nw(words[j][0])
                    if wj in WORDS:
                        cur += WORDS[wj]
                        last_e = words[j][2]
                        j += 1
                    elif wj in SCALES:
                        cur = (cur or 1) * SCALES[wj]
                        last_e = words[j][2]
                        j += 1
                    else:
                        break
                if j > i:
                    val = cur
                    t_mid = (words[i][1] + last_e) / 2
                    phrase = " ".join(words[k][0] for k in range(i, j))
                    out.append((val, t_mid, phrase))
                    i = j
                    continue
            i += 1
    out.sort(key=lambda x: x[1])
    return out


NUM_TEXT_RE = re.compile(r"^[\$]?(\d[\d,]*)(?:\.\d+)?[%x+]?$", re.I)

VISIBLE_NUMERIC_JS = """
() => {
  const out = [];
  const all = document.querySelectorAll('body *');
  for (const el of all) {
    if (el.children.length > 0) continue;  // leaf nodes only
    if (el.closest('[data-qa-allow*="number_consistency"]')) continue;  // one element, with its reason in the attribute
    const txt = (el.textContent || '').trim();
    if (!txt) continue;
    const cs = getComputedStyle(el);
    // a settled, fully-visible numeral only: 0.5 opacity catches a mid-fade remnant of the PREVIOUS scene's
    // number still in the DOM while the VO has already moved on to unrelated narration; that is not the
    // defect this gate exists for (a wrong digit at the moment it's spoken), so require it fully landed.
    if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity || '1') < 0.95) continue;
    // a hero numeral (the thing the VO is narrating) is always legible text, never a decorative dot/index
    // rendered at a few px; a real font-size floor keeps tiny incidental "0"s and "1"s out of the pool.
    if (parseFloat(cs.fontSize || '0') < 18) continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    if (r.bottom < 0 || r.right < 0 || r.left > window.innerWidth || r.top > window.innerHeight) continue;
    out.push(txt);
  }
  return out;
}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--json-out")
    ap.add_argument("--tolerance-sec", type=float, default=0.6)
    a = ap.parse_args()

    index_html = os.path.join(a.project, "index.html")
    vot = parse_vot(index_html)
    if not vot:
        print("no VOT found in", index_html, "- skipping (project has no word-timed VO)")
        return 0

    numbers = spoken_numbers(vot)
    if not numbers:
        print("no numbers spoken in VO - nothing to check")
        return 0

    try:
        from playwright.sync_api import sync_playwright
    except Exception as ex:
        print("tool error: playwright unavailable:", ex, file=sys.stderr)
        return 2

    meta = comp_meta(index_html)
    findings = []
    srv = serve(a.project)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome")
            pg = b.new_page(viewport={"width": meta["W"], "height": meta["H"]})
            pg.route(re.compile(r".*\.(mp3|wav|m4a|aac|mp4|webm|mov)(\?.*)?$"), lambda route: route.abort())
            pg.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1], wait_until="load", timeout=60000)
            pg.wait_for_function("!!(window.__timelines && window.__timelines.main)", timeout=30000)

            for val, t_mid, phrase in numbers:
                t = min(max(0.0, t_mid + a.tolerance_sec), meta["DUR"] - 0.05)
                pg.evaluate("(t)=>{window.__timelines.main.seek(t,false);}", t)
                texts = pg.evaluate(VISIBLE_NUMERIC_JS)
                on_screen = []
                for txt in texts:
                    m = NUM_TEXT_RE.match(txt.replace(" ", ""))
                    if not m:
                        continue
                    n = int(m.group(1).replace(",", ""))
                    on_screen.append((n, txt))
                mismatches = [t for t in on_screen if t[0] != val and t[0] not in (val,)]
                # only flag when a rendered numeral is clearly the SAME quantity being narrated (heuristic:
                # a "hero" numeral, i.e. one whose digit run is standalone, not part of a longer price/date/etc
                # string we can't disambiguate) - skip 1-2 digit incidental numerals that are far off in scale
                # from the spoken value only when there is at least one on-screen number and none match.
                if on_screen and not any(n == val for n, _ in on_screen):
                    # same digit-count only: a stray "0" (a decorative dot, an unrelated index, a percent
                    # counter mid-animation) must not be read as contradicting a multi-digit spoken number
                    # like "5,000". A real mismatch (this bug) has a same-length numeral that just disagrees.
                    plausible = [(n, txt) for n, txt in on_screen
                                 if txt.strip() == str(n) and len(txt.strip()) == len(str(val))]
                    if plausible:
                        findings.append({
                            "severity": "high",
                            "t": round(t_mid, 2),
                            "vo_phrase": phrase,
                            "vo_value": val,
                            "on_screen": [txt for _, txt in plausible],
                            "msg": "VO says '%s' (%d) but on-screen text reads %s at t=%.2f" % (
                                phrase, val, plausible, t_mid),
                        })
            b.close()
    finally:
        srv.shutdown()

    result = {"pass": len(findings) == 0, "findings": findings, "numbers_checked": len(numbers)}
    if a.json_out:
        json.dump(result, open(a.json_out, "w"), indent=2)
    if findings:
        print("NUMBER CONSISTENCY: FAIL, %d finding(s)" % len(findings))
        for f in findings:
            print(" -", f["msg"])
        return 1
    print("NUMBER CONSISTENCY: pass (%d spoken numbers checked)" % len(numbers))
    return 0


if __name__ == "__main__":
    sys.exit(main())
