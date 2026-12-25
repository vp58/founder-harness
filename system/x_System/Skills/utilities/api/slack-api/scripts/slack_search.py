#!/usr/bin/env python3
"""THE canonical Slack keyword search. Every skill, cron and worker that needs to
"search Slack" for a word, name or phrase calls this script, nothing else.

Slack search error handling
----------------------------
Two agents on the same day said Slack could not be searched:
- a scheduled monitoring beat pointed at slack_read.py (no search command),
  Treat empty results separately from authentication failures.

- When search.messages returns an API error, report the exact error to the owner.
  it "could not search Slack".
Both were wrong. The sweep path works without the search scope. A tool error
is a missing capability on one path, never proof that nothing exists.

How it works
------------
1. Probe `search.messages`. If the token has the search scope, use it
   (workspace wide, any age).
2. If Slack answers `missing_scope` (expected when the configured token does not
   have `search:read`), fall back to slack_sweep.py, which
   scans every conversation Owner is in over the last --hours and matches
   client side. That fallback is normal, not an error.
3. Any other failure exits 2 with the exact error. With --alert-errors it also
   posts that error to Discord #errors, so a broken search is loud.

Exit codes: 0 complete coverage, 1 partial coverage (count of unscanned
conversations printed), 2 error. Only exit 0 supports a "no hits" statement.
Never turn 1 or 2 into "unreadable", "no search scope" or "could not search";
report the exact coverage line instead.

READ ONLY. This script cannot post to Slack.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import slack_sweep  # noqa: E402  (reuses its Keychain token loader and keep-alive client)

SEND = HERE.parents[1] / "discord-api" / "scripts" / "send_message.py"
ERRORS_CHANNEL = "100000000007366903"


def _api(method: str, params: dict, token: str) -> dict:
    path = f"/api/{method}?" + urllib.parse.urlencode(params)
    status, _retry, body = slack_sweep._HTTP.get(path, token, 20.0)
    try:
        return json.loads(body)
    except Exception:
        return {"ok": False, "error": f"http_{status}_unparseable"}


def _search_messages(terms, hours, token):
    after = time.strftime("%Y-%m-%d", time.localtime(time.time() - hours * 3600 - 86400))
    hits, seen = [], set()
    for term in terms:
        q = f'"{term}" after:{after}' if " " in term else f"{term} after:{after}"
        for page in (1, 2, 3):
            r = _api("search.messages", {"query": q, "count": 100, "page": page, "sort": "timestamp"}, token)
            if not r.get("ok"):
                return None, r.get("error", "unknown_error")
            matches = (r.get("messages") or {}).get("matches") or []
            cutoff = time.time() - hours * 3600
            for m in matches:
                key = (m.get("channel", {}).get("id"), m.get("ts"))
                if key in seen or float(m.get("ts", 0)) < cutoff:
                    continue
                seen.add(key)
                hits.append({"term": term, "channel_id": key[0],
                             "channel_name": m.get("channel", {}).get("name"),
                             "ts": m.get("ts"), "user": m.get("user"),
                             "permalink": m.get("permalink"), "text": m.get("text", "")[:500]})
            pages = ((r.get("messages") or {}).get("paging") or {}).get("pages", 1)
            if page >= pages:
                break
    return hits, None


def _alert(label, text):
    msg = (f"Slack search failed in {label}. {text} "
           "This is a broken search step, not a finding that nothing exists. "
           "Fix: rerun slack_search.py by hand; if it still fails, read the exact error above.")
    try:
        subprocess.run([sys.executable, str(SEND), "--channel-id", ERRORS_CHANNEL, "--message", msg],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60, check=False)
    except Exception as e:  # noqa: BLE001
        print(f"#errors alert could not be posted: {type(e).__name__}", file=sys.stderr)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--terms", required=True, help="comma-separated keywords")
    ap.add_argument("--hours", type=float, default=48.0)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--deadline-seconds", type=float, default=540.0, help="sweep fallback budget")
    ap.add_argument("--alert-errors", action="store_true", help="post errors and partial coverage to #errors")
    ap.add_argument("--label", default=os.environ.get("JOB_LABEL", "an agent run"), help="job name for the alert")
    ap.add_argument("--force-sweep", action="store_true", help="skip the search.messages probe")
    a = ap.parse_args()
    terms = [t.strip() for t in a.terms.split(",") if t.strip()]

    try:
        token = slack_sweep.load_user_token()
    except SystemExit as e:
        err = f"ERROR token read failed: {e}"
        print(err, file=sys.stderr)
        if a.alert_errors:
            _alert(a.label, err)
        return 2

    mode, hits, err = "sweep", None, None
    if not a.force_sweep:
        try:
            hits, err = _search_messages(terms, a.hours, token)
        except Exception as e:  # noqa: BLE001
            hits, err = None, f"{type(e).__name__}: {e}"
        if hits is not None:
            mode = "search.messages"
        elif err != "missing_scope":
            print(f"search.messages failed ({err}); falling back to the sweep", file=sys.stderr)

    if mode == "search.messages":
        out = {"ok": True, "mode": mode, "complete": True, "terms": terms, "hours": a.hours,
               "hits": len(hits), "results": hits,
               "coverage": "COMPLETE: workspace search.messages"}
        print(json.dumps(out, indent=1) if a.json else out["coverage"] + f", {len(hits)} hits")
        return 0

    cmd = [sys.executable, str(HERE / "slack_sweep.py"), "--hours", str(a.hours), "--terms", ",".join(terms),
           "--json", "--deadline-seconds", str(a.deadline_seconds)]
    p = subprocess.run(cmd, capture_output=True, text=True, check=False)
    try:
        res = json.loads(p.stdout)
    except Exception:
        tail = (p.stderr or p.stdout or "").strip()[-600:]
        e2 = f"ERROR sweep rc={p.returncode}: {tail}"
        print(e2, file=sys.stderr)
        if a.alert_errors:
            _alert(a.label, e2)
        return 2
    unscanned = int(res.get("conversations_unscanned") or 0)
    failures = res.get("failures") or []
    res["mode"] = "sweep"
    res["complete"] = not unscanned and not failures
    if res["complete"]:
        res["coverage"] = "COMPLETE: every conversation Owner is in, last %gh" % a.hours
        rc = 0
    else:
        res["coverage"] = (f"PARTIAL: {unscanned} conversations not scanned, {len(failures)} read failures. "
                           "Report this count. Do not say no hits.")
        rc = 1
        if a.alert_errors:
            _alert(a.label, res["coverage"])
    if a.json:
        print(json.dumps(res, indent=1))
    else:
        print(res["coverage"] + f", {res.get('hits', 0)} hits")
    return rc


if __name__ == "__main__":
    sys.exit(main())
