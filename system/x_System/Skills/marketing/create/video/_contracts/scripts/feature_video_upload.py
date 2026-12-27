#!/usr/bin/env python3
"""Upload a rendered master MP4 to Drive folder GOOGLE_FILE_ID,
set anyone-with-link viewer on the file (not folder), verify byte size and MD5
against local file, and post the mandatory #google-drive activity log.

Usage:
  python3 upload_master_drive.py <local_master_mp4> <folder_id> [--dry-run]
Outputs JSON on the last line: {"id": ..., "url": ..., "size": ..., "md5": ...}
"""
import hashlib
import json
import os
import subprocess
import sys

FOLDER_DEFAULT = "GOOGLE_FILE_ID"
GDRIVE_LOG_CHANNEL = "100000000007313683"


def local_md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_gws(args):
    p = subprocess.run(["gws-acct", "work"] + args, capture_output=True, text=True)
    out = p.stdout or ""
    err = p.stderr or ""
    if p.returncode != 0:
        raise RuntimeError(f"gws-acct failed rc={p.returncode}: {err}\n{out}")
    idx = out.find("{")
    if idx < 0:
        raise RuntimeError(f"No JSON in gws output: {out[:400]} | err={err[:400]}")
    return json.loads(out[idx:])


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: upload_master_drive.py <local_mp4> [folder_id]")
    local_path = os.path.abspath(sys.argv[1])
    folder_id = sys.argv[2] if len(sys.argv) > 2 else FOLDER_DEFAULT
    if not os.path.isfile(local_path):
        sys.exit(f"Missing file: {local_path}")
    fname = os.path.basename(local_path)
    lsize = os.path.getsize(local_path)
    lmd5 = local_md5(local_path)
    print(f"Uploading {fname} ({lsize} bytes, md5={lmd5}) -> folder {folder_id}", file=sys.stderr)

    # Check if an identical filename already exists in this folder (avoid duplicates)
    q = f"'{folder_id}' in parents and name = '{fname.replace(chr(39), chr(92)+chr(39))}' and trashed = false"
    existing = run_gws([
        "drive", "files", "list",
        "--params", json.dumps({
            "q": q,
            "corpora": "allDrives",
            "includeItemsFromAllDrives": True,
            "supportsAllDrives": True,
            "fields": "files(id,name,size,md5Checksum)"
        })
    ]).get("files", [])

    file_id = None
    if existing:
        # Update in place via media upload if exists and md5 differs, or reuse if identical
        ex = existing[0]
        if ex.get("md5Checksum") == lmd5 and str(ex.get("size")) == str(lsize):
            file_id = ex["id"]
            print(f"Already present with identical MD5: {file_id}", file=sys.stderr)
        else:
            file_id = ex["id"]
            print(f"Updating existing Drive file {file_id} in place", file=sys.stderr)
            run_gws([
                "drive", "files", "update",
                "--params", json.dumps({"fileId": file_id, "supportsAllDrives": True}),
                "--upload", local_path
            ])
    if not file_id:
        res = run_gws([
            "drive", "files", "create",
            "--params", json.dumps({"supportsAllDrives": True, "fields": "id,name,size,md5Checksum"}),
            "--json", json.dumps({"name": fname, "parents": [folder_id]}),
            "--upload", local_path
        ])
        file_id = res["id"]

    # Set anyone-with-link viewer on the FILE (never the folder)
    run_gws([
        "drive", "permissions", "create",
        "--params", json.dumps({
            "fileId": file_id,
            "supportsAllDrives": True,
            "sendNotificationEmail": False
        }),
        "--json", json.dumps({"role": "reader", "type": "anyone"})
    ])

    # Verify byte size + MD5 from Drive metadata
    meta = run_gws([
        "drive", "files", "get",
        "--params", json.dumps({
            "fileId": file_id,
            "supportsAllDrives": True,
            "fields": "id,name,size,md5Checksum,parents"
        })
    ])
    rsize = int(meta.get("size", -1))
    rmd5 = meta.get("md5Checksum", "")
    if rsize != lsize or rmd5 != lmd5:
        raise RuntimeError(f"VERIFY FAILED: local=({lsize},{lmd5}) remote=({rsize},{rmd5})")

    url = f"https://drive.google.com/file/d/{file_id}/view"
    # Mandatory #google-drive activity log
    log_msg = (
        f"Uploaded video master to Google Drive (work account, you@company.example): "
        f"{fname} ({lsize / 1048576:.1f} MB, MD5 verified, anyone-with-link viewer) -> {url}"
    )
    subprocess.run([
        "__HOME__/.local/share/harness/venv/bin/python3",
        "x_System/Scripts/notify.py",
        "--channel-id", GDRIVE_LOG_CHANNEL,
        "--message", log_msg
    ], check=False)

    print(json.dumps({"id": file_id, "name": fname, "url": url, "size": lsize, "md5": lmd5}))


if __name__ == "__main__":
    main()
