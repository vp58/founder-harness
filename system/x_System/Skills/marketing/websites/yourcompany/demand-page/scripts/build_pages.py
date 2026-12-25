#!/usr/bin/env python3
"""Build pages.json by fetching all published demand.php pages directly from WP REST API.

Mirrors the MCP search_ai_content type=demand-page result, but uses WP REST as the
durable source so this is re-runnable without MCP dependency.
"""
import json
import subprocess
import urllib.request
import ssl
import base64
import html
from pathlib import Path

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
AUDIT = Path(__file__).resolve().parent.parent
USER = subprocess.check_output([GET_SECRET, "yourco-wp-username"], text=True).strip()
PWD = subprocess.check_output([GET_SECRET, "yourco-wp-app-password"], text=True).strip()
AUTH = base64.b64encode(f"{USER}:{PWD}".encode()).decode()


def fetch_all_pages():
    ctx = ssl.create_default_context()
    all_pages = []
    page = 1
    while True:
        url = (
            "https://company.example/wp-json/wp/v2/pages"
            f"?per_page=100&status=publish&page={page}"
            "&_fields=id,title,slug,link,status,template"
        )
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Authorization": f"Basic {AUTH}",
            },
        )
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            if e.code == 400:
                break
            raise
        if not data:
            break
        all_pages.extend(data)
        if len(data) < 100:
            break
        page += 1
    return all_pages


def main():
    all_pages = fetch_all_pages()
    demand = [p for p in all_pages if p.get("template") == "demand.php"]
    out = []
    for r in demand:
        title_raw = r["title"].get("rendered", "") if isinstance(r["title"], dict) else r["title"]
        out.append(
            {
                "id": r["id"],
                "title": html.unescape(title_raw),
                "slug": r["slug"],
                "permalink": r["link"],
                "status": r["status"],
            }
        )
    (AUDIT / "pages.json").write_text(json.dumps(out, indent=2))
    print(f"Wrote {len(out)} published demand pages")


if __name__ == "__main__":
    main()
