#!/usr/bin/env python3
"""limb_motion_qa.py: fail any HyperFrames build that animates a figure's arm, hand or other limb.

Reviewer feedback on an explainer video: limb animations looked wonky and should not be used.
Rule: figures hold clean static poses. A gesture moves the WHOLE figure (lean, hop, dip) and may turn or nod the
head. No limb ever rotates, scales or translates relative to its body.

Checks the composition source (index.html plus any inlined kit), so it runs before render:
  1. A GSAP call (to, from, fromTo, set) whose target is a limb variable (arm, hand, forearm, leg, elbow, wrist,
     limb) or a selector naming a limb part (data-part="arm", .arm, #arm and so on).
  2. A CSS @keyframes block or inline animation applied to a limb class or part.
  3. A tween on a limb's opacity alone is allowed (a pen appearing in a static hand), but only on a prop child, so
     tweens on the limb group itself fail whatever the property.
Exit 0 = clean, 1 = a limb is animated, 2 = no composition found.

usage: limb_motion_qa.py <project_dir> [--json-out path]
"""
import json, os, re, sys

LIMB = r"(?:arm|arms|hand|hands|forearm|upperArm|leg|legs|elbow|wrist|limb|limbs)"
VAR_TWEEN = re.compile(r"\b(?:tl|gsap|timeline|\w+Tl)\s*\.\s*(?:to|from|fromTo|set)\s*\(\s*(" + LIMB + r")\s*[,)]")
SEL_TWEEN = re.compile(r"\.\s*(?:to|from|fromTo|set)\s*\(\s*['\"][^'\"]*(?:data-part\s*=\s*\\?['\"]?" + LIMB + r"\b|[.#]" + LIMB + r"\b)[^'\"]*['\"]")
QS_TWEEN = re.compile(r"\.\s*(?:to|from|fromTo|set)\s*\(\s*[^,]{0,80}querySelector(?:All)?\(\s*['\"][^'\"]*data-part\s*=\s*\\?['\"]?" + LIMB + r"\b")
CSS_ANIM = re.compile(r"(?:\[data-part\s*=\s*['\"]?" + LIMB + r"['\"]?\]|[.#]" + LIMB + r"\b)[^{]*\{[^}]*animation\s*:", re.I)


def scan(text):
    hits = []
    for rx, kind in ((VAR_TWEEN, "tween on limb variable"), (SEL_TWEEN, "tween on limb selector"),
                     (QS_TWEEN, "tween on limb querySelector"), (CSS_ANIM, "css animation on limb")):
        for m in rx.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            hits.append({"kind": kind, "line": line, "snippet": text[m.start():m.start() + 140].replace("\n", " ")})
    return hits


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(2)
    proj = sys.argv[1]
    out = sys.argv[sys.argv.index("--json-out") + 1] if "--json-out" in sys.argv else None
    files = [os.path.join(proj, "index.html")]
    src = os.path.join(proj, "src")
    if os.path.isdir(src):
        files += [os.path.join(src, f) for f in os.listdir(src) if f.endswith((".html", ".js"))]
    files = [f for f in files if os.path.isfile(f)]
    if not files:
        print("limb_motion_qa: no composition in", proj); sys.exit(2)
    hits = []
    for f in files:
        for h in scan(open(f, errors="replace").read()):
            h["file"] = os.path.relpath(f, proj); hits.append(h)
    res = {"gate": "limb_motion", "project": proj, "pass": not hits, "violations": hits}
    if out:
        json.dump(res, open(out, "w"), indent=1)
    if hits:
        print("LIMB MOTION FAIL: %d animated limb(s). Figures must hold static poses; move the whole figure instead." % len(hits))
        for h in hits[:20]:
            print("  %s:%d %s: %s" % (h["file"], h["line"], h["kind"], h["snippet"]))
        sys.exit(1)
    print("limb_motion_qa: PASS (%d file(s), no limb tweens)" % len(files))


if __name__ == "__main__":
    main()
