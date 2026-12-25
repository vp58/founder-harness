#!/usr/bin/env python3
"""Read-only source toolkit for the agentic YourCompany feature sweep.

The sweep agent (see _contracts/yourco-feature-sweep-agent.md) calls these adapters as many times as it likes, with
whatever terms, channels and topics it learned during the run. Nothing here decides what a feature is: every adapter
returns raw evidence records, and the judge (yourco_feature_judge.py) decides. Lesson: a routine that triggers on one keyword or one channel breaks easily.

Every adapter prints JSON: {"source": ..., "coverage": ..., "records": [{"source", "url", "when", "author", "title",
"text", "context"}]}. A failed adapter prints {"error": ...} and exits 1, so the agent records a coverage gap instead of
treating the gap as "nothing found".

Adapters:
  help        YourCompany help center posts (WordPress REST), all categories, optional --search
  community   community.company.example (Discourse) latest topics or --search
  slack       every Slack conversation Owner can see, keyword fan-out (canonical slack_search.py)
  slack-thread  one Slack thread in full
  slack-channel full history of one Slack channel, replies included
  teams       every channel of every Microsoft Teams team, optional --terms filter
  gmail       both Gmail accounts, any Gmail query
  github      releases and pushes in the yourcompany GitHub org, plus the product repos' own commit history
  linear      every issue the YourCompany team finished in the window (what engineering actually shipped)
  existing    feature videos we DELIVERED (in the Video Lab catalog), and builds that were started but never delivered
"""
import argparse, html, json, os, re, subprocess, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

VAULT = Path(__file__).resolve().parents[7]
API = VAULT / "x_System/Skills/utilities/api"
SLACK = API / "slack-api/scripts"
TEAMS = API / "teams-api/scripts"
GMAIL = API / "gmail-api/scripts/search_both_accounts.py"
LINEAR = API / "linear-api/scripts/linear_gql.sh"
VIDEO_LAB = Path.home() / "Websites/site/src/data/video-lab.json"
PRODUCT_REPOS = ("yourcompany", "frontend", "public-api")
REPO_CACHE = Path.home() / ".cache/harness/yourco-feature-repos"
WORKSPACE = "https://workspace.slack.example/archives"
UA = {"User-Agent": "Mozilla/5.0 (feature-sweep reader)"}


def out(source, records, coverage):
    print(json.dumps({"source": source, "coverage": coverage, "count": len(records), "records": records}, ensure_ascii=False))
    return 0


def fail(source, msg):
    print(json.dumps({"source": source, "error": str(msg)[-600:]}))
    return 1


def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def get_json(url, timeout=60):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def run(cmd, timeout, tries=3):
    # Slack and Graph rate-limit bursts (HTTP 429). Retry with backoff so a burst is not read as "nothing there".
    for n in range(tries):
        p = subprocess.run([sys.executable] + [str(c) for c in cmd], capture_output=True, text=True, timeout=timeout)
        if p.returncode == 0 and p.stdout.strip():
            return p
        time.sleep(10 * (n + 1))
    return p


def help_center(a):
    since = (datetime.now(timezone.utc) - timedelta(days=a.days)).strftime("%Y-%m-%dT00:00:00")
    base = "https://company.example/help/wp-json/wp/v2/"
    try:
        cats = {c["id"]: c["name"] for c in get_json(base + "categories?per_page=100&_fields=id,name")}
        q = {"per_page": 100, "after": since, "_fields": "date,modified,link,title,excerpt,content,categories"}
        if a.search:
            q["search"] = a.search
        posts = get_json(base + "posts?" + urllib.parse.urlencode(q))
    except Exception as e:
        return fail("help", e)
    recs = [{"source": "help center", "url": p["link"], "when": p["date"], "author": "YourCompany",
             "title": strip_html(p["title"]["rendered"]), "context": "categories: " + ", ".join(cats.get(c, str(c)) for c in p["categories"]),
             "text": strip_html(p.get("content", {}).get("rendered") or p.get("excerpt", {}).get("rendered"))[:2500]} for p in posts]
    return out("help", recs, "help center posts since %s%s" % (since[:10], (" matching '%s'" % a.search) if a.search else ""))


def community(a):
    try:
        if a.search:
            d = get_json("https://community.company.example/search.json?" + urllib.parse.urlencode({"q": a.search + " order:latest"}))
            topics = d.get("topics", [])
        else:
            topics = get_json("https://community.company.example/latest.json?order=created")["topic_list"]["topics"]
    except Exception as e:
        return fail("community", e)
    cutoff = datetime.now(timezone.utc) - timedelta(days=a.days)
    recs = []
    for t in topics:
        when = datetime.fromisoformat(t["created_at"].replace("Z", "+00:00"))
        if when >= cutoff:
            recs.append({"source": "community", "url": "https://community.company.example/t/%s/%s" % (t.get("slug", ""), t["id"]),
                         "when": t["created_at"], "author": "", "title": t["title"], "context": "category %s" % t.get("category_id"), "text": t.get("excerpt", "")})
    return out("community", recs, "community topics in last %d days" % a.days)


def permalink(cid, ts, thread_ts=None):
    url = "%s/%s/p%s" % (WORKSPACE, cid, ts.replace(".", ""))
    if thread_ts and thread_ts != ts:
        url += "?thread_ts=%s&cid=%s" % (thread_ts, cid)
    return url


def slack(a):
    p = run([SLACK / "slack_search.py", "--terms", a.terms, "--hours", a.days * 24, "--json"], 900)
    try:
        d = json.loads(p.stdout)
    except ValueError:
        return fail("slack", p.stderr or p.stdout)
    rows = d.get("results") if isinstance(d.get("results"), list) else d.get("matches", [])
    recs = []
    for m in rows or []:
        cid, ts = m.get("channel_id", ""), m.get("ts", "")
        reply = bool(m.get("thread_ts") and m.get("thread_ts") != ts)
        recs.append({"source": "slack #" + str(m.get("conversation")), "url": m.get("permalink") or permalink(cid, ts, m.get("thread_ts")),
                     "when": datetime.fromtimestamp(float(ts or 0), timezone.utc).isoformat(), "author": m.get("user"),
                     "title": "", "context": ("thread reply" if reply else "top-level post") + (", bot" if m.get("bot_id") else ""),
                     "text": m.get("text", "")[:2500], "channel_id": cid, "ts": ts, "thread_ts": m.get("thread_ts")})
    return out("slack", recs, d.get("coverage") or "mode %s, %s conversations" % (d.get("mode"), d.get("conversations_total")))


def slack_thread(a):
    p = run([SLACK / "slack_read.py", "thread", "--channel", a.channel, "--ts", a.ts], 180)
    try:
        d = json.loads(p.stdout)
    except ValueError:
        return fail("slack-thread", p.stderr or p.stdout)
    msgs = ([d["parent"]] if d.get("parent") else []) + list(d.get("replies") or [])
    recs = [{"source": "slack thread", "url": permalink(a.channel, m.get("ts", ""), a.ts), "when": m.get("ts"), "author": m.get("user"),
             "title": "", "context": "bot" if m.get("bot_id") else "", "text": m.get("text", "")[:4000]} for m in msgs]
    return out("slack-thread", recs, "full thread %s/%s" % (a.channel, a.ts))


def slack_channel(a):
    # Top-level history of one channel. Use slack-thread on any post whose replies matter.
    p = run([SLACK / "slack_read.py", "history", "--channel", a.channel, "--hours", a.days * 24, "--limit", 200], 300)
    try:
        d = json.loads(p.stdout)
    except ValueError:
        return fail("slack-channel", p.stderr or p.stdout)
    recs = [{"source": "slack channel %s" % a.channel, "url": permalink(a.channel, m.get("ts", ""), m.get("thread_ts")),
             "when": datetime.fromtimestamp(float(m.get("ts") or 0), timezone.utc).isoformat(), "author": m.get("user"), "title": "",
             "context": ("bot" if m.get("bot_id") else "human") + (", thread reply" if m.get("thread_ts") not in (None, m.get("ts")) else ", top-level")
                        + (", %s replies" % m["reply_count"] if m.get("reply_count") else ""),
             "text": (m.get("text") or "")[:2500], "ts": m.get("ts")} for m in d.get("messages", [])]
    return out("slack-channel", recs, "channel %s last %d days, posts and replies" % (a.channel, a.days))


def teams(a):
    p = run([TEAMS / "list_teams.py", "--channels", "--json"], 180)
    try:
        data = json.loads(p.stdout[p.stdout.index("["):])
    except ValueError:
        return fail("teams", p.stderr or p.stdout)
    terms = [t.strip().lower() for t in (a.terms or "").split(",") if t.strip()]
    cutoff, recs, read, failed = datetime.now(timezone.utc) - timedelta(days=a.days), [], 0, []

    def read_one(pair):
        team, ch = pair
        r = run([TEAMS / "read_channel.py", "--team-id", team["id"], "--channel-id", ch["id"], "--top", 50, "--json"], 60, tries=2)
        try:
            return team, ch, json.loads(r.stdout[r.stdout.index("["):])
        except ValueError:
            return team, ch, None

    pairs = [(t, c) for t in data for c in t.get("channels", [])]
    with ThreadPoolExecutor(6) as ex:
        results = list(ex.map(read_one, pairs))
    blank = 0
    for team, ch, rows in results:
        if rows is None:
            failed.append("%s/%s" % (team.get("displayName"), ch.get("displayName")))
            continue
        read += 1
        for top in rows:
            for m in [top] + list(top.get("replies") or []):
                when = datetime.fromisoformat(m["createdDateTime"].replace("Z", "+00:00"))
                # A post can be only a picture, file, card or system event. Name it, never return an unexplained blank.
                text = " ".join(x for x in (m.get("subject") or "", strip_html(m.get("text") or ""), m.get("extra") or "") if x)
                if when < cutoff or m.get("deleted") or (terms and not any(t in text.lower() for t in terms)):
                    continue
                blank += not text
                recs.append({"source": "teams %s / %s" % (team.get("displayName"), ch.get("displayName")), "url": m.get("webUrl"),
                             "when": m["createdDateTime"], "author": m.get("fromName") or m.get("fromId"), "title": m.get("subject") or "",
                             "context": "top-level post" if m is top else "reply", "text": text[:2500]})
    cov = "%d Teams channels read%s" % (read, (", unreadable: " + "; ".join(failed)) if failed else "") + (", %d with no readable text" % blank if blank else "")
    return out("teams", recs, cov)


def gmail(a):
    q = "%s newer_than:%dd" % (a.query, a.days)
    p = run([GMAIL, q, "--max", a.max], 300)
    if p.returncode:
        return fail("gmail", p.stderr or p.stdout)
    return out("gmail", [{"source": "gmail", "url": "", "when": "", "author": "", "title": a.query, "context": "raw search output",
                          "text": p.stdout[:12000]}], "both Gmail accounts, query: " + q)


def github(a):
    since = (datetime.now(timezone.utc) - timedelta(days=a.days)).isoformat()
    try:
        repos = json.loads(subprocess.run(["gh", "api", "orgs/yourcompany/repos?sort=pushed&per_page=100"], capture_output=True, text=True, timeout=120).stdout)
    except Exception as e:
        return fail("github", e)
    recs = []
    for r in repos:
        if r.get("pushed_at", "") < since:
            continue
        rel = subprocess.run(["gh", "api", "repos/%s/releases?per_page=10" % r["full_name"]], capture_output=True, text=True, timeout=60)
        for x in (json.loads(rel.stdout) if rel.returncode == 0 and rel.stdout.startswith("[") else []):
            if (x.get("published_at") or "") >= since:
                recs.append({"source": "github release", "url": x["html_url"], "when": x["published_at"], "author": (x.get("author") or {}).get("login"),
                             "title": "%s %s" % (r["name"], x.get("name") or x.get("tag_name")), "context": r.get("description") or "", "text": (x.get("body") or "")[:2500]})
        recs.append({"source": "github repo", "url": r["html_url"], "when": r["pushed_at"], "author": "", "title": r["name"],
                     "context": "pushed in window, %s" % ("private" if r.get("private") else "public"), "text": r.get("description") or ""})
    commits, gaps = product_commits(a.days)
    return out("github", recs + commits, "%d yourcompany org repos visible to this token, %d product commits read over git%s"
               % (len(repos), len(commits), (", unreadable: " + "; ".join(gaps)) if gaps else ""))


def product_commits(days):
    """Fetch recent commit history from the configured product repos over git."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")

    def one(name):
        url, d = "https://github.com/yourcompany/%s.git" % name, REPO_CACHE / (name + ".git")
        try:
            if not d.exists():
                REPO_CACHE.mkdir(parents=True, exist_ok=True)
                subprocess.run(["git", "init", "-q", "--bare", str(d)], check=True, capture_output=True, timeout=20)
            f = subprocess.run(["git", "-C", str(d), "fetch", "-q", "--filter=tree:0", "--no-tags", "--shallow-since=" + since, url, "+HEAD:refs/heads/seen"],
                               capture_output=True, text=True, timeout=150, env=env)
            if f.returncode:
                return name, None
            log = subprocess.run(["git", "-C", str(d), "log", "seen", "--since=" + since, "--format=%h%x1f%cI%x1f%an%x1f%s%x1f%b%x1e"],
                                 capture_output=True, text=True, timeout=30).stdout
        except (subprocess.SubprocessError, OSError):
            return name, None
        rows = [x.strip("\n").split("\x1f") for x in log.split("\x1e") if x.strip()]
        return name, [{"source": "github commit " + name, "url": "https://github.com/yourcompany/%s/commit/%s" % (name, r[0]), "when": r[1],
                       "author": r[2], "title": r[3], "context": "merged to the main branch, may still be behind a feature flag", "text": r[4][:300]} for r in rows if len(r) == 5]

    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(one, PRODUCT_REPOS))
    return [c for _, rows in res for c in rows or []], [n for n, rows in res if rows is None]


def linear(a):
    since = (datetime.now(timezone.utc) - timedelta(days=a.days)).strftime("%Y-%m-%dT00:00:00Z")
    q = ('query($s:DateTimeOrDuration!,$c:String){issues(first:100,after:$c,filter:{team:{key:{eq:"PRO"}},completedAt:{gte:$s}})'
         '{pageInfo{hasNextPage endCursor} nodes{identifier title url completedAt description labels{nodes{name}} project{name} assignee{name}}}}')
    nodes, cur = [], None
    for _ in range(30):
        p = subprocess.run(["bash", str(LINEAR), q, json.dumps({"s": since, "c": cur})], capture_output=True, text=True, timeout=60)
        if p.returncode:
            return fail("linear", p.stderr or p.stdout)
        d = json.loads(p.stdout)["data"]["issues"]
        nodes += d["nodes"]
        cur = d["pageInfo"]["endCursor"]
        if not d["pageInfo"]["hasNextPage"]:
            break
    recs = []
    for i in nodes:
        text = "%s\n%s" % (i["title"], i.get("description") or "")
        if a.search and a.search.lower() not in text.lower():
            continue
        recs.append({"source": "linear", "url": i["url"], "when": i["completedAt"], "author": (i.get("assignee") or {}).get("name", ""),
                     "title": "%s %s" % (i["identifier"], i["title"]),
                     "context": "Done; labels: %s; project: %s. Done does not prove customers have it: check for a feature flag or a launch post."
                                % (", ".join(l["name"] for l in i["labels"]["nodes"]) or "none", (i.get("project") or {}).get("name") or "none"),
                     "text": (i.get("description") or "")[:2500 if a.search else 300]})
    return out("linear", recs, "all %d YourCompany issues finished since %s%s" % (len(nodes), since[:10], ", matching '%s'" % a.search if a.search else ""))


def _norm(t):
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"(?i)\(vertical\)|\(9:16\)|\(16:9\)", "", t or "").lower()).strip()


def catalog_titles():
    d = json.loads(VIDEO_LAB.read_text())
    rows = d if isinstance(d, list) else d.get("videos") or next(v for v in d.values() if isinstance(v, list))
    return [r for r in rows if "rocess" in str(r.get("product"))]


def existing(a):
    """Delivered videos come from the catalog. A project folder alone proves nothing: once, folders of half-made videos were read as finished ones, so approved features silently never got a video."""
    try:
        cat = catalog_titles()
    except Exception as e:
        return fail("existing", "Video Lab catalog unreadable: %r" % e)
    done = {_norm(r.get("title")) for r in cat}
    recs, unfinished = [], 0
    for r in cat:
        if r.get("aspect") == "16:9" and "eature" in "%s %s" % (r.get("series"), r.get("recipe")):
            recs.append({"source": "existing video", "url": "https://drive.google.com/file/d/%s/view" % r.get("driveId"), "when": r.get("date"), "author": "",
                         "title": r.get("title"), "context": "DELIVERED", "text": str(r.get("description") or "")[:500]})
    for d in sorted((VAULT / "videos").glob("yourco-feat-*")):
        if d.name.endswith("-vertical"):
            continue
        claims = (d / "CLAIMS.md").read_text()[:1500] if (d / "CLAIMS.md").exists() else ""
        m = re.search(r'Title:\s*"([^"]+)"', claims)
        if not m or _norm(m.group(1)) in done:
            continue  # delivered, or an older project with no recorded title (its video is in the catalog above)
        receipt = json.loads((d / "DELIVERY.json").read_text()) if (d / "DELIVERY.json").exists() else {}
        if receipt.get("status") in ("delivered", "dropped"):
            continue
        unfinished += 1
        recs.append({"source": "unfinished build", "url": str(d.relative_to(VAULT)), "when": time.strftime("%Y-%m-%d", time.localtime(d.stat().st_mtime)),
                     "author": "", "title": d.name, "context": "NOT DELIVERED, so this feature still has no video", "text": claims})
    return out("existing", recs, "Video Lab catalog plus videos/yourco-feat-* projects: %d builds never delivered" % unfinished)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("help", "community", "slack", "slack-channel", "teams", "gmail", "github", "linear"):
        s = sub.add_parser(name)
        s.add_argument("--days", type=int, default=7)
        if name in ("help", "community", "linear"):
            s.add_argument("--search")
        if name == "slack":
            s.add_argument("--terms", required=True, help="comma-separated, as many as you like")
        if name == "slack-channel":
            s.add_argument("--channel", required=True)
        if name == "teams":
            s.add_argument("--terms", default="")
        if name == "gmail":
            s.add_argument("--query", required=True)
            s.add_argument("--max", type=int, default=15)
    t = sub.add_parser("slack-thread")
    t.add_argument("--channel", required=True)
    t.add_argument("--ts", required=True)
    sub.add_parser("existing")
    a = ap.parse_args()
    fn = {"help": help_center, "community": community, "slack": slack, "slack-thread": slack_thread, "slack-channel": slack_channel,
          "teams": teams, "gmail": gmail, "github": github, "linear": linear, "existing": existing}[a.cmd]
    try:
        return fn(a)
    except Exception as e:
        return fail(a.cmd, repr(e))


if __name__ == "__main__":
    sys.exit(main())
