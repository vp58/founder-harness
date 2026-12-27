#!/usr/bin/env python3
"""
YouTube Data API v3 publisher for the video production pipeline.

Reuses the same auth as yt_thumbnail_ops.py: OAuth client + refresh token from
Keychain via get-secret.sh. Never prints or writes secrets. Default channel is
YourCompany (refresh secret youtube-refresh-token-company). The refresh token
already carries both youtube and youtube.upload scopes, so videos.insert works
with no re-auth.

Subcommands:

  upload --file PATH --title T [options]
      Resumable upload of a local video file (videos.insert), then optionally
      sets a custom thumbnail and adds the video to a playlist.
      Options:
        --description TEXT            video description
        --tags "a,b,c"               comma-separated tags
        --category-id N              YouTube category id (default 22 People & Blogs;
                                     27 Education, 28 Science & Tech, etc.)
        --privacy private|unlisted|public   default private
        --publish-at ISO8601         schedule public release. Forces privacy=private.
                                     Example: 2026-06-10T15:00:00Z
        --playlist-id PLID           add the new video to this playlist after upload
        --thumbnail PATH             set a custom thumbnail after upload
        --made-for-kids              mark as made for kids (default: not)
        --dry-run                    build + validate the request, prove auth, do
                                     NOT upload anything. Prints the request body.
      Prints JSON {videoId, url, privacy, ...} on success.

  update-metadata --video-id ID
      P0: FORBIDDEN on any video that is already PUBLISHED (public).
      A published video is immutable: no metadata edits, no privacy change, no
      deletion, no re-uploaded replacement. Defects are fixed forward in future
      videos only, and the word "fix" never authorises touching a published one.
      This subcommand is for videos that are still private/unlisted and have not
      gone live yet. See the P0 block in the youtube-api SKILL.md.

  update-metadata --video-id ID [--title T] [--description D] [--tags "a,b"]
                  [--privacy P] [--category-id N]
      Patch metadata on an existing video (videos.update). Only the fields you
      pass are changed; the rest are preserved by reading the current snippet
      first.

  add-to-playlist --video-id ID --playlist-id PLID
      Add an existing video to a playlist (playlistItems.insert).

  NOTE: This tool does not upload a custom caption track.
  YouTube's auto-captions stay in place. There is deliberately
  no set-captions subcommand, and nothing here may attempt captions.insert or
  prompt for the force-ssl re-auth it would need.

  set-thumbnail --video-id ID --file PATH
      Set a custom thumbnail (delegates to the thumbnails.set endpoint). For the
      title-guarded variant used by the YourCompany thumbnail backfill, use
      yt_thumbnail_ops.py set-thumb instead.

Examples:
  python3 yt_publish.py upload --file /tmp/clip.mp4 --title "How we ship" \
      --description "..." --tags "process,ai" --privacy unlisted \
      --thumbnail /tmp/thumb.png

  python3 yt_publish.py upload --file /tmp/clip.mp4 --title "Launch" \
      --publish-at 2026-06-10T15:00:00Z   # scheduled, goes public at that time

  python3 yt_publish.py upload --file /tmp/clip.mp4 --title "dry test" --dry-run
"""
import argparse
import json
import os
import subprocess
import sys
import time

import requests

GET_SECRET = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
CHUNK = 8 * 1024 * 1024  # 8 MiB resumable chunks


def _secret(name):
    out = subprocess.run(["bash", GET_SECRET, name], capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        raise SystemExit(f"secret {name} unavailable: {out.stderr.strip()}")
    return out.stdout.strip()


def access_token(refresh_secret="youtube-refresh-token-company"):
    client = json.loads(_secret("youtube-oauth-client"))
    inst = client.get("installed") or client.get("web") or client
    cid = client.get("client_id") or inst.get("client_id")
    csecret = client.get("client_secret") or inst.get("client_secret")
    refresh = _secret(refresh_secret)
    r = requests.post(TOKEN_URL, data={
        "client_id": cid,
        "client_secret": csecret,
        "refresh_token": refresh,
        "grant_type": "refresh_token",
    }, timeout=30)
    if r.status_code != 200:
        raise SystemExit(f"token refresh failed {r.status_code}: {r.text[:300]}")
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


def _build_body(args):
    snippet = {"title": args.title}
    if args.description:
        snippet["description"] = args.description
    if args.tags:
        snippet["tags"] = [t.strip() for t in args.tags.split(",") if t.strip()]
    snippet["categoryId"] = str(args.category_id)
    if args.language:
        snippet["defaultLanguage"] = args.language
    if getattr(args, "audio_language", ""):
        snippet["defaultAudioLanguage"] = args.audio_language

    privacy = args.privacy
    status = {
        "selfDeclaredMadeForKids": bool(args.made_for_kids),
    }
    if args.publish_at:
        # Scheduled publish requires privacyStatus=private + publishAt
        privacy = "private"
        status["publishAt"] = args.publish_at
    status["privacyStatus"] = privacy
    return {"snippet": snippet, "status": status}, privacy


def resumable_upload(tok, file_path, body):
    size = os.path.getsize(file_path)
    # 1) initiate resumable session
    init = requests.post(
        f"{UPLOAD}/videos",
        params={"part": "snippet,status", "uploadType": "resumable"},
        headers={**_h(tok), "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/*",
                 "X-Upload-Content-Length": str(size)},
        data=json.dumps(body), timeout=60)
    if init.status_code not in (200, 201):
        raise SystemExit(f"resumable init failed {init.status_code}: {init.text[:400]}")
    session_url = init.headers.get("Location")
    if not session_url:
        raise SystemExit("no resumable session Location header returned")

    # 2) upload in chunks. Any transient failure (408, 429, 5xx, dropped connection)
    #    asks the session how many bytes it holds and resumes from there. A 408 on the
    #    last chunk once left a video stuck in "processing" forever in a prior
    #    upload: we must always finish with the server's own 200/201.
    uploaded = 0
    transient = 0
    with open(file_path, "rb") as fh:
        while True:
            if uploaded >= size:
                # every byte sent but no final 200/201 yet: ask the session to finalize
                st = _session_status(tok, session_url, size)
                if isinstance(st, dict):
                    return st
                uploaded = st
                if uploaded >= size:
                    raise SystemExit("server holds every byte but will not finalize the upload")
            fh.seek(uploaded)
            chunk = fh.read(CHUNK)
            end = uploaded + len(chunk) - 1
            headers = {
                **_h(tok),
                "Content-Length": str(len(chunk)),
                "Content-Range": f"bytes {uploaded}-{end}/{size}",
            }
            try:
                resp = requests.put(session_url, headers=headers, data=chunk, timeout=600)
                code = resp.status_code
            except requests.RequestException as e:  # noqa: BLE001
                resp, code = None, f"conn:{type(e).__name__}"
            if code in (200, 201):
                return resp.json()
            if code == 308:
                transient = 0
                rng = resp.headers.get("Range")
                uploaded = int(rng.split("-")[1]) + 1 if rng and "-" in rng else 0
                continue
            if (code in (408, 429, 500, 502, 503, 504) or str(code).startswith("conn:")) \
                    and transient < 8:
                transient += 1
                time.sleep(min(60, 2 ** transient))
                st = _session_status(tok, session_url, size)
                if isinstance(st, dict):
                    return st
                uploaded = st
                continue
            body_txt = resp.text[:400] if resp is not None else ""
            raise SystemExit(f"chunk upload failed {code}: {body_txt}")


def _session_status(tok, session_url, size):
    """Ask a resumable session what it holds. Returns the finished video resource
    (dict) when the server reports the upload complete, else the next byte offset."""
    for i in range(6):
        try:
            r = requests.put(session_url, headers={**_h(tok), "Content-Length": "0",
                                                   "Content-Range": f"bytes */{size}"},
                             timeout=120)
        except requests.RequestException:
            time.sleep(5 * (i + 1))
            continue
        if r.status_code in (200, 201):
            return r.json()
        if r.status_code == 308:
            rng = r.headers.get("Range")
            return int(rng.split("-")[1]) + 1 if rng and "-" in rng else 0
        if r.status_code in (408, 429, 500, 502, 503, 504):
            time.sleep(5 * (i + 1))
            continue
        raise SystemExit(f"resumable session status failed {r.status_code}: {r.text[:300]}")
    raise SystemExit("resumable session status unreachable after retries")


def preflight_file(path):
    """Refuse a file YouTube is likely to choke on: must decode as H.264 or HEVC video
    with AAC audio in MP4/MOV, moov atom before mdat (fast start), duration > 0."""
    probs = []
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "format=duration,format_name:stream=codec_type,codec_name",
                            "-of", "json", path], capture_output=True, text=True, timeout=120)
        info = json.loads(p.stdout or "{}")
    except Exception as e:  # noqa: BLE001
        return [f"ffprobe failed: {e}"]
    fmt = info.get("format") or {}
    if "mp4" not in (fmt.get("format_name") or "") and "mov" not in (fmt.get("format_name") or ""):
        probs.append(f"container is {fmt.get('format_name')}, not MP4/MOV")
    try:
        if float(fmt.get("duration") or 0) <= 0:
            probs.append("duration is zero")
    except ValueError:
        probs.append("duration unreadable")
    streams = info.get("streams") or []
    v = [s.get("codec_name") for s in streams if s.get("codec_type") == "video"]
    a = [s.get("codec_name") for s in streams if s.get("codec_type") == "audio"]
    if not v or v[0] not in ("h264", "hevc"):
        probs.append(f"video codec {v} is not h264/hevc")
    if not a or a[0] != "aac":
        probs.append(f"audio codec {a} is not aac")
    with open(path, "rb") as fh:
        head = fh.read(64 * 1024 * 1024)
    mi, di = head.find(b"moov"), head.find(b"mdat")
    if mi < 0 or (di >= 0 and mi > di):
        probs.append("moov atom is not before mdat (re-mux with -movflags +faststart)")
    return probs


def wait_processed(tok, video_id, timeout_sec=2700, poll=30):
    """Poll until YouTube finishes processing. Returns the final processing dict,
    with ok True only for processingStatus succeeded and a non-zero duration."""
    deadline = time.time() + timeout_sec
    last = {}
    while True:
        r = requests.get(f"{API}/videos", params={"part": "status,processingDetails,contentDetails",
                                                  "id": video_id}, headers=_h(tok), timeout=30)
        items = r.json().get("items") if r.status_code == 200 else None
        if items:
            it = items[0]
            last = {"processingStatus": (it.get("processingDetails") or {}).get("processingStatus"),
                    "uploadStatus": it["status"].get("uploadStatus"),
                    "failureReason": it["status"].get("failureReason"),
                    "rejectionReason": it["status"].get("rejectionReason"),
                    "duration": (it.get("contentDetails") or {}).get("duration")}
            if last["processingStatus"] == "succeeded" and last["duration"] not in (None, "P0D"):
                return {**last, "ok": True}
            if last["processingStatus"] in ("failed", "terminated") or \
                    last["uploadStatus"] in ("failed", "rejected", "deleted"):
                return {**last, "ok": False}
        if time.time() >= deadline:
            return {**last, "ok": False, "timed_out": True}
        time.sleep(poll)


def fetch_status(tok, video_id):
    """Re-fetch a video's status block (privacyStatus, uploadStatus) directly from
    the API. Used to VERIFY visibility after an upload/update, since videos.insert
    and videos.update can return HTTP 200 yet leave privacy not actually applied.
    Returns the status dict, or {} if the video is not found."""
    r = requests.get(f"{API}/videos", params={"part": "status,snippet", "id": video_id},
                     headers=_h(tok), timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        return {}
    return {
        "privacyStatus": items[0].get("status", {}).get("privacyStatus"),
        "uploadStatus": items[0].get("status", {}).get("uploadStatus"),
        "title": items[0].get("snippet", {}).get("title"),
    }


def force_privacy(tok, video_id, desired):
    """Force a video to the desired privacyStatus via videos.update, preserving the
    current snippet (title + categoryId are required by the API or the snippet
    update is silently rejected). Returns (http_code, applied_privacy)."""
    r = requests.get(f"{API}/videos", params={"part": "snippet,status", "id": video_id},
                     headers=_h(tok), timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        return 404, None
    snippet = items[0]["snippet"]
    status = items[0]["status"]
    status["privacyStatus"] = desired
    body = {"id": video_id, "snippet": snippet, "status": status}
    u = requests.put(f"{API}/videos", params={"part": "snippet,status"},
                     headers={**_h(tok), "Content-Type": "application/json"},
                     data=json.dumps(body), timeout=30)
    applied = None
    try:
        applied = u.json().get("status", {}).get("privacyStatus")
    except Exception:  # noqa: BLE001
        pass
    return u.status_code, applied


def set_thumbnail(tok, video_id, png_path):
    with open(png_path, "rb") as fh:
        data = fh.read()
    if not data:
        raise SystemExit(f"zero-byte thumbnail {png_path}")
    ct = "image/png" if png_path.lower().endswith(".png") else "image/jpeg"
    r = requests.post(f"{UPLOAD}/thumbnails/set", params={"videoId": video_id},
                      headers={**_h(tok), "Content-Type": ct}, data=data, timeout=120)
    return r.status_code, r.text


def add_to_playlist(tok, video_id, playlist_id):
    body = {"snippet": {"playlistId": playlist_id,
                        "resourceId": {"kind": "youtube#video", "videoId": video_id}}}
    r = requests.post(f"{API}/playlistItems", params={"part": "snippet"},
                      headers={**_h(tok), "Content-Type": "application/json"},
                      data=json.dumps(body), timeout=30)
    return r.status_code, r.text


def update_metadata(tok, args):
    # Read current snippet so we preserve unspecified fields
    r = requests.get(f"{API}/videos", params={"part": "snippet,status", "id": args.video_id},
                     headers=_h(tok), timeout=30)
    r.raise_for_status()
    items = r.json().get("items", [])
    if not items:
        raise SystemExit(f"video {args.video_id} not found")
    snippet = items[0]["snippet"]
    status = items[0]["status"]
    if args.title:
        snippet["title"] = args.title
    if args.description is not None:
        snippet["description"] = args.description
    if args.tags is not None:
        snippet["tags"] = [t.strip() for t in args.tags.split(",") if t.strip()]
    if args.category_id:
        snippet["categoryId"] = str(args.category_id)
    if getattr(args, "audio_language", ""):
        snippet["defaultAudioLanguage"] = args.audio_language
    if args.privacy:
        status["privacyStatus"] = args.privacy
    body = {"id": args.video_id, "snippet": snippet, "status": status}
    u = requests.put(f"{API}/videos", params={"part": "snippet,status"},
                     headers={**_h(tok), "Content-Type": "application/json"},
                     data=json.dumps(body), timeout=30)
    return u.status_code, u.text


def cmd_upload(args, tok):
    if not os.path.isfile(args.file):
        raise SystemExit(f"video file not found: {args.file}")
    if os.path.getsize(args.file) == 0:
        raise SystemExit(f"video file is zero bytes: {args.file}")
    if args.thumbnail and not os.path.isfile(args.thumbnail):
        raise SystemExit(f"thumbnail not found: {args.thumbnail}")
    if args.thumbnail and os.path.getsize(args.thumbnail) == 0:
        raise SystemExit(f"thumbnail is zero bytes: {args.thumbnail}")

    probs = preflight_file(args.file)
    if probs:
        raise SystemExit("preflight refused the file: " + "; ".join(probs))

    body, privacy = _build_body(args)

    if args.dry_run:
        cid, ctitle = whoami(tok)
        print(json.dumps({
            "dry_run": True,
            "channelId": cid,
            "channelTitle": ctitle,
            "file": args.file,
            "fileBytes": os.path.getsize(args.file),
            "resolved_privacy": privacy,
            "request_body": body,
            "thumbnail": args.thumbnail,
            "playlist_id": args.playlist_id,
            "note": "auth ok, request validated, nothing uploaded",
        }, indent=2))
        return 0

    result = resumable_upload(tok, args.file, body)
    video_id = result["id"]
    out = {"videoId": video_id, "url": f"https://youtu.be/{video_id}",
           "privacy": privacy, "title": args.title}

    if args.thumbnail:
        code, txt = set_thumbnail(tok, video_id, args.thumbnail)
        out["thumbnail_http"] = code
        out["thumbnail_ok"] = code == 200
        if code != 200:
            out["thumbnail_error"] = txt[:300]

    if args.playlist_id:
        code, txt = add_to_playlist(tok, video_id, args.playlist_id)
        out["playlist_http"] = code
        out["playlist_ok"] = code in (200, 201)
        if code not in (200, 201):
            out["playlist_error"] = txt[:300]

    # VERIFY visibility. videos.insert can return 200 yet not apply the requested
    # privacy (e.g. scheduled/processing edge cases). Re-fetch and assert; if the
    # applied privacy does not match what we asked for, force it via videos.update
    # and re-verify. Never trust the insert response alone.
    try:
        st = fetch_status(tok, video_id)
        actual = st.get("privacyStatus")
        out["verified_privacy"] = actual
        out["upload_status"] = st.get("uploadStatus")
        if actual != privacy and not args.publish_at:
            fcode, fapplied = force_privacy(tok, video_id, privacy)
            out["privacy_force_http"] = fcode
            st2 = fetch_status(tok, video_id)
            out["verified_privacy"] = st2.get("privacyStatus")
        out["privacy_verified_ok"] = (
            out.get("verified_privacy") == privacy
            if not args.publish_at else True
        )
    except Exception as e:  # noqa: BLE001
        out["privacy_verified_ok"] = False
        out["privacy_verify_error"] = str(e)[:200]

    if args.wait_processed:
        out["processing"] = wait_processed(tok, video_id, args.wait_processed)
        out["processed_ok"] = out["processing"].get("ok", False)
        print(json.dumps(out, indent=2))
        return 0 if out["processed_ok"] else 4

    print(json.dumps(out, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser(description="YouTube publisher")
    ap.add_argument("--refresh-secret", default="youtube-refresh-token-company")
    sub = ap.add_subparsers(dest="cmd", required=True)

    up = sub.add_parser("upload")
    up.add_argument("--file", required=True)
    up.add_argument("--title", required=True)
    up.add_argument("--description", default="")
    up.add_argument("--tags", default="")
    up.add_argument("--category-id", type=int, default=22)
    up.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    up.add_argument("--publish-at", default="")
    up.add_argument("--playlist-id", default="")
    up.add_argument("--thumbnail", default="")
    up.add_argument("--made-for-kids", action="store_true")
    up.add_argument("--language", default="", help="language of the title and description, e.g. es, pt-BR, fr")
    up.add_argument("--audio-language", default="", help="language spoken in the video, e.g. es, pt-BR, fr")
    up.add_argument("--dry-run", action="store_true")
    up.add_argument("--wait-processed", type=int, default=0,
                    help="seconds to wait for YouTube processing to succeed; exit 4 if not")

    um = sub.add_parser("update-metadata")
    um.add_argument("--video-id", required=True)
    um.add_argument("--title", default=None)
    um.add_argument("--description", default=None)
    um.add_argument("--tags", default=None)
    um.add_argument("--category-id", type=int, default=0)
    um.add_argument("--audio-language", default="", help="language spoken in the video")
    um.add_argument("--privacy", choices=["private", "unlisted", "public"], default=None)

    ap_pl = sub.add_parser("add-to-playlist")
    ap_pl.add_argument("--video-id", required=True)
    ap_pl.add_argument("--playlist-id", required=True)

    wp = sub.add_parser("wait-processed")
    wp.add_argument("--video-id", required=True)
    wp.add_argument("--timeout", type=int, default=0)

    st = sub.add_parser("set-thumbnail")
    st.add_argument("--video-id", required=True)
    st.add_argument("--file", required=True)

    args = ap.parse_args()
    tok = access_token(args.refresh_secret)

    if args.cmd == "upload":
        sys.exit(cmd_upload(args, tok))
    elif args.cmd == "update-metadata":
        code, txt = update_metadata(tok, args)
        print(json.dumps({"videoId": args.video_id, "http": code,
                          "ok": code == 200, "body": txt[:300]}))
        sys.exit(0 if code == 200 else 1)
    elif args.cmd == "add-to-playlist":
        code, txt = add_to_playlist(tok, args.video_id, args.playlist_id)
        print(json.dumps({"http": code, "ok": code in (200, 201), "body": txt[:300]}))
        sys.exit(0 if code in (200, 201) else 1)
    elif args.cmd == "wait-processed":
        res = wait_processed(tok, args.video_id, args.timeout, poll=15)
        print(json.dumps({"videoId": args.video_id, **res}))
        sys.exit(0 if res.get("ok") else 4)
    elif args.cmd == "set-thumbnail":
        if not os.path.isfile(args.file) or os.path.getsize(args.file) == 0:
            raise SystemExit(f"thumbnail missing or zero bytes: {args.file}")
        code, txt = set_thumbnail(tok, args.video_id, args.file)
        print(json.dumps({"http": code, "ok": code == 200, "body": txt[:300]}))
        sys.exit(0 if code == 200 else 1)


if __name__ == "__main__":
    main()
