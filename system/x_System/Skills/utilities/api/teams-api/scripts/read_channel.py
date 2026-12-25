#!/usr/bin/env python3
"""Read messages (and replies) from a Teams channel.

  python3 read_channel.py --team-id <id> --channel-id <id> [--top 50] [--no-replies] [--json]

Replies are read by default, because the answer is often in one. --no-replies is for a quick health check only.
"""
import argparse, json, re, html, sys
from graph_auth import GraphError, graph_all, get_access_token

p = argparse.ArgumentParser()
p.add_argument("--team-id", required=True)
p.add_argument("--channel-id", required=True)
p.add_argument("--top", type=int, default=50)
p.add_argument("--replies", action="store_true", help="no-op, replies are on by default")
p.add_argument("--no-replies", action="store_true", help="skip replies (health checks only, never research)")
p.add_argument("--json", action="store_true")
a = p.parse_args()
a.replies = not a.no_replies

tok = get_access_token()
base = f"/teams/{a.team_id}/channels/{a.channel_id}/messages"
try:
    msgs = graph_all(base, tok, {"$top": min(a.top, 50)}, cap=a.top)
except GraphError as e:
    if e.status != 403:
        raise
    # A private channel the owner is not in. That is a limit of access, not an outage: say so and let the sweep go on.
    print("SKIPPED: Graph 403 on this channel; the signed-in user is not a "
          "member (typical of private channels). No messages readable.",
          file=sys.stderr)
    print("[]" if a.json else "(skipped: channel not readable by this user)")
    sys.exit(0)

def plain(m):
    body = (m.get("body") or {}).get("content", "") or ""
    if (m.get("body") or {}).get("contentType") == "html":
        body = re.sub(r"<[^>]+>", " ", body)
    return html.unescape(re.sub(r"\s+", " ", body)).strip()

def extra(m):
    """What a post with no text actually holds: files, cards, pictures or a system event."""
    parts = []
    for x in m.get("attachments") or []:
        card = re.findall(r'"(?:text|title)"\s*:\s*"((?:[^"\\]|\\.)+)"', x.get("content") or "")
        parts.append("[attachment: %s]" % (" ".join(card)[:1500] or x.get("name") or x.get("contentType") or "file"))
    if "<img" in ((m.get("body") or {}).get("content") or ""):
        parts.append("[picture]")
    if m.get("eventDetail"):
        parts.append("[system event: %s]" % str(m["eventDetail"].get("@odata.type", "event")).split(".")[-1])
    return " ".join(parts)

def norm(m):
    f = ((m.get("from") or {}).get("user") or {})
    return {"id": m.get("id"), "createdDateTime": m.get("createdDateTime"),
            "fromName": f.get("displayName"), "fromId": f.get("id"),
            "webUrl": m.get("webUrl"), "deleted": m.get("deletedDateTime"),
            "subject": m.get("subject"), "extra": extra(m), "text": plain(m)}

rows = []
for m in msgs:
    r = norm(m)
    if a.replies:
        # One bounded request per message; a failure on one thread is
        # recorded on that row instead of aborting the whole channel read.
        try:
            r["replies"] = [norm(x) for x in
                            graph_all(f"{base}/{m['id']}/replies", tok, cap=100)]
        except SystemExit as e:
            r["replies"] = []
            r["repliesError"] = str(e).splitlines()[0][:200]
    rows.append(r)

if a.json:
    print(json.dumps(rows, indent=2))
else:
    for r in rows:
        print(f"[{r['createdDateTime']}] {r['fromName']}: {r['text'][:400]}")
        for x in r.get("replies", []):
            print(f"    -> [{x['createdDateTime']}] {x['fromName']}: {x['text'][:300]}")
