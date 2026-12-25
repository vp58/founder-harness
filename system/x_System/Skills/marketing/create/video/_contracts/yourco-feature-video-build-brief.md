# Weekly YourCompany feature video build brief

Used by `scripts/yourco_feature_video_sweep.py --make`. The sweep finds one feature and starts one unattended agent run with this brief plus the feature's source link. The agent builds, QAs, files and queues that one video, then exits.

## Hard limits (P0)

- Never send any email, Slack, Teams, Discord DM, YouTube or social post. Queuing in the email queue sheet is the only outbound-adjacent step. The only Discord post is the result report into the feature video the owner's channel through `discord-api/scripts/send_message.py`.
- No payments, no spend, no paid tier changes.
- Never change a live page's status, date, slug, categories or URL, never delete, trash, noindex or redirect it.
- Never commit a video, image or other binary to git. Renders go to `x_System/Attachments/`, then Google Drive.
- Follow approved brand copy for integration claims and do not name third-party middleware vendors unless explicitly approved.
- No em dashes anywhere.
- Never invent product facts. Every claim cites the announcement, the help center or a teammate post, recorded in the project's `CLAIMS.md`.

## The standard

Before writing a new cut, review your approved reference feature videos (around 50 to 60 s) and match their script, beats and pace. Follow your UI system (`videos/yourco-studio-shared/UI-SYSTEM.md`, if present) for how every app screen looks. At stake: a viewer who has never heard of the feature knows what it is in 3 seconds and how to use it in a minute.

| Beat | Voice | Screen |
|---|---|---|
| What it is | One sentence naming the feature and YourCompany, then one plain sentence explaining the term in it | Blue. Frame zero is complete: logo, the feature name as the headline (2 lines), and the feature itself drawn as a product object below it. The object then acts out the first sentence, and the headline changes to the plain explanation ("Markdown is plain text", "It starts its own runs") |
| Why it matters | "Until now, ..." as one fact, then "Now ..." | White. The old way under a plain headline ("No way to pause one"), then the same picture changed to the new way ("Now turn it off and on") |
| How it works | Two or three steps in the order you do them, using the words on the real buttons | One calm grey backdrop for every step, one white product sheet per step, the request as loose bubbles. Numbered headline ("1. Click Disable"), the one real product moment that proves the step, built to `UI-SYSTEM.md`: real product sizes, then one camera scale, the pointer or highlight landing on the spoken word. A result can get its own short headline ("New runs stop") |
| Where to get it | Who has it, in one sentence | Blue. The plan as the headline ("On all plans"), two tiles, and a "company.example" pill |
| Close | "Ask us about a free AI consultation today." | White. "Ask us about a free AI consultation", the logo, and a new black-and-white photo person for this feature on one or two flat shapes in at most two brand colours (`brandClose`, never a 3D or coloured object), shapes still moving on the last frame |

- **Length:** 45 to 65 seconds, 130 to 180 spoken words, 6 to 9 voice segments. The segment ids start with `what`, include `why` and `where`, and end with `cta`.
- **Headlines:** one at a time, aligned to the content edge (above one wide panel, or beside a tall one), about 5 words or fewer after the title slide, and each makes sense with the sound off.
- **One example** runs through the whole video (one page, one schedule), with plain made-up data. No named person, no customer, no story.
- **Motion:** each scene opens from a solid shape already on screen. No crossfades.
- **Voice:** your chosen narrator, one take. Keep one consistent voice across feature videos.
- **Title:** `<search term>: <feature name>`, for example "Team onboarding: assign a welcome checklist to each new hire".
- **Both shapes:** 16:9 and a native 9:16, each passing the full final check.

`scripts/feature_opener_qa.py` checks the opening, the beats, the closing line, the length and the title before any voice or render, and again at final QA.

## Steps

0. **Release gate.** The sweep hands you a feature only after `scripts/yourco_feature_judge.py` approved it (two independent samples plus an adversarial audit, on the evidence). If you were started by hand, or your research in step 2 finds new evidence (a caveat like "internal only", "one customer", "rolling out", "not live yet"), write a one-candidate JSON with that evidence and run `yourco_feature_judge.py --candidates <file>`. Build only on a `FEATURE` decision. Otherwise post one short skip line with the judge's reason to the thread, print `SKIP: not a new feature` and exit 0.
1. **Dedupe first.** Read the email queue sheet `GOOGLE_FILE_ID` (tab 1), the Videos tab and every `videos/yourco-feat-*/CLAIMS.md`. A project folder alone is not a video: check the Video Lab. If this feature already has a delivered video or a queue row, post nothing, print `SKIP: already built` and exit 0. A row whose Status is "Proposed" is a placeholder from an audit, not a queue row: it never makes you skip.
2. **Research the feature.** Read the source post and its thread in full, every screenshot and attachment, the YourCompany help center, and Teams. Linear `yourcompany` through `linear-api/scripts/linear_gql.sh` (the Keychain key reads that workspace; if a read fails, give the exact error).
2b. **Title from keyword research.** Before building, run the Ahrefs lookup in the Video titles section below (`ahrefs_client.py` `keywords-explorer/overview` and `matching-terms`, for your target country) on 5 to 10 buyer problem queries for this feature. Pick the best-fit query by volume, difficulty and fit, and lead the title with it. No brand unless the query is branded. Review your published video titles from the last 30 days and start with a word and shape none of them use. Use this one title everywhere: your video tracker and catalog (if you use them), both exported file names (`<title> - 16x9.mp4` and `<title> - 9x16.mp4`, with `:` written as ` -` and `?` dropped) and any distribution or email queue. Include the target query, monthly volume and KD in your delivery report. If Ahrefs fails, say so in the report and your error channel (if configured); never fall back to a template title.
3. **Build with the existing pattern.** Follow `x_System/Skills/marketing/create/video/SKILL.md` and the YourCompany feature video rules in it (studio kit, never `yourco-feature-basic`; the four beats What it is, Why it matters, How it works, Where to get it, from `reference/script-writing-system.md` section 7 "YourCompany feature videos: what, why, how, where"; a title slide on frame zero that names the feature; unique closing image in the video's own style; consistent closing CTA line from your brand guide; on-screen site text showing your company URL (e.g. "company.example")). Build to "The standard" above. Use the standard project file layout and scene order (16:9 and `-vertical` 9:16 twins, `CLAIMS.md`, `STORYBOARD.md`, `meta.json`), modeled on your closest approved reference cut. Open directly on the feature rather than on a problem story. Write the script and drawings new for this feature. Write the plain feature name from the source into `meta.json` as `"feature"` (example: `"feature": "Edit YourCompany pages with Markdown through the API"`).
3b. **Opening check before any voice or render.** Once the title slide and the first line are written, run `scripts/feature_opener_qa.py <project>`. It fails when either does not name the feature plainly, or when the script or title breaks the standard. Put the title in `meta.json` as `"title"` and the title slide as `"title_slide"` first. Rewrite and rerun until it passes; never generate the voiceover or render on a failing opening.
3c. **App screen check before any render.** Build every app screen with `videos/yourco-studio-shared/UI-SYSTEM.md`, look at stills of each one, then run `scripts/ui_hierarchy_qa.py <project>` on both shapes. It fails oversized app text, bold 700, an oversized headline or too many words. Fix by moving the camera or deleting, never by enlarging one item. It runs again at final QA.
   Read `reference/preferences.md` and `reference/script-writing-system.md`.
4. **QA.** Run the full video QA gate set the earlier `yourco-feat-*` builds ran, on both cuts. Fix and re-render up to 5 rounds. If it still fails, keep the best cut and mark it Failed with the exact failing gates. A QA failure does not block the queue step.
4b. **Held at final QA still posts.** When `final_delivery_gate.py` fails after the fix rounds (the opening check included), never stop silently and never write HOLD.md for it. Run steps 5 to 7 anyway: catalog both cuts with `add_video_lab_entry.py --allow-failed-qa`, mark the queue row notes "Held at final QA: <gate names>", attach both cuts in the step 7 post and open it with "Held at final QA:" plus each failing check named and what it means in plain words. The gate is not weakened: a held cut never goes to YouTube, Slack, email or any public surface until it passes or the owner clears it. Only a hard block with no override (for example `device_screens`) or a build that never rendered is a real hold; post one plain line saying what stopped it.
5. **Catalog.** Follow `_contracts/video-lab-catalog.md`: upload both cuts to Google Drive, add both rows to the Videos tab, append and deploy the Video Lab entry, and read each back.
6. **Queue.** First look for a "Proposed" row for this feature, by its UTM Campaign value and then its subject. If there is one, fill that same row in place, keep its Seq and Send Date, set Status to "Queued" and add no second row, even when your run note says there is no row yet. Otherwise append one row to the email queue sheet in the same column layout as the last existing row: the next free Wednesday send date after the last queued row, a subject and preheader written for this feature under the Plain writing rule below, the 16:9 Drive link in Video Link, the 9:16 link and the QA status in the notes. Read the row back.
6b. **Delivery receipt.** Write `videos/<project>/DELIVERY.json` with `{"status": "delivered|dropped", "catalog_title": "...", "note": "..."}` only once both cuts are in the Video Lab catalog, or once the owner drops the feature. Until that file or the catalog entry exists, the weekly sweep treats the build as unfinished and resumes it. For a hold, write `HOLD.md` with the blocker and no `DELIVERY.json`.
7. **Report.** Post one short scannable message to the owner's channel: feature name with its source link, QA result, Drive links, the queue row link (`...edit#gid=0&range=A<row>`), and "Nothing went to Slack, email or YouTube." Then commit and push your vault changes (no binaries, never stash) and log a `## [yourco-feature-video-sweep] h:mm AM/PM` entry in today's daily log.

## Plain writing rule for subjects, preheaders and scripts

Write email subjects, preheaders, and video scripts in plain, direct language (in the style of On Writing Well and Seth Godin): simple and clear, never vague verb phrases or clever metaphors.

Every email subject, preheader, on-screen headline and narration line names the feature in plain words and says what it does. The video's title slide and first spoken line follow the same rule: they name the feature, and nothing comes before them (`reference/script-writing-system.md` section 7). This rule and that framework agree; no older problem-first opener rule applies. No clever verb phrase, no metaphor, no slogan, no teaser. Short sentences, one fact each. Subject shape: plain verb phrase naming what you can do.

Bad, then good:
- "Know which policy counts" -> "Mark a workflow, form, page or file as Official"
- "See every workflow change before you publish" -> "Compare a workflow draft with the published version"
- "Updates to the YourCompany Slack App" -> "Complete tasks and add comments from the Slack app"
- "Find the runs that match" -> "Filter report runs by form field values"
- "Keep your API keys out of sight" -> "Store API keys as workflow secrets"
- "Build it once, add it anywhere" -> "Add one workflow's tasks to another workflow"
- Script: "YourCompany now keeps those keys safe. Meet workflow secrets." -> "Now you can store it as a workflow secret. A workflow secret is a key you store once. It is encrypted, and nobody can read it."
- Script: "every copy has drifted a little. YourCompany lets you keep just one." -> "Then they must update every copy by hand. Now you can add one workflow's tasks to another workflow."

- No repeated prefix such as "New:" across a batch. Vary the openings. Example: "Store API keys as workflow secrets", "Filter report runs by form field values", "Mark a workflow, form, page or file as Official".

### AI agent wording and icons
For agent-agnostic features, say "your AI agent" instead of naming a single vendor, and show the supported agent icons with YourProduct first.
- When a feature works with any connected AI agent, the narration and on-screen text say "your AI agent", never one vendor's name.
- Beside or under that line, show four icons in this order: YourProduct, Claude, Codex, Grok Bot. Copy `agentIcons()` from `videos/yourco-feat-page-markdown/src/template.html`. Files and sources: `videos/yourco-studio-shared/icons/ICONS.md`.
- A feature that exists only in one vendor's product (for example the ChatGPT plugin) still names that product.

### Video titles: keyword research first, evergreen, varied
Video titles must be SEO-driven, evergreen, and non-repetitive (never starting consecutive titles with the same word). Base every title on keyword research for how new buyers search, rather than defaulting to the brand name.
Video titles (YouTube, Video Lab, Videos tab, Drive file names) are not email subjects. Rules:
- **Keyword research decides the title, never a template.** For each video, pull real search data through the official Ahrefs client (`x_System/Skills/utilities/api/ahrefs-api/scripts/ahrefs_client.py`, `keywords-explorer/overview` and `matching-terms`, country us) for the problem-language a new buyer types ("document control", "task management in slack", "how to store api keys securely"). Pick the query with real volume, low difficulty and a true fit to the feature. No SerpApi, no scraping.
- **Lead with that query, and name the feature too.** The query goes at or near the start of the title, in the buyer's words. The rest of the title names the feature plainly, so a reader of the title alone knows what shipped. Example: "Edit SOPs with AI: Markdown in the YourCompany API". A title that matches the query but never names the feature (for example, "SOP management with AI, from draft to published page" for a Markdown API feature) fails. The query may be the feature name when the feature has search volume.
- **No "YourCompany" in the title** unless the target query itself is branded, or the feature name needs it to read plainly (an API or app feature, as in the example above). The brand only matches people who already know us. New customers search the problem. On YouTube the channel name already carries the brand.
- **One shape, different first words.** Every title is `<search term>: <feature name>`, as on the two standard cuts. The search term differs for every video, so no two titles start with the same word. This replaces the earlier rule to vary the shape.
- **Evergreen and plain:** no "New", no dates, no "now", no metaphors. Never retitle a published YouTube video.
- Report the target query and its monthly volume next to each title.
Record each batch like this, with your own search data (term, monthly volume, difficulty):
- `<feature>` -> "<search term>: <feature name>" (`<search term>`, `<volume>`, `<difficulty>`)
