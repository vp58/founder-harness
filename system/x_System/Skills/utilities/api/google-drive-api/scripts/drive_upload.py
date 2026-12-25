#!/usr/bin/env python3
"""Put one new file in Google Drive and print its link. It stays private until someone shares it.

  drive_upload.py --account work --file report.pdf [--name "June report.pdf"] [--parent FOLDER_ID]

A folder that others can open is refused, because the file would be shared the moment it lands. Leave --parent out, then share the
file with x_System/Scripts/share_gate.py, which needs the owner's yes. New content for a file that is there: share_gate.py replace.
The owner has to have allowed files when they signed in.
"""
import argparse
import http.client
import json
import mimetypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "Scripts"))
from google_token_supplier import PROFILES, FastHTTPSConnection, TokenUnavailable, supply  # noqa: E402

HOST, FIELDS = "www.googleapis.com", "supportsAllDrives=true&fields=id,name,webViewLink"


def _private(folder, bearer, connect):
    """Only the owner can open this folder. Anything Google does not say plainly counts as shared."""
    line = connect(HOST, timeout=60)
    try:
        line.request("GET", f"/drive/v3/files/{folder}?supportsAllDrives=true&fields=shared,ownedByMe,driveId", headers={"Authorization": "Bearer " + bearer})
        answer = line.getresponse()
        body = answer.read()
    finally:
        line.close()
    if answer.status != 200:
        raise RuntimeError(f"Google did not show that folder (HTTP {answer.status}). Nothing was uploaded.")
    about = json.loads(body)
    return about.get("shared") is False and about.get("ownedByMe") is True and not about.get("driveId")


def upload(account, path, name="", parent="", token=None, connect=FastHTTPSConnection):
    """Google's answer: id, name, webViewLink. Tried once: after a lost answer, look in Drive before trying again."""
    bearer = token or supply(PROFILES[account], "https://www.googleapis.com/auth/drive").value
    kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    about = {"name": name or path.name}
    if parent:
        if not _private(parent, bearer, connect):
            raise RuntimeError("Others can open that folder, so the file would be shared at once. Nothing was uploaded. Leave --parent out, then share the file with x_System/Scripts/share_gate.py after the owner's yes, or the owner moves it there.")
        about["parents"] = [parent]
    where = "/upload/drive/v3/files?uploadType=resumable&" + FIELDS
    size, line = path.stat().st_size, connect(HOST, timeout=60)
    try:
        line.request("POST", where, json.dumps(about).encode(), {
            "Authorization": "Bearer " + bearer, "Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": kind, "X-Upload-Content-Length": str(size)})
        answer = line.getresponse()
        answer.read()
        target = answer.getheader("Location") or ""
        if answer.status != 200 or not target.startswith(f"https://{HOST}/"):
            raise RuntimeError(f"Google did not take the file (HTTP {answer.status}). Nothing was uploaded.")
    finally:
        line.close()
    line = connect(HOST, timeout=600)
    try:
        with path.open("rb") as fh:
            line.request("PUT", target[len(f"https://{HOST}"):], fh, {"Content-Type": kind, "Content-Length": str(size)})
            answer = line.getresponse()
            body = answer.read()
        if answer.status not in (200, 201):
            raise RuntimeError(f"The upload did not finish (HTTP {answer.status}). Look in Drive before trying again.")
        return json.loads(body)
    finally:
        line.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--account", choices=sorted(PROFILES), required=True)
    p.add_argument("--file", type=Path, required=True)
    for flag in ("--name", "--parent"):
        p.add_argument(flag, default="")
    a = p.parse_args()
    if a.parent and not a.parent.replace("-", "").replace("_", "").isalnum():
        p.error("that is not a Drive id")
    if not a.file.is_file():
        p.error(f"no such file: {a.file}")
    try:
        print(json.dumps(upload(a.account, a.file, a.name, a.parent)))
        return 0
    except TokenUnavailable as error:
        print(f"Nothing was uploaded: {error}", file=sys.stderr)
    except (OSError, http.client.HTTPException, ValueError):
        print("The line to Google broke. Look in Drive before trying again.", file=sys.stderr)
    except RuntimeError as error:
        print(error, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
