#!/usr/bin/env python3
"""
Personal Podcast feed healthcheck (fail-safe for Owner's Personal Podcast).

Independently verifies, at the LIVE end asset, that Owner's Personal Podcast feed
is healthy so the podcast can never silently disappear from their app again.

Checks, all against the live URL (never the code or a green deploy):
  1. feed.xml returns HTTP 200 and is valid, non-empty RSS/XML.
  2. Item count is >= a persisted high-water baseline (a deploy can never drop the
     back catalogue without this firing).
  3. Every episode enclosure mp3 AND every itunes:image cover resolves HTTP 200.
  4. Staleness: the newest episode is not older than STALE_DAYS. A weekly feed that
     has not gained an episode in > STALE_DAYS may indicate a failed Friday run
     (for example, if the cron worker exits while NotebookLM is
     still generating, the MP3, feed update and deployment may all be missing).

On ANY failure it alerts BOTH the Personal Podcast Discord thread and #errors, and
exits non-zero. On success it updates the baseline high-water mark and exits 0.

Run daily via com.harness.podcast-healthcheck. Safe to run by hand any time.
"""
import json
import time
import os
import subprocess
import sys
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

FEED_URL = "https://pages.example/your-page/feed.xml"
PODCAST_THREAD = "100000000004518012"   # Owner's Personal Podcast Discord thread
ERRORS_CHANNEL = "100000000007366903"   # #errors
SEND = "__HARNESS_HOME__/x_System/Scripts/notify.py"
STATE = "__HARNESS_HOME__/x_System/Assistant/scripts/healthcheck/podcast-feed-healthcheck.state.json"
STALE_DAYS = 8.0   # weekly feed: Fri to next Sat is 8 days; older than this = a missed run
UA = "owner-podcast-healthcheck/1.0"
NS = {"itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd"}


def http_status(url, method="GET", timeout=30, ranged=False, retries=2):
    """Return (code, content_type, body_bytes). body only populated for GET.

    ranged=True fetches only the first 64KB (Range header) so large media files
    are not downloaded in full; 206 is normalized to 200. Transient failures
    (timeout, reset, cold CDN cache) are retried before reporting HTTP 0.
    A full GET of an episode MP3 can time out and
    trigger a false 'audio broken (HTTP 0)' alert even when the file is playable.
    """
    last_err = ""
    for attempt in range(retries + 1):
        headers = {"User-Agent": UA}
        if ranged:
            headers["Range"] = "bytes=0-65535"
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read() if method == "GET" else b""
                status = 200 if (ranged and r.status == 206) else r.status
                return status, r.headers.get("Content-Type", ""), body
        except urllib.error.HTTPError as e:
            return e.code, "", b""
        except Exception as e:
            last_err = f"error:{e}"
            time.sleep(5 * (attempt + 1))
    return 0, last_err, b""


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return {"baseline_items": 0}


def save_state(s):
    try:
        with open(STATE, "w") as f:
            json.dump(s, f, indent=2)
    except Exception:
        pass


def alert(problems):
    ts = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")
    lines = "\n".join(f"- {p}" for p in problems)
    msg = (
        f"PODCAST FEED HEALTHCHECK FAILED ({ts})\n"
        f"Feed: {FEED_URL}\n{lines}\n"
        f"The podcast may be missing or stale in Overcast. Investigate: a weekly run likely "
        f"did not publish, or a deploy dropped the feed."
    )
    for chan in (PODCAST_THREAD, ERRORS_CHANNEL):
        try:
            subprocess.run(["python3", SEND, "--channel-id", chan, "--message", msg],
                           capture_output=True, text=True, timeout=60)
        except Exception as e:
            print(f"alert send failed for {chan}: {e}", file=sys.stderr)


def main():
    problems = []
    state = load_state()

    code, ctype, body = http_status(FEED_URL, "GET")
    if code != 200:
        alert([f"feed.xml returned HTTP {code} ({ctype})"])
        print(f"FAIL: feed HTTP {code}")
        return 1
    if not body or b"<rss" not in body:
        alert([f"feed.xml is empty or not RSS (HTTP 200, {len(body)} bytes)"])
        print("FAIL: feed empty/not-rss")
        return 1

    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        alert([f"feed.xml is malformed XML: {e}"])
        print(f"FAIL: malformed XML {e}")
        return 1

    items = root.findall(".//channel/item")
    n = len(items)
    baseline = state.get("baseline_items", 0)
    if n == 0:
        problems.append("feed has ZERO episodes")
    elif n < baseline:
        problems.append(f"episode count DROPPED: live has {n}, previously had {baseline} (catalogue loss)")

    # Newest pubDate for staleness.
    newest = None
    newest_title = ""
    for it in items:
        pd = it.findtext("pubDate")
        t = it.findtext("title") or ""
        if not pd:
            continue
        try:
            dt = parsedate_to_datetime(pd)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        if newest is None or dt > newest:
            newest = dt
            newest_title = t.strip()

    if newest is not None:
        age_days = (datetime.now(timezone.utc) - newest).total_seconds() / 86400.0
        if age_days > STALE_DAYS:
            problems.append(
                f"newest episode is {age_days:.1f} days old (> {STALE_DAYS}): "
                f"'{newest_title}'. A weekly run likely failed to publish."
            )

    # Every enclosure + cover must resolve 200.
    for it in items:
        title = (it.findtext("title") or "?").strip()
        enc = it.find("enclosure")
        if enc is not None:
            u = enc.get("url")
            c, ct, _ = http_status(u, "GET", ranged=True)   # ranged: do not download full mp3
            if c != 200:
                problems.append(f"audio broken (HTTP {c}) for '{title}': {u}")
        img = it.find("itunes:image", NS)
        if img is not None:
            u = img.get("href")
            c, ct, _ = http_status(u, "GET", ranged=True)
            if c != 200:
                problems.append(f"cover broken (HTTP {c}) for '{title}': {u}")

    if problems:
        alert(problems)
        print("FAIL:\n" + "\n".join(problems))
        return 1

    # Healthy: raise the high-water baseline so a future drop is caught.
    if n > baseline:
        state["baseline_items"] = n
    state["last_ok"] = datetime.now(timezone.utc).astimezone().isoformat()
    state["last_ok_items"] = n
    state["last_ok_newest"] = newest_title
    save_state(state)
    print(f"OK: feed 200, {n} episodes (baseline {state['baseline_items']}), "
          f"newest '{newest_title}' {age_days:.1f}d old, all audio+covers 200")
    return 0


if __name__ == "__main__":
    sys.exit(main())
