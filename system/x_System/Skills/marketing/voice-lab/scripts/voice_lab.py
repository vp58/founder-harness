#!/usr/bin/env python3
"""Voice Lab: measure Owner's writing voice instead of hand-writing it.

Subcommands
  capture   save a draft or final version of a piece (pairs keyed by --id)
  score     word-level edit rate for every piece that has a draft and a final
  judge     Claude judge: top 3 fixes plus sealed edit predictions (max 3 rounds)
  reveal    compare sealed predictions with the real final, record hit rate
  corpus    build the per-channel corpus from vault sources
  banlist   keep only AI-tell words Owner never uses in the corpus
  weekly    write the weekly learning report (proposals only, never edits rules)

Data lives in x_System/Assistant/voice-lab/ (private vault). Nothing here sends,
posts or publishes anything.
"""
import argparse, collections, datetime, difflib, hashlib, json, os, re, subprocess, sys
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
DATA = VAULT / "x_System/Assistant/voice-lab"
PIECES = DATA / "pieces"
CORPUS = DATA / "corpus"
LEDGER = DATA / "ledger.jsonl"
CHANNELS = ("linkedin", "x", "blog", "email", "slack", "other")
VOICE_DIR = VAULT / "x_System/Skills/marketing/voice-lab/voice"

AI_TELLS = """delve tapestry leverage leveraging robust seamless seamlessly synergy
paradigm landscape realm unlock unleash elevate empower game-changer game-changing
cutting-edge revolutionize transformative holistic navigate navigating foster fostering
pivotal crucial vital meticulous meticulously intricate embark journey testament
underscore underscores showcasing bustling vibrant ever-evolving furthermore moreover
additionally notably imagine harness harnessing streamline streamlined supercharge
dive deep-dive unparalleled groundbreaking innovative bespoke curated""".split()


def now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def words(t):
    return re.findall(r"[A-Za-z0-9']+|[^\sA-Za-z0-9']", t)


def edit_rate(a, b):
    wa, wb = words(a), words(b)
    if not wa:
        return None
    sm = difflib.SequenceMatcher(a=wa, b=wb, autojunk=False)
    kept = sum(m.size for m in sm.get_matching_blocks())
    return round(1 - kept / max(len(wa), len(wb)), 4)


def piece_dir(pid):
    d = PIECES / re.sub(r"[^A-Za-z0-9_.-]", "-", pid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def log(event):
    DATA.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a") as f:
        f.write(json.dumps(event) + "\n")


def read_text(args):
    if args.file:
        return Path(args.file).read_text()
    return sys.stdin.read()


def cmd_capture(a):
    text = read_text(a)
    d = piece_dir(a.id)
    meta_p = d / "meta.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {"id": a.id, "channel": a.channel, "created": now()}
    if a.stage == "draft":
        n = len(list(d.glob("draft-*.txt"))) + 1
        (d / f"draft-{n}.txt").write_text(text)
        meta["drafts"] = n
    else:
        (d / "final.txt").write_text(text)
        meta["final_at"] = now()
        if a.url:
            meta["url"] = a.url
    meta_p.write_text(json.dumps(meta, indent=2))
    log({"at": now(), "event": "capture", "id": a.id, "channel": meta["channel"], "stage": a.stage})
    print(json.dumps({"ok": True, "id": a.id, "stage": a.stage, "dir": str(d)}))


def load_pairs():
    out = []
    for d in sorted(PIECES.glob("*")) if PIECES.exists() else []:
        mp, fp = d / "meta.json", d / "final.txt"
        drafts = sorted(d.glob("draft-*.txt"), key=lambda p: int(p.stem.split("-")[1]))
        if mp.exists() and fp.exists() and drafts:
            meta = json.loads(mp.read_text())
            out.append((meta, drafts[0].read_text(), drafts[-1].read_text(), fp.read_text(), d))
    return out


def cmd_score(a):
    rows = collections.defaultdict(list)
    for meta, first, last, final, d in load_pairs():
        r = edit_rate(last, final)
        meta["edit_rate"] = r
        (d / "meta.json").write_text(json.dumps(meta, indent=2))
        rows[meta["channel"]].append(r)
    res = {c: {"pieces": len(v), "mean_edit_rate": round(sum(v) / len(v), 4)} for c, v in rows.items() if v}
    print(json.dumps(res, indent=2))
    return res


# ---- Canonical voice entry point (created because skipping the actual voice guide was
# the root cause). Every writer and every judge loads the SAME pack, routed by channel.
# Load the full guide directly so every judge evaluates the same material.

GUIDE = VAULT / "Atlas/Reference/Writing as Owner.md"
EMAIL_VOICE = VAULT / "x_System/Skills/comms/email/VOICE.md"
PRODUCT_VOICE = VAULT / "Efforts/YourProduct/Brand/YourProduct - Voice and Tone.md"
YOURCO_STORIES = VAULT / "Efforts/YourCompany/Marketing/yourco-customer-stories.md"
VOICE_RECEIPTS = DATA / "voice-receipts"

# Social posts also load the platform skill, the shared social skills and the brand files (rule:
# every social post must follow every relevant vault skill, including
# voice guides, platform-specific skill files, and applicable brand files).
sys.path.insert(0, str(Path(__file__).resolve().parent))
import social_checks  # noqa: E402
RECEIPT_TTL_H = 24

# Story layer (Storyworthy method, integrated as an optional writing layer).
# Offer the story layer as one optional writing system
# among several available writing paths. Load it only on the story route
# (talks, toasts) or when `voice --system storyworthy-five-second-moment` picks it. Every writing pack ends with the
# writing-paths menu (writing_systems.py menu) so the path is always offered.
STORY = VOICE_DIR / "story.md"
WRITING_SYSTEMS = Path(__file__).resolve().parents[2] / "create" / "writing-systems" / "scripts" / "writing_systems.py"


def _ws():
    import importlib.util
    spec = importlib.util.spec_from_file_location("writing_systems", WRITING_SYSTEMS)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

# channel -> (voice family, ordered files). Earlier files outrank later ones.
VOICE_ROUTES = {
    "linkedin": ("social", [GUIDE, VOICE_DIR / "core.md", VOICE_DIR / "linkedin.md"]),
    "x": ("social", [GUIDE, VOICE_DIR / "core.md", VOICE_DIR / "x.md"]),
    "facebook": ("social", [GUIDE, VOICE_DIR / "core.md", VOICE_DIR / "linkedin.md"]),
    "threads": ("social", [GUIDE, VOICE_DIR / "core.md", VOICE_DIR / "x.md"]),
    "instagram": ("social", [GUIDE, VOICE_DIR / "core.md", VOICE_DIR / "linkedin.md"]),
    "blog": ("longform", [GUIDE, VOICE_DIR / "core.md", VOICE_DIR / "blog.md"]),
    "article": ("longform", [GUIDE, VOICE_DIR / "core.md", VOICE_DIR / "blog.md"]),
    "email": ("email", [EMAIL_VOICE, GUIDE, VOICE_DIR / "core.md", VOICE_DIR / "email.md"]),
    "slack": ("chat", [GUIDE, VOICE_DIR / "core.md"]),
    "teams": ("chat", [GUIDE, VOICE_DIR / "core.md"]),
    "chat": ("chat", [GUIDE, VOICE_DIR / "core.md"]),
    # Talks, toasts, speeches and rewrites of Atlas/Stories notes.
    "story": ("longform", [GUIDE, VOICE_DIR / "core.md", STORY]),
    # Written in the customer's or YourProduct's voice, not Owner's (customer-story skill).
    "customer-story": ("brand", [PRODUCT_VOICE, YOURCO_STORIES]),
    "product-brand": ("brand", [PRODUCT_VOICE]),
}
ROUTE_ALIASES = {"speech": "story", "talk": "story", "toast": "story", "twitter": "x", "x-article": "article", "longform": "blog", "other": "chat", "discord": "chat"}


def route(channel):
    ch = ROUTE_ALIASES.get((channel or "").lower(), (channel or "").lower())
    if ch not in VOICE_ROUTES:
        raise SystemExit(f"unknown voice channel {channel!r}; use one of: {', '.join(sorted(VOICE_ROUTES))}")
    return ch, VOICE_ROUTES[ch]


def _examples(channel, limit=4, max_words=260):
    """Real pieces that went out under their name, newest first. Spoken transcripts are not used:
    their speech is long and chained, their writing is short (guide, Spoken Sentence Structure)."""
    out = []
    corp = {"linkedin": "linkedin", "facebook": "linkedin", "instagram": "linkedin", "x": "x", "threads": "x"}.get(channel)
    finals = []
    if PIECES.exists():
        for p in PIECES.glob("*/final.txt"):
            if p.parent.name.split("-", 1)[0] == (corp or channel):
                finals.append(p)
    for p in sorted(finals, key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        out.append(("shipped and edited by them", p.read_text().strip()))
    if corp and len(out) < limit:
        raw = CORPUS / "raw" / "blotato_posts.json"
        if raw.exists():
            want = {"linkedin": "linkedin", "x": "twitter"}[corp]
            items = [i for i in json.loads(raw.read_text()) if i.get("platform") == want and i.get("text")
                     and (i.get("account") or {}).get("id") in ("YOUR_ACCOUNT_ID_1", "YOUR_ACCOUNT_ID_2") and not (i.get("account") or {}).get("subaccount")]
            for i in items[: limit - len(out)]:
                out.append(("published on their account", i["text"].strip()))
    trimmed = []
    for label, t in out:
        # Keep their line breaks: white space is part of their written voice.
        toks = re.split(r"(\s+)", t)
        kept, n = [], 0
        for tok in toks:
            if tok.strip():
                n += 1
                if n > max_words:
                    kept.append(" ...")
                    break
            kept.append(tok)
        trimmed.append((label, "".join(kept).strip()))
    return trimmed


def system_layer(system_id):
    """Layer file a picked writing system brings into the pack (lowest rank), or None."""
    if not system_id:
        return None
    sysd = {s["id"]: s for s in _ws().load()["systems"]}
    if system_id not in sysd:
        raise SystemExit(f"unknown writing system {system_id!r}; see writing_systems.py menu --channel <channel>")
    lay = sysd[system_id].get("layer")
    return VAULT / lay if lay else None


def voice_pack(channel, locked=None, system=None):
    """The one canonical voice pack. Returns (channel, family, text, files).
    system: a picked writing-system id; its layer (if any) loads last, below their guide."""
    ch, (family, files) = route(channel)
    lay = system_layer(system)
    if lay and lay not in files:
        files = list(files) + [lay]
    parts, used = [], []
    for i, f in enumerate(files):
        if not f.exists():
            raise SystemExit(f"voice file missing: {f}")
        body = f.read_text()
        used.append({"path": str(f.relative_to(VAULT)), "sha256": hashlib.sha256(body.encode()).hexdigest()})
        rank = "AUTHORITATIVE" if i == 0 else "supporting"
        parts.append(f"=== {rank}: {f.relative_to(VAULT)} ===\n{body.strip()}")
    if family != "brand":
        ex = _examples(ch)
        if ex:
            parts.append("=== Examples of what has gone out under their name (match this, do not copy it) ===\n"
                         + "\n\n".join(f"[{lab}]\n{t}" for lab, t in ex))
    if lay:
        parts.append(f"=== PATH PICKED: {system}. The layer above applies to this piece only; their guide still outranks it. ===")
    if locked:
        parts.append("=== Locked lines (their own words or lines they approved; keep verbatim, never cut or rewrite) ===\n"
                     + "\n".join(f"- {l}" for l in locked))
    return ch, family, "\n\n".join(parts), used


def voice_file(channel):
    """Back-compat name used by the judges. Now returns the full canonical pack, not the thin layer."""
    try:
        return voice_pack(channel)[2]
    except SystemExit:
        return voice_pack("chat")[2]


def read_locked(path):
    if not path:
        return []
    return [l.strip().lstrip("-* ").strip() for l in Path(path).read_text().splitlines() if l.strip()]


def skill_pack(ch, brand=None):
    """Platform skill, shared social skills and brand files for a social channel: (text, files)."""
    parts, used = [], []
    for rel in social_checks.required_files(ch, brand=brand):
        f = VAULT / rel
        if not f.exists():
            raise SystemExit(f"skill or brand file missing: {rel}")
        body = f.read_text()
        used.append({"path": rel, "sha256": hashlib.sha256(body.encode()).hexdigest()})
        parts.append(f"=== SKILL / BRAND (run every step): {rel} ===\n{body.strip()}")
    return "\n\n".join(parts), used


def cmd_voice(a):
    locked = read_locked(a.locked)
    system = getattr(a, "system", None)
    ch, family, text, used = voice_pack(a.channel, locked, system)
    skills_used = []
    if family == "social":
        stext, skills_used = skill_pack(ch, getattr(a, "brand", None))
        text = text + "\n\n" + stext
    if family in ("social", "longform"):
        # Every writing entry point offers the menu of writing paths.
        text = text + "\n\n" + _ws().menu_text(ch, picked=system)
    sha = hashlib.sha256(text.encode()).hexdigest()
    at = now()
    rid = hashlib.sha256((sha + at).encode()).hexdigest()[:12]
    VOICE_RECEIPTS.mkdir(parents=True, exist_ok=True)
    (VOICE_RECEIPTS / f"{rid}.json").write_text(json.dumps(
        {"id": rid, "at": at, "channel": ch, "family": family, "pack_sha256": sha, "files": used,
         "locked": locked, "task": a.task or "", "brand": getattr(a, "brand", None) or "", "system": system or "",
         "skills_loaded": skills_used}, indent=2))
    log({"at": at, "event": "voice", "id": rid, "channel": ch, "task": a.task or ""})
    print(text)
    print(f"\n=== END OF VOICE PACK ===\nVOICE RECEIPT: {rid}  (channel {ch}; pass --voice-receipt {rid} to `voice_lab.py slop`)")


def voice_receipt(rid, channel=None):
    """Return the receipt dict if it exists, is fresh and fits the channel's family, else None."""
    if not rid or not re.fullmatch(r"[0-9a-f]{12}", rid):
        return None
    p = VOICE_RECEIPTS / f"{rid}.json"
    if not p.exists():
        return None
    rec = json.loads(p.read_text())
    try:
        age = datetime.datetime.now().astimezone() - datetime.datetime.fromisoformat(rec["at"])
    except Exception:
        return None
    if age > datetime.timedelta(hours=RECEIPT_TTL_H):
        return None
    if channel:
        try:
            _, (fam, _) = route(channel)
        except SystemExit:
            return None
        if fam != rec.get("family"):
            return None
    return rec


JUDGE_PROMPT = """You are the voice judge for the owner. You never rewrite the draft.
Voice rules (measured from their real writing):
---
{voice}
---
Draft ({channel}, round {round} of 3):
---
{draft}
---
Return ONLY JSON with two keys:
"fixes": the 3 most important fixes, each {{"quote": exact text from the draft, "problem": short, "fix": short}}.
  Where the draft needs an opinion only Owner can give, the fix is the literal placeholder [YOUR TAKE: <question>]. Never invent their opinion, story or number.
"predictions": up to 8 edits you predict Owner will make before publishing, each {{"quote": exact text from the draft they will change or delete, "why": short}}.
"""


def run_claude(prompt, job='voice-lab'):
    sys.path.insert(0, str(VAULT / "x_System/Assistant/router"))
    from scheduled_worker import managed_text
    try:
        return managed_text(prompt,job,model="opus")
    except RuntimeError as exc:
        raise SystemExit("judge held: no verified subscription") from exc


def parse_json(s):
    m = re.search(r"\{.*\}", s, re.S)
    return json.loads(m.group(0)) if m else {"fixes": [], "predictions": []}


def cmd_judge(a):
    d = piece_dir(a.id)
    meta = json.loads((d / "meta.json").read_text())
    drafts = sorted(d.glob("draft-*.txt"), key=lambda p: int(p.stem.split("-")[1]))
    if not drafts:
        raise SystemExit("capture a draft first")
    rnd = len(list(d.glob("judge-*.json"))) + 1
    if rnd > 3:
        print(json.dumps({"ok": False, "reason": "max 3 judge rounds reached; ship to Owner as is"}))
        return
    draft = drafts[-1].read_text()
    out = parse_json(run_claude(JUDGE_PROMPT.format(voice=voice_file(meta["channel"]), channel=meta["channel"], round=rnd, draft=draft)))
    (d / f"judge-{rnd}.json").write_text(json.dumps({"fixes": out.get("fixes", [])}, indent=2))
    preds = out.get("predictions", [])
    if rnd == 1 or not (d / "predictions.sealed.json").exists():
        blob = json.dumps({"at": now(), "draft": drafts[-1].name, "predictions": preds}, indent=2)
        (d / "predictions.sealed.json").write_text(blob)
        meta["predictions_sha"] = hashlib.sha256(blob.encode()).hexdigest()
        (d / "meta.json").write_text(json.dumps(meta, indent=2))
    log({"at": now(), "event": "judge", "id": a.id, "round": rnd})
    print(json.dumps({"round": rnd, "fixes": out.get("fixes", [])}, indent=2))


def cmd_reveal(a):
    d = piece_dir(a.id)
    sp, fp = d / "predictions.sealed.json", d / "final.txt"
    if not (sp.exists() and fp.exists()):
        raise SystemExit("need sealed predictions and a final")
    blob = sp.read_text()
    meta = json.loads((d / "meta.json").read_text())
    if meta.get("predictions_sha") and hashlib.sha256(blob.encode()).hexdigest() != meta["predictions_sha"]:
        raise SystemExit("sealed predictions were modified; refusing to score")
    final = fp.read_text()
    preds = json.loads(blob)["predictions"]
    hits = [p for p in preds if p.get("quote") and p["quote"].strip() not in final]
    rate = round(len(hits) / len(preds), 4) if preds else None
    meta["prediction_hit_rate"] = rate
    (d / "meta.json").write_text(json.dumps(meta, indent=2))
    log({"at": now(), "event": "reveal", "id": a.id, "hit_rate": rate})
    print(json.dumps({"id": a.id, "predicted": len(preds), "hit": len(hits), "hit_rate": rate}))


def corpus_sources():
    """Text that is Owner's own words. Spoken transcripts, stories, published posts."""
    for p in VAULT.glob("**/*.md"):
        s = str(p)
        if "/.git/" in s or "/x_System/Skills/" in s or "/node_modules/" in s:
            continue
        try:
            t = p.read_text(errors="ignore")
        except Exception:
            continue
        if "## Original Transcript" in t:
            body = t.split("## Original Transcript", 1)[1]
            body = re.split(r"\n## ", body, maxsplit=1)[0]
            yield "spoken", p, body
        elif "/Atlas/Stories/" in s:
            yield "stories", p, t
        elif "/Social Media/LinkedIn/" in s and "status: published" in t:
            yield "linkedin", p, t
        elif "/Social Media/X/" in s and "status: published" in t:
            yield "x", p, t
    raw = CORPUS / "raw" / "blotato_posts.json"
    if raw.exists():
        for i in json.loads(raw.read_text()):
            acct = (i.get("account") or {})
            ch = {"linkedin": "linkedin", "twitter": "x"}.get(i.get("platform"))
            if ch and acct.get("id") in ("YOUR_ACCOUNT_ID_1", "YOUR_ACCOUNT_ID_2") and not acct.get("subaccount") and i.get("text"):
                yield ch, raw, i["text"]
    for p in PIECES.glob("*/final.txt") if PIECES.exists() else []:
        mp = p.parent / "meta.json"
        if mp.exists():
            ch = json.loads(mp.read_text()).get("channel")
        else:
            # A final written without `capture` has no meta.json; infer the channel from the id prefix.
            ch = p.parent.name.split("-", 1)[0]
            print(f"warning: {p.parent.name} has final.txt but no meta.json; channel inferred as {ch}", file=sys.stderr)
        if ch in ("linkedin", "x", "blog", "email"):
            yield ch, p, p.read_text()


def cmd_corpus(a):
    CORPUS.mkdir(parents=True, exist_ok=True)
    buckets = collections.defaultdict(list)
    seen = set()
    for ch, p, t in corpus_sources():
        h = hashlib.sha256(t.strip().encode()).hexdigest()
        if h in seen:
            continue
        seen.add(h)
        t = re.sub(r"^---\n.*?\n---\n", "", t, flags=re.S)
        buckets[ch].append(f"\n\n<<< {p.relative_to(VAULT) if p.is_relative_to(VAULT) else p} >>>\n{t.strip()}")
    stats = {}
    for ch, parts in buckets.items():
        txt = "".join(parts)
        (CORPUS / f"{ch}.txt").write_text(txt)
        stats[ch] = {"docs": len(parts), "words": len(re.findall(r"\w+", txt))}
    (CORPUS / "stats.json").write_text(json.dumps({"built": now(), "channels": stats}, indent=2))
    print(json.dumps(stats, indent=2))


def cmd_banlist(a):
    txt = " ".join((p.read_text(errors="ignore") for p in CORPUS.glob("*.txt"))).lower()
    counts = {w: len(re.findall(r"\b" + re.escape(w) + r"\b", txt)) for w in AI_TELLS}
    banned = sorted(w for w, c in counts.items() if c == 0)
    allowed = {w: c for w, c in sorted(counts.items(), key=lambda x: -x[1]) if c > 0}
    (CORPUS / "banlist.json").write_text(json.dumps({"built": now(), "banned": banned, "used_by_owner": allowed}, indent=2))
    print(json.dumps({"banned": len(banned), "used_by_owner": allowed}, indent=2))


def cmd_weekly(a):
    res = cmd_score(a)
    since = datetime.datetime.now().astimezone() - datetime.timedelta(days=7)
    removed = collections.Counter()
    pieces_with = collections.defaultdict(set)
    hit_rates = []
    for meta, first, last, final, d in load_pairs():
        if meta.get("prediction_hit_rate") is not None:
            hit_rates.append(meta["prediction_hit_rate"])
        sm = difflib.SequenceMatcher(a=words(last), b=words(final), autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op in ("delete", "replace"):
                frag = " ".join(words(last)[i1:i2]).lower()[:60]
                if frag.strip():
                    removed[frag] += 1
                    pieces_with[frag].add(meta["id"])
    recurring = [(f, len(ids)) for f, ids in pieces_with.items() if len(ids) >= 3]
    day = datetime.date.today().isoformat()
    out = VAULT / "x_System/Assistant/voice-lab/reports" / f"Voice Lab Weekly {day}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Voice Lab Weekly {day}", "", "## Edit rate by channel", ""]
    lines += [f"- {c}: {v['mean_edit_rate']:.1%} over {v['pieces']} pieces" for c, v in res.items()] or ["- No draft and final pairs yet."]
    lines += ["", "## Prediction hit rate", "", f"- {sum(hit_rates)/len(hit_rates):.1%} over {len(hit_rates)} pieces" if hit_rates else "- None scored yet."]
    lines += ["", "## Proposed rules (held across 3 or more pieces, need Owner's approval)", ""]
    lines += [f"- They remove or rewrites \"{f}\" ({n} pieces)" for f, n in sorted(recurring, key=lambda x: -x[1])[:15]] or ["- None yet. A pattern from one or two pieces stays a hypothesis."]
    out.write_text("\n".join(lines) + "\n")
    print(str(out))


# ---- Editorial quality gate ----
# Judge-based, not a phrase list. Two independent judge samples read how the post sounds; either FAIL vetoes.
# A PASS writes a receipt keyed by sha256 of the exact stripped bytes. blotato post.py refuses to publish
# without a PASS receipt for every text it sends.
SLOP_DIR = DATA / "slop-receipts"

# Order of authority: (1) the owner's locked lines and own words, (2) their voice guide and
# examples of their real writing, (3) the generic AI-tell list. The judge serves their voice; it never overrides it.
SLOP_PROMPT = """You are an editorial reviewer evaluating a draft for clarity, specificity and consistency
with the author's voice guide below. Base your judgment on the guide rather than generic taste.

Order of authority, highest first:
1. LOCKED LINES (listed at the end of the voice pack, if any): their own words or lines they approved. They pass by
   definition. Never flag one as a failure. If you think one hurts the piece, put it in "guide_conflicts", not "flags".
2. HIS VOICE GUIDE and the examples of what has gone out under their name. If the guide permits or prescribes a device
   (for example "The blunt value statement", "Hook the reader early with a question or bold statement", sentence
   fragments for emphasis, the compressed narrative), it is not a tell when it fits.
3. Known generic tells, as EXAMPLES only (the principle: does it sound like a person who did the thing, or like a model
   performing insight?): staged "not X, it is Y" reveals; rhythmic triads; parallel aphorisms and aphorism closers;
   rhetorical-question endings; manifesto bullets; grandiose abstractions with no concrete detail carrying them;
   slogans a reader could paste under any founder's name.
A piece may use one deliberate device if the rest is concrete and plain. Several devices, or a slogan as the hook, fails.
Also fail clear breaks of the guide itself (for example a bookend summary close, a mirror opening, corporate words from
its avoided list, a tease that points the reader away instead of delivering the value).

Every flag must name the guide line or generic tell it rests on. Where the guide and the generic list disagree, the guide
wins: do not flag it, and record the disagreement in "guide_conflicts".

Voice pack (their guide first, then measured layers, examples and locked lines):
---
{voice}
---
Piece ({channel}):
---
{draft}
---
Return ONLY JSON: {{"verdict": "PASS" or "FAIL", "reason": one sentence,
"flags": [{{"quote": exact text from the piece, "tell": short name, "basis": "guide: <short quote of the guide line>" or "generic: <tell>", "why": short}}],
"guide_conflicts": [{{"quote": exact text, "note": short}}]}}"""


def _canon(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _hits_locked(quote, locked):
    q = _canon(quote)
    if not q:
        return False
    for l in locked:
        c = _canon(l)
        if c and (q in c or c in q):
            return True
    return False


def apply_authority(sample, locked):
    """Deterministic backstop for the order of authority: a flag on a locked line never vetoes.
    It moves to guide_conflicts, and a FAIL that rested only on such flags becomes PASS."""
    flags = sample.get("flags") or []
    keep, moved = [], []
    for f in flags:
        (moved if _hits_locked(f.get("quote", ""), locked) else keep).append(f)
    out = dict(sample)
    out["flags"] = keep
    out["guide_conflicts"] = list(sample.get("guide_conflicts") or []) + [
        {"quote": f.get("quote", ""), "note": "judge flagged a locked line; locked lines outrank the checker"} for f in moved]
    if str(sample.get("verdict", "")).upper() == "FAIL" and moved and not keep:
        out["verdict"] = "PASS"
        out["reason"] = (sample.get("reason", "") + " [overridden: every flag was on a locked line]").strip()
    return out


def _norm(t):
    return t.strip()


def slop_sha(text):
    return hashlib.sha256(_norm(text).encode()).hexdigest()


def recent_double_pass(sha, key):
    """A retry may reuse the last successful check, not extend its lifetime."""
    try:
        raw = (SLOP_DIR / f"{sha}.json").read_bytes()
        rec = json.loads(raw)
        if not isinstance(rec, dict) or rec.get("review_key") != key or rec.get("sha256") != sha:
            return None
        if rec.get("samples") != ["PASS", "PASS"] or rec.get("verdict") != "PASS":
            return None
        age = datetime.datetime.now().astimezone() - datetime.datetime.fromisoformat(rec["at"])
        if not 0 <= age.total_seconds() < 600:
            return None
        # A subsequent failed recheck must invalidate even a still-fresh receipt.
        for line in reversed(LEDGER.read_text().splitlines()):
            event = json.loads(line)
            if event.get("event") == "slop" and event.get("sha256") == sha:
                if event.get("verdict") == "PASS" and event.get("receipt_digest") == hashlib.sha256(raw).hexdigest():
                    return rec
                break
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return None


def cmd_slop(a):
    text = read_text(a)
    ch, _ = route(a.channel or "linkedin")
    vr = voice_receipt(a.voice_receipt, ch)
    if not vr:
        print(json.dumps({"verdict": "HOLD", "reason": "voice guide not loaded for this run. First run: python3 "
                          "x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel " + ch +
                          " [--locked <file>], read the whole pack, write from it, then pass --voice-receipt <id> here."}))
        sys.exit(4)
    if vr.get("family") == "social":
        miss = social_checks.missing_skills(vr, ch, text)
        if miss:
            print(json.dumps({"verdict": "HOLD", "reason": "platform skill or brand files not loaded for this run: "
                              + "; ".join(miss) + ". Rerun voice_lab.py voice --channel " + ch
                              + (" --brand yourproduct" if social_checks.PRODUCT_RX.search(text) else "")
                              + ", read every file it prints, run every step, then pass the new receipt."}))
            sys.exit(4)
        probs = social_checks.problems(text)
        if probs:
            print(json.dumps({"verdict": "FAIL", "reason": "social post rules", "flags": probs}, indent=2))
            log({"at": now(), "event": "slop", "sha256": slop_sha(text), "verdict": "FAIL", "rules": [p["rule"] for p in probs]})
            sys.exit(3)
    locked = list(vr.get("locked") or []) + read_locked(a.locked)
    _, _, pack, _ = voice_pack(ch, locked, vr.get("system") or None)
    prompt = SLOP_PROMPT.format(voice=pack, channel=ch, draft=_norm(text))
    sha = slop_sha(text)
    key = hashlib.sha256(json.dumps([text, ch, vr["id"], locked, pack, prompt,
                                    hashlib.sha256(Path(__file__).read_bytes()).hexdigest()],
                                   sort_keys=True).encode()).hexdigest()
    prior = None if getattr(a, "fresh", False) else recent_double_pass(sha, key)
    if prior:
        log({"at": now(), "event": "slop_reuse", "sha256": sha, "calls_avoided": 2})
        print(json.dumps(dict(prior, reused=True), indent=2))
        sys.exit(0)
    samples = []
    for i in range(2):
        try:
            samples.append(apply_authority(parse_json(run_claude(prompt)), locked))
        except SystemExit as e:
            samples.append({"verdict": "ERROR", "reason": str(e), "flags": []})
    verdicts = [str(s.get("verdict", "ERROR")).upper() for s in samples]
    verdict = "PASS" if all(v == "PASS" for v in verdicts) else ("FAIL" if "FAIL" in verdicts else "HOLD")
    seen, flags = set(), []
    for s in samples:
        for f in s.get("flags", []) or []:
            q = (f.get("quote") or "").strip()
            if q and q not in seen:
                seen.add(q); flags.append(f)
    conflicts = []
    for s in samples:
        for c in s.get("guide_conflicts", []) or []:
            if (c.get("quote") or "").strip() not in {x.get("quote") for x in conflicts}:
                conflicts.append(c)
    rec = {"at": now(), "sha256": sha, "review_key": key, "channel": ch, "verdict": verdict, "samples": verdicts,
           "reasons": [s.get("reason", "") for s in samples], "flags": flags, "guide_conflicts": conflicts,
           "voice_receipt": vr["id"], "voice_pack_sha256": hashlib.sha256(pack.encode()).hexdigest()}
    SLOP_DIR.mkdir(parents=True, exist_ok=True)
    event = {"at": now(), "event": "slop", "sha256": sha, "verdict": verdict}
    if verdict == "PASS":
        raw = json.dumps(rec, indent=2).encode()
        (SLOP_DIR / f"{sha}.json").write_bytes(raw)
        event["receipt_digest"] = hashlib.sha256(raw).hexdigest()
    log(event)
    print(json.dumps(rec, indent=2))
    sys.exit(0 if verdict == "PASS" else 3)


def slop_receipt_ok(text):
    p = SLOP_DIR / f"{slop_sha(text)}.json"
    if not p.exists():
        return False
    try:
        rec = json.loads(p.read_text())
    except Exception:
        return False
    # A PASS counts only if the judge read the full voice pack.
    # Reject receipts based on a partial pack.
    if not (rec.get("verdict") == "PASS" and bool(rec.get("voice_pack_sha256")) and bool(rec.get("voice_receipt"))):
        return False
    # A social PASS also needs the platform skill and brand files recorded as loaded,
    # and the text must pass the deterministic social rules (no UTM, no direction-as-copy).
    try:
        _, (fam, _) = route(rec.get("channel") or "")
    except SystemExit:
        fam = ""
    if fam == "social":
        vrp = VOICE_RECEIPTS / f"{rec.get('voice_receipt')}.json"
        vr = json.loads(vrp.read_text()) if vrp.exists() else {}
        if social_checks.missing_skills(vr, rec.get("channel"), text) or social_checks.problems(text):
            return False
    return True


# ---- Paste-block gate. Manually pasted social copy bypasses post.py, so the
# Discord sender checks it instead: a copy block (between two separator lines of U+2501) whose heading names
# a social channel needs a voice-backed anti-slop PASS for its exact bytes. First-comment and link blocks
# are exempt. Called by discord-api/scripts/send_message.py; fails closed there.
SEP_RX = re.compile(r"^\s*━{5,}\s*$")
SOCIAL_HEAD_RX = re.compile(r"linkedin|\bx\b|tweet|x thread|facebook|instagram|threads|x article", re.I)


def paste_blocks(message):
    lines = message.splitlines()
    out, i = [], 0
    while i < len(lines):
        if SEP_RX.match(lines[i]):
            j = i + 1
            while j < len(lines) and not SEP_RX.match(lines[j]):
                j += 1
            if j >= len(lines):
                break
            head = ""
            for k in range(i - 1, -1, -1):
                if lines[k].strip():
                    head = lines[k].strip()
                    break
            out.append((head, "\n".join(lines[i + 1:j]).strip()))
            i = j + 1
        else:
            i += 1
    return out


def paste_gate(message):
    """(ok, reason). Blocks social copy blocks that have no voice-backed PASS receipt."""
    bad = []
    for head, body in paste_blocks(message):
        if SOCIAL_HEAD_RX.search(head) or re.search(r"comment", head, re.I):
            if social_checks.utm_hits(body):
                return False, ("BLOCKED (no-utm-in-social-posts): copy block " + repr(head[:60]) +
                               " carries a utm_ tracking parameter. Social posts and their comments use clean links.")
        if not SOCIAL_HEAD_RX.search(head) or re.search(r"comment|\blinks?\b", head, re.I):
            continue
        if len(body.split()) < 25:
            continue
        if not slop_receipt_ok(body):
            bad.append(head[:60])
    if bad:
        return False, ("BLOCKED (voice-first gate): copy block(s) " + "; ".join(repr(b) for b in bad) +
                       " have no voice-backed anti-slop PASS. Run voice_lab.py voice --channel <ch>, write from the pack, "
                       "then voice_lab.py slop --channel <ch> --voice-receipt <id> --file <exact block text> until PASS.")
    return True, ""


def cmd_slop_verify(a):
    ok = slop_receipt_ok(read_text(a))
    print(json.dumps({"ok": ok}))
    sys.exit(0 if ok else 3)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("capture"); c.add_argument("--id", required=True); c.add_argument("--channel", choices=CHANNELS, default="other")
    c.add_argument("--stage", choices=("draft", "final"), required=True); c.add_argument("--file"); c.add_argument("--url")
    sp.add_parser("score")
    j = sp.add_parser("judge"); j.add_argument("--id", required=True)
    r = sp.add_parser("reveal"); r.add_argument("--id", required=True)
    sp.add_parser("corpus"); sp.add_parser("banlist"); sp.add_parser("weekly")
    sl = sp.add_parser("slop", help="anti-slop gate: two judge samples, PASS writes a receipt for the exact bytes")
    sl.add_argument("--file"); sl.add_argument("--channel", default="linkedin")
    sl.add_argument("--voice-receipt", help="id printed by `voice_lab.py voice`; required")
    sl.add_argument("--fresh", action="store_true", help="force two new samples even on an identical retry")
    sl.add_argument("--locked", help="file of locked lines (one per line) the judge may never fail")
    sv = sp.add_parser("slop-verify", help="exit 0 only if a PASS receipt exists for these exact bytes")
    sv.add_argument("--file")
    vo = sp.add_parser("voice", help="STEP ONE of any writing as Owner: print the canonical voice pack for a channel and a receipt id")
    vo.add_argument("--channel", required=True, help=", ".join(sorted(VOICE_ROUTES)))
    vo.add_argument("--locked", help="file of locked lines (their words or approved lines), one per line")
    vo.add_argument("--task", help="short label for the log")
    vo.add_argument("--brand", choices=sorted(social_checks.BRAND_FILES), help="brand files to load (auto-required when the text names YourProduct)")
    vo.add_argument("--system", help="writing path picked for this piece (writing_systems.py menu); loads its layer, e.g. storyworthy-five-second-moment")
    a = ap.parse_args()
    {"capture": cmd_capture, "score": cmd_score, "judge": cmd_judge, "reveal": cmd_reveal,
     "corpus": cmd_corpus, "banlist": cmd_banlist, "weekly": cmd_weekly,
     "slop": cmd_slop, "slop-verify": cmd_slop_verify, "voice": cmd_voice}[a.cmd](a)


if __name__ == "__main__":
    main()
