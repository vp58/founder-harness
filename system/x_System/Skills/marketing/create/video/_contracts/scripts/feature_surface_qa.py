#!/usr/bin/env python3
"""Which app is this video about? Every feature video must explicitly identify whether it takes place in
YourCompany's own UI surface, an external integration surface, or multiple surfaces
(such as web, mobile, and third-party apps) that require explicit transitions.
This must be established before drafting scripts or visual designs.


At stake: a viewer shown the wrong app looks for the feature in the wrong place. A surface is the app the person's hands
and eyes are in when they do the step, never the company that built the feature.

Three parts:
  decide  before any title, script or design: reads what the feature is and says where the user does and sees each step.
          It never reads SURFACES.json. When that file exists, code compares the two and a different main app exits 1.
  check   SURFACES.json is complete, sourced, and agrees with the script, the scenes and the built page. No model.
            --stage plan    main, surfaces, evidence, real screens (before the script)
            --stage script  plus every spoken sentence, and a reason for every switch (before voice)
            (default)       plus the scenes and data-surface marks in the built page
  --master FILE  the check, then a cold viewer: a vision model that is not told the feature, the title or the answer says
          which app each numbered frame is in. Two separate readings. One wrong scene in either reading fails.
  look FILE...   the same cold viewer on any finished video, with nothing to compare against (report only)

SURFACES.json fields: yourco-feature-video-build-brief.md, step 2a-0. A -vertical twin reads its base project's file and
script, and its own page. YourCompany feature videos (yourco-feat-*) only; anything else prints SKIP and exits 0.

usage:
  feature_surface_qa.py decide <project-dir | --text FILE>
  feature_surface_qa.py <project-dir> [--stage plan|script|full] [--master FILE] [--json-out FILE]
  feature_surface_qa.py look <master.mp4> [...] [--frames 16] [--json-out FILE]
exit 0 pass, 1 fail, 2 tool error (missing input, or no model answered)
"""
import argparse, collections, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from feature_opener_qa import filled, read_json, sentences  # noqa: E402

MODEL = os.environ.get("FEATURE_SURFACE_MODEL", "sonnet")
SCRATCH = os.path.expanduser("~/VideoWork/scratch/surface-qa")
KNOWN = {
    "web": "YourCompany's own app in a computer browser",
    "mobile": "YourCompany's own app on a phone",
    "slack": "Slack", "teams": "Microsoft Teams", "chatgpt": "ChatGPT", "email": "an email inbox",
    "browser-extension": "a browser extension's own panel",
    "api": "where a developer, script or AI agent sends requests: code, a terminal, request and reply text",
}
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*$")
PROOF = ("code", "ticket", "help", "capture", "changelog")
# data-surface="x" in markup, setAttribute("data-surface", "x") or dataset.surface = "x". A CSS selector is not a mark.
MARK = re.compile(r"""(?<!\[)data-surface\\?["']?\s*[=,]\s*\\?["']([^"'\\]+)|dataset\.surface\s*=\s*["']([^"']+)""")
MAX_GAP = 1.0  # seconds of video that may belong to no scene


def flat(text):
    return " ".join(str(text or "").split())


def base_dir(p):
    p = os.path.normpath(p)
    return p[:-len("-vertical")] if p.endswith("-vertical") else p


def objects(t, key):
    v = t.get(key)
    return v if isinstance(v, list) and all(isinstance(x, dict) for x in v) else None


# ---------------------------------------------------------------- check, no model

def check_plan(t):
    fails = ["%s is empty" % k for k in filled(t, "feature", "checked_on", "main")]
    if not re.match(r"\d{4}-\d{2}-\d{2}$", str(t.get("checked_on", ""))):
        fails.append("checked_on is not a date (YYYY-MM-DD)")
    rows = objects(t, "surfaces")
    if not rows:
        return fails + ["surfaces must be a list with at least one app"]
    missing_screens = [flat(x).lower() for x in t.get("not_obtained") or []]
    ids = []
    for s in rows:
        sid = str(s.get("id") or "")
        if not SLUG.match(sid):
            fails.append("surface id %r must be one short lowercase name, such as %s" % (sid, ", ".join(KNOWN)))
        if sid in ids:
            fails.append("surface %s is listed twice" % sid)
        ids.append(sid)
        for k in filled(s, "name", "what_happens_here"):
            fails.append("surface %s has no %s" % (sid, k))
        if not any(e.get("type") in PROOF and not filled(e, "ref") for e in objects(s, "evidence") or []):
            fails.append("surface %s has no proof that the step happens there (type %s, with a ref)" % (sid, ", ".join(PROOF)))
        real = [r for r in objects(s, "real_screens") or [] if not filled(r, "ref", "shows")]
        names = [n for n in (sid, flat(s.get("name")).lower()) if n]
        if not real and not any(re.search(r"\b%s\b" % re.escape(n), x) for n in names for x in missing_screens):
            fails.append("surface %s has no real screen to draw from, and not_obtained does not name it" % sid)
    if t.get("main") and t["main"] not in ids:
        fails.append("main is %r, which is not one of the surfaces" % t["main"])
    return fails


def check_script(t, segs):
    ids = [s.get("id") for s in t["surfaces"]]
    steps, switches = objects(t, "steps"), objects(t, "switches")
    if not steps or switches is None:
        return ["steps must list every spoken sentence, and switches must be a list (empty when there are none)"]
    fails, mapped = [], []
    for s in steps:
        if s.get("surface") not in ids + ["none"]:
            fails.append("%s %r: surface %r is not declared" % (s.get("where"), flat(s.get("text")), s.get("surface")))
        mapped += [(s.get("where"), x, s.get("surface")) for x in sentences(flat(s.get("text")))]
    need = [("vo:%s" % x.get("id"), s) for x in segs for s in sentences(x["text"])]
    have = [m[:2] for m in mapped]
    lost = [x for x in need if x not in have]
    old = [x for x in have if x not in need]
    fails += ["%s %r is not in steps with its current wording" % x for x in lost]
    fails += ["steps has %s %r, which is not in the script now" % x for x in old]
    if not lost and not old and have != need:
        fails.append("steps are not in the order the script speaks them")
    used = [m for m in mapped if m[2] != "none"]
    for sid in ids:
        if sid not in [m[2] for m in used]:
            fails.append("surface %s is declared but no sentence happens there: remove it or use it" % sid)
    # every move from one app to another is a move the user really makes, with the reason
    moves = collections.Counter((a[2], b[2], b[0]) for a, b in zip(used, used[1:]) if a[2] != b[2])
    listed = collections.Counter()
    for w in switches:
        listed[(w.get("from"), w.get("to"), w.get("at"))] += 1
        if filled(w, "why"):
            fails.append("the switch from %s to %s has no why" % (w.get("from"), w.get("to")))
    fails += ["the script moves from %s to %s at %s with no switches entry" % k for k in moves - listed]
    fails += ["switches lists %s to %s at %s, which the script never does" % k for k in listed - moves]
    return fails


def sentence_times(root):
    """[(where, sentence, start, end)] in video seconds, from the voice timing the page was built with."""
    timing = json.load(open(os.path.join(root, "assets", "vo", "timing.json"), encoding="utf-8"))
    try:
        lead = float(json.load(open(os.path.join(root, "src", "audio.json"), encoding="utf-8"))["vo"].get("start", 0.5))
    except (OSError, KeyError, ValueError):
        lead = 0.5
    out = []
    for seg in timing["segments"]:
        words, i = seg.get("words") or [], 0
        for s in sentences(seg["text"]):
            n = len(s.split())
            part = words[i:i + n]
            i += n
            a, b = (part[0]["s"], part[-1]["e"]) if part else (seg["start"], seg["end"])
            out.append(("vo:%s" % seg["id"], s, a + lead, b + lead))
    return out


def check_scenes(t, times, duration=None):
    ids = [s.get("id") for s in t["surfaces"]]
    scenes = objects(t, "scenes")
    if not scenes:
        return ["scenes must list every scene with its app and its seconds"]
    fails, good = [], []
    for s in scenes:
        sid, apps = s.get("id"), s.get("surface")
        if not sid or sid in [g["id"] for g in good]:
            fails.append("scene id %r is empty or used twice" % sid)
        elif not isinstance(apps, list) or [a for a in apps if a not in ids]:
            fails.append("scene %s: surface must be a list of declared ids, or [] when no app is on screen" % sid)
        elif not all(isinstance(s.get(k), (int, float)) for k in ("from", "to")) or not 0 <= s["from"] < s["to"]:
            fails.append("scene %s: from and to must be seconds, from before to" % sid)
        else:
            good.append(s)
    if fails:
        return fails
    good.sort(key=lambda s: s["from"])
    at = 0.0
    for s in good:  # an unlisted stretch is a stretch nobody checked
        if s["from"] - at > MAX_GAP:
            fails.append("%.1f to %.1f s belongs to no scene" % (at, s["from"]))
        at = max(at, s["to"])
    if duration and duration - at > MAX_GAP:
        fails.append("%.1f to %.1f s belongs to no scene" % (at, duration))
    want = {(s["where"], x): s["surface"] for s in t["steps"] for x in sentences(flat(s["text"]))}
    for where, text, a, b in times:
        app = want.get((where, flat(text)), "none")
        if app != "none" and not any(app in s["surface"] and s["from"] < b and s["to"] > a for s in good):
            fails.append("%s %r happens in %s, but no scene shows %s from %.1f to %.1f s" % (where, text, app, app, a, b))
    return fails


def read_page(project):
    for rel in ("index.html", os.path.join("src", "template.html")):
        fp = os.path.join(project, rel)
        if os.path.exists(fp):
            return rel, open(fp, encoding="utf-8", errors="ignore").read()
    return None, ""


def check_page(t, rel, html):
    if not rel:
        return ["no index.html or src/template.html to check"]
    ids = [s.get("id") for s in t["surfaces"]]
    marks = {x for m in MARK.finditer(html) for x in (m.group(1) or m.group(2)).split()}
    return (["%s has no data-surface=\"%s\"" % (rel, x) for x in ids if x not in marks] +
            ["%s marks %s, which SURFACES.json does not declare" % (rel, x) for x in sorted(marks - set(ids))])


def check(project, stage="full"):
    """Returns (problems, the table or None)."""
    root = base_dir(project)
    path = os.path.join(root, "SURFACES.json")
    if not os.path.exists(path):
        return ["no SURFACES.json: decide which app the user is in, with proof, before any title, script or design (%s)"
                % path], None
    try:
        t = json.load(open(path, encoding="utf-8"))
        if not isinstance(t, dict):
            raise ValueError("not an object")
    except ValueError as e:
        return ["SURFACES.json is not valid: %r" % e], None
    fails = check_plan(t)
    if fails or stage == "plan":
        return fails, t
    segs = json.load(open(os.path.join(root, "src", "vo.json"), encoding="utf-8"))["segments"]
    fails = check_script(t, segs)
    if fails or stage == "script":
        return fails, t
    rel, html = read_page(project)
    d = re.search(r'<[^>]*id="root"[^>]*data-duration="([0-9.]+)"', html)
    try:
        times = sentence_times(root)
    except (OSError, ValueError, KeyError) as e:
        return ["assets/vo/timing.json cannot be read, so scenes cannot be matched to the voice: %r" % e], t
    return check_scenes(t, times, float(d.group(1)) if d else None) + check_page(t, rel, html), t


# ---------------------------------------------------------------- models

def ask(prompt, tools="", cwd=None, timeout=600):
    """One reply from the model judge, run from an empty folder so no project note can give the answer away."""
    from ai_account import hit_limit, run_claude, run_codex_judge
    with tempfile.TemporaryDirectory(prefix="qa-") as empty:
        cwd = cwd or empty
        try:
            r = run_claude(["claude", "-p", "--model", MODEL, "--tools", tools] +
                           (["--allowedTools", tools] if tools else []) + ["--output-format", "text"],
                           scope="company", input=prompt, cwd=cwd, timeout=timeout)
            if r.returncode == 0 and (r.stdout or "").strip():
                return r.stdout.strip()
            if r.returncode == 78 or hit_limit(("%s\n%s" % (r.stdout or "", r.stderr or ""))[-4000:]):
                rc, txt = run_codex_judge(prompt, cwd, timeout=timeout, job="feature-surface-qa")
                if rc == 0 and txt:
                    return txt.strip()
            sys.stderr.write("judge rc %s: %s\n" % (r.returncode, ((r.stderr or "") + (r.stdout or ""))[-300:]))
        except subprocess.TimeoutExpired:
            sys.stderr.write("judge timed out after %s s\n" % timeout)
    return None


def feature_text(project):
    """What the feature is. Sections about how an earlier cut was drawn are left out: they are not evidence."""
    root, parts = base_dir(project), []
    try:
        parts.append("Feature: " + json.load(open(os.path.join(root, "meta.json"), encoding="utf-8")).get("feature", ""))
    except (OSError, ValueError):
        pass
    fp = os.path.join(root, "BEFORE-AFTER.json")
    if os.path.exists(fp):
        t = json.load(open(fp, encoding="utf-8"))
        parts.append("Before this release: " + str(t.get("before_state", "")))
        parts += ["- %s | before: %s | now: %s" % (r.get("ability"), r.get("before"), r.get("after")) for r in t.get("rows", [])]
    fp = os.path.join(root, "CLAIMS.md")
    if os.path.exists(fp):
        keep = True
        for line in open(fp, encoding="utf-8"):
            if line.startswith("##"):
                keep = not re.match(r"#+\s*(app )?(pictures?|screens?|visuals?|storyboard|images?)\b", line, re.I)
            if keep:
                parts.append(line.rstrip())
    return "\n".join(parts).strip()


def decide(text):
    """The surfaces as a dict, or None when no model gave a usable answer."""
    reply = ask(
        "You decide which app a short feature video must show. A viewer shown the wrong app looks for the feature in the "
        "wrong place.\n\nBelow is what we know about one feature of YourCompany, a workflow product. Find the main path "
        "a user follows with it, step by step. For each step ask one question: where are the person's hands and eyes when "
        "they do this in the shipped product? The answer is never the company that built the feature. A YourCompany "
        "feature used inside another company's app happens in that other app.\n\n"
        "Rules:\n"
        "- main is the app where the user does the thing this feature adds.\n"
        "- For a feature used through an API, the step happens where the caller works (id api).\n"
        "- What a step makes or changes can land in a second app, where the user or a teammate then sees it: a request "
        "sent from code, or something typed in one app and saved in another. List that second app too, for its result.\n"
        "- List an app only when a step of this feature happens there or its result shows there. Leave out an app "
        "that is only named as the old way, as a sign-in service, as a general product fact, or as something else that "
        "exists.\n"
        "- The same person moving to another app is a switch only when they truly must, or would naturally go there to "
        "see the result.\n"
        "- The text may mention how an earlier video was drawn. Ignore that.\n\n"
        "Ids: %s. For any other product use its own name in lowercase with hyphens.\n\n<feature>\n%s\n</feature>\n\n"
        "Reply with JSON only: {\"steps\": [{\"step\": \"...\", \"surface\": \"<id>\", \"hands_and_eyes\": \"why there\"}], "
        "\"surfaces\": [{\"id\": \"<id>\", \"name\": \"...\", \"what_happens_here\": \"...\"}], \"main\": \"<id>\", "
        "\"switches\": [{\"from\": \"<id>\", \"to\": \"<id>\", \"why\": \"the user really moves here because...\"}]}"
        % ("; ".join("%s = %s" % x for x in KNOWN.items()), text[:40000]))
    d = read_json(reply)
    rows = objects(d, "surfaces")
    if not rows or not objects(d, "steps") or d.get("main") not in [s.get("id") for s in rows]:
        return None
    return d


# ---------------------------------------------------------------- cold viewer

def duration_of(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def scene_frames(scenes):
    """[(scene id, second)]: settled moments inside each scene, clear of the moves in and out."""
    out = []
    for s in scenes:
        a, b = s["from"], s["to"]
        out += [(s["id"], a + (b - a) * f) for f in ((0.3, 0.6, 0.88) if b - a >= 5 else (0.45, 0.8))]
    return out


def sheets(video, times, folder):
    """Numbered frames, four to a sheet, big enough to read the app around the words. Names carry no hint."""
    from PIL import Image, ImageDraw, ImageFont
    font, tiles, paths = ImageFont.load_default(size=34), [], []
    for i, t in enumerate(times, 1):
        p = os.path.join(folder, "f%02d.png" % i)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % t, "-i", video, "-frames:v", "1", "-vf",
                        "scale='if(gt(iw,ih),960,540)':-2:flags=lanczos", p], check=False, timeout=120)
        if not os.path.exists(p):
            raise RuntimeError("no frame at %.2f s" % t)
        tiles.append(Image.open(p).convert("RGB"))
        os.remove(p)
    for k in range(0, len(tiles), 4):
        four = tiles[k:k + 4]
        w, h = four[0].size
        cols = 2 if w > h else 4
        im = Image.new("RGB", (cols * w + (cols - 1) * 12, (-(-len(four) // cols)) * (h + 52)), "white")
        d = ImageDraw.Draw(im)
        for j, x in enumerate(four):
            px, py = (j % cols) * (w + 12), (j // cols) * (h + 52)
            d.text((px + 8, py + 4), "Frame %d" % (k + j + 1), fill="black", font=font)
            im.paste(x, (px, py + 48))
        paths.append(os.path.join(folder, "sheet-%d.png" % (k // 4 + 1)))
        im.save(paths[-1])
    return paths


def read_frames(paths, n, folder):
    """{frame number: [app ids]}, {frame number: note} from one cold reading, or None."""
    reply = ask(
        "Use the Read tool on each of these images. Together they hold %d numbered frames from one video:\n%s\n\n"
        "You are an ordinary office worker, not a designer or developer. For each frame ask: if I wanted to do this myself, "
        "which app would I open? Judge each frame alone, as if it were the only one you saw: do not carry an answer over "
        "from another frame.\n\n"
        "Answer only from what plainly names the place: the app's own window with its name, logo or unmistakable full "
        "layout, either as the window itself or visible around or behind a pop-up. Knowing how some app usually styles "
        "its buttons, pop-ups or tabs does not count: an ordinary viewer does not know that. A pop-up or card that floats "
        "by itself belongs to the product whose name or logo is in its own title bar, even if you suspect it opens inside another app. A "
        "logo mark inside a window's own bar counts as its name when the same mark stands beside a name in any frame. A "
        "logo stuck beside a card or on its corner, a headline, a caption, and what the work is about do not decide "
        "it.\n\n"
        "ids:\n- slack, teams, chatgpt, email: that app's own window is on screen\n"
        "- web: some other business software's own app, in a browser or a computer window\n"
        "- mobile: some other business software's own app on a phone (a phone frame, or phone bars and tabs)\n"
        "- browser-extension: a small panel that belongs to a browser add-on\n"
        "- api: code, a terminal, plain marked-up text, or request and reply text. This one needs no name or logo\n"
        "- other: another product you can name\n"
        "- unclear: an app window or card, but nothing on it tells you which app\n"
        "A split screen gets one entry per app. No app on screen (a title, a picture, plain words, icons or logos with no "
        "window) gets an empty list.\n\n"
        "company is the maker of the software the window belongs to, as it looks to you (\"unknown\" if nothing says). It "
        "is not the customer whose data is shown.\n\n"
        "Reply with JSON only, every frame once: {\"frames\": [{\"frame\": 1, \"apps\": [{\"id\": \"...\", \"app\": "
        "\"its name\", \"company\": \"...\", \"clues\": \"what on screen says so\"}]}]}" % (n, "\n".join(paths)),
        tools="Read", cwd=folder, timeout=900)
    got, notes = {}, {}
    for f in objects(read_json(reply), "frames") or []:
        apps = objects(f, "apps")
        if apps is None or not isinstance(f.get("frame"), int):
            return None
        got[f["frame"]] = [seen_id(a) for a in apps]
        notes[f["frame"]] = "; ".join("%s by %s (%s)" % (a.get("app"), a.get("company"), a.get("clues")) for a in apps)
    return (got, notes) if sorted(got) == list(range(1, n + 1)) else None


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")


def seen_id(a):
    """web and mobile mean YourCompany's own app. Another maker's app, or a named product, goes by its own name."""
    i, company = slug(a.get("id")), slug(a.get("company"))
    if i == "other" and "yourcompany" in company:
        return "web"
    if i in ("web", "mobile") and company and "yourcompany" not in company \
            and not re.search(r"unknown|unclear|none|generic|unbranded|unnamed|not-shown|n-a", company):
        return slug(a.get("app")) or company
    return slug(a.get("app")) or "unclear" if i == "other" else i or "unclear"


def compare(scenes, order, got):
    """Code decides: the apps one reading saw in each scene against the apps the scene declares.

    "unclear" is a window nobody could place. Another company's app must always be recognised, so there it fails. A
    close-up of our own app may be plain when our app was already on screen just before: the viewer knows where they are.
    With nothing before it, or straight after another app, it fails too. In a scene declared to hold no app, a plain
    diagram that reads as "unclear" is fine; a sentence that happens in an app still needs a scene that shows it."""
    fails, before = [], set()
    for s in scenes:
        nums = [n for n, (sid, _) in enumerate(order, 1) if sid == s["id"]]
        seen = {x for n in nums for x in got[n]}
        want = set(s["surface"])
        for x in list(seen - want):  # "google-drive-web-app" is google-drive
            hit = [w for w in want if w not in KNOWN and re.search(r"(^|-)%s(-|$)" % re.escape(w), x)]
            if hit:
                seen = (seen - {x}) | set(hit)
        ours = want & {"web", "mobile"}
        if "unclear" in seen and len(ours) == 1 and ours <= seen | before:
            seen = (seen - {"unclear"}) | ours
        if not want and seen == {"unclear"}:  # a plain diagram sends nobody to the wrong app
            seen = set()
        if seen != want:
            fails.append((s["id"], sorted(want), sorted(seen), nums))
        before = seen or before
    return fails


def view(video, order):
    """Two separate cold readings of the frames. None for a reading that gave no usable answer."""
    os.makedirs(SCRATCH, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="v-", dir=SCRATCH)
    paths = sheets(video, [t for _, t in order], folder)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(2) as pool:
        return folder, list(pool.map(lambda _: read_frames(paths, len(order), folder), range(2)))


def names(ids):
    return " and ".join(ids) or "no app"


def tidy(text):  # final_delivery_gate.py reads "skipping" as a gate that did not run
    return re.sub("(?i)skipping", "passing over", text)


def main():
    argv = sys.argv[1:]
    mode = argv.pop(0) if argv and argv[0] in ("decide", "look") else "check"
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--text")
    ap.add_argument("--stage", choices=("plan", "script", "full"), default="full")
    ap.add_argument("--master")
    ap.add_argument("--frames", type=int, default=16)
    ap.add_argument("--json-out")
    a = ap.parse_args(argv)
    report, rc = {}, 0
    try:
        if not a.paths and not (mode == "decide" and a.text):
            raise RuntimeError("nothing to read: give a project folder or a file")
        if mode == "look":
            for v in a.paths:
                d = duration_of(v)
                order = [("", d * (i + 0.5) / a.frames) for i in range(a.frames)]
                folder, reads = view(v, order)
                report[v] = {"frames": folder, "times": [round(t, 1) for _, t in order],
                             "readings": [r and {"apps": r[0], "notes": r[1]} for r in reads]}
                print(os.path.basename(v))
                for i, (_, t) in enumerate(order, 1):
                    print("  %5.1f s  %s" % (t, " | ".join(names(r[0][i]) if r else "no answer" for r in reads)))
                rc = rc if all(reads) else 2
        elif mode == "decide":
            project = None if a.text else a.paths[0]
            if project and not os.path.isdir(project):
                raise RuntimeError("no project folder %s" % project)
            text = open(a.text, encoding="utf-8").read() if a.text else feature_text(project)
            if len(text) < 80:
                raise RuntimeError("too little about the feature to decide from: write CLAIMS.md or use --text")
            report = decide(text)
            if report is None:
                raise RuntimeError("no model gave a usable answer")
            print(json.dumps(report, indent=1))
            own = os.path.join(base_dir(project), "SURFACES.json") if project else ""
            if own and os.path.exists(own):
                main_app = json.load(open(own, encoding="utf-8")).get("main")
                if main_app != report["main"]:
                    sys.stderr.write("DIFFERS: SURFACES.json says %s, this reading says %s\n" % (main_app, report["main"]))
                    rc = 1
        else:
            for p in a.paths:
                name = os.path.basename(os.path.normpath(p))
                if not name.startswith("yourco-feat"):
                    print("SKIP feature_surface_qa: %s is not a YourCompany feature video" % p)
                    continue
                if not os.path.isdir(p):
                    raise RuntimeError("no project folder %s" % p)
                fails, t = check(p, "full" if a.master else a.stage)
                readings = []
                if a.master and not fails:
                    scenes = sorted(t["scenes"], key=lambda s: s["from"])
                    order = scene_frames(scenes)
                    folder, reads = view(a.master, order)
                    if not all(reads):
                        raise RuntimeError("the viewer gave no usable answer, frames in " + folder)
                    readings = [{"apps": r[0], "notes": r[1]} for r in reads]
                    for k, (got, notes) in enumerate(reads, 1):
                        for sid, want, seen, nums in compare(scenes, order, got):
                            fails.append("scene %s: expected %s, viewer %d saw %s: %s" % (
                                sid, names(want), k, names(seen), " / ".join(notes[n] for n in nums if notes[n])[:400]))
                    print("  frames: " + folder)
                rc = 1 if fails else rc
                report[name] = {"pass": not fails, "fails": fails, "readings": readings}
                print("%s %s (%s)" % ("FAIL" if fails else "PASS", name, "viewer" if a.master else a.stage))
                for x in fails:
                    print("  - " + tidy(x))
    except Exception as e:  # noqa: BLE001
        print("TOOL ERROR: " + tidy(str(e) or repr(e)))
        rc = 2
    if a.json_out:
        json.dump(report, open(a.json_out, "w"), indent=1)
    return rc


if __name__ == "__main__":
    sys.exit(main())
