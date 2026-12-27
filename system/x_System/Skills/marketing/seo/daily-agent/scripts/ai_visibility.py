#!/usr/bin/env python3
"""AI visibility for the daily agent: do AI answers name us, who do they name instead, and who came from them.

Built to measure
AI Overview clicks as a result of its own. Four reads, all free or on subscriptions we already have:

  google_ai   clicks and impressions from Google's AI answers, per site and page. Search Console API,
              scope generativeAi (Google opened it Dec 9, 2026; data from May 18, 2026). It gives no
              search terms and no position, and the normal totals already include these clicks.
  contacts    people HubSpot credits to an AI assistant (source AI_REFERRALS), classed and traced like
              search contacts. The search count (ORGANIC_SEARCH) leaves every one of them out.
  answers     HubSpot's AI answer tracker: 50 buyer questions, asked daily on ChatGPT, Gemini and
              Perplexity. It says how often we are named. Its API does not say who else was named.
  probe       fills that hole. Each day a few questions where we are often missing are asked once on Claude
              and once on ChatGPT (through Codex), and the products named and pages cited are kept in
              state/ai-answers.jsonl, so repeats build up over the weeks.

Do not use personalized probes to measure brand mention frequency. Account history can bias results,
so use a neutral measurement source. HubSpot owns that
number. The probe reports rivals and other people's pages only.

One answer is noise. A rival or page counts only when it repeats across answers. Reads the AIO outreach
state to say which cited pages that agent already works on. Never writes to it, pitches or sends.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
VAULT = HERE.parents[5]
AIO = VAULT / "x_System/Skills/marketing/aio-outreach/scripts"
STATE = VAULT / "x_System/Assistant/seo/daily-agent/state/ai-answers.jsonl"
OUTREACH = VAULT / "x_System/Assistant/aio-outreach/state/outreach_state.json"
for p in (HERE, AIO):
    if str(p) not in sys.path:
        sys.path.append(str(p))

PER_DAY = 4        # questions probed a day, so every weak question is asked about once a week
OFTEN = 0.8        # named in 80% or more of answers: held
WEAK = 0.5         # named in under half: somebody else is winning it, so find out who
US = re.compile(r"your\s*company|company\.example\b", re.I)
OURS = ("company.example", "site-b.example", "site-c.example", "product.example")


# ---------- Google's AI answers ----------
def google_ai(prop: str, today: dt.date) -> dict:
    import collect
    cur, prev = collect.windows(today)

    def pull(w, dims):
        body = {"startDate": str(w[0]), "endDate": str(w[1]), "dimensions": dims, "rowLimit": 25000,
                "dataState": "final", "scope": "generativeAi"}
        return collect.gsc().searchanalytics().query(siteUrl=prop, body=body).execute().get("rows", [])

    def tot(rows):
        return {"clicks": int(sum(r["clicks"] for r in rows)), "impressions": int(sum(r["impressions"] for r in rows))}
    now, was = tot(pull(cur, [])), tot(pull(prev, []))
    a = {r["keys"][0]: r for r in pull(cur, ["page"])}
    b = {r["keys"][0]: r for r in pull(prev, ["page"])}
    pages = [{"url": u, "clicks_now": int(a.get(u, {}).get("clicks", 0)), "clicks_prior": int(b.get(u, {}).get("clicks", 0)),
              "impr_now": int(a.get(u, {}).get("impressions", 0)), "impr_prior": int(b.get(u, {}).get("impressions", 0))}
             for u in set(a) | set(b)]
    return {"window": {"current": [str(x) for x in cur], "prior": [str(x) for x in prev]}, "now": now, "prior": was,
            "top_pages": sorted(pages, key=lambda p: (-p["clicks_now"], -p["impr_now"]))[:12],
            "losers": [p for p in sorted(pages, key=lambda p: p["clicks_now"] - p["clicks_prior"])[:8]
                       if p["clicks_now"] < p["clicks_prior"]]}


# ---------- HubSpot AI answer tracker ----------
def _t(run):
    raw = run.get("completedAt") or run.get("createdAt")
    return dt.datetime.fromisoformat(raw.replace("Z", "+00:00")) if raw else None


def score(prompt: str, runs: list[dict], now: dt.datetime) -> dict:
    """How often we are named over 28 days, and whether the last 14 days truly differ from the 14 before."""
    import aeo_volatility as aeo
    rows = [(_t(r), r.get("aiModel") or "UNKNOWN", (r.get("ownedMentions") or 0) > 0)
            for r in runs if r.get("state") == "COMPLETED" and _t(r)]
    rows = [r for r in rows if r[0] >= now - dt.timedelta(days=28)]
    cut = now - dt.timedelta(days=14)
    rate = lambda s: round(sum(x[2] for x in s) / len(s), 3) if s else None  # noqa: E731
    new, old = [r for r in rows if r[0] >= cut], [r for r in rows if r[0] < cut]
    ci = [aeo.wilson(sum(x[2] for x in s), len(s)) for s in (new, old)]
    move = None
    if new and old and (ci[0][0] > ci[1][1] or ci[0][1] < ci[1][0]):
        move = "up" if rate(new) > rate(old) else "down"
    return {"question": prompt, "answers": len(rows), "rate": rate(rows), "last14": rate(new), "prior14": rate(old),
            "move": move, "engines": {e: rate([r for r in rows if r[1] == e]) for e in sorted({r[1] for r in rows})}}


def answers() -> dict:
    import aeo_volatility as aeo
    tok = aeo.token()
    prompts = aeo.get("/prompts?limit=100", tok).get("results", [])
    with ThreadPoolExecutor(8) as ex:
        runs = list(ex.map(lambda p: aeo.get(f"/prompts/{p['id']}/runs?limit=100", tok).get("results", []), prompts))
    now = dt.datetime.now(dt.timezone.utc)
    qs = [score(p["prompt"], r, now) for p, r in zip(prompts, runs)]
    qs = sorted([q for q in qs if q["answers"]], key=lambda q: -q["rate"])
    if not qs:
        raise RuntimeError("AI answer tracker returned no finished answers in 28 days: no data, not a zero")
    newest = max(_t(r) for rr in runs for r in rr if _t(r))
    if now - newest > dt.timedelta(days=3):
        raise RuntimeError(f"AI answer tracker has not run since {newest:%Y-%m-%d}")
    return {"questions": qs, "often": sum(q["rate"] >= OFTEN for q in qs),
            "sometimes": sum(0.1 <= q["rate"] < OFTEN for q in qs), "rarely": sum(q["rate"] < 0.1 for q in qs)}


# ---------- who is named instead, and what is cited ----------
def load() -> list[dict]:
    return [json.loads(x) for x in STATE.read_text().splitlines() if x.strip()] if STATE.exists() else []


def pick(questions: list[dict], history: list[dict], n: int = PER_DAY) -> list[str]:
    """Weak or newly falling questions: longest since asked first, then the falling ones, then the closest to winning."""
    last = {}
    for h in history:
        if h.get("ok"):
            last[h["question"]] = max(last.get(h["question"], ""), h["date"])
    weak = [q for q in questions if q["rate"] < WEAK or q.get("move") == "down"]
    return [q["question"] for q in sorted(weak, key=lambda q: (last.get(q["question"], ""), q.get("move") != "down", -q["rate"]))[:n]]


def parse(text: str) -> dict:
    import product_ai_answers_weekly as tracker
    import product_citation_sources as cites
    brands, urls, _ = tracker.parse(text)
    return {"brands": brands, "named": any(US.search(b) for b in brands),
            "cited": sorted({cites.clean(u) for u in urls})}


def ask(job: tuple[str, str]) -> dict:
    import product_ai_answers_weekly as tracker
    engine, q = job
    row = {"date": dt.date.today().isoformat(), "engine": engine, "question": q}
    try:
        text, rc = tracker.ENGINES[engine](q)
    except Exception as e:  # noqa: BLE001
        text, rc = f"ERROR: {e}", 1
    got = parse(text) if rc == 0 else {"brands": [], "named": False, "cited": []}
    ok = rc == 0 and bool(got["brands"])  # an answer that names no product is not an answer
    return {**row, "ok": ok, **got, **({} if ok else {"error": text[-200:]})}


def probe(questions: list[dict]) -> list[dict]:
    done = {(h["engine"], h["question"]) for h in load() if h["date"] == dt.date.today().isoformat() and h.get("ok")}
    if len({q for _, q in done}) >= PER_DAY:
        return []  # a second run the same day costs nothing
    jobs = [(e, q) for q in pick(questions, load()) for e in ("claude", "codex") if (e, q) not in done]
    with ThreadPoolExecutor(8) as ex:
        rows = list(ex.map(ask, jobs))
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with STATE.open("a") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    return rows


def outreach_pages() -> dict[str, str]:
    d = json.loads(OUTREACH.read_text())
    return {(t.get("target_url") or "").rstrip("/"): t.get("stage") or "listed" for t in d["targets"].values()}


def same(brand: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", re.sub(r"\(.*?\)", "", brand).lower())


def sources(history: list[dict], today: dt.date, known: dict[str, str]) -> dict:
    """Rivals and cited pages across every good answer of the last 28 days."""
    rows = [h for h in history if h.get("ok") and h["date"] >= str(today - dt.timedelta(days=28))]
    names, rivals, pages, asked = {}, Counter(), defaultdict(set), defaultdict(list)
    count = Counter()
    for h in rows:
        asked[h["question"]].append(h)
        for b in {same(b): b for b in h["brands"] if b and not US.search(b)}.items():
            names.setdefault(*b)
            rivals[b[0]] += 1
        for u in h["cited"]:
            count[u] += 1
            pages[u].add(h["question"])

    def mine(u):
        host = (urlparse(u).hostname or "").removeprefix("www.")
        return any(host == o or host.endswith("." + o) for o in OURS)

    def page(u):
        return {"url": u, "answers": count[u], "questions": len(pages[u]),
                "owner": f"outreach agent: {known[u]}" if u in known else "new"}
    by_q = []
    for q, hs in asked.items():
        c = Counter(same(b) for h in hs for b in h["brands"] if b and not US.search(b))
        by_q.append({"question": q, "answers": len(hs), "last": max(h["date"] for h in hs),
                     "rivals": [names[k] for k, _ in c.most_common(5)],
                     "pages": [page(u) for u in sorted({u for h in hs for u in h["cited"]}, key=lambda u: -count[u]) if not mine(u)][:10]})
    return {"answers": len(rows), "rivals": [{"name": names[k], "answers": n} for k, n in rivals.most_common(10)],
            "repeat_pages": [page(u) for u, n in count.most_common(40) if n > 1 and not mine(u)],
            "by_question": sorted(by_q, key=lambda x: x["last"], reverse=True)}


def sources_section(questions: list[dict], today: dt.date) -> dict:
    """Earlier answers still show when today's all fail, and the error marks the source as failed."""
    rows = probe(questions)
    out = {**sources(load(), today, outreach_pages()), "failed_today": sum(not r["ok"] for r in rows)}
    if rows and not any(r["ok"] for r in rows):
        out["error"] = f"all {len(rows)} answers failed: {rows[0].get('error', '')}"
    return out


# ---------- report ----------
def change(now: int, was: int) -> str:
    return f"{now:,}, from {was:,}" + (f" ({(now - was) / was:+.0%})" if was else "")


def post_lines(google: dict[str, dict], a: dict | None, s: dict | None) -> str:
    """A failed read says so. It never shows as zero. People are not here: they sit in the split block of
    search_contacts.post_lines, under YourCompany or YourProduct."""
    out = ["**In AI answers (ChatGPT, Gemini, Perplexity, Google's AI answers)**"]
    g = [f"{s} {change(d['now']['clicks'], d['prior']['clicks'])}" for s, d in google.items()
         if d and (d["now"]["impressions"] or d["prior"]["impressions"])]
    out.append("- **Clicks from Google's AI answers, 28 days:** " + ("; ".join(g) if g else "I could not read them today") + ".")
    if a:
        n = len(a["questions"])
        out.append(f"- **Buyer questions:** of {n}, AI names YourCompany often on {a['often']}, sometimes on {a['sometimes']} "
                   f"and almost never on {a['rarely']}.")
        for m in [q for q in a["questions"] if q["move"]][:3]:
            out.append(f"  - {m['move'].title()}: \"{m['question']}\" {m['prior14']:.0%} to {m['last14']:.0%}")
    else:
        out.append("- **Buyer questions:** I could not read the AI answer tracker today.")
    top = [r for r in s["rivals"] if r["answers"] > 1][:5] if s else []
    if top:
        out.append(f"- **Named most when we are weak** ({s['answers']} answers checked): "
                   + ", ".join(f"{r['name']} ({r['answers']})" for r in top) + ".")
    return "\n".join(out)


def markdown(google: dict[str, dict], contacts: dict | None, a: dict | None, s: dict | None,
             today: dt.date) -> str:
    import search_contacts as sc
    cell = lambda v: re.sub(r"\s+", " ", str(v if v is not None else "")).replace("|", "/")  # noqa: E731
    pct = lambda v: "" if v is None else f"{v:.0%}"  # noqa: E731
    out = [f"# AI visibility, {today}", "", "## Block for the post", "", post_lines(google, a, s), ""]
    if contacts:
        out += [f"## Every contact from an AI assistant, {contacts['window']['current'][0]} to {contacts['window']['current'][1]}", "",
                *sc.tables(contacts["contacts"], contacts["current"], "Assistant")]
    for site, d in google.items():
        if d:
            out += [f"## {site}: clicks from Google's AI answers, {d['window']['current'][0]} to {d['window']['current'][1]}", "",
                    "| Page | Clicks | Before | Times shown | Before |", "|---|---|---|---|---|"]
            seen = {p["url"]: p for p in d["top_pages"] + d["losers"]}
            out += [f"| {u} | {p['clicks_now']} | {p['clicks_prior']} | {p['impr_now']:,} | {p['impr_prior']:,} |"
                    for u, p in seen.items()] + [""]
    if a:
        engines = sorted({e for q in a["questions"] for e in q["engines"]})
        out += ["## Every buyer question, share of answers that name us, 28 days", "",
                "| Question | All | " + " | ".join(e.title() for e in engines) + " | Last 14 days | 14 before |",
                "|---|---|" + "---|" * len(engines) + "---|---|"]
        out += [f"| {cell(q['question'])} | {pct(q['rate'])} | " + " | ".join(pct(q["engines"].get(e)) for e in engines)
                + f" | {pct(q['last14'])} | {pct(q['prior14'])} |" for q in a["questions"]]
        out.append("")
    if s:
        out += [f"## Who is named and cited on the weak questions ({s['answers']} answers from Claude and ChatGPT, last 28 days)", ""]
        if s.get("failed_today"):
            out += [f"{s['failed_today']} answers failed today and are not counted.", ""]
        for q in s["by_question"]:
            out += [f"**{q['question']}** {q['answers']} answers. Named: {', '.join(q['rivals'])}.", ""]
            out += [f"- {p['url']} (cited in {p['answers']} of all {s['answers']} answers, {p['owner']})" for p in q["pages"]] + [""]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    d = ap.parse_args().date
    run = VAULT / "x_System/Assistant/seo/daily-agent/runs" / d
    data = {k: json.loads((run / f"{k}.json").read_text()) for k in ("ps", "site-b", "site-c")}
    print(markdown({v["site"]: v.get("google_ai") for v in data.values()}, data["ps"].get("ai_contacts"),
                   data["ps"].get("ai_answers"), data["ps"].get("ai_sources"), dt.date.fromisoformat(d)))
