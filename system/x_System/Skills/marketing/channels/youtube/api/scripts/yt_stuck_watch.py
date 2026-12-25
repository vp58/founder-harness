#!/usr/bin/env python3
"""Stuck-processing watchdog for a YouTube channel.

Lists every upload from the last N days whose YouTube processing has not
succeeded (processingStatus != succeeded, or zero length) more than
--stuck-hours after upload. For each stuck video:
  - Weekly explainer topics (biz-explainer-topic-queue.json, youtube_id or
    youtube_pending_id match) with a passing master on disk are re-uploaded
    once, automatically, through publish_biz_explainer.py --replace-stuck
    (all gates, waits for processing before calling it live).
  - Anything else is reported.
Each stuck id is reported to #errors once (state file), never every run.
It never deletes, edits or unpublishes a channel video: removing the stuck
copy needs Owner's approval through live_page_gate.py.

  python3 yt_stuck_watch.py --refresh-secret youtube-refresh-token-site-b [--dry-run]
"""
import argparse, datetime as dt, json, subprocess, sys
from pathlib import Path
import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import yt_publish as y  # noqa: E402

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
QUEUE = VAULT / "x_System/Skills/marketing/create/video/reference/biz-explainer-topic-queue.json"
PUBLISH = VAULT / "x_System/Skills/marketing/create/video/_contracts/scripts/publish_biz_explainer.py"
STATE = VAULT / "x_System/Assistant/logs/yt-stuck-watch-state.json"
SEND = VAULT / "x_System/Scripts/notify.py"
ERRORS = "<ERRORS_CHANNEL_ID>"
THREAD = "<EXPLAINER_THREAD_ID>"
HOME = Path.home()


def post(ch, text):
    subprocess.run(["python3", str(SEND), "--channel-id", ch, "--message", text],
                   capture_output=True, text=True, timeout=240)


def stuck_videos(tok, days, hours):
    h = y._h(tok)
    ch = requests.get(f"{y.API}/channels", params={"part": "contentDetails", "mine": "true"},
                      headers=h, timeout=30).json()
    up = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    now = dt.datetime.now(dt.timezone.utc)
    ids, page = [], None
    while True:
        r = requests.get(f"{y.API}/playlistItems", params={
            "part": "contentDetails", "playlistId": up, "maxResults": 50,
            "pageToken": page or ""}, headers=h, timeout=30).json()
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        page = r.get("nextPageToken")
        if not page or len(ids) >= 500:
            break
    out = []
    for i in range(0, len(ids), 50):
        r = requests.get(f"{y.API}/videos", params={
            "part": "snippet,status,processingDetails,contentDetails",
            "id": ",".join(ids[i:i + 50])}, headers=h, timeout=30).json()
        for it in r.get("items", []):
            pub = dt.datetime.fromisoformat(it["snippet"]["publishedAt"].replace("Z", "+00:00"))
            age_h = (now - pub).total_seconds() / 3600
            if age_h > days * 24 or age_h < hours:
                continue
            ps = (it.get("processingDetails") or {}).get("processingStatus")
            if ps != "succeeded" or it["contentDetails"].get("duration") == "P0D":
                out.append({"id": it["id"], "title": it["snippet"]["title"],
                            "age_h": round(age_h, 1), "processing": ps,
                            "upload": it["status"]["uploadStatus"],
                            "privacy": it["status"]["privacyStatus"]})
    return out


def explainer_for(vid):
    q = json.loads(QUEUE.read_text())
    for t in q.get("topics", q if isinstance(q, list) else []):
        if vid in (t.get("youtube_id"), t.get("youtube_pending_id")):
            return t
    return None


def reupload(t, vid):
    slug = t["slug"]
    master = HOME / f"VideoWork/masters/biz-daily-{slug}/biz-daily-{slug}-collage-16x9.mp4"
    thumbs = sorted((HOME / f"VideoWork/scratch/biz-daily-{slug}").glob("*/*-thumb-1280x720.jpg"))
    meta = VAULT / f"videos/biz-daily-{slug}/youtube"
    if not master.exists() or not thumbs or not meta.exists():
        return {"ok": False, "why": "master, thumbnail or YouTube text not on disk"}
    p = subprocess.run(["python3", str(PUBLISH), "--slug", slug, "--topic", t["topic"],
                        "--master", str(master), "--thumbnail", str(thumbs[-1]),
                        "--meta-dir", str(meta), "--project", f"videos/biz-daily-{slug}-collage",
                        "--replace-stuck", vid, "--no-notify"],
                       capture_output=True, text=True, timeout=6600)
    try:
        res = json.loads(p.stdout)
    except Exception:  # noqa: BLE001
        res = {"raw": (p.stdout or p.stderr)[-400:]}
    return {"ok": p.returncode == 0, "rc": p.returncode, "url": res.get("url"),
            "new_id": (res.get("yt") or {}).get("videoId"), "detail": res.get("error")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh-secret", default="youtube-refresh-token-site-b")
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--stuck-hours", type=float, default=3)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    tok = y.access_token(a.refresh_secret)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    stuck = stuck_videos(tok, a.days, a.stuck_hours)
    report = {"checked_at": dt.datetime.now().isoformat(timespec="seconds"), "stuck": stuck}
    for s in stuck:
        rec = state.setdefault(s["id"], {})
        t = explainer_for(s["id"])
        if t and not rec.get("reuploaded") and not a.dry_run:
            r = reupload(t, s["id"])
            rec["reupload"] = r
            rec["reuploaded"] = bool(r.get("new_id"))
            if r.get("ok"):
                post(THREAD, f"WEEKLY EXPLAINER: {t['topic']} was stuck on YouTube, so I "
                             f"re-uploaded it and it now plays: {r['url']}\n\nThe stuck copy "
                             f"(https://youtu.be/{s['id']}) still needs removing, which needs "
                             "your approval.")
        if not rec.get("reported") and not a.dry_run:
            what = ("re-uploaded automatically: " + str(rec.get("reupload"))) if t else \
                   "not a weekly explainer, so no automatic re-upload"
            post(ERRORS, f"YouTube stuck processing: \"{s['title']}\" https://youtu.be/{s['id']} "
                         f"has not finished processing {s['age_h']} hours after upload "
                         f"({s['processing']}). {what[:300]}")
            rec["reported"] = report["checked_at"]
    if not a.dry_run:
        STATE.write_text(json.dumps(state, indent=1))
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
