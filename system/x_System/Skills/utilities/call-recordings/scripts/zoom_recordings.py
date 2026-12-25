#!/usr/bin/env python3
"""
Zoom cloud recordings reader (Server-to-Server OAuth).

Lists and downloads Zoom cloud recordings via the Zoom API. This is an
ADDITIONAL call-recording source alongside other configured sources such as Attio, Gong, HubSpot and Meet.
Prefer the API because Gmail recap share links can hit a login
wall when a recording link returns an
HTML access page instead of media.

Credentials (configured macOS Keychain service, read via
x_System/Scripts/get-secret.sh, NEVER printed or written to disk):
  zoom-account-id, zoom-client-id, zoom-client-secret
  (A separate webhook secret is optional and unused here.)

The S2S app must be ACTIVATED in the Zoom marketplace. If Zoom returns
'The app has been disabled by the developer' the app is created but not
activated (App page > Activation tab > Activate). This script surfaces that
exact condition.

Usage:
  python3 zoom_recordings.py token-check
  python3 zoom_recordings.py list [--days 30] [--user me|<email>|account] [--json]
  python3 zoom_recordings.py meeting <meeting_id> [--json]
  python3 zoom_recordings.py download <meeting_id> --out-dir <dir> [--first-only]

Notes:
- `list --user account` uses GET /accounts/me/recordings and covers EVERY
  host on the account within the requested date range.
  This is the default sweep path. Per-user listing also
  works (`--user me` or an email). `--user all` (enumerate /users) is
  unavailable without scope user:read:list_users:admin. Use
  `--user account` instead, it needs no extra scope.
- Downloads go to x_System/Attachments/ (or --out-dir), never into git.
- Access token is minted fresh per invocation (valid ~1h) and held in
  memory only.
"""
import argparse
import base64
import datetime as dt
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
TOKEN_URL = "https://zoom.us/oauth/token"
API_BASE = "https://api.zoom.us/v2"


def _secret(name):
    proc = subprocess.run([GET_SECRET, name], capture_output=True, text=True)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"secret {name} not readable via get-secret.sh")
    return proc.stdout.strip()


def get_token():
    """Mint an S2S OAuth access token. Raises with a precise reason on failure."""
    basic = base64.b64encode(
        f"{_secret('zoom-client-id')}:{_secret('zoom-client-secret')}".encode()
    ).decode()
    data = urllib.parse.urlencode({
        "grant_type": "account_credentials",
        "account_id": _secret("zoom-account-id"),
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, headers={
        "Authorization": f"Basic {basic}",
        "Content-Type": "application/x-www-form-urlencoded",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode())
        except Exception:
            err = {}
        reason = err.get("reason", "")
        if "disabled" in reason.lower():
            raise RuntimeError(
                "Zoom S2S app is NOT ACTIVATED (Zoom: '%s'). Fix: marketplace.zoom.us "
                "> Manage > the app > Activation tab > Activate." % reason
            )
        raise RuntimeError(f"Zoom token mint failed HTTP {e.code}: {err or 'no body'}")
    return body["access_token"], body.get("scope", "")


def api_get(token, path, params=None):
    url = f"{API_BASE}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode())
        except Exception:
            return e.code, {"error": f"HTTP {e.code}, unparseable body"}


def _window(days):
    today = dt.date.today()
    return (today - dt.timedelta(days=days)).isoformat(), today.isoformat()


def list_recordings(token, user="account", days=30):
    """List cloud recordings.

    user='account' (default): GET /accounts/me/recordings, all hosts on the
    account (scope cloud_recording:read:list_account_recordings:admin).
    Otherwise per-user: GET /users/{user}/recordings ('me' or an email).
    """
    frm, to = _window(days)
    if user == "account":
        path = "/accounts/me/recordings"
    else:
        path = f"/users/{urllib.parse.quote(user)}/recordings"
    meetings = []
    next_page = ""
    while True:
        params = {"from": frm, "to": to, "page_size": 300}
        if next_page:
            params["next_page_token"] = next_page
        status, body = api_get(token, path, params)
        if status != 200:
            raise RuntimeError(f"GET {path} -> {status}: {json.dumps(body)[:300]}")
        meetings.extend(body.get("meetings", []))
        next_page = body.get("next_page_token", "")
        if not next_page:
            break
    return {"from": frm, "to": to, "scope": user, "meetings": meetings}


def meeting_recordings(token, meeting_id):
    status, body = api_get(token, f"/meetings/{urllib.parse.quote(str(meeting_id))}/recordings")
    return status, body


def download_file(token, download_url, dest_path):
    """Download one recording file. The token goes to Zoom over https only, in a header, and never follows a redirect."""
    where = urllib.parse.urlsplit(download_url)
    if where.scheme != "https" or not (where.hostname or "").endswith((".zoom.us", ".zoomgov.com")):
        raise RuntimeError("the download address is not Zoom's, so the token was not sent")
    req = urllib.request.Request(download_url)
    req.add_unredirected_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=300) as r:
        ctype = r.headers.get("Content-Type", "")
        if "text/html" in ctype:
            raise RuntimeError(f"download returned text/html (login/access page), not media")
        with open(dest_path, "wb") as fh:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
    return os.path.getsize(dest_path), ctype


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("token-check")
    lp = sub.add_parser("list")
    lp.add_argument("--days", type=int, default=30)
    lp.add_argument("--user", default="account", help="account (all hosts, default) | me | <email/user_id>")
    lp.add_argument("--json", action="store_true")
    mp = sub.add_parser("meeting")
    mp.add_argument("meeting_id")
    mp.add_argument("--json", action="store_true")
    dp = sub.add_parser("download")
    dp.add_argument("meeting_id")
    dp.add_argument("--out-dir", default=os.path.expanduser(
        "__HARNESS_HOME__/x_System/Attachments/zoom-recordings"))
    dp.add_argument("--first-only", action="store_true")
    args = ap.parse_args()

    token, scopes = get_token()
    if args.cmd == "token-check":
        print(f"token OK, scopes: {scopes}")
        return

    if args.cmd == "list":
        res = list_recordings(token, user=args.user, days=args.days)
        if args.json:
            print(json.dumps(res, indent=2))
            return
        print(f"Zoom cloud recordings {res['from']}..{res['to']} "
              f"(scope={res['scope']}): {len(res['meetings'])} meetings")
        for m in res["meetings"]:
            print(f"  id={m.get('id')} host={m.get('host_email', '?')} "
                  f"{m.get('start_time')} {m.get('topic')!r} "
                  f"files={len(m.get('recording_files', []))}")
        return

    if args.cmd == "meeting":
        status, body = meeting_recordings(token, args.meeting_id)
        if status != 200:
            print(f"GET /meetings/{args.meeting_id}/recordings -> {status}: "
                  f"{json.dumps(body)[:300]}", file=sys.stderr)
            sys.exit(1)
        if args.json:
            print(json.dumps(body, indent=2))
            return
        print(f"{body.get('topic')!r} {body.get('start_time')}")
        for f in body.get("recording_files", []):
            print(f"  {f.get('recording_type')} .{f.get('file_extension')} "
                  f"{f.get('file_size')}B id={f.get('id')}")
        return

    if args.cmd == "download":
        status, body = meeting_recordings(token, args.meeting_id)
        if status != 200:
            print(f"meeting lookup failed {status}: {json.dumps(body)[:300]}", file=sys.stderr)
            sys.exit(1)
        os.makedirs(args.out_dir, exist_ok=True)
        files = body.get("recording_files", [])
        if args.first_only:
            files = files[:1]
        for f in files:
            ext = f.get("file_extension", "bin").lower()
            name = f"{args.meeting_id}_{f.get('recording_type','file')}_{f.get('id','')[:8]}.{ext}"
            dest = os.path.join(args.out_dir, name)
            size, ctype = download_file(token, f["download_url"], dest)
            print(f"downloaded {dest} ({size}B, {ctype})")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)
