#!/usr/bin/env python3
"""Hard-fail any public-property file or build output that links a private site.

Rule: no-private-site-links-public: never link to a private site (e.g. https://pages.example/) on
public properties; use a designated public personal site instead.
pages.example is never an author link, sameAs profile, bio link or swap target on any public
page. Use https://blog.example/ where a personal site is wanted.

Usage:
  public_private_link_check.py PATH [PATH ...]   # files or directories (e.g. a site's dist/)
  public_private_link_check.py --url URL [...]   # fetch live pages and check the HTML
Exit 1 on any hit, printing file:line (or URL) for each.
"""
import argparse
import os
import re
import sys
import urllib.request

PRIVATE = re.compile(r"pages\.example|pages-example\.pages\.dev", re.I)
TEXT_EXT = {".html", ".htm", ".xml", ".json", ".txt", ".md", ".mdx", ".astro", ".js", ".mjs",
            ".ts", ".tsx", ".jsx", ".css", ".php", ".yml", ".yaml", ".njk", ".liquid", ".svg"}
SKIP_DIRS = {"node_modules", ".git", ".astro", ".wrangler", ".cache"}


def scan_text(label, text):
    hits = []
    for n, line in enumerate(text.splitlines(), 1):
        for m in PRIVATE.finditer(line):
            s = max(0, m.start() - 40)
            hits.append(f"{label}:{n}: {line[s:m.end() + 40].strip()}")
    return hits


def scan_path(p):
    hits = []
    if os.path.isfile(p):
        files = [p]
    else:
        files = []
        for root, dirs, fs in os.walk(p):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            files += [os.path.join(root, f) for f in fs if os.path.splitext(f)[1].lower() in TEXT_EXT]
    for f in files:
        try:
            hits += scan_text(f, open(f, encoding="utf-8", errors="ignore").read())
        except OSError:
            continue
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--url", action="append", default=[])
    a = ap.parse_args()
    if not a.paths and not a.url:
        ap.error("give a path or --url")
    hits = []
    for p in a.paths:
        hits += scan_path(p)
    for u in a.url:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (link-check)"})
        hits += scan_text(u, urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore"))
    for h in hits:
        print("FAIL private site link " + h)
    if hits:
        print(f"{len(hits)} private-site link(s). pages.example never goes on a public property.")
        sys.exit(1)
    print("PASS no private-site links")


if __name__ == "__main__":
    main()
