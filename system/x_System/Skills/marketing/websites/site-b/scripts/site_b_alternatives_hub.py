"""site-b alternatives hub page: build, append and verify.

The hub at https://site-b.example/alternatives is the parent of every
site-b comparison page. It is generated, never hand curated, so it cannot
go stale: the daily alternatives cron calls `add()` in the same run that
publishes a page, and `verify_live()` fails that run if the new URL is not
rendering on the live hub.

Manifest of record: reference/alternatives-hub.json (category -> entries).
Anchor rule (SKILL.md): the linked span is the NAME only, at
most 7 words, no qualifying connectives. The description sits outside the link.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
sys.path.insert(0, str(VAULT / "x_System/Skills/marketing/websites/site-b/blog-refresh/scripts"))
from site_b_auth import get_wp_credentials  # noqa: E402

BASE = "https://site-b.example/wp-json/wp/v2"
SITE = "https://site-b.example"
HUB_SLUG = "alternatives"
HUB_URL = f"{SITE}/{HUB_SLUG}"
MANIFEST = HERE.parent / "reference" / "alternatives-hub.json"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"

TITLE = "Software Alternatives: Every site-b Comparison"
H1 = "Find the software alternatives comparison you need"
META = ("Every site-b software alternatives comparison in one place, grouped by category: "
        "AI agents, workflow and BPM, compliance and GRC, work management, CRM and SOP software.")

MAX_DROPPED = 3

BANNED_IN_ANCHOR = {"for", "to", "that", "before", "when", "which", "because", "while"}


def load():
    return json.loads(MANIFEST.read_text())


def save(data):
    MANIFEST.write_text(json.dumps(data, indent=1) + "\n")


def check_anchor(name):
    words = name.split()
    if len(words) > 7:
        raise ValueError(f"Anchor over 7 words: {name!r}")
    bad = {w.lower().strip(",.") for w in words} & BANNED_IN_ANCHOR
    if bad:
        raise ValueError(f"Anchor contains a qualifying connective {sorted(bad)}: {name!r}")


def esc(text):
    return html.escape(text, quote=False)


def render(data):
    cats = data["categories"]
    total = sum(len(v) for v in cats.values())
    lede = (
        '<div class="text-xl text-darkgray">We publish these comparisons as a company with a commercial interest in YourCompany and YourProduct. '
        f'This hub lists all {total} comparison pages we maintain, grouped by category, so you can go '
        'straight to the buying decision in front of you instead of hunting through the blog.<br /><br />'
        'Every page on the list compares real named products against the same practical question: can a '
        'smaller team actually run its documented procedures on this, with approvals, evidence and a '
        'sensible implementation effort. Pages are added here the day they publish.</div>'
    )
    blocks = [lede]
    for cat, items in cats.items():
        blocks.append(
            f'<h2 class="text-3xl text-black mt-24 mb-8" style="margin-bottom:24px">'
            f'<span class="border-b-4 border-green">{esc(cat)}</span></h2>'
        )
        lis = []
        for it in items:
            check_anchor(it["name"])
            lis.append(
                '<li style="margin:0 0 20px 0;padding:0;list-style:none">'
                '<i class="fa-regular fa-angle-right"></i>&nbsp;'
                f'<a class="text-darkgreen hover:text-green underline" href="{SITE}{it["path"]}">'
                f'{esc(it["name"])}</a>. {esc(it["description"])}</li>'
            )
        blocks.append(
            '<div class="text-lg text-darkgray"><ul class="text-black" '
            'style="list-style:none;margin:0;padding:0">' + "".join(lis) + '</ul></div>'
        )
    body = "\n\n".join(blocks)
    return "<!-- wp:html -->\n" + body + "\n<!-- /wp:html -->"


def wp_get(path, **params):
    r = requests.get(f"{BASE}/{path}", auth=get_wp_credentials(),
                     headers={"User-Agent": UA}, params=params, timeout=60)
    r.raise_for_status()
    return r.json()


def hub_page():
    found = wp_get("pages", slug=HUB_SLUG, status="publish,draft,private", context="edit")
    return found[0] if found else None


def page_is_live(path, attempts=2):
    """HTTP 200 on the public site, no redirect. A draft, a 404 or a redirect is
    not a hub member: linking it would put a dead link on a live page."""
    url = SITE + path
    for attempt in range(attempts):
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=30, allow_redirects=False)
            if r.status_code == 200:
                return True
            if r.status_code < 500:
                return False
        except requests.RequestException:
            pass
        if attempt + 1 < attempts:
            time.sleep(5)
    return False


def live_only(data, must_include=None):
    """Drop entries whose page is not HTTP 200 on the live site. Fails closed if
    many look dead at once (a site or network fault, not stale entries), so a bad
    minute never strips the hub. `must_include` is the page being added; it must
    be live or the whole update is refused."""
    kept = {}
    dropped = []
    for cat, items in data["categories"].items():
        for it in items:
            if page_is_live(it["path"]):
                kept.setdefault(cat, []).append(it)
            else:
                dropped.append(it["path"])
    if must_include and must_include in dropped:
        raise RuntimeError(f"Refusing hub update: {must_include} is not HTTP 200 on the live site")
    total = sum(len(v) for v in data["categories"].values())
    if len(dropped) > max(MAX_DROPPED, total // 5):
        raise RuntimeError(f"Refusing hub update: {len(dropped)} of {total} entries not live, "
                           "looks like a site or network fault: " + ", ".join(dropped))
    return {**data, "categories": kept}, dropped


def save_hub(publish=False, data=None, attempts=3):
    """Write the hub page body to WordPress and CONFIRM it. Idempotent. Does not
    touch the manifest; callers persist the list only after this returns.
    Transient WordPress failures are retried; the final failure raises."""
    data = load() if data is None else data
    content = render(data)
    last = None
    for attempt in range(attempts):
        try:
            page = hub_page()
            payload = {"title": H1, "slug": HUB_SLUG, "content": content}
            if page is None:
                payload["status"] = "publish" if publish else "draft"
                r = requests.post(f"{BASE}/pages", auth=get_wp_credentials(),
                                  headers={"User-Agent": UA}, json=payload, timeout=90)
            else:
                if publish and page["status"] != "publish":
                    payload["status"] = "publish"
                r = requests.post(f"{BASE}/pages/{page['id']}", auth=get_wp_credentials(),
                                  headers={"User-Agent": UA}, json=payload, timeout=90)
            r.raise_for_status()
            saved = r.json()
            raw = saved.get("content", {}).get("raw", "")
            if raw and raw.strip() != content.strip():
                raise RuntimeError("Hub body did not survive the save byte for byte")
            return saved
        except (requests.RequestException, RuntimeError, ValueError) as exc:
            last = exc
            if attempt + 1 < attempts:
                time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"Hub WordPress update failed after {attempts} attempts: {last}")


def publish_hub(data, publish=True, must_include=None):
    """The only path that changes the hub. Filter to live pages, confirm the
    WordPress save, and only THEN write the manifest, so the list can never run
    ahead of the live hub."""
    data, dropped = live_only(data, must_include=must_include)
    saved = save_hub(publish=publish, data=data)
    save(data)
    return saved, dropped


def build(publish=False):
    saved, dropped = publish_hub(load(), publish=publish)
    return {"id": saved["id"], "status": saved["status"], "link": saved["link"], "dropped_not_live": dropped}


def add(name, path, category, description, publish=True):
    """Append one comparison page to the hub. Idempotent on path. The manifest is
    written only after WordPress confirms the new hub body. An entry already in
    the manifest but missing from the LIVE hub (an earlier failed save) is
    re-published rather than skipped."""
    check_anchor(name)
    data = load()
    cats = data["categories"]
    for items in cats.values():
        for it in items:
            if it["path"] == path:
                if verify_live(SITE + path)["passed"]:
                    return {"added": False, "reason": "already listed", "path": path}
                saved, dropped = publish_hub(data, publish=publish, must_include=path)
                return {"added": True, "reason": "listed but missing from live hub, republished",
                        "path": path, "hub_id": saved["id"], "dropped_not_live": dropped}
    cats.setdefault(category, []).append(
        {"name": name, "path": path, "description": description})
    saved, dropped = publish_hub(data, publish=publish, must_include=path)
    return {"added": True, "path": path, "hub_id": saved["id"], "hub_url": saved["link"],
            "dropped_not_live": dropped}


def verify_live(url):
    """Read the LIVE hub and confirm the URL renders on it. Source of truth is
    the rendered page, never the manifest or the save response."""
    want = url.rstrip("/").replace("http://", "https://")
    r = requests.get(HUB_URL, headers={"User-Agent": UA}, timeout=60)
    ok_status = r.status_code == 200
    body = r.text
    path = want.replace(SITE, "")
    present = bool(re.search(r'href="[^"]*' + re.escape(path) + r'/?"', body))
    return {"hub_url": HUB_URL, "http_status": r.status_code, "target": want,
            "present_on_live_hub": present, "passed": ok_status and present}


def public_get(path, **params):
    """Unauthenticated REST read: only published content is visible, which is
    exactly the audit's universe, and it needs no credential."""
    r = requests.get(f"{BASE}/{path}", headers={"User-Agent": UA}, params=params, timeout=60)
    r.raise_for_status()
    return r.json()


def live_hub_paths():
    """Paths the LIVE hub actually renders as list entries."""
    r = requests.get(HUB_URL, headers={"User-Agent": UA}, timeout=60)
    r.raise_for_status()
    hrefs = re.findall(r'<a class="text-darkgreen hover:text-green underline" href="([^"]+)"', r.text)
    return {"/" + h.split("site-b.example", 1)[-1].strip("/") for h in hrefs}


def live_comparison_pages():
    live = []
    for kind in ("pages", "posts"):
        page = 1
        while True:
            batch = public_get(kind, search="alternatives", per_page=100, page=page)
            if not batch:
                break
            live.extend(batch)
            if len(batch) < 100:
                break
            page += 1
    out = {}
    for item in live:
        path = "/" + item["link"].replace(SITE, "").strip("/")
        slug = path.rstrip("/").rsplit("/", 1)[-1].removesuffix(".html")
        # Comparison assets only. Glossary and library entries that merely use the
        # word are not comparison pages and are not hub members.
        if not slug.endswith(("alternatives", "alternative")) or path.startswith("/library/"):
            continue
        if path.rstrip("/") == "/" + HUB_SLUG:
            continue
        out[path.rstrip("/")] = item["title"]["rendered"]
    return out


def audit():
    """Read-only drift check, LIVE against LIVE: every published comparison page
    must render on the live hub, and every hub entry must be a published page
    that answers HTTP 200. The manifest is not the source of truth here; a list
    that ran ahead of a failed hub save must not hide an orphan. Manifest drift
    is reported for information. Exit code 1 when anything is wrong."""
    published = live_comparison_pages()
    on_hub = live_hub_paths()
    missing = [{"title": t, "path": p} for p, t in sorted(published.items()) if p not in on_hub]
    dead = [p for p in sorted(on_hub) if p not in published and not page_is_live(p)]
    listed = {it["path"].rstrip("/") for items in load()["categories"].values() for it in items}
    return {"live_hub_entries": len(on_hub), "published_comparison_pages": len(published),
            "missing_from_hub": missing, "dead_links_on_hub": dead,
            "manifest_not_on_live_hub": sorted(listed - on_hub),
            "live_hub_not_in_manifest": sorted(on_hub - listed),
            "passed": bool(on_hub) and not missing and not dead}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--publish", action="store_true")
    a = sub.add_parser("add")
    for f in ("name", "path", "category", "description"):
        a.add_argument("--" + f, required=True)
    v = sub.add_parser("verify"); v.add_argument("--url", required=True)
    sub.add_parser("render")
    sub.add_parser("audit")
    args = ap.parse_args()
    if args.cmd == "build":
        print(json.dumps(build(publish=args.publish)))
    elif args.cmd == "add":
        print(json.dumps(add(args.name, args.path, args.category, args.description)))
    elif args.cmd == "audit":
        out = audit()
        print(json.dumps(out, indent=2))
        if not out["passed"]:
            raise SystemExit(1)
    elif args.cmd == "verify":
        out = verify_live(args.url)
        print(json.dumps(out))
        sys.exit(0 if out["passed"] else 1)
    else:
        print(render(load()))


if __name__ == "__main__":
    main()
