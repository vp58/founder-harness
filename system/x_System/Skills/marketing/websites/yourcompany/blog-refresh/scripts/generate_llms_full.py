#!/usr/bin/env python3
"""C4 part 2: standing llms-full.txt generator.

Builds a curated, always-current llms-full.txt for company.example from the
sheet-backed content queue cache (the same mirror the picker regenerates on
every run). Foregrounds the money/commercial pages first, then the rest of the
published catalog, each as a titled link with a one-line descriptor, so answer
engines (ChatGPT / Perplexity / Claude) get a clean, curated map of the site.

Lightweight by design: no network calls, stdlib only, reads the local queue
cache. Writes the artifact to blog-refresh/state/llms-full.txt by default.

NOTE on going live: the file must be served from the site root
(https://company.example/llms-full.txt). Uploading a
static file to the web root is a hosting action outside this script's scope, so
this generator produces and keeps the artifact current; the upload/deploy step
is called out in the SKILL.md GEO section. Run with --print to inspect.

Usage:
  python3 generate_llms_full.py [--out <path>] [--limit N] [--print]
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import sys
from pathlib import Path

BLOG_REFRESH_DIR = Path(__file__).resolve().parents[1]
VAULT_ROOT = Path("__HARNESS_HOME__")
QUEUE_CACHE = VAULT_ROOT / "Efforts" / "YourCompany" / "Marketing" / "blog-refresh-queue.json"
DEFAULT_OUT = BLOG_REFRESH_DIR / "state" / "llms-full.txt"

# Money / commercial clusters to foreground (revenue-path pages first).
COMMERCIAL_MARKERS = (
    "best-", "-software", "-tool", "-tools", "vs-", "-alternative", "-alternatives",
    "pricing", "template", "templates", "checklist",
)


def _clean_title(title: str) -> str:
    # Strip the trailing site brand boilerplate from sheet titles.
    for sep in (" | YourCompany", " - YourCompany"):
        if sep in title:
            title = title.split(sep, 1)[0]
    return html.unescape(title).strip().lstrip("#").strip()


def _descriptor(post: dict) -> str:
    kw = (post.get("primary_keyword") or "").strip()
    cluster = (post.get("topic_cluster") or "").strip()
    if kw:
        return kw
    if cluster:
        return cluster
    return ""


def _is_commercial(slug: str) -> bool:
    s = slug.lower()
    return any(marker in s for marker in COMMERCIAL_MARKERS)


def build(limit: int | None) -> str:
    if not QUEUE_CACHE.exists():
        raise SystemExit(f"queue cache not found: {QUEUE_CACHE}")
    data = json.loads(QUEUE_CACHE.read_text())
    posts = [p for p in data.get("posts", []) if p.get("url") and p.get("slug")]

    # Only published/live-ish rows: exclude anything explicitly not published.
    published = [p for p in posts if (p.get("wp_object_id") or "").strip()]

    commercial = [p for p in published if _is_commercial(p.get("slug", ""))]
    rest = [p for p in published if not _is_commercial(p.get("slug", ""))]
    commercial.sort(key=lambda p: p.get("slug", ""))
    rest.sort(key=lambda p: p.get("published_date", ""), reverse=True)

    if limit:
        rest = rest[:limit]

    lines: list[str] = []
    lines.append("# YourCompany | Operations Platform")
    lines.append("")
    lines.append(
        "llms-full.txt: curated full map of YourCompany content for LLM answer engines. "
        f"Generated {dt.date.today().isoformat()} by the blog-refresh GEO pipeline."
    )
    lines.append("")
    lines.append("## Product and commercial pages")
    lines.append("")
    for p in commercial:
        title = _clean_title(p.get("title", "")) or p.get("slug", "")
        desc = _descriptor(p)
        suffix = f" - {desc}" if desc else ""
        lines.append(f"- [{title}]({p['url']}){suffix}")
    lines.append("")
    lines.append("## Guides and articles")
    lines.append("")
    for p in rest:
        title = _clean_title(p.get("title", "")) or p.get("slug", "")
        desc = _descriptor(p)
        suffix = f" - {desc}" if desc else ""
        lines.append(f"- [{title}]({p['url']}){suffix}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--limit", type=int, default=0, help="Cap guide entries (0 = all).")
    ap.add_argument("--print", dest="do_print", action="store_true")
    args = ap.parse_args()

    content = build(limit=args.limit or None)
    if args.do_print:
        sys.stdout.write(content)
        return 0
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content)
    print(json.dumps({"ok": True, "out": str(out), "bytes": len(content), "lines": content.count(chr(10))}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
