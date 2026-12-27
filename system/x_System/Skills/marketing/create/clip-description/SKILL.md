---
name: clip-description
description: Write the keyword-targeted social description / caption that ships with a short video clip (OpusClip or any clipped video) when it is posted or scheduled. Extracts the AEO/SEO keyword and target question from the clip transcript, then turns it into a per-platform caption for LinkedIn, X, YouTube Shorts, TikTok, and Instagram Reels optimized to be the answer search and AI engines surface. Use for "clip description", "clip caption", "write the description for this clip", "caption this short".
argument-hint: [clip transcript or topic] [platforms]
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch
version: 1.1
last_updated: 2026-08-19
exportable: true
---

# Skill: Clip Description Writing

Write the social copy that sits under a short video clip when it is posted or scheduled. A clip is a 15 to 90 second cut from a longer video (podcast, demo, talk, Loom, webinar), usually produced in OpusClip and published or scheduled through Blotato. This skill takes the clip plus its transcript and produces a tight, per-platform description. It does NOT edit the video, host it, or publish it. Publishing is `marketing/channels/social/blotato-post` and `marketing/post`.

The description is a hook that earns the watch, not a summary of the video. The viewer has not watched yet. Write for the scroll.

## Dependencies

- `x_System/Skills/marketing/create/reference/character-limits.md` - canonical per-platform caps (source of truth, do not hardcode numbers here)
- `x_System/Skills/marketing/channels/social/blotato-post/SKILL.md` - the publish path these captions feed into
- `x_System/Skills/comms/outbound-consistency/SKILL.md` - run before anything goes outbound
- `Atlas/Reference/Writing as Owner.md`, `Efforts/Personal/Brand/owner-voice.md` - house voice (read when the clip is the owner's own content)

## Inputs

Gather before writing. If an input is missing, ask rather than invent.

1. **The clip** (or a description of it): what is on screen, who is talking, the single idea it lands.
2. **The transcript** of the clip (the words spoken). This is the raw material for the hook. If only the parent video transcript exists, identify the exact segment the clip covers.
3. **The topic / parent video** it was cut from, for context and any link.
4. **Target platforms**: default set is LinkedIn, X, YouTube Shorts, TikTok, Instagram Reels. Confirm which ones this clip is going to.
5. **Speaker / account**: whose account it posts from (the owner `@owner` / the owner on LinkedIn, or a company channel). Voice differs.

## Writing procedure

1. **Extract the keyword and question target from the transcript (do this FIRST, before any caption).** This is the core of the skill. The clip's own transcript is the source of the terms to target. From the words spoken in the clip, identify:
   - **Primary keyword / topic**: the 1 to 3 word phrase a person would type or say to find this content (e.g. "AI process automation", "workflow SOP", "AI SDR"). Take it from what the speaker actually says, not invented marketing language.
   - **The target question (AEO)**: the natural-language question a viewer or searcher would ask that this clip answers (e.g. "should you automate a process before documenting it?"). AEO = answer-engine optimization: the goal is for this clip and its description to be the answer that YouTube search, TikTok search, and AI answer engines (Google AI Overviews, ChatGPT, Perplexity) surface for that question.
   - Optionally 2 to 4 secondary / long-tail terms the transcript supports.
   Default: derive all of this straight from the transcript. Only validate volume or find better phrasings with a keyword tool when it is quick and available (see Keyword research note). Do not overbuild; the transcript is enough to ship.
2. **Find the hook inside the transcript.** The strongest 3 to 8 words the speaker actually says, or the single claim / tension / number the clip turns on. The caption's first line is built from this AND carries the primary keyword verbatim, early. Do not paraphrase into marketing-speak; keep the speaker's actual angle.
3. **Write the platform-native caption** for each target platform (formats and keyword-placement rules below). Thread the primary keyword and the target question through the description per the AEO section. Same idea, different shape per platform. Never paste one caption across all platforms.
4. **Add hashtags / CTA per platform rules** below. Hashtags carry the keyword and its cluster.
5. **Run the character check** per `character-limits.md` (compose-time gate, `echo -n "$DRAFT" | wc -c`). Never present an over-cap caption.
6. **Run the QA checklist** below (includes the keyword/AEO checks).
7. Present all platform variants together, with the chosen keyword and target question stated at the top, so the owner can approve or edit before they go to the scheduler.

## Keyword and AEO targeting (core)

The clip is a search asset, not just a social post. Video is discovered by search and AI answer engines that read the on-platform text and the spoken transcript. Optimize for that.

### Which surfaces actually index

Weight keyword placement by how much each surface drives discovery:

| Surface | Is it a search / answer engine? | Keyword weight |
|---|---|---|
| YouTube (title, description, tags) | Yes, YouTube is the second-largest search engine | Highest. Keyword in title (front), first line of description, and tags. |
| TikTok caption + on-screen text | Increasingly yes (Gen Z search, TikTok SEO) | High. Keyword in first ~80 chars and in the on-screen text overlay. |
| Instagram Reels caption + on-screen text | Partial (IG search + Google indexes Reels) | Medium-high. Keyword in first line and overlay. |
| Spoken transcript (all platforms) | Yes, AI answer engines and auto-captions read it | High. The clip's own words should say the keyword; alignment between transcript, caption, and question is what AEO rewards. |
| LinkedIn | Weak search, but AI engines and Google index posts | Medium. Keyword natural in first line and body. |
| X | Weak for video SEO, real-time discovery | Low. Keep it natural, no stuffing. |

Key point: the strongest AEO signal is **alignment** between what the speaker says in the clip (transcript), the target question, and the written description. When all three point at the same keyword and question, AI answer engines are far more likely to cite the clip as the answer.

### How to write the description for AEO

- **Answer the target question in the first sentence.** The opening passage is the one most likely to be extracted and cited by AI answer engines and Google AI Overviews. Make the first sentence a direct, self-contained answer to the target question, phrased in natural language, with the primary keyword verbatim and early. This doubles as the scroll hook, so it still has to be punchy.
- **Use the question phrasing itself** somewhere in the description or the YouTube title where natural (e.g. "should you automate before documenting? No.") so it matches how people ask.
- **Keyword verbatim, early, once or twice, never stuffed.** Repeat the exact primary keyword in the hook and once in the body. Do not keyword-stuff; AI engines and platform ranking both penalize it and it reads badly. Natural language wins.
- **Front-load on truncated surfaces.** On Shorts/Reels/TikTok the keyword must be inside the first line, before the fold, because that is often all that indexes and all anyone sees.
- **Hashtags carry the keyword cluster.** Use the primary keyword and 2 to 4 related terms as hashtags on the platforms that use them (not X).
- **On-screen text** (if you also spec the clip's caption burn-in) should show the keyword or the question; platforms OCR it and it reinforces the transcript signal.

This is consistent with the vault's canonical GEO/AEO guidance. For deeper keyword or answer-engine work, defer to those skills rather than reinventing: `marketing/seo/geo/SKILL.md` (GEO / AI-answer optimization, Share of Model, citation patterns, `marketing/reference/geo-playbook.md`), `marketing/seo/keywords/SKILL.md` (keyword research, clustering, intent), and the `claude-seo:seo-geo` agent (passage-level citability, AI Overviews / ChatGPT / Perplexity optimization). This skill applies their principles at the clip-caption altitude; it does not duplicate them.

### Keyword research note

Default is transcript-derived: the primary keyword and question come straight from what the clip says. That is enough to ship. If you want to validate search demand or find a higher-volume phrasing AND a tool is readily available, the vault has DataForSEO (`marketing/seo/seomachine/`, `claude-seo:seo-dataforseo` agent) and Ahrefs (`utilities/api/ahrefs-api`, `marketing/reference/ahrefs-tools.md`) access. Use them only for a quick check, not a full keyword project, unless the owner asks. Do not block shipping a caption on keyword research.

## Per-platform format

Caps are pulled live from `marketing/create/reference/character-limits.md`. The numbers below are the working targets, not the source of truth; if they disagree, the reference file wins.

| Platform | Hard cap | Compose to | Hook fold (chars before truncation) | Hashtags | Style |
|---|---|---|---|---|---|
| LinkedIn | 3,000 | 1,200-1,600 | ~140 mobile / ~210 desktop | 3-5, end of post | First line is the hook, then 2-4 short lines of context, then a soft question or takeaway. No numbering. No title header. |
| X / Twitter (`@owner`, Premium) | 25,000 | keep it short, 1-3 lines | first lines then "Show more" | none (no hashtags on X) | Punchy, one idea, conversational. No numbering. Brevity wins even though cap is huge. |
| YouTube Shorts caption | 100 | ~90 | ~60-70 in search | 1-3 tight tags | Title-like. Front-load the hook keyword. Shorts caption is basically a title, keep it dense. |
| TikTok caption | 4,000 | 100-150 | ~80-100 | 3-5, native (#fyp sparingly) | Native, casual, curiosity gap. First ~80 chars carry it. |
| Instagram Reels caption | 2,200 | 125-150 | ~55 before "more" | 3-5, end of caption or first comment | Hook in first line before the fold. Warmer than X, tighter than LinkedIn. |

The clip is the same across platforms; only the words change. The fold column is the most important constraint: on Reels and Shorts almost no one expands, so the hook must land in the first line.

## House voice and hard rules

Encoded here so this skill is self-contained. These override any generic caption instinct.

- **No em dashes anywhere.** Not in captions, not in hashtags, not in this file. Use commas, periods, colons, or restructure. This is a P0 vault rule.
- **No numbering on X posts.** Never open an X post with "1." or number a list. (memory: `feedback_x_no_numbers_in_content`)
- **No title header on social posts.** Do not prefix a caption with a bold title or "Topic:" line. The hook IS the opener. (memory: `feedback_social_no_title_header_platform_qa`)
- **No robotic transitions.** No "In this clip", "Here's the thing", "Let's dive in", "Without further ado". Start on the idea.
- **Vary the opener.** Do not reuse the same hook pattern across clips in a batch. Check the last few captions for the account before writing (scan `Efforts/Work/Create/` for recent posts if writing as the owner).
- **No sensitive business data.** Never put ARR, MRR, revenue, churn, customer counts, deal sizes, internal metrics, or team size in a caption. Use relative framing only, and only figures the owner has approved.
- **YourProduct is live in clips.** Clip captions may name and describe YourProduct. Every YourProduct copy rule still applies; small inexact wording is not a finding (rule `marketing-copy-performance-first`).
- **Match the speaker's voice.** If it is the owner's clip, short, declarative, peer-to-peer, no hype. If it is a company clip, follow the YourCompany social voice (check product-brain if positioning is unclear).
- **Hashtags are per-platform** (table above), not copied across. X gets none.

## QA checklist (run before presenting)

- [ ] Primary keyword and target question chosen from the transcript and stated at the top of the deliverable.
- [ ] First sentence directly answers the target question (AEO), with the primary keyword verbatim and early.
- [ ] Keyword placed in the surfaces that index: YouTube title + first line + tags, TikTok/Reels/Shorts first line and on-screen text, and it matches what the speaker says in the clip.
- [ ] Keyword appears verbatim but is NOT stuffed (once or twice, natural language).
- [ ] Hook lands in the first line, before the fold, on every platform.
- [ ] Each platform caption is distinct, not a paste of one master caption.
- [ ] Character count verified under cap for each platform (`character-limits.md`).
- [ ] Zero em dashes (grep the drafts for U+2014).
- [ ] No numbering on the X variant.
- [ ] No title header / no "In this clip" opener.
- [ ] Hashtag rules correct per platform (X none; others 3-5 native).
- [ ] No sensitive business metrics.
- [ ] Opener does not repeat a recent caption for the same account.
- [ ] CTA (if any) fits the platform and is not pushy.

## Worked examples

Source clip (illustrative): a 40-second cut where the owner says "Most companies buy AI tools before they've written down a single process. You're automating chaos."

**Keyword / AEO target extracted from the transcript (step 1, done first):**
- Primary keyword: `AI process automation`
- Target question (AEO): "Should you automate a process before documenting it?"
- Secondary / long-tail: `automating chaos`, `document process before automating`, `AI workflow automation`
- The clip's spoken words already contain the topic, so transcript-derived is enough; no tool needed.

Note the keyword-threading: the first sentence answers the target question directly, and `AI process automation` appears verbatim and early on the indexing surfaces (YouTube title, first lines). Before/after on the LinkedIn opener shows the change: BEFORE (keyword-blind) "Most companies buy AI tools before writing down a single process." AFTER (keyword + question threaded) "Should you automate a process before documenting it? No, that is just AI process automation on top of chaos."

**LinkedIn**
```
Should you automate a process before documenting it? No.

Buy AI tools before you have written down a single process and you get AI process automation running on top of chaos. Faster chaos, but still chaos.

The order matters: document the process, then decide what an agent should own. The tool is the last step, not the first.

Where are you in that order right now?

#AIProcessAutomation #Operations #WorkflowAutomation
```

**X**
```
Should you automate a process before documenting it?

No. That is just AI process automation on top of chaos. Faster, but still chaos.

Document first. Automate second.
```

**YouTube Shorts caption**
```
AI process automation: document before you automate #AIautomation #workflow
```

**TikTok**
```
AI process automation only works if you document the process first, otherwise you are just automating chaos. #aiautomation #processautomation #startups #founders
```

**Instagram Reels**
```
AI process automation on top of an undocumented process is just automating chaos. Document first, automate second.

The order is what most teams get backwards.
#AIprocessautomation #operations #founders #workflowautomation
```

Note how the primary keyword (`AI process automation`) and the target question survive every platform, sit early on the surfaces that index, and match what the speaker actually says in the clip, while length, tags, and tone still shift per platform and no variant is a copy of another.

## Error handling

| Failure Mode | Detection | Recovery |
|---|---|---|
| No transcript available | user gave only a topic | Ask for the transcript or the clip; write from topic only as a clearly-labeled draft if pushed |
| Clip shows/names YourProduct | transcript or clip description mentions YourProduct | STOP, flag to the owner, do not caption around it |
| Over-cap caption | `wc -c` exceeds cap in character-limits.md | Redraft tighter; never present over-cap |
| Reference file unreadable | Read fails on character-limits.md | Warn, use table above as fallback, note it is unverified |
| Ambiguous platform set | platforms not specified | Default to LinkedIn, X, Shorts, TikTok, Reels and say so |

## Related

- `marketing/create/tweet`, `marketing/create/linkedin`, `marketing/create/instagram`, `marketing/create/tiktok` - full per-platform post skills (a clip caption is the short-form cousin)
- `marketing/channels/social/blotato-post` - the publish/schedule path
- `marketing/create/video` - producing the clip itself
