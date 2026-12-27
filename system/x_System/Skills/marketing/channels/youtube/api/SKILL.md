---
name: youtube-api
description: YouTube Data API v3 helper for the YourCompany channel. Upload and publish videos (with metadata, custom thumbnail, scheduling, playlists), set thumbnails on existing videos, list/read videos, and update video metadata. OAuth refresh-token auth via Keychain. Use whenever something needs to post to or read from the YourCompany YouTube channel.
user-invocable: true
---

# YouTube API skill

> **P0, enforced: never take a live page or video offline.** No unpublish, archive, delete, private or unlisted, future schedule, noindex, slug or URL change, or redirect of anything live without the owner approving it through `x_System/Scripts/live_page_gate.py`: one approval per enumerated manifest (every item listed, one change, one two-digit code), never a series of per-item codes; items beyond the listed manifest need a new approval. The hook and the runtime guard in every python3 process block everything else. Detail: AGENTS.md "Never Take a Live Page Offline".


Helper scripts for the YourCompany YouTube channel (`<CHANNEL_ID>`, "YourCompany"). All auth is OAuth refresh-token based, read from macOS Keychain at runtime. Secrets are never printed or written to disk.

## Auth and secrets

- OAuth Desktop client JSON: Keychain `youtube-oauth-client` (service `harness-secret`).
- Refresh token: Keychain `youtube-refresh-token-main` (YourCompany channel). Pass `--refresh-secret youtube-refresh-token-<label>` to target another channel once a token exists for it.
- Google Cloud project: `<GCP_PROJECT_ID>` (OAuth published in production).
- Scopes on the YourCompany token (verified): `https://www.googleapis.com/auth/youtube` and `https://www.googleapis.com/auth/youtube.upload`. Both `videos.insert` (upload) and `thumbnails.set` require `youtube.upload`, and the YourCompany token already has it, so no re-auth is needed for publishing.
- To mint a new channel's refresh token, use `scripts/oauth_loopback.py` (`build-url` / `listen` / `exchange`). It requests the same two scopes. Do this in the persistent listener process if interactive consent is involved.

Read secrets only via `x_System/Scripts/get-secret.sh`. Never echo a token.

## Scripts

### `scripts/yt_publish.py` (upload + publish + metadata + playlists)

- `upload --file PATH --title T [options]` resumable upload (8 MiB chunks, retries transient 5xx, handles 308 resume) then optional thumbnail set and playlist add. Verifies the video file exists and is non-zero before starting (P0 asset check), same for `--thumbnail`. Returns JSON `{videoId, url, privacy, ...}`.
  - `--description TEXT`
  - `--tags "a,b,c"` comma-separated
  - `--category-id N` default 22 (People & Blogs). 27 Education, 28 Science & Tech, 24 Entertainment, 26 Howto & Style.
  - `--privacy private|unlisted|public` default `private`
  - `--publish-at ISO8601` schedule a public release. Forces `privacyStatus=private` and sets `publishAt` (the API requirement for scheduling). Example `2026-06-10T15:00:00Z`.
  - `--playlist-id PLID` add to a playlist after upload
  - `--thumbnail PATH` set a custom thumbnail after upload
  - `--made-for-kids` (default: not made for kids)
  - `--language es|pt-BR|fr` language of the title and description
  - `--audio-language es|pt-BR|fr` language spoken in the video (also on `update-metadata`); without it YouTube shows no spoken language
  - `--dry-run` prove auth + build/validate the request body, upload nothing. Use this to test without touching the live channel.
- `update-metadata --video-id ID [--title|--description|--tags|--privacy|--category-id]` reads the current snippet first and only changes the fields you pass (videos.update).
- `add-to-playlist --video-id ID --playlist-id PLID`
- `set-thumbnail --video-id ID --file PATH` plain thumbnail set (no title guard).

### `scripts/yt_thumbnail_ops.py` (read + title-guarded thumbnail set)

Used by the YourCompany thumbnail backfill. `whoami`, `list-videos [--max N]`, `title <id>`, `has-custom-thumb <id>`, and `set-thumb <id> <png> --expect-title "<substr>"` (refuses to set unless the live title contains the expected substring; safety guard for bulk backfills).

### `scripts/oauth_loopback.py` (RETIRED)

Exits 78. Replaced by `connect_channel.py` below.

### `scripts/connect_channel.py` (attended one-time channel connection)

The user-assisted setup exception in `security/credential-access/SKILL.md` is off until the owner approves it for the specific channel. Never a runtime path; jobs never launch it.

- `connect_channel.py <label> [--open] [--port N] [--timeout S] [--check]`. Labels are a fixed map in the script (`demos` -> `<DEMOS_CHANNEL_ID>`, slot `youtube-refresh-token-demos`; `yourproductai` -> `<MAIN_CHANNEL_ID>`, slot `youtube-refresh-token-yourproductai`; `yourproduct-es`, `yourproduct-pt`, `yourproduct-fr` for the YourProduct language channels).
- Requests the FULL YouTube scope set (`google_scopes.YOUTUBE_FULL`: openid, userinfo.email, youtube, youtube.upload, youtube.force-ssl, youtube.readonly, yt-analytics.readonly, yt-analytics-monetary.readonly) with PKCE, state, offline access, forced consent and the account/channel chooser.
- The approval ends on a 127.0.0.1 address, so it must reach the Mac running the script. The owner, or an agent they have told to use their signed-in browser, picks the channel on Google's chooser.
- **Approving from the laptop.** Claude in Chrome usually drives Chrome on the laptop, not the remote host, and its `isLocal: true` does not prove otherwise. A browser error on the final 127.0.0.1 page means this. While the script waits on the remote host, forward only its port, then close the forward: `ssh -N -o ExitOnForwardFailure=yes -R 127.0.0.1:PORT:127.0.0.1:PORT person@example.com`. It carries the one-time redirect only; the token is made and stored on the remote host. A plain request to the port from the laptop answers 400 when the path works.
- Refuses to store unless every scope is granted AND `channels.list mine=true` returns the expected channel id. Writes the refresh token over a stdin pipe to `x_System/Scripts/keychain_login_write.py` (login-keychain slot, UI suppressed, named allowlist), reads it back through `get-secret.sh`, refreshes again and re-checks the channel. Prints value-free JSON only.
- Runtime: pass `--refresh-secret youtube-refresh-token-demos` to `yt_thumbnail_ops.py` / `yt_publish.py`.

### `scripts/channel_profile.py` (channel description, banner, country, language)

`channel_profile.py PROFILES.json LABEL [--check]` writes a channel's banner, description, search words, country, default language and "not made for kids", then reads them back. Refuses if the token opens a different channel. YouTube has no API for the profile picture, links or contact email: use YouTube Studio > Customization. Example file: `automation/product-everywhere-languages/channel_profiles.json`.

## Channels

| Channel | Channel id | Refresh token slot |
|---|---|---|
| YourCompany | `<YOURCOMPANY_CHANNEL_ID>` | `youtube-refresh-token-main` (System) |
| Additional site, if used | `<SITE_B_CHANNEL_ID>` | `youtube-refresh-token-site-b` (System) |
| YourProduct Demos, if used | `<DEMOS_CHANNEL_ID>` | `youtube-refresh-token-demos` (login slot via `connect_channel.py`. Verify the channel noninteractively with `whoami`. Set thumbnails with `yt_thumbnail_ops.py set-thumb`.) |
| YourProduct main channel, if used | `<MAIN_CHANNEL_ID>` | `youtube-refresh-token-yourproductai` |
| YourProduct Español, if used | `<ES_CHANNEL_ID>` | `youtube-refresh-token-yourproduct-es` (login slot) |
| YourProduct Português, if used | `<PT_CHANNEL_ID>` | `youtube-refresh-token-yourproduct-pt` (login slot) |
| YourProduct Français, if used | `<FR_CHANNEL_ID>` | `youtube-refresh-token-yourproduct-fr` (login slot) |

## Usage examples

```bash
cd x_System/Skills/marketing/channels/youtube/api/scripts

# Validate auth + request without uploading
python3 yt_publish.py upload --file /tmp/clip.mp4 --title "Test" --dry-run

# Unlisted upload with metadata + custom thumbnail
python3 yt_publish.py upload --file /tmp/clip.mp4 --title "How we ship" \
  --description "Behind the scenes." --tags "process,ai,workflow" \
  --privacy unlisted --thumbnail /tmp/thumb.png

# Scheduled public release (goes public automatically at publishAt)
python3 yt_publish.py upload --file /tmp/clip.mp4 --title "Launch" \
  --publish-at 2026-06-10T15:00:00Z --thumbnail /tmp/thumb.png

# Update an existing video's title and tags
python3 yt_publish.py update-metadata --video-id VIDEOID --title "New title" --tags "a,b,c"
```

## Pipeline fit

This is the publish leg of the video production pipeline (recording -> edit -> thumbnail -> publish). The pipeline generates the video and a 1280x720 thumbnail (see `marketing/create/video/...` and the YourCompany `youtube-thumbnail` skill), then calls `yt_publish.py upload ... --thumbnail <png>` to push to YouTube in one step, scheduling via `--publish-at` when desired.

## Safety

- A new channel can upload but not set custom thumbnails until its phone check is done (https://www.youtube.com/verify, one number per two channels a year). `yt_publish.py` still exits 0 then, with `thumbnail_ok: false`. Before a public upload, read `status.longUploadsStatus`: `allowed` means checked, `eligible` means not yet.

- Microsoft Teams store listing videos must be a working YouTube or Vimeo link (`youtube.com/watch?v=` or `youtu.be/`), so a Private video fails review. Use Unlisted for listing-only videos (Teams Store Validation Guidelines). Decide privacy before upload, because a published video is immutable.

- Default privacy is `private`. Never publish to `public` on the live YourCompany channel without explicit go from the owner (or an authorized pipeline call).
- Always verify the file exists and is non-zero before upload (enforced in code).
- Test with `--dry-run` or `--privacy unlisted` first when in doubt.

## P0 HARD RULE: a published YouTube video is IMMUTABLE

**Once a video is published to YouTube, it is frozen in time. We never touch it again.**

Forbidden on ANY already-published video, on every channel, forever:

- No metadata edits. Not the title, description, tags, category, thumbnail, playlist, or anything else.
- No privacy changes. Never flip a public video to private or unlisted.
- No deletion. Not the video, not the upload.
- No replacement. Never re-render and re-upload a corrected version of a video that is already live, and never pair that with privatising the original. A replacement is two violations, not a workaround.
- No "fixing it in place" by any other means.

**Defects in published videos are fixed FORWARD only.** If a published video carries a
watermark, a typo, a wrong logo, a bad thumbnail, or any other defect, the ONLY
permitted response is to fix the pipeline so FUTURE videos are correct. The
published one stays exactly as it is, defect and all.

**The word "fix" does not authorise touching published videos.** Neither does
"clean it up", "sort it out", "make the channel clean", "do it", "go ahead", or
approval of a plan that happens to contain a re-upload step. There is no phrasing
short of the owner explicitly and specifically naming the published video and the
exact action they want taken on it. When an instruction is ambiguous about scope,
it means future videos. Ask before you ever assume otherwise.

**The mirror half of the rule: anything NOT yet published is fair game to fix and ship.**
The boundary is the publish event itself, not the age of the asset. A render sitting
at status ready, an orphaned render whose upload failed, a draft a gate held back, a
queue row stuck in progress: all of these SHOULD be diagnosed, repaired and published.
That is required work, not a risk. The moment the upload returns a video id, that same
asset becomes untouchable.

**Gates are never bypassed to satisfy "get it published".** An unpublished asset
must still pass the watermark gate and the bookend verification before upload. If
it cannot pass, it is not ready. Say so and hold it; never ship it dirty.
