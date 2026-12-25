#!/usr/bin/env python3
"""Fail a blog publish when the URL slug is the auto title slug or too long.

Why: a product launch post once went
live at /announcing-yourproduct-your-team-doesnt-need-more-tools-it-needs-clarity/,
the slug WordPress made from the title. They wanted /announcing-yourproduct/ and asked
for the blog skill to set the slug properly every time.

What is at stake: a slug becomes the public URL. Changing it after publish is a
live URL change that needs their approval code, can break shared links, and
resets search signals. So the slug is chosen before the first publish.

Standard, taken from the best company.example posts (the-operations-platform,
yourcompany-product-launch-news, yourcompany-for-enterprise, haccp-plan,
case-study-acme): lowercase words joined by hyphens, the keyword or the
news, at most 5 words and 50 characters, no year unless the year is the topic,
never the title run through a slugifier when the title is longer than 5 words.

Usage:
  slug_check.py --slug announcing-yourproduct --title "Announcing YourProduct: Your Team ..."
  slug_check.py --self-test
Exit 0 = pass, 1 = fail (reasons printed), 2 = bad input.
"""
from __future__ import annotations

import argparse
import html
import re
import sys
import unicodedata

MAX_WORDS = 5
MAX_CHARS = 50
STOPWORDS = {"a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "for", "with", "your",
             "you", "it", "is", "its", "doesnt", "dont", "isnt", "why", "how", "what", "it's"}


def title_slug(title: str) -> str:
    """Approximate WordPress sanitize_title() on a post title."""
    t = html.unescape(title)
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    t = t.lower().replace("'", "").replace("’", "")
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return re.sub(r"-{2,}", "-", t)


def check(slug: str, title: str = "") -> list[str]:
    fails: list[str] = []
    if not slug:
        return ["slug is empty: choose one before publish, never let WordPress derive it"]
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        fails.append(f"'{slug}' must be lowercase letters and digits joined by single hyphens")
    words = slug.split("-")
    if len(words) > MAX_WORDS:
        fails.append(f"'{slug}' has {len(words)} words; keep it to {MAX_WORDS} or fewer")
    if len(slug) > MAX_CHARS:
        fails.append(f"'{slug}' is {len(slug)} characters; keep it to {MAX_CHARS} or fewer")
    if title:
        auto = title_slug(title)
        if len(auto.split("-")) > MAX_WORDS and slug == auto:
            fails.append("slug is the auto title slug; pick the keyword or the news instead")
    if re.search(r"-\d+$", slug) and not re.search(r"(19|20)\d\d$", slug):
        fails.append(f"'{slug}' ends in a WordPress duplicate suffix; the clean slug is taken, pick another")
    stop = [w for w in words if w in STOPWORDS]
    if len(words) > 2 and len(stop) * 2 >= len(words):
        fails.append(f"'{slug}' is mostly filler words ({', '.join(stop)})")
    return fails


def self_test() -> int:
    title = "Announcing YourProduct: Your Team Doesn&#8217;t Need More Tools. It Needs Clarity."
    cases = [
        ("announcing-product-your-team-doesnt-need-more-tools-it-needs-clarity", title, False),
        ("announcing-product", title, True),
        ("the-operations-platform", "The Operations Platform", True),
        ("yourcompany-product-launch-news", "YourCompany Launches New Platform", True),
        ("haccp-plan", "HACCP Plan: Why It's Important", True),
        ("haccp-plan-2", "HACCP Plan", False),
        ("Announcing_YourProduct", title, False),
    ]
    bad = 0
    for slug, t, want in cases:
        got = not check(slug, t)
        mark = "ok " if got == want else "BAD"
        bad += got != want
        print(f"{mark} {'pass' if got else 'fail'}  {slug}")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slug")
    ap.add_argument("--title", default="")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if a.slug is None:
        print("give --slug (and --title)", file=sys.stderr)
        return 2
    fails = check(a.slug.strip().strip("/"), a.title)
    if fails:
        print("SLUG FAIL")
        for f in fails:
            print(f"- {f}")
        return 1
    print(f"SLUG PASS {a.slug}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
