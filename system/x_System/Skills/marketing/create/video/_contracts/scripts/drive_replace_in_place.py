"""Replace the content of existing Drive videos in place (same file id), then verify size and md5.

usage: drive_replace_in_place.py FILE_ID::local_video [...]
       drive_replace_in_place.py --find FOLDER_ID        (list files)

Drive keeps the old version in the file's history for a limited time only. Get the owner's yes
for the exact file first. Only videos are accepted, and only when final_delivery_gate.py has
passed on this exact file. There is no bypass: if the gate is wrong, fix the gate.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

ID = re.compile(r"[A-Za-z0-9_-]{10,100}")
VIDEO = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}
GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "final_delivery_gate.py")
Q = "supportsAllDrives=true"


def refuse(why):
    print(json.dumps({"refused": why}))
    raise SystemExit(3)


def checked(spec):
    """(file id, path, video type) for one argument, or stop before anything is contacted."""
    fid, _, path = spec.partition("::")
    kind = VIDEO.get(os.path.splitext(path)[1].lower())
    if not ID.fullmatch(fid):
        refuse(f"not a Drive file id: {fid[:40]!r}")
    if not kind or not os.path.isfile(path):
        refuse(f"not a video file: {path!r}")
    gate = subprocess.run([sys.executable, GATE, "--check-stamp", path], capture_output=True, text=True)
    if gate.returncode != 0:
        refuse(f"final delivery gate, {path}: {gate.stdout.strip() or gate.stderr.strip()[-300:]}")
    return fid, path, kind


def main(args):
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if args else 2
    find = args[0] == "--find"
    if find and (len(args) != 2 or not ID.fullmatch(args[1])):
        refuse("--find needs one Drive folder id")
    jobs = [] if find else [checked(a) for a in args]   # every file passes before the first change

    sys.path.insert(0, "__HARNESS_HOME__/x_System/Scripts")
    from google_token_supplier import PROFILES, supply
    token = supply(PROFILES["work"], "https://www.googleapis.com/auth/drive").value

    def req(method, url, body=None, headers=None, raw=False, timeout=60):
        r = urllib.request.Request(url, data=body, method=method, headers={"Authorization": "Bearer " + token, **(headers or {})})
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            return resp if raw else json.loads(resp.read() or b"{}")

    if find:
        query = {"q": f"'{args[1]}' in parents and trashed=false", "fields": "files(id,name,size,md5Checksum)",
                 "supportsAllDrives": "true", "includeItemsFromAllDrives": "true", "corpora": "allDrives", "pageSize": 200}
        print(json.dumps(req("GET", "https://www.googleapis.com/drive/v3/files?" + urllib.parse.urlencode(query))["files"]))
        return 0
    good = True
    for fid, path, kind in jobs:
        with open(path, "rb") as f:
            data = f.read()
        md5 = hashlib.md5(data).hexdigest()
        r = req("PATCH", f"https://www.googleapis.com/upload/drive/v3/files/{fid}?uploadType=resumable&{Q}", b"{}",
                {"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": kind,
                 "X-Upload-Content-Length": str(len(data))}, raw=True)
        req("PUT", r.headers["Location"], data, {"Content-Type": kind}, timeout=900)
        g = req("GET", f"https://www.googleapis.com/drive/v3/files/{fid}?fields=id,name,size,md5Checksum,modifiedTime&{Q}")
        ok = int(g["size"]) == len(data) and g["md5Checksum"] == md5
        good = good and ok
        print(json.dumps({"id": fid, "name": g["name"], "size": len(data), "md5": md5, "drive_md5": g["md5Checksum"],
                          "modified": g["modifiedTime"], "match": ok}))
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
