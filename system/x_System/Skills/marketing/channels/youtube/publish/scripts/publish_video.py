#!/usr/bin/env python3
"""youtube-publish orchestrator: channel-aware recording-to-publish for YourCompany + site-b.

Publishing flow:
  input (video file + channel + topic [+ summary/chapters/thumbnail overlay])
    -> SEO title (Ahrefs primary, DataForSEO automatic fallback)
    -> branded per-channel description (channels.json template)
    -> thumbnail routed to the brand thumbnail skill, finished to 1280x720
    -> QA PREVIEW assembled (title, description, thumbnail, intended privacy/schedule)
       and posted to the brand QA Slack channel for HUMAN APPROVAL
    -> on approval, upload + set thumbnail via yt_publish.py (privacy/schedule per config)
  The orchestrator skips playlists.

Publish default applied: privacy=private (channels.json default_privacy). Owner did
not pick a publish default explicitly, so the orchestrator uses the recommended safe
default from the plan: upload PRIVATE (or scheduled via --publish-at), never auto-public.
Override per run with --privacy unlisted|public or --publish-at ISO8601.

Modes:
  preview (default): build title + description + thumbnail, assemble the QA package,
                     and emit it. Does NOT upload. With --post-qa it posts the QA
                     preview to the brand Slack channel (requires the standard Slack
                     gate + approval JSON, i.e. a human-approved send).
  publish:           after QA approval, run the actual yt_publish.py upload. Requires
                     --confirm-publish to guard against accidental live uploads.

Asset P0: video file and finished thumbnail must exist and be non-zero before upload
(yt_publish.py also re-checks). Secrets resolved via get-secret.sh inside the called
scripts; never printed here. No em dashes.

Usage (preview, default):
  publish_video.py --channel yourcompany --video /tmp/clip.mp4 \
      --topic "employee onboarding workflow" \
      --summary "How to build a repeatable onboarding process." \
      --subject "a confident ops leader in a bright office" --device "ONBOARDING WORKFLOW" \
      --top AI --bottom WORKFLOWS

Usage (dry-run, no thumbnail gen, no keyword units burned):
  publish_video.py --channel yourcompany --video /tmp/clip.mp4 --topic "..." --dry-run

Usage (publish after approval):
  publish_video.py --channel yourcompany --video /tmp/clip.mp4 --topic "..." \
      --title "..." --description-file /tmp/desc.txt --thumbnail /tmp/yt/yourco-thumb-1280x720.jpg \
      --mode publish --confirm-publish
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

_VAULT = Path("__HARNESS_HOME__")
HERE = Path(__file__).resolve().parent
REGISTRY = HERE / "channels.json"
KEYWORD_TITLE = HERE / "keyword_title.py"
DESCRIPTION = HERE / "description.py"
THUMBNAIL = HERE / "thumbnail.py"
YT_PUBLISH = _VAULT / "x_System/Skills/marketing/channels/youtube/api/scripts/yt_publish.py"


def load_channel(channel: str) -> dict:
    reg = json.loads(REGISTRY.read_text())
    if channel not in reg:
        raise SystemExit(f"unknown channel '{channel}'. Known: "
                         f"{[k for k in reg if not k.startswith('_')]}")
    return reg[channel]


def _nonzero(path: str, what: str) -> None:
    p = Path(path)
    if not p.is_file() or p.stat().st_size == 0:
        raise SystemExit(f"{what} missing or zero bytes: {path}")


def apply_bookends(channel_cfg: dict, video: str, out_dir: str) -> str:
    """Apply the brand slide-wipe intro + outro to a ONE-OFF video that did not go
    through the generation cron (the cron already bakes them in). Returns the path
    to the bookended file. Raises if the channel has no bookends config or assets.

    Cron-generated site-b videos are PRE-BOOKENDED; do NOT pass --bookends for
    those or the video will be double-bookended.
    """
    bk = channel_cfg.get("bookends")
    if not bk:
        raise SystemExit("this channel has no bookends config; cannot apply --bookends")
    intro = _VAULT / bk["intro"]
    outro = _VAULT / bk["outro"]
    script = _VAULT / bk["concat_script"]
    for p, what in ((intro, "intro clip"), (outro, "outro clip"), (script, "concat script")):
        if not p.is_file() or p.stat().st_size == 0:
            raise SystemExit(f"bookend {what} missing or zero bytes: {p}")
    _nonzero(video, "video file")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    bookended = out / (Path(video).stem + "-bookended.mp4")
    proc = subprocess.run(["bash", str(script), video, str(bookended),
                           str(intro), str(outro)],
                          capture_output=True, text=True, timeout=900)
    if proc.returncode != 0 or not bookended.is_file() or bookended.stat().st_size == 0:
        raise SystemExit(f"add_bookends failed: {proc.stderr.strip()[:400]}")
    return str(bookended)


def _run_json(cmd: list, what: str) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if proc.returncode != 0:
        raise SystemExit(f"{what} failed: {proc.stderr.strip()[:400]}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise SystemExit(f"{what} produced non-JSON: {proc.stdout[:300]}")


def build_title(topic: str, channel: str, max_len: int, dry_run: bool) -> dict:
    return _run_json([sys.executable, str(KEYWORD_TITLE), "--topic", topic,
                      "--channel", channel, "--max-title-len", str(max_len)]
                     + (["--dry-run"] if dry_run else []), "title module")


def build_description(channel: str, topic: str, title: str, args) -> str:
    cmd = [sys.executable, str(DESCRIPTION), "--channel", channel,
           "--topic", topic, "--title", title]
    if getattr(args, "primary_keyword", ""):
        cmd += ["--primary-keyword", args.primary_keyword]
    if getattr(args, "audience", ""):
        cmd += ["--audience", args.audience]
    if getattr(args, "benefits", ""):
        cmd += ["--benefits", args.benefits]
    if getattr(args, "summary", None):
        cmd += ["--summary", args.summary]
    if getattr(args, "body", None):
        cmd += ["--body", args.body]
    if getattr(args, "chapters", None):
        cmd += ["--chapters", args.chapters]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise SystemExit(f"description module failed: {proc.stderr.strip()[:400]}")
    return proc.stdout.strip()


def build_thumbnail(channel: str, args, out_dir: str, dry_run: bool) -> dict:
    cmd = [sys.executable, str(THUMBNAIL), "--channel", channel, "--out-dir", out_dir]
    if dry_run:
        cmd.append("--dry-run")
    else:
        for flag, val in (("--subject", args.subject), ("--device", args.device),
                          ("--binder", args.binder), ("--top", args.top),
                          ("--bottom", args.bottom), ("--prompt", args.thumb_prompt)):
            if val:
                cmd += [flag, val]
    return _run_json(cmd, "thumbnail module")


def assemble_qa(channel_cfg: dict, channel: str, title: str, description: str,
                thumbnail: str, privacy: str, publish_at: str, video: str,
                keyword_source: str) -> dict:
    intended = privacy
    schedule = None
    if publish_at:
        intended = "private -> public at publishAt"
        schedule = publish_at
    return {
        "channel": channel,
        "channel_label": channel_cfg["label"],
        "youtube_channel_id": channel_cfg["channel_id"],
        "qa_slack_channel": channel_cfg["qa_slack_channel"],
        "video_file": video,
        "title": title,
        "description": description,
        "thumbnail": thumbnail,
        "intended_privacy": intended,
        "scheduled_publish_at": schedule,
        "keyword_source": keyword_source,
        "playlists": "skipped by design",
    }


def qa_slack_text(qa: dict) -> str:
    lines = [
        f"YouTube publish QA preview: {qa['channel_label']} ({qa['channel']})",
        "",
        f"Title: {qa['title']}",
        f"Intended privacy: {qa['intended_privacy']}",
    ]
    if qa.get("scheduled_publish_at"):
        lines.append(f"Scheduled publish at: {qa['scheduled_publish_at']}")
    lines += [
        f"Thumbnail: {qa['thumbnail']}",
        f"Keyword source: {qa['keyword_source']}",
        f"Video file: {qa['video_file']}",
        "",
        "Description:",
        qa["description"],
        "",
        "Approve to publish. Playlists intentionally skipped.",
    ]
    return "\n".join(lines)


def do_publish(channel_cfg: dict, title: str, description: str, thumbnail: str,
               video: str, privacy: str, publish_at: str, category_id: int,
               tags: str, dry_run: bool) -> dict:
    _nonzero(video, "video file")
    if thumbnail:
        _nonzero(thumbnail, "thumbnail")
    cmd = [sys.executable, str(YT_PUBLISH),
           "--refresh-secret", channel_cfg["refresh_secret"],
           "upload", "--file", video, "--title", title,
           "--description", description,
           "--tags", tags,
           "--category-id", str(category_id),
           "--privacy", privacy]
    if publish_at:
        cmd += ["--publish-at", publish_at]
    if thumbnail:
        cmd += ["--thumbnail", thumbnail]
    if dry_run:
        cmd.append("--dry-run")
    return _run_json(cmd, "yt_publish upload")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--channel", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--topic", default="")
    ap.add_argument("--primary-keyword", default="",
                    help="primary keyword to front-load in the description hook")
    ap.add_argument("--audience", default="", help="who the video is for")
    ap.add_argument("--benefits", default="", help="semicolon-separated benefits/what is inside")
    ap.add_argument("--summary", default=None)
    ap.add_argument("--body", default=None, help="verbatim description body override")
    ap.add_argument("--chapters", default=None)
    ap.add_argument("--title", default="", help="override the SEO title module")
    ap.add_argument("--description-file", default="", help="use this description verbatim")
    ap.add_argument("--thumbnail", default="", help="use this finished thumbnail (skip gen)")
    # thumbnail overlay inputs
    ap.add_argument("--subject", default="")
    ap.add_argument("--device", default="")
    ap.add_argument("--binder", default="")
    ap.add_argument("--top", default="")
    ap.add_argument("--bottom", default="")
    ap.add_argument("--thumb-prompt", default="")
    # publish controls
    ap.add_argument("--privacy", choices=["private", "unlisted", "public"], default="")
    ap.add_argument("--publish-at", default="")
    ap.add_argument("--max-title-len", type=int, default=70)
    ap.add_argument("--out-dir", default="/tmp/yt-publish")
    ap.add_argument("--mode", choices=["preview", "publish"], default="preview")
    ap.add_argument("--confirm-publish", action="store_true")
    ap.add_argument("--bookends", action="store_true",
                    help="apply the brand slide-wipe intro+outro to this video before "
                         "upload. ONLY for one-off videos that did NOT come from the "
                         "generation cron (which already bakes them in). Default off.")
    ap.add_argument("--dry-run", action="store_true",
                    help="resolve all pieces, no thumbnail gen, no keyword units, no upload")
    args = ap.parse_args()

    cfg = load_channel(args.channel)
    privacy = args.privacy or cfg.get("default_privacy", "private")
    category_id = cfg.get("category_id", 22)
    tags = ",".join(cfg.get("default_tags") or [])

    # 0) Optional bookends for a one-off video (cron videos are already bookended).
    #    Skip in dry-run (no re-encode needed to prove the command shape).
    bookended_note = None
    if args.bookends and not args.dry_run:
        new_video = apply_bookends(cfg, args.video, args.out_dir)
        bookended_note = f"bookended {args.video} -> {new_video}"
        args.video = new_video

    # 1) Title
    if args.title:
        title = args.title
        keyword_source = "manual"
    else:
        t = build_title(args.topic, args.channel, args.max_title_len, args.dry_run)
        title = t.get("title") or (t.get("title_preview") or args.topic)
        keyword_source = t.get("keyword_source") or t.get("would_use", "dry-run")

    # 2) Description
    if args.description_file:
        description = Path(args.description_file).read_text().strip()
    else:
        description = build_description(args.channel, args.topic, title, args)

    # 3) Thumbnail
    if args.thumbnail:
        thumb = {"thumbnail": args.thumbnail}
    else:
        thumb = build_thumbnail(args.channel, args, args.out_dir, args.dry_run)
    thumbnail = thumb.get("thumbnail", "")

    # 4) QA package
    qa = assemble_qa(cfg, args.channel, title, description,
                     thumbnail if not args.dry_run else (thumbnail or "(dry-run)"),
                     privacy, args.publish_at, args.video, keyword_source)
    if bookended_note:
        qa["bookends"] = bookended_note
    qa["qa_slack_text"] = qa_slack_text(qa)
    qa["qa_slack_post_cmd"] = (
        "post_with_gate.py --token-account slack-user-token "
        f"--channel {cfg['qa_slack_channel']} --text <qa_slack_text> "
        "--gate-json <outbound_gate_json> --approval-json <approval_json>"
    )

    if args.dry_run:
        qa["dry_run"] = True
        qa["title_module"] = t if not args.title else "manual title"
        qa["thumbnail_routing"] = thumb
        # prove the publish command shape without uploading
        pub = do_publish(cfg, title, description, "", args.video, privacy,
                         args.publish_at, category_id, tags, dry_run=True)
        qa["yt_publish_dry_run"] = pub
        print(json.dumps(qa, indent=2))
        return 0

    if args.mode == "preview":
        print(json.dumps(qa, indent=2))
        return 0

    # mode == publish
    if not args.confirm_publish:
        raise SystemExit("refusing to publish without --confirm-publish "
                         "(publish must follow human QA approval)")
    result = do_publish(cfg, title, description, thumbnail, args.video, privacy,
                        args.publish_at, category_id, tags, dry_run=False)
    out = {"published": True, "channel": args.channel, "result": result,
           "title": title, "intended_privacy": qa["intended_privacy"]}
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
