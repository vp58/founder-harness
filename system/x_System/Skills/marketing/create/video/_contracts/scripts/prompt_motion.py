#!/usr/bin/env python3
"""Read-only search over Prompt Motion (https://prompt-motion.com/).

Prompt Motion is a curated gallery (by @p4nthera_) of motion videos made with
Claude Opus 5.5, each shown next to the prompt or skill that made it. It is a
standard style and prompt source for the video router (SKILL.md section 2b).

No API, JSON feed or sitemap exists. The home page server-renders the whole
index (slug, title, date, kind tags, content tags, handle) in its Next.js
payload, and each entry page carries the prompt text (#entry-prompt) and the
creator's X post link. This script reads both, read-only, and stores nothing
in the vault. An optional cache goes to the session scratchpad only.

Licensing: the site footer says "Videos and prompts belong to their creators,
linked on each entry" and robots.txt sets Content-Signal ai-train=no,
use=reference. Treat every entry as INSPIRATION: link it, credit the creator
handle and the X post, adapt the idea into your own brief. Never copy a prompt
verbatim into a deliverable or store videos, posters or full prompt dumps in
the vault.

Usage:
  prompt_motion.py tags
  prompt_motion.py search [--tag kinetic-type] [--tag charts] [--kind prompt|skill]
                          [--query "logo"] [--limit 20] [--prompts] [--json]
  prompt_motion.py show <slug> [--json]

Example content tags: product-ui, kinetic-type, music, shapes,
particles, charts, diagrams, characters, photos, phone, code.
Multiple --tag flags are ANDed. --query matches the title (and the prompt text
when --prompts is set, which fetches each matching entry page politely).
"""
import argparse
import html
import json
import re
import sys
import time
import urllib.request

BASE = "https://prompt-motion.com"
UA = "Mozilla/5.0 (video router; read-only reference lookup)"
ENTRY_RE = re.compile(
    r'\{"slug":"(?P<slug>[^"]+)","title":"(?P<title>(?:[^"\\]|\\.)*)","date":"(?P<date>[^"]*)",'
    r'"tags":(?P<tags>\[[^\]]*\]),"contentTags":(?P<ctags>\[[^\]]*\]),'
    r'"promptShared":(?P<shared>true|false),"handle":"(?P<handle>[^"]*)"'
)


def fetch(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", errors="replace")


def rsc_payload(page):
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', page, re.S)
    raw = "".join(chunks)
    try:
        return json.loads('"' + raw + '"')
    except Exception:
        return raw.encode().decode("unicode_escape", errors="ignore")


def load_index():
    payload = rsc_payload(fetch("/"))
    seen, out = set(), []
    for m in ENTRY_RE.finditer(payload):
        slug = m.group("slug")
        if slug in seen:
            continue
        seen.add(slug)
        out.append({
            "slug": slug,
            "title": json.loads('"' + m.group("title") + '"'),
            "date": m.group("date"),
            "kind": json.loads(m.group("tags")),
            "tags": json.loads(m.group("ctags")),
            "prompt_shared": m.group("shared") == "true",
            "handle": m.group("handle"),
            "url": f"{BASE}/{slug}",
        })
    if not out:
        sys.exit("prompt_motion: no entries parsed; the site markup changed. Read the page by hand and update ENTRY_RE.")
    return out


def load_entry(slug):
    page = fetch("/" + slug)
    m = re.search(r'id="entry-prompt"[^>]*>(.*?)</div>', page, re.S)
    prompt = html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""
    posts = re.findall(r'href="(https://(?:x|twitter)\.com/[^/"]+/status/\d+)"', page)
    links = [u for u in dict.fromkeys(re.findall(r'href="(https?://[^"]+)"', page))
             if "prompt-motion.com" not in u and "cloudflareinsights" not in u
             and "x.com/p4nthera_" not in u]
    return {"slug": slug, "url": f"{BASE}/{slug}", "prompt": prompt,
            "source_post": posts[0] if posts else None, "links": links}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("tags")
    s = sub.add_parser("search")
    s.add_argument("--tag", action="append", default=[])
    s.add_argument("--kind", choices=["prompt", "skill"])
    s.add_argument("--query", default="")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--prompts", action="store_true", help="fetch prompt text for each hit (1 request/sec)")
    s.add_argument("--json", action="store_true")
    sh = sub.add_parser("show")
    sh.add_argument("slug")
    sh.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if a.cmd == "show":
        e = load_entry(a.slug)
        if a.json:
            print(json.dumps(e, indent=2, ensure_ascii=False))
        else:
            print(f"{e['url']}\nsource post: {e['source_post']}\n\n{e['prompt']}\n")
            for u in e["links"]:
                print("link:", u)
        return

    idx = load_index()
    if a.cmd == "tags":
        counts = {}
        for e in idx:
            for t in e["tags"]:
                counts[t] = counts.get(t, 0) + 1
        print(f"{len(idx)} entries")
        for t, n in sorted(counts.items(), key=lambda x: -x[1]):
            print(f"{n:4d}  {t}")
        return

    q = a.query.lower()
    hits = [e for e in idx
            if all(t in e["tags"] for t in a.tag)
            and (not a.kind or a.kind in e["kind"])]
    results = []
    for e in hits:
        title_hit = not q or any(w in e["title"].lower() for w in q.split("|"))
        if a.prompts and (len(results) < a.limit):
            if not title_hit and not q:
                continue
            det = load_entry(e["slug"])
            time.sleep(1)
            prompt_hit = q and any(w in det["prompt"].lower() for w in q.split("|"))
            if title_hit or prompt_hit:
                results.append({**e, **det})
        elif title_hit:
            results.append(e)
        if len(results) >= a.limit:
            break

    if a.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return
    for e in results:
        print(f"{e['title']}  (@{e['handle']}, {e['date']}, {'/'.join(e['kind'])}; {', '.join(e['tags'])})")
        print(f"  {e['url']}")
        if e.get("source_post"):
            print(f"  source: {e['source_post']}")
        if e.get("prompt"):
            print("  prompt: " + e["prompt"][:300].replace("\n", " ") + ("..." if len(e["prompt"]) > 300 else ""))
    print(f"\n{len(results)} shown of {len(hits)} tag matches ({len(idx)} entries total). Credit the creator; inspiration only.")


if __name__ == "__main__":
    main()
