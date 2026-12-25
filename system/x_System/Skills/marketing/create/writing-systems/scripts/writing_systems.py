#!/usr/bin/env python3
"""Writing systems: the registry, rotation, tag gate and results loop for posts under Owner's name.

Choose a writing system before drafting.
Rotate and test writing systems across daily content.
Show variations using established and newly added systems.
Modeled on the video system (video/registry.json + video_system.py).

Subcommands
  list                                   one line per system: id, status, kind, uses, results
  menu [--channel c] [--system ID]       the writing paths to offer for a channel (Storyworthy always first)
  rotate [--n 5] [--date D] [--save]     pick today's systems (least recently used, mixed authors, one testing/experimental)
  tag --system ID --file F [--channel c] judge that the draft follows the system; PASS writes a receipt for those bytes
  check --file F                         exit 0 if the exact bytes carry a PASS writing-system receipt
  record --system ID --url U --impressions N --engagements N [--date D]   add a live result
  rerank                                 promote / retire proposals from results (never applied on its own);
                                         a system must beat the account base rate of breakout posts, not just the median
  hooks                                  outside hit-rate table for opening lines vs its base rate (winners and losers)
  hookcheck --file F [--channel c]       judge which opening pattern a draft, ad line or spoken hook uses and print its
                                         outside evidence; warns on a below-base opener (advice, never a block)
  intake --id ID --name N --author A --url U --what W --structure "a|b|c" --fits F [--kind structure|hook]
                                         add a newly shared system as experimental

The tag gate is a model judge, not a keyword list. blotato-api/scripts/post.py refuses posts to the owner's personal LinkedIn,
X and Facebook without a PASS receipt here (and the anti-slop receipt).
"""
import argparse, datetime, hashlib, importlib.util, json, math, pathlib, re, statistics, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
REG = ROOT / "registry.json"
RECEIPTS = ROOT / "state" / "receipts"
VOICE_LAB = ROOT.parent.parent / "voice-lab" / "scripts" / "voice_lab.py"
PICKABLE = {"structure", "hook"}


def _vl():
    spec = importlib.util.spec_from_file_location("voice_lab", VOICE_LAB)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def load():
    return json.loads(REG.read_text())


def save(r):
    r["updated"] = datetime.date.today().isoformat()
    REG.write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n")


def sysmap(r):
    return {s["id"]: s for s in r["systems"]}


def text_sha(text):
    t = re.sub(r"\s+", " ", text.replace("\r", "")).strip()
    return hashlib.sha256(t.encode()).hexdigest()


def receipt_ok(text):
    p = RECEIPTS / f"{text_sha(text)}.json"
    if not p.exists():
        return None
    try:
        d = json.loads(p.read_text())
    except Exception:
        return None
    if d.get("verdict") != "PASS":
        return None
    s = sysmap(load()).get(d.get("system"))
    if not s or s.get("status") == "retired" or s.get("kind") not in PICKABLE:
        return None
    return d


def wilson(k, n, z=1.96):
    """95% Wilson interval for k hits out of n."""
    if not n:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    a = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - a) / d, (c + a) / d)


def _binom_tail(k, n, p, upper=True):
    rng = range(k, n + 1) if upper else range(0, k + 1)
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in rng)


def hook_verdict(k, n, base, tests=20):
    """Beat the base rate, not the average post. Bonferroni-adjusted bound for 'above'/'below'."""
    z = 3.02 if tests >= 20 else 1.96  # two-sided 0.05 / 20 tests
    lo, hi = wilson(k, n, z)
    if lo > base:
        return "above"
    if hi < base:
        return "below"
    if _binom_tail(k, n, base, True) < 0.10:
        return "likely_above"
    if _binom_tail(k, n, base, False) < 0.10:
        return "likely_below"
    return "even"


def hook_patterns(r):
    out = []
    for st in r.get("hook_evidence", {}).get("sets", []):
        for pt in st["patterns"]:
            lo, hi = wilson(pt["hits"], pt["n"])
            out.append(dict(pt, set=st["id"], base=st["base_rate"], rate=pt["hits"] / pt["n"], lo=lo, hi=hi,
                            verdict=hook_verdict(pt["hits"], pt["n"], st["base_rate"], len(st["patterns"]))))
    return out


VERDICT_RANK = {"above": 0, "likely_above": 1, "even": 2, "likely_below": 3, "below": 4}


def evidence_lb(r, sid):
    """Best outside lower bound minus base for a system; 0 when unmeasured. Orders rotation only."""
    vals = [p["lo"] - p["base"] for p in hook_patterns(r) if p.get("system") == sid]
    return max(vals) if vals else 0.0


def last_used(r):
    seen = {}
    for h in r.get("history", []):
        for sid in h.get("systems", []):
            seen[sid] = max(seen.get(sid, ""), h["date"])
    return seen


def score(s):
    rates = [x["rate"] for x in s.get("results", []) if x.get("rate") is not None]
    return statistics.median(rates) if rates else None


def cmd_list(a):
    r = load()
    lu = last_used(r)
    for s in r["systems"]:
        sc = score(s)
        print(f'{s["id"]:30} {s["status"]:12} {s["kind"]:9} last={lu.get(s["id"], "never"):10} '
              f'results={len(s.get("results", []))} median_rate={"" if sc is None else round(sc, 4)}  ({s["author"]})')


# Writing paths menu. Include Storyworthy among the available systems.
# Offer writing paths for social posts and long-form articles.
# voice_lab.py voice prints this at the end of every social and
# longform pack, so every writing entry point offers the paths. Systems with "offer": "always" are listed first on
# every writing channel; the rest are the pickable systems that fit the channel.
CHANNEL_MATCH = {
    "linkedin": {"linkedin"}, "x": {"x"}, "facebook": {"facebook", "linkedin"}, "threads": {"threads", "x"},
    "instagram": {"instagram", "linkedin"}, "article": {"x-article", "article"},
    "blog": {"blog", "owner-blog", "x-article"}, "story": {"story"},
}


def menu(channel, r=None):
    r = r or load()
    want = CHANNEL_MATCH.get(channel, {channel}) | {"all"}
    lu = last_used(r)
    rank = {"proven": 0, "testing": 1, "experimental": 2}
    cands = [s for s in r["systems"] if s["kind"] in PICKABLE and s["status"] != "retired"]
    always = [s for s in cands if s.get("offer") == "always"]
    fit = [s for s in cands if s not in always and want & set(s.get("channels", []))]
    fit.sort(key=lambda s: (rank[s["status"]], lu.get(s["id"], "")))
    return always, fit


def menu_text(channel, picked=None):
    always, fit = menu(channel)
    lines = ["=== WRITING PATHS: offer these to Owner before drafting (rule never-write-without-a-writing-system) ===",
             "Name the paths when you start, or label each variation with its path. A path they name wins; otherwise "
             "rotate. Load a path's layer with: voice_lab.py voice --channel " + channel + " --system <id>."]
    if picked:
        lines.append(f"Picked for this piece: {picked}.")
    lines.append("Always offered:")
    for s in always:
        lines.append(f'- {s["id"]}: {s["name"]} ({s["author"]}). Fits: {s.get("fits", "")}')
    if fit:
        lines.append("Also fits this channel:")
        for s in fit:
            lines.append(f'- {s["id"]}: {s["name"]} ({s["author"]}, {s["status"]})')
    return "\n".join(lines)


def cmd_menu(a):
    print(menu_text(a.channel, picked=a.system))


def cmd_rotate(a):
    r = load()
    date = a.date or datetime.date.today().isoformat()
    lu = last_used(r)
    yesterday_lead = None
    prior = [h for h in r.get("history", []) if h["date"] < date]
    if prior:
        yesterday_lead = (prior[-1].get("systems") or [None])[0]
    cands = [s for s in r["systems"] if s["kind"] in PICKABLE and s["status"] != "retired"
             and s["id"] != yesterday_lead]
    rank = {"proven": 0, "testing": 1, "experimental": 2}
    cands.sort(key=lambda s: (lu.get(s["id"], ""), -(score(s) or 0), rank[s["status"]], -evidence_lb(r, s["id"])))
    picked, authors = [], set()
    for s in cands:  # first pass: new authors only
        if len(picked) < a.n and s["author"] not in authors:
            picked.append(s); authors.add(s["author"])
    for s in cands:
        if len(picked) < a.n and s not in picked:
            picked.append(s)
    if not any(s["status"] in ("testing", "experimental") for s in picked):
        extra = next((s for s in cands if s["status"] in ("testing", "experimental") and s not in picked), None)
        if extra:
            picked[-1] = extra
    # Include paths marked "offer": "always" (Storyworthy) in every daily set.
    # Do not lead with the same path on consecutive days.
    for s in [s for s in r["systems"] if s.get("offer") == "always" and s["kind"] in PICKABLE
              and s["status"] != "retired"]:
        if s in picked:
            continue
        if len(picked) >= a.n:
            drop = next((x for x in reversed(picked) if x.get("offer") != "always" and not (
                x["status"] in ("testing", "experimental")
                and sum(y["status"] in ("testing", "experimental") for y in picked) == 1)), None)
            if drop is None:
                continue
            picked.remove(drop)
        picked.insert(0 if s["id"] != yesterday_lead else min(1, len(picked)), s)
    out = [{"id": s["id"], "name": s["name"], "author": s["author"], "status": s["status"],
            "structure": s["structure"], "source": s["source"].get("url", "")} for s in picked]
    if a.save:
        r.setdefault("history", []).append({"date": date, "systems": [s["id"] for s in picked]})
        save(r)
    print(json.dumps({"date": date, "systems": out}, indent=2, ensure_ascii=False))


FIT_PROMPT = """You check whether a social post draft was really written with a named writing system.
Writing system: {name} (from {author}).
What it is: {what}
Structure: {structure}

Draft:
---
{draft}
---
Channel: {channel}. A short X post (280 characters) cannot hold every step: for channel x, judge the opening and the
system's core move only. For every other channel, judge the full structure.
Judge the shape, not the topic. PASS only if a reader who knows this system would recognise it in the draft:
the opening follows the system's opening, and the body follows its structure in substance. A generic post with
a borrowed first line only is a FAIL.
Also name the opening-line pattern from this list that the draft's first line uses, or "none":
{patterns}
Reply with JSON only: {{"verdict": "PASS" or "FAIL", "reason": "one sentence", "opener": "pattern id or none"}}"""


HOOK_PROMPT = """Which opening-line pattern does this text's first line or first spoken sentence use?
Judge the move, not the exact words: "Most teams think they need more staff. They need fewer handoffs." is the
lack-x-lack-y pattern even without the word "lack". A pain question is not "the one question" pattern.
Patterns:
{patterns}

Text:
---
{draft}
---
Reply with JSON only: {{"opener": "pattern id or none", "reason": "one sentence"}}"""


def _pattern_menu(r):
    return "\n".join(f'- {p["id"]}: {p["opener"]}' for p in hook_patterns(r))


def opener_report(r, pid):
    """Evidence line for a judged opener; warn only when outside data says it loses to the base rate."""
    p = next((x for x in hook_patterns(r) if x["id"] == pid), None)
    if not p:
        return {"opener": pid or "none", "verdict": "unmeasured", "warn": False,
                "note": "No outside hit rate for this opener. Our own results decide."}
    warn = p["verdict"] in ("below", "likely_below")
    note = (f'{p["opener"]}: {p["hits"]}/{p["n"]} = {p["rate"]:.0%} vs base {p["base"]:.0%} ({p["verdict"]}, set {p["set"]}).')
    if warn:
        note += " Opens below the base rate in outside data; prefer an above-base opener unless it is Owner's own line."
    return {"opener": pid, "verdict": p["verdict"], "warn": warn, "system": p.get("system"), "note": note}


def cmd_tag(a):
    r = load()
    s = sysmap(r).get(a.system)
    if not s:
        sys.exit(f"BLOCKED: unknown writing system {a.system!r}. Run list, or intake it first.")
    if s["kind"] not in PICKABLE:
        sys.exit(f"BLOCKED: {a.system} is a {s['kind']}, not a writing system for a draft.")
    if s["status"] == "retired":
        sys.exit(f"BLOCKED: {a.system} is retired.")
    draft = pathlib.Path(a.file).read_text()
    vl = _vl()
    out = vl.parse_json(vl.run_claude(FIT_PROMPT.format(name=s["name"], author=s["author"], what=s["what"],
                                                        structure=" / ".join(s["structure"]), draft=draft,
                                                        channel=a.channel, patterns=_pattern_menu(r)), job="writing-systems"))
    verdict = (out or {}).get("verdict", "FAIL")
    rec = {"system": a.system, "verdict": verdict, "reason": (out or {}).get("reason", ""),
           "hook": opener_report(r, (out or {}).get("opener")),
           "channel": a.channel, "file": a.file, "at": datetime.datetime.now().isoformat(timespec="seconds")}
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    (RECEIPTS / f"{text_sha(draft)}.json").write_text(json.dumps(rec, indent=2) + "\n")
    print(json.dumps(rec))
    sys.exit(0 if verdict == "PASS" else 3)


def cmd_hooks(a):
    r = load()
    for p in sorted(hook_patterns(r), key=lambda x: (VERDICT_RANK[x["verdict"]], -x["rate"])):
        print(f'{p["verdict"]:13} {p["rate"]:5.0%} ({p["hits"]}/{p["n"]}, low {p["lo"]:.0%}) base {p["base"]:.0%}  '
              f'{p["opener"]}  -> {p.get("system") or "not a system"}')


def cmd_hookcheck(a):
    r = load()
    draft = pathlib.Path(a.file).read_text()
    vl = _vl()
    out = vl.parse_json(vl.run_claude(HOOK_PROMPT.format(patterns=_pattern_menu(r), draft=draft), job="writing-systems"))
    rep = opener_report(r, (out or {}).get("opener"))
    rep["reason"] = (out or {}).get("reason", "")
    rep["channel"] = a.channel
    print(json.dumps(rep, ensure_ascii=False))


def cmd_check(a):
    d = receipt_ok(pathlib.Path(a.file).read_text())
    print(json.dumps({"ok": bool(d), "system": (d or {}).get("system")}))
    sys.exit(0 if d else 3)


def cmd_record(a):
    r = load()
    s = sysmap(r).get(a.system)
    if not s:
        sys.exit(f"unknown system {a.system}")
    rate = (a.engagements / a.impressions) if a.impressions else None
    s.setdefault("results", []).append({"date": a.date or datetime.date.today().isoformat(), "url": a.url,
                                         "impressions": a.impressions, "engagements": a.engagements, "rate": rate})
    save(r)
    print(f"recorded {a.system}: rate={rate}")


def breakout_line(allr):
    """Top quarter of our own posts counts as a breakout; base rate is therefore 25 percent."""
    qs = sorted(allr)
    return qs[int(0.75 * (len(qs) - 1))] if qs else None


def rerank_props(r):
    allr = [x["rate"] for s in r["systems"] for x in s.get("results", []) if x.get("rate") is not None]
    if not allr:
        return None
    med = statistics.median(allr)
    line = breakout_line(allr)
    base = sum(1 for x in allr if x > line) / len(allr)
    props = []
    for s in r["systems"]:
        rs = [x["rate"] for x in s.get("results", []) if x.get("rate") is not None]
        hit = (sum(1 for x in rs if x > line) / len(rs)) if rs else 0
        if (s["status"] in ("testing", "experimental") and len(rs) >= 3 and statistics.median(rs) >= med
                and hit > base):
            props.append({"id": s["id"], "to": "proven",
                          "why": f"median {statistics.median(rs):.4f} vs account {med:.4f}; "
                                 f"breakout hit rate {hit:.0%} vs base {base:.0%}"})
        if s["status"] != "retired" and len(rs) >= 3 and statistics.median(rs) < med / 2:
            props.append({"id": s["id"], "to": "retired", "why": f"median {statistics.median(rs):.4f} under half of {med:.4f}"})
    return props


def cmd_rerank(a):
    r = load()
    props = rerank_props(r)
    if props is None:
        print("No live results on file yet. Nothing to rerank.")
        return
    r["proposals"] = props
    save(r)
    print(json.dumps(props, indent=2))


def cmd_intake(a):
    r = load()
    if a.id in sysmap(r):
        sys.exit(f"{a.id} already exists")
    r["systems"].append({"id": a.id, "name": a.name, "author": a.author, "kind": a.kind, "status": "experimental",
                         "channels": ["linkedin", "x", "facebook"], "what": a.what,
                         "structure": [x.strip() for x in a.structure.split("|") if x.strip()], "fits": a.fits,
                         "source": {"url": a.url, "shared": datetime.date.today().isoformat()},
                         "example": "", "results": []})
    r.setdefault("intake", []).append({"id": a.id, "date": datetime.date.today().isoformat(), "url": a.url})
    save(r)
    print(f"added {a.id} as experimental; it enters rotation tomorrow")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("list")
    p = sp.add_parser("menu"); p.add_argument("--channel", default="linkedin"); p.add_argument("--system")
    p = sp.add_parser("rotate"); p.add_argument("--n", type=int, default=5); p.add_argument("--date"); p.add_argument("--save", action="store_true")
    p = sp.add_parser("tag"); p.add_argument("--system", required=True); p.add_argument("--file", required=True); p.add_argument("--channel", default="linkedin")
    p = sp.add_parser("check"); p.add_argument("--file", required=True)
    p = sp.add_parser("record"); p.add_argument("--system", required=True); p.add_argument("--url", required=True)
    p.add_argument("--impressions", type=int, required=True); p.add_argument("--engagements", type=int, required=True); p.add_argument("--date")
    sp.add_parser("rerank")
    sp.add_parser("hooks")
    p = sp.add_parser("hookcheck"); p.add_argument("--file", required=True); p.add_argument("--channel", default="linkedin")
    p = sp.add_parser("intake")
    for f in ("id", "name", "author", "url", "what", "structure", "fits"):
        p.add_argument("--" + f, required=True)
    p.add_argument("--kind", default="structure", choices=sorted(PICKABLE))
    a = ap.parse_args()
    globals()["cmd_" + a.cmd](a)


if __name__ == "__main__":
    main()
