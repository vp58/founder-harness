#!/usr/bin/env python3
"""VO opener gate (Owner rule: scripts should not start with "so"; we want to sound natural but
not repetitive).

Reads <project>/src/vo.json for every project given (treat the arguments as ONE set: a batch, a series, a voice test)
and fails when:
  1. any script opens with "So" (the first word of its first segment);
  2. more than one script in the set opens with the same first word (case and punctuation ignored);
  3. inside one script, "So" opens more than one sentence, or any other filler word (now, and, but, well, okay, look,
     basically, right, anyway, plus) opens more than max(2, sentences // 12) sentences.
The natural one-take style stays: a single "Now," or "And" mid-script is fine; repetition is not.

On-screen text (check both the spoken script and the on-screen
kinetic headline for the same beat. An opener such as "So" can go undetected if the gate only
read vo.json). Also scans <project>/index.html and <project>/src/template.html (whichever exist) for:
  4. any head(/kin(/caption( call whose first on-screen line opens with "So" (word-boundary, case-insensitive);
  5. any mention of disallowed third-party brand names in product scripts (the brand-mention
     rule for product videos).
Wired into final_delivery_gate.py as part of the standard suite.

usage: vo_opener_qa.py <project-dir> [<project-dir> ...]      exit 0 pass, 1 fail, 2 tool error
"""
import json, os, re, sys
from collections import Counter

FILLERS = {"so", "now", "and", "but", "well", "okay", "ok", "look", "basically", "right", "anyway", "plus"}
MIDDLEWARE_BRANDS = ["zapier", "make.com", "integromat", "workato", "n8n", "tray.io", "pipedream"]

# a head(/kin(/caption( call whose array-of-strings argument starts near the open paren, e.g.
# head(sc, ["So she started", "her own firm."], ...) or kin(parent, ["So,", "..."], ...)
ONSCREEN_CALL = re.compile(r'\b(?:head|kin|caption)\s*\([^,]*,\s*(?:V\s*\?\s*)?\[\s*"([^"]*)"')


def onscreen_findings(project):
    findings = []
    # The middleware-brand scan below checks for disallowed brand mentions in product
    # scripts. The comparison-post recipe is a different genre: naming the compared
    # tools on screen and in the VO is the post's whole subject, so skip the brand scan




    skip_middleware = False
    look_path = os.path.join(project, "look.json")
    if os.path.exists(look_path):
        try:
            if json.load(open(look_path)).get("recipe") == "hf-comparison":
                skip_middleware = True
        except Exception:
            pass
    for rel in ("index.html", os.path.join("src", "template.html")):
        path = os.path.join(project, rel)
        if not os.path.exists(path):
            continue
        text = open(path, encoding="utf-8", errors="ignore").read()
        for m in ONSCREEN_CALL.finditer(text):
            line = m.group(1)
            first = words_of(line)
            if first and first[0] == "so":
                lineno = text.count("\n", 0, m.start()) + 1
                findings.append("%s:%d: on-screen text opens \"So\": %r" % (rel, lineno, line[:60]))
        for brand in ([] if skip_middleware else MIDDLEWARE_BRANDS):
            for m in re.finditer(r"\b" + re.escape(brand) + r"\b", text, re.IGNORECASE):
                line_start = text.rfind("\n", 0, m.start()) + 1
                line_end = text.find("\n", m.start())
                line = text[line_start:line_end if line_end != -1 else None]
                # skip a plain code comment mentioning the rule itself; only real string-literal/attribute content
                # (on-screen text, filenames, cue expressions) counts as a real finding
                before_on_line = line[:m.start() - line_start]
                if "//" in before_on_line and before_on_line.index("//") < (m.start() - line_start):
                    continue
                # A cue() lookup key like cue("others@n8n") is a coded reference to a VO word timestamp,
                # never viewer-facing text; the brand name there is just part of the key string that
                # happens to match a spoken word elsewhere in an "X alternatives" comparison post (the
                # whole genre this recipe supports names its compared middleware tools on screen and in
                # the VO). Only a real on-screen/VO mention should ever trip this.


                near = text[max(0, m.start() - 24):m.start()]
                if re.search(r'cue\(\s*["\']\w*@$', near):
                    continue
                lineno = text.count("\n", 0, m.start()) + 1
                snippet = text[max(0, m.start() - 40):m.start() + 40].replace("\n", " ")
                findings.append("%s:%d: names middleware \"%s\": ...%s..." % (rel, lineno, brand, snippet))
    return findings


def words_of(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def main(projects):
    if not projects:
        print(__doc__); return 2
    fails, firsts = [], {}
    for p in projects:
        f = os.path.join(p, "src", "vo.json")
        # a "-vertical" build has no src of its own; its narration is the base project's (same VO, one source)
        base = os.path.normpath(p)
        if not os.path.exists(f) and base.endswith("-vertical") and os.path.exists(os.path.join(base[:-len("-vertical")], "src", "vo.json")):
            f = os.path.join(base[:-len("-vertical")], "src", "vo.json")
        try:
            segs = json.load(open(f))["segments"]
        except Exception as e:
            print("TOOL ERROR %s: %r" % (f, e)); return 2
        name = os.path.basename(os.path.normpath(p))
        full = " ".join(s["text"] for s in segs).strip()
        w = words_of(full)
        if not w:
            continue
        firsts.setdefault(w[0], []).append(name)
        if w[0] == "so":
            fails.append("%s: the script opens with \"So\" (%s)" % (name, segs[0]["text"][:80]))
        # an ellipsis is a breath, not a sentence end
        sents = [s for s in re.split(r"(?<=[^.][.?!])\s+|\n+", full) if s.strip()]
        c = Counter((words_of(s) or [""])[0] for s in sents)
        for word, n in c.items():
            limit = 1 if word == "so" else max(2, len(sents) // 12)  # short scripts: 2; long VSLs scale (65 sentences: 5)
            if word in FILLERS and n > limit:
                fails.append("%s: \"%s\" opens %d sentences" % (name, word, n))
        for finding in onscreen_findings(p):
            fails.append("%s: %s" % (name, finding))
    for word, names in firsts.items():
        if len(names) > 1:
            fails.append("%d scripts in this set open with \"%s\": %s" % (len(names), word, ", ".join(names)))
    if fails:
        print("FAIL vo_opener_qa (%d scripts)" % len(projects))
        for x in fails:
            print("  " + x)
        return 1
    print("PASS vo_opener_qa: %d scripts, openers %s" % (len(projects), ", ".join(sorted(firsts))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
