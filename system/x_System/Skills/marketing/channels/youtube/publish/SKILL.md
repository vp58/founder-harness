# youtube-publish (channel-aware YouTube publishing orchestrator)

Orchestrates recording-to-publish for configured YouTube channels (such as YourCompany
and site-b). It does NOT reimplement upload, thumbnail generation, or
keyword research. It wires the existing pieces together behind one entrypoint and
adds a per-channel registry, an SEO title module with automatic keyword-source
fallback, branded descriptions, channel-routed thumbnails, and a mandatory QA
preview gate in Slack before any live publish.

user-invocable=true.

## Decisions applied

- Keyword tool: Ahrefs PRIMARY with DataForSEO automatic FALLBACK. Ahrefs is
  preferred; on over-quota or any Ahrefs error the title module falls back to
  DataForSEO automatically and logs which source was used. If an Ahrefs
  workspace hits its monthly cap, DataForSEO (or a
  topic-derived title) takes over automatically. After quota resets, Ahrefs
  becomes primary again with no code change.
- QA preview: posted to the relevant brand Slack channel (`qa_slack_channel` in
  the registry). Use the owner's chosen private review channel
  if configured. Posting requires the owner's approval. The channel is
  configurable per brand in `scripts/channels.json`.
- Skill location: a NEW orchestrator skill (`marketing/channels/youtube/publish`) over
  bloating `marketing/channels/youtube/api`. (decision #4, approved.)
- Playlists: intentionally SKIPPED. No playlist handling anywhere.
- Publish default (not explicitly chosen by the owner, so the recommended safe default
  from the plan is applied): upload PRIVATE (`default_privacy` in the registry), or
  scheduled via `--publish-at` which yt_publish.py flips to private + publishAt.
  Never auto-public. Override per run with `--privacy unlisted|public` or
  `--publish-at`.

## Files

```
marketing/channels/youtube/publish/
  SKILL.md
  scripts/
    channels.json        channel registry (YourCompany + site-b)
    keyword_title.py      SEO title: Ahrefs primary -> DataForSEO fallback -> topic
    description.py        per-channel branded description (hook/summary/chapters/CTA/hashtags)
    thumbnail.py          route to the brand thumbnail skill, finish to 1280x720
    publish_video.py      orchestrator entrypoint (preview + publish modes)
```

## Channel registry (scripts/channels.json)

One entry per brand. Fields: `label`, `channel_id` (YouTube), `refresh_secret`
(Keychain name for the OAuth refresh token, read by yt_publish.py via
x_System/Scripts/get-secret.sh), `category_id`, `default_tags`, `default_privacy`,
`thumbnail_skill` (yourcompany | site-b), `qa_slack_channel`, `tone`,
`cta_lines`, `hashtags`. No playlist field by design.

- YourCompany: channel <yourcompany-channel-id>, token `youtube-refresh-token-yourcompany`,
  category 28 (Science & Tech), thumbnail skill yourcompany.
- site-b: channel <site-b-channel-id>, token
  `youtube-refresh-token-site-b`, category 27 (Education), thumbnail skill
  site-b.

To point a brand at a real video QA channel, edit `qa_slack_channel` in this file.

## Keyword / title module (scripts/keyword_title.py)

**Exception, the YourProduct Everywhere use case videos.** Their title is always `YourProduct - AI Agent for <who it is for>`, brand first, no keyword research. Rule and code check: `marketing/channels/youtube/automation/product-everywhere-daily`, section Titles. Every other video keeps the keyword-first method below.

Order: (1) Ahrefs keywords-explorer matching-terms via the shared cached client
(`utilities/api/ahrefs-api/scripts/ahrefs_client.py`), which fails fast on quota
with AhrefsQuotaError and avoids retrying on secondary keys. (2) On Ahrefs quota
or error, fall back to DataForSEO `keywords_for_keywords` via the marketing CLI
(`x_System/Skills/marketing/marketingskills/tools/clis/dataforseo.js`), with `DATAFORSEO_LOGIN` /
`DATAFORSEO_PASSWORD` resolved from Keychain (accounts `dataforseo-login` /
`dataforseo-password`) and never printed. (3) If both are unavailable, return a
clean topic-derived title with `keyword_source="none"` and notes, so the QA
preview shows no live keyword data backed the title.

Note: if the DataForSEO Keychain accounts are not set, then while
Ahrefs is over quota the module degrades to topic-derived titles. Add
`dataforseo-login` / `dataforseo-password` to Keychain (or wait for the Ahrefs
quota reset) to get live keyword-backed titles. No code change needed.

Output JSON: `{title, keyword_source, keywords[], notes}`. `--dry-run` reports
which path would win without burning any Ahrefs units.

## Description generator (scripts/description.py)

The generator implements the
2025/2026 YouTube description best-practice spec, not generic structure. Branded
and per-channel from `channels.json` (CTA lines, hashtags, tone, label, homepage);
per-video content comes from flags so it stays generalizable across YourCompany, site-b,
and any future channel.

The implemented spec:

1. First ~150 chars are the only above-the-fold / search-snippet text. The opening
   sentence is a compelling, keyword-front-loaded hook (the primary keyword leads
   sentence one), not a title-cap restatement. The builder hard-trims the hook to
   stay within 150 chars and QA-reports `first_150` + `hook_has_keyword`.
2. 300-500 word body of genuine context: why it matters, what the video covers,
   what is inside (benefits bullets), who it is for, how to use it, the benefit.
   QA-reports `word_count_body`. No keyword stuffing.
3. Title-keyword tie-in: pass `--primary-keyword` (defaults to `--topic`); it is
   the lead keyword in both the hook and the body, matching the chosen title.
4. Chapters: emitted ONLY if real timestamps are supplied via
   `--chapters "0:00 Intro;1:20 ..."` AND they pass YouTube's render rules (first
   chapter must be 00:00, at least 3 chapters, each at least 10s apart). If they
   fail, they are dropped with a reason and never faked. Chapters are never
   invented when none are supplied.
5. Hashtags: at most 3 DISPLAYED (only the first 3 render above the title), hard
   cap 15 total. Pulled per channel from the registry.
6. 3-7 links + clear CTA from the channel `cta_lines`.
7. No em dashes anywhere (hard guard).

Per-video flags: `--topic`, `--title`, `--primary-keyword`, `--audience`,
`--benefits` (semicolon list), `--summary`, `--body` (verbatim override),
`--chapters`. `--json` returns the description plus the QA fields
(`first_150`, `word_count_body`, `hook_has_keyword`, `chapters_emitted`,
`chapters_reason`, `hashtags_displayed`). `publish_video.py` passes these flags
through.

Sources backing the spec: sproutsocial.com/insights/youtube-descriptions,
influenceflow.io (2026 YouTube metadata and descriptions guide),
onewrk.com/youtube-seo-complete-guide-2025, instantviews.net/youtube-hashtags-guide.

## Thumbnail routing (scripts/thumbnail.py)

**No thumbnail maker comes with this package.** Make a 1280x720 picture yourself and pass it with `--thumbnail`. The scripts named below are the places to put your own.

Routes by `thumbnail_skill`: YourCompany -> `x_System/Skills/marketing/websites/yourcompany/youtube-thumbnail/scripts/gen_thumb.py`,
site-b -> `x_System/Skills/marketing/channels/youtube/thumbnails/site-b/scripts/gen_thumb.py`.
Both finish via the site-b `x_System/Skills/marketing/channels/youtube/thumbnails/site-b/scripts/to_youtube_thumb.sh` (1536x1024 -> true 1280x720 JPEG,
ffmpeg primary, no distortion). Overlay inputs: `--top` / `--bottom`; YourCompany uses
`--device` (workflow label), site-b uses `--binder` (binder label); or pass a
full `--prompt`. Asset P0: hard-fails on missing/zero-byte PNG or JPEG. The
gen_thumb scripts read their own image-gen keys; this module prints no secrets.

**site-b explainer videos:** If you use the business explainer template, skip style 1. Build its thumbnail with `x_System/Skills/marketing/channels/youtube/thumbnails/site-b/scripts/gen_explainer_thumb.py` (collage template v2: one subject, 5 words at most, checked on the small-size preview sheet; see "YouTube thumbnail best practices" in that skill) and pass it with `--thumbnail`. Write the description by hand for the topic (definition first, what the video covers, real chapters from the voice timing); the default product-template body does not fit an explainer.

## Orchestration entrypoint (scripts/publish_video.py)

Input: `--channel yourcompany|site-b --video <file> --topic "..."` plus optional
`--summary`, `--chapters`, thumbnail overlay flags, `--privacy`, `--publish-at`.
You may override any stage with `--title`, `--description-file`, `--thumbnail`.

Flow: SEO title -> branded description -> routed thumbnail -> assemble QA package
(title, description, thumbnail path, intended privacy/schedule, video file) ->
emit the QA preview (and the exact `x_System/Skills/utilities/api/slack-api/scripts/post_with_gate.py` command to post it to the
brand Slack channel for human approval) -> on approval, upload + set thumbnail via
`marketing/channels/youtube/api/scripts/yt_publish.py upload`.

Brand bookends (`--bookends`, site-b, default OFF): the site-b product-video
generation cron (`x_System/Skills/marketing/websites/site-b/product-refresh/scripts/daily_product_video.py`) adds the configured
slide-wipe intro and outro to every video it generates, so videos
from that pipeline are PRE-BOOKENDED. Only pass `--bookends` for a ONE-OFF site-b
video that did NOT go through the generation cron; it runs `x_System/Skills/utilities/notebooklm/scripts/add_bookends.sh` on the
video before upload using the clips in `channels.json` -> `site-b.bookends`. Never
pass it for a cron-generated video or it will be double-bookended.

Modes:
- `--mode preview` (default): builds everything and emits the QA package. Does NOT
  upload.
- `--dry-run`: resolves all stages, no thumbnail generation, no Ahrefs units, and
  runs yt_publish.py `--dry-run` (proves auth + request body, uploads nothing).
- `--mode publish --confirm-publish`: runs the real upload. Refuses without
  `--confirm-publish`. This step MUST only run after human QA approval in Slack.

The QA-preview-in-Slack step is the human gate. The actual publish is never
auto-fired; it requires the QA approval plus `--confirm-publish`. The Slack QA
post itself is staged as an Approve card (`request_approval.py --no-wait --send-operation slack_post`),
so the owner sees and approves it before the daemon sends it, never self-approved.

## What is intentionally NOT here

- Playlists: skipped by design.
- No new auth: both channels already have refresh tokens in Keychain.
- No reimplementation of upload, thumbnail gen, or keyword APIs; this orchestrates
  the existing skills.

## Validation status

Validate with a dry run of the keyword module (Ahrefs
primary, DataForSEO fallback path). Check that the fallback chain
works (Ahrefs quota fallback -> DataForSEO -> topic title), the
description renders for each configured channel, thumbnail routing works for those
channels, and the full orchestrator dry run resolves the intended channel and builds
a correct private-privacy upload request body via yt_publish.py --dry-run. NOTHING
was uploaded to a live channel and NO live QA preview was posted.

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

## AI-search citation standard

Every video we publish is also an answer an AI search engine may cite. Seven
fields decide whether it can be. The pipeline now fills all of them; this is the
standard, and `scripts/video_seo.py` builds the three that were missing.

1. **Transcript.** The transcript is the page the AI actually reads. Say the
   keyword as a question out loud inside the video and answer it in the same
   breath. For a generated explainer this means the keyword belongs in the
   briefing doc as a spoken question, not only in the metadata.
2. **File name.** The keyword goes in the `.mp4` name BEFORE upload. Neither
   YouTube nor Google documents this field and it costs nothing.
   `video_seo.py slug|rename` produces it. The pipeline was uploading
   `00001-final.mp4`; it now uploads
   `employee-onboarding-checklist-template.mp4`.
3. **Title.** Keyword first, hard cap 60 characters so it is never truncated in a
   search result or a citation. Enforced in the daily driver.
4. **Thumbnail.** Custom, always, 1280x720. Already enforced. Never overpromise:
   a watch-time drop stops YouTube recommending the video at all.
5. **Description.** Keyword in the first two lines, 300 to 500 words of real
   context, direct product link near the top. Already enforced by
   `description.py`.
6. **Chapters.** First stamp at 0:00, at least three chapters, each at least ten
   seconds apart, or YouTube renders none. `video_seo.py assets` derives them
   from the spoken transcript and emits NOTHING when the transcript cannot
   support valid ones. Chapters are never invented.
7. **Captions.** DECLINED, see below. YouTube's own auto-captions are left in
   place. We do not upload a caption track of our own.

### video_seo.py

Transcribes the finished render ONCE with local whisper.cpp (per
`utilities/transcribe/SKILL.md`: on device, no cloud speech API, no spend) and
emits the plain transcript, validated chapters, and the keyword file name. About
nine seconds for an eight minute video. The whisper SRT stays on disk as a local
intermediate for deriving chapter timestamps and is never uploaded anywhere.

```
python3 scripts/video_seo.py assets --video FINAL.mp4 --keyword "..." [--outdir DIR]
python3 scripts/video_seo.py slug   --keyword "..."
python3 scripts/video_seo.py rename --video FINAL.mp4 --keyword "..."
```

Wired into both live publish lanes: the daily product video driver and the
alternatives publisher. It is **best effort everywhere**: if transcription fails,
the video still publishes, just without chapters. A citation enhancement must
never become a publish blocker.

### Caption uploads: declined and closed

DECIDED, not outstanding. `captions.insert` needs the `youtube.force-ssl` scope,
which upload-only refresh tokens do not carry, so it would need a deliberate
user-assisted re-auth per channel, which we intentionally skip. Do not build it, do not
re-add `--captions`, do not call `captions.insert`, and never prompt for the
re-auth. YouTube's automatic captions still run on their side and are unaffected.

The private-insert-then-set-visibility dance in `yt_publish.py` existed ONLY to
attach a caption track before a video went public. With captions gone it was
removed, so an upload inserts straight at its requested privacy. The immutability
protection is unchanged: it comes from the post-insert privacy verification and
the P0 rule that a published video is never touched, not from that indirection.


## Video Lab catalog (P0)

If the owner enables the Video Lab catalog, record each new video at delivery using the configured storage and catalog. Keep the master out of git and page hosting. Include the skill, model, tools, changes and session link in the entry. Upload or post the video and links only to destinations approved by the owner. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.
