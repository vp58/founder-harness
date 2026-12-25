#!/usr/bin/env python3
"""Feature video opening gate (P0):
Open directly with a clear, explanatory summary rather than a real-world problem story,
stating what shipped and why it matters using the what, why, how, where framework.

At stake: a viewer decides in the first seconds whether the video is for them. An opening that tells a
problem story or a teaser ("Procedures go out of date") hides what shipped, so they leave without knowing
the feature exists. This gate fails a YourCompany feature video whose TITLE SLIDE or FIRST SPOKEN LINE
does not name the feature plainly.

Two checks, both must pass:
  1. Words. The title slide holds at least 60% of the feature name's content words, and the first spoken
     sentence at least 50%. Neither may be a question. Both come before anything else.
  2. Cold reader. A model sees ONLY the title slide and the first line (never the feature name) and says
     what shipped. A second model call compares that reading with the real feature name. A general benefit
     ("AI updates your procedures") is not a match. Fail closed when no judge can answer (exit 2), unless
     --no-judge is given for a quick local word check.

  3. The standard (measured against the reference feature video cuts).
     Projects only: the voice beats in order, the closing line, the length in words, the plan and web address on
     screen, and the title shape "<search term>: <feature name>". Spec: yourco-feature-video-build-brief.md, "The standard".

Inputs per video:
  feature      plain feature name from the source, meta.json "feature" (required)
  title slide  meta.json "title_slide" (must also appear in src/template.html or index.html), else the
               first literal head/kin/caption line array in the template, in file order
  first line   first sentence of the first segment in src/vo.json (a -vertical twin reads its base project)

Rule: x_System/Skills/marketing/create/video/reference/script-writing-system.md section 7,
"YourCompany feature videos: what, why, how, where". Run at the script stage before any voice or
render, and again in final_delivery_gate.py (projects named yourco-feat-* only).

usage:
  feature_opener_qa.py <project-dir> [...] [--no-judge] [--json-out FILE]
  feature_opener_qa.py --openings FILE.json [--no-judge]   # script-stage test, no project needed:
        [{"name": "...", "feature": "...", "title_slide": "...", "first_line": "..."}, ...]
exit 0 pass, 1 fail, 2 tool error (missing input or no judge)
"""
import argparse, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
STOP = set("""a an the and or of to for in on at by with from into your you our we it its this that these those
is are be can now new as up out all any via using use""".split())
ONSCREEN_CALL = re.compile(r'\b(?:head|kin|caption)\s*\([^,]*,\s*(?:V\s*\?\s*)?\[([^\]]*)\]')
MODEL = os.environ.get("FEATURE_OPENER_MODEL", "sonnet")


def stem(w):
    w = w.lower().strip("'")
    for suf in ("ing", "es", "s", "ed"):
        if len(w) > 4 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def content(text):
    return [stem(w) for w in re.findall(r"[A-Za-z0-9']+", text) if w.lower() not in STOP]


def coverage(feature, text):
    need = list(dict.fromkeys(content(feature)))
    have = set(content(text))
    hit = [w for w in need if w in have]
    return (len(hit) / len(need)) if need else 0.0, [w for w in need if w not in have]


def first_sentence(text):
    parts = re.split(r"(?<=[.?!])\s+", text.strip())
    return parts[0] if parts else ""


def load_project(p):
    base = os.path.normpath(p)
    root = base[:-len("-vertical")] if base.endswith("-vertical") and not os.path.exists(os.path.join(base, "src", "vo.json")) else base
    meta = {}
    for d in (base, root):
        mp = os.path.join(d, "meta.json")
        if os.path.exists(mp):
            try:
                meta = {**json.load(open(mp)), **meta}
            except ValueError:
                pass
    vo = os.path.join(root, "src", "vo.json")
    segs = json.load(open(vo))["segments"]
    first = first_sentence(segs[0]["text"]) if segs else ""
    tpl = ""
    for rel in (os.path.join("src", "template.html"), "index.html"):
        for d in (base, root):
            fp = os.path.join(d, rel)
            if os.path.exists(fp):
                tpl = open(fp, encoding="utf-8", errors="ignore").read()
                break
        if tpl:
            break
    title = meta.get("title_slide", "")
    problems = []
    if title:
        missing = [w for w in content(title) if w not in set(content(tpl))]
        if tpl and missing:
            problems.append("meta.json title_slide is not in the template (missing: %s)" % ", ".join(missing))
    else:
        m = ONSCREEN_CALL.search(tpl)
        if m:
            title = " ".join(re.findall(r'"([^"]*)"', m.group(1)))
    o = {"name": os.path.basename(base), "feature": meta.get("feature", ""), "title_slide": title,
         "first_line": first}
    if o["feature"]:
        problems += structure(dict(o, segments=segs, template=tpl, title=meta.get("title", "")))
    return o, problems


def ask(prompt):
    sys.path.insert(0, HERE)
    from ai_account import hit_limit, run_claude, run_codex_judge
    cmd = ["claude", "-p", "--model", MODEL, "--output-format", "text"]
    r = run_claude(cmd, scope="company", input=prompt, timeout=300)
    if r.returncode == 0 and (r.stdout or "").strip():
        return r.stdout.strip()
    if r.returncode == 78 or hit_limit(("%s\n%s" % (r.stdout or "", r.stderr or ""))[-4000:]):
        rc, txt = run_codex_judge(prompt, HERE, timeout=300, job="feature-opener-qa")
        if rc == 0 and txt:
            return txt.strip()
    return None


def judge(o):
    reading = ask(
        "You are a viewer who knows nothing about this product. You saw only the first 5 seconds of a "
        "product video.\nTitle slide: %s\nFirst spoken line: %s\n\nIn one plain sentence, what specific "
        "product feature or capability shipped? Name it, do not describe a benefit. If you cannot tell, "
        "reply exactly UNCLEAR." % (o["title_slide"], o["first_line"]))
    if reading is None:
        return None, "no judge answered"
    if "UNCLEAR" in reading.upper()[:20]:
        return False, "cold reader could not tell what shipped"
    verdict = ask(
        "Feature that actually shipped: %s\nWhat a viewer understood from the first 5 seconds: %s\n\n"
        "Did the viewer name the same specific feature (same capability and same mechanism), not just a "
        "general benefit or the general area? Reply with JSON only: {\"match\": true or false, \"why\": "
        "\"one short sentence\"}" % (o["feature"], reading))
    if verdict is None:
        return None, "no judge answered"
    m = re.search(r"\{.*\}", verdict, re.S)
    try:
        v = json.loads(m.group(0)) if m else {}
    except ValueError:
        v = {}
    if "match" not in v:
        return None, "judge reply unreadable"
    return bool(v["match"]), "viewer read: %s | %s" % (reading[:160], v.get("why", ""))


CLOSE = "ask us about a free ai consultation today"
WORDS = (120, 185)  # the two standard cuts run 150 and 174 words, 53 and 60 seconds


def structure(o):
    """Beats, close, length, on-screen address and title, measured against the two standard cuts."""
    segs, tpl, title = o.get("segments") or [], o.get("template") or "", o.get("title", "")
    ids = [str(x.get("id", "")) for x in segs]
    fails = []
    if not ids or ids[0] != "what" or ids[-1] != "cta":
        fails.append("voice segments must start with 'what' and end with 'cta' (found: %s)" % ", ".join(ids))
    elif "why" not in ids or "where" not in ids or ids.index("why") > ids.index("where"):
        fails.append("voice segments need 'why' and then 'where' (found: %s)" % ", ".join(ids))
    elif ids.index("where") - ids.index("why") < 3:
        fails.append("fewer than two how-it-works segments between 'why' and 'where'")
    if segs and re.sub(r"[^a-z ]", "", segs[-1]["text"].lower()).strip() != CLOSE:
        fails.append("last voiced line is not 'Ask us about a free AI consultation today.'")
    n = sum(len(x["text"].split()) for x in segs)
    if not WORDS[0] <= n <= WORDS[1]:
        fails.append("%d spoken words, the standard is %d to %d" % (n, *WORDS))
    if tpl and "company.example" not in tpl:
        fails.append("company.example is not on screen")
    term, _, rest = title.partition(": ")
    if not rest:
        fails.append("title %r is not '<search term>: <feature name>'" % title)
    elif coverage(o["feature"], rest)[0] < 0.6:
        fails.append("title %r does not name the feature after the search term" % title)
    return fails


def check(o, use_judge):
    fails = []
    if not o.get("feature"):
        return ["no feature name (add \"feature\" to meta.json from the source announcement)"], None
    t, f = o.get("title_slide", "").strip(), o.get("first_line", "").strip()
    if not t:
        fails.append("no title slide found")
    if not f:
        fails.append("no first spoken line")
    tc, tmiss = coverage(o["feature"], t)
    fc, fmiss = coverage(o["feature"], f)
    if t and tc < 0.6:
        fails.append("title slide %r names %.0f%% of the feature (missing: %s)" % (t, tc * 100, ", ".join(tmiss)))
    if f and fc < 0.5:
        fails.append("first line %r names %.0f%% of the feature (missing: %s)" % (f, fc * 100, ", ".join(fmiss)))
    for label, s in (("title slide", t), ("first line", f)):
        if s.endswith("?"):
            fails.append("%s is a question" % label)
    note = None
    if use_judge and t and f:
        ok, note = judge(o)
        if ok is None:
            return fails, "JUDGE ERROR: " + note
        if not ok:
            fails.append("cold reader: " + note)
    return fails, note


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("projects", nargs="*")
    ap.add_argument("--openings")
    ap.add_argument("--no-judge", action="store_true")
    ap.add_argument("--json-out")
    a = ap.parse_args()
    items = []
    try:
        if a.openings:
            items = [(o, []) for o in json.load(open(a.openings))]
        for p in a.projects:
            if not os.path.basename(os.path.normpath(p)).startswith("yourco-feat"):
                print("SKIP feature_opener_qa: %s is not a YourCompany feature video" % p)
                continue
            items.append(load_project(p))
    except Exception as e:
        print("TOOL ERROR: %r" % e)
        return 2
    if not items:
        return 0 if a.projects else 2
    rc, report = 0, []
    for o, problems in items:
        fails, note = check(o, not a.no_judge)
        fails = problems + fails
        tool_err = note and note.startswith("JUDGE ERROR")
        status = "FAIL" if fails else ("ERROR" if tool_err else "PASS")
        if status == "FAIL":
            rc = 1
        elif status == "ERROR" and rc == 0:
            rc = 2
        report.append(dict(o, status=status, fails=fails, note=note))
        print("%s %s\n  title slide: %s\n  first line:  %s" % (status, o.get("name", "?"), o.get("title_slide"), o.get("first_line")))
        for x in fails:
            print("  - " + x)
        if note:
            print("  . " + note)
    if a.json_out:
        json.dump(report, open(a.json_out, "w"), indent=1)
    return rc


if __name__ == "__main__":
    sys.exit(main())
