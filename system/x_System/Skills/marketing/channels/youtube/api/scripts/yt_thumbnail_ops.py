#!/usr/bin/env python3
"""
YouTube Data API v3 helper for the YourCompany thumbnail pipeline.

Reads OAuth client + refresh token from Keychain (via get-secret.sh), never
prints the token. Subcommands:

  token                       -> mint+print a fresh access token (for piping; avoid)
  whoami                      -> print the channel id this token owns
  list-videos [--max N]       -> JSON list of {videoId,title,publishedAt} on the channel
  title <videoId>             -> print the live title of one video
  has-custom-thumb <videoId>  -> prints CUSTOM or DEFAULT (maxres present heuristic)
  set-thumb <videoId> <png> --expect-title "<substr>"
        verifies the live title contains <substr> (case-insensitive) BEFORE
        calling thumbnails.set, then sets it. Refuses on title mismatch.

Channel is resolved from the token (mine=true). Designed for the YourCompany channel
(UC_YOUR_CHANNEL_ID) via youtube-refresh-token-yourco.
"""
import argparse
import json
import subprocess
import sys

import requests

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"


def _secret(name: str) -> str:
    out = subprocess.run(["bash", GET_SECRET, name], capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        raise SystemExit(f"secret {name} unavailable: {out.stderr.strip()}")
    return out.stdout.strip()


def access_token(refresh_secret: str = "youtube-refresh-token-company") -> str:
    client = json.loads(_secret("youtube-oauth-client"))
    cid = client.get("client_id") or client.get("installed", {}).get("client_id")
    csecret = client.get("client_secret") or client.get("installed", {}).get("client_secret")
    refresh = _secret(refresh_secret)
    r = requests.post(TOKEN_URL, data={
        "client_id": cid,
        "client_secret": csecret,
        "refresh_token": refresh,
        "grant_type": "refresh_token",
    }, timeout=30)
    r.raise_for_status()
    return r.json()["access_token"]


def _h(tok):
    return {"Authorization": f"Bearer {tok}"}


def whoami(tok):
    r = requests.get(f"{API}/channels", params={"part": "id,snippet", "mine": "true"},
                     headers=_h(tok), timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        raise SystemExit("no channel for this token")
    return items[0]["id"], items[0]["snippet"]["title"]


def list_videos(tok, max_n=200):
    cid, _ = whoami(tok)
    # get uploads playlist
    r = requests.get(f"{API}/channels", params={"part": "contentDetails", "id": cid},
                     headers=_h(tok), timeout=30)
    r.raise_for_status()
    uploads = r.json()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    vids = []
    page = None
    while len(vids) < max_n:
        params = {"part": "snippet,contentDetails", "playlistId": uploads, "maxResults": 50}
        if page:
            params["pageToken"] = page
        r = requests.get(f"{API}/playlistItems", params=params, headers=_h(tok), timeout=30)
        r.raise_for_status()
        data = r.json()
        for it in data.get("items", []):
            sn = it["snippet"]
            vids.append({
                "videoId": it["contentDetails"]["videoId"],
                "title": sn["title"],
                "publishedAt": it["contentDetails"].get("videoPublishedAt", sn.get("publishedAt")),
            })
        page = data.get("nextPageToken")
        if not page:
            break
    return vids[:max_n]


def video_snippet(tok, video_id):
    r = requests.get(f"{API}/videos", params={"part": "snippet", "id": video_id},
                     headers=_h(tok), timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        raise SystemExit(f"video {video_id} not found")
    return items[0]["snippet"]


def has_custom_thumb(tok, video_id):
    sn = video_snippet(tok, video_id)
    thumbs = sn.get("thumbnails", {})
    # maxres only exists when a custom HD thumbnail is set on most videos
    return "CUSTOM" if "maxres" in thumbs else "DEFAULT"


def set_thumb(tok, video_id, png_path, expect_title):
    sn = video_snippet(tok, video_id)
    live_title = sn["title"]
    if expect_title.lower() not in live_title.lower():
        raise SystemExit(
            f"TITLE MISMATCH refusing set: video {video_id} live title is "
            f"{live_title!r}, expected substring {expect_title!r}")
    with open(png_path, "rb") as fh:
        data = fh.read()
    if not data:
        raise SystemExit(f"zero-byte file {png_path}")
    ct = "image/png" if png_path.lower().endswith(".png") else "image/jpeg"
    r = requests.post(f"{UPLOAD}/thumbnails/set", params={"videoId": video_id},
                      headers={**_h(tok), "Content-Type": ct}, data=data, timeout=120)
    return r.status_code, r.text, live_title


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("arg1", nargs="?")
    ap.add_argument("arg2", nargs="?")
    ap.add_argument("--max", type=int, default=200)
    ap.add_argument("--expect-title", default="")
    ap.add_argument("--refresh-secret", default="youtube-refresh-token-company")
    a = ap.parse_args()

    tok = access_token(a.refresh_secret)

    if a.cmd == "token":
        print(tok)
    elif a.cmd == "whoami":
        cid, title = whoami(tok)
        print(json.dumps({"channelId": cid, "title": title}))
    elif a.cmd == "list-videos":
        print(json.dumps(list_videos(tok, a.max), indent=2))
    elif a.cmd == "title":
        print(video_snippet(tok, a.arg1)["title"])
    elif a.cmd == "has-custom-thumb":
        print(has_custom_thumb(tok, a.arg1))
    elif a.cmd == "set-thumb":
        if not a.expect_title:
            raise SystemExit("--expect-title is required for set-thumb (safety)")
        code, body, live = set_thumb(tok, a.arg1, a.arg2, a.expect_title)
        print(json.dumps({"videoId": a.arg1, "http": code, "live_title": live,
                          "ok": code == 200, "body": body[:300]}))
        sys.exit(0 if code == 200 else 1)
    else:
        raise SystemExit(f"unknown cmd {a.cmd}")


if __name__ == "__main__":
    main()
