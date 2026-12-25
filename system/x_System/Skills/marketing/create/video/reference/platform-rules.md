# Video platform rules

One page for the rules of every place we post video. The numbers a script can check live in `_contracts/platform-rules.json`. The checker is `_contracts/scripts/platform_fit_qa.py`. This page holds the sources, the policy rules a script cannot check, and the plan to bring the skills in line.

Goal: know the rules of all the video platforms and make our videos according to those rules.

Trigger: some videos were over the relay's file limit, too long for X as the posting task reads it, and too long for an Instagram Story. Decision: skip any platforms that don't work.

Decision: Stories are fine if they spill over multiple videos, and ideally we do it without rendering a new version.

Last verified: 2026-11-21. Re-read every source below every 90 days, or sooner when a post is refused.

## Where our videos go

The weekly YourCompany posting task sends each video to seven places through Blotato, the posting relay:

| Destination | Cut | Longest | Largest file | Source |
|---|---|---|---|---|
| LinkedIn | 16:9 | 30 minutes | 500 MB | [LinkedIn Videos API](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/videos-api) |
| X | 16:9 | 20 minutes on a standard account | 8 GB | [X media best practices](https://docs.x.com/x-api/media/quickstart/best-practices) |
| YouTube | 16:9 | 15 minutes unverified, 12 hours verified | 256 GB | [YouTube length limits](https://support.google.com/youtube/answer/71673) |
| TikTok | 9:16 | 3 minutes for every account, 10 minutes for some | 4 GB | [TikTok media transfer guide](https://developers.tiktok.com/doc/content-posting-api-media-transfer-guide) |
| Instagram Reel | 9:16 | 15 minutes | 300 MB | [Instagram media reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) |
| Instagram Story | 9:16 | 60 seconds | 100 MB | [Instagram media reference](https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media) |
| Facebook Reel | 9:16 | 90 seconds per Meta, 4 hours per the relay | 512 MB through the relay | [Facebook Reels publishing](https://developers.facebook.com/docs/video-api/guides/reels-publishing) |

The relay adds its own limit on top of every row ([Blotato media requirements](https://help.blotato.com/api/media)):

- Starter plan: no file over 400 MB. Creator and Agency plans: 1 GB.
- The relay converts a video only when it runs 120 seconds or less. A longer video must already meet the platform's rules.
- Use MP4 with H.264 video and AAC audio.

## What this means for our renders

1. **One master, born platform-safe.** The studio render writes 1080p at 60 frames a second and about 30,000 kbps. Every kit's finalize step already re-writes that raw render once for loudness. That same step encodes the video with `_contracts/scripts/platform_master_args.py`: 9,000 kbps, or lower when the length needs it to stay under 300 MB (9:16) or 400 MB (16:9), with a keyframe every 2 seconds. There is no second "social" render.
2. **Length never forces a new cut.** A platform the video is too long for is skipped. Stories are the exception: they spill over parts.
3. **Stories spill over parts, losslessly.** Instagram and Facebook Stories take 3 to 60 seconds per video. Neither API splits a longer video, and Blotato takes one video per Story and never segments ([Blotato Stories](https://help.blotato.com/social-accounts-and-platform-faqs/facebook/stories.md), [Blotato conversion](https://help.blotato.com/api-and-mcp-concepts/media-uploads-and-conversion.md)). The Instagram app splits only manual uploads. So `_contracts/scripts/story_split.py` cuts the master at posting time with stream copy (no re-encode), at keyframes inside narration pauses, and writes a manifest. The parts go out in order. Check for clean seams and decode errors. LinkedIn, X, YouTube and TikTok have no Story format in their posting APIs, so nothing else splits.
4. **Length budget.** A guide for scripts, not a gate: 3 minutes or less reaches TikTok on every account and keeps a 9:16 cut a YouTube Short. 2 minutes 20 seconds or less reaches X as the relay lists it today. 90 seconds or less sits inside Meta's stated Facebook Reel limit. Stories no longer set a budget.
5. **X is an open point.** X's own page says a standard account can do 20 minutes and 8 GB. The relay's page still lists 140 seconds and 512 MB with an unexplained asterisk. Until a test settles it, the checker treats 140 seconds as the working limit and says so.
6. **Facebook is an open point.** Meta's Reels page says 3 to 90 seconds. The relay's page says 3 seconds to 4 hours. The checker warns above 90 seconds and does not skip.
7. **Old masters.** If an older master exceeds a platform's file-size limit, it gets one pass through the finalize encode (same video, same length, a few minutes, no new render). Otherwise the platform is skipped.

## Encoding rules shared by every platform

Export every social copy as: MP4, H.264 High profile, yuv420p, progressive, closed GOP, 60 frames a second or less, AAC-LC stereo at 48 kHz, with the moov atom at the front (faststart). These are the common subset of the X, Instagram, YouTube and TikTok pages above.

Platform notes:

- **X:** aspect between 1:3 and 3:1. A standard account plays back at 720p. Only subscribed accounts get 1080p.
- **Instagram:** at most 1,920 pixels wide, 23 to 60 frames a second, audio 128 kbps. Reel cover: JPEG, 8 MB, 9:16.
- **Facebook Reel:** 9:16, 1080 x 1920 recommended, 540 x 960 minimum, 24 to 60 frames a second.
- **TikTok:** 360 to 4,096 pixels on each side, 23 to 60 frames a second.
- **YouTube thumbnail:** 16:9 for videos and 9:16 for Shorts, at least 640 pixels wide, JPG or PNG, 2 MB from mobile and 50 MB from desktop ([YouTube thumbnails](https://support.google.com/youtube/answer/72431)).

## Policy rules a script cannot check

**AI labels.** Our studio videos are animated motion design with an AI voice and some generated images.

- **YouTube** requires the "AI use" disclosure for realistic content: a real person made to say or do something, altered footage of a real event or place, or a realistic scene that did not happen. It does not require it for clearly animated or unrealistic content, or for AI help with scripts, thumbnails, titles and captions ([YouTube AI disclosure](https://support.google.com/youtube/answer/14328491)).
- **TikTok** says creators must label AI content that contains realistic images, audio or video ([TikTok AI-generated content](https://support.tiktok.com/en/using-tiktok/creating-videos/ai-generated-content)). Our posting skill already sets the AI flag on TikTok.
- **Meta** requires a label on organic posts with photorealistic video or realistic-sounding audio that was digitally created or altered, and can penalise repeat misses ([Meta's approach to labeling AI content](https://about.fb.com/news/2024/04/metas-approach-to-labeling-ai-generated-content-and-manipulated-media/)). The Instagram publishing API has an `is_ai_generated` field.
- **Reading for us:** an AI narrator is realistic-sounding audio. A video with photoreal generated people or places (ads, case study images) needs the label on TikTok and Meta, and on YouTube when a viewer could take the scene as real. A flat motion-design video does not need YouTube's label. This is our reading of the pages, not a ruling from the platforms.

**Music and copyright.**

- A YouTube Short longer than 1 minute with any copyright claim is blocked worldwide ([three-minute Shorts](https://support.google.com/youtube/answer/15424877)).
- Use only music we hold a licence for.

**Quoting people.** A customer's words appear only as verbatim quote cards. This is already a rule in the video skill.

## Not verified yet

Treat these sources as unverified. Nothing in the JSON relies on them.

- Meta's ad specifications for Reels, Stories and Feed: file limits, and the text-free zones. One Meta page says to keep the top 14% (250 pixels) and bottom 20% (340 pixels) of a Stories ad clear. Our 9:16 safe zone keeps 172 pixels clear at the top, so it is smaller than that.
- TikTok's and YouTube's official 9:16 safe zones. The values in `_contracts/vertical-safe-zones.json` carry no source link.
- LinkedIn's rules on AI labels.
- Which music a business account can use on TikTok and Instagram.
- X's rules on synthetic media.
- Vimeo, Loom, Slack and Microsoft Teams upload limits. None is a posting target today. Loom's help page lists 4 GB.
- HubSpot email: the email shows a thumbnail that links to the video, so no video file rule applies.

## Plan to update the skills

Split Stories into parts without a new render.



1. `_contracts/platform-rules.json`: one rules file, with a source link on every destination.
2. `_contracts/scripts/platform_fit_qa.py`: the checker.
3. This page.



4. **Platform-safe master, no social copy.** `platform_master_args.py` plus the finalize scripts of every video kit now encode the one master to fit. This replaces the old step 1 (a second "social copy" per render).
5. **Lossless Story split.** `story_split.py`, and the checker now prints SPLIT (parts needed) instead of SKIP for a long Story. This replaces the old step 4 rule that over 60 seconds loses the Story.
6. **Length budget** above is a guide for writers, with no Story limit.
7. **Stale skills.** The LinkedIn, X, YouTube, Shorts, Reels and TikTok skills under `formats/editing-router/` now point to the rules file instead of their own numbers.
8. **Posting skills.** `channels/social/blotato-post` and `utilities/api/blotato-api` carry the check, skip, Story split and AI label steps.

Still to do:

9. **Checker in the delivery gate.** Wire `platform_fit_qa.py` into `final_delivery_gate.py` as report-only, then list where each video goes and where it is skipped in every delivery report and Video Lab entry.
10. **Other kits.** The listicle, Remotion, wedding and skill-test kits still copy the raw video. Move them to `platform_master_args.py` the next time each one is touched.
11. **Safe zones with sources.** Read the official 9:16 safe-zone pages for Meta, TikTok and YouTube, then update `_contracts/vertical-safe-zones.json` with a source per value.
12. **Quarterly re-check.** The checker prints a notice when the rules are over 90 days old. Add the re-read to the weekly feature video sweep.
13. **The weekly social task.** It needs the Story split and the skip list. The X and Facebook Reel limits need one test each to settle.
