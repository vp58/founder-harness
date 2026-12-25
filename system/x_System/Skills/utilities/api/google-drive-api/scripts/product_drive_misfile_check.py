#!/usr/bin/env python3
"""Weekly check: YourProduct marketing files in the wrong place. Read only; posts only when it finds something.

Flags (last 8 days):
  1. Files sitting at the YourProduct drive root (only folders and the security shortcut belong there).
  2. Docs, Sheets and Slides with "YourProduct" in the name that agents left in Owner's work My Drive root,
     except names marked private.
  3. Docs and Sheets created inside 06 Creative / Videos (video folders hold renders, not documents).
Posts one short list with links to the YourProduct Marketing Strategy Discord thread; silent when clean.
Filing rule it enforces: x_System/Skills/utilities/api/google-drive-api/routing.md, decision table.
"""
import json, os, subprocess, sys, datetime, re
os.environ.setdefault("GOOGLE_WORKSPACE_CLI_CONFIG_DIR", os.path.expanduser("~/.config/gws-work"))
DRIVE = "YOURPRODUCT_DRIVE_ID"; VIDEOS = "06 Creative / Videos"; THREAD = "100000000004060420"
SEND = "__HARNESS_HOME__/x_System/Scripts/notify.py"
since = (datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%S")
def ls(p):
    out, tok = [], None
    while True:
        if tok: p["pageToken"] = tok
        r = subprocess.run(["__HARNESS_HOME__/x_System/Scripts/gws", "drive", "files", "list", "--params", json.dumps(p)], capture_output=True, text=True, timeout=180)
        d = json.loads(r.stdout[r.stdout.find("{"):]); out += d.get("files", []); tok = d.get("nextPageToken")
        if not tok: return out
F = "nextPageToken,files(id,name,mimeType,parents,createdTime,webViewLink)"
items = ls({"corpora": "drive", "driveId": DRIVE, "includeItemsFromAllDrives": True, "supportsAllDrives": True, "pageSize": 1000, "q": "trashed = false", "fields": F})
by = {x["id"]: x for x in items}
def path(x):
    p = []; c = x
    while (c.get("parents") or [DRIVE])[0] in by: c = by[c["parents"][0]]; p.append(c["name"])
    return " / ".join(reversed(p))
hits = []
for x in items:
    if x["createdTime"] < since: continue
    pp = path(x); folder = x["mimeType"].endswith("folder"); short = x["mimeType"].endswith("shortcut")
    if pp == "" and not folder and not short: hits.append(("YourProduct drive root", x))
    if pp.startswith(VIDEOS) and re.search(r"document|spreadsheet|presentation", x["mimeType"]): hits.append(("a video folder", x))
root = ls({"corpora": "user", "pageSize": 1000, "fields": F, "q": "'root' in parents and trashed = false and name contains 'YourProduct' and createdTime > '%s'" % since})
for x in root:
    if re.search(r"document|spreadsheet|presentation", x["mimeType"]) and not re.search(r"private|owner only|inbox", x["name"], re.I):
        hits.append(("your My Drive", x))
if not hits: print("clean"); sys.exit(0)
lines = ["**YourProduct drive: %d file%s filed in the wrong place this week.** The filing rule puts YourProduct content, trackers and strategy in the YourProduct drive folders." % (len(hits), "" if len(hits) == 1 else "s"), ""]
for where, x in hits[:25]: lines.append("- [%s](<%s>), now in %s" % (x["name"], x["webViewLink"], where))
lines += ["", "Reply with the word move and I'll list where each goes, for one code."]
msg = "\n".join(lines); print(msg)
if "--post" in sys.argv: subprocess.run([sys.executable, SEND, "--channel-id", THREAD, "--message", msg], timeout=180)
