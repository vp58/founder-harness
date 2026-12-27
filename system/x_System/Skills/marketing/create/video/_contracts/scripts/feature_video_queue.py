#!/usr/bin/env python3
"""One shared record of the unsent YourCompany feature videos: what is done, who owns what, what comes next.

Scheduling policy:
Run the queue every 30 minutes while work remains, subject to the worker allowance and concurrency limits.
Data: ../feature-video-queue.json. Used by the task pulse yourco-feature-videos.

  status [--json]          every row: both shapes' newest check, Drive and sheet match, who owns it
  lane                     who the next run is: codex (build), claude (a finished pair to deliver), or wait: <reason>
  claim ROW --by RUN_ID    take a row to edit it. Refused while another worker holds it
  release ROW --by RUN_ID  give it back (a claim also ends by itself after CLAIM_HOURS)
  hold PROJECT --why TEXT  nobody renders this project until unhold. render_lock.py refuses it for every worker
  unhold PROJECT           lift it, only when the reason is settled
  rescript ROW             put the project's NEW-SCRIPT.json and its recorded voice into both shapes. Needs your claim
  check ROW                assemble both shapes from the wide src/scenes.js and run the checks that need no render
  make ROW [--shape S]     render, copy and fully check it, detached, in a new revision folder. Needs your claim
  recheck ROW --shape S    run the final check again on the newest master, no new render. Needs your claim
  review ROW --notes FILE  post a cut that failed checks in the thread as a review copy, with what fails and when. Claude only
  decide GATE --row N ...  record Owner's own answer on a failure: --verdict fine|fix --what TEXT --words HIS_WORDS --link URL
  deliver ROW              Drive, Email Queue, Videos tab, Video Lab, then both files in the thread. Claude runs only

Review copies allow the owner to assess outstanding failures before delivery.
A failed cut is posted in the owner's thread only. It never touches Drive, the Email Queue,
the Videos tab or the Video Lab until it passes or they accept what fails. A failure they call fine counts as accepted.

A row is done when both shapes pass every final check, the Drive files behind the Email Queue row are byte for byte
those files, and the Video Lab entry of each links to the thread post that carried it. Nothing here is taken from a
worker's own report.
"""
import argparse, fcntl, glob, hashlib, json, os, re, shutil, subprocess, sys, time
from contextlib import contextmanager

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "feature-video-queue.json")
VAULT = "__HARNESS_HOME__"
HOME = "__HOME__"
MASTERS = HOME + "/VideoWork/masters"
BRAIN = HOME + "/.local/share/agy-personal/.gemini/antigravity-cli/brain"
LAB = HOME + "/Websites/owner-pages/src/data/video-lab.json"
PY = HOME + "/.local/share/harness/venv/bin/python3"
SEND = VAULT + "/x_System/Scripts/notify.py"
QUEUE_SHEET, VIDEOS_SHEET = "GOOGLE_FILE_ID", "GOOGLE_FILE_ID"
FOLDER = "GOOGLE_FILE_ID"
THREAD = "100000000009775192"
SHAPES = ("16x9", "9x16")
CLAIM_HOURS = 3        # a run lasts 25 minutes; its render and checks can go on after it
WORKER_IDLE_MIN = 60   # the Gemini workers sit up to 30 minutes on one long check
MAX_MAKING = 4         # one pair renders while the pair before it is in its final check. Renders and encodes still go one at a time
CODEX_STOP_PCT = 97    # stop short of 100 so a run already going cannot spill onto credits
PRE_RENDER = ["feature_value_qa", "text_clip_qa", "legibility_qa", "ui_hierarchy_qa", "alignment_qa", "tool_icon_qa", "brand_system_qa"]
DRIVE_ID = re.compile(r"/d/([\w-]{20,})")


def load():
    return json.load(open(DATA))


@contextmanager
def edit():
    with open(HOME + "/.cache/harness/feature-video-queue.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = load()
        yield d
        tmp = DATA + ".tmp"
        with open(tmp, "w") as f:
            json.dump(d, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, DATA)


def md5(path, _seen={}):
    k = (path, os.path.getmtime(path))
    if k not in _seen:
        h = hashlib.md5()
        with open(path, "rb") as f:
            for c in iter(lambda: f.read(1 << 20), b""):
                h.update(c)
        _seen[k] = h.hexdigest()
    return _seen[k]


def ps():
    return subprocess.run(["ps", "-axww", "-o", "pid=,command="], capture_output=True, text=True).stdout


def revision_issue(row, shape, master=None):
    """A pass on an older cut cannot satisfy a pending narration revision."""
    wide = os.path.join(VAULT, "videos", row["proj"])
    target = os.path.join(wide, "NEW-SCRIPT.json")
    project = wide + ("-vertical" if shape == "9x16" else "")
    if not os.path.isfile(target):  # when a worker writes its own lines, a cut older than its narration is stale
        voice = os.path.join(project, "assets", "vo", "timing.json")
        old = master and os.path.exists(voice) and os.path.getmtime(master) < os.path.getmtime(voice)
        return "master predates revised narration" if old else None
    # The shared builder copies timing and audio to the twin, not its src/vo.json.
    source = os.path.join(wide, "src", "vo.json")
    timing = os.path.join(project, "assets", "vo", "timing.json")

    def lines(path):
        with open(path) as f:
            return [(seg["id"], " ".join(seg["text"].split())) for seg in json.load(f)["segments"]]

    try:
        expected = lines(target)
        have = lines(source)
        if not expected or have != expected:
            # a worker may write its own lines if they pass the same two rules
            from feature_value_qa import judge
            if judge("\n".join(text for _, text in have)) != []:
                return "the script breaks a feature video rule: run rescript, or rewrite it"
        if lines(timing) != expected:
            return "regenerate narration and rebuild both shapes"
        if master and os.path.getmtime(master) < max(os.path.getmtime(target), os.path.getmtime(timing)):
            return "master predates revised narration"
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return f"cannot verify revised script ({exc})"
    return None


def newest(row, shape):
    """The newest finished master of one shape, with its final check if that ran on these exact bytes."""
    vids = [v for v in glob.glob(f"{MASTERS}/{row['proj']}/r*/*{shape}.mp4") if " - " in os.path.basename(v)
            and "discord" not in v.lower()]
    if not vids:
        return None
    v = max(vids, key=os.path.getmtime)
    out = {"file": v, "rev": os.path.basename(os.path.dirname(v)), "state": "unchecked", "failing": []}
    if os.path.exists(v + ".gate.json"):
        with open(v + ".gate.json") as gate:
            g = json.load(gate)
        if g.get("master_md5") == md5(v):
            out["state"] = "passed" if g.get("pass") else "failed"
            out["checks"] = len(g.get("gates") or [])
            out["failing"] = [x["gate"] for x in g.get("gates") or [] if x.get("rc")]
            out["copy"] = g.get("discord_copy")
    issue = revision_issue(row, shape, v)
    if issue:
        out["state"] = "stale"
        out["failing"].append(issue)
    return out


def making(row, procs):
    """Shapes of this row being rendered or checked now, by anyone."""
    found = set()
    for ln in procs.splitlines():
        if re.search(rf"{re.escape(row['proj'])}(-vertical)?(?![\w-])", ln) and re.search(
                r"feature_video_make\.sh|remote_render\.py|render_lock\.py|hyperframes|final_delivery_gate\.py|render_mini", ln):
            found.add("9x16" if row["proj"] + "-vertical" in ln or "9x16" in ln else "16x9")
    return sorted(found)


def worker_live(brain, procs):
    """A Gemini worker is live while it writes its log or still has a script of its own running."""
    logs = glob.glob(f"{BRAIN}/{brain}/.system_generated/logs/transcript.jsonl") + glob.glob(
        f"{BRAIN}/{brain}/.system_generated/tasks/*.log")
    fresh = logs and time.time() - max(map(os.path.getmtime, logs)) < WORKER_IDLE_MIN * 60
    return bool(fresh or f"brain/{brain}" in procs)


def owner(n, d, procs):
    c = d["claims"].get(n)
    if c and time.time() - c["at"] < CLAIM_HOURS * 3600:
        return c["by"]
    b, row = d["rows"][n].get("started_by"), d["rows"][n]
    begun = any(newest(row, s) for s in SHAPES) or glob.glob(f"{MASTERS}/{row['proj']}/r*/raw-*.mp4")  # a source nobody has rendered is not started
    return "gemini:" + b[:8] if b and begun and worker_live(b, procs) else None


def gws(args):
    p = subprocess.run(["gws-acct", "work"] + args, capture_output=True, text=True, timeout=600)
    if p.returncode:
        raise RuntimeError(f"Google call failed: {(p.stderr or p.stdout).strip()[:400]}")
    i = p.stdout.find("{")
    return json.loads(p.stdout[i:]) if i >= 0 else {}


def cells(sheet, rng):
    return gws(["sheets", "spreadsheets", "values", "get", "--params", json.dumps({"spreadsheetId": sheet, "range": rng})]).get("values", [])


def sheet_rows():
    """Email Queue rows by row number, checked against the column heads."""
    v = cells(QUEUE_SHEET, "Email Queue!A1:M60")
    if v[0][5] != "Subject Line" or v[0][9:13] != ["Video Asset", "Video Link", "CTA", "Body / Notes"]:
        raise RuntimeError(f"Email Queue columns moved: {v[0]}")
    return {i: r + [""] * (13 - len(r)) for i, r in enumerate(v, 1)}


def drive_md5(fid):
    return gws(["drive", "files", "get", "--params", json.dumps({"fileId": fid, "supportsAllDrives": True, "fields": "md5Checksum"})]).get("md5Checksum")


def lab_entries():
    return json.load(open(LAB))["videos"]


def delivered(n, cuts, sheet, lab):
    """What is still missing at the end assets for a pair that passed. Empty means done."""
    row, miss = sheet[int(n)], []
    links = {"16x9": DRIVE_ID.findall(row[10]), "9x16": DRIVE_ID.findall(row[12])}
    for s in SHAPES:
        want = md5(cuts[s]["file"])
        if not any(drive_md5(i) == want for i in links[s]):
            miss.append(f"{s} link in the Email Queue row is not this file")
        e = [x for x in lab if x.get("fileHash") == want]
        if not e:
            miss.append(f"{s} not on the Video Lab")
        elif e[0].get("pendingPost"):
            miss.append(f"{s} not posted in the thread")
    if re.search(r"do not send|held at final", row[12], re.I):
        miss.append("Email Queue row still says held")
    return miss


def review_of(d, n, cut):
    """The review copy of these exact bytes that was posted to them, or None."""
    m = md5(cut["file"])
    return next((x for x in reversed(d.get("reviews", {}).get(n, [])) if x["md5"] == m), None)


def accepted(d, n, cut):
    """A failed cut is final only when they have said that every single thing it fails is fine."""
    rec = cut and cut["state"] == "failed" and review_of(d, n, cut)
    return bool(rec and rec["items"] and all(i.get("decision") in d.get("decisions", {}) and
                                             d["decisions"][i["decision"]]["verdict"] == "fine" for i in rec["items"]))


def survey(live=True):
    d, procs = load(), ps()
    sheet, lab = (sheet_rows(), lab_entries()) if live else (None, None)
    out = {}
    for n, row in d["rows"].items():
        cuts = {s: newest(row, s) for s in SHAPES}
        r = {"send": row["send"], "title": row["title"], "proj": row["proj"], "owner": owner(n, d, procs),
             "making": making(row, procs), "cuts": cuts}
        passed = all(c and (c["state"] == "passed" or accepted(d, n, c)) for c in cuts.values())
        r["missing"] = (delivered(n, cuts, sheet, lab) if live else ["not looked"]) if passed else []
        r["stage"] = ("done" if passed and not r["missing"] else "to deliver" if passed else "to build")
        failed = [c for c in cuts.values() if c and c["state"] == "failed"]
        if not passed and failed and not r["making"]:
            r["stage"] = "to review" if any(not review_of(d, n, c) for c in failed) else "they have the review copy"
        out[n] = r
    return out


def codex_wait():
    """Why Astra cannot run now, or None. The subscription guard decides; a guard that cannot answer means wait."""
    try:
        home = subprocess.run([sys.executable, VAULT + "/x_System/Assistant/router/route.py", "worker-order", "--codex-home",
                               "--job", "yourco-feature-video-build"], capture_output=True, text=True, timeout=60).stdout.strip()
        s = json.loads(subprocess.run([sys.executable, VAULT + "/x_System/Assistant/scripts/codex_allowance.py", "status"],
                                      env={**os.environ, "CODEX_HOME": home}, capture_output=True, text=True, timeout=90).stdout)
        if not home or not s.get("windows"):
            return "the ChatGPT plan's allowance could not be read"
        used = max(w.get("used_percent") or 0 for w in s["windows"])
        if s.get("blocked") or used >= CODEX_STOP_PCT:
            back = s.get("blocked_until") or max(w["resets_at"] for w in s["windows"] if (w.get("used_percent") or 0) == used)
            return f"Astra's weekly allowance is {used:.0f}% used, it resets {back}"
    except Exception as e:  # noqa: BLE001
        return f"the ChatGPT plan's allowance could not be read: {type(e).__name__}"
    return None


def lane(rows):
    # Claude delivers in the daytime, because a delivery posts in their thread. Astra keeps building at night.
    if 7 <= time.localtime().tm_hour < 23 and any(r["stage"] in ("to deliver", "to review") and not r["making"] and not (r["owner"] or "").startswith("gemini") for r in rows.values()):
        return "claude"
    return ("wait: " + w) if (w := codex_wait()) else "codex"


def show(rows):
    for n, r in rows.items():
        print(f"row {n}  sends {r['send']}  {r['stage'].upper()}  owner: {r['owner'] or 'free'}"
              + (f"  now rendering or checking: {', '.join(r['making'])}" if r["making"] else ""))
        print(f"  {r['title']}  [videos/{r['proj']}]")
        for s, c in r["cuts"].items():
            print(f"  {s}: " + (f"{c['rev']} {c['state']}" + (f" ({', '.join(c['failing'])})" if c["failing"] else "") if c else "no master yet"))
        for m in r["missing"]:
            print(f"  missing: {m}")
    done = sum(r["stage"] == "done" for r in rows.values())
    print(f"{done} of {len(rows)} rows done")
    for p, h in load().get("holds", {}).items():
        print(f"ON HOLD  videos/{p}  since {h['when']}: {h['why']}")
    for k, x in load().get("decisions", {}).items():
        print(f"DECISION {k}  {x['gate']}, {'does not matter, never raise it again' if x['verdict'] == 'fine' else 'matters, always fix it'}: {x['what']}")


def claim(n, by):
    with edit() as d:
        o = owner(n, d, ps())
        if o and o != by:
            sys.exit(f"row {n} belongs to {o}. Take another row.")
        d["rows"][n]["started_by"] = None  # the Gemini worker's hold must not come back with our first render
        d["claims"][n] = {"by": by, "at": time.time(), "when": time.strftime("%Y-%m-%d %H:%M ET")}
    # the Gemini workers do not read this record, but they do list this folder before they render
    base = f"{MASTERS}/{d['rows'][n]['proj']}"
    os.makedirs(base, exist_ok=True)
    with open(base + "/TAKEN-BY-ASTRA-LOOP.txt", "w") as f:
        f.write(f"Row {n} belongs to the 30-minute Astra loop since {time.strftime('%Y-%m-%d %H:%M')} ET. Do not render or edit it.\n"
                f"Who owns each row: python3 {os.path.abspath(__file__)} status\n")
    print(f"row {n} is yours for {CLAIM_HOURS} hours: videos/{load()['rows'][n]['proj']} and its -vertical twin")


def hold(proj, why):
    """why=None lifts it. HOLD.txt is for workers that never read this record; the render gate enforces it for all."""
    with edit() as d:
        holds = d.setdefault("holds", {})
        if why:
            holds[proj] = {"why": why, "when": time.strftime("%Y-%m-%d %H:%M ET")}
        elif not holds.pop(proj, None):
            sys.exit(f"{proj} is not on hold")
    for folder in (f"{VAULT}/videos/{proj}", f"{VAULT}/videos/{proj}-vertical", f"{MASTERS}/{proj}"):
        f = folder + "/HOLD.txt"
        if why and os.path.isdir(folder):
            with open(f, "w") as out:
                out.write(f"ON HOLD since {time.strftime('%Y-%m-%d %H:%M')} ET. Do not render, deliver or resume work on this video.\n{why}\n")
        elif not why and os.path.exists(f):
            os.remove(f)
    print(f"{proj} {'on hold' if why else 'hold lifted'}")


def release(n, by):
    with edit() as d:
        if (d["claims"].get(n) or {}).get("by") != by:
            sys.exit(f"row {n} is not claimed by {by}")
        del d["claims"][n]
    print(f"row {n} released")


def rescript(n, by):
    """New words first, then the scenes: the voice timing they are drawn to comes from here. The takes are already cached."""
    d = load()
    if owner(n, d, ps()) != by:
        sys.exit(f"claim row {n} first")
    wide = f"{VAULT}/videos/{d['rows'][n]['proj']}"
    new = json.load(open(wide + "/NEW-SCRIPT.json"))["segments"]
    for proj in (wide, wide + "-vertical"):
        f = proj + "/src/vo.json"
        cfg = json.load(open(f))
        first = {k: v for k, v in cfg["segments"][0].items() if k == "at"}
        cfg["segments"] = [{**x, **(first if i == 0 else {})} for i, x in enumerate(new)]
        with open(f, "w") as out:
            json.dump(cfg, out, indent=1, ensure_ascii=False)
        p = subprocess.run([PY, VAULT + "/videos/yourco-bakeoff-shared/tts.py", proj], cwd=VAULT, capture_output=True, text=True, timeout=600)
        if p.returncode:
            sys.exit(f"voice failed: {(p.stderr or p.stdout)[-600:]}")
    print(p.stdout)
    from feature_revision_cues import missing
    for name, line, anchor in missing(wide):
        print(f"  src/{name}:{line}  {anchor} has no match in the revised narration")
    print("Now, by hand: redraw the value (why) and where scenes, and every label or cue() that used an old word, in src/scenes.js and "
          "src/audio.json. Update `lines` in BEFORE-AFTER.json and `steps` in SURFACES.json to the new sentences. Then run check.")


def check(n, by=None):
    """The wide src/scenes.js is the one source: the vertical twin gets a copy and builds its own layout from it."""
    row = load()["rows"][n]
    o = owner(n, load(), ps())
    if o != by:
        sys.exit(f"claim row {n} first" if not o else f"row {n} belongs to {o}")
    wide = f"{VAULT}/videos/{row['proj']}"
    shutil.copyfile(wide + "/src/scenes.js", wide + "-vertical/src/scenes.js")
    surface = ["--surface", "slack"] if row["proj"] == "yourco-feat-slack-app-in-slack" else []
    p = subprocess.run([PY, VAULT + "/videos/yourco-studio-shared/ui-examples/assemble-pure-ui.py", wide, *surface, "--build"], cwd=VAULT,
                       capture_output=True, text=True, timeout=600)
    if p.returncode:
        sys.exit(f"assemble failed: {(p.stderr or p.stdout)[-1500:]}")
    bad = 0
    for proj in (wide, wide + "-vertical"):
        for c in PRE_RENDER + (["vertical_layout_lint"] if proj.endswith("-vertical") else []):
            p = subprocess.run([PY, f"{HERE}/{c}.py", proj], cwd=VAULT, capture_output=True, text=True, timeout=900)
            bad += bool(p.returncode)
            print(("PASS " if not p.returncode else "FAIL ") + os.path.basename(proj), c)
            if p.returncode:
                print("   " + "\n   ".join((p.stdout + p.stderr).strip().splitlines()[-20:]))
    print("ready to render" if not bad else f"{bad} checks failed. Fix what you can this run, then make it anyway: they want to see it, and "
          "the final check lists what still fails. Only a line or screen that breaks one of their two rules has to be fixed first")
    return 1 if bad else 0


def make(n, shape, by):
    d, procs = load(), ps()
    row = d["rows"][n]
    if (d["claims"].get(n) or {}).get("by") != by or owner(n, d, procs) != by:
        sys.exit(f"claim row {n} first")
    busy = making(row, procs)
    shapes = [s for s in ([shape] if shape else SHAPES) if s not in busy]
    if not shapes:
        sys.exit(f"row {n} is already rendering or being checked: {busy}")
    for s in shapes:
        issue = revision_issue(row, s)
        if issue:
            sys.exit(f"row {n} {s}: {issue}")
    if procs.count("feature_video_make.sh") + len(shapes) > MAX_MAKING:
        sys.exit("the render line is full. Work on a row's source now and make it next run")
    base = f"{MASTERS}/{row['proj']}"
    revs = [int(m[1]) for p in glob.glob(base + "/r*") if (m := re.fullmatch(r"r(\d+)", os.path.basename(p)))]
    out = f"{base}/r{max(revs or [0]) + 1}"
    os.makedirs(out)
    name = row["title"].replace(":", " -").replace("?", "")
    for s in shapes:
        proj = row["proj"] + ("-vertical" if s == "9x16" else "")
        with open(f"{out}/make-{s}.log", "w") as log:
            subprocess.Popen(["/bin/bash", HERE + "/feature_video_make.sh", proj, out, s, f"{name} - {s}.mp4"],
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        print(f"started {proj} -> {out}/make-{s}.log")


def recheck(n, shape, by):
    d = load()
    row = d["rows"][n]
    if owner(n, d, ps()) != by:
        sys.exit(f"claim row {n} first")
    for s in [shape] if shape else SHAPES:
        c = newest(row, s)
        if not c or s in making(row, ps()):
            sys.exit(f"{s}: no master, or it is being checked now")
        out, proj = os.path.dirname(c["file"]), row["proj"] + ("-vertical" if s == "9x16" else "")
        with open(f"{out}/recheck-{s}.log", "w") as log:
            subprocess.Popen(["/bin/bash", HERE + "/feature_video_make.sh", proj, out, s, os.path.basename(c["file"]), "check"],
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
        print(f"checking {c['file']} -> {out}/recheck-{s}.log")


SECRET = re.compile(r"sk-[\w-]{20,}|gh[pousr]_\w{30,}|xox[abprs]-[\w-]{20,}|AKIA[0-9A-Z]{16}|AIza[\w-]{35}|eyJ[\w-]{20,}\.[\w-]{20,}")
WHEN = re.compile(r"^(\d:\d\d( to \d:\d\d)?|whole video)$")


def short_name(row):
    name = row["title"].split(":")[-1].replace("(pure UI)", "").strip()
    return name[0].upper() + name[1:]


def review(n, notes_file):
    """notes: {"private_data": "none", "looked": "which frames", "16x9": [{"gate", "at": "0:12", "see", "fix": true, "decision": "D1"}], "9x16": []}
    One line or more for every check that failed, written after looking at the frames at that second."""
    if os.environ.get("CODEX_HOME"):
        sys.exit("a review copy posts in their thread, so it runs on Claude. The next run does it.")
    d, notes, row = load(), json.load(open(notes_file)), load()["rows"][n]
    r = survey(live=False)[n]
    if r["stage"] != "to review":
        sys.exit(f"row {n} is {r['stage']}" + (f", still working on {r['making']}" if r["making"] else ""))
    if notes.get("private_data") != "none" or not notes.get("looked"):
        sys.exit("Do not post it. Look at the frames first. A real customer's data, a key or a password in the picture is told to them in words, never posted")
    names, parts, files, recs = {"16x9": "Wide", "9x16": "Vertical"}, [], [], []
    for s in SHAPES:
        c = r["cuts"][s]
        if not c or c["state"] not in ("passed", "failed"):
            parts.append(f"**{names[s]}:** not ready yet.")
            continue
        page = f"{VAULT}/videos/{row['proj']}{'-vertical' if s == '9x16' else ''}/index.html"
        if SECRET.search(open(page, encoding="utf-8").read()):
            sys.exit(f"{page} holds something shaped like a real key. Check it before anything is posted")
        if not c.get("copy") or not os.path.exists(c["copy"]):
            sys.exit(f"{s} has no stamped Discord copy: run recheck")
        items, gate = notes.get(s) or [], json.load(open(c["file"] + ".gate.json"))
        need = set(c["failing"]) | ({"geometry"} if gate.get("errors") and not c["failing"] else set())
        skipped = [g["gate"] for g in gate["gates"] if g.get("skipped_fail_fast")]
        if skipped:
            sys.exit(f"{s}: {', '.join(skipped)} did not run. Run recheck {n} --shape {s}, so they get the full list once")
        if need - {i.get("gate") for i in items} or {i.get("gate") for i in items} - need:
            sys.exit(f"{s}: write one line for each failed check and no others: {sorted(need)}")
        for i in items:
            if not WHEN.match(i.get("at", "")) or not i.get("see") or not isinstance(i.get("fix"), bool):
                sys.exit(f"{s}: each line needs at (0:12, 0:12 to 0:15 or whole video), see (what they see, plain words) and fix (true or false): {i}")
            if i.get("decision"):
                x = d.get("decisions", {}).get(i["decision"])
                if not x or x["gate"] != i["gate"]:
                    sys.exit(f"{s}: {i['decision']} is not their decision on {i['gate']}")
        show_him = [i for i in items if d.get("decisions", {}).get(i.get("decision"), {}).get("verdict") != "fine"]
        parts.append(f"**{names[s]}:** " + ("passed every check." if not items else "nothing new fails." if not show_him else "what fails:\n" + "\n".join(
            f"- {i['at'].capitalize()}: {i['see'].rstrip('.')}. {'I am fixing this.' if i['fix'] else 'I would leave it.'}" for i in show_him)))
        files.append(c["copy"])
        recs.append({"shape": s, "rev": c["rev"], "file": c["file"], "md5": md5(c["file"]), "items": items})
    day = time.strftime("%b %-d", time.strptime(row["send"], "%Y-%m-%d"))
    text = (f"Review copy, not final yet: {short_name(row)}, the {day} video.\n\n" + "\n\n".join(parts) +
            "\n\nTell me which of these do not matter to you, and I stop raising them on every video.")
    p = subprocess.run([PY, SEND, "--channel-id", THREAD, "--message", text, "--files", ",".join(files)], cwd=VAULT,
                       capture_output=True, text=True, timeout=900)
    print(p.stdout[-1500:])
    if p.returncode:
        sys.exit(f"Discord post failed: {p.stderr[-900:]}")
    mid = re.findall(r"id: (\d{17,20})", p.stdout)
    link = f"https://discord.com/channels/100000000004640619/{THREAD}/" + (mid[-1] if mid else "")
    with edit() as d:
        for x in recs:
            d.setdefault("reviews", {}).setdefault(n, []).append({**x, "posted": time.strftime("%Y-%m-%d %H:%M ET"), "link": link})
    print("review copy posted", link)


def decide(a):
    if a.verdict == "fine" and not re.match(r"https://discord\.com/channels/", a.link):
        sys.exit("a failure stops mattering only on their own words, with the link to their message")
    with edit() as d:
        ds = d.setdefault("decisions", {})
        k = f"D{len(ds) + 1}"
        ds[k] = {"gate": a.gate, "verdict": a.verdict, "what": a.what, "words": a.words, "link": a.link, "row": a.row,
                 "when": time.strftime("%Y-%m-%d %H:%M ET")}
        hit = 0
        for x in d.get("reviews", {}).get(a.row, [])[-2:]:
            for i in x["items"]:
                if i["gate"] == a.gate and (not a.at or i["at"] == a.at):
                    i["decision"], hit = k, hit + 1
    print(f"{k} recorded, on {hit} line(s) of row {a.row}'s review copy. On later videos put \"decision\": \"{k}\" on the same kind of failure")


def lab_same_file(f, url, how, model, desc, length, qa="Passed", findings=()):
    """A Drive file replaced in place keeps its one Video Lab card: bring that card up to date. False when it has none."""
    d = json.load(open(LAB))
    e = next((x for x in d["videos"] if x.get("fileHash") == md5(f) or x.get("driveId") == DRIVE_ID.search(url)[1]), None)
    if not e:
        return False
    if e.get("fileHash") != md5(f):
        e.update(description=desc, length=length, fileHash=md5(f), qaStatus=qa, how=how, model=model, pendingPost=True, date=time.strftime("%Y-%m-%d"), time=time.strftime("%H:%M"))
        e.pop("qaFindings", None)
        if findings:
            e["qaFindings"] = list(findings)
        d["videos"].sort(key=lambda v: (v["date"], v["time"]), reverse=True)
        with open(LAB, "w") as out:
            json.dump(d, out, indent=2, ensure_ascii=False)
            out.write("\n")
        subprocess.run([PY, HERE + "/make_video_lab_thumb.py", e["driveId"], "--local", f], cwd=VAULT, timeout=300)
    with open(f + ".videolab.json", "w") as m:
        json.dump({"title": e["title"], "driveId": e["driveId"], "private": False, "qaStatus": qa, "fileHash": md5(f),
                   "pendingPost": bool(e.get("pendingPost"))}, m, indent=2)
    return True


def deliver(n):
    if os.environ.get("CODEX_HOME"):
        sys.exit("delivery writes to shared sheets and the public Video Lab, so it runs on Claude. The next run does it.")
    r = survey()[n]
    if r["stage"] != "to deliver":
        sys.exit(f"row {n} is {r['stage']}")
    if (r["owner"] or "").startswith("gemini"):
        sys.exit(f"row {n}: {r['owner']} is still delivering it")
    row = load()["rows"][n]
    if not row.get("desc"):
        sys.exit(f"row {n} has no description for the Videos tab: add desc in {DATA}")
    clean = {s: c["state"] == "passed" for s, c in r["cuts"].items()}
    verdict = {s: "Passed every final check." if ok else "Owner accepted what the final check still flags: " + ", ".join(r["cuts"][s]["failing"]) + "."
               for s, ok in clean.items()}
    old = sheet_rows()[int(n)]
    up, secs, reused = {}, {}, 0
    for s, cell in (("16x9", old[10]), ("9x16", old[12])):
        f, copy = r["cuts"][s]["file"], r["cuts"][s].get("copy")
        if not copy or not os.path.exists(copy):
            sys.exit(f"{s} has no stamped Discord copy: run stamp_discord_copy.py")
        secs[s] = round(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f],
                                             capture_output=True, text=True).stdout))
        same = [i for i in DRIVE_ID.findall(cell) if drive_md5(i) == md5(f)]
        if same:  # the row already links to these exact bytes: keep their link
            up[s], reused = f"https://drive.google.com/file/d/{same[0]}/view", reused + 1
            continue
        p = subprocess.run([PY, HERE + "/feature_video_upload.py", f, FOLDER], cwd=VAULT, capture_output=True, text=True, timeout=1200)
        if p.returncode:
            sys.exit(f"Drive upload failed: {p.stderr[-600:]}")
        up[s] = json.loads(p.stdout.strip().splitlines()[-1])["url"]
    length = "%d:%02d" % divmod(secs["16x9"], 60)

    # Email Queue: the file, its link, the seconds in the button and the vertical link. The rest of their note stays.
    note = re.sub(r"Held at final QA[^.]*\.\s*", "", old[12])
    note = re.sub(r"Do not send[^.]*\.\s*", "", note)
    vert = [m[0] for m in re.finditer(r"https://drive\.google\.com/file/d/[\w-]+/view", note)]
    note = note.replace(vert[0], up["9x16"]) if len(vert) == 1 else (
        f"Short intro framing the feature, embed the video, link to book a demo. 9:16 for socials: {up['9x16']}")
    cta = re.sub(r"\b\d+ second\b", f"{secs['16x9']} second", old[11]) or f"Watch the {secs['16x9']} second demo"
    new = [os.path.basename(r["cuts"]["16x9"]["file"]), up["16x9"], cta, note]
    rng = f"Email Queue!J{n}:M{n}"
    if reused < 2 or note != old[12]:
        gws(["sheets", "spreadsheets", "values", "update", "--params", json.dumps(
            {"spreadsheetId": QUEUE_SHEET, "range": rng, "valueInputOption": "RAW"}), "--json", json.dumps({"values": [new]})])
        if cells(QUEUE_SHEET, rng)[0] != new:
            sys.exit("Email Queue row did not read back as written")
        print("Email Queue row", n, new)

    # Videos tab: rewrite the row that already has this Drive link, otherwise add one.
    have = cells(VIDEOS_SHEET, "Videos!A1:M")
    if have[0][0] != "Title" or have[0][4] != "Drive link" or have[0][10] != "File name":
        sys.exit(f"Videos columns moved: {have[0]}")
    for s, ratio, tail in (("16x9", "16:9", ""), ("9x16", "9:16", " (Vertical)")):
        f = r["cuts"][s]["file"]
        at = [i for i, x in enumerate(have, 1) if len(x) > 4 and x[4] == up[s]]
        if at:
            size = f"{os.path.getsize(f) / 1048576:.1f}"
            for col, val in (("C", length), ("F", row["desc"]), ("L", size), ("M", verdict[s])):
                gws(["sheets", "spreadsheets", "values", "update", "--params", json.dumps(
                    {"spreadsheetId": VIDEOS_SHEET, "range": f"Videos!{col}{at[0]}", "valueInputOption": "RAW"}),
                    "--json", json.dumps({"values": [[val]]})])
            continue
        gws(["sheets", "spreadsheets", "values", "append", "--params", json.dumps(
            {"spreadsheetId": VIDEOS_SHEET, "range": "Videos!A:P", "valueInputOption": "RAW", "insertDataOption": "INSERT_ROWS"}),
            "--json", json.dumps({"values": [[row["title"] + tail, "YourCompany Feature Videos", length, ratio, up[s], row["desc"],
             row["keyword"], "YourCompany", "Yes", f"https://drive.google.com/drive/folders/{FOLDER}", os.path.basename(f),
             f"{os.path.getsize(f) / 1048576:.1f}", verdict[s], "hf-studio-cut", "", ""]]})])
    print("Videos tab ok")

    # Video Lab first, then the post: send_message.py refuses an uncatalogued video, then fills in the message link.
    base_how = row.get("how") or "Pure UI style: the real app window at real size on calm grey, no titles above it."
    model = row.get("model") or "GPT-6.3 Astra in Codex"
    for s, ratio, tail in (("16x9", "16:9", ""), ("9x16", "9:16", " (Vertical)")):
        f, how = r["cuts"][s]["file"], base_how + ("" if verdict[s] in base_how else " " + verdict[s])
        if lab_same_file(f, up[s], how, model, row["desc"], length, "Passed" if clean[s] else "Failed", [] if clean[s] else r["cuts"][s]["failing"]):
            continue
        p = subprocess.run([PY, HERE + "/add_video_lab_entry.py", "--date", time.strftime("%Y-%m-%d"), "--time", time.strftime("%H:%M"),
                            "--title", row["title"] + tail, "--series", "YourCompany Feature Videos", "--length", length, "--aspect", ratio,
                            "--product", "YourCompany", "--drive", up[s], "--description", row["desc"], "--how",
                            how, "--skill", "marketing/create/video", "--recipe", "hf-studio-cut", "--model", model,
                            "--tools", "HyperFrames,ElevenLabs,ffmpeg", "--session-label", "YourCompany feature videos",
                            "--thread-id", THREAD, "--local-master", f] + ([] if clean[s] else ["--allow-failed-qa"]), cwd=VAULT, capture_output=True, text=True, timeout=300)
        if p.returncode:
            sys.exit(f"Video Lab entry failed: {(p.stderr or p.stdout)[-600:]}")
    p = subprocess.run([PY, HERE + "/video_lab_thumb_qa.py"], cwd=VAULT, capture_output=True, text=True, timeout=600)
    if p.returncode:
        sys.exit(f"Video Lab picture check failed, nothing posted: {(p.stdout + p.stderr)[-600:]}")
    repo, paths = LAB.split("/src/")[0], ["src/data/video-lab.json"] + [f"public/images/video-lab/{DRIVE_ID.search(u)[1]}.jpg" for u in up.values()]
    subprocess.run(["git", "add", "--"] + paths, cwd=repo, check=True, timeout=60)
    subprocess.run(["git", "commit", "-m", f"Video Lab: add {row['title']}", "--"] + paths, cwd=repo, timeout=300)  # nothing new is fine
    day = time.strftime("%b %-d", time.strptime(row["send"], "%Y-%m-%d"))
    name = short_name(row)
    redo = row.get("corrected")
    text = (f"The {day} video is {'corrected and finished' if redo else 'finished'} in both shapes: {name}. {redo + ' ' if redo else ''}{'Both passed every final check' if all(clean.values()) else 'You accepted what the checks still flag'}, and the email row now links to them.\n\n"
            f"Full quality: [wide](<{up['16x9']}>), [vertical](<{up['9x16']}>), "
            f"[email row](<https://docs.google.com/spreadsheets/d/{QUEUE_SHEET}/edit#gid=0&range=A{n}>), "
            "[Video Lab](<https://pages.example/your-page/>)")
    p = subprocess.run([PY, SEND, "--channel-id", THREAD, "--message", text, "--files", ",".join(r["cuts"][s]["copy"] for s in SHAPES)],
                       cwd=VAULT, capture_output=True, text=True, timeout=900)
    print(p.stdout[-800:])
    if p.returncode:
        sys.exit(f"Discord post failed: {p.stderr[-600:]}")
    left = survey()[n]["missing"]
    print("DONE" if not left else f"still missing: {left}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").add_argument("--json", action="store_true")
    sub.add_parser("lane")
    for c in ("claim", "release", "rescript", "check", "make", "recheck", "deliver"):
        s = sub.add_parser(c)
        s.add_argument("row")
        if c != "deliver":
            s.add_argument("--by", required=True)
        if c in ("make", "recheck"):
            s.add_argument("--shape", choices=SHAPES)
    for c in ("hold", "unhold"):
        s = sub.add_parser(c)
        s.add_argument("project")
        if c == "hold":
            s.add_argument("--why", required=True)
    s = sub.add_parser("review")
    s.add_argument("row")
    s.add_argument("--notes", required=True)
    s = sub.add_parser("decide")
    s.add_argument("gate")
    s.add_argument("--verdict", choices=("fine", "fix"), required=True)
    s.add_argument("--at", help="only the line at this second, as posted")
    for k in ("row", "what", "words", "link"):
        s.add_argument("--" + k, required=True)
    a = ap.parse_args()
    if a.cmd in ("hold", "unhold"):
        return hold(a.project, a.why if a.cmd == "hold" else None)
    if a.cmd in ("claim", "release", "rescript", "check", "make", "recheck", "review", "decide", "deliver") and a.row not in load()["rows"]:
        sys.exit(f"no row {a.row}")
    if a.cmd == "status":
        rows = survey()
        print(json.dumps(rows, indent=1)) if a.json else show(rows)
    elif a.cmd == "lane":
        print(lane(survey()))
    elif a.cmd == "claim":
        claim(a.row, a.by)
    elif a.cmd == "release":
        release(a.row, a.by)
    elif a.cmd == "rescript":
        rescript(a.row, a.by)
    elif a.cmd == "check":
        sys.exit(check(a.row, a.by))
    elif a.cmd == "make":
        make(a.row, a.shape, a.by)
    elif a.cmd == "recheck":
        recheck(a.row, a.shape, a.by)
    elif a.cmd == "review":
        review(a.row, a.notes)
    elif a.cmd == "decide":
        decide(a)
    else:
        deliver(a.row)


if __name__ == "__main__":
    main()
