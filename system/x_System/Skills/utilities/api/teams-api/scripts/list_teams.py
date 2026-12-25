#!/usr/bin/env python3
"""List the teams the owner is in, and their channels.

  python3 list_teams.py                 # teams I am a member of
  python3 list_teams.py --channels      # teams plus their channels
"""
import argparse, json
from graph_auth import graph_all, get_access_token

p = argparse.ArgumentParser()
p.add_argument("--channels", action="store_true")
p.add_argument("--json", action="store_true")
a = p.parse_args()

tok = get_access_token()
teams = graph_all("/me/joinedTeams", tok)
out = []
for t in teams:
    row = {"id": t["id"], "displayName": t.get("displayName"),
           "description": t.get("description")}
    if a.channels:
        row["channels"] = [
            {"id": c["id"], "displayName": c.get("displayName"),
             "membershipType": c.get("membershipType")}
            for c in graph_all(f"/teams/{t['id']}/channels", tok)
        ]
    out.append(row)

if a.json:
    print(json.dumps(out, indent=2))
else:
    for t in out:
        print(f"{t['displayName']}  [{t['id']}]")
        for c in t.get("channels", []):
            print(f"    #{c['displayName']}  [{c['id']}]  ({c['membershipType']})")
