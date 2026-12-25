#!/usr/bin/env python3
"""List my Teams chats, or read one chat's messages.

  python3 read_chats.py                       # list chats
  python3 read_chats.py --chat-id <id> --top 50
"""
import argparse, json, re, html
from graph_auth import graph_all, get_access_token

p = argparse.ArgumentParser()
p.add_argument("--chat-id")
p.add_argument("--top", type=int, default=50)
p.add_argument("--json", action="store_true")
a = p.parse_args()
tok = get_access_token()

if not a.chat_id:
    chats = graph_all("/me/chats", tok, {"$expand": "members"}, cap=200)
    rows = [{"id": c["id"], "chatType": c.get("chatType"),
             "topic": c.get("topic"),
             "lastUpdated": c.get("lastUpdatedDateTime"),
             "members": [m.get("displayName") for m in c.get("members", [])]}
            for c in chats]
    print(json.dumps(rows, indent=2) if a.json else
          "\n".join(f"{r['chatType']:<8} {r['id']}  {r['topic'] or ', '.join(filter(None, r['members']))}"
                    for r in rows))
else:
    msgs = graph_all(f"/chats/{a.chat_id}/messages", tok,
                     {"$top": min(a.top, 50)}, cap=a.top)
    def plain(m):
        b = (m.get("body") or {}).get("content", "") or ""
        if (m.get("body") or {}).get("contentType") == "html":
            b = re.sub(r"<[^>]+>", " ", b)
        return html.unescape(re.sub(r"\s+", " ", b)).strip()
    rows = [{"createdDateTime": m.get("createdDateTime"),
             "fromName": (((m.get("from") or {}).get("user") or {}).get("displayName")),
             "text": plain(m)} for m in msgs]
    print(json.dumps(rows, indent=2) if a.json else
          "\n".join(f"[{r['createdDateTime']}] {r['fromName']}: {r['text'][:400]}" for r in rows))
