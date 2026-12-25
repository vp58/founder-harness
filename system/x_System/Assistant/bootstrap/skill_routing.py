"""Shared skill-routing library: subjects, trigger phrases, entity detection, resolution.

Used by build_triggers.py (writes Grok trigger files), build_skills.py (subjects in
RESOLVER.md) and resolver.py (simulator, golden tests, lint, match logging).
Config: x_System/Assistant/bootstrap/skill_subjects.yaml. Stdlib + pyyaml only.
Routing safeguards:
no 60-char truncation, generic phrases shared by more than MAX_SHARE skills dropped,
subject phrases added, aliases for duplicate skill names.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import yaml

import build_skills as b

CONFIG = Path(__file__).with_name("skill_subjects.yaml")
MAX_SHARE = 8
MAX_LEN = 120
STOP = set("a an the and or of to for in on with by from is are be this that it its as at any all into use when via your their our not no do does run runs using used every each one per vs than then also only".split())
SPLIT = re.compile(r"\b(?:and|or|the|a|an|of|to|for|in|on|with|by|from|into|via|is|are|be|this|that|it|its|as|at|then|when|so|not|every|each|any|all|use|run|runs|uses|using|before|after|than|only|also|never|always|without|per|if|who|which|what|where|while|until|do|does|his|her|their|our|we|you|they|them|owner|owner's|s)\b|[.,;:!?()\[\]/\"]")
SUBJECT_PHRASES = {
    "person": ["a person", "a person comes up", "person named", "someone named", "a contact", "a lead", "recipient", "draft to a person", "recap for a person", "follow up with a person"],
    "company": ["a company", "a company comes up", "company named", "an organization", "an agency", "a business", "an account"],
    "customer": ["a customer", "customer account", "paid account", "paying customer", "existing customer", "client account"],
    "vendor": ["a vendor", "vendor named", "supplier", "a tool we pay for"],
    "contract": ["a contract", "contract named", "agreement", "msa", "sow", "nda"],
    "invoice": ["an invoice", "invoice", "a bill", "overdue payment"],
    "deal": ["a deal", "deal stage", "opportunity", "pipeline deal"],
    "investor": ["an investor", "investor named", "capital call"],
    "meeting": ["a meeting", "a call", "meeting with", "call with", "after the call", "before the meeting"],
}


@lru_cache(maxsize=1)
def config() -> dict:
    return b.only_installed(yaml.safe_load(CONFIG.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def active() -> list[dict]:
    return [r for r in b.records() if r["status"].lower() not in b.INACTIVE]


def subjects_for(rec: dict) -> list[str]:
    fm = rec.get("_subjects")
    if fm:
        return [str(s).strip().lower() for s in (fm if isinstance(fm, list) else str(fm).split(","))]
    return list(config()["subjects"].get(rec["path"], []) or [])


def clean(s: str) -> str:
    s = str(s).lower().replace("\u2014", ", ").replace("\u2013", "-")
    s = s.replace("commissions", "bonuses").replace("commission", "bonus")
    s = re.sub(r"[`*_\[\]()<>{}|#]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .,:;-'\"")
    return s


def ok(s: str) -> bool:
    return 2 < len(s) <= MAX_LEN and "asana" not in s and not re.fullmatch(r"[\d\W]+", s)


def chunks(desc: str) -> list[str]:
    out = []
    for c in SPLIT.split(clean(desc)):
        c = c.strip(" -'")
        w = c.split()
        if 1 <= len(w) <= 4 and len(c) > 3 and not re.search(r"\d{4}", c):
            out.append(c)
    return out


def _raw_terms(r: dict) -> tuple[list[str], set[str], list[str]]:
    """Return (terms, protected) for one skill. Protected terms survive the share filter."""
    cfg = config()
    path, name = r["path"], r["name"]
    body = (b.SKILLS / path / "SKILL.md").read_text(errors="replace")
    nm = clean(name.replace("-", " ").replace("_", " "))
    segs = [clean(p.replace("-", " ")) for p in path.split("/")]
    curated = [clean(t) for t in cfg["curated_triggers"].get(path, [])]
    own = [nm, clean(path.replace("/", " ")), segs[-1]] + ([f"{segs[-2]} {segs[-1]}"] if len(segs) > 1 else [])
    subj = [p for s in subjects_for(r) for p in SUBJECT_PHRASES.get(s, [])] + [f"subject: {s}" for s in subjects_for(r)]
    protected = set(curated) | set(own) | set(subj)
    terms = curated + own + subj
    trig = r["_triggers"]
    if isinstance(trig, str):
        trig = re.split(r"[;,\n]", trig)
    terms += [clean(str(t)) for t in trig]
    desc = r["_desc"]
    terms += [clean(q) for q in re.findall(r"[\"\u201c]([^\"\u201d]{3,80})[\"\u201d]", desc)]
    for m in re.finditer(r"^#+\s*(when|trigger|use (this|when)|invoke|common triggers)[^\n]*\n(.*?)(?=^#)", body, re.I | re.M | re.S):
        for line in m.group(3).splitlines():
            line = line.strip()
            if line.startswith(("-", "*")):
                terms += [clean(x) for x in re.split(r"[;,]", line[1:])]
    for block in re.findall(r"^\*\*Common triggers:\*\*\n((?:- .*\n)+)", body, re.M):
        terms += [clean(x[2:]) for x in block.splitlines()]
    terms += chunks(desc)[:25]
    for tok in sorted(set(re.findall(r"[a-z0-9]+", (nm + " " + desc).lower()))):
        terms += cfg["synonyms"].get(tok, [])
    terms += [f"run {nm}", f"use the {nm} skill", f"{nm} workflow"]
    bt = re.sub(r"^---.*?---", "", body, flags=re.S)[:5000]
    extra = [clean(h) for h in re.findall(r"^#{1,3}\s+(.*)$", bt, re.M)] + chunks(re.sub(r"`[^`]*`|\S*/\S*", "", bt))
    seen: list[str] = []
    fill: list[str] = []
    for t in extra:
        t = clean(t)
        if ok(t) and len(t.split()) >= 2 and t not in fill:
            fill.append(t)
    for t in terms:
        t = clean(t)
        if ok(t) and t not in seen and not t.startswith(("step ", "phase ", "output", "notes", "references", "example")):
            seen.append(t)
    return seen, protected, fill


@lru_cache(maxsize=1)
def trigger_index() -> dict[str, list[str]]:
    """path -> trigger phrases, after dropping generic phrases shared by > MAX_SHARE skills."""
    raw = {r["path"]: _raw_terms(r) for r in active()}
    # Share is counted on the stemmed form, so "send", "sends" and "sending" count as one phrase.
    share = Counter(k for terms, _, fill in raw.values() for k in {skey(t) for t in set(terms) | set(fill)})
    out = {}
    for path, (terms, prot, fill) in raw.items():
        keep = [t for t in terms if t in prot or share[skey(t)] <= MAX_SHARE]
        for t in fill:  # backfill body phrases until the skill has at least 18
            if len(keep) >= 18:
                break
            if t not in keep and share[skey(t)] <= MAX_SHARE:
                keep.append(t)
        out[path] = keep[:60]
    return out


def skey(t: str) -> str:
    return " ".join(toks(t))


def canonical(path: str) -> str:
    return config().get("aliases", {}).get(path, path)


# ---------- matching ----------

def stem(w: str) -> str:
    w = w.lower().strip("'")
    for suf, rep in (("ies", "y"), ("ing", ""), ("ied", "y"), ("ed", ""), ("es", ""), ("s", "")):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)] + rep
    return w


def toks(s: str) -> list[str]:
    return [stem(t) for t in re.findall(r"[a-z0-9][a-z0-9+']*", s.lower())]


def _contains(hay: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return n > 0 and any(hay[i:i + n] == needle for i in range(len(hay) - n + 1))


@lru_cache(maxsize=1)
def _phrase_table() -> list[tuple[list[str], str, str]]:
    rows = []
    for path, terms in trigger_index().items():
        for t in terms:
            if t.startswith("subject: "):
                continue
            tk = toks(t)
            if not tk or (len(tk) == 1 and len(tk[0]) < 4):
                continue
            rows.append((tk, path, t))
    return rows


@lru_cache(maxsize=1)
def _common_words() -> frozenset:
    low, cap = Counter(), Counter()
    for r in active():
        t = (b.SKILLS / r["path"] / "SKILL.md").read_text(errors="replace")
        low.update(re.findall(r"(?<![A-Za-z])[a-z][a-z'-]+", t))
        cap.update(w.lower() for w in re.findall(r"(?<![A-Za-z])[A-Z][a-z'-]+", t))
    # Common word: seen lowercase at least 3 times and not mostly capitalized (names are).
    return frozenset(w for w, n in low.items() if n >= 3 and cap[w] < 2 * n)


@lru_cache(maxsize=1)
def _atlas() -> tuple[dict, dict]:
    def names(d):
        p = b.rs.VAULT / d
        return {f.stem.lower(): f.stem for f in p.glob("*.md")} if p.exists() else {}
    return names("Atlas/People"), names("Atlas/Companies")


FIRST_NAMES = set("""john tom dan matt mark donald steven paul andy josh timothy tim ronald jeffrey jeff ryan gary nick eric larry benjamin ben samuel sam gregory greg frank alex jack dennis jerry tyler jose adam henry douglas peter kyle walter ethan harold roger noah gerald carl terry sean arthur jesse dylan joe jordan billy willie alan juan wayne roy ralph randy vincent elijah louis bobby phil johnny blake art bo mike jim bob bill rick
product_bot patricia linda elizabeth barbara susan karen nancy lisa betty sandra donna dorothy carol deborah rebecca sharon laura kathleen amy shirley angela helen anna pamela emma samantha christine debra catherine carolyn ruth maria heather diane virginia julie joyce victoria olivia kelly joan evelyn judith megan cheryl hannah martha jacqueline frances gloria ann teresa sara janice jean alice doris abigail julia judy grace denise amber marilyn beverly theresa sophia marie diana natalie isabella rose alexis jane kate""".split())


@lru_cache(maxsize=1)
def _first_names() -> frozenset:
    people, _ = _atlas()
    return frozenset(FIRST_NAMES | {n.split()[0] for n in people if len(n.split()) >= 2})


COMPANY_SUFFIX = re.compile(r"\b(inc|llc|ltd|corp|co|agency|group|labs|partners|capital|ventures|bank|insurance|mutual|collective|studio|studios|consulting|solutions|systems|technologies|media|health|energy|farm)\.?$", re.I)
GENERIC_DOMAINS = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "me.com", "proton.me"}
NOT_NAMES = {"i", "ps", "ai", "ok", "et", "am", "pm", "ceo", "cto", "vp", "p0", "p1", "mrr", "arr", "crm", "seo", "url", "api", "nda", "sow", "msa", "dpa", "kpi", "qa", "ui", "ux",
             "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
             "slack", "teams", "gmail", "attio", "hubspot", "zoom", "gong", "linkedin", "discord", "notion", "jira", "linear", "chartmogul", "apollo", "google", "youtube", "github", "yourproduct", "grok", "claude", "codex", "owner", "loom"}


def detect_entities(text: str) -> list[dict]:
    """Cheap local pass (no network): people, companies and typed cues in a task or message."""
    found: list[dict] = []
    seen = set()
    people, companies = _atlas()
    common = _common_words()
    low = text.lower()

    def add(kind, value, why):
        key = (kind, value.lower())
        if key not in seen:
            seen.add(key)
            found.append({"type": kind, "value": value, "why": why})

    for m in re.finditer(r"\b[\w.+-]+@([\w-]+(?:\.[\w-]+)+)\b", text):
        add("person", m.group(0), "email address")
        if m.group(1).lower() not in GENERIC_DOMAINS:
            add("company", m.group(1).lower(), "email domain")
    for m in re.finditer(r"\b(?:https?://)?(?:www\.)?([a-z0-9-]+\.(?:com|io|ai|co|net|org|st|app|dev))\b", low):
        if m.group(1) not in GENERIC_DOMAINS and "@" not in text[max(0, m.start() - 1):m.start()]:
            add("company", m.group(1), "domain")
    for key, name in people.items():
        if re.search(r"\b" + re.escape(key) + r"\b", low):
            add("person", name, "Atlas/People")
    for key, name in companies.items():
        if len(key) > 3 and re.search(r"\b" + re.escape(key) + r"\b", low):
            add("company", name, "Atlas/Companies")
    # Capitalized runs (works on Title Case task titles: common words are not names).
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9'&.-]*|[^A-Za-z0-9\s]+", text)
    run: list[str] = []
    prev = [""]

    def flush():
        if not run:
            return
        full = " ".join(run)
        if re.fullmatch(r"\d+(st|nd|rd|th)?", prev[0] or "x"):
            add("company", f"{prev[0]} {full}", "numbered name")
        elif len(run) > 1 and COMPANY_SUFFIX.search(full):
            core = list(run)
            while len(core) > 2 and core[0].lower() in common:
                core.pop(0)
            add("company", " ".join(core), "company suffix")
        else:
            core = list(run)
            while core and core[0].lower() in common:
                core.pop(0)
            while core and core[-1].lower() in common:
                core.pop()
            if core and (len(core) >= 2 or len(core[0]) >= 3):
                name = " ".join(core)
                nl = name.lower()
                if nl in people or nl in companies:
                    pass  # already routed by the Atlas pass (confident)
                elif 2 <= len(core) <= 3 and core[0].lower() in _first_names():
                    add("person", name, "full personal name")
                else:
                    # Any chance of a misclassification: run both research types.
                    add("person", name, "ambiguous proper noun")
                    add("company", name, "ambiguous proper noun")
        run.clear()

    for w in words:
        wl = w.lower().strip(".'")
        if w[:1].isupper() and wl not in NOT_NAMES:
            run.append(w.strip("."))
        else:
            flush()
            prev[0] = w
    flush()
    for kind, cues in config()["entity_cues"].items():
        for c in cues:
            if _contains(toks(low), toks(c)):
                add(kind, c, "cue word")
                break
    return found


def resolve(text: str) -> dict:
    """All matching skills: entity skills first, then action skills ranked by evidence."""
    ents = detect_entities(text)
    routes = config()["entity_routes"]
    prio = {k: i for i, k in enumerate(config().get("entity_priority", []))}
    ents = sorted(ents, key=lambda e: prio.get(e["type"], 99))
    order: list[str] = []
    why: dict[str, list[str]] = defaultdict(list)
    hay = toks(text)
    score: Counter = Counter()
    best: Counter = Counter()  # longest phrase each skill matched
    phrase_why: dict[str, list[str]] = defaultdict(list)
    for tk, path, phrase in _phrase_table():
        if _contains(hay, tk):
            p = canonical(path)
            score[p] += len(tk)
            best[p] = max(best[p], len(tk))
            phrase_why[p].append(f"phrase '{phrase}'")
    for e in ents:
        # The route order is the default. When the words themselves point at one of the
        # entity's skills ("sign the NDA" is an act, not a lookup), that skill goes first.
        for p in sorted(routes.get(e["type"], {}).get("skills", []), key=lambda s: -best[canonical(s)]):
            if p not in order:
                order.append(p)
            why[p].append(f"entity {e['type']}: {e['value']}")
    for p, w in phrase_why.items():
        why[p].extend(w)
    action = [p for p, _ in sorted(score.items(), key=lambda kv: (-kv[1], kv[0])) if p not in order]
    return {"entities": ents, "entity_skills": order, "action_skills": action, "skills": order + action, "why": dict(why)}
