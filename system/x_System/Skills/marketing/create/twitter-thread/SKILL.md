---
name: twitter-thread
description: Twitter/X thread creation for the owner's account. Treat `X thread`, `Twitter thread`, and `tweet thread` as the same request. Enforces hard per-tweet character cap (25,000 X Premium long-post) at compose time per marketing/create/reference/character-limits.md. Brevity per tweet is a creative recommendation, not a hard cap.
argument-hint: [topic]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch, mcp__blotato__blotato_create_post, mcp__blotato__blotato_list_accounts, mcp__blotato__blotato_get_post_status
deps: [slack-api, teams-api]
version: 1.7
last_updated: 2026-08-28
exportable: true
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel x --locked <file of their own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

> **Anti-slop gate:** every draft under the owner's name passes `marketing/voice-lab/scripts/voice_lab.py slop` after every revision, before any code, card or publish. Judge-based, two samples, either FAIL vetoes. `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without a PASS receipt for the exact bytes. Details: `marketing/voice-lab/SKILL.md`.

# Sub-skill: Twitter Threads

## P0: Build from researched winners, never agent judgment

Rule: never create posts from the agent's own judgment. Study the frameworks, structure and hook patterns of researched posts. Write original copy grounded in the owner's experience.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Identify the researched patterns behind each drafting choice. Develop an original hook and angle for the owner's material.
- Use the example's length, pacing and format as references when planning the thread.
- Record the source link, views, follower count and relevant structural patterns below each draft. Credit any quotations or distinctive borrowed ideas in the published copy.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.


Create multi-tweet threads for the owner's X/Twitter account. Treat `X thread`, `Twitter thread`, and `tweet thread` as the same request. Longer-form storytelling and deep dives in thread format.

## Default Post-Writing System (canonical)

The owner-personal-brand threads follow the default post-writing system: source ideas from real vault/business/CRM material, run them through the idea-quality playbook, apply the QA discipline, and write in the owner's voice. Cross-surface doctrine: `marketing/create/reference/post-writing-system.md`. The X-specific rules below (no thread-position numbering, no hashtags, per-tweet 25,000 cap) layer on top. The `leverage` handling in that doctrine applies here (banned as filler verb, allowed as the operational-leverage noun).

## YourProduct is live: name it freely

YourProduct is launched and fully live. Posts, threads, articles, comments and captions from this skill may name and describe YourProduct on every platform. Every YourProduct copy rule still applies (introduce YourProduct fresh to new audiences, no "no credit card", approval never the headline, verified claims only), and nothing posts under the owner's name without their approval of the exact post.

## P0: No title/subject/header line + mandatory platform-format QA

X posts (single posts and the first tweet of a thread) and LinkedIn posts are BODY-ONLY. They must NEVER open with a subject line, a header, a blog-style title, or a label like `X 3:` or `The nudge that was wrong...`. The post starts with the first line of the body (the hook). Blog and newsletter titles belong only on the blog, never on a social post. If a draft you are handed (from the content pipeline, a conversation transcript, or another skill) has a title line above the body, STRIP it before posting and post from the body.

Mandatory pre-post platform-format QA, run for EVERY post before the post call:
1. No title, subject, header, or label line at the top. The first line is the hook, not a heading.
2. Length is valid for THIS platform's cap.
3. X: no thread-position numbering (`1/`, `2/`, `1.`, etc.) in the visible copy.
4. Formatting and structure fit THIS specific platform (body-only social copy, not a blog post, not a doc, not an email).
5. No em dashes.

Ask explicitly before every post: is this the correct format and structure for the specific place I am posting to? If not, fix it first.

## Hard Character Cap (Compose-Time Enforcement)

This is a hard rule. Every tweet in the thread is checked individually. Never present an over-cap draft.

| Account | Hard cap per tweet | Compose to | Notes |
|---|---|---|---|
| **`@owner` (X Premium)** | **25,000** per tweet | 24,500 (50-char buffer) | This is the canonical per-tweet cap. There is no separate 280 default. Up to 50 long posts per thread. Brevity per tweet is a recommendation for thread cadence, not a structural cap. |

If the account has X Premium, each tweet in a thread can be up to 25,000 characters (otherwise standard 280-character limits apply). Per-tweet brevity is encouraged for cadence and readability, as a creative call within your account's tier limit.

### After every draft (initial AND every revision):

1. For EACH tweet in the thread: run `echo -n "$TWEET" | wc -c`
2. If any tweet > 24,500, split or trim that tweet. Do NOT present a thread with any over-cap tweet.
3. Record per-tweet counts in working doc YAML frontmatter:
   ```yaml
   tweet-counts:
     "1/": 245
     "2/": 268
     "3/": 251
   char-cap-per-tweet: 25000 # if X Premium; 280 on free tier
   char-cap-source: marketing/create/reference/character-limits.md
   ```

### Failure mode

If any tweet in the thread exceeds 25,000, do not present the thread. Split the tweet into two, trim it, or move the entire piece to an X Article (`marketing/create/x-article`).

## Before Writing

**Review recent content first:**
- Scan `Efforts/Work/Create/twitter-thread/` and `Efforts/Work/Create/tweet/` for the last 10 days of posts. Read them. Note topics, hooks, tone, and patterns to avoid repeating.

**Source from real material (default for the owner personal-brand threads):**
- Do not draft from a bare topic. Pull from real business/vault/CRM material first (five pillars, YourCompany/YourProduct strategy and real operating context, recent customer/sales calls, Slack and Microsoft Teams, shipped features, the seven source categories in the idea-quality playbook). Full source list and connector contract: the "Content Sourcing: Team Activity" table in `marketing/create/linkedin/SKILL.md`; use equal windows, independent coverage states, and cross-post deduplication.
- Convert raw material into a real idea: map to one of the owner's pillars, pick an `angle_type`, land the sharp sentence before drafting the thread spine.

**Load references:**
- `reference/copilot.md` (marketing copilot directives)
- `Atlas/Reference/Writing as Owner.md`
- `Efforts/Personal/Brand/owner-voice.md`
- `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` (mandatory for the owner personal-brand threads)
- `{reference_path}/{slug}-facts.md` (if product-specific, resolve from registry)

## Audience Rule

Write for someone who has never opened a terminal. If a tweet requires technical knowledge to land, rewrite it.

Translate every technical concept into a human outcome:
- "SSH into your Mac" -> "control your computer from your phone"
- "git push" -> "back it up to GitHub"
- "Claude Code" -> "my AI assistant"
- "iCloud sandbox" -> "Apple blocking the app from running"
- "process.cwd()" -> "find the folder it needs to run"

The insight should be universal. Technical detail is color, not the point. A non-technical reader should get the full value of every tweet.

## Keywords and Discoverability

Use trending terms as anchors so the thread gets found, but never let them be the only way to understand a tweet. A non-technical reader should still get full value from every post.

Before writing, identify the 2-3 tools, products, or topics most relevant to the thread's subject. Aim to work at least 2-3 of them in naturally across the thread. Name the tool, then immediately show what it does in plain English. "Claude Code, my AI coding assistant" not just "Claude Code."

To find what's currently trending, ask the owner which tools and topics are top of mind right now. Never bake a static list of tool names into this skill.

## Format Rules

- 5-12 tweets per thread (sweet spot: 7-10). Threads under 5 rarely justify the format. Over 12 risks losing readers unless the content is exceptional.
- Each tweet caps at 25,000 (Premium long-post). Aim for short, punchy tweets for thread cadence; long-post tweets are allowed when an individual beat genuinely needs the room.
- First tweet is the hook. It determines 80-90% of the thread's success. It must work as a standalone tweet.
- Make 1-2 tweets in the thread quotable without context so they spread independently via quote-tweets
- Add a visual (image, screenshot, chart) every 3-4 tweets. Tweets with images get ~35% more retweets.
- Write in first person ("I") not third person. First-person threads get ~23% more engagement.
- Create mini-cliffhangers between tweets to pull readers forward ("Here's what happened next." / "But that wasn't the real problem.")
- For system/build threads, use the **Announce > Detail > Surprise Outcome** micro-story: 2-3 tweets per feature (what it does > how it works > who actually uses it / what surprised you)
- Embed one **quotable one-liner** mid-thread: a quip, confession, or bold principle that works as a standalone tweet with zero context
- For threads showcasing systems with many parts, end with a **rapid-fire closing list** ("Ok, more stuff. [8 bullet items].") to signal scale and momentum
- Use **short bridging tweets** (1-2 sentences) between detailed tweets to control pacing and create breathing room
- When listing hard rules or constraints inside a tweet, format them as short bullets with NEVER/ALWAYS caps for scannable emphasis
- Number tweets "1/" through "N/" in the working copy draft for reference during editing. **Strip the numbering before publishing.** The live tweets must NOT include "1/", "2/", "(1/11)", a leading "1." or "2)", a "Thread: N" header, or any thread-position numbering. This is a P0 HARD GATE enforced at publish time: `x_System/Skills/utilities/api/blotato-api/scripts/post.py` blocks any `--platform twitter` send whose tweets carry position numbering (exits rc=2, nothing posts). See the blotato-api SKILL.md "P0 HARD GATE" section. If you publish via that script (the standard X path), a numbered thread will be refused. Strip the numbers, do not rely on remembering to. Rule set after a numbered thread once shipped live by mistake.
- No hashtags
- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.
- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.
- Last tweet: real landing, implication, lesson, question worth answering, or CTA
- Optimize for bookmarks. Threads that provide save-worthy utility (frameworks, step-by-step processes, concrete numbers) get bookmarked, which triggers algorithmic amplification.

## Thread Structure

```
1/ [HOOK: The boldest claim or most surprising detail. This tweet alone should make someone want to read the rest. 3 seconds to earn the click.]

2/ [CONTEXT: Set the scene. What happened, why it matters, or what prompted this. Establish credibility.]

3/ [POINT 1: First key insight, lesson, or step. Specific detail. End with a curiosity gap into the next tweet.]

4/ [VISUAL BREAK: Pair this tweet with an image, screenshot, or chart. Concrete proof point.]

5/ [POINT 2: Second insight. Build on the previous tweet. Make this one quotable without context.]

6/ [POINT 3: Third insight. Often the most surprising or counterintuitive.]

7/ [PROOF: Real numbers, real example, real screenshot. This is where credibility lives.]

8/ [VISUAL BREAK: Another image or chart if available. Data or before/after.]

9/ [TAKEAWAY + CTA: One sentence summary. Then: follow for more, reply with your experience, or link to resource. Prompt bookmarks by making it reference-worthy.]
```

## First-Principles Thread Pattern

Use this occasionally when a topic needs more rigor than a single tweet but less sprawl than a blog post. Most threads should not use the full pattern.

```
1/ [Claim: the market has this backwards.]
2/ [Definition: the key word is being used sloppily.]
3/ [Distinction: X and Y look similar but are different.]
4/ [Mechanism: here is what actually happens through time.]
5/ [Concrete example: one simple scenario that makes it obvious.]
6/ [Operating example: how this shows up inside companies.]
7/ [Test: if this is true, what should we see?]
8/ [Takeaway: the original claim, now earned.]
```

Rules:

- Each tweet should do one job: claim, definition, distinction, mechanism, example, test, or takeaway.
- Do not pack the whole argument into every tweet.
- Use one quotable distinction mid-thread.
- Make the concrete example simple enough that a non-technical reader gets it.
- Keep the owner's operator voice. No academic throat-clearing.
- Do not force this structure into story threads, system reveal threads, or simple lessons threads.
- In a month of threads, one first-principles thread is usually enough unless the owner is intentionally building a flagship category narrative.

## Thread Types

| Type | Structure | When to use |
|------|-----------|-------------|
| How I built X | Hook > problem > approach > steps > results | Sharing a system or process |
| Lessons from Y | Hook > context > lesson 1 > lesson 2 > lesson 3 > real landing | Reflecting on experience |
| Breakdown | Hook > thing being analyzed > point > point > point > takeaway | Analyzing a trend or product |
| Story | Hook > beginning > middle > turning point > end > lesson | Narrative with business insight |
| Myth-busting | Hook (the myth) > why people believe it > the reality > evidence > what to do instead | Contrarian takes |
| System reveal | Hook (scale claim) > wildest thing > feature micro-stories > rapid-fire closing list | Pulling back the curtain on a system or platform you've built |
| First-principles argument | Claim > definition > distinction > mechanism > example > test > takeaway | Turning a lazy market belief into a clearer operating model |

### System Reveal Pattern (Deep Dive)

Use this when showcasing a built system, platform, or process with multiple components. Each notable component gets a 2-3 tweet micro-story:

```
1/ [HOOK: Scale + specificity. Exact numbers, "here's a thread of highlights"]

2/ [WILDEST ONE: Lead with the most surprising or counterintuitive feature. "The wildest one:"]

3/ [SAFETY / HOW IT ACTUALLY WORKS: Immediately follow the bold claim with the guardrails or mechanism. Credibility lives here.]

4/ [NON-OBVIOUS OUTCOME: Who uses it, what happened, what surprised you. "The top users weren't engineers."]

5-N/ [FEATURE MICRO-STORIES: Repeat the Announce > Detail > Surprise Outcome pattern for 2-4 more features. Each gets 1-2 tweets.]

N-1/ [QUOTABLE ONE-LINER: A single tweet that is pure voice. A quip, a principle, or a confession. "It is either the worst idea in the world or genius."]

N/ [RAPID-FIRE CLOSING LIST: "Ok, more stuff." + 5-10 bullet items of things still coming or just shipped. Signals momentum and volume.]
```

**Micro-story rules:**
- Announce: one sentence stating what the feature does
- Detail: the mechanism, safety gate, or hard rule (use bullet lists with NEVER/ALWAYS for emphasis)
- Surprise outcome: the unexpected result, the non-obvious user, or the counterintuitive finding

## Hook Patterns for Tweet 1/

| Pattern | Example |
|---------|---------|
| Outcome first | "1/ We replaced [N] hours/week of manual work with an AI agent. Here's the exact setup:" |
| Myth + correction | "1/ Everyone says AI agents need massive training data. Wrong. Ours runs on a 50-page Obsidian vault." |
| Time compression | "1/ [N] years building one company. Here are the 7 things I'd do differently:" |
| Specific number | "1/ $[X]/month buys you a full-time AI employee. Here's what it actually does:" |
| Scale claim | "1/ We've been building [X] with [specific numbers]. Lots done, more to do. Here's a thread of highlights." |

## Algorithm Performance Gate (Mandatory)

X ranks threads by predicted engagement. Tweet 1 determines 80-90% of reach, but the thread's bookmark and reply triggers determine how far it travels. Deep reference: `x_System/Skills/utilities/directories/claude-skills/twitter-algorithm-optimizer/SKILL.md` and `x_System/Skills/utilities/skills-library/marketing-skill/x-twitter-growth/SKILL.md`.

### Signal Weights (What the Algorithm Rewards)

| Signal | Weight | Where to build it into the thread |
|--------|--------|-----------------------------------|
| Replies received | Very high | Tweet 1 takes a position or asks a question; mid-thread tweet invites reply; final CTA asks for experience |
| Bookmarks | High | Embed a framework, numbered list, or specific-number takeaway the reader will want to save |
| Profile visits | High | Tweet 1 uses curiosity gap ("here's the exact setup") without giving away the punchline |
| Time-on-tweet | High | Line breaks, short bridging tweets, one-beat-per-tweet pacing |
| Retweets / Quotes | Medium | At least one quotable one-liner mid-thread that stands alone |
| Link clicks | Penalized | Never put a link in any tweet body; if linking, reply-to-self with the link after publish |

### Reach Killers (Hard No)

- Link in any tweet body (post thread first, then reply with link)
- Editing tweets within 30 min of posting
- Publishing then going offline (kills the first-hour reply window that drives amplification)
- Inconsistent quality across tweets (one weak tweet tanks the thread's ranking)
- Thread bait ("THREAD:", "Mega thread", "A thread about...")
- Off-brand topic pivots without explicit signal (confuses TwHIN mapping)

### 4-Question Optimizer Pass (Run on Tweet 1, Then on the Thread as a Whole)

1. **Reply trigger:** does the hook (and the final tweet) invite a reply? Position, question, incomplete thought, or debate hook?
2. **Retweet trigger:** is there at least one tweet a follower would share to represent themselves?
3. **Bookmark trigger:** does the thread deliver save-worthy utility (framework, specific numbers, checklist, step-by-step)?
4. **Negative signal risk:** any block/report risk, off-brand pivot, thread bait, or engagement bait?

Tweet 1 must hit at least one of 1-3 strongly. The thread as a whole must hit at least two of 1-3. If signal 4 hits anywhere, rewrite.

## Banned AI Structures

These structures make threads sound generated even when each tweet is clean:

- Mirror openings: do not restate the topic in tweet 1. Open with a scene, tension, number, decision, or specific fact.
- Three-point sermons: do not force the thread into intro, point one, point two, point three, summary. Use the structure the idea actually needs.
- Bookend summaries: do not end by summarizing the thread. End with the real next thought, a sharp lesson, a question worth answering, a specific CTA, or just stop.
- Balanced both-sides hedges: do not force fake balance. Take a position when the evidence supports one.
- Question-then-answer filler: do not ask a generic question and answer it immediately. Build context first if the question matters.
- Ascending excitement: do not make every list climb to "most importantly." Put the strongest point where it naturally belongs.
- Negative parallelism: avoid formulaic "not X, but Y" unless the contrast is genuinely sharp.
- Synonym cycling: do not rotate through formal synonyms to avoid repetition. Use the plain word again if it is the right word.

## Banned Internal Framing Vocabulary

Hard rule. Internal framing vocabulary must never appear in tweet body copy. Words and phrases the content production system uses to describe itself (angle types, pillar names, scoring labels, five-decisions framework labels, skill-internal process terms) sound natural to a writer-in-process and immediately wrong to a reader. Threads are especially exposed because each tweet is read in isolation.

Canonical list, with allowed-borderline-words and a mechanical check pattern: `x_System/Skills/marketing/create/reference/banned-internal-vocabulary.md`.

The most-failed literals to scan for before presenting any thread:

- `scar` / `scars` (from the `personal-scar` angle_type)
- `teardown` (when used as a framing move, not a real product teardown)
- pillar labels in body: the names of the owner's content pillars from `x_System/Assistant/content/pillars.md`
- five-decisions labels in body: `specific thing`, `misunderstanding`, `sharp sentence`, `reader payoff`, `distribution hook`
- skill-internal: `humanizer`, `load-bearing`, `structural-frame`, `the owner-only`, `operator over marketer`, `concrete over abstract`
- self-referential bridges: `Two scars, one shape`, `Two scales, one story`, any `Two X, one Y` where X is a writer-meta noun

Run the grep check from the canonical file and surface any hit before shipping. Do not assume the reader will not notice.

## Public Writing Quality Gate

Before presenting a thread for review, check:

- Could anyone have written this? If yes, add the owner's specific story, number, company, date, or opinion.
- Does tweet 1 restate the topic? If yes, rewrite it around a scene, tension, number, or decision.
- Does the last tweet summarize the thread or drift into motivation? If yes, cut it or replace it with the real next thought.
- Is every factual claim supported by a known source from the vault, CRM, Drive, Gmail, or a linked external source?
- Would the owner say this out loud to a smart friend? If not, simplify it.
- Does it include at least one human marker: a specific number, named person or company, exact date, concrete tool, unresolved question, or direct opinion?

### Link Handling

If the thread references a link (post URL, blog, resource), do NOT embed it in any tweet. After the thread is live, reply to tweet 1 with: "Link in reply: {url}". This preserves reach.

## Publishing

This sub-skill is for drafting. When the user wants the thread posted live, publish via `x_System/Skills/utilities/api/blotato-api/scripts/post.py` (the GATED path), NOT the Blotato MCP tools.

WHY: `scripts/post.py` enforces the P0 X-numbering hard gate; the `blotato_create_post` MCP tool does NOT, so publishing through the ungated MCP path can let numbered threads slip through. Always use the script for X so the gate fires.

Preferred flow:
- Draft the full thread here
- Strip ALL tweet numbering from the publish copy (see Format Rules; numbering is for drafts only)
- Get explicit approval on the exact tweet sequence
- Publish each tweet as a repeated `--text` arg (the script threads them via `additionalPosts`):
  ```bash
  python3 x_System/Skills/utilities/api/blotato-api/scripts/post.py \
    --platform twitter \
    --media "<lead image url>" \
    --text "<tweet 1>" \
    --text "<tweet 2>" \
    --text "<tweet N>"
  ```
  If any tweet still carries thread-position numbering, the script exits rc=2 and posts nothing. Strip the number and rerun.
- For scheduled threads, add `--schedule "<ISO 8601>"` or `--next-slot`.

If the script is unavailable, stop and report it. Never publish through the `blotato_create_post` MCP tool: it skips the writing-system, voice, tracking-link and numbering checks that `post.py` runs.

### Post-Publish Thread Verification (Mandatory)

After publishing, verify the full thread is live. X threads are self-replies, so all tweets after the first appear as replies to the previous tweet.

**How to verify:**
1. Call `blotato_get_post_status` with the `postSubmissionId` to confirm `status: "published"` and get the `publicUrl`
2. Navigate to the `publicUrl` in Playwright
3. **Important: X hides thread replies from logged-out users.** The logged-out view will only show tweet 1. This does NOT mean the thread failed. To verify the full thread:
   - Check the reply count on tweet 1. If the thread has N tweets, expect at least N-1 replies (the self-replies that form the thread)
   - Use `blotato_get_post_status` as the authoritative source. If Blotato reports `published` for a thread with `additionalPosts`, the full thread was posted
   - If the owner can see the thread from their logged-in account, trust that over a logged-out browser check
4. Never report a thread as broken or incomplete based solely on a logged-out browser view. Always cross-reference with Blotato status and reply count before making that claim.

## QA Checklist (Mandatory Pre-Publish Gate)

Run every check before posting. Do not publish until all items pass. If a check fails, fix it and re-run. Report the full checklist results to the user before requesting publish approval.

### Structure & Length
- [ ] Total thread length is 5-12 tweets (sweet spot: 7-10)
- [ ] Every tweet is under 24,500 characters (X Premium 25,000 cap with buffer; run exact character count, not estimates). Brevity per tweet is still recommended for cadence.
- [ ] Tweet numbering ("1/", "2/", etc.) is stripped from the publish copy (numbering is for drafts only)
- [ ] Each tweet conveys exactly one idea or beat (no multi-idea tweets)
- [ ] Thread advances from setup to payoff without repeated points or filler

### Hook (Tweet 1)
- [ ] Tweet 1 works as a standalone tweet you would retweet on its own (3-second hook test)
- [ ] Hook uses a proven pattern: outcome first, myth + correction, time compression, or specific number
- [ ] Hook avoids weak openers: "A thread about...", "Some thoughts on...", "Thread:", or leading with self-promo
- [ ] Hook makes a specific promise or claim the thread delivers on

### Flow & Readability
- [ ] Each tweet connects logically to the next (transitions, cliffhangers, curiosity gaps)
- [ ] Thread builds momentum (each tweet earns the click to the next)
- [ ] Consistent tweet length and format throughout (no jarring shifts from 50 chars to 270 chars)
- [ ] No walls of text. Line breaks used for breathing room inside tweets
- [ ] Written in first person ("I")
- [ ] Tone is consistent throughout (no jarring voice shifts)

### Audience & Accessibility
- [ ] Every tweet lands for someone who has never opened a terminal (audience rule)
- [ ] Technical tools are named and immediately explained in plain English ("Claude Code, Anthropic's AI coding tool" not just "Claude Code")
- [ ] The insight in each tweet is universal, not gated behind technical knowledge

### Engagement & Discoverability
- [ ] At least one tweet contains a concrete number, real example, or named proof point
- [ ] At least 1-2 tweets are independently quotable without thread context (spread via quote-tweets)
- [ ] Last tweet closes with a real landing: implication, lesson, sharp question, specific CTA, or prompt to reply/bookmark, not a summary
- [ ] Thread provides save-worthy utility (frameworks, numbers, process) that triggers bookmarks
- [ ] At least one tweet mid-thread invites a reply or asks a question to spark conversation
- [ ] 2-3 trending tools/products/topics are woven in naturally for discoverability
- [ ] The draft passes the Public Writing Quality Gate
- [ ] The draft avoids the Banned AI Structures section, especially mirror openings, three-point-sermon structure, and bookend-summary endings
- [ ] The draft passes the Banned Internal Framing Vocabulary check. No `scar`/`scars`, no pillar labels, no five-decisions framework labels, no skill-internal process vocabulary in any tweet body. Run the grep pattern from `marketing/create/reference/banned-internal-vocabulary.md` and resolve every hit.
- [ ] **If the thread mentions your company**, the draft passes your brand framing check. No tenure-based authority claims such as founding years or "for ten years"; no words like veteran, established, legacy, longstanding, incumbent or battle-tested.. Authority comes from CAPABILITY, not tenure. Run the grep pattern from `marketing/create/reference/yourco-brand-framing.md` and resolve every hit.
- [ ] The thread includes at least one human marker: a specific number, named person/company, exact date, concrete tool, unresolved question, or direct opinion

### Algorithm Performance Gate
- [ ] Ran the 4-Question Optimizer Pass on Tweet 1 (at least one of reply / retweet / bookmark triggers hits strongly)
- [ ] Ran the 4-Question Optimizer Pass on the thread as a whole (at least two of 1-3 hit)
- [ ] No link in any tweet body (queued as self-reply after publish if needed)
- [ ] Posting plan: author is online for the first hour after publish to drive early engagement
- [ ] No thread bait ("THREAD:", "Mega thread", etc.); no engagement bait ("RT if you agree")

### Visuals
- [ ] Images placed every 3-4 tweets where available
- [ ] Image dimensions are correct for X (**1600x900 or 16:9 ratio**). Never reuse LinkedIn 4:5 portrait images.
- [ ] If cross-posting from LinkedIn, a separate 16:9 image was generated for X (same concept, landscape composition)
- [ ] Image content matches the tweet it accompanies (no mismatched references)
- [ ] Image references in the draft correspond to actual generated assets (not placeholders from other platforms)

### Formatting Rules
- [ ] No hashtags in any tweet
- [ ] No em dashes (---) anywhere in any tweet. Zero exceptions.
- [ ] No "thread bait" phrasing ("THREAD:", "A thread on...", "Mega thread")
- [ ] No broken links or unverified URLs

### System Reveal Threads (if applicable)
- [ ] Hook uses exact numbers (not "many" or "lots")
- [ ] "Wildest one:" or equivalent superlative reveal appears early in the thread
- [ ] Each featured component follows Announce > Detail > Surprise Outcome (non-obvious outcome, not just description)
- [ ] At least one quotable one-liner is embedded mid-thread (works alone without context)
- [ ] Thread closes with a rapid-fire list or momentum signal if there's more to cover

### Final Verification
- [ ] Full thread proofread for spelling, grammar, and punctuation
- [ ] No duplicate information across tweets (dedup check)
- [ ] Working copy saved to `Efforts/Work/Create/twitter-thread/YYYY-MM-DD {Title}.md` with all drafts in Draft History
- [ ] Publish copy uses `additionalPosts` format (text only, no numbering)

## Working Document (Mandatory)

Every Twitter thread must be saved as a working document at:

`Efforts/Work/Create/twitter-thread/YYYY-MM-DD {Title}.md`

The document must include:
- YAML frontmatter: `date`, `status` (draft/published), `platform: X`, `type: thread`, `content-idea` (if linked)
- Full thread with numbered tweets
- Notes on any quote tweet targets or context

Create this document when drafting begins. Update `status` to `published` with the post URL when confirmed live.

## Related

- `reference/channels.md` > Twitter/X
- `marketing/create/tweet/SKILL.md` (for standalone tweets)
- `x_System/Skills/utilities/api/x-api/SKILL.md` (for live posting)
- Parent skill: `marketing/SKILL.md`

[[Work]]

## Personal Brand Content System Integration

When content is for the owner personal brand, integrate with:
- `Efforts/Personal/Brand/Content Ideas - Master.md`
- `x_System/Skills/personal/content-ideas/SKILL.md`

Rules:
1. If the request is idea capture (for example "add this to content ideas"), log it in the master file before drafting. If it came from a specific article, social post, newsletter, report, or URL, the master idea line must include `trend_post:` or `source_post:`.
2. When this sub-skill produces a draft tied to an idea, move that idea to `drafting`.
3. When publishing is confirmed, move the idea to `published` with URL/date.
4. Keep the idea ID unchanged across statuses for traceability.
