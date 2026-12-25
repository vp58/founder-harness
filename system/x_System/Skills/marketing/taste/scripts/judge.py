#!/usr/bin/env python3
"""Blind pairwise AI judges for the taste system. Pre-filter only.

The judges never pick the winner and never change a tier. They only:
  - sort more than three candidates down to the three Owner sees (prefilter)
  - get scored against Owner's own calibration picks (calibrate)

Each pair is judged in BOTH orders. If the two orders disagree, it is a tie.
Judges see only the two images, the brief and the property. Never the
technique names. Runs on the subscription logins (claude -p, codex exec),
never an API key.

Usage
  judge.py pair A.png B.png --brief "..." [--property your-product]
  judge.py prefilter img1 img2 img3 img4 ... --keep 3 --brief "..."
  judge.py calibrate [--limit 10]    # judge Owner's calibration pairs, record agreement
  judge.py bar STILL.png --medium video [--against OLD.png] [--n 4]
                                     # blind check of one candidate against outside work
"""
import argparse, datetime as dt, json, os, random, re, subprocess, sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VT = os.path.expanduser("~/Websites/owner-pages/public")
JUDGE_LOG = os.path.join(HERE, "data/judge.jsonl")
PROMPT_VERSION = "pair-v1"
PROMPT = (
    "You are a blind design judge. Compare two finished creative assets made for the same brief. "
    "Judge coherence and originality first, then craft, then fit to the brand and the brief. "
    "Ignore which one is shown first. Brief: {brief}. Property: {prop}. "
    "Image 1 is at {a}. Image 2 is at {b}. Read both images. "
    "Answer with exactly one token on the last line: 1, 2 or TIE."
)


def cfg():
    return json.load(open(os.path.join(HERE, "config.json")))


def _router_claude_model():
    router = os.path.abspath(os.path.join(HERE, "../../../Assistant/router/route.py"))
    if os.path.exists(router):
        try:
            r = subprocess.run(
                [sys.executable, router, "model-for", "--launcher", "claude",
                 "--task-type", "video", "--job", "taste-system-weekly"],
                capture_output=True, text=True, timeout=15,
            )
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout.strip().splitlines()[0].strip()
        except Exception:
            pass
    return None


def ask_claude(a, b, brief, prop):
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    model = _router_claude_model()
    cmd = ["python3", "__HARNESS_HOME__/x_System/Assistant/router/legacy_worker.py",
           "claude", "judge", "-p", "--allowedTools", "Read", "--output-format", "text"]
    if model:
        cmd[5:5] = ["--model", model]
    r = subprocess.run(cmd, input=PROMPT.format(brief=brief, prop=prop, a=a, b=b),
                       capture_output=True, text=True, timeout=300, env=env)
    return parse(r.stdout)


def ask_codex(a, b, brief, prop):
    env = {k: v for k, v in os.environ.items() if k != "OPENAI_API_KEY"}
    r = subprocess.run(["__HARNESS_HOME__/x_System/Assistant/scripts/agents/codex-worker-exec.sh", "exec", "--sandbox", "read-only", "-i", a, "-i", b, "-"],
                       input=PROMPT.format(brief=brief, prop=prop, a="the first attached image", b="the second attached image"),
                       capture_output=True, text=True, timeout=400, env=env)
    return parse(r.stdout)


def parse(out):
    lines = [l.strip().upper() for l in (out or "").strip().splitlines() if l.strip()]
    if not lines:
        return None
    m = re.search(r"\b(1|2|TIE)\b", lines[-1])
    return m.group(1) if m else None


def judge_pair(a, b, brief="", prop="none", families=None):
    """Return 'A', 'B' or 'TIE'. Both orders, every family must agree; fail over to codex if claude returns no vote."""
    families = list(families) if families else (["claude", "codex"] if cfg()["judges"].get("use_codex") else ["claude"])
    votes = []
    for fam in families:
        fn = ask_claude if fam == "claude" else ask_codex
        try:
            first = fn(a, b, brief, prop)
            second = fn(b, a, brief, prop)
        except Exception as e:
            votes.append({"family": fam, "error": str(e)[:200]})
            continue
        if first is None and second is None:
            votes.append({"family": fam, "error": "no verdict returned"})
            continue
        v1 = {"1": "A", "2": "B"}.get(first, "TIE")
        v2 = {"1": "B", "2": "A"}.get(second, "TIE")
        votes.append({"family": fam, "orders": [first, second], "vote": v1 if v1 == v2 else "TIE"})
    if not any("vote" in v for v in votes) and "codex" not in families and cfg()["judges"].get("use_codex"):
        try:
            first = ask_codex(a, b, brief, prop)
            second = ask_codex(b, a, brief, prop)
            if first is not None or second is not None:
                v1 = {"1": "A", "2": "B"}.get(first, "TIE")
                v2 = {"1": "B", "2": "A"}.get(second, "TIE")
                votes.append({"family": "codex", "orders": [first, second], "vote": v1 if v1 == v2 else "TIE", "fallback": True})
        except Exception as e:
            votes.append({"family": "codex", "error": str(e)[:200], "fallback": True})
    real = [v["vote"] for v in votes if "vote" in v]
    verdict = real[0] if real and all(v == real[0] for v in real) else "TIE"
    return verdict, votes


def log(row):
    with open(JUDGE_LOG, "a") as f:
        f.write(json.dumps(row) + "\n")


def cmd_pair(a):
    v, votes = judge_pair(a.a, a.b, a.brief, a.property)
    print(json.dumps({"verdict": v, "votes": votes}, indent=1))


def cmd_prefilter(a):
    """Round robin on the candidates, keep the top --keep. One time in five (config),
    swap a judge-rejected candidate in, unlabeled, so Owner audits the judges."""
    imgs = a.images
    wins = {i: 0.0 for i in imgs}
    for i in range(len(imgs)):
        for j in range(i + 1, len(imgs)):
            v, _ = judge_pair(imgs[i], imgs[j], a.brief, a.property)
            if v == "A":
                wins[imgs[i]] += 1
            elif v == "B":
                wins[imgs[j]] += 1
            else:
                wins[imgs[i]] += .5
                wins[imgs[j]] += .5
    ranked = sorted(imgs, key=lambda x: -wins[x])
    keep, rejected = ranked[:a.keep], ranked[a.keep:]
    audit = None
    if rejected and random.random() < cfg()["judges"]["audit_reject_share"]:
        audit = random.choice(rejected)
        keep[-1] = audit
    log({"ts": dt.datetime.now().isoformat(timespec="seconds"), "kind": "prefilter", "prompt": PROMPT_VERSION,
         "ranked": ranked, "shown": keep, "audit_reject_shown": audit})
    print(json.dumps({"show": keep, "audit_reject_included": bool(audit), "scores": wins}, indent=1))


VAULT = os.path.abspath(os.path.join(HERE, "../../../.."))
BAR_PROMPT = (
    "You are a blind design judge. Compare two finished creative assets. Judge design quality only: "
    "coherence and originality first, then craft (typography, composition, color, detail). "
    "Ignore subject matter, brand fame, budget and which one is shown first. {brief}"
    "Image 1 is at {a}. Image 2 is at {b}. Read both images. "
    "Answer with exactly one token on the last line: 1, 2 or TIE."
)


def bar_pool(medium):
    """Outside work a candidate is compared with. Never handed to a maker."""
    out = []
    if medium in ("video", "ad"):
        fr = json.load(open(os.path.join(HERE, "references/bar-frames.json")))["frames"]
        out = [(f["id"], os.path.join(VAULT, f["image"])) for f in fr]
    else:
        cat = json.load(open(os.path.join(HERE, "references/catalog.json")))["references"]
        out = [(r["id"], os.path.join(VAULT, r["image"])) for r in cat
               if r.get("pool") == "external" and r.get("status") == "approved" and r.get("medium") == medium and r.get("image")]
    return [(i, p) for i, p in out if os.path.exists(p)]


def cmd_bar(a):
    """The bar check: compare a candidate against an outside quality bar.
    A candidate is compared blind, both orders, with outside best-in-class work, all at one
    size. Optionally also with the past piece it replaces. Returns a result for the caller
    to report honestly. It never decides: Owner's pick, or their "none", is the only verdict."""
    global PROMPT
    from PIL import Image
    import tempfile
    pool = bar_pool(a.medium)
    if not pool:
        sys.exit(f"no outside bar set for {a.medium} yet: add frames to references/bar-frames.json or approved rows to catalog.json")
    random.shuffle(pool)
    pool = pool[:a.n]
    tmp = tempfile.mkdtemp(prefix="taste-bar-")

    def same_size(path, name):
        im = Image.open(path).convert("RGB")
        im.thumbnail((640, 640))
        out = os.path.join(tmp, name + ".jpg")
        im.save(out, quality=85)
        return out

    cand = same_size(a.still, "candidate")
    old_prompt, PROMPT = PROMPT, BAR_PROMPT.replace("{brief}", (a.brief + " ") if a.brief else "")
    res = {"candidate": a.still, "medium": a.medium, "outside": [], "judges_trusted": cfg()["judges"].get("trusted", False)}
    try:
        for rid, path in pool:
            v, votes = judge_pair(cand, same_size(path, rid), "", "none")
            res["outside"].append({"ref": rid, "result": {"A": "win", "B": "loss"}.get(v, "tie")})
        if a.against:
            v, votes = judge_pair(cand, same_size(a.against, "past"), "", "none")
            res["against_past"] = {"A": "new wins", "B": "past wins"}.get(v, "tie")
    finally:
        PROMPT = old_prompt
    w = sum(r["result"] == "win" for r in res["outside"])
    l = sum(r["result"] == "loss" for r in res["outside"])
    res["tally"] = {"wins": w, "ties": len(res["outside"]) - w - l, "losses": l}
    res["bar"] = "below" if l > w or res.get("against_past") == "past wins" else "not below"
    res["note"] = ("Judges are a pre-filter. 'not below' never means good enough: only Owner's pick does. "
                   "'below' means remake once before they see it, then report this result next to the asset.")
    log({"ts": dt.datetime.now().isoformat(timespec="seconds"), "kind": "bar", "prompt": "bar-v1", **res})
    print(json.dumps(res, indent=1))


def cmd_calibrate(a):
    """Judge the calibration pairs Owner already picked, and report agreement."""
    led = [json.loads(l) for l in open(os.path.join(HERE, "data/ledger.jsonl")) if l.strip()]
    cal = [r for r in led if r.get("source") == "calibration" and r.get("outcome") == "win" and not r["pair_id"].endswith("r")]
    done = set()
    if os.path.exists(JUDGE_LOG):
        done = {json.loads(l).get("pair_id") for l in open(JUDGE_LOG) if l.strip()}
    todo = [r for r in cal if r["pair_id"] not in done][:a.limit]
    for r in todo:
        la, rb = (os.path.join(VT, "images/video-lab", f"{x}.jpg") for x in (r["left"], r["right"]))
        v, votes = judge_pair(la, rb, "a short marketing or explainer video, judged from one still", r.get("property") or "none")
        owner = "A" if r["choice"] == "left" else "B"
        log({"ts": dt.datetime.now().isoformat(timespec="seconds"), "kind": "calibration", "prompt": PROMPT_VERSION,
             "pair_id": r["pair_id"], "judge": v, "owner": owner, "agree": v == owner, "votes": votes})
    rows = [json.loads(l) for l in open(JUDGE_LOG) if l.strip()] if os.path.exists(JUDGE_LOG) else []
    calrows = [x for x in rows if x.get("kind") == "calibration"]
    decided = [x for x in calrows if x["judge"] != "TIE"]
    agree = sum(x["agree"] for x in decided)
    n = len(decided)
    trusted = n >= cfg()["judges"]["min_calibration_pairs"] and agree / n >= 0.7 if n else False
    print(json.dumps({"judged": len(calrows), "decided": n, "agree": agree,
                      "agreement": round(agree / n, 2) if n else None, "trusted_to_prefilter": trusted}, indent=1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("pair")
    p.add_argument("a"); p.add_argument("b")
    p.add_argument("--brief", default=""); p.add_argument("--property", default="none")
    p.set_defaults(f=cmd_pair)
    q = sp.add_parser("prefilter")
    q.add_argument("images", nargs="+"); q.add_argument("--keep", type=int, default=3)
    q.add_argument("--brief", default=""); q.add_argument("--property", default="none")
    q.set_defaults(f=cmd_prefilter)
    b = sp.add_parser("bar")
    b.add_argument("still")
    b.add_argument("--medium", required=True, choices=["web", "image", "video", "deck", "ad"])
    b.add_argument("--against", default="", help="the past piece this candidate replaces")
    b.add_argument("--n", type=int, default=4)
    b.add_argument("--brief", default="")
    b.set_defaults(f=cmd_bar)
    c = sp.add_parser("calibrate")
    c.add_argument("--limit", type=int, default=10)
    c.set_defaults(f=cmd_calibrate)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
