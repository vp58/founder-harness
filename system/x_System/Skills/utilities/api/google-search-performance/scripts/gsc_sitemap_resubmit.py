#!/usr/bin/env python3
"""Resubmit sitemaps to Google Search Console.

Why this exists: there is NO public API to "Request Indexing" for ordinary pages.
The Indexing API is restricted by Google policy to JobPosting and BroadcastEvent,
and the URL Inspection API is read-only. The only programmatic nudge available is
a sitemap (re)submission, which asks Google to re-download the sitemap and
recrawl what changed. It does not consume any per-URL quota.

Sitemap submission needs the WRITE scope
(https://www.googleapis.com/auth/webmasters). The google-seo-token Keychain item is
read-only on purpose; this script uses the separate google-seo-write-token item.

Browser consent requires explicit --authorize. Normal use is non-interactive.

  python3 gsc_sitemap_resubmit.py                      # default: company.example sitemap index
  python3 gsc_sitemap_resubmit.py --site sc-domain:company.example \
      --sitemap https://company.example/sitemap.xml --sitemap https://company.example/page-sitemap.xml
  python3 gsc_sitemap_resubmit.py --list               # just show what GSC currently holds
"""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
from seo_credentials import load_credentials, save_credentials, WRITE_ACCOUNT
CLIENT_SECRET = Path(
    os.environ.get(
        "GOOGLE_SEO_CLIENT_SECRET",
        str(Path.home() / ".config" / "gws-work" / "client_secret.json"),
    )
)

SCOPES = ["https://www.googleapis.com/auth/webmasters"]

DEFAULT_SITE = "sc-domain:company.example"
DEFAULT_SITEMAPS = ["https://company.example/sitemap.xml"]


def get_service():
    from googleapiclient.discovery import build
    creds = load_credentials(SCOPES, WRITE_ACCOUNT)
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=DEFAULT_SITE)
    ap.add_argument("--sitemap", action="append", default=None)
    ap.add_argument("--list", action="store_true", help="list submitted sitemaps and exit")
    args = ap.parse_args()

    svc = get_service()
    if svc is None:
        return 2

    def show():
        res = svc.sitemaps().list(siteUrl=args.site).execute()
        for sm in res.get("sitemap", []):
            print(
                f"  {sm['path']}  submitted={sm.get('lastSubmitted')} "
                f"downloaded={sm.get('lastDownloaded')} errors={sm.get('errors')} "
                f"warnings={sm.get('warnings')}"
            )
        if not res.get("sitemap"):
            print("  (none)")

    print(f"Sitemaps currently registered for {args.site}:")
    show()
    if args.list:
        return 0

    rc = 0
    print("\nSubmitting:")
    for sm in args.sitemap or DEFAULT_SITEMAPS:
        try:
            svc.sitemaps().submit(siteUrl=args.site, feedpath=sm).execute()
            print(f"  OK  {sm}")
        except Exception as e:
            print(f"  ERR {sm}: {str(e)[:200]}", file=sys.stderr)
            rc = 1

    print("\nAfter submission:")
    show()
    print(
        "\nNote: a successful submission is a queued request, not proof of reindexing. "
        "Google recrawls on its own schedule, typically days to weeks."
    )
    return rc


if __name__ == "__main__":
    sys.exit(main())
