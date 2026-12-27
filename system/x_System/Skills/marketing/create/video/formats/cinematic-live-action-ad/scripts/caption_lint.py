#!/usr/bin/env python3
"""Caption standard check for film ads using established subtitle best practices.
Import lint() from an edit script, or run: caption_lint.py captions.json
captions.json: [[start, end, ["line 1", "line 2"]], ...]. Exit 1 on any failure.
Limits come from the BBC and Netflix subtitle guides and Meta's published Reels ad zone; see SKILL.md, hard rule 1.
Meta Ads Guide, Instagram Reels video ad: "Consider leaving at least 14% of the top, 35% of the bottom, and 6% on each side of your asset
free from text, logos, or other important creative elements." (Meta Ads Guide, Instagram Reels video ads)
On 1080 x 1920 that is y 269 to 1248 and x 65 to 1015. ZONE below is that zone with a 2 percent buffer, and it is checked against the
DRAWN pixels of every text layer (outline included), not the nominal text box. Checking only the nominal box can miss visible overflow,
so verify that outlines and description lines remain inside the buffered safe zone.
Reading speed: 20 characters a second is Netflix's adult limit; 17 is its limit for children's programmes (English Timed Text Style Guide,
Netflix Partner Help Center). Applying the children's limit to adult material can produce clipped fragments.
Meta publishes no zone for 4:5 feed (nothing is drawn over the video there); the 4:5 limit is a 5 percent title-safe margin."""
import json, sys
MAX_LINES, MAX_CHARS, MAX_CPS, MIN_DUR, MAX_DUR, MIN_GAP = 2, 32, 20.0, 1.2, 6.0, 0.08
# block bottom limit and top limit per aspect (px), and the widest line allowed
SAFE = {"9x16": dict(top=270, bottom=1248, width=900), "4x5": dict(top=80, bottom=1270, width=900)}
ZONE = {"9x16": dict(x0=65, y0=290, x1=1015, y1=1210), "4x5": dict(x0=54, y0=54, x1=1026, y1=1283)}
def lint(caps, widths=None, boxes=None, pixels=None):
    """caps: [(start, end, [lines])]. widths: optional {line: px}. boxes: optional {aspect: [(top, bottom) per caption]}. Returns a list of problems."""
    bad = []
    for k, (a, b, lines) in enumerate(caps):
        text = " ".join(lines); dur = b - a; tag = "caption %d (%s)" % (k + 1, text)
        if len(lines) > MAX_LINES: bad.append(tag + ": more than %d lines" % MAX_LINES)
        for ln in lines:
            if len(ln) > MAX_CHARS: bad.append(tag + ": line over %d characters" % MAX_CHARS)
            if widths and widths.get(ln, 0) > SAFE["9x16"]["width"]: bad.append(tag + ": line wider than %d px" % SAFE["9x16"]["width"])
        if dur < MIN_DUR: bad.append(tag + ": on screen %.2f s, under %.1f s" % (dur, MIN_DUR))
        if dur > MAX_DUR: bad.append(tag + ": on screen %.2f s, over %.1f s" % (dur, MAX_DUR))
        if len(text) / dur > MAX_CPS: bad.append(tag + ": %.1f characters a second, over %.0f" % (len(text) / dur, MAX_CPS))
        if k and a - caps[k - 1][1] < MIN_GAP: bad.append(tag + ": starts under 2 frames after the caption before it")
        if len(lines) == 2 and lines[0].split()[-1].lower() in ("a", "an", "the", "to", "of", "and", "or", "your", "with", "for"): bad.append(tag + ": line 1 ends on a joining word")
    for asp, bx in (boxes or {}).items():
        for k, (t, btm) in enumerate(bx):
            if t < SAFE[asp]["top"] or btm > SAFE[asp]["bottom"]: bad.append("caption %d in %s: outside the safe area (%d to %d)" % (k + 1, asp, t, btm))
    for asp, items in (pixels or {}).items():  # pixels: {aspect: [(label, (x0, y0, x1, y1) of the drawn pixels)]}
        Z = ZONE[asp]
        for label, (x0, y0, x1, y1) in items:
            if x0 < Z["x0"] or y0 < Z["y0"] or x1 > Z["x1"] or y1 > Z["y1"]: bad.append("%s in %s: drawn pixels x %d to %d, y %d to %d leave the zone x %d to %d, y %d to %d" % (label, asp, x0, x1, y0, y1, Z["x0"], Z["x1"], Z["y0"], Z["y1"]))
    return bad
if __name__ == "__main__":
    caps = [(a, b, l) for a, b, l in json.load(open(sys.argv[1]))]
    bad = lint(caps); print("\n".join(bad) or "captions pass"); sys.exit(1 if bad else 0)
