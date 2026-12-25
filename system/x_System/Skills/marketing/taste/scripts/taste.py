#!/usr/bin/env python3
"""Taste system engine (v3). One CLI for the whole learning loop.

Taste never ships. Calling skills (web, image, video, deck, script, ad) use this
to choose what to try, to log Owner's picks, and to learn. They make the
assets, show them, and ship under their own rules.

Commands
  variations  pick the slots for a set of variations (champion, challenger, explorer)
  pick        record which variation Owner chose (the feedback data)
  sync        pull calibration-app picks from the results sheet into the ledger
  stats       win, loss and tie counts per technique, with margins of error
  promote     apply automatic tier changes (with a notice and an undo id)
  undo        reverse one tier change by its id
  sameness    the sameness alarm: is recent winning work collapsing to one look
  baseline    mark the monthly bare-model baseline as due
  fresh       the "start fresh" switch for a medium (on or off)
  health      the weekly job: sync, stats, promote, sameness, baseline, digest
  register    add a technique card (used by absorb.py after a security read)
  directions  turn outside-reference picks into direction signals (traits, never templates)
  converge    anti-convergence check: is a candidate too close to our past work,
              to a calibration reference, or to its sibling variations
  shipped     log a shipped asset's still so later work is checked against it

Data (append-only JSONL, in data/): ledger.jsonl, runs.jsonl, promotions.jsonl.
Settings: config.json. Techniques: registry.json. Video workflows: video registry.
"""
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs
import argparse, datetime as dt, json, math, os, random, subprocess, sys, uuid, collections

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VAULT = os.path.abspath(os.path.join(HERE, "../../../.."))
SKILLS = os.path.join(VAULT, "x_System/Skills")
DATA = os.path.join(HERE, "data")
LEDGER, RUNS, PROMOS = (os.path.join(DATA, f) for f in ("ledger.jsonl", "runs.jsonl", "promotions.jsonl"))
STATE = os.path.join(DATA, "state.json")
OWN_OUT = os.path.join(DATA, "own_outputs.jsonl")
DIRECTIONS = os.path.join(DATA, "directions.json")
REF_LIB = os.path.join(HERE, "references/catalog.json")
VT_PUBLIC = os.path.expanduser("~/Websites/owner-pages/public")
SEND = os.path.join(SKILLS, "utilities/api/discord-api/scripts/send_message.py")
TIERS = ["Retired", "Experimental", "Candidate", "Production"]


def now_et():
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(_owner_settings.time_zone()))
    except Exception:
        return dt.datetime.now()


def load(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1)
        f.write("\n")
    os.replace(tmp, p)


def append(p, row):
    with open(p, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def rows(p):
    if not os.path.exists(p):
        return []
    out = []
    with open(p) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def ledger():
    """The pick log with changed picks settled. When Owner picks again on a variation run they already
    picked (they changed their mind), only the latest pick's rows count. The earlier rows stay in the
    file as history: the log is append-only. Picks are numbered per run (pick_n; a first pick has none)."""
    out = rows(LEDGER)
    nth = lambda r: r.get("pick_n", 1)
    latest = {}
    for r in out:
        if r.get("source") == "variation" and r.get("run_id"):
            latest[r["run_id"]] = max(latest.get(r["run_id"], 1), nth(r))
    return [r for r in out if not (r.get("source") == "variation" and r.get("run_id") in latest
                                   and nth(r) < latest[r["run_id"]])]


def cfg():
    return load(os.path.join(HERE, "config.json"))


def registry():
    return load(os.path.join(HERE, "registry.json"))


def state():
    return load(STATE, {})


def wilson(w, n, z=1.645):
    if n == 0:
        return (0.0, 1.0)
    p = w / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - m) / d, (c + m) / d)


def post(channel, text):
    """Post to Discord through the vault helper. Internal notice only."""
    if os.environ.get("TASTE_NO_POST"):
        print("[no-post]\n" + text)
        return
    try:
        subprocess.run([sys.executable, SEND, "--channel-id", str(channel), "--message", text],
                       check=True, capture_output=True, timeout=60)
    except Exception as e:
        print(f"discord post failed: {e}", file=sys.stderr)


# ---------- techniques ----------

def video_cards():
    """Read video workflows from the video registry (authoritative for video)."""
    vr = load(os.path.join(SKILLS, "marketing/create/video/registry.json"), {}) or {}
    out = []
    for r in vr.get("recipes", []):
        out.append({"id": f"video:{r['id']}", "name": r.get("id"), "medium": "video", "stage": "generation",
                    "kind": "maker", "tier": r.get("tier", "Experimental"), "scope": ", ".join(r.get("jobs", []) or []),
                    "skill": r.get("skill"), "owner": "video registry"})
    return out


def all_cards():
    return registry()["cards"] + video_cards()


def technique_stats(niche=None):
    """Counts per technique from the ledger. niche filters on medium or property."""
    st = collections.defaultdict(lambda: {"w": 0, "l": 0, "t": 0, "owner": 0})
    for r in ledger():
        if niche and niche not in (r.get("medium"), r.get("property")):
            continue
        if r.get("judge") and r["judge"] != "owner":
            continue  # model votes never count toward tiers
        if r.get("counts_for_tier") is False or r.get("source") == "calibration":
            continue  # calibration picks never move a tier: past-work picks are relative only, reference picks are direction
        w, l = r.get("winner_techniques", []), r.get("loser_techniques", [])
        if r.get("outcome") == "tie":
            for t in set(w) | set(l):
                st[t]["t"] += 1
            continue
        if r.get("outcome") != "win":
            continue
        shared = set(w) & set(l)
        for t in set(w) - shared:
            st[t]["w"] += 1
            st[t]["owner"] += 1
        for t in set(l) - shared:
            st[t]["l"] += 1
            st[t]["owner"] += 1
    return st


# ---------- variations ----------

def eligible(medium, prop, job, stage="generation"):
    cards = [c for c in all_cards() if c["medium"] == medium and c.get("stage") == stage and c["tier"] != "Retired"]
    if medium == "video" and job:
        jl = job.lower()
        matched = [c for c in cards if any(w in (c.get("scope") or "").lower() for w in jl.split())]
        if matched:
            cards = matched
    return cards


def cmd_variations(a):
    c = cfg()
    mc = c["media"].get(a.medium, {})
    if mc.get("kill") or mc.get("mode") == "off":
        print(json.dumps({"medium": a.medium, "status": "taste off for this medium", "slots": []}))
        return
    st = technique_stats()
    sstate = state()
    fresh = mc.get("start_fresh") or a.fresh
    cards = eligible(a.medium, a.property, a.job)
    if not cards:
        sys.exit(f"no eligible techniques for {a.medium}")
    rnd = random.Random()
    tier_rank = {t: i for i, t in enumerate(TIERS)}
    control = [x for x in cards if "control" in x.get("style_tags", []) or x["id"].endswith("bare-model")]
    pool = [x for x in cards if x not in control]

    def score(x):
        s = st.get(x["id"], {"w": 0, "l": 0})
        n = s["w"] + s["l"]
        return (tier_rank.get(x["tier"], 0), (s["w"] + 1) / (n + 2))

    def tested(x):
        s = st.get(x["id"], {"w": 0, "l": 0, "t": 0})
        return s["w"] + s["l"] + s["t"]

    slots = []
    if fresh:
        # Start fresh: ignore champions and learned rules. Brand and P0 rules still apply.
        picks = rnd.sample(pool, min(len(pool), a.n - 1)) + control[:1]
        roles = ["fresh"] * len(picks)
    else:
        champ = max(pool, key=score) if pool else None
        # Brand systems win: on an existing property the site's own system is always
        # the champion slot for web, so variations explore inside the brand.
        prop = (a.property or "none").lower()
        if a.medium == "web" and prop not in ("none", "new", ""):
            want = "web:owner-pages-patterns" if "owner-pages" in prop else "web:site-system"
            champ = next((x for x in pool if x["id"] == want), champ)
        rest = [x for x in pool if x is not champ]
        chall = min(rest, key=lambda x: (tested(x), -tier_rank.get(x["tier"], 0))) if rest else None
        rest2 = [x for x in rest if x is not chall]
        baseline_due = sstate.get("baseline_due", {}).get(a.medium)
        if baseline_due and control:
            expl, role3 = control[0], "explorer (monthly bare-model baseline)"
        else:
            cand = [x for x in rest2 if x["tier"] in ("Experimental", "Candidate")] or rest2 or control
            expl = min(cand, key=tested) if cand else None
            if expl and tested(expl) > 0 and rnd.random() < 0.34 and control:
                expl = control[0]
            role3 = "explorer (new or less-tested)"
        picks, roles = [], []
        for x, r in ((champ, "champion (best proven)"), (chall, "challenger (most upside, least tested)"), (expl, role3)):
            if x and x not in picks:
                picks.append(x)
                roles.append(r)
        picks, roles = picks[:a.n], roles[:a.n]
    order = list(range(len(picks)))
    rnd.shuffle(order)  # labels are blind: A is not always the champion
    labels = "ABCDEF"
    run_id = "tr-" + now_et().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]
    for li, i in enumerate(order):
        x = picks[i]
        slot = {"label": labels[li], "technique": x["id"], "name": x["name"], "role": roles[i],
                "skill": x.get("skill"), "tier": x["tier"]}
        if roles[i].startswith(("explorer", "fresh")) and "baseline" not in roles[i] and not x["id"].endswith("bare-model"):
            seed = direction_seed(a.medium, a.property)  # the novelty slot
            if seed:
                slot["direction_seed"] = seed
        slots.append(slot)
    run = {"run_id": run_id, "ts": now_et().isoformat(timespec="seconds"), "medium": a.medium, "property": a.property,
           "job": a.job, "level": a.level, "fresh": bool(fresh), "caller": a.caller, "slots": slots, "status": "awaiting_pick"}
    append(RUNS, run)
    if any("baseline" in s["role"] for s in slots):
        sstate.setdefault("baseline_due", {})[a.medium] = False
        sstate.setdefault("baseline_done", {})[a.medium] = run["ts"]
        save(STATE, sstate)
    run["instructions"] = (
        "Make one variation per slot using that slot's technique, same brief, same facts, same model. "
        "Each variation is a DIFFERENT IDEA (its own hook and reason to care), never one idea restyled or shown per use case; if Owner named a number, make that many. "
        "The three must differ on at least two of: layout family, type roles, density, technique. "
        "Show them to Owner side by side labelled by slot letter, without technique names, and ask: "
        "The explorer slot is the novelty slot: build it from its direction_seed principles, and it must not look like anything we made before. "
        "Before showing them, run: taste.py converge --medium " + a.medium + " --property '" + str(a.property) + "' <still A> <still B> <still C> "
        "(add --brand-slot <champion still> on an existing brand) and remake any variation it flags. "
        "Never give a maker a calibration reference image, URL or name: their reference picks are direction (taste.py directions), not templates. "
        "'Which one do you pick? (A, B or C)'. When they answer, run: taste.py pick --run " + run_id + " --choice <letter>. "
        + ("Flagship: build all three in full, redo the top two on their own judge notes (never blend them), show the final pair, they pick." if a.level == "flagship" else "")
    )
    print(json.dumps(run, indent=1))


def cmd_pick(a):
    mine = [r for r in rows(RUNS) if r.get("run_id") == a.run]
    run = next((r for r in mine if r.get("slots")), None)  # the row that holds the slots, not a later "picked" marker
    if not run:
        sys.exit(f"unknown run {a.run}")
    earlier = [r.get("choice") for r in mine if r.get("status") == "picked"]
    prev = earlier[-1] if earlier else None
    slots = {s["label"]: s for s in run["slots"]}
    choice = a.choice.upper()
    ts = now_et().isoformat(timespec="seconds")
    base = {"ts": ts, "source": "variation", "run_id": a.run, "medium": run["medium"], "property": run["property"],
            "job": run["job"], "judge": "owner", "note": a.note, "link": a.link, "image": a.image}
    if earlier:  # a changed pick: ledger() counts only the latest pick of a run
        base.update({"pick_n": len(earlier) + 1, "replaces_pick": prev})
    if choice in ("NONE", "TIE"):
        techs = [s["technique"] for s in slots.values()]
        append(LEDGER, {**base, "outcome": "tie" if choice == "TIE" else "none", "winner_techniques": techs, "loser_techniques": []})
    else:
        if choice not in slots:
            sys.exit(f"choice must be one of {list(slots)} or none/tie")
        win = slots[choice]
        for lab, s in slots.items():
            if lab == choice:
                continue
            append(LEDGER, {**base, "outcome": "win", "pair": [choice, lab], "winner_techniques": [win["technique"]],
                            "loser_techniques": [s["technique"]]})
    append(RUNS, {**{k: run[k] for k in ("run_id", "medium", "property", "job")}, "ts": ts, "status": "picked", "choice": choice})
    if a.image and os.path.exists(a.image):
        append(OWN_OUT, {"ts": ts, "image": os.path.abspath(a.image), "medium": run["medium"], "property": run["property"],
                         "label": "picked variation " + a.run})
    print(json.dumps({"ok": True, "run": a.run, "choice": choice, **({"replaces_pick": prev} if prev else {})}))


# ---------- calibration sheet ----------

def gws_values(sheet, rng):
    out = subprocess.run(["__HARNESS_HOME__/x_System/Scripts/gws", "sheets", "spreadsheets", "values", "get", "--params",
                          json.dumps({"spreadsheetId": sheet, "range": rng})], capture_output=True, text=True, timeout=120)
    txt = out.stdout[out.stdout.find("{"):]
    if out.returncode != 0 or not txt:
        raise RuntimeError(f"sheet read failed: {out.stderr.strip()[:300]}")
    return json.loads(txt).get("values", [])


def calibration_keys():
    """Every calibration set key: pair_id -> set info, asset id -> asset info."""
    import glob
    pairs, assets = {}, {}
    for kp in sorted(glob.glob(os.path.join(HERE, "calibration/pairs-key*.json"))):
        k = load(kp, {}) or {}
        origins = {i.get("origin") for i in k.get("assets", {}).values()}
        # A set with any outside reference is a reference-led set. The first set
        # (pairs-key.json, Video Lab stills, no origin field) is past work only.
        pool = k.get("pool") or ("external" if "outside" in origins else "own")
        for p in k.get("pairs", []):
            pairs[p["pair_id"]] = {"set_id": k.get("set_id"), "pool": pool}
        for aid, info in k.get("assets", {}).items():
            apool = info.get("pool") or {"outside": "external", "own": "own"}.get(info.get("origin"), pool)
            assets[aid] = {**info, "pool": apool}
    return pairs, assets


def cmd_sync(a):
    """Pull calibration picks into the ledger.

    Two kinds of set:
    - past-work sets (pool own): relative picks only. Early past outputs may all be
      below the quality bar, so a win there only means "less weak", never "good". These
      rows never move a tier (counts_for_tier false) and never set the quality bar.
    - outside-reference sets (pool external): the pick is a direction signal about
      traits (palette, type, density, imagery, mood), never about a technique and
      never a template to copy. "neither" means both are below their bar.
    """
    c = cfg()
    pair_sets, assets = calibration_keys()
    seen = {r.get("sheet_ts") for r in ledger() if r.get("source") == "calibration"}
    vals = gws_values(c["results_sheet"]["id"], c["results_sheet"]["tab"] + "!A2:M5000")
    added = 0
    for v in vals:
        v = v + [""] * (13 - len(v))
        ts, session, kind, pair, left, right, choice, winner, loser = v[:9]
        if not ts or ts in seen or kind != "calibration" or session.startswith("probe"):
            continue
        ps = pair_sets.get(pair, {"set_id": None, "pool": "own"})
        la, ra = assets.get(left, {}), assets.get(right, {})
        row = {"ts": ts, "sheet_ts": ts, "source": "calibration", "session": session, "pair_id": pair,
               "set_id": ps["set_id"], "pool": ps["pool"], "judge": "owner",
               "left": left, "right": right, "choice": choice, "ms": v[11]}
        if ps["pool"] == "own":
            lt, rt = la.get("technique"), ra.get("technique")
            row.update(medium="video", property=la.get("product"), counts_for_tier=False, quality_bar=False,
                       weight="relative only: past work, not a quality bar")
            if choice in ("left", "right"):
                row.update(outcome="win", winner_techniques=[lt if choice == "left" else rt],
                           loser_techniques=[rt if choice == "left" else lt], winner_asset=winner)
            elif choice == "tie":
                row.update(outcome="tie", winner_techniques=[lt, rt], loser_techniques=[])
            else:
                row.update(outcome="skip", winner_techniques=[], loser_techniques=[])
        else:
            row.update(medium=la.get("medium", "web"), property=None, counts_for_tier=False,
                       winner_techniques=[], loser_techniques=[],
                       left_pool=la.get("pool"), right_pool=ra.get("pool"))
            if choice in ("left", "right"):
                wa, lo = (la, ra) if choice == "left" else (ra, la)
                row.update(outcome="win", winner_asset=winner, loser_asset=loser,
                           winner_traits=wa.get("traits", {}), loser_traits=lo.get("traits", {}),
                           winner_family=wa.get("family"), loser_family=lo.get("family"),
                           winner_pool=wa.get("pool"), loser_pool=lo.get("pool"))
            elif choice == "neither":
                row.update(outcome="neither", below_bar=[left, right],
                           below_bar_traits=[la.get("traits", {}), ra.get("traits", {})],
                           below_bar_pools=[la.get("pool"), ra.get("pool")])
            elif choice == "tie":
                row.update(outcome="tie")
            else:
                row.update(outcome="skip")
        append(LEDGER, row)
        added += 1
    print(json.dumps({"synced": added, "sheet_rows": len(vals)}))
    return added


def consistency():
    """How often Owner agrees with themselves on the repeated (side-swapped) pairs."""
    cal = [r for r in ledger() if r.get("source") == "calibration" and r.get("outcome") == "win"]
    by = {r["pair_id"]: r for r in cal}
    agree = total = 0
    for pid, r in by.items():
        if pid.endswith("r") and pid[:-1] in by:
            total += 1
            agree += r.get("winner_asset") == by[pid[:-1]].get("winner_asset")
    return agree, total


# ---------- learning ----------

def cmd_stats(a):
    st = technique_stats(a.niche)
    names = {c["id"]: c for c in all_cards()}
    out = []
    for t, s in st.items():
        n = s["w"] + s["l"]
        lo, hi = wilson(s["w"], n)
        out.append({"technique": t, "tier": names.get(t, {}).get("tier", "?"), "wins": s["w"], "losses": s["l"],
                    "ties": s["t"], "win_rate": round(s["w"] / n, 2) if n else None, "range": [round(lo, 2), round(hi, 2)],
                    "evidence": "enough" if n >= cfg()["promotion"]["min_picks"] else "not enough yet"})
    out.sort(key=lambda r: (-(r["wins"] + r["losses"]), r["technique"]))
    ag, tot = consistency()
    res = {"techniques": out, "self_consistency": f"{ag} of {tot} repeated pairs" if tot else "no repeats yet"}
    if a.json:
        print(json.dumps(res, indent=1))
    else:
        for r in out:
            print(f"{r['technique']:<40} {r['tier']:<12} W{r['wins']} L{r['losses']} T{r['ties']} {r['range']} {r['evidence']}")
        print("self-consistency:", res["self_consistency"])
    return res


def cmd_promote(a):
    c = cfg()
    pc = c["promotion"]
    reg = registry()
    st = technique_stats()
    changes = []
    for t, s in st.items():
        n = s["w"] + s["l"]
        if n < pc["min_picks"] or s["owner"] < 1:
            continue
        lo, hi = wilson(s["w"], n, pc["confidence_z"])
        direction = "up" if lo > pc["promote_if_lower_bound_above"] else "down" if hi < pc["demote_if_upper_bound_below"] else None
        if not direction:
            continue
        card = next((x for x in reg["cards"] if x["id"] == t), None)
        if card is None and t.startswith("video:"):
            vc = next((x for x in video_cards() if x["id"] == t), None)
            if vc:
                changes.append({"technique": t, "from": vc["tier"], "to": f"proposal: move {direction}", "owner": "video registry",
                                "evidence": f"{s['w']} wins, {s['l']} losses", "applied": False})
            continue
        if card is None:
            continue
        i = TIERS.index(card["tier"])
        j = min(i + 1, len(TIERS) - 1) if direction == "up" else max(i - 1, 0)
        if i == j:
            continue
        changes.append({"technique": t, "from": card["tier"], "to": TIERS[j], "owner": "taste",
                        "evidence": f"{s['w']} wins, {s['l']} losses", "applied": not a.dry_run})
        if not a.dry_run:
            card["tier"] = TIERS[j]
    if changes and not a.dry_run:
        save(os.path.join(HERE, "registry.json"), reg)
        lines = []
        for ch in changes:
            cid = "pr-" + uuid.uuid4().hex[:6]
            ch["id"] = cid
            ch["ts"] = now_et().isoformat(timespec="seconds")
            append(PROMOS, ch)
            if ch["owner"] == "taste":
                lines.append(f"**{ch['technique']}:** {ch['from']} to {ch['to']} ({ch['evidence']}). Undo: reply \"undo {cid}\".")
            else:
                lines.append(f"**{ch['technique']}:** video registry proposal, {ch['to']} ({ch['evidence']}). Video tiers stay with the video registry.")
        post(c["discord"]["notice_thread_id"], "Taste system moved techniques based on your picks.\n\n" + "\n".join(lines))
    print(json.dumps({"changes": changes}, indent=1))
    return changes


def cmd_undo(a):
    pr = {r.get("id"): r for r in rows(PROMOS)}
    ch = pr.get(a.id)
    if not ch or ch.get("owner") != "taste":
        sys.exit(f"no undoable change {a.id}")
    reg = registry()
    card = next(x for x in reg["cards"] if x["id"] == ch["technique"])
    card["tier"] = ch["from"]
    save(os.path.join(HERE, "registry.json"), reg)
    append(PROMOS, {"id": "undo-" + a.id, "undoes": a.id, "technique": ch["technique"], "to": ch["from"],
                    "ts": now_et().isoformat(timespec="seconds"), "owner": "taste"})
    print(json.dumps({"ok": True, "technique": ch["technique"], "tier": ch["from"]}))


def ahash(path):
    try:
        from PIL import Image
        im = Image.open(path).convert("L").resize((16, 16))
        px = list(im.tobytes())
        m = sum(px) / len(px)
        return [p > m for p in px]
    except Exception:
        return None


def cmd_sameness(a):
    c = cfg()["sameness"]
    wins = [r for r in ledger() if r.get("outcome") == "win" and r.get("judge") == "owner"]
    by = collections.defaultdict(list)
    for r in wins:
        by[(r.get("medium"), r.get("property"))].append(r)
    alerts, report = [], []
    for k, rs in by.items():
        last = rs[-c["window"]:]
        cnt = collections.Counter(t for r in last for t in r.get("winner_techniques", []))
        if not cnt or len(last) < 6:
            continue
        top, n = cnt.most_common(1)[0]
        share = n / len(last)
        hashes = [h for h in (ahash(r["image"]) for r in last if r.get("image")) if h]
        sim = None
        if len(hashes) >= 4:
            pairs = [(x, y) for i, x in enumerate(hashes) for y in hashes[i + 1:]]
            sim = sum(sum(p == q for p, q in zip(x, y)) / len(x) for x, y in pairs) / len(pairs)
        report.append({"niche": k, "top_technique": top, "share": round(share, 2), "image_similarity": sim})
        if share > c["alert_if_top_technique_share_above"] or (sim and sim > c["alert_if_mean_image_similarity_above"]):
            alerts.append(f"{k[0]} for {k[1]}: {int(share * 100)}% of the last {len(last)} winners came from {top}.")
    print(json.dumps({"report": report, "alerts": alerts}, indent=1))
    return alerts


# ---------- directions (outside references are signals, never templates) ----------

def cmd_directions(a):
    """Aggregate outside-reference picks into direction signals.

    Output is traits only (for example "dense beats sparse", "serif beats grotesk").
    It never contains a reference name, URL or image, so no maker can copy one.
    A lean needs at least `min_picks` decided comparisons and a clear margin.
    """
    c = cfg().get("directions", {})
    min_n = c.get("min_picks", 5)
    ext = [r for r in ledger() if r.get("source") == "calibration" and r.get("pool") == "external"]
    tr = collections.defaultdict(lambda: {"w": 0, "l": 0, "below": 0})
    fam = collections.defaultdict(lambda: {"w": 0, "l": 0})
    own = {"w": 0, "l": 0, "below": 0}
    own_by_medium = collections.defaultdict(lambda: {"w": 0, "l": 0})
    # Pairs judged unfair after a sitting (config calibration.void_pairs): kept in
    # the ledger, left out of every count here.
    void = cfg().get("calibration", {}).get("void_pairs", {})
    seen_pairs = {(r.get("set_id"), r.get("pair_id")) for r in ext}
    voided = 0
    for r in ext:
        pid = r.get("pair_id") or ""
        if pid in void.get(r.get("set_id") or "", {}).get("pairs", []):
            voided += 1
            continue
        if pid.endswith("r") and (r.get("set_id"), pid[:-1]) in seen_pairs:
            continue  # a repeat measures their consistency, it is not a second vote
        if r.get("outcome") == "win":
            wt, lt = r.get("winner_traits") or {}, r.get("loser_traits") or {}
            if r.get("winner_pool") == "own" or r.get("loser_pool") == "own":
                k = "w" if r.get("winner_pool") == "own" else "l"
                own[k] += 1
                own_by_medium[r.get("medium") or "web"][k] += 1
                continue  # our own pages never feed direction signals
            for d in set(wt) | set(lt):
                if wt.get(d) and lt.get(d) and wt[d] != lt[d]:
                    tr[f"{d}:{wt[d]}"]["w"] += 1
                    tr[f"{d}:{lt[d]}"]["l"] += 1
            if r.get("winner_family") != r.get("loser_family"):
                fam[r.get("winner_family")]["w"] += 1
                fam[r.get("loser_family")]["l"] += 1
        elif r.get("outcome") == "neither":
            for t, pool in zip(r.get("below_bar_traits") or [], r.get("below_bar_pools") or []):
                if pool == "own":
                    own["below"] += 1
                    continue
                for d, v in (t or {}).items():
                    tr[f"{d}:{v}"]["below"] += 1
    leans, away, open_ = [], [], []
    for k, s_ in sorted(tr.items()):
        n = s_["w"] + s_["l"]
        lo, hi = wilson(s_["w"], n)
        item = {"trait": k, "wins": s_["w"], "losses": s_["l"], "below_bar": s_["below"], "range": [round(lo, 2), round(hi, 2)]}
        if n >= min_n and lo > 0.5:
            leans.append(item)
        elif n >= min_n and hi < 0.5:
            away.append(item)
        else:
            open_.append(item)
    out = {"updated": now_et().isoformat(timespec="seconds"), "picks_used": len(ext),
           "leans_toward": leans, "leans_away": away, "undecided": open_,
           "families": {k: v for k, v in sorted(fam.items(), key=lambda kv: -(kv[1]["w"] - kv[1]["l"])) if k},
           "our_pages_vs_outside": own, "our_work_vs_outside_by_medium": dict(own_by_medium),
           "voided_pairs": voided,
           "how_to_use": ("Advisory traits only. Apply a lean to the champion and challenger slots at most. "
                          "The explorer slot ignores leans and takes its own direction seed. Brand systems win over any lean. "
                          "Never hand a maker a reference image, URL or name. Past-work calibration picks are not in here.")}
    save(DIRECTIONS, out)
    print(json.dumps(out, indent=1))
    return out


# ---------- anti-convergence ----------

def features(path):
    """Coarse look fingerprint: layout (difference hash) plus colour histogram."""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        g = im.convert("L").resize((17, 16))
        px = list(g.tobytes())
        dh = [px[y * 17 + x] > px[y * 17 + x + 1] for y in range(16) for x in range(16)]
        small = im.resize((48, 48))
        hist = [0] * 64
        raw = small.tobytes()
        for i in range(0, len(raw), 3):
            hist[(raw[i] // 64) * 16 + (raw[i + 1] // 64) * 4 + (raw[i + 2] // 64)] += 1
        tot = float(sum(hist))
        return dh, [h / tot for h in hist]
    except Exception:
        return None


def similarity(f1, f2):
    """0 = unrelated, 1 = same look. Layout counts 60%, colour 40%."""
    lay = sum(p == q for p, q in zip(f1[0], f2[0])) / len(f1[0])
    lay = max(0.0, (lay - 0.5) * 2)  # two unrelated images agree on about half the bits
    col = sum(min(p, q) for p, q in zip(f1[1], f2[1]))
    return round(0.6 * lay + 0.4 * col, 3)


def own_corpus(medium=None, prop=None):
    """Stills of our own past work: shipped outputs, picked variations, past-work calibration stills."""
    out = []
    for r in rows(OWN_OUT):
        if r.get("image") and (not medium or r.get("medium") == medium):
            out.append((r["image"], r.get("label") or r.get("property") or "shipped"))
    for r in ledger():
        if r.get("source") == "variation" and r.get("image") and (not medium or r.get("medium") == medium):
            out.append((r["image"], "picked variation"))
    if medium in (None, "video"):
        _, assets = calibration_keys()
        for aid, info in assets.items():
            if info.get("pool") == "own" and info.get("technique"):
                out.append((os.path.join(VT_PUBLIC, "images/video-lab", aid + ".jpg"), info.get("title", "past video")))
    for r in library():
        if r.get("origin") == "own" and (not medium or r.get("medium") == medium):
            out.append((os.path.join(VAULT, r["image"]), r.get("title") or r["id"]))
    seen, uniq = set(), []
    for p_, lab in out:
        p_ = os.path.expanduser(p_)
        if p_ not in seen and os.path.exists(p_):
            seen.add(p_)
            uniq.append((p_, lab))
    return uniq


def library():
    """The reference pool (references/catalog.json): approved outside and own entries, any medium."""
    lib = load(REF_LIB, {}) or {}
    out = []
    for r in lib.get("references", []):
        if r.get("status") == "approved" and r.get("image"):
            out.append({**r, "origin": "own" if r.get("pool") == "own" else "outside", "title": r.get("property") or r["id"]})
    return out


def ref_corpus():
    return [(os.path.join(VAULT, r["image"]), "outside reference") for r in library()
            if r.get("origin") == "outside" and os.path.exists(os.path.join(VAULT, r["image"]))]


def cmd_converge(a):
    """Flag candidates that look like our past work, like a calibration reference, or like each other.

    Taste never ships: this returns a verdict to the calling skill. A flagged
    explorer or challenger is remade. A champion on an existing brand may stay
    close to that brand's own past pages (brand systems win), so pass
    --brand-slot <path> for it: it is exempt from the past-work flag only.
    """
    c = cfg().get("anti_convergence", {})
    t_own, t_ref, t_set = c.get("own_similarity_flag", 0.8), c.get("reference_similarity_flag", 0.85), c.get("set_similarity_flag", 0.85)
    own = [(p_, lab, features(p_)) for p_, lab in own_corpus(a.medium, a.property)]
    refs = [(p_, lab, features(p_)) for p_, lab in ref_corpus()]
    own = [x for x in own if x[2]]
    refs = [x for x in refs if x[2]]
    cands = [(p_, features(p_)) for p_ in a.images]
    bad = [p_ for p_, f in cands if not f]
    if bad:
        sys.exit(f"cannot read: {bad}")
    res, remake = [], []
    exempt = {os.path.abspath(x) for x in (a.brand_slot or [])}
    for p_, f in cands:
        no = max(((similarity(f, x[2]), x[1], x[0]) for x in own if os.path.abspath(x[0]) != os.path.abspath(p_)), default=(0, None, None))
        nr = max(((similarity(f, x[2]), x[1], x[0]) for x in refs), default=(0, None, None))
        flags = []
        if no[0] >= t_own and os.path.abspath(p_) not in exempt:
            flags.append(f"too close to our past work ({no[1]}, {no[0]})")
        if nr[0] >= t_ref:
            flags.append(f"too close to a calibration reference ({nr[0]}): references are direction, never templates")
        res.append({"image": p_, "nearest_past_work": {"similarity": no[0], "what": no[1]},
                    "nearest_reference": {"similarity": nr[0]}, "novelty": round(1 - max(no[0], nr[0]), 3), "flags": flags})
        if flags:
            remake.append(p_)
    sib = []
    for i, (p1, f1) in enumerate(cands):
        for p2, f2 in cands[i + 1:]:
            sm = similarity(f1, f2)
            sib.append({"a": p1, "b": p2, "similarity": sm})
            if sm >= t_set:
                remake.append(p2)
                next(r for r in res if r["image"] == p2)["flags"].append(f"near-duplicate of a sibling variation ({sm})")
    out = {"verdict": "REMAKE" if remake else "DISTINCT", "remake": sorted(set(remake)), "candidates": res, "siblings": sib,
           "compared_against": {"past_work_stills": len(own), "outside_references": len(refs)},
           "thresholds": {"past_work": t_own, "reference": t_ref, "sibling": t_set},
           "note": "Coarse look check (layout and colour). It catches near-copies, not subtle sameness. The caller remakes flagged variations, then runs its own QA."}
    print(json.dumps(out, indent=1))
    return out


def cmd_shipped(a):
    if not os.path.exists(a.image):
        sys.exit(f"no such image {a.image}")
    append(OWN_OUT, {"ts": now_et().isoformat(timespec="seconds"), "image": os.path.abspath(a.image), "medium": a.medium,
                     "property": a.property, "label": a.label})
    print(json.dumps({"ok": True, "logged": a.image}))


def direction_seed(medium, prop):
    """The novelty slot's seed: the style family least recently used for this medium and property.

    A family is a set of principles in words (references/families.json). It is
    never a reference image or site to copy.
    """
    fams = (load(os.path.join(HERE, "references/families.json"), {}) or {}).get("families", {})
    if not fams:
        return None
    used = collections.Counter()
    last = {}
    for i, r in enumerate(rows(RUNS)):
        if r.get("medium") != medium or r.get("property") != prop:
            continue
        for s_ in r.get("slots", []):
            sd = (s_.get("direction_seed") or {}).get("family")
            if sd:
                used[sd] += 1
                last[sd] = i
    order = sorted(fams, key=lambda f: (used[f], last.get(f, -1), random.random()))
    f = order[0]
    return {"family": f, "principles": fams[f], "rule": "Build from these principles in your own way. Do not look up or copy any existing site, video or image."}


def cmd_baseline(a):
    s = state()
    days = cfg()["baseline"]["every_days"]
    due = []
    for m in cfg()["media"]:
        last = s.get("baseline_done", {}).get(m)
        if a.force or not last or (now_et() - dt.datetime.fromisoformat(last)).days >= days:
            s.setdefault("baseline_due", {})[m] = True
            due.append(m)
    save(STATE, s)
    print(json.dumps({"baseline_due": due}))
    return due


def cmd_fresh(a):
    p = os.path.join(HERE, "config.json")
    c = load(p)
    c["media"][a.medium]["start_fresh"] = a.state == "on"
    save(p, c)
    print(json.dumps({"medium": a.medium, "start_fresh": a.state == "on"}))


def cmd_register(a):
    p = os.path.join(HERE, "registry.json")
    reg = load(p)
    card = json.loads(a.card)
    if any(x["id"] == card["id"] for x in reg["cards"]):
        sys.exit(f"{card['id']} already registered")
    card.setdefault("tier", "Experimental")
    card.setdefault("added", now_et().date().isoformat())
    reg["cards"].append(card)
    reg["updated"] = now_et().date().isoformat()
    save(p, reg)
    print(json.dumps({"registered": card["id"], "tier": card["tier"]}))


def cmd_health(a):
    c = cfg()
    notes = []
    try:
        n = cmd_sync(a)
        if n:
            notes.append(f"**Calibration:** {n} new picks pulled from the app.")
    except Exception as e:
        post(c["discord"]["errors_channel_id"],
             "Taste system weekly job could not read the calibration results sheet.\n\n"
             f"**What failed:** {e}\n**Effect:** new picks from the calibration app are not in the ledger yet.\n"
             f"**Sheet:** {c['results_sheet']['url']}\n**Next:** the job retries next week, or rerun taste.py sync.")
    try:
        cmd_directions(a)
    except Exception as e:
        print(f"directions failed: {e}", file=sys.stderr)
    a.dry_run = False
    changes = cmd_promote(a)
    alerts = cmd_sameness(a)
    due = cmd_baseline(argparse.Namespace(force=False))
    ag, tot = consistency()
    cal = len([r for r in ledger() if r.get("source") == "calibration" and r.get("outcome") in ("win", "tie", "neither")])
    picks = [r for r in ledger() if r.get("source") == "variation"]
    if alerts:
        notes.append("**Sameness alarm:** " + " ".join(alerts) + " The next variation sets push the explorer slot harder.")
    if due:
        notes.append(f"**Monthly baseline:** the next variation set in {', '.join(due)} includes a bare-model option.")
    if tot:
        notes.append(f"**Your consistency:** you picked the same side on {ag} of {tot} repeated pairs.")
    notes.append(f"**Evidence so far:** {cal} calibration picks and {len(picks)} variation picks.")
    if changes or alerts or a.force_post:
        post(c["discord"]["notice_thread_id"], "Taste system weekly check.\n\n" + "\n".join(notes))
    print("\n".join(notes))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    v = sp.add_parser("variations")
    v.add_argument("--medium", required=True, choices=["web", "image", "video", "deck", "script", "ad"])
    v.add_argument("--property", default="none")
    v.add_argument("--job", default="")
    v.add_argument("--level", default="standard", choices=["standard", "flagship"])
    v.add_argument("--n", type=int, default=3)
    v.add_argument("--caller", default="")
    v.add_argument("--fresh", action="store_true")
    v.set_defaults(f=cmd_variations)
    p = sp.add_parser("pick")
    p.add_argument("--run", required=True)
    p.add_argument("--choice", required=True)
    p.add_argument("--note", default="")
    p.add_argument("--link", default="")
    p.add_argument("--image", default="", help="path to the picked asset's still, for the sameness alarm")
    p.set_defaults(f=cmd_pick)
    sp.add_parser("sync").set_defaults(f=cmd_sync)
    s = sp.add_parser("stats")
    s.add_argument("--niche")
    s.add_argument("--json", action="store_true")
    s.set_defaults(f=cmd_stats)
    pr = sp.add_parser("promote")
    pr.add_argument("--dry-run", action="store_true")
    pr.set_defaults(f=cmd_promote)
    u = sp.add_parser("undo")
    u.add_argument("id")
    u.set_defaults(f=cmd_undo)
    sp.add_parser("sameness").set_defaults(f=cmd_sameness)
    b = sp.add_parser("baseline")
    b.add_argument("--force", action="store_true")
    b.set_defaults(f=cmd_baseline)
    f = sp.add_parser("fresh")
    f.add_argument("--medium", required=True)
    f.add_argument("state", choices=["on", "off"])
    f.set_defaults(f=cmd_fresh)
    r = sp.add_parser("register")
    r.add_argument("--card", required=True, help="JSON card")
    r.set_defaults(f=cmd_register)
    sp.add_parser("directions").set_defaults(f=cmd_directions)
    cv = sp.add_parser("converge")
    cv.add_argument("images", nargs="+", help="stills of the candidate variations")
    cv.add_argument("--medium")
    cv.add_argument("--property")
    cv.add_argument("--brand-slot", action="append", help="still of the champion on an existing brand (exempt from the past-work flag)")
    cv.set_defaults(f=cmd_converge)
    sh = sp.add_parser("shipped")
    sh.add_argument("--image", required=True)
    sh.add_argument("--medium", required=True)
    sh.add_argument("--property", default="none")
    sh.add_argument("--label", default="")
    sh.set_defaults(f=cmd_shipped)
    h = sp.add_parser("health")
    h.add_argument("--force-post", action="store_true")
    h.set_defaults(f=cmd_health)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
