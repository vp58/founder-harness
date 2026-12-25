#!/usr/bin/env python3
"""Find pages.example pages nobody uses any more, and retire the approved ones.

Policy: check each week for site pages that are no longer used. Any page
that has not been viewed in over 90 days should be unpublished from the
live site while keeping its source files archived in GitHub so nothing is
permanently deleted.

What is at stake: a page someone still opens must never vanish, and a missing
view record must never be read as "nobody viewed it". So every doubt keeps a page.

  collect   Save page views into the ledger. Read-only against Cloudflare.
  scan      Collect, then print and write the list of unused pages. Changes no page.
  ask       Scan, then post the list to Owner's thread with one code for all of it.
            `--keep /page` first saves a page they want to keep, for good.
  finish    After they type the code: record it through the gate, move the approved
            sources, push, deploy, and confirm each page is gone.
  retire    The move on its own. Takes only pages the gate recorded as approved in
            the last week, from src/ or public/ to retired/ in the site repo.

View data, and its limit. Cloudflare keeps:
  * server requests: exact for about the last 14 days, a 1 in 10 sample up to 30;
  * browser page views (Web Analytics): a 1 in 10 sample for 92 days.
A sampled zero can hide a few real views. The ledger keeps every exact day the
weekly run sees, so the history becomes exact once 90 days have been collected
(first possible: early March 2027). The report states how many days are exact.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
REPO = Path("__HOME__/Websites/owner-pages")
SKILL = Path(__file__).resolve().parents[1]
LEDGER = SKILL / "state" / "page-views.json"
KEEP = SKILL / "state" / "keep-pages.json"
REPORTS = VAULT / "x_System/Assistant/weekly-review"
GATE = VAULT / "x_System/Scripts/live_page_gate.py"
SLACK = VAULT / "x_System/Skills/utilities/api/slack-api/scripts/slack_search.py"
GWS = VAULT / "x_System/Scripts/gws-acct"
SITE = "pages.example"
ZONE = "YOUR_CLOUDFLARE_ZONE_ID"
ACCOUNT = "YOUR_CLOUDFLARE_ACCOUNT_ID"
RUM_SITE = "YOUR_CLOUDFLARE_RUM_SITE_TAG"
IDLE_DAYS = 90
APPROVAL_DAYS = 7  # an old approval never retires a page that was put back since
# Previews, scripts and checkers are not people. Anything unclear counts as a view.
NOT_PEOPLE = re.compile(r"bot|crawl|spider|slurp|preview|headless|curl|wget|python|urllib|httpx|node|"
                        r"go-http|live-page|linkexpanding|facebookexternalhit|^$|^mozilla/5\.0$", re.I)
# Pages that hold the site up. Never candidates.
STRUCTURAL = {"/", "/index", "/404"}


def norm(path: str) -> str:
    path = re.sub(r"(/index)?\.html$", "", path.split("?")[0].split("#")[0])
    return path.rstrip("/") or "/"


def family(path: str) -> str:
    """A page and its sub-pages live and die together. Notes under /n/ are separate pages."""
    parts = path.strip("/").split("/")
    return "/" + "/".join(parts[:2] if parts[0] == "n" else parts[:1])


# --- page views ------------------------------------------------------------------

def _graphql(token: str, query: str) -> dict:
    req = urllib.request.Request("https://api.cloudflare.com/client/v4/graphql",
                                 data=json.dumps({"query": query}).encode(),
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                body = json.load(r)
            if body.get("errors") or not body.get("data"):
                raise RuntimeError(json.dumps(body.get("errors"))[:300])
            return body["data"]["viewer"]
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == 2:
                raise RuntimeError(f"Cloudflare analytics unreachable: {exc}") from exc
            time.sleep(3 * (attempt + 1))
    raise AssertionError("unreachable")


def parse_requests(groups: list) -> tuple[dict, bool]:
    """Human page requests per path, and whether every row was an exact count."""
    views: dict[str, int] = {}
    for g in groups:
        d = g["dimensions"]
        if NOT_PEOPLE.search((d.get("userAgent") or "").strip()):
            continue
        p = norm(d["clientRequestPath"])
        views[p] = views.get(p, 0) + g["count"]
    return views, all(g["avg"]["sampleInterval"] <= 1 for g in groups)


def collect() -> dict:
    token = subprocess.run([str(VAULT / "x_System/Scripts/get-secret.sh"), "cloudflare-api-token"],
                           capture_output=True, text=True, timeout=60).stdout.strip()
    if not token:
        raise SystemExit("Cloudflare token unavailable; no view data, so no page is judged unused")
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else {"requests": {}, "browser": {}}
    today = dt.datetime.now(dt.timezone.utc).date()

    def requests_day(day):
        rows = _graphql(token, '{viewer{zones(filter:{zoneTag:"%s"}){httpRequestsAdaptiveGroups(limit:5000,'
                        'filter:{datetime_geq:"%sT00:00:00Z",datetime_lt:"%sT00:00:00Z",edgeResponseStatus:200,'
                        'edgeResponseContentTypeName:"html"}){count avg{sampleInterval} '
                        'dimensions{clientRequestPath userAgent}}}}}' % (ZONE, day, day + dt.timedelta(days=1))
                        )["zones"][0]["httpRequestsAdaptiveGroups"]
        views, exact = parse_requests(rows)
        return "requests", day, {"exact": exact and len(rows) < 5000, "views": views}

    def browser_day(day):
        rows = _graphql(token, '{viewer{accounts(filter:{accountTag:"%s"}){rumPageloadEventsAdaptiveGroups('
                        'limit:5000,filter:{siteTag:"%s",datetime_geq:"%sT00:00:00Z",datetime_lt:"%sT00:00:00Z"})'
                        '{count dimensions{requestPath}}}}}' % (ACCOUNT, RUM_SITE, day, day + dt.timedelta(days=1))
                        )["accounts"][0]["rumPageloadEventsAdaptiveGroups"]
        views: dict[str, int] = {}
        for g in rows:
            p = norm(g["dimensions"]["requestPath"])
            views[p] = views.get(p, 0) + g["count"]
        return "browser", day, {"views": views}

    jobs = []
    for back in range(1, 92):
        day = today - dt.timedelta(days=back)
        have = ledger["requests"].get(str(day))
        if back <= 29 and not (have and have["exact"]):
            jobs.append((requests_day, day))
        if str(day) not in ledger["browser"]:
            jobs.append((browser_day, day))
    with ThreadPoolExecutor(6) as pool:
        for kind, day, row in pool.map(lambda j: j[0](j[1]), jobs):
            ledger[kind][str(day)] = row
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(ledger, indent=0, sort_keys=True) + "\n")
    return ledger


def last_views(ledger: dict, today: dt.date, days: int = IDLE_DAYS) -> tuple[dict, dict]:
    """Latest view date per page family in the window, plus how complete the evidence is."""
    window = {str(today - dt.timedelta(days=i)) for i in range(0, days + 1)}
    seen: dict[str, str] = {}
    for kind in ("requests", "browser"):
        for day, row in ledger[kind].items():
            if day in window:
                for p, n in row["views"].items():
                    if n > 0:
                        seen[family(p)] = max(seen.get(family(p), ""), day)
    cover = {"exact_days": sum(1 for d, r in ledger["requests"].items() if d in window and r["exact"]),
             "sampled_days": sum(1 for d in ledger["browser"] if d in window), "window": days}
    return seen, cover


# --- pages and where they are used ---------------------------------------------------

def source_page(rel: str) -> str | None:
    m = re.match(r"src/pages/(.+?)(?:/index)?\.(?:astro|md|html)$", rel)
    if m:
        return None if "[" in m[1] else "/" + m[1]
    m = re.match(r"src/content/notes/(.+)\.md$", rel)
    if m:
        return "/n/" + m[1]
    m = re.match(r"public/(.+?)(?:/index)?\.html$", rel)
    return "/" + m[1] if m else None


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, text=True, timeout=90, check=True).stdout


def page_families() -> dict:
    """family -> {pages, files, touched}: touched is the newest commit to any of its files."""
    fams: dict[str, dict] = {}
    for rel in git("ls-files", "src/pages", "src/content/notes", "public").splitlines():
        p = source_page(rel)
        if p and p not in STRUCTURAL:
            f = fams.setdefault(family(p), {"pages": [], "files": [], "touched": ""})
            f["pages"].append(p)
            f["files"].append(rel)
    owner = {rel: name for name, f in fams.items() for rel in f["files"]}
    day = ""
    # Newest first, so the first commit seen for a file is its latest change.
    for line in git("log", "--name-only", "--format=@%cs", "--", "src/pages", "src/content/notes", "public").splitlines():
        if line.startswith("@"):
            day = line[1:]
        elif line in owner:
            fams[owner[line]]["touched"] = max(fams[owner[line]]["touched"], day)
    return fams


def used_in(slugs: list[str], since: dt.date) -> dict:
    """slug -> plain reasons it is still in use, from every tracked file that could link to it."""
    used: dict[str, list] = {s: [] for s in slugs}
    if not slugs:
        return used
    needles = [x for s in slugs for x in ("-e", s)]

    def grep(repo: Path, *paths: str) -> list[tuple[str, str]]:
        r = subprocess.run(["git", "-C", str(repo), "grep", "-I", "-l", "-F", *needles,
                            "--", *paths], capture_output=True, text=True, errors="replace", timeout=120)
        if r.returncode > 1:  # 1 means no match; anything else is a failed search, never "unused"
            raise RuntimeError(f"link search failed: {r.stderr[:200]}")
        out = []
        for rel in r.stdout.splitlines():
            text = (repo / rel).read_bytes() if (repo / rel).is_file() else b""
            out += [(rel, s) for s in slugs if s.encode() in text]
        return out

    def label(rel: str) -> str | None:
        n = VAULT / rel
        if rel.startswith("Efforts/Tasks/"):
            return f"{'open task' if '/Active/' in rel else 'recurring job'} \"{n.stem}\""
        if rel.startswith("x_System/Skills/"):
            return None if {"state", "logs"} & set(n.parts) else "skill file " + rel.removeprefix("x_System/Skills/")
        head = n.read_text(errors="replace")[:1500]
        m = re.search(r"^last_message_at: (\S{10})", head, re.M)
        t = re.search(r"^title: (.+)$", head, re.M)
        return f"Discord thread \"{t[1] if t else n.stem}\"" if m and m[1] >= str(since) else None

    found = [(label(rel), s) for rel, s in grep(VAULT, "Efforts/Tasks/Active", "Efforts/Tasks/Jobs", "x_System/Skills",
                                                "x_System/Assistant/conversations/active")]
    for rel, s in grep(REPO, "src", "functions", "scripts", ":!scripts/backups", "deploy.sh", "public/*.html", "public/*.xml", "public/*.txt"):
        page = source_page(rel)
        found.append((None if page and family(page) == s else f"site page {family(page)}" if page else f"site file {rel}", s))
    for why, s in found:
        if why and why not in used[s]:
            used[s].append(why)
    return used


def shared_recently(slugs: list[str]) -> tuple[dict, list[str]]:
    """Pages linked in Slack or in mail Owner sent in the last 90 days, plus what could not be read."""
    hits: dict[str, list] = {s: [] for s in slugs}
    gaps: list[str] = []

    def mailed(acct: str, group: list[str]) -> list[str] | None:
        """Which of these pages Owner emailed from this account; None when it cannot be read."""
        words = " OR ".join(f'"{x.split("/")[-1]}"' for x in group)
        query = {"userId": "me", "q": f"from:me ({words}) newer_than:{IDLE_DAYS}d", "maxResults": 1}
        body = None
        for _ in range(2):  # the account wrapper sometimes refuses the first call
            try:
                r = subprocess.run([str(GWS), acct, "gmail", "users", "messages", "list", "--params", json.dumps(query)],
                                   capture_output=True, text=True, timeout=30)
                body = json.loads(r.stdout[r.stdout.index("{"):]) if r.returncode == 0 else None
            except (subprocess.TimeoutExpired, ValueError):
                body = None
            if body is not None and "error" not in body:
                break
        if body is None or "error" in body:
            return None
        if not body.get("messages"):
            return []
        if len(group) == 1:
            return group
        halves = [mailed(acct, group[:len(group) // 2]), mailed(acct, group[len(group) // 2:])]
        return None if None in halves else halves[0] + halves[1]

    chunks = [slugs[i:i + 8] for i in range(0, len(slugs), 8)]

    def slack():
        try:
            return subprocess.run([sys.executable, str(SLACK), "--terms", SITE, "--hours", str(IDLE_DAYS * 24), "--json",
                                   "--deadline-seconds", "45"], capture_output=True, text=True, timeout=75)
        except subprocess.TimeoutExpired:
            return None

    # Side by side, but one call at a time per mailbox: parallel calls get refused.
    with ThreadPoolExecutor(3) as pool:
        slack_run = pool.submit(slack)
        mail_runs = {acct: pool.submit(lambda a=acct: [mailed(a, c) for c in chunks]) for acct in ("work", "personal")}
    for acct, run in mail_runs.items():
        if None in run.result():
            gaps.append(f"{acct} Gmail")
        for slug in [s for r in run.result() if r for s in r]:
            hits[slug].append(f"an email Owner sent from the {acct} account")
    found = slack_run.result()
    if found is None:
        gaps.append("Slack")
    else:
        for s in slugs:
            if s in found.stdout:
                hits[s].append("a Slack message")
        if found.returncode != 0:
            gaps.append("part of Slack")
    return hits, gaps


def judge(fams: dict, seen: dict, today: dt.date) -> tuple[list, dict]:
    """Unviewed AND unedited for 90 days. Everything else stays, with the reason."""
    cutoff = str(today - dt.timedelta(days=IDLE_DAYS))
    idle, kept = [], {}
    for name, f in sorted(fams.items()):
        if not f["touched"] or f["touched"] > cutoff:
            kept[name] = "added or edited in the last 90 days"
        elif name in seen:
            kept[name] = f"viewed {seen[name]}"
        else:
            idle.append(name)
    return idle, kept


def live_title(path: str) -> tuple[int, str]:
    req = urllib.request.Request(f"https://{SITE}{path}/", headers={"User-Agent": "live-page-retirement-check"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            m = re.search(r"<title>(.*?)</title>", r.read().decode("utf-8", "replace"), re.S)
            return r.status, (m[1].strip() if m else path)
    except urllib.error.HTTPError as e:
        return e.code, path
    except (urllib.error.URLError, TimeoutError):
        return 0, path


def scan() -> dict:
    today = dt.datetime.now(dt.timezone.utc).date()
    ledger = collect()
    fams = page_families()
    seen, cover = last_views(ledger, today)
    idle, kept = judge(fams, seen, today)
    used = used_in(idle, today - dt.timedelta(days=IDLE_DAYS))
    maybe = [s for s in idle if not used[s]]
    shared, gaps = shared_recently(maybe)
    with ThreadPoolExecutor(4) as pool:
        titles = dict(zip(maybe, pool.map(live_title, maybe)))
    unused, still_used = [], {s: used[s] for s in idle if used[s]}
    for s in set(kept_by_owner()) & set(maybe):
        shared[s] = ["Owner asked to keep it"]
    for s in maybe:
        if shared[s]:
            still_used[s] = shared[s]
        elif titles[s][0] == 200:
            unused.append({"path": s, "title": titles[s][1], "pages": len(fams[s]["pages"]), "last_edit": fams[s]["touched"]})
    result = {"date": str(today), "families": len(fams), "pages": sum(len(f["pages"]) for f in fams.values()),
              "coverage": cover, "unchecked": gaps, "unused": unused, "idle_but_used": still_used,
              "kept_viewed": sum(1 for v in kept.values() if v.startswith("viewed")), "kept_recent":
              sum(1 for v in kept.values() if v.startswith("added"))}
    REPORTS.mkdir(parents=True, exist_ok=True)
    note = REPORTS / f"owner-pages-unused-pages-{today}.md"
    note.write_text(render(result))
    result["note"] = str(note)
    return result


def render(r: dict) -> str:
    c = r["coverage"]
    out = ["---", f"date: {r['date']}", "tags:", "  - Review", "  - Review/Weekly", "---", "",
           f"# owner-pages unused pages, {r['date']}", "",
           f"Checked {r['pages']} pages. {len(r['unused'])} entries below had no recorded view and no edit in "
           f"{c['window']} days, and no link from an active thread, task, job, skill or other site page.", "",
           f"View evidence: {c['exact_days']} of the last {c['window']} days are exact counts. The rest are a 1 in 10 "
           "sample, so a page opened once or twice can still show no views.", "",
           "Not fully checked for recent shares: " + (", ".join(r["unchecked"]) or "nothing, all sources read") + ".", "",
           "Nothing here has been taken offline. Approval runs through `live_page_gate.py`.", "",
           "## Unused", "", "| Page | Last edit | Views recorded in 90 days | Pages inside |", "|---|---|---|---|"]
    out += [f"| [{u['title'].replace('|', '/')}](https://{SITE}{u['path']}/) | {u['last_edit']} | 0 | {u['pages']} |" for u in r["unused"]]
    out += ["", "## No recorded views, kept because something still links to them", ""]
    out += [f"- [{s}](https://{SITE}{s}/): {'; '.join(w[:3])}" for s, w in sorted(r["idle_but_used"].items())] or ["- None"]
    return "\n".join(out) + "\n"


# --- after Owner approves ---------------------------------------------------------------

def kept_by_owner() -> list[str]:
    return json.loads(KEEP.read_text()) if KEEP.exists() else []


def gate(*args: str, timeout: int = 60) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GATE), *args], capture_output=True, text=True, timeout=timeout)


def gate_status() -> dict:
    r = gate("status")
    if r.returncode:
        raise SystemExit(f"live page gate unreadable: {r.stderr[-300:]}")
    return json.loads(r.stdout)


def waiting(status: dict, now: dt.datetime) -> list[str]:
    """Codes for this site they can still type."""
    return [r["code"] for r in status["pending"] for t in [(r.get("targets") or [r.get("target") or {}])[0]]
            if t.get("site") == SITE and now - dt.datetime.fromisoformat(r["issued_at"]) < dt.timedelta(hours=24)]


def ask(channel: str, keep: list[str]) -> dict:
    """One message, one code, every page named. Changes no page."""
    if keep:
        KEEP.write_text(json.dumps(sorted(set(kept_by_owner()) | {family(norm(k)) for k in keep}), indent=1) + "\n")
    if "void" not in gate("-h").stdout:
        raise SystemExit("the live page gate still takes one page per code; Owner has not run its update. Nothing was asked")
    codes = waiting(gate_status(), dt.datetime.now(dt.timezone.utc))
    if codes and not keep:
        return {"already_waiting": codes}
    r = scan()
    if not r["unused"]:
        return {"asked": 0, "note": r["note"]}
    fams = page_families()
    pages = [p for u in r["unused"] for p in fams[u["path"]]["pages"]]
    for c in codes:  # the list they just changed is replaced, never left beside the new one
        gate("void", "--code", c, "--channel-id", channel, "--reason", "replaced by a newer list")
    done = gate("request", "--site", SITE, *[x for p in pages for x in ("--path", p + "/")], "--to", "remove",
                "--reason", f"Do you approve retiring these owner-pages pages with no recorded views in {IDLE_DAYS} days? "
                "These have no recorded views and no edits in that time, and I found no active work that links to them.",
                "--against", f"only {r['coverage']['exact_days']} of the {IDLE_DAYS} days are exact visit counts. The rest are a "
                "1 in 10 sample, so a page opened once or twice can look unused. Anyone holding an old link loses the page. "
                "Images and videos from these pages still open from their own direct file links.",
                "--if-no", "every page stays live, and the unused ones are listed again next week. To keep some, reply with "
                "their names instead of the code and you get a shorter list.",
                "--channel-id", channel, timeout=600)
    if done.returncode:
        raise SystemExit(f"the gate refused the list: {done.stderr[-600:]}")
    return {"asked": len(pages), "code": json.loads(done.stdout)["code"], "note": r["note"]}


def finish(code: str, channel: str) -> dict:
    """Everything after Owner types the code. The gate checks their message; this never does."""
    git("pull", "--ff-only", "origin", "main")
    r = gate("execute", "--code", code, "--channel-id", channel, timeout=600)
    if not r.stdout.strip():
        raise SystemExit(f"the gate did not accept code {code}: {r.stderr[-400:]}")
    results = json.loads(r.stdout)["results"]
    paths = [x["url"].removeprefix(f"https://{SITE}") for x in results if x.get("recorded")]
    if not paths:
        raise SystemExit("the gate recorded no page; nothing moved")
    done = retire(paths, dry_run=False)
    git("commit", "-m", f"Retire {len(paths)} unused pages (approved by Owner, code {code})", "--", *[f for m in done["moved"] for f in m], *done["guards"])
    git("push", "origin", "HEAD:main")
    log = VAULT / "x_System/Assistant/logs/owner-pages-retire-deploy.log"
    with open(log, "w") as out:
        rc = subprocess.run(["./deploy.sh"], cwd=REPO, stdout=out, stderr=subprocess.STDOUT, timeout=5400).returncode
    with ThreadPoolExecutor(4) as pool:
        codes = dict(zip(paths, pool.map(lambda p: live_title(norm(p))[0], paths)))
    return {"deploy_exit": rc, "deploy_log": str(log), "gone": [p for p, c in codes.items() if c == 404],
            "still_reachable": {p: c for p, c in codes.items() if c != 404},
            "not_approved_or_changed": [x["url"] for x in results if not x.get("recorded")]}


def approved_paths(status: dict, now: dt.datetime | None = None) -> set:
    """Pages the live page gate recorded as approved for removal this week. The gate owns this record."""
    out = set()
    since = (now or dt.datetime.now(dt.timezone.utc)) - dt.timedelta(days=APPROVAL_DAYS)
    for key, row in (status.get("static_removals") or {}).items():
        site, _, path = key.partition("|")
        if site == SITE and row.get("to") == "remove" and dt.datetime.fromisoformat(row["approved_at"]) > since:
            out.add(norm(path.replace(f"https://{SITE}", "")))
    return out


def guard(path: str) -> str:
    """Make a retired address answer from the current deploy. Cloudflare Pages otherwise keeps
    serving its stored copy for up to a week, and a zone purge does not clear it."""
    rel = f"functions{path}/index.js"
    (REPO / rel).parent.mkdir(parents=True, exist_ok=True)
    (REPO / rel).write_text(f'export {{ onRequest }} from "{"../" * (path.count("/") + 1)}functions-lib/current-only.js";\n')
    git("add", "--", rel)
    return rel


def retire(paths: list[str], dry_run: bool) -> dict:
    approved = approved_paths(gate_status())
    fams = page_families()
    moves, pages = [], []
    for p in map(norm, paths):
        if p not in fams:
            raise SystemExit(f"{p} is not a page in the site repo")
        missing = [x for x in fams[p]["pages"] if x not in approved]
        if missing:
            raise SystemExit(f"Owner has not approved {', '.join(missing)}; nothing moved")
        moves += [(f, "retired/" + f) for f in fams[p]["files"]]
        pages += fams[p]["pages"]
    if not dry_run:
        for src, dst in moves:
            (REPO / dst).parent.mkdir(parents=True, exist_ok=True)
            git("mv", src, dst)
    guards = [] if dry_run else [guard(p) for p in sorted(set(pages))]
    return {"guards": guards, "moved" if not dry_run else "would_move": moves,
            "next": "commit, push, ./deploy.sh, then confirm each URL returns 404 (finish does all of it)"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect")
    sub.add_parser("scan")
    q = sub.add_parser("ask")
    q.add_argument("--channel-id", required=True)
    q.add_argument("--keep", nargs="*", default=[], help="pages the owner chose to keep")
    f = sub.add_parser("finish")
    f.add_argument("--code", required=True)
    f.add_argument("--channel-id", required=True)
    t = sub.add_parser("retire")
    t.add_argument("paths", nargs="+")
    t.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.cmd == "collect":
        _, cover = last_views(collect(), dt.datetime.now(dt.timezone.utc).date())
        print(json.dumps(cover))
    elif a.cmd == "scan":
        print(json.dumps(scan(), indent=1))
    elif a.cmd == "ask":
        print(json.dumps(ask(a.channel_id, a.keep), indent=1))
    elif a.cmd == "finish":
        done = finish(a.code, a.channel_id)
        print(json.dumps(done, indent=1))
        return 1 if done["deploy_exit"] or done["still_reachable"] or done["not_approved_or_changed"] else 0
    else:
        print(json.dumps(retire(a.paths, a.dry_run), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
