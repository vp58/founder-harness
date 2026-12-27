#!/usr/bin/env python3
"""Feature video opening gate (P0).
Open with a clear explanation of the feature and its value.
Follow the what, why, how, where framework.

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

  3. The standard for feature video structure and presentation.
     Projects only: the voice beats in order, the closing line, the length in words, the plan and web address on
     screen, and the title shape "<search term>: <feature name>". Spec: yourco-feature-video-build-brief.md, "The standard".

  4. Before and after table. Compare the release with the preceding version
     to prevent existing capabilities from being presented as new.
     Projects only. At stake: a customer who
     already uses the ability decides we do not know our own product, and a new viewer is told something false.
     BEFORE-AFTER.json must be valid and sourced, every title, title slide and spoken sentence must map to its rows,
     the title and title slide may sell only new or improved rows, and a cold reader of the title, title slide and
     script alone must sort new from old the way the rows do. Fields: yourco-feature-video-build-brief.md, step 2a.

  5. Value and evergreen: feature_value_qa.py. Never what the product lacked before, and nothing that dates
     the video, in words or pictures. Projects only, judged by meaning.

Inputs per video:
  feature      plain feature name from the source, meta.json "feature" (required)
  title slide  meta.json "title_slide" (must also appear in src/template.html or index.html), else the
               first literal head/kin/caption line array in the template, in file order
  first line   first sentence of the first segment in src/vo.json (a -vertical twin reads its base project)
  table        BEFORE-AFTER.json (a -vertical twin always reads its base project's)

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


def sentences(text):
    return [s for s in re.split(r"(?<=[.?!])\s+", " ".join(text.split())) if s]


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
    o.update(title=meta.get("title", ""), script=" ".join(x["text"] for x in segs))
    table_dir = base[:-len("-vertical")] if base.endswith("-vertical") else base
    table_problems, o["rows"], o["covered"] = check_table(os.path.join(table_dir, "BEFORE-AFTER.json"), o, segs)
    return o, problems + table_problems


STATUSES = ("new", "improved", "already")
CHANGE_PROOF = ("code", "ticket", "changelog")  # shows the old state or the change; an announcement alone does not


def filled(d, *keys):
    return [k for k in keys if not (isinstance(d.get(k), str) and d[k].strip())]


def check_table(path, o, segs):
    """Checks 4a to 4c, no model. Returns (problems, rows, ids of the rows the video uses). No rows means the table
    cannot be read against the script, so the cold reader is not run; the problems already fail the video."""
    if not os.path.exists(path):
        return ["no BEFORE-AFTER.json: list what existed before and what changed, with proof, before writing "
                "the script (%s)" % path], [], []
    try:
        t = json.load(open(path, encoding="utf-8"))
        rows, lines = t["rows"], t["lines"]
        if not rows or not all(isinstance(x, dict) for x in rows + lines):
            raise ValueError("rows and lines must be lists of objects, with at least one row")
    except (ValueError, KeyError, TypeError) as e:
        return ["BEFORE-AFTER.json is not valid: %r" % e], [], []
    fails = ["BEFORE-AFTER.json: %s is empty" % k
             for k in filled(t, "feature", "released", "checked_on", "before_state")]

    status = {}
    for i, row in enumerate(rows):
        rid = row.get("id") or "number %d" % (i + 1)
        missing = filled(row, "id", "ability", "before", "after", "since")
        if missing:
            fails.append("row %s has no %s" % (rid, ", ".join(missing)))
        elif not re.match(r"\d{4}-\d{2}(-\d{2})?$", row["since"]):
            fails.append("row %s: since %r is not a date (YYYY-MM-DD)" % (rid, row["since"]))
        if row.get("status") not in STATUSES:
            fails.append("row %s: status must be new, improved or already" % rid)
        if rid in status:
            fails.append("row id %s is used twice" % rid)
        status[rid] = row.get("status")
        proof = [e for e in row.get("evidence") or [] if isinstance(e, dict) and not filled(e, "ref")]
        if not proof:
            fails.append("row %s has no evidence with a ref" % rid)
        elif row.get("status") in ("new", "improved") and not any(e.get("type") in CHANGE_PROOF for e in proof):
            fails.append("row %s: the proof is only an announcement; add the code, ticket or changelog that shows "
                         "the old state or the change" % rid)
    if fails:
        return fails, [], []

    # Every sentence as it reads today. An edited script no longer matches its line, so the table must be updated too.
    need = [("title", o["title"]), ("title_slide", o["title_slide"])]
    need += [("vo:%s" % x.get("id"), s) for x in segs for s in sentences(x["text"])]
    mapped, covered = {}, []
    for ln in lines:
        where, text, ids = ln.get("where"), " ".join(str(ln.get("text", "")).split()), ln.get("rows")
        if not isinstance(ids, list):
            fails.append("line %r has no rows list (use [] when it claims nothing)" % text)
            continue
        unknown = [str(x) for x in ids if x not in status]
        if unknown:
            fails.append("line %r names unknown rows: %s" % (text, ", ".join(unknown)))
        covered += [x for x in ids if x in status]
        parts = sentences(text) if str(where).startswith("vo:") else [text]
        for part in parts:
            mapped.setdefault((where, part), []).extend(ids)
            if str(where).startswith("vo:") and (where, part) not in need:
                fails.append("lines has %s %r, which is not in the script now" % (where, part))
    for where, text in need:
        text = " ".join(text.split())
        if (where, text) not in mapped:
            fails.append("%s %r is not in lines with its current wording" % (where, text))
        elif where in ("title", "title_slide"):
            got = {x: status.get(x) for x in mapped[(where, text)]}
            old = [x for x, st in got.items() if st == "already"]
            if old:
                fails.append("%s sells something that already existed: %s" % (where, ", ".join(old)))
            if not {"new", "improved"} & set(got.values()):
                fails.append("%s names nothing new or improved" % where)
    return fails, rows, list(dict.fromkeys(covered))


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


def read_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


def judge_new_old(o):
    """Check 4d. The reader never sees the table; the matcher never sees a status. The code compares the two.
    Returns (fails or None when no judge answered, note)."""
    reading = ask(
        "You are a viewer who knows nothing about this product. This is all you get from a short product video.\n"
        "Title: %s\nTitle slide: %s\nScript: %s\n\nWhat would an ordinary viewer walk away believing? List each "
        "ability they would believe JUST LAUNCHED with this release, and each ability they would believe ALREADY "
        "EXISTED before it. Go by how the video presents it, not by what you know or suspect about the product. "
        "An ordinary viewer takes the title and the opening line as the news. They do not work out from a later hint "
        "that part of it is older: they believe an ability already existed only when the video plainly says so. Leave "
        "out anything they would have no belief about. "
        "Keep each ability separate and specific. Reply with JSON only: {\"just_launched\": [\"...\"], "
        "\"already_existed\": [\"...\"]}" % (o["title"], o["title_slide"], o["script"]))
    r = read_json(reading)
    if not isinstance(r.get("just_launched"), list) or not isinstance(r.get("already_existed"), list):
        return None, "no judge answered" if reading is None else "new or old reading unreadable"
    note = "viewer thinks just launched: %s | thinks already existed: %s" % (
        "; ".join(map(str, r["just_launched"])), "; ".join(map(str, r["already_existed"])) or "nothing")
    note = re.sub("(?i)skipping", "passing over", note)  # final_delivery_gate.py reads "skipping" as a gate that did not run
    reply = ask(
        "A viewer watched a product video and came away with two lists.\nBelieves just launched: %s\nBelieves "
        "already existed: %s\n\nFor each ability below, say how the viewer took that exact ability: \"new\" (it is "
        "in the just launched list), \"old\" (it is in the already existed list) or \"absent\" (neither list says "
        "it). Doing a thing and an extra that happens around that thing are different abilities: match the ability "
        "itself, not a related one. If you have to stretch the viewer's words to make them fit, it is \"absent\"."
        "\n%s\n\nReply with JSON only, one entry per id: {\"<id>\": {\"read\": \"new|old|absent\", "
        "\"why\": \"the viewer's words, or a short reason\"}}" % (
            json.dumps(r["just_launched"]), json.dumps(r["already_existed"]),
            "\n".join("- %s: %s" % (x["id"], x["ability"]) for x in o["rows"])))
    if reply is None:
        return None, "no judge answered"
    got, fails = read_json(reply), []
    for row in o["rows"]:
        v = got.get(row["id"])
        if not isinstance(v, dict) or v.get("read") not in ("new", "old", "absent"):
            return None, "new or old match unreadable for row %s" % row["id"]
        if row["status"] == "already" and v["read"] == "new":
            fails.append("sold as new, but it existed since %s: %s (%s)" % (row["since"], row["ability"], v.get("why", "")))
        if row["status"] == "new" and row["id"] in o["covered"] and v["read"] == "old":
            fails.append("new, but the viewer takes it as old: %s (%s)" % (row["ability"], v.get("why", "")))
    return fails, note


def judge(o):
    reading = ask(
        "You are a viewer who knows nothing about this product. You saw only the first 5 seconds of a "
        "product video.\nTitle slide: %s\nFirst spoken line: %s\n\nIn one plain sentence, what specific "
        "product feature or capability shipped, or which ones if the opening names several? Name them, do "
        "not describe a benefit. If you cannot tell, reply exactly UNCLEAR." % (o["title_slide"], o["first_line"]))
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
    v = read_json(verdict)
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
    if use_judge and o.get("rows"):
        wrong, seen = judge_new_old(o)
        if wrong is None:
            return fails, "JUDGE ERROR: " + seen
        fails += ["cold reader: " + x for x in wrong]
        note = "%s\n  . %s" % (note, seen) if note else seen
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
            items[-1][0]["project"] = p
    except Exception as e:
        print("TOOL ERROR: %r" % e)
        return 2
    if not items:
        return 0 if a.projects else 2
    rc, report = 0, []
    for o, problems in items:
        fails, note = check(o, not a.no_judge)
        fails = problems + fails
        if not a.no_judge and o.get("project"):
            from feature_value_qa import problems as value_problems
            found, err = value_problems(o["project"])
            fails += found
            if err and not (note or "").startswith("JUDGE ERROR"):
                note = "JUDGE ERROR: " + err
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
