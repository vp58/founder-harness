#!/usr/bin/env python3
"""
Read-only audit helper for YourCompany WordPress posts.

Reads yourco-wp-username and yourco-wp-app-password from the key store and
queries the WP REST API.

Usage:
  # Current post metadata (date, modified, featured_media, status)
  wp_post_audit.py --post-id 12345

  # List revisions (id, modified, author, body word count, body sha)
  wp_post_audit.py --post-id 12345 --revisions

  # Show one revision (metadata only by default)
  wp_post_audit.py --post-id 12345 --revision 12345

  # Word-level unified diff between two revisions
  wp_post_audit.py --post-id 12345 --diff 23456,23457

  # Save rendered HTML bodies for offline diffing
  wp_post_audit.py --post-id 12345 --save-bodies /tmp/12345

Notes:
- WordPress only creates a revision when title/excerpt/content changes.
  A run that touches only metadata (date, featured_media, categories)
  will NOT produce a new revision row.
- Older revisions can be pruned (WP_POST_REVISIONS). If a revision is
  missing, that is one possible explanation.
- Read-only. Never POSTs.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import pathlib
import re
import sys
from typing import Any

import subprocess

import requests

VAULT = pathlib.Path("__HARNESS_HOME__")
GET_SECRET = str(VAULT / "x_System" / "Scripts" / "get-secret.sh")
BASE = "https://company.example/wp-json/wp/v2"


def auth() -> tuple[str, str]:
    user = subprocess.check_output([GET_SECRET, "yourco-wp-username"], text=True).strip()
    pw = subprocess.check_output([GET_SECRET, "yourco-wp-app-password"], text=True).strip()
    return (user, pw)


def get(path: str, **params: Any) -> Any:
    r = requests.get(f"{BASE}{path}", auth=auth(), params=params, timeout=30)
    r.raise_for_status()
    return r.json()


def normalize(html: str) -> str:
    html = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
    html = re.sub(r"\s+", " ", html)
    return html.strip()


def body_stats(html: str) -> tuple[str, int]:
    norm = normalize(html)
    sha = hashlib.sha256(norm.encode()).hexdigest()[:10]
    words = len(re.findall(r"\w+", norm))
    return sha, words


def show_post(post_id: int) -> None:
    p = get(
        f"/posts/{post_id}",
        _fields="id,date,modified,status,featured_media,author,categories,title,link",
    )
    print(json.dumps(p, indent=2))


def list_revisions(post_id: int) -> None:
    revs = get(
        f"/posts/{post_id}/revisions",
        per_page=100,
        _fields="id,date,modified,author,parent,title,content",
    )
    print(f"{len(revs)} revision(s) for post {post_id}")
    for rev in revs:
        body = (rev.get("content") or {}).get("rendered", "") or ""
        sha, words = body_stats(body)
        title = (rev.get("title") or {}).get("rendered", "") or ""
        print(
            f"  rev {rev['id']:>7}  modified={rev['modified']}  "
            f"author={rev.get('author')}  body_sha={sha}  words={words}  "
            f"title={title[:60]}"
        )


def show_revision(post_id: int, rev_id: int) -> None:
    rev = get(
        f"/posts/{post_id}/revisions/{rev_id}",
        _fields="id,date,modified,author,parent,title,content,excerpt",
    )
    body = (rev.get("content") or {}).get("rendered", "") or ""
    sha, words = body_stats(body)
    print(json.dumps(
        {
            "id": rev["id"],
            "modified": rev["modified"],
            "author": rev.get("author"),
            "parent": rev.get("parent"),
            "title": (rev.get("title") or {}).get("rendered"),
            "body_sha": sha,
            "body_words": words,
        },
        indent=2,
    ))


def diff_revisions(post_id: int, a_id: int, b_id: int, ctx: int = 4) -> None:
    a = get(f"/posts/{post_id}/revisions/{a_id}", _fields="content")
    b = get(f"/posts/{post_id}/revisions/{b_id}", _fields="content")
    a_words = normalize(a["content"]["rendered"]).split()
    b_words = normalize(b["content"]["rendered"]).split()
    diff = list(difflib.unified_diff(
        a_words, b_words, fromfile=f"rev{a_id}", tofile=f"rev{b_id}",
        n=ctx, lineterm=""
    ))
    print(f"diff lines: {len(diff)}")
    for line in diff:
        print(line)


def save_bodies(post_id: int, out_dir: pathlib.Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    revs = get(f"/posts/{post_id}/revisions", per_page=100, _fields="id,modified,content")
    for rev in revs:
        body = (rev.get("content") or {}).get("rendered", "") or ""
        out = out_dir / f"rev_{rev['id']}_{rev['modified'].replace(':', '-')}.html"
        out.write_text(body, encoding="utf-8")
        print(f"wrote {out} ({len(body)} bytes)")


def backup_current(post_id: int, out_path: pathlib.Path, source_url: str) -> None:
    """Save the current raw post body and carry-forward metadata as a refresh backup."""
    post = get(f"/posts/{post_id}", context="edit")
    title = (post.get("title") or {}).get("raw", "")
    if out_path.exists():
        raise RuntimeError(f"refusing to overwrite backup: {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "---",
        f"title: {json.dumps(title, ensure_ascii=False)}",
        f"date: {json.dumps(post.get('date', '')[:10])}",
        f"source_url: {json.dumps(source_url)}",
        f"source_post_id: {post['id']}",
        f"source_status: {post['status']}",
        f"source_categories: {json.dumps(post.get('categories', []))}",
        f"source_featured_media: {int(post.get('featured_media') or 0)}",
        f"source_seo: {json.dumps(post.get('seo'), ensure_ascii=False)}",
        "backup_type: original-html",
        "---",
        "",
        "# Pre-refresh original HTML backup",
        "",
        "Exact raw WordPress HTML captured before any staging draft was created or edited.",
        "",
        "```html",
        (post.get("content") or {}).get("raw", ""),
        "```",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "backup": str(out_path),
        "post_id": post["id"],
        "title": title,
        "source_status": post["status"],
        "categories": post.get("categories", []),
        "featured_media": post.get("featured_media", 0),
        "author": post.get("author"),
        "date": post.get("date"),
        "date_gmt": post.get("date_gmt"),
        "content_chars": len((post.get("content") or {}).get("raw", "")),
    }, indent=2, ensure_ascii=False))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--post-id", type=int, required=True)
    p.add_argument("--revisions", action="store_true", help="List all revisions")
    p.add_argument("--revision", type=int, help="Show one revision (metadata)")
    p.add_argument("--diff", help="Diff two revision IDs, comma separated, e.g. 23456,23457")
    p.add_argument("--save-bodies", help="Save rendered HTML for every revision to this dir")
    p.add_argument("--backup-current", help="Save current raw HTML and metadata to this Markdown path")
    p.add_argument("--source-url", help="Canonical source URL for --backup-current")
    p.add_argument("--context", type=int, default=4, help="Diff context lines")
    args = p.parse_args(argv)

    if args.backup_current:
        if not args.source_url:
            p.error("--source-url is required with --backup-current")
        backup_current(args.post_id, pathlib.Path(args.backup_current), args.source_url)
    elif args.diff:
        a_id, b_id = (int(x) for x in args.diff.split(","))
        diff_revisions(args.post_id, a_id, b_id, ctx=args.context)
    elif args.revision:
        show_revision(args.post_id, args.revision)
    elif args.save_bodies:
        save_bodies(args.post_id, pathlib.Path(args.save_bodies))
    elif args.revisions:
        list_revisions(args.post_id)
    else:
        show_post(args.post_id)
    return 0


if __name__ == "__main__":
    sys.exit(main())
