---
name: tweet
description: Individual tweet / X post / Twitter post creation for the owner's account. Treat `X post`, `Twitter post`, `X tweet`, and `Twitter tweet` as the same request. Enforces hard character cap (25,000 X Premium long-post) at compose time per marketing/create/reference/character-limits.md.
argument-hint: [topic]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
deps: [slack-api, teams-api]
version: 1.5
last_updated: 2026-10-09
exportable: true
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel x --locked <file of their own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

> **Anti-slop gate:** every draft under the owner's name passes `marketing/voice-lab/scripts/voice_lab.py slop` after every revision, before any code, card or publish. Judge-based, two samples, either FAIL vetoes. `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without a PASS receipt for the exact bytes. Details: `marketing/voice-lab/SKILL.md`.

# Sub-skill: Individual Tweets

> **No UTM in social posts.** Every post, reply, first comment, quote post and caption uses the clean link with no utm_ tags, on every platform and account. Ads and emails keep their own rules. Enforced by `voice-lab/scripts/social_checks.py` in `voice_lab.py slop` and `blotato-api/scripts/post.py`. Rule no-utm-in-social-posts.

> **Every relevant skill before any social post.** Run `voice_lab.py voice --channel <platform> --brand <brand>` (brand flag for any YourProduct copy). It prints the voice guide, this platform skill, the writing-systems, publishing and Blotato skills and the YourProduct brand files, and records them. Read and run every step. `voice_lab.py slop` refuses a social post whose receipt lacks them. Lock only lines the owner wrote as copy, never an instruction they gave a worker (for example, an internal direction given to a writer is an instruction, not approved copy to open a draft). Rule every-skill-before-social-post.


## P0: Build from researched winners, never agent judgment

Study successful posts to identify effective frameworks, structures and opening techniques. Write original copy grounded in verified material.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Document the research behind each structural choice and develop original hooks and angles.
- Use successful examples to inform length, structure and media choices.
- Each draft cites its source under it: link, views and follower count, and which framework, structure and hook it borrows.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.


Create standalone tweets for the owner's X/Twitter account. Treat `X post`, `Twitter post`, `X tweet`, and `Twitter tweet` as the same request. One idea, one tweet, maximum impact.

## Default Post-Writing System (canonical)

The owner-personal-brand tweets follow the default post-writing system: source ideas from real vault/business/CRM material (not a headline or recap), run them through the idea-quality playbook, apply the QA discipline, and write in the owner's voice. Cross-surface doctrine: `marketing/create/reference/post-writing-system.md`. The X-specific rules below (compression, algorithm gate, no numbering, no hashtags, 25,000 cap) layer on top of it. The `leverage` handling in that doctrine applies here too (banned as filler verb, allowed as the operational-leverage noun).

## YourProduct is live: name it freely

YourProduct is launched and fully live. Posts, threads, articles, comments and captions from this skill may name and describe YourProduct on every platform. Every YourProduct copy rule still applies (introduce YourProduct fresh to new audiences, follow current product positioning and pricing copy rules, verified claims only), and nothing posts under the owner's name without their approval of the exact post.

## Hard Character Cap (Compose-Time Enforcement)

This is a hard rule. Never present an over-cap draft. The check runs after every draft, not at post time.

| Account | Hard cap | Compose to | Notes |
|---|---|---|---|
| **`@owner` (X Premium)** | **25,000** | 24,500 (50-char buffer) | This is the canonical tweet cap. There is no separate 280 default. Brevity is still recommended for engagement, but it is a creative choice, not a structural cap. |

Check the owner's X tier: standard accounts are capped at 280 characters per post, while X Premium accounts support long posts up to 25,000 characters. If the owner has X Premium, do not artificially compress ideas to 280 characters unless brevity genuinely serves the post.

### After every draft (initial AND every revision):

1. Run exact byte count: `echo -n "$DRAFT" | wc -c`
2. If count > 24,500, redraft tighter. Do NOT present an over-cap draft.
3. Record verified count in working doc YAML frontmatter:
   ```yaml
   char-count: N
   char-cap: 25000
   char-cap-source: marketing/create/reference/character-limits.md (verified 2026-05-01)
   ```

### Failure mode

A draft that exceeds 25,000 is a research note, not a tweet. Tighten, split into a thread (`marketing/create/twitter-thread`), or move to an X Article (`marketing/create/x-article`).

## Before Writing

**Review recent content first:**
- Scan `Efforts/Work/Create/tweet/` for the last 10 days of posts. Read them. Note topics, hooks, tone, and patterns to avoid repeating.

**Source from real material (default, not optional for the owner personal-brand tweets):**
- Do not draft from a bare topic or headline. Pull from real business/vault/CRM material first: the owner's pillars, YourCompany/YourProduct strategy memories and real operating context, recent customer/sales calls, Slack and Microsoft Teams threads/chats, shipped features, and the seven source categories in the idea-quality playbook. See the "Content Sourcing: Team Activity" table in `marketing/create/linkedin/SKILL.md` for the full source list, including equal-window connector coverage, cross-post deduplication, and independent failure handling.
- Convert the raw material into a real idea before drafting: map it to one of the owner's pillars, pick an `angle_type`, and land the sharp sentence. If the sharp sentence is weak, sharpen the idea, do not polish a weak tweet.

**Load references:**
- `reference/copilot.md` (marketing copilot directives)
- `Atlas/Reference/Writing as Owner.md`
- `Efforts/Personal/Brand/owner-voice.md`
- `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` (mandatory for the owner personal-brand tweets)

## P0: Claim ledger before any product post (truth validator)

Before presenting ANY draft that describes a product, a tool, a competitor, or a capability gap, build a claim ledger and show it with the draft. This applies to the owner's own projects too, and to copy the owner dictates themselves.

Scope: the ledger covers hard facts only, meaning what a third-party product can do, numbers, dates, customers, quotes and what an earlier post said. Include sales language whenever it implies a factual claim about availability, timing, scope or eligibility. Flag unsupported wording for revision.

For every such claim in the draft, record:

1. The claim, quoted from the draft.
2. Status: TRUE, FALSE, or NEEDS REWORDING.
3. The source that settles it, checked the SAME DAY: current official docs, changelog, help centre, or the live product. A memory, a previous draft, or what was true last quarter is not a source.

Rules:

- A claim about a third-party product (what Claude, Codex, ChatGPT, Slack, Notion and friends can or cannot do) MUST be verified against that vendor's current docs today. These products ship weekly; a limitation that was real three months ago is usually gone.
- A claim about one of the owner's own posts (what it said, whether it had a link, image or video, what a reply held, its numbers) MUST be checked against that post's own text and metrics, read the same day through `utilities/api/x-api/scripts/fetch_x.py --id`, and quoted in the ledger. A plan, note or earlier draft is not a source.
- A FALSE claim is blocked. Do not soften it, do not ship it, rewrite it to what is true.
- Never build a launch narrative on a competitor gap without checking the gap still exists. The honest angle is whatever sits in the real remaining gap.
- Show the ledger to the owner with the draft, not after they ask.


## Format Rules

- Cap is 25,000 (Premium long-post). Length is a creative choice, not a fixed target. Use the length the idea earns.
- Brevity still wins on engagement when the idea fits in a few lines. Do not pad. Do not rewrite a sharp short tweet to fill space.
- No hashtags (unlike LinkedIn)
- No emojis unless it adds meaning
- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.
- Conversational, compressed, punchy
- One idea per tweet. If you need more, write a thread or an X Article.
- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.

## Tweet Formulas

### Observation
State something true that most people haven't noticed.
```
Most companies hiring "AI engineers" are actually hiring prompt librarians.
```

### Hot take
Contrarian position, stated bluntly.
```
The best AI agent is a bash script with good error handling.
```

### Stat + insight
One number, one sentence of context.
```
We cut 40 hours/week of manual work with an AI agent that cost $200/month to run. The ROI math on agents is not close.
```

### Question
Genuine curiosity, not rhetorical.
```
What's the most boring task you'd automate first if you had a dedicated AI employee?
```

### Behind the curtain
One specific detail from building something real.
```
Today my AI agent triaged 47 emails, created 6 tasks, and drafted 3 replies before I finished my coffee. All from an Obsidian vault and Claude Code.
```

### Distinction
Separate two things people wrongly treat as the same.
```
AI access and AI context are not the same thing.

Access lets the agent touch tools.
Context tells it what matters.
```

### Cause versus symptom
Reverse bad causality in one clean move.
```
Your AI agent is not failing because the model is weak.

It is failing because the company has no memory for it to reason from.
```

### Mechanism
Explain the operating process, not just the conclusion.
```
Process breaks when work moves faster than memory.

Decisions happen in Slack.
Context gets buried.
The next person starts from zero.
That is why AI needs a company brain.
```

### Quote tweet / reply
Add one layer of insight to someone else's post. Don't just agree.

## Voice Rules

- Write like you're texting a smart friend, not composing literature
- If it sounds like a fortune cookie, rewrite it
- Specifics over generalities ("47 emails" not "dozens of emails")
- No thread bait ("Thread:" or "1/" on a standalone tweet)
- No self-promotion without substance

## Argument Compression Rule

X is where a deep argument becomes one sharp distinction, causal reversal, or mechanism.

Use this occasionally. Do not make every tweet a compressed first-principles argument. Some tweets should simply be observations, jokes, behind-the-scenes details, questions, or personal notes.

When this lens fits, do not summarize the whole essay. Extract the one sentence that makes the reader see the topic differently.

Frequency rule:

- In a run of 5 tweets, 1-2 can use distinction/cause/mechanism compression.
- At least one tweet in a run should usually avoid this lens completely.
- Never force it into a tweet that already works as a simple observation.

Good compression:

- "A late truck is a delay. A late phone call is a lost customer."
- "Nobody reads the tracking page. They read the first message you send."
- "Cheap freight is expensive the day it goes missing."

Bad compression:

- "Here are 7 lessons about AI, process, context, agents, automation, and the future of work."
- "Everything is changing fast and companies need to adapt."
- "AI is transforming workflows across the modern business landscape."

## Audience Rule

Write for someone who has never opened a terminal. If a tweet requires technical knowledge to land, rewrite it.

Translate every technical concept into a human outcome:
- "SSH into your Mac" -> "control your computer from your phone"
- "git push" -> "back it up"
- "Claude Code" -> "my AI assistant"
- "iCloud sandbox" -> "Apple blocking the app from running"

The insight should be universal. The technical detail is color, not the point.

## Keywords and Discoverability

Use trending terms as anchors so the tweet gets found, but never let them be the only way to understand the post. A non-technical reader should still get full value.

Before writing, identify the 2-3 tools, products, or topics most relevant to the tweet's subject. Name them naturally in the copy, then immediately show what they do in plain English. "Claude Code, my AI coding assistant" not just "Claude Code."

To find what's currently trending in this space, check `Atlas/Reference/Writing as Owner.md` for vocabulary preferences, or ask the owner which tools are top of mind right now. Never bake a static list of tool names into this skill.

## What Works on X

- Universal observations about building, AI, and systems that anyone can relate to
- Real numbers from real situations
- One-line lessons from years of building
- The human story behind the technical decision
- Outcomes anyone would want ("control my entire work system from my phone")

## What Doesn't Work

- Corporate announcements
- "Excited to announce..." anything
- Generic motivational content
- Multiple ideas crammed into one tweet
- Unnecessary links that distract from the post's one idea
- Jargon that requires a CS degree to understand

## Algorithm Performance Gate (Mandatory)

X ranks content by predicted engagement. Every tweet must be optimized for the signals that actually move reach. Deep reference: `x_System/Skills/utilities/directories/claude-skills/twitter-algorithm-optimizer/SKILL.md` and `x_System/Skills/utilities/skills-library/marketing-skill/x-twitter-growth/SKILL.md`.

### Published ranking weights (verified 2026-10-09)

X's current open-source Home Mixer defaults weight predicted probabilities, not raw engagement counts. Do not say that one copy-link share literally equals 40 likes. The model scores each viewer using `weight x predicted probability of action`.

| Predicted action | Default weight | Writing implication |
|--------|--------|----------------|
| Copy link | 20 | Make the post useful or specific enough to send outside X |
| Reply | 5 | Invite a substantive response, not generic engagement bait |
| Quote | 5 | Give readers a position worth adding their own view to |
| DM share | 5 | Create a clear "this is for someone I know" moment |
| Follow author | 4 | Demonstrate a repeatable point of view or expertise |
| Repost | 1 | Make the idea representational enough to share publicly |
| Like | 0.5 | Useful but comparatively weak |
| Profile click | 0 | Do not optimize for curiosity clicks alone |

A reply to an original post from a mutual follow receives a separate default boost of 15, for a combined reply weight of 20 in that case. Other signals also contribute, including dwell, clicks, media actions, and negative feedback. These parameters may change, so re-check the primary source before quoting exact weights in public copy.

Primary source: `https://github.com/xai-org/x-algorithm/blob/main/home-mixer/params/param.rs`. Scoring explanation: `https://github.com/xai-org/x-algorithm`.

### Reach and quality risks

- Do not claim that an external link is automatically penalized. The published default for predicted open-link action is positive but small at 0.2. Put a link in the first reply when the post should stand alone and maximize native engagement, not because the code proves a blanket penalty.
- Do not post and disappear when the post explicitly invites discussion. Respond to substantive early replies when practical.
- Do not use hashtags for the owner's posts. This is a voice rule, not a ranking claim.
- Do not tag accounts unless the mention is genuinely useful to the reader or subject.
- Avoid off-brand topic pivots that give the intended audience no reason to engage or follow.

### 5-Question Optimizer Pass

Before approving the tweet, answer each:
1. **Send trigger:** is this useful or specific enough that someone would copy the link or DM it to a particular person?
2. **Reply trigger:** does this invite a substantive reply through a real question, defensible position, or useful tension?
3. **Quote or repost trigger:** would a follower share this to represent themselves or add their own view?
4. **Follow trigger:** does this demonstrate a point of view or expertise worth hearing from again?
5. **Negative signal risk:** could this provoke blocks, reports, mutes, "not interested," an off-brand reaction, or obvious engagement-bait fatigue?

At least one of signals 1-4 must hit strongly. If zero hit, rewrite. If signal 5 hits, rewrite.

### Link Handling

If the post can stand alone, prefer putting a supporting link in the first reply so the main post remains focused on one idea. If the link is the subject or essential to understanding the post, include it in the body rather than implying an unsupported algorithm penalty. `x_System/Skills/utilities/api/x-api/SKILL.md` supports reply posting.

## Publishing

This sub-skill is for drafting. When the user wants the tweet posted live through the official X API, hand off to `x_System/Skills/utilities/api/x-api/SKILL.md`.

Preferred flow:
- Draft the tweet here
- Get explicit approval for the final text
- Hand off to `x_System/Skills/marketing/post/SKILL.md` for publishing via Blotato
- Fallback: `x_System/Skills/utilities/api/x-api/scripts/post_x.py` (official X API, OAuth 1.0a static keys, dry run default, approval gated)

## Image Rules

When a tweet includes an image, use **1600x900 (16:9 landscape)** dimensions. This is the native display ratio for X/Twitter. Never reuse LinkedIn images (4:5 portrait) for tweets as they get cropped badly in the feed.

If cross-posting LinkedIn content to X, generate a new image at 16:9 with the same concept adapted for landscape composition. See `marketing/post/SKILL.md` for the full platform dimension table and `marketing/create/image/SKILL.md` for generation workflow.

### Media option: page scroll recording video

Alongside a generated image, a tweet can carry a **page scroll recording**: build a web page for the idea (on your own site or local HTML page), record a smooth scroll of it, attach the recording as native video. Best when the idea is visual or long (gallery, progression, teardown, data page) and an image cannot hold it.

X spec: 16:9 at 1920x1080 (1:1 at 1080x1080 also works), 15 to 45s, silent autoplay so the page must read without sound.

```
python3 x_System/Skills/marketing/create/video/formats/page-scroll-recording/record_page_scroll.py \
  --url <page url> --duration 20 --out <path>.mp4
```

Format note, specs and open questions: `Efforts/Personal/Brand/Page Scroll Recording - Social Video Format.md`. This adds a media type only. Posting approval gates are unchanged.

## QA Checklist

Before finalizing a tweet, verify:
- [ ] It is one idea and lands cleanly without needing a thread to explain itself
- [ ] The character count leaves room for quote-tweets or replies unless extreme brevity is the point
- [ ] The opening words are strong enough to stop the scroll without sounding corporate
- [ ] There are no hashtags (---) anywhere, no unnecessary links, and no generic motivational filler
- [ ] **Banned Internal Framing Vocabulary check passed.** No `scar`/`scars`, no pillar names used as labels, no five-decisions framework labels (`sharp sentence`, `reader payoff`, etc.), no skill-internal process vocabulary (`humanizer`, `the owner-only`, etc.) in the tweet body. Tweets are highly exposed to this leak because every word counts. Canonical list with allowed-borderline-words is in `marketing/create/reference/banned-internal-vocabulary.md`.
- [ ] **YourCompany Brand Framing check passed (if tweet mentions YourCompany, YourCompany, or company.example).** Follow the company's current brand positioning rules and avoid off-brand framing or banned messaging angles. Canonical: `marketing/create/reference/yourco-brand-framing.md`.
- [ ] At least one concrete detail, number, or sharp observation makes the post feel earned
- [ ] The ending lands with conviction, curiosity, or tension instead of a flat informational stop
- [ ] **Algorithm Performance Gate:** ran the 5-Question Optimizer Pass and at least one of send / reply / quote-repost / follow triggers hits strongly
- [ ] **Reach and quality risks checked:** link placement is intentional, no hashtags, and the post is not published when the owner cannot engage with early substantive replies

## Working Document (Mandatory)

Every tweet must be saved as a working document at:

`Efforts/Work/Create/tweet/YYYY-MM-DD {Title}.md`

The document must include:
- YAML frontmatter: `date`, `status` (draft/published), `platform: X`, `content-idea` (if linked)
- Final tweet copy
- Notes (quote tweet target, reply context, etc.)

Create this document when drafting begins. Update `status` to `published` with the post URL when confirmed live.

## Related

- `reference/channels.md` > Twitter/X
- `marketing/create/twitter-thread/SKILL.md` (for multi-tweet content)
- `x_System/Skills/utilities/api/x-api/SKILL.md` (for live API posting)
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
