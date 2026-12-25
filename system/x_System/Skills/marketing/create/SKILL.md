---
name: content-creation
description: Meta-skill for marketing content creation. Use when the user wants to create content and the exact format is unclear or mixed. Start here, then route to the appropriate sub-skill in x_System/Skills/marketing/create/.
argument-hint: "[content request]"
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.1
last_updated: 2026-11-25
exportable: true
---

# Skill: Content Creation Router

**Offsite content and disclosure:** Every marketing piece placed outside company-owned properties (Gamma, Notion, Medium, Substack, WordPress.com, Vimeo, Loom, Reddit, directories, YouTube posts or videos on non-YourCompany channels) must clearly identify its author and any commercial relationship. Base comparisons and rankings on documented criteria and evidence. Use an accurate byline and make company involvement clear to readers. Follow the platform's rules for promotional links and disclose sponsorship prominently. Before publication, verify authorship, disclosures, supporting evidence and platform compliance.

Use this as the entrypoint for marketing content creation when the user asks for "content" broadly or when the requested deliverable could map to more than one format.

**Right problem first.** Before creating or polishing marketing content, run the check in `x_System/Skills/thinking/right-problem-first/SKILL.md`: is this the prospect's most painful problem / most valuable outcome? If not, change the focus before polishing language.

Do not create from memory. Inspect this directory first and load the best matching sub-skill before writing:

- `x_System/Skills/marketing/create/blog/SKILL.md`
- `x_System/Skills/marketing/create/linkedin/SKILL.md`
- `x_System/Skills/marketing/create/copy/SKILL.md`
- `x_System/Skills/marketing/create/x-article/SKILL.md`
- `x_System/Skills/marketing/create/tweet/SKILL.md`
- `x_System/Skills/marketing/create/twitter-thread/SKILL.md`
- `x_System/Skills/marketing/create/video/planning/youtube-script/SKILL.md`
- `x_System/Skills/marketing/create/tiktok/SKILL.md`
- `x_System/Skills/marketing/create/instagram/SKILL.md`
- `x_System/Skills/marketing/create/meta-ad/SKILL.md`
- `x_System/Skills/marketing/create/security-dispatch/SKILL.md`
- `x_System/Skills/marketing/create/image/SKILL.md`
- `x_System/Skills/marketing/create/video/formats/editing-router/SKILL.md`
- `x_System/Skills/marketing/create/pitch-deck/SKILL.md`
- `x_System/Skills/marketing/create/one-pager/SKILL.md`
- `x_System/Skills/marketing/create/two-pager/SKILL.md`
- `x_System/Skills/marketing/create/flyer/SKILL.md`
- `x_System/Skills/marketing/create/google-docs/SKILL.md`
- `x_System/Skills/marketing/create/diagram/SKILL.md`

## Easter egg check (P0, all YourProduct content)

Any YourProduct deliverable, video, written, or web, must carry Easter eggs and must be checked for them at creation, at QA, and in feedback. High-quality video: ideally one per main scene. Fast production, written content, and pages: at least one. Read `x_System/Skills/marketing/create/reference/product-easter-eggs.md` before creating or reviewing YourProduct content.

## Routing Rules

1. Identify the deliverable type from the user's request.
2. Read only the matching sub-skill.
3. If the request spans multiple outputs, use the minimum set of relevant sub-skills.
4. For ANY video creation, start at `video/SKILL.md` (the video router). It picks the recipe by goal from `video/registry.json` and runs the shared script and storyboard layer, local rendering or a render handoff if another computer is configured, motion QA gate and Video Lab catalog. For launch/explainer/hype detail it points on to `video/reference/launch-production.md` and `video/reference/pipeline-registry.md`. For existing-footage editing, read `video/formats/editing-router/SKILL.md`, then the relevant nested variant:
   - `video/formats/editing-router/linkedin/SKILL.md`
   - `video/formats/editing-router/reels/SKILL.md`
   - `video/formats/editing-router/shorts/SKILL.md`
   - `video/formats/editing-router/tiktok/SKILL.md`
   - `video/formats/editing-router/x/SKILL.md`
   - `video/formats/editing-router/youtube/SKILL.md`
5. If no exact match exists, choose the closest format by output structure, not by topic.
5a. Normalize platform synonyms before routing:
   - Treat `X` and `Twitter` as the same platform.
   - `X article` and `Twitter article` both route to `x-article/SKILL.md`.
   - `X post`, `Twitter post`, `X tweet`, and `Twitter tweet` all route to `tweet/SKILL.md`.
   - `X thread`, `Twitter thread`, and `tweet thread` all route to `twitter-thread/SKILL.md`.
   - Apply the same synonym normalization when the user mixes forms like `twitter/x post` or `twitter/x article`.
6. For deck requests, treat "make a deck" as a full execution request, not a drafting request: load `pitch-deck/SKILL.md` and follow it through generation and PDF assembly unless the user explicitly asks for outline-only, draft-only, or copy-only output. Upload to Google Drive only if configured and approved by the owner.
6a. For two-pager requests, treat "make a two-pager" as a full execution request by default: load `two-pager/SKILL.md`, render pages via the image skill, assemble the PDF and return it. Upload to Google Drive and return a share link only if configured and approved by the owner.
7. If the user message is an idea-capture intent ("content idea", "add to content ideas"), route first to `x_System/Skills/personal/content-ideas/SKILL.md` and log it in `x_System/Assistant/content/_master.md` before any draft work. If the idea is tied to a trending article, social post, newsletter item, report, or URL, preserve that artifact on the idea line as `trend_post:` or `source_post:`.
8. If output is for the owner personal brand, update idea status:
   - after draft: `drafting`
   - after send/post confirmation: `published` with URL/date
9. If output is a Google Doc, load `google-docs/SKILL.md` and enforce its formatting style contract before delivering the link.
10. If the user asks for copywriting, messaging strategy, persuasive rewrite, or copy improvement, load `copy/SKILL.md` first, then route to the format skill if rendering is needed.

## Quick Mapping

| User asks for | Load |
|---|---|
| blog post, article, SEO article | `blog/SKILL.md` |
| X article, Twitter article | `x-article/SKILL.md` |
| LinkedIn post | `linkedin/SKILL.md` |
| copywriting, rewrite, messaging strategy | `copy/SKILL.md`, default method `copy/value-equation/SKILL.md` |
| website, homepage or landing page copy | `copy/value-equation/SKILL.md`, then the site skill |
| tweet, X post, Twitter post, X tweet, Twitter tweet | `tweet/SKILL.md` |
| thread, X thread, Twitter thread, tweet thread | `twitter-thread/SKILL.md` |
| YouTube script or post | `youtube/SKILL.md` |
| TikTok post | `tiktok/SKILL.md` |
| Instagram caption/post | `instagram/SKILL.md` |
| ad creative or paid social copy | `meta-ad/SKILL.md` |
| in-app card, product announcement pop-up, HubSpot CTA card | `in-app-card/SKILL.md` |
| image prompt or visual asset | `image/SKILL.md` |
| video asset | `video/formats/editing-router/SKILL.md` plus relevant variant |
| pitch deck | `pitch-deck/SKILL.md` |
| one-pager | `one-pager/SKILL.md` |
| two-pager | `two-pager/SKILL.md` |
| flyer | `flyer/SKILL.md` |
| Google Doc from notes/markdown | `google-docs/SKILL.md` |
| security newsletter/brief | `security-dispatch/SKILL.md` |
| diagram, flowchart, infographic, architecture diagram | `diagram/SKILL.md` |

## Fallback

If the user says only "create content" and gives no format, do this:

1. Infer the most likely channel from context.
2. If the context is still ambiguous, default to the most reusable written format:
   - `linkedin/SKILL.md` for short-form social
   - `blog/SKILL.md` for long-form written content
   - `pitch-deck/SKILL.md` for presentation collateral
3. State which sub-skill you chose and why.

This skill is a router. Its job is selection and delegation, not format-specific writing rules.

## Working Copy Rule (All Create Skills)

Every create sub-skill must save a working copy of the draft/document to:

```
Efforts/Work/Create/{create-type}/YYYY-MM-DD {Title}.md
```

Where `{create-type}` matches the sub-skill name: `linkedin`, `tweet`, `twitter-thread`, `x-article`, `blog`, `instagram`, `tiktok`, `youtube`, `meta-ad`, `pitch-deck`, `two-pager`, `one-pager`, `flyer`, `image`, `video`, `google-docs`, `security-dispatch`, `copy`, `diagram`.

This is the canonical working location for all in-progress content. The file should include:
- YAML frontmatter (date, status, platform, content-idea, hook-type, images, etc.)
- Full draft copy
- Image options with Drive links (if applicable)
- Notes and context

**Status flow:** `draft` (created) > `review` (shared for feedback) > `published` (posted, with URL and date).

After publishing, the working copy stays in `Efforts/Work/Create/{create-type}/` as the permanent record. Do not move or duplicate it elsewhere.

### Draft History Rule

Every version of a draft created during the writing process must be saved in the working copy file under a `## Draft History` section. This includes:
- Every distinct version generated (V1, V2, V3, etc.)
- Every rewrite or workshop iteration
- Clear labels describing each version (hook type, scope changes, tone)
- Which version was chosen and published (mark with "CHOSEN, PUBLISHED" and reference "Post Copy" above)

Save drafts to the working copy file immediately when they are created, not after the final version is selected. This protects against context compaction and session disconnects, and creates training data to learn which styles and approaches are preferred over time.

Do not keep drafts only in conversation context. The vault file is the source of truth.

## Review channel Posting Rule (All Create Skills)

**Review channel has moved to Discord.** The only channel approved for automatic posting during content creation is the owner's channel. Always mention the designated reviewer using their configured Discord ID. Use the Discord API skill (`x_System/Skills/utilities/api/discord-api/SKILL.md`). No other channel may be posted to without the owner's explicit instruction.

If review channel fails (channel not found, permissions error):
1. Do NOT search for alternative channels
2. Do NOT post to any other channel as a substitute
3. Report the error to the owner in the conversation
4. Share Drive links directly in the conversation instead

This rule overrides any sub-skill that says otherwise.

## Content Channel Rule (All Create Skills)

All personal brand content drafts, iterations, and updates post to the owner's channel via the Discord API skill. This includes:
- Initial drafts (post title + hook preview)
- Revisions (what changed)
- Image uploads (Drive links)
- Publish confirmations (live URL)

This does NOT replace review channel. Review channel is for final review staging with all assets. `#content` is the live feed of the creation journey.

## Sensitive Data Rule (All Content Types)

**NEVER include sensitive business data in any external content.** This is a hard rule with zero exceptions. Prohibited data includes: ARR, MRR, revenue figures, churn rates, contraction numbers, customer counts, deal sizes with company names, internal metrics, team size, headcount changes. If a post needs a number for credibility, use relative framing or anonymized figures that the owner has explicitly approved for public use.

## Universal Pre-Writing Rule (All Content Types)

Before drafting any content, scan `Efforts/Work/Create/{create-type}/` for recent posts (last 10 days). Note topics, hooks, tone, and patterns to avoid repeating. Never draft cold. This applies to every sub-skill that produces content: LinkedIn, X, blog, threads, Instagram, TikTok, YouTube, meta ads, and any future channel.

For `pitch deck` requests, do not stop after writing copy or a markdown outline unless the user explicitly asked for that narrower deliverable.

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `x_System/Assistant/content/_master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting.
   - If the idea came from a specific article, post, newsletter, report, or source URL, the `_master.md` line must include `trend_post:` or `source_post:` with title/date/author or publication/URL.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.
5. Run `python3 x_System/Skills/content/scripts/content_markdown_tools.py validate` after status updates.


## Video Lab catalog (P0)

If the owner enables the Video Lab catalog, catalog each new video in the same turn it is delivered. Use only destinations and sharing permissions approved by the owner: store the master in the configured file storage, add a row to the Videos tab if configured, and record the skill, model, tools, changes and session link on the configured catalog page. Post the video and relevant links to the designated thread only with the owner's approval. Steps: `__HARNESS_HOME__/x_System/Skills/marketing/create/video/_contracts/video-lab-catalog.md`.

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
