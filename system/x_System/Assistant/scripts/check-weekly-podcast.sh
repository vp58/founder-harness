#!/usr/bin/env bash
# check-weekly-podcast.sh: is this week's episode actually live in the private feed?
#
# Registered at job-verify.d/weekly-podcast. Without a gate the job
# can remain "unverified" even after publication, stall its success heartbeat,
# and trigger unnecessary weekly-catchup runs after the
# episode is live. The end asset is the public feed: it must list an
# enclosure for the canonical week (Saturday to Friday, anchored on the most
# recent Friday on or before today) and that MP3 must answer HTTP 200.
# Read-only. Exit 0 = live, 1 = missing or unreachable (reason on stdout).
set -euo pipefail
exec /usr/bin/python3 - "$@" <<'PY'
import datetime, re, sys, time, urllib.request

FEED = "https://pages.example/your-page/feed.xml"
today = datetime.date.today()
if len(sys.argv) > 1:
    today = datetime.date.fromisoformat(sys.argv[1])
friday = today - datetime.timedelta(days=(today.weekday() - 4) % 7)
saturday = friday - datetime.timedelta(days=6)
prefix = f"episode-{saturday.isoformat()}-to-{friday.strftime('%m-%d')}"
# Same week, long spelling: also accept the year in the
# end date to avoid reporting a live episode as missing and rerunning the job.
long_prefix = f"episode-{saturday.isoformat()}-to-{friday.isoformat()}"

def fetch(url, method="GET", attempts=6):
    # Retry transient outbound HTTPS handshake failures before giving up.
    last = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": "harness-verify/1"})
            if method == "GET" and url.endswith(".mp3"):
                req.add_header("Range", "bytes=0-1023")
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, (r.read().decode("utf-8", "replace") if url.endswith(".xml") else "")
        except Exception as exc:
            last = exc
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url} unreachable after {attempts} tries: {last}")

try:
    status, xml = fetch(FEED)
except RuntimeError as exc:
    print(f"FAILED: {exc}"); sys.exit(1)
m = re.search(r'enclosure url="([^"]*/' + r'(?:' + re.escape(prefix) + '|' + re.escape(long_prefix) + r')[^"]*\.mp3)"', xml)
if not m:
    print(f"FAILED: feed has no enclosure {prefix}*.mp3 for the week {saturday} to {friday}")
    sys.exit(1)
try:
    mp3_status, _ = fetch(m.group(1))
except RuntimeError as exc:
    print(f"FAILED: {exc}"); sys.exit(1)
if mp3_status not in (200, 206):
    print(f"FAILED: {m.group(1)} returned HTTP {mp3_status}"); sys.exit(1)
print(f"HEALTHY: feed lists {m.group(1)} (HTTP {mp3_status}) for {saturday} to {friday}")
PY
