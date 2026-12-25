---
name: video-post
description: Review-gated video posting workflow for the owner's connected Blotato accounts. Prepares dry-run payloads for YouTube, TikTok, LinkedIn, Facebook, and Instagram once connected.
user-invocable: true
allowed-tools: Read, Bash, Edit
deps: [blotato-api, comms, outbound-consistency]
version: 1.0
last_updated: 2026-04-20
exportable: true
---

# Skill: Video Post

Prepare and verify video posts through Blotato. This skill is for reviewable payload preparation first. It must not publish anything unless the owner gives a fresh explicit post command after reviewing the exact destination, title, body, media URL, and platform settings in the current session.

## Safety Rules

1. Never publish, schedule, or cross-post by default. Start with `--dry-run`.
2. Before any real post, read `x_System/Skills/comms/outbound-consistency/SKILL.md` and run the required gate.
3. Show the owner the exact platform, account, page if applicable, title, body, media URL, privacy settings, and AI-generated flags before asking for approval.
4. YouTube tests default to `privacyStatus: unlisted` and `shouldNotifySubscribers: false`.
5. TikTok AI-generated videos must use `--ai-generated`.
6. Facebook requires an explicit page choice. Do not post to Facebook if the page is unclear.
7. Instagram is not available until the owner connects it in Blotato.

## Platform fit, Stories and AI labels

Rules live in `x_System/Skills/marketing/create/video/_contracts/platform-rules.json`, with sources in `marketing/create/video/reference/platform-rules.md`. Never copy a limit into this skill.

1. **Check the master, never re-render.** Run `marketing/create/video/_contracts/scripts/platform_fit_qa.py <master>` on each cut and use the master as is. Avoid rendering a new version when the master already fits. Masters from the finalize step are already encoded to fit every size and bitrate limit.
2. **Skip what does not fit.** A platform marked SKIP is left out. Never cut a shorter version to make a platform fit.
3. **Stories spill over parts.** Stories may spill over across multiple consecutive videos. A row marked SPLIT is an Instagram or Facebook Story longer than 60 seconds. Run `story_split.py <master>`. It cuts the master losslessly (stream copy, no re-encode) at keyframes inside pauses and writes a `manifest.json`. The parts go out in manifest order, one Story per part (Blotato `mediaType: "story"`, one video each), each confirmed live before the next. Neither Blotato nor the Instagram and Facebook APIs split a long video themselves. LinkedIn, X, YouTube and TikTok have no Story format in their posting APIs.
4. **AI labels, per platform.** TikTok: set `--ai-generated` when the video has realistic AI images, audio or video (an AI narrator counts). Instagram and Facebook: label photorealistic generated video or realistic AI audio. YouTube: label only realistic content a viewer could take as real. A clearly animated motion design video does not need it. Detail and sources: the policy section of the rules page.

## Connected Accounts

| Platform | Account ID | Identity | Status |
|---|---:|---|---|
| YouTube | <YOUTUBE_ACCOUNT_ID> | the owner | Connected |
| TikTok | <TIKTOK_ACCOUNT_ID> | <handle> | Connected |
| LinkedIn | <LINKEDIN_ACCOUNT_ID> | the owner | Connected |
| Facebook | <FACEBOOK_ACCOUNT_ID> | the owner | Connected, page required |
| X/Twitter | <X_ACCOUNT_ID> | <handle> | Connected |
| Instagram | n/a | n/a | Not connected |

## Facebook Pages

Record your approved Facebook pages and IDs here before posting.

| Page | Page ID |
|---|---:|
| YourCompany Page | <FACEBOOK_PAGE_ID> |









## Workflow

### Step 1: Confirm Asset

Verify the video file is already hosted at a public URL. Blotato expects `--media` to be a public video URL. Google Drive links must be shared so anyone with the link can view, then converted to direct download format:

```bash
https://drive.google.com/uc?export=download&id=FILE_ID
```

### Step 2: Select Platforms

Use these defaults:

| Platform | Default |
|---|---|
| YouTube | Unlisted, no subscriber notification |
| TikTok | Public, comments enabled, AI-generated flag set when applicable |
| LinkedIn | the owner personal profile |
| Facebook | No default. Require page selection |
| Instagram | Blocked until connected in Blotato |

### Step 3: Dry Run Payloads

Use the Blotato API wrapper:

```bash
python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py \
  --dry-run \
  --platform youtube \
  --text "Short description for the test video" \
  --title "Unlisted Test Video" \
  --media "https://public-url/video.mp4" \
  --privacy unlisted \
  --no-notify-subscribers
```

TikTok dry run:

```bash
python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py \
  --dry-run \
  --platform tiktok \
  --text "Short caption" \
  --media "https://public-url/video.mp4" \
  --ai-generated
```

LinkedIn dry run:

```bash
python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py \
  --dry-run \
  --platform linkedin \
  --text "Short caption" \
  --media "https://public-url/video.mp4"
```

Facebook dry run:

```bash
python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py \
  --dry-run \
  --platform facebook \
  --page "YourCompany Page" \
  --text "Short caption" \
  --media "https://public-url/video.mp4"
```

### Step 4: Review Gate

Print the full payload and ask the owner to approve the exact action. Do not publish unless they give a fresh explicit post command in the same session.

### Step 5: Real Post After Approval

Remove `--dry-run` only after approval. For YouTube tests, keep `--privacy unlisted --no-notify-subscribers`.

### Step 6: Verify

The Blotato wrapper polls for completion by default. Capture the resulting `publicUrl`, add it to the source task or content queue item, and update the task log.

## Current Launch Gate

Before full cross-posting, the owner still needs to:

1. Connect Instagram in Blotato at `https://my.blotato.com`.
2. Choose or create the Facebook page for video posts.
3. Approve the first YouTube unlisted test video.

[[Work]]


## Video Lab catalog (if configured)

If the owner enables Video Lab cataloging, record each new video when delivered. Use the approved storage location for the master (never git or public hosting), add a row in the Videos tab and prepare a catalog entry with the skill, model, tools, changes and session link, then publish the entry and post the video with its storage and catalog links to the designated channel only with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
