# Weekly Business Explainer (Photo Collage)

Standing directive: run explainer video creation every Sunday using Fable 5.2 for the script and video, with the photo collage theme.

Publishing is off until the owner turns it on. Until then, finish the video, run every gate below, and show it to the owner for a yes. A failed gate means no upload.

Cadence policy: a video goes live EVERY week (Sunday to Saturday). A held cut is never deferred to the next Sunday: it is fixed and published the same week, through the catch-up job below.

Keep `biz-explainer-weekly` off until the owner enables it. One run makes ONE new explainer video in both shapes. Upload the 16:9 cut and thumbnail publicly to the owner's chosen YouTube channel only after the owner approves the exact package. Post the live link only to an owner-approved thread.

## Schedule and wiring

- If using macOS, LaunchAgent `com.harness.biz-explainer-weekly` runs through `x_System/Assistant/scripts/run-cron.sh`. Use the owner's chosen schedule and time zone.
- If using the bundled Claude configuration, Claude Fable 5.2 (`claude-fable-5-2`) writes the script and builds the video. The plist sets `PIN_AGENT=claude`, `AGENT_CLAUDE_MODEL=claude-fable-5-2` and `AGENT_CLAUDE_MODEL_STRICT=1`, so the job never falls back to another model. If Fable 5.2 is out of quota, the run fails.
- Send results and failures only to destinations approved by the owner. If using Discord, configure the explainer thread and the `#errors` destination used by `run-cron.sh`.
- End-asset check: `x_System/Assistant/scripts/job-verify.d/biz-explainer-weekly` looks for a post starting `WEEKLY EXPLAINER` in the configured thread since the scheduled Sunday run.
- Background tasks are off in cron runs. Run long commands (voice, art, render, gates) in the foreground with a long Bash timeout (the plist allows up to 2 hours per command).

## Fixed choices (do not reopen them in a run)

| Choice | Value | Source |
|---|---|---|
| Look | Photo Collage: recipe `biz-explainer-photo-collage`, theme `site-b-collage` | Bundled recipe |
| Brand | Colours, type and logo end card from the selected brand guide | `biz-explainer-motion-design.md` |
| Script | Straight explainer, definition first, real terms, grade 6 to 8 | `../reference/explainer-script-formula.md` |
| Opening order | The standard for every explainer: intro (definition, then why it is useful), social proof (two or three real, sourced facts, never a search count), then the explanation | Explainer script formula |
| Voice | One take using the owner's chosen voice and provider, such as ElevenLabs | `videos/biz-daily-ccc2/src/vo.json` |
| Music | Match the track to the topic's mood and follow the owner's reuse preferences: `videos/biz-daily-shared/music/pick_music.py` | Music selection settings |
| Shapes | 16:9 and a native 9:16, every run | `video-lab-catalog.md` "Both aspects every run" |
| Reference build | The reference collage cut: `videos/biz-daily-ccc2-collage`, scenes `videos/biz-daily-shared/motion_scenes_ccc2_collage.py`, shared parts `ccc2_common.py` | Bundled example |
| Publish | Only with the owner's approval of the exact package, publish the 16:9 cut publicly on the selected channel in Education (27) through `_contracts/scripts/publish_biz_explainer.py`, retaining the duplicate and live checks. The 9:16 cut is not uploaded. The bundled pipeline sets neither a playlist nor an end screen, and the YouTube API cannot set end screens. | Owner approval required |
| Thumbnail | Explainer collage template v2 (example A uses one person on a purple ground, 5 words at most, YouTube thumbnail best practices), `channels/youtube/thumbnails/site-b/scripts/gen_explainer_thumb.py` | Thumbnail template |

## Steps

0. **Start.** Run `x_System/Scripts/safe-pull.sh`. Read, in full: this file, `biz-explainer-motion-design.md`, `../reference/explainer-script-formula.md`, `videos/biz-daily-shared/motion-kit/README.md` ("Photo and desk looks"), `video-lab-catalog.md`, and the "Explainer thumbnail" section of `x_System/Skills/marketing/channels/youtube/thumbnails/site-b/SKILL.md`.

1. **Pick the topic.** Open `../reference/biz-explainer-topic-queue.json`.
   - **This week first.** If no entry has a `published_at` inside this week and the newest `done` entry is held (`youtube` starts with `blocked`, no `youtube_id`), resume THAT topic before anything else: fix every finding its note names (shared kit first, then the scene file), rebuild, run the vision judge on the source, re-render the 16:9, run the gates and publish only with the owner's approval of the exact package (steps 8 to 14). Do not start a new topic in the same week a held one is still unpublished.
   - If a `done` entry has `"needs_9x16": true`, first re-render only that topic's 9:16 cut (fix its named finding, gate it, replace the file and update its records only in owner-approved destinations, then clear the flag). Never upload again for that topic. Then go on to new work.
   - If an entry has `"status": "in_progress"`, resume it (reuse its script, voice, art and projects; do not start a new topic).
   - Otherwise take the first `"queued"` entry.
   - If none is queued, choose a new one and add it: rotate concept, book, framework. Pick a topic a small business owner, finance lead, operations lead or compliance lead searches for. Check search demand with the Ahrefs client (`keywords-explorer/overview`). Never repeat a `done` topic.
   - Set it to `in_progress` with today's date and a short slug, and commit that change before the long work.

2. **Research.** List every fact the script uses, each with a primary or reputable source link. No invented numbers. A made-up worked example is allowed when the script says it is an example. Find two or three social proof facts for the opening (the official body or standard that includes the topic, a named survey number that shows the problem is common, a well known user) and open each source page to confirm the exact wording and number before it goes in the script. No proof found means no numbers, never a made-up one. Never use a search count or search volume as proof, spoken or on screen; Ahrefs numbers only pick the title and tags.

3. **Write the script, then review it.** Follow the straight explainer formula with the standard opening order: a quick intro (the definition in the first 15 seconds, then why it is useful), then social proof (real, sourced, the source named aloud), then the explanation. The definition comes again word for word as the recap, the map of parts, one everyday example on one timeline, the official term after the plain idea, no question openers, 300 to 440 words. Then do a separate review pass on your own draft: accuracy against sources, one story instead of several, every number shown before it is used, the recap matching the definition. Rewrite from the review.

4. **Cold-read test.** A fresh subagent with no context reads only the script as a 14-year-old and answers "What is X?" in one sentence and "Why should I care?". It passes only when the first answer matches the definition and the second names the social proof. Fix what confused it. Keep its answer for the report.

5. **Voice and music.** New project `videos/biz-daily-<slug>` with `src/vo.json` (copy the shape of `videos/biz-daily-ccc2/src/vo.json`). Make the take with `python3 videos/yourco-bakeoff-shared/tts.py videos/biz-daily-<slug>` (one take with word timings; `make_vo.py` only wrote the first three scripts). Count the words before the voice call: over 440 means trim first. If the audio gate reports a click, smooth it in the voice file (see the kit README for the smoothing step) and rebuild.
   - **Music: a new track every video.** Run `python3 videos/biz-daily-shared/music/pick_music.py pick <slug> --mood <mood>` with the topic's `mood` from the queue (pick one that fits the story if the entry has none, and never the same mood as last week's video). It returns a track no explainer has used, or makes a new original one with ElevenLabs Music when the pool has none for that mood, and writes the ledger. Never use shared music beds from other video series, never pass an old track by hand, and never reuse a track from the ledger. If it fails (no ElevenLabs credits, a rejected track), stop and report it to `#errors`; do not fall back to an old track.
   - Pass the printed path as the third argument of `videos/biz-daily-shared/run.sh`, or build the bed the same way by hand. Bring the voice to about -16 LUFS. The loudness step is required.
   - Commit `music-ledger.json` and `music-pool.json` with the run. The audio files stay in `x_System/Attachments/biz-explainer-music/`.

6. **Art.** One generated image per element, never one board per scene. Copy and adapt the collage part of `videos/biz-daily-shared/collage-tools/ccc2_artgen.py` (black and white documentary photos full frame, single objects on chroma green, no text in any image) and `ccc2_artprep.py` (torn prints, cut-outs, paper ground for both shapes). Files go in `x_System/Attachments/biz-daily-<slug>-art/collage/`, raw files in `raw/`. Never in git. Budget: at most 30 generated images per run.

7. **Scenes.** Write `videos/biz-daily-shared/motion_scenes_<slug>_collage.py` from the reference collage scenes. Every picture enters on its own word. Carry one running device across the part scenes when the topic has one (for example, a running day ruler across a timeline). Build both projects with `build_motion.py <slug> <aspect> <out> <src> --theme site-b-collage`.

8. **Check before render.** Seek contact sheets (`collage-tools/ccc2_shots.py` shows how), then the source gates (`collage-tools/ccc2_quickgates.sh`). Fix every finding.

9. **Render and gate.** Render both shapes locally with `RENDER_FLEET=0` through `render_lock.py`, then `final_delivery_gate.py` on each (`collage-tools/ccc2_render.sh` shows the exact calls). Masters go under the path from `x_System/Scripts/video_work_path.py master biz-daily-<slug>`. Keep fixing while the run has time: up to four fix-and-render rounds for the 16:9 (it is the one that publishes), and run the source vision judge before each render so a round is not spent on a finding the source already shows. A 16:9 cut that still fails is delivered as a draft with its findings named, and the catch-up job retries at its next scheduled run if enabled. Prioritize a same-week fix and report only confirmed retry times.

10. **Thumbnail.** Follow the "Explainer thumbnail" section of the site-b thumbnail skill. Use the owner's selected thumbnail style. Example A uses one person on a purple ground. Generate ONE subject through the image skill: a black and white photo of one person from this video's story, looking at the viewer with a clear expression and holding the one object that tells the story, on a chroma green ground. For example A, build with `gen_explainer_thumb.py --lines ... --subject ... --kind person --bg purple --out ... --preview ...`. Three things only on the thumbnail: the subject, the topic name (5 words at most) and the logo. No tags, numbers or second picture. View the preview sheet and confirm the words read at 168 px. Save both files in `x_System/Attachments/site-b-explainer-thumbnails/`.

11. **YouTube text.** Write `title.txt`, `description.txt` and `tags.txt` in `videos/biz-daily-<slug>/youtube/`, in the same shape as the reference explainer video:
   - **Title:** from keyword research. If using Ahrefs, query its client (`keywords-explorer/overview` and `matching-terms`) first. Lead with the term people search, for example "<Concept> Explained: Formula and Example". Keep the title to 70 characters or fewer and vary the opening word from last week.
   - **Description:** the opening definition line, a short "what this shows" paragraph on the story, why it matters, a "What the video covers" list with the official terms, a note when the worked example is made up, a "Who it is for" line, chapters from the real scene times starting at 0:00, then the owner's chosen channel links and three hashtags. Write in a clear, third-person educational voice focused on the topic.
   - **Tags:** the main keyword, its search variants, the official terms, then the selected brand name if relevant. Comma separated, under 500 characters.

12. **Publish to YouTube.** Run in the foreground:
   `python3 x_System/Skills/marketing/create/video/_contracts/scripts/publish_biz_explainer.py --slug <slug> --topic "<topic>" --master <16x9 master> --thumbnail <1280x720 thumbnail> --meta-dir videos/biz-daily-<slug>/youtube --project videos/biz-daily-<slug>`
   - It runs every gate before the upload: files, the final delivery gate receipt (pass, and the md5 matches this exact file, which covers broken images, the vision review, flicker and scene changes, transitions and audio), thumbnail spec (1280x720, under 2 MB), text limits and no em dash, the brand voice check on the YouTube text and the on-screen words, a music track no other video used, and no video with the same title already on the channel.
   - Any failed gate: it uploads nothing, reports the reason only to owner-approved destinations, and exits 2. Do not retry around a gate or loosen it. Fix the cause only inside the two fix-and-render rounds of step 9, re-run the delivery gate, then run this step again. A cut still failing is not published: deliver it as a draft (step 13) with the failing gate named, a reminder that publication requires passing every gate and the owner's approval, and the next retry time if scheduled.
   - Run the publisher only after all gates pass and the owner approves the exact package. It uploads once, Public, checks the live video (public status, watch page 200, oEmbed author matching the approved channel, thumbnail 200) and saves two signed-out screenshots (the watch page and the channel Videos tab) to `x_System/Attachments/site-b-explainer-thumbnails/`. Exit 3 means it uploaded but the live check failed: never upload again; report it.
   - Upload hardening: `yt_publish.py` refuses a file that fails its preflight (H.264 or HEVC video, AAC audio, MP4 or MOV, moov before mdat, non-zero duration), resumes every transient chunk failure (408, 429, 5xx, dropped connection) from the byte count the server reports, and only accepts the server's own final 200. The publish step then waits up to 45 minutes for processing to succeed and exits 3 if it does not. Never post "live" before processing succeeded and the watch page plays.
   - Stuck copy: if the API shows a same-title copy stuck in processing (not succeeded, zero length, over 3 hours), use `--replace-stuck <id>` only with the owner's approval of the replacement upload and after the cut passes all gates. Keep automatic replacement by `yt_stuck_watch.py` off unless the owner enables it. Require approval for each replacement, allow only one per stuck id and report it once. Removing the stuck copy is a live-asset deletion and needs the owner's code through the live page gate.
   - Never run the upload a second time for the same topic, except the one `--replace-stuck` re-upload above. The duplicate gate blocks it, and the queue entry records the video id.

13. **Deliver.** Follow `video-lab-catalog.md` for both cuts: Use only owner-approved destinations. If configured, save to the selected Drive folder, update the Videos tab and Video Lab entry with the YouTube link when available, and deliver the Discord copies. If the owner has approved thread delivery, post ONE message in the configured explainer thread whose first line starts with `WEEKLY EXPLAINER:` and the topic. It carries: the live YouTube link and both live-page screenshots if published, or the failed gate or pending approval if unpublished, both video files, the thumbnail image, the opening definition line, the music track and its mood (one line, for example "Music: new warm, hopeful acoustic track"), the cold-read answer, the QA result for each shape, the Drive links, the Video Lab link, and "Rate 1 to 5." If using Discord, follow the owner's reply rules in CLAUDE.md, if present.

14. **Close.** Set the topic to `done` in the queue with the date, the YouTube video id and link and `published_at` (ISO time in local time, the catch-up job reads it) (or `"youtube": "blocked: <gate>"` and no `published_at`), the Drive ids and the Discord message link. Add a `## [biz-explainer-weekly] h:mm AM/PM - <topic>` entry to today's daily log. Commit with the `[biz-explainer-weekly]` tag, run `safe-pull.sh`, push, and confirm the remote has the commit.

## Hard limits

- **A video is ready every week.** A failed gate holds the upload, never the week: fix and publish the held cut the same week. Never tell the owner a fix waits for the next Sunday.

A published YouTube video can never be changed, so a failed gate always means no upload, never a publish with a caveat. Never upload the 9:16 cut, never change or delete an existing channel video.
- No spend beyond the normal image and voice calls. No paid add-ons.
- No video or audio file under `x_System/Attachments/` and no binary in git.
- Follow the selected brand guide's punctuation rules.
- For an educational channel, keep the focus on the topic and omit product promotions.

## Scene changes (shared kit fix)

The shared kit's `site-b-collage` theme sets `scene_change: iris-whole`. Use `enter=dict(type="iris", x=.., y=..)` with the point on a picture of the outgoing scene. Labels lift off, a circle with a green ring opens from that point, the new scene's pictures are already down and its labels stamp in behind the circle. Check flicker in the 16:9 cut. Details and additional guidance (open every scene with two focal points, no empty beats, title type on a named book, 9:16 captions by sentence) are in the kit README, "Scene changes for the photo looks". Use the updated reference scripts in `collage-tools/` rather than the older baseline scripts. Run the vision judge on the built project before rendering (`polish_vision.py <project> --out-dir .. --json-out ..`): it reads the source, takes about 5 minutes, and saves a render round. If you use iCloud and the attachments folder hangs on read, set `POLISH_REF_DIR` to a local folder and never list an attachments folder.

## Known open issue (kept for history)

The vision and flicker gates read the collage scene changes as fades, and a few labels build slowly. Early collage cuts failed on those two gates only. Because automated publishing is live, these two gates block the YouTube upload. So fix the scene changes in the shared kit FIRST, in step 9 round one, before spending the second round on anything else, and record what changed in the kit README. A clean kit fix also clears every later week.

## Opening order rebuild (reference pattern)

A reference cut was rebuilt to use the intro, social proof, then explanation opening order (stored as the v2 reference voice project, scenes, and collage tools). It is the reference for the opening order. What it changed in the kit: the circle reveal's green ring now fades out before the circle reaches the frame edge (the first cut failed the rendered frame check on a sliver of it), and the definition board has its chart in the lower half with the first row filled at frame 0. A long spoken paragraph can be split into two scenes after the voice take by splitting its segment in `timing.json` and `src/vo.json` (for example, splitting a social-proof block into two scenes).

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `biz-explainer-weekly` (`routine_type: goal_driven`).

- **Outcome:** Prepare one QA-verified weekly Photo Collage business explainer for the chosen YouTube channel. Publish only with the owner's approval. **Owner role:** The owner or their designated video lead, if any. **Primary measure:** Weekly YouTube publish completion rate and 28-day organic views and click-through rate per explainer. **Review horizon:** 28 days. **Harm if stalled:** The selected channel may lose upload consistency and search visibility.
- **Move:** Pick the next queued topic, produce the 16:9 Photo Collage video and thumbnail, pass every visual and audio gate, publish via publish_biz_explainer.py only when all gates pass and the owner approves the exact package, and update the configured trackers.
- **Experiment:** When testing thumbnail layout, hook pacing, or title framing with uncertain CTR lift, log one bounded experiment in x_System/Skills/marketing/websites/site-b/state/experiments.jsonl (never bypass publish gates or alter published YouTube videos). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read x_System/Skills/marketing/websites/site-b/state/active-agent-learning.jsonl and, if using Discord, replies in the configured explainer thread since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Inspect topic queues, YouTube analytics, Search Console queries, and video QA logs across up to 3 rounds to select the strongest weekly topic.
- **Output:** Post the verified result starting with WEEKLY EXPLAINER and live links to the owner's channel; on gate failure withhold upload and alert #errors.
