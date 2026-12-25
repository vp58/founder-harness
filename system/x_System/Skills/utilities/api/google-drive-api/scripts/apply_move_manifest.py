#!/usr/bin/env python3
"""Apply a frozen Drive manifest (access removals, then moves), exactly as approved.

Usage:
  apply_move_manifest.py --manifest M.json --dry-run
  apply_move_manifest.py --manifest M.json --code NN        (redeems the code itself; do not redeem first)
  apply_move_manifest.py --manifest M.json --approval "the owner's words, and the date"
  apply_move_manifest.py --manifest M.json --resume LOG     (continues an interrupted approved run)
  apply_move_manifest.py --undo LOG [--dry-run]             (moves files back; never restores any access)

Rules: moves only rows in the manifest; refuses the whole run if any live name, parent or
trash state differs; never deletes or trashes a file.
Creates only the folders listed as NEW. Every row is re-read from Drive at the end.

Code: approval_code.py must return an approval whose text contains the first 12 characters
of this manifest's sha256 (rows) and, when "strict": true and "close_sha256"
is set, of close_sha256 too. A wrong or used code changes nothing.

"close_links" (frozen by "close_sha256"): access removed before any move. Each item may
carry "remove": a list of "anyone", "domain" or exact email addresses. Default: ["anyone"].
Everyone not listed keeps access. Each removal is read back. Undo NEVER puts access back:
reopening a link is a new exposure and needs its own approval. The log keeps the old role.

"private_folders": true: NEW folders are stripped to owner-only before any move, and a file
whose sharing changes with the move is moved back and reported.

The log gets an "intent" line before each move and a "move" line after it, so a crash
between the two still leaves an undo record.
"""
import os as _os
_HARNESS = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../../../.."))      # this folder, wherever it is
import argparse, hashlib, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
os.environ.setdefault("GOOGLE_WORKSPACE_CLI_CONFIG_DIR", os.path.expanduser("~/.config/gws-work"))
CODES = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../../../Assistant/scripts/approval_code.py"))

def gws(*args, timeout=90):
    r = subprocess.run([(_HARNESS + "/x_System/Scripts/gws"), "drive", *args], capture_output=True, text=True, timeout=timeout)
    t = r.stdout; i = t.find("{")
    if r.returncode or i < 0: raise RuntimeError((r.stderr or t)[-400:])
    return json.loads(t[i:])

def get(fid):
    return gws("files", "get", "--params", json.dumps({"fileId": fid, "supportsAllDrives": True,
        "fields": "id,name,mimeType,parents,trashed,modifiedTime,driveId"}))

def perms(fid):
    d = gws("files", "get", "--params", json.dumps({"fileId": fid, "supportsAllDrives": True,
        "fields": "id,permissions(id,type,role,emailAddress,domain)"}))
    if "permissions" in d: return d["permissions"]
    out = []; tok = None  # Shared Drive files only show sharing through permissions.list
    while True:
        q = {"fileId": fid, "supportsAllDrives": True, "pageSize": 100, "fields": "nextPageToken,permissions(id,type,role,emailAddress,domain)"}
        if tok: q["pageToken"] = tok
        r = gws("permissions", "list", "--params", json.dumps(q))
        out += r.get("permissions", []); tok = r.get("nextPageToken")
        if not tok: break
    if not out: raise RuntimeError("sharing not readable")
    return out

def share_key(ps):
    return sorted((p["type"], p["role"], p.get("emailAddress") or p.get("domain") or "") for p in ps)

def make_private(fid):
    for p in perms(fid):
        if p["role"] != "owner":
            subprocess.run([(_HARNESS + "/x_System/Scripts/gws"), "drive", "permissions", "delete", "--params", json.dumps({"fileId": fid,
                "permissionId": p["id"], "supportsAllDrives": True})], capture_output=True, text=True, timeout=90)
    left = [p for p in perms(fid) if p["role"] != "owner"]
    if left: sys.exit(f"REFUSE: new folder {fid} is not owner-only: {share_key(left)}; no file moved")

def check(row, live):
    if live.get("trashed"): return "trashed since manifest"
    if live["name"] != row["name"]: return f"renamed to {live['name']!r}"
    if (live.get("parents") or [None])[0] != row["from_parent"]: return "moved since manifest"
    return None

def digest(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()

def retry(fn, *a):
    for k in range(4):
        try: return fn(*a)
        except Exception as e:
            err = e; time.sleep(2 * (k + 1))
    raise err

def pmap(fn, items, n=8):
    with ThreadPoolExecutor(n) as ex: return list(ex.map(fn, items))

def matches(p, remove):
    return p["role"] != "owner" and (p["type"] in remove or (p.get("emailAddress") or "").lower() in remove)

def drop(fid, p):
    subprocess.run([(_HARNESS + "/x_System/Scripts/gws"), "drive", "permissions", "delete", "--params", json.dumps({"fileId": fid,
        "permissionId": p["id"], "supportsAllDrives": True})], capture_output=True, text=True, timeout=90)

def move(fid, add, rem):
    gws("files", "update", "--params", json.dumps({"fileId": fid, "addParents": add, "removeParents": rem,
        "supportsAllDrives": True, "fields": "id,parents"}))

def parent(fid): return (retry(get, fid).get("parents") or [None])[0]

def undo(path, dry):
    moves = {}
    for line in open(path):
        e = json.loads(line)
        if e.get("op") in ("intent", "move"): moves[e["id"]] = e
        if e.get("op") == "moved_back": moves.pop(e["id"], None)
        if e.get("op") == "close_link": print("access stays removed:", e["name"])
    todo = [e for e, at in zip(moves.values(), pmap(lambda e: parent(e["id"]), moves.values())) if at == e["to_parent"]]
    print(f"to move back {len(todo)} of {len(moves)}" + (" (dry run, nothing changed)" if dry else ""))
    if dry: return
    pmap(lambda e: retry(move, e["id"], e["from_parent"], e["to_parent"]), todo, 4)
    bad = [e["name"] for e, at in zip(todo, pmap(lambda e: parent(e["id"]), todo)) if at != e["from_parent"]]
    print("restored", len(todo) - len(bad))
    if bad: sys.exit(f"NOT RESTORED: {bad}")

def redeem(code, M):
    r = subprocess.run([sys.executable, CODES, "redeem", code], capture_output=True, text=True, timeout=60)
    if r.returncode: sys.exit("REFUSE: " + (r.stderr or r.stdout).strip()[-300:])
    text = json.loads(r.stdout)["manifest"]
    need = [M["sha256"][:12]] + ([M["close_sha256"][:12]] if M.get("strict") else [])
    if not all(n in text for n in need): sys.exit("REFUSE: that code approves a different list; nothing changed")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest"); ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--code"); ap.add_argument("--undo"); ap.add_argument("--resume"); ap.add_argument("--approval")
    a = ap.parse_args()
    if a.undo: return undo(a.undo, a.dry_run)
    M = json.load(open(a.manifest)); rows = M["rows"]; close = M.get("close_links", [])
    if digest(rows) != M["sha256"]: sys.exit("REFUSE: manifest rows changed since it was frozen")
    if close and digest(close) != M.get("close_sha256"): sys.exit("REFUSE: close_links changed since it was frozen")
    if a.approval is not None and len(a.approval.strip()) < 8: sys.exit("REFUSE: --approval needs the owner's own words and the date")
    if not (a.dry_run or a.code or a.resume or a.approval): sys.exit("REFUSE: pass --approval, --code NN, --resume LOG or --dry-run")
    known = M.get("folders", {}); done = {}; intents = {}
    if a.resume:
        log = [json.loads(l) for l in open(a.resume)]
        if not any(e.get("op") == "approved" and e["rows"] == M["sha256"] and e["close"] == M.get("close_sha256") for e in log):
            sys.exit("REFUSE: that log is not an approved run of this manifest")
        for e in log:
            if e.get("op") in ("intent", "move"): intents[e["id"]] = e["to_parent"]
            if e.get("op") == "moved_back": intents.pop(e["id"], None)
            if e.get("op") == "create_folder": known[e["path"]] = e["id"]
        done = {i: t for i, t in intents.items() if parent(i) == t}
        print(f"resume: {len(done)} rows already moved, skipped")
    todo = [r for r in rows if r["id"] not in done]
    def ready(r):
        try: return check(r, retry(get, r["id"]))
        except Exception as e: return f"read failed: {e}"
    problems = [(r["name"], p) for r, p in zip(todo, pmap(ready, todo)) if p]
    new = sorted({r["to_path"] for r in rows if r["to_parent"] == "NEW"} - set(known))
    print(f"rows {len(rows)} | ready {len(todo) - len(problems)} | refused {len(problems)} | folders to create {len(new)}")
    def look(c):
        rm = [x.lower() for x in c.get("remove", ["anyone"])]
        try:
            live = retry(get, c["id"]); hit = [p for p in retry(perms, c["id"]) if matches(p, rm)]
            return ("trashed or renamed since manifest" if live.get("trashed") or live["name"] != c["name"] else None), len(hit)
        except Exception as e: return f"read failed: {e}", 0
    seen = pmap(look, close)
    problems += [(c["name"], p) for c, (p, _) in zip(close, seen) if p]
    if close: print(f"access items {len(close)} | still have access to remove {sum(1 for _, n in seen if n)}")
    for n, p in problems: print("  REFUSED:", n, "-", p)
    if a.dry_run: return
    if problems: sys.exit("REFUSE: live Drive differs from manifest; nothing changed. Ask Owner.")
    private = bool(M.get("private_folders"))
    if private:
        for p, fid in known.items():
            if any(r["to_path"] == p or r["to_path"].startswith(p + " / ") for r in rows) and \
               any(x["role"] != "owner" for x in perms(fid)): sys.exit(f"REFUSE: destination {p!r} is shared")
    if a.code and not a.resume: redeem(a.code, M)
    log = a.resume or os.path.splitext(a.manifest)[0] + f"-undo-{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    L = open(log, "a"); lock = threading.Lock()
    def put(**e):
        with lock: L.write(json.dumps({**e, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n"); L.flush(); os.fsync(L.fileno())
    if not a.resume: put(op="approved", code=a.code, words=a.approval, rows=M["sha256"], close=M.get("close_sha256"))
    # folders first: files inside follow them
    def shut(c):
        rm = [x.lower() for x in c.get("remove", ["anyone"])]
        for p in [p for p in retry(perms, c["id"]) if matches(p, rm)]:
            put(op="close_link", id=c["id"], name=c["name"], role=p["role"], who=p.get("emailAddress") or p.get("domain") or p["type"])
            drop(c["id"], p)
        for _ in range(8):
            if not any(matches(p, rm) for p in retry(perms, c["id"])): return None
            time.sleep(5)
        return c["name"]
    order = [c for c in close if c.get("folder")], [c for c in close if not c.get("folder")]
    stuck = [x for group in order for x in pmap(shut, group, 4) if x]
    if close: print(f"access removed and read back: {len(close) - len(stuck)} of {len(close)}")
    if stuck: sys.exit(f"STOP: access still open on {stuck}; nothing moved. Log {log}")
    root = M.get("drive_id")
    for pth in new:
        parts = pth.split(" / "); par = known.get(parts[0]) or root
        for k in range(1, len(parts)):
            sub = " / ".join(parts[:k + 1])
            if sub in known: par = known[sub]; continue
            f = gws("files", "create", "--params", json.dumps({"supportsAllDrives": True, "fields": "id"}),
                    "--json", json.dumps({"name": parts[k], "mimeType": "application/vnd.google-apps.folder", "parents": [par]}))
            known[sub] = par = f["id"]; put(op="create_folder", path=sub, id=f["id"])
            if private: make_private(f["id"])
    reverted = []
    def go(r):
        to = r["to_parent"] if r["to_parent"] != "NEW" else known[r["to_path"]]
        before = share_key(retry(perms, r["id"])) if private else None
        put(op="intent", id=r["id"], name=r["name"], from_parent=r["from_parent"], to_parent=to)
        try: retry(move, r["id"], to, r["from_parent"])
        except Exception as e: print("move error:", r["name"], str(e)[-150:]); return
        if private and share_key(retry(perms, r["id"])) != before:
            retry(move, r["id"], r["from_parent"], to); put(op="moved_back", id=r["id"], name=r["name"])
            reverted.append(r["name"]); return
        put(op="move", id=r["id"], name=r["name"], from_parent=r["from_parent"], to_parent=to)
    pmap(go, todo, 4)
    want = lambda r: r["to_parent"] if r["to_parent"] != "NEW" else known[r["to_path"]]
    bad = [r["name"] for r, ok in zip(rows, pmap(lambda r: parent(r["id"]) == want(r), rows)) if not ok and r["name"] not in reverted]
    print("verified", len(rows) - len(bad) - len(reverted), "of", len(rows), "| undo log", log)
    if reverted: print("MOVED BACK, sharing would have changed:", reverted)
    if bad: print("NOT VERIFIED:", bad)
    if bad or reverted: sys.exit(1)

if __name__ == "__main__": main()
