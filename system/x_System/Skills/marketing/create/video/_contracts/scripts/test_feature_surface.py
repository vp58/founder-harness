#!/usr/bin/env python3
"""Tests for feature_surface_qa.py: which app a feature video must show, and which app it does show.

Guards against a failure mode where a third-party app video (e.g., Slack) does not read as that app.
Run: python3 test_feature_surface.py            (no model, the viewer is stubbed)
     python3 test_feature_surface.py --judge    (also decides every case in feature-surface-golden.json, twice,
                                                 and shows two real Slack cuts to the viewer)
"""
import contextlib, copy, io, json, os, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import feature_surface_qa as f  # noqa: E402

GOLD = os.path.join(HERE, "..", "feature-surface-golden.json")
SEGS = [{"id": "what", "text": "Tasks now open in Slack."},
        {"id": "how", "text": "Click Post. It shows up in YourCompany too."},
        {"id": "cta", "text": "Ask us about a free AI consultation today."}]
TABLE = {
    "feature": "Comment from Slack", "checked_on": "2026-12-25", "main": "slack",
    "surfaces": [
        {"id": "slack", "name": "Slack", "what_happens_here": "Write a comment",
         "evidence": [{"type": "code", "ref": "repo/file", "quote": "q"}],
         "real_screens": [{"ref": "https://example.com/a.png", "shows": "the task window"}]},
        {"id": "web", "name": "YourCompany web app", "what_happens_here": "The comment shows on the run",
         "evidence": [{"type": "help", "ref": "https://example.com", "quote": "q"}], "real_screens": []}],
    "steps": [{"where": "vo:what", "text": "Tasks now open in Slack.", "surface": "slack"},
              {"where": "vo:how", "text": "Click Post.", "surface": "slack"},
              {"where": "vo:how", "text": "It shows up in YourCompany too.", "surface": "web"},
              {"where": "vo:cta", "text": "Ask us about a free AI consultation today.", "surface": "none"}],
    "switches": [{"from": "slack", "to": "web", "at": "vo:how", "why": "a teammate reads it there"}],
    "scenes": [{"id": "s1", "surface": ["slack"], "from": 0, "to": 5}, {"id": "s2", "surface": ["slack", "web"], "from": 5, "to": 9},
               {"id": "s3", "surface": [], "from": 9, "to": 12}],
    "not_obtained": ["web: no capture of the comment on the run page"]}
PAGE = '<div id="root" data-duration="12"><style>[data-surface="teams"]{}</style><div data-surface="slack"></div>' \
       '<script>w.setAttribute("data-surface", "web")</script></div>'


def _project(table=TABLE, page=PAGE, name="yourco-feat-x", root=None, segs=SEGS):
    d = os.path.join(root or tempfile.mkdtemp(prefix="fsq-test-"), name)
    os.makedirs(os.path.join(d, "src"))
    os.makedirs(os.path.join(d, "assets", "vo"))
    open(os.path.join(d, "index.html"), "w").write(page)
    if segs is None:  # a vertical twin: only its own page
        return d
    json.dump({"segments": segs}, open(os.path.join(d, "src", "vo.json"), "w"))
    json.dump({"vo": {"start": 0.5}}, open(os.path.join(d, "src", "audio.json"), "w"))
    t, timing = 0.0, []
    for s in segs:  # a third of a second a word
        words = [{"w": w, "s": t + i / 3, "e": t + (i + 1) / 3} for i, w in enumerate(s["text"].split())]
        timing.append(dict(s, start=t, end=words[-1]["e"], words=words))
        t = words[-1]["e"]
    json.dump({"segments": timing}, open(os.path.join(d, "assets", "vo", "timing.json"), "w"))
    if table is not None:
        json.dump(table, open(os.path.join(d, "SURFACES.json"), "w"))
    return d


def _with(change):
    t = copy.deepcopy(TABLE)
    change(t)
    return t


def _has(change, text, stage="full"):
    got = f.check(_project(_with(change)), stage)[0]
    assert any(text in x for x in got), (text, got)


def _run(argv, readings=None):
    """main() with a stubbed viewer that gives these readings: {scene id: [app ids]} each."""
    def view(video, order):
        return "frames", [r and ({n: r[sid] for n, (sid, _) in enumerate(order, 1)},
                                 {n: "skipping" for n in range(1, len(order) + 1)}) for r in readings]
    out, real, real_argv = io.StringIO(), f.view, sys.argv
    f.view, sys.argv = view, ["feature_surface_qa.py"] + argv
    try:
        with contextlib.redirect_stdout(out):
            return f.main(), out.getvalue()
    finally:
        f.view, sys.argv = real, real_argv


def test_good_file_passes_every_stage():
    d = _project()
    for stage in ("plan", "script", "full"):
        assert f.check(d, stage)[0] == [], stage


def test_missing_or_broken_file_fails():
    assert "no SURFACES.json" in f.check(_project(None), "plan")[0][0]
    d = _project()
    open(os.path.join(d, "SURFACES.json"), "w").write("{")
    assert "not valid" in f.check(d)[0][0]


def test_plan_needs_main_proof_and_real_screens():
    _has(lambda t: t.update(main=""), "main is empty", "plan")
    _has(lambda t: t.update(main="teams"), "not one of the surfaces", "plan")
    _has(lambda t: t["surfaces"][0].update(evidence=[]), "surface slack has no proof", "plan")
    _has(lambda t: t["surfaces"][0]["evidence"][0].update(type="announcement"), "surface slack has no proof", "plan")
    _has(lambda t: t["surfaces"][0].update(real_screens=[]), "surface slack has no real screen", "plan")
    _has(lambda t: t.update(not_obtained=[]), "surface web has no real screen", "plan")
    _has(lambda t: t["surfaces"][1].update(id="slack"), "listed twice", "plan")


def test_plan_stage_ignores_the_script():
    d = _project(_with(lambda t: [t.pop(k) for k in ("steps", "switches", "scenes")]))
    assert f.check(d, "plan")[0] == []
    assert f.check(d, "script")[0]


def test_every_sentence_is_mapped_word_for_word():
    _has(lambda t: t["steps"].pop(1), "'Click Post.' is not in steps", "script")
    _has(lambda t: t["steps"][1].update(text="Press Post."), "which is not in the script now", "script")
    _has(lambda t: t["steps"][1].update(surface="teams"), "is not declared", "script")
    _has(lambda t: t["steps"].insert(0, t["steps"].pop(1)), "not in the order", "script")


def test_switches_match_the_moves():
    _has(lambda t: t.update(switches=[]), "moves from slack to web at vo:how with no switches entry", "script")
    _has(lambda t: t["switches"][0].update(why=""), "has no why", "script")
    _has(lambda t: t["switches"].append({"from": "web", "to": "slack", "at": "vo:cta", "why": "w"}), "never does", "script")


def test_unused_surface_fails():
    def drop(t):
        t["steps"][2]["surface"], t["switches"] = "slack", []
    _has(drop, "surface web is declared but no sentence happens there", "script")


def test_scenes_cover_the_steps_and_the_video():
    _has(lambda t: t["scenes"][1].update(surface=["slack"]), "no scene shows web")
    _has(lambda t: t["scenes"].pop(), "belongs to no scene")
    _has(lambda t: t["scenes"][1].update({"from": 7}), "5.0 to 7.0 s belongs to no scene")
    _has(lambda t: t["scenes"][0].update(surface=["teams"]), "list of declared ids")


def test_page_marks():
    def got(page):
        return " | ".join(f.check(_project(page=page))[0])
    assert 'no data-surface="web"' in got(PAGE.replace('"web"', '"slack"'))
    assert "marks teams" in got(PAGE.replace("</style>", '</style><i data-surface="teams"></i>'))


def test_vertical_reads_the_base_file_and_its_own_page():
    root = tempfile.mkdtemp(prefix="fsq-test-")
    _project(root=root)
    assert f.check(_project(name="yourco-feat-x-vertical", root=root, segs=None))[0] == []
    root = tempfile.mkdtemp(prefix="fsq-test-")
    _project(root=root)
    assert f.check(_project(name="yourco-feat-x-vertical", root=root, segs=None, page="<p>"))[0]


def test_viewer_verdicts():
    d, good = _project(), {"s1": ["slack"], "s2": ["slack", "web"], "s3": []}
    assert _run([d, "--master", "m.mp4"], [good, good])[0] == 0
    # our own look in place of Slack, an app nobody can place, a missing half, an app on a plain scene
    for sid, apps, words in (("s1", ["web"], "expected slack, viewer 2 saw web"), ("s1", ["unclear"], "saw unclear"),
                             ("s2", ["slack"], "expected slack and web"), ("s3", ["web"], "expected no app")):
        rc, out = _run([d, "--master", "m.mp4"], [good, dict(good, **{sid: apps})])
        assert rc == 1 and words in out and "scene " + sid in out and "skipping" not in out, out
    assert _run([d, "--master", "m.mp4"], [good, None])[0] == 2  # one silent viewer is never a pass


def test_a_plain_close_up_needs_the_app_before_it():
    def fails(*seen, want):
        scenes = [{"id": str(i), "surface": w} for i, w in enumerate(want)]
        return [x[0] for x in f.compare(scenes, [(s["id"], 0) for s in scenes], dict(enumerate(seen, 1)))]
    assert fails(["web"], [], ["unclear"], want=[["web"], [], ["web"]]) == []
    assert fails(["unclear"], ["unclear"], want=[["web"], ["web"]]) == ["0", "1"]
    assert fails(["slack"], ["unclear"], want=[["slack"], ["web"]]) == ["1"]
    assert fails(["slack"], ["unclear"], want=[["slack"], ["slack"]]) == ["1"]
    assert fails(["unclear"], ["slack"], want=[[], []]) == ["1"]
    assert fails(["google-drive-web"], want=[["google-drive"]]) == []


def test_the_named_maker_counts():
    assert f.seen_id({"id": "web", "app": "YourCompany", "company": "YourCompany, Inc."}) == "web"
    assert f.seen_id({"id": "other", "app": "YourCompany", "company": "YourCompany"}) == "web"
    assert f.seen_id({"id": "web", "app": "", "company": "unknown"}) == "web"
    assert f.seen_id({"id": "web", "app": "Notion", "company": "Notion Labs"}) == "notion"
    assert f.seen_id({"id": "other", "app": "Google Drive", "company": "Google"}) == "google-drive"
    assert f.seen_id({"id": "slack", "app": "Slack", "company": "Salesforce"}) == "slack"


def test_other_projects_and_missing_input():
    rc, out = _run([_project(None, name="biz-daily-x")])
    assert rc == 0 and out.startswith("SKIP")
    assert _run([])[0] == 2 and _run(["/nowhere/yourco-feat-gone"])[0] == 2


def test_decide_reads_the_feature_not_the_drawing():
    d = _project()
    json.dump({"feature": "Comment from Slack"}, open(os.path.join(d, "meta.json"), "w"))
    open(os.path.join(d, "CLAIMS.md"), "w").write("# Claims: text from images\nClick Post.\n## Pictures\nDrawn as our own card.\n## Limits\nNone.\n")
    text = f.feature_text(d)
    assert "Click Post." in text and "None." in text and "our own card" not in text and "what_happens_here" not in text


def judge_golden():
    cases = json.load(open(GOLD, encoding="utf-8"))["cases"]
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lambda c: f.decide(c["text"]), cases * 2))
    wrong = []
    for c, g in zip(cases * 2, got):
        e, ids = c["expect"], [s["id"] for s in g["surfaces"]] if g else []
        ok = g and g["main"] == e["main"] and set(e["must"]) <= set(ids) and not set(e["never"]) & set(ids)
        print("  %s %-21s expected main %s with %s | got main %s with %s" % (
            "ok  " if ok else "MISS", c["id"], e["main"], ", ".join(e["must"]), g and g["main"], ", ".join(ids)))
        if not ok:
            wrong.append(c["id"])
    assert not wrong, wrong


def judge_viewer_golden():
    """Two real cuts, both directions. The files are not in git, so this needs the machine that rendered them."""
    for c in json.load(open(GOLD, encoding="utf-8"))["viewer_cases"]:
        video = os.path.expanduser(c["video"])
        assert os.path.exists(video), "not on this machine: " + video
        order = [(str(i), t) for i, t in enumerate(c["seconds"])]
        scenes = [{"id": sid, "surface": c["surface"]} for sid, _ in order]
        for r in f.view(video, order)[1]:
            assert r, "no judge answered"
            wrong = f.compare(scenes, order, r[0])
            print("  %-22s %d of %d frames read as something other than %s" % (c["id"], len(wrong), len(order), c["surface"]))
            assert len(wrong) == (len(order) if c["expect"] == "fail" else 0), (c["id"], wrong)


if __name__ == "__main__":
    bad = 0
    prefixes = ("test_", "judge_") if "--judge" in sys.argv else ("test_",)
    for name, fn in sorted(globals().items()):
        if name.startswith(prefixes) and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                bad += 1
                print("FAIL", name, repr(e))
    sys.exit(1 if bad else 0)
