#!/usr/bin/env python3
"""YourCompany blog structure gate (fail closed).

Why: two posts once went live on company.example/blog without the
structure the blog skill requires. A launch post and a guest article
had no `<!--more-->` cut, so the blog index printed both posts in full, and
the guest article also had no hero image and no featured image. Nothing in the
publish path checked for it.

Modes
  hook   PreToolUse hook for mcp__yourco-wordpress__create_ai_post_draft and
         mcp__yourco-wordpress__update_ai_post_draft. Reads the hook JSON on stdin
         and blocks any write whose content_html breaks the structure.
  live   Checks rendered posts: --url <post url> (repeatable) or --file <saved
         html> (repeatable). Exit 1 if any fails.
  feed   Checks the newest N posts in https://company.example/feed/ and exits 1
         if any fails. Use it as the after-publish watcher.

Structure checked (from blog/SKILL.md Steps 6, 9 and 10 and Hard Rules)
  more_tag        content has `<!--more-->` (live: `<span id="more-NNN">`)
  more_after_intro the cut sits after at least one body paragraph
  hero_first      the first element of the body is the hero image
  hero_matches_featured  hero image is wp-image-<featured_media> (hook, when
                  featured_media is in the payload)
  featured_media  create payloads carry a non-zero featured_media
  categories_2    create payloads carry exactly 2 categories; live posts show 2
  og_image        live posts do not fall back to the generic share image

Partial updates without content_html (metadata, title only) are allowed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request

HOOK_TOOLS = re.compile(r"^mcp__yourco-wordpress__(create|update)_ai_post_draft$")
HERO_START = re.compile(
    r"^\s*(<!--\s*wp:image[^>]*-->\s*)?(<figure[^>]*>\s*)?(<p[^>]*>\s*)?(<a[^>]*>\s*)?<img\b",
    re.I,
)


def check_content(content: str, featured_media=None, categories=None, creating=False) -> list[str]:
    fails: list[str] = []
    if "<!--more-->" not in content:
        fails.append("more_tag: no <!--more--> cut, so the blog index prints the whole post (Step 6)")
    else:
        before = content.split("<!--more-->", 1)[0]
        if not re.search(r"<p\b[^>]*>(?!\s*<img)", before, re.I):
            fails.append("more_after_intro: <!--more--> must sit after the intro paragraphs, not above them")
    if not HERO_START.search(content):
        fails.append("hero_first: body must open with the hero image (Step 10)")
    if featured_media not in (None, 0):
        m = re.search(r"<img\b[^>]*>", content, re.I)
        if m and f"wp-image-{featured_media}" not in m.group(0):
            fails.append(f"hero_matches_featured: first image is not wp-image-{featured_media}")
    if creating:
        if not featured_media:
            fails.append("featured_media: create payload has no featured image (Step 9)")
        if categories is None or len(categories) != 2:
            fails.append("categories_2: a new post needs exactly 2 existing categories (Hard Rules)")
    elif categories is not None and len(categories) != 2:
        fails.append("categories_2: every update must leave exactly 2 categories (Hard Rules)")
    if categories and any(str(c) in ("1", "uncategorized") for c in categories):
        fails.append("categories_2: Uncategorized is never one of the 2 categories")
    return fails


def check_html(html: str) -> list[str]:
    fails: list[str] = []
    more = re.search(r'<span id="more-\d+"', html)
    if not more:
        fails.append("more_tag: no read-more cut on the live post, the blog index prints it in full")
    cats = re.findall(r'rel="category tag"', html)
    if len(cats) != 2:
        fails.append(f"categories_2: live post shows {len(cats)} categories, the skill wants 2")
    og = re.search(r'property="og:image" content="([^"]+)"', html)
    if not og or og.group(1).endswith("/generic.png"):
        fails.append("og_image: share image falls back to the generic image (no featured image)")
    if more:
        head = html[: more.start()]
        # the hero is the first wp-image in the article body, before the cut
        body_start = max(head.rfind('class="entry-content'), head.rfind("<article"), head.rfind('class="content'))
        seg = head[body_start:] if body_start > 0 else head[-6000:]
        if not re.search(r"<img\b[^>]*wp-image-\d+", seg):
            fails.append("hero_first: no hero image above the cut")
    return fails


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (yourco-blog-structure-gate)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "ignore")


def hook_main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception as exc:  # fail closed on garbage
        print(json.dumps({"decision": "block", "reason": f"YourCompany BLOG STRUCTURE GATE: unreadable hook input ({exc})"}))
        return 0
    tool = data.get("tool_name", "")
    if not HOOK_TOOLS.match(tool):
        return 0
    ti = data.get("tool_input") or {}
    content = ti.get("content_html")
    if content is None:
        return 0
    creating = tool.endswith("create_ai_post_draft")
    fails = check_content(content, ti.get("featured_media"), ti.get("categories"), creating)
    if fails:
        reason = (
            "YourCompany BLOG STRUCTURE GATE: this post breaks the company.example blog structure "
            "(x_System/Skills/marketing/websites/yourcompany/blog/SKILL.md). Fix and retry:\n- "
            + "\n- ".join(fails)
        )
        print(json.dumps({"decision": "block", "reason": reason}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    sub.add_parser("hook")
    lv = sub.add_parser("live")
    lv.add_argument("--url", action="append", default=[])
    lv.add_argument("--file", action="append", default=[])
    fd = sub.add_parser("feed")
    fd.add_argument("--limit", type=int, default=10)
    ct = sub.add_parser("content")
    ct.add_argument("--json", required=True, help="file with {content_html, featured_media, categories}")
    ct.add_argument("--create", action="store_true")
    a = ap.parse_args()

    if a.mode == "hook":
        return hook_main()

    results: list[tuple[str, list[str]]] = []
    if a.mode == "content":
        d = json.load(open(a.json))
        d = d.get("data", {}).get("result", d)
        results.append((a.json, check_content(d.get("content_html", ""), d.get("featured_media"), d.get("categories"), a.create)))
    elif a.mode == "live":
        for u in a.url:
            results.append((u, check_html(fetch(u))))
        for f in a.file:
            results.append((f, check_html(open(f, encoding="utf-8", errors="ignore").read())))
    elif a.mode == "feed":
        xml = fetch("https://company.example/feed/")
        links = re.findall(r"<item>.*?<link>(.*?)</link>", xml, re.S)[: a.limit]
        for u in links:
            results.append((u, check_html(fetch(u))))
    bad = 0
    for name, fails in results:
        print(("FAIL " if fails else "PASS ") + name)
        for f in fails:
            print("   - " + f)
        bad += bool(fails)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
