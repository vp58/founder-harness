---
name: daily-content-written
description: Daily content production orchestrator. Reviews the idea pipeline, creates text-only LinkedIn drafts, runs multi-round QA, gets the owner's pick, adapts for X and owner-blog, and publishes to all 3 platforms. Supports --batch N for creating and scheduling N posts at once. Pure router that delegates all creation rules to sub-skills.
argument-hint: (no arguments) | --batch N
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch, ToolSearch, Agent
deps:
  - personal/content-ideas
  - marketing/create/linkedin
  - marketing/create/tweet
  - marketing/create/image
  - marketing/websites/owner-blog/cross-post
  - marketing/websites/owner-blog/image-generation
  - marketing/post
  - comms/outbound-consistency
  - utilities/design-auditor
  - utilities/api/discord-api
  - utilities/api/blotato-api
version: 1.3
last_updated: 2026-12-22
exportable: true
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel linkedin|x --locked <file of their own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

> **Anti-slop gate:** every draft under the owner's name passes `marketing/voice-lab/scripts/voice_lab.py slop` after every revision, before any code, card or publish. Judge-based, two samples, either FAIL vetoes. `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without a PASS receipt for the exact bytes. Details: `marketing/voice-lab/SKILL.md`.

# Skill: Daily Content Written

Daily content production orchestrator. This is a **pure router**: it holds zero content creation rules, zero voice rules, zero formatting rules. All creation logic lives in the sub-skills it delegates to.

## When to Use

Invoke with `/daily-content-written` when the owner wants to produce a batch of content for the day. The skill handles the full lifecycle from idea selection through multi-platform publishing.

**Batch mode:** Use `/daily-content-written --batch N` to create N posts in a single session and schedule them for auto-publishing over the next N days. Instead of picking one post to publish immediately, the owner reviews all N drafts at once, approves each, and they are queued in `_queue.json` for automated publishing by the `batch-content-publish` cron.

### Mode Differences

| Feature | Standard mode | Batch mode (--batch N) |
|---------|--------------|----------------------|
| Ideas selected | 3 | N |
| Phase 3 drafts | 3 (parallel) | N (parallel) |
| Phase 5 selection | Pick 1 to publish | Approve/revise/skip each of N |
| Publishing | Immediate (Phase 7) | Queued to `_queue.json` (auto-publish via cron) |
| Cross-platform | 1 post | N posts scheduled across N days |

In batch mode, **Phase 7 (Publish) is replaced by queue entry.** The `batch-content-publish` cron handles actual publishing.

## Sub-Skills Referenced

| Sub-Skill | Path | Role |
|-----------|------|------|
| Content Ideas | `personal/content-ideas/SKILL.md` | Pipeline management, idea selection, status moves |
| Idea Quality Playbook | `personal/content-idea-generation/reference/idea-quality-playbook.md` | Mandatory quality gate for the owner idea selection |
| LinkedIn Posts | `marketing/create/linkedin/SKILL.md` | LinkedIn draft creation (voice, format, hooks) |
| Tweet Posts | `marketing/create/tweet/SKILL.md` | X/Twitter adaptation |
| Image Generation | `marketing/create/image/SKILL.md` | Image creation via model daisy chain |
| owner-blog Cross-Post | `marketing/websites/owner-blog/cross-post/SKILL.md` | LinkedIn → AL blog adaptation |
| owner-blog Images | `marketing/websites/owner-blog/image-generation/SKILL.md` | AL-style chunky 3D orange image generation |
| Social Media Post | `marketing/post/SKILL.md` | Blotato posting to LinkedIn, X |
| Outbound Consistency | `comms/outbound-consistency/SKILL.md` | Intent contradiction detection |
| Design Auditor | `utilities/design-auditor/SKILL.md` | Image QA |
| Discord API | `utilities/api/discord-api/SKILL.md` | Discord notifications |

> **Discord posting mandate:** ALL Discord posts in this skill MUST use `send_message.py` via Bash. NEVER use inline Python urllib/requests.
> ```bash
> python3 x_System/Scripts/notify.py \
>   --channel-id CHANNEL_ID \
>   --message "MESSAGE" \
>   --mention-owner
> ```
| Blotato API | `utilities/api/blotato-api/SKILL.md` | Social media posting mechanics |

## State File

`x_System/Skills/personal/daily-content-written/_state.json`

Updated at each phase gate. Enables session resumption if the skill is interrupted (especially important since Phase 5 is a blocking human choice that may span sessions).

---

## Phase 1: Pipeline Review

**Purpose:** Survey the last 7 days of content ideas and the current pipeline state.

**Delegates to:** `personal/content-ideas/SKILL.md`

**Steps:**
1. Read `x_System/Assistant/content/_master.md` filtered to `property:[owner]`
2. Read `x_System/Assistant/content/_performance_guidance.json` when present. Rank candidates with `content/scripts/rank_with_guidance.py` for the intended platform and format. Record the applied learning IDs or `none-insufficient-evidence` in the selected idea and queue slot.
3. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py validate`
4. Scan all pipeline sections: Inbox, Backlog, Next-14-Days, Drafting, Published, Archive
5. Identify ideas added in the last 7 days (by `IDEA-YYYY-MM-DD` or `CI-YYYY-MM-DD` prefix)
6. For source-derived ideas, verify the source artifact is visible in the idea line as `trend_post:` or `source_post:`. Flag any idea that has only a generic source such as `industry-scan-output`, `source:url`, or a broad trend label.
7. Summarize: idea count per stage, new ideas this week, stale items, source-artifact gaps, validation errors, validation warnings

**Discord notification:** Post to `#content` (`CHANNEL_ID`):
```
📋 Content pipeline scan: X inbox, Y backlog, Z next-14-days, W drafting
```

**Update state:** `current_phase: "pipeline_review"`

---

## Phase 2: Pipeline Hygiene

**Purpose:** Clean the pipeline and promote N ideas to Drafting (3 in standard mode, N in batch mode).

**Delegates to:** `personal/content-ideas/SKILL.md`

**Steps:**
1. Check `Efforts/Work/Create/linkedin/` for working docs with `status: published`. For any matching ideas still in `Drafting`, move them to `Published` with URL and date.
2. Run weekly maintenance: deduplicate, fill missing metadata, flag stale items (30+ days inbox → archive, 60+ days backlog → archive).
3. Load `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`.
4. Ensure at least N ideas are available for drafting. Source from `Next-14-Days` first, then `Backlog`, using prioritization criteria from the content-ideas skill.
5. Preserve all `trend_post:`, `source_post:`, `story:`, `trend:`, and `tension:` metadata when promoting ideas. Do not move a source-derived idea into Drafting if the exact source artifact is missing.
6. Apply the idea quality gate before promotion:
   - Require `quality_gate:pass`
   - Require `idea_score >= 24`
   - Require one of the pillars in `x_System/Assistant/content/pillars.md`
   - Require `angle_type`
   - Allow exceptions only with `quality_exception:{reason}` and surface the exception to the owner before drafting
7. Move exactly N passing ideas to `Drafting` status (3 in standard mode, N in batch mode).
8. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py fix-state`
9. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py validate`; if validation reports any Drafting idea without pass metadata, stop before draft creation.

**Gate (standard mode):** Exactly 3 ideas in Drafting. If the pipeline has fewer than 3 viable ideas total, stop and ask the owner whether to generate more ideas first or proceed with fewer drafts.

**Gate (batch mode):** At least N ideas available. If fewer than N are available, ask the owner: "Only X ideas available. Proceed with X, or generate more first?"

**Discord notification:** Post to `#content`:
```
Pipeline cleaned. N ideas promoted to drafting:
1. [idea title] -- [pillar], [angle_type], score [idea_score]/30
2. [idea title]
...
```

**Update state:** `current_phase: "pipeline_hygiene"`, `ideas_selected: [id1, id2, ..., idN]`, `batch_mode: true/false`, `batch_size: N`

---

## Phase 3: Draft Creation

**Purpose:** Create N text-only LinkedIn post drafts. LinkedIn is text only: no image, carousel or infographic is made for the LinkedIn post. X and owner-blog get their own images in Phase 6.

**Execution:** Spawn N parallel sub-agents, one per idea.

**Each sub-agent delegates to:**
- `marketing/create/linkedin/SKILL.md` (post copy)

**Each sub-agent workflow:**
1. Read the idea from the master file
2. Read the idea's pillar, pillar argument, angle_type, idea_score, score_breakdown, and quality_gate
3. Load the LinkedIn skill (which loads copilot.md, Writing as Owner.md, owner-voice.md, scans recent posts)
4. Create a draft following the LinkedIn skill's full workflow, preserving the specific idea argument rather than drifting into a generic founder lesson
5. Save working document to `Efforts/Work/Create/linkedin/YYYY-MM-DD {Title}.md`

**Gate:** All N sub-agents must complete. If one fails, log the error and continue with remaining drafts (minimum 2 needed to proceed in standard mode; minimum N-1 in batch mode).

**Batch mode - queue entry:** For each draft, create a queue entry in `_queue.json` with `status: drafting` and a `slot_id` in format `slot-YYYY-MM-DD-NN`.

**Discord notification:** Post to `#content`:
```
N drafts created:
1. [title] - [hook preview]
2. [title] - [hook preview]
...
Entering QA.
```

**Update state:** `current_phase: "draft_creation"`, `drafts_created: [path1, path2, ..., pathN]`

---

## Phase 4: QA Cycles

**Purpose:** Multi-round quality assurance on copy. Minimum 2 rounds, maximum 3.

### Round 1: Copy QA (all 3 drafts)

**Delegates to:** `comms/outbound-consistency/SKILL.md`

1. Run outbound consistency gate on each draft
2. Verify LinkedIn skill QA checklist: hook strength (lands before "see more" fold), body cadence (short paragraphs), CTA present, no corporate filler, word count 400-1000, hashtags at bottom (3-5 max), no links in body
3. Check voice alignment against `Atlas/Reference/Writing as Owner.md`
4. Run idea-quality QA against the source idea:
   - Does the draft strengthen the selected pillar argument?
   - Does the angle_type still show up in the copy?
   - Is the post built around the underlying idea, insight, trend, story, enemy, or reveal rather than only a clean narrative?
   - Would someone remember the claim after reading it?
5. If any draft fails, re-draft that specific post (delegate back to LinkedIn skill with specific feedback)

### Image QA (X and owner-blog images, run in Phase 6)

LinkedIn posts carry no image, so nothing here runs on them.

**Delegates to:** `utilities/design-auditor/SKILL.md`, `marketing/create/image/SKILL.md`

1. Run programmatic background purity check (all corners/edges >= 250 RGB)
2. Run programmatic subject clipping check (no edge strip > 2% subject pixels)
3. Run design auditor quick audit
4. Check for watermarks, malformed text, spelling errors, and tiny unreadable labels
5. Check physical plausibility on any device-based image or screenshot: UI must appear only on the actual visible screen area, never on bezels, lids, backs, keyboards, or other impossible surfaces
6. If any image fails, regenerate via the full daisy chain

### Round 2: Final Review

1. Re-run all copy checks on any re-drafted posts
2. Verify working documents are complete: frontmatter populated, final copy saved, no image attached

**Gate:** All drafts must pass copy QA. If a draft fails Round 2, one more attempt is allowed (Round 3). If it fails Round 3, flag it to the owner with the specific failure reason and proceed with passing drafts.

**Discord notification:** Post to `#content`:
```
✅ QA complete. [N]/3 drafts passed.
```

**Update state:** `current_phase: "qa"`, `qa_rounds_completed: N`

---

## Phase 5: The owner's Choice

**This phase is BLOCKING. No automation past this point without explicit approval.**

---

### Phase 5 (Standard Mode): Pick one

**Purpose:** Present all drafts for the owner to select the one to publish immediately.

**Steps:**
1. Print all 3 drafts **in full in the chat**. Never make the owner open a file to read them. For each draft show:
   - Full post copy
   - Content idea ID and title it came from
   - QA pass/fail summary
2. Ask: "Which draft do you want to publish? Pick 1, 2, or 3. You can also request revisions."
3. If the owner requests revisions: apply them (delegate to LinkedIn skill), re-run QA, re-present
4. Wait for explicit selection

**Gate:** Explicit selection required. No default, no timeout, no auto-pick.

**Discord notification (after selection):** Post to `#content`:
```
Draft [N] selected: "[title]". Starting cross-platform adaptation.
```

**Update state:** `current_phase: "choice"`, `chosen_draft: path`

---

### Phase 5 (Batch Mode): Bulk approve and schedule

**Purpose:** Present all N drafts for the owner to approve/revise/skip, then schedule approved posts to `_queue.json`.

**Steps:**

#### Step 1: Print all N drafts in chat

For each draft (numbered 1 to N), print:
- Draft number (X of N)
- Full post copy (in full, never make the owner open a file)
- Content idea ID and title
- QA pass/fail summary

End with:

```
Review each draft above. Reply with:
- "approve all" to approve all N
- "approve 1,3,5" to approve specific drafts
- "revise 2: [instructions]" to request changes on a specific draft
- "skip 4" to remove a draft from the queue
```

#### Step 2: Apply revisions (if any)

For each "revise N: [instructions]" request:
- Re-draft that post with the specific feedback (delegate to LinkedIn skill)
- Re-run QA
- Print the revised draft
- Get approval for the revised draft before adding to queue

#### Step 3: Assign schedule dates

For each approved draft, assign a publish date:
- **Default rule:** One post per day, starting the next available day that has no queued `approved` post in `_queue.json`
- **Custom rule:** If the owner specifies dates (e.g., "post 1 on <date>"), use those
- **Publish time:** 9:00 AM local time by default unless the owner specifies otherwise

Print the proposed schedule:
```
Proposed schedule:
1. "[title]" - <date>, 9:00 AM local time
2. "[title]" - <date>, 9:00 AM local time
3. "[title]" - <date>, 9:00 AM local time

Confirm? (yes / adjust)
```

Wait for explicit confirmation.

#### Step 4: Write to _queue.json

For each approved and scheduled draft, add a slot to `_queue.json`:

```json
{
  "slot_id": "slot-YYYY-MM-DD-01",
  "status": "pending_review",
  "scheduled_at": "YYYY-MM-DDT13:00:00Z",
  "idea_id": "[CI-ID]",
  "idea_title": "[title]",
  "linkedin_working_doc": "Efforts/Work/Create/linkedin/[date] [title].md",
  "tweet_working_doc": null,
  "al_post_file": null,
  "linkedin_image_url": null,
  "tweet_image_url": null,
  "published_urls": {"linkedin": null, "twitter": null, "owner-blog": null},
  "approved_at": "[UTC timestamp]",
  "published_at": null,
  "notes": ""
}
```

Note: `tweet_working_doc`, `al_post_file`, and `tweet_image_url` will be populated in Phase 6. The slot stays `pending_review` until then. When every text is finished, show the owner each one as `python3 x_System/Skills/personal/batch-content-publish/run.py --approve <slot_id> --dry-run` prints it, with its mark, and after their yes run the same with `--expect <mark>` in place of `--dry-run`. Only then can it go out.

#### Step 5: Display queue confirmation

Print the confirmed queue in chat:
```
Queue locked. N posts scheduled:

Apr 8, 9:00 AM - [title 1]
Apr 9, 9:00 AM - [title 2]
...

Auto-publish is active. Run /queue to view or modify.
```

**Discord notification:** Post to `#content`:
```
Queue locked. N posts scheduled [date range]. Auto-publish active.
```

**Update state:** `current_phase: "choice"`, `approved_drafts: [path1, ..., pathN]`, `queue_entries_written: N`

---

## Phase 6: Cross-Platform Adaptation

**Purpose:** Adapt the chosen LinkedIn draft(s) for X/Twitter and owner-blog.

**Standard mode:** Adapt 1 chosen draft. Spawn 2 parallel sub-agents (X + AL).

**Batch mode:** Adapt all N approved drafts. Spawn N x 2 parallel sub-agents (X and AL per draft), or spawn 2 per draft in sequence if resource limits apply. After completing all adaptations, update each queue slot in `_queue.json` with the `tweet_working_doc`, `al_post_file`, `tweet_image_url` fields.

**Execution (standard mode):** Spawn 2 parallel sub-agents.

### Sub-agent A: X/Twitter

**Delegates to:**
- `marketing/create/tweet/SKILL.md` (copy compression)
- `marketing/create/image/SKILL.md` (image at 1600x900, 16:9 landscape, with device-screen plausibility QA)

1. Read the chosen LinkedIn working document
2. Compress to tweet format (280 chars max, following tweet skill rules)
3. Save working doc to `Efforts/Work/Create/tweet/YYYY-MM-DD {Title}.md`
4. Generate X-specific image at 1600x900 (16:9 landscape). Composed for X, never reused from another platform.
5. Upload to Drive, get share link
6. Run copy QA (tweet checklist) and image QA (purity + clipping + physical plausibility on device UI + design audit)

### Sub-agent B: owner-blog

**Delegates to:**
- `marketing/websites/owner-blog/cross-post/SKILL.md` (adaptation rules)
- `marketing/websites/owner-blog/image-generation/SKILL.md` (AL image style)

1. Follow the cross-post skill's full procedure
2. Strip LinkedIn-specific elements (hashtags, engagement CTAs, time references)
3. Generate AL-style featured image at 1200x675 (16:9) using the AL image generation skill (chunky 3D orange sculptural style)
4. Create the post file in the AL repo
5. Run image QA (background purity, subject clipping, physical plausibility on device UI, design audit)

### Post-Adaptation QA (1 round minimum)

1. Run full QA suite on both adaptations
2. If either fails, fix and re-run once
3. Present both adaptations to the owner for approval:
   - Tweet copy (printed in chat)
   - Tweet image Drive link
   - owner-blog post preview
   - AL image Drive link

**Gate:** the owner must approve both the X copy and AL adaptation before publishing.

**Discord notification:** Post to `#content`:
```
🔄 Cross-platform versions ready:
• LinkedIn (original)
• X/Twitter (adapted)
• owner-blog (blog)
Awaiting final publish approval.
```

**Update state:** `current_phase: "adaptation"`

---

## Phase 7: Publish

> **Batch mode only:** In batch mode, Phase 7 does NOT run. Publishing is handled by the `batch-content-publish` cron script (`x_System/Skills/personal/batch-content-publish/run.py`). After Phase 6 completes, the session ends with all queue slots written to `_queue.json` with `status: approved`. The skill should confirm: "All N posts are queued for auto-publish. Run /queue to view the schedule."

**Purpose (standard mode):** Post live to all 3 platforms and update all records.

**Execution:** Sequential (to avoid race conditions and ensure each URL is captured).

### Step 1: Final Confirmation

Show the owner the exact content for all 3 platforms, with the X and owner-blog images (LinkedIn is text only). Get explicit "post it" or "publish" approval. This is the CLAUDE.md outbound gate: **NEVER send any outbound message without explicit approval.**

### Step 2: Publish LinkedIn

**Delegates to:** `marketing/post/SKILL.md`, `utilities/api/blotato-api/SKILL.md`

1. Dry-run via Blotato script
2. Post: `python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py --platform linkedin --text "..."` (text only, never `--media`)
3. Capture live URL
4. Update working doc: `status: published`, `published-url`, `published-date`

### Step 3: Publish X/Twitter

**Delegates to:** `marketing/post/SKILL.md`, `utilities/api/blotato-api/SKILL.md`

1. Dry-run first
2. Post: `python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py --platform twitter --text "..." --media "DRIVE_URL"`
3. Capture live URL
4. Update working doc

### Step 4: Publish owner-blog

1. `cd __HOME__/Websites/owner-blog`
2. Check what else would ship: `git status --short`. The deploy builds from this shared folder. The script holds back other agents' unfinished posts, but not their uncommitted pages, layouts, config or changed images. If any are there, stop and report them instead of shipping them.
3. Deploy: `scripts/deploy-post.sh {slug}` (builds, deploys, verifies, and commits this post's own files). Never `git add -A`: other agents work in this folder, and it would publish their unfinished work.
   Then `git push origin main`.
4. Verify post is live at `https://blog.example/posts/{slug}`

### Step 5: Update Pipeline Records

**Delegates to:** `personal/content-ideas/SKILL.md`

1. Move the content idea from `Drafting` to `Published` with all 3 URLs and today's date
2. Run "repurpose after publish" operation to generate derivative idea entries

### Step 6: Discord Notifications

Post to `#review` (`CHANNEL_ID`) with `<@USER_ID>` (@owner):
```
📢 Published today's content: "[title]"
LinkedIn: [url]
X: [url]
owner-blog: [url]
[image Drive links]
```

Post to `#content` (`CHANNEL_ID`):
```
✅ PUBLISHED: "[title]"
• LinkedIn: [url]
• X: [url]
• owner-blog: [url]
```

**Update state:** `current_phase: "published"`, `platforms_published: ["linkedin", "twitter", "owner-blog"]`

---

## Error Handling

| Phase | On Failure | Action |
|-------|-----------|--------|
| 1 - Pipeline Review | Master file unreadable | STOP. Report error. |
| 2 - Pipeline Hygiene | Fewer than 3 ideas | Ask the owner: generate more or proceed with fewer? |
| 3 - Draft Creation (single) | One agent fails | Log, continue with remaining. Min 2 needed. |
| 3 - Draft Creation (all) | All agents fail | STOP. Report errors. |
| 4 - QA Round 1 | Draft/image fails | Auto-fix and re-run (Round 2). |
| 4 - QA Round 3 | Still failing | Flag to the owner. Proceed with passing drafts. |
| 5 - the owner's Choice | No response | Wait. Log state for session resumption. |
| 6 - X Adaptation | Fails | Log. Publish LinkedIn + AL only. |
| 6 - AL Adaptation | Fails | Log. Publish LinkedIn + X only. |
| 7 - LinkedIn publish | Fails | Retry once. Log. Continue to X + AL. |
| 7 - X publish | Fails | Retry once. Log. Continue to AL. |
| 7 - AL deploy | Fails | Retry build. Check npm. Log. |

All errors post to Discord `#errors` (`CHANNEL_ID`) with `<@USER_ID>` (@owner) per system-wide error reporting contract.

---

## Rules

1. **Pure router.** If a rule is about "how to write," "what voice to use," or "how an image should look," it belongs in the sub-skill, not here.
2. **Never skip Phase 5.** Automated publishing without the owner's explicit approval is forbidden.
3. **Separate images per platform.** LinkedIn gets none (text only). X and AL each get their own 16:9 version.
4. **Images before Discord.** All images must be uploaded to Drive with share links BEFORE posting to review channel.
5. **Print copy in chat.** At Phase 5, print full post copy in the conversation. Never make the owner open a file to read it.
6. **Keep unselected drafts.** The 2 drafts not chosen remain in `Efforts/Work/Create/linkedin/` with `status: draft` for future use.
7. **Working copy is source of truth.** All draft state lives in the working doc files, not in conversation context.
8. **Batch mode: no auto-publish.** In `--batch N` mode, Phase 7 is skipped entirely. Queue entries with `status: approved` are written to `_queue.json`. The cron (`x_System/Skills/personal/batch-content-publish/run.py`) handles publishing. Never publish directly in batch mode.
9. **Queue file must be valid JSON.** After any write to `_queue.json`, verify the file is valid JSON (no trailing commas, no unescaped special chars).
10. **Queue contract must pass.** Run `python3 x_System/Skills/personal/content-queue/scripts/validate_queue.py` after every queue write. Approved slots without canonical `idea_id`, required artifacts, or a valid timestamp must never reach the publisher.

[[Work]]

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `content-candidate-builder` (`routine_type: goal_driven`).

- **Outcome:** Produce one approval-ready written content candidate per run grounded in live performance guidance so daily publishing never runs dry. **Owner role:** CEO (fallback: Content Lead). **Primary measure:** Share of built candidates passing all voice/slop QA gates and approved for publishing. **Review horizon:** 14 days. **Harm if stalled:** Written content pipeline stalls or drifts away from proven audience hooks.
- **Move:** Load _performance_guidance.json, pick one high-upside idea, write the full draft and required assets, pass every QA gate, and stop cleanly at the approval gate.
- **Experiment:** When testing an editorial angle or format with uncertain audience lift, log one bounded experiment in state/experiments.jsonl (never publish, schedule, or cross-post without approval). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read state/active-agent-learning.jsonl and replies in Discord #content (CHANNEL_ID) since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Scan _performance_guidance.json, content ideas master, recent X winners, and published history across up to 3 rounds to avoid topic repetition.
- **Output:** Post the approval-ready draft with direct artifact links to Discord #content (CHANNEL_ID) via --job-output status; stay silent if no valid candidate qualifies.
