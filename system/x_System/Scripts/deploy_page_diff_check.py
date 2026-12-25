#!/usr/bin/env python3
"""Deploy-time live page check for static sites (P0).

A static deploy replaces the whole site. If the build is missing a page that
is live now, the deploy takes it offline. This check runs after the build and
before the upload, and refuses the deploy when any currently-live page would:
  * disappear (no file in the build and no redirect for it), or
  * change from indexable to noindex.
unless Owner approved those listed pages (one code per list) through live_page_gate.py (request --site
<site> --path <path> --to remove|noindex, then execute with their code).

Baseline of "currently live":
  * --sitemap URL: every URL in the live sitemap (and nested sitemaps).
  * plus the stored manifest of the last successful deploy (state file), which
    is the only baseline for sites without a sitemap.
  * --seed-from-git DIR: first run only, adds every page path that ever
    existed in DIR's git history and still returns 200 live.

After a successful deploy call it again with --record to store the new
manifest.

Exit codes: 0 safe, 1 would take pages offline (deploy must stop), 2 error.
"""
from __future__ import annotations
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../.."))      # this folder, wherever it is

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

STATE_DIR = Path((_HARNESS + "/x_System/Assistant/state/live-page-gate"))
APPROVALS = STATE_DIR / "static-removals.json"
UA = "Mozilla/5.0 live-page-gate deploy check"
NOINDEX_RE = re.compile(r"<meta[^>]+name=[\"']robots[\"'][^>]*content=[\"'][^\"']*noindex", re.I)


def norm(path: str) -> str:
    path = path.split("#")[0].split("?")[0]
    if path.endswith("/index.html"):
        path = path[: -len("index.html")]
    elif path.endswith(".html"):
        path = path[: -len(".html")]
    if not path.startswith("/"):
        path = "/" + path
    if path.endswith("/index"):
        path = path[: -len("index")]
    return path.rstrip("/") or "/"


def built_pages(dist: Path) -> dict:
    pages = {}
    for f in dist.rglob("*.html"):
        rel = "/" + f.relative_to(dist).as_posix()
        if rel.startswith("/_") or "/node_modules/" in rel:
            continue
        try:
            head = f.read_text(errors="replace")[:20000]
        except OSError:
            head = ""
        pages[norm(rel)] = {"noindex": bool(NOINDEX_RE.search(head))}
    return pages


def redirect_sources(files: list[str]) -> set:
    out = set()
    for fn in files:
        p = Path(fn)
        if not p.is_file():
            continue
        for line in p.read_text(errors="replace").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) >= 2 and parts[0].startswith("/"):
                out.add(norm(parts[0]))
    return out


def _get(url: str, timeout: int = 30):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def sitemap_paths(url: str, depth: int = 0) -> set:
    code, body = _get(url, 60)
    if code != 200:
        raise RuntimeError(f"sitemap {url} returned HTTP {code}; refusing to treat that as no pages")
    locs = re.findall(r"<loc>\s*(.*?)\s*</loc>", body, re.S)
    out = set()
    if "<sitemapindex" in body and depth < 3:
        for loc in locs:
            out |= sitemap_paths(loc, depth + 1)
        return out
    for loc in locs:
        out.add(norm(urllib.parse.urlsplit(loc).path))
    return out


def manifest_path(name: str) -> Path:
    return STATE_DIR / f"static-manifest-{name}.json"


def seed_from_git(repo: Path, base_url: str) -> set:
    names = subprocess.run(["git", "-C", str(repo), "log", "--all", "--name-only", "--format=", "--",
                            "src/pages", "public", "src/content/notes"],
                           capture_output=True, text=True, timeout=120).stdout.split()
    cands = set()
    for n in names:
        m = re.match(r"src/pages/(.+?)(?:/index)?\.(astro|md|mdx|html)$", n)
        if m and "[" not in m.group(1):
            cands.add(norm("/" + m.group(1)))
        m = re.match(r"public/(.+?\.html)$", n)
        if m:
            cands.add(norm("/" + m.group(1)))
        m = re.match(r"src/content/notes/(.+?)\.(md|mdx)$", n)
        if m:
            cands.add(norm("/n/" + m.group(1)))
    def live(p):
        return p, _get(base_url.rstrip("/") + p + ("/" if p != "/" else ""), 20)[0]
    with ThreadPoolExecutor(max_workers=8) as pool:
        return {p for p, code in pool.map(live, sorted(cands)) if code == 200}


def main() -> int:
    import urllib.parse  # noqa: F401
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="site key, e.g. pages.example")
    ap.add_argument("--dist", required=True)
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--sitemap")
    ap.add_argument("--redirects", action="append", default=[])
    ap.add_argument("--seed-from-git")
    ap.add_argument("--record", action="store_true", help="store the build as the deployed manifest")
    a = ap.parse_args()
    dist = Path(a.dist)
    if not dist.is_dir():
        print(f"FATAL: build dir {dist} missing", file=sys.stderr)
        return 2
    built = built_pages(dist)
    mp = manifest_path(a.name)
    if a.record:
        prev = json.loads(mp.read_text()) if mp.exists() else {"pages": {}}
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps({"pages": built, "previous_count": len(prev.get("pages", {}))}, indent=1, sort_keys=True))
        print(f"recorded {len(built)} pages for {a.name}")
        return 0
    baseline: dict = {}
    if mp.exists():
        baseline.update(json.loads(mp.read_text()).get("pages", {}))
    if a.sitemap:
        try:
            for p in sitemap_paths(a.sitemap):
                baseline.setdefault(p, {"noindex": False})
        except RuntimeError as exc:
            print(f"FATAL: {exc}", file=sys.stderr)
            return 2
    if a.seed_from_git and not mp.exists():
        seeded = seed_from_git(Path(a.seed_from_git), a.base_url)
        for p in seeded:
            baseline.setdefault(p, {"noindex": True})
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        mp.write_text(json.dumps({"pages": baseline, "seeded_from_git": len(seeded)}, indent=1, sort_keys=True))
    if not baseline:
        print("FATAL: no baseline of live pages (no sitemap, no manifest). Run with --seed-from-git once.", file=sys.stderr)
        return 2
    redirects = redirect_sources(a.redirects)
    approvals = {}
    try:
        approvals = json.loads(APPROVALS.read_text())
    except Exception:
        pass
    approved = {norm(k.split("|", 1)[1].replace(a.base_url.rstrip("/"), "")) for k in approvals if k.startswith(a.name + "|")}
    missing = sorted(p for p in baseline if p not in built and p not in redirects and p not in approved)
    # A page in the baseline that does not answer live now is not ours to protect.
    if missing:
        def still_live(p):
            return p, _get(a.base_url.rstrip("/") + p + ("/" if p != "/" else ""), 20)[0]
        with ThreadPoolExecutor(max_workers=8) as pool:
            missing = [p for p, code in pool.map(still_live, missing) if code == 200]
    to_noindex = sorted(p for p, meta in built.items() if p in baseline and not baseline[p].get("noindex")
                        and meta.get("noindex") and p not in approved)
    if missing or to_noindex:
        print("LIVE PAGE GATE: this deploy would take live pages offline. Deploy refused.", file=sys.stderr)
        for p in missing:
            print(f"  REMOVED (live now, not in build, no redirect): {a.base_url.rstrip('/')}{p}", file=sys.stderr)
        for p in to_noindex:
            print(f"  NOINDEX (indexable live, noindex in build): {a.base_url.rstrip('/')}{p}", file=sys.stderr)
        print("Fix the build so the page ships, add a redirect, or get Owner's approval (one code for the whole list; repeat --path for every page):\n"
              "  python3 __HARNESS_HOME__/x_System/Scripts/live_page_gate.py request "
              f"--site {a.name} --path <path> --to remove --reason \"...\" --channel-id <thread>", file=sys.stderr)
        return 1
    print(f"ok: {len(built)} built pages, {len(baseline)} live pages all preserved for {a.name}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"FATAL: deploy page check error {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
