---
name: x-article
description: X (Twitter) Article creation for the owner's account. Treat `X article` and `Twitter article` as the same request. Long-form content with rich formatting, embedded media, and dedicated profile presentation. Requires X Premium (Basic tier $3/mo as of Jan 2026 is sufficient). No hard char cap on body; title cap is 100.
argument-hint: [topic]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, mcp__plugin_playwright_playwright__*
deps: [slack-api, teams-api]
version: 2.6
last_updated: 2026-12-22
exportable: true
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel article --locked <file of their own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

> **Anti-slop gate:** every draft under the owner's name passes `marketing/voice-lab/scripts/voice_lab.py slop` after every revision, before any code, card or publish. Judge-based, two samples, either FAIL vetoes. `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without a PASS receipt for the exact bytes. Details: `marketing/voice-lab/SKILL.md`.

# Sub-skill: X Articles

## P0: Build from researched winners, never agent judgment

Core rule: never create posts from agent judgment alone; only use frameworks, language, structure, and hooks from researched winning posts, constructing elements from proven examples rather than inventing new ones.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Every element (hook, line two, body structure, list, CTA, length) traces to a named winner. No invented hooks, angles or elements.
- Match the winner's full length and structure (line count, paragraphs, lists, video, CTA, links), not a shortened version.
- Each draft cites its source under it: link, views and follower count, and which framework, structure and hook it borrows.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.

## Idea generation: reverse-engineer a winning post

Reverse-engineering viral X Articles is the preferred system for idea generation, favoring reader-focused "How to" titles over diary-style headlines.

Use this method whenever the owner shares a strong X post or Article, or asks for X Article ideas.

### Steps

1. **Fetch the full post and Article** through the official X API (`utilities/api/x-api`, `fetch_x.py`). Never work from the truncated text.
2. **Record the proof.** Views, bookmarks, likes, the bookmark-to-like ratio and the author's follower count. A high bookmark ratio means a save-worthy piece.
3. **Break down the structure.** List every part in order: share post lines, title formula, banner, lede, each numbered section and what job it does, the ending. Quote the exact phrasings that carry the structure.
4. **Name the template in one line.** For example "How I got X in N days using Y" or "How to get X".
5. **Compare it to templates already captured below.** Say which is better for which job.
6. **Find the owner's edge.** Which borrowed lens or real experience can only they bring to this format (operations, checklists, onboarding, controls, running a company on agents)?
7. **Write ideas in the template.** For each one: title, share post, and one line per section that maps to the winner's sections. Use real vault numbers. Mark any unverified number with brackets.
8. **Cite the winner under each batch** (link, views, follower count, which parts it borrows), per the P0 above.
9. **Recommend which to draft first,** with one reason.

Rules: YourProduct is launched and may be named; follow the YourProduct copy rules when it is. No em dashes. A title stays under 95 characters.

### Captured templates

**A. "How to" playbook (preferred).** Researched example: share post 109K views and 1,857 bookmarks (2.4x likes); Article 112K views and 760 bookmarks (3.6x likes); author under 2,000 followers.
- **Share post:** "I probably shouldn't be sharing my whole X system / but whatever... / the exact playbook that got my <2K account 20x and 140x / full breakdown below."
- **Title:** "How to [result the reader wants]." About the reader, not the writer.
- **Lede:** "You do X every day. Yet Y. It's not that you're bad at it. You've just never..."
- **01, unpopular opinion:** one contrarian claim, modest credibility, small real numbers.
- **02, evidence:** screenshots and one pattern.
- **03, the lens:** a skill from another field, an analogy, quotes, ❌ / ✅ rewrites.
- **04, the objection:** the strongest pushback, answered with a bigger metaphor and an A / B / C list.
- **05, the system:** 4 steps with hard rules, a copyable prompt or template, one honest failure.
- **06, checklist:** 7 questions before you act, then 2 closing questions.

**B. "How I" diary.** Researched example: 420,939 views and 4,122 bookmarks; reused by another builder for 158K and 185K views.
- **Title:** "How I got [result] on X in [time] using [tool]."
- **Banner:** black, result in bold white, "using [tool]" in grey, tool mascot on the right.
- **Share post:** result with 🎉, "day by day, with my real numbers", 👇.
- **Body:** dated before and after, honest note, where I started, the day I asked for help, day by day with numbers, what it does today, 9 to 11 copyable steps ending "make it sound like you", one link and one question.
- **Best for:** a product or customer story with dated numbers.

### The owner's preference

Default to template A titles ("How to..." aimed at the reader) over template B ("How I...") unless the owner's voice guide specifies otherwise. Lead idea batches with template A, and use template B only when a real dated product or customer result exists.

### LinkedIn adaptation

Every idea batch from this method also gets LinkedIn versions. Run steps 1 to 6 once, then write each idea twice: the X Article, and the LinkedIn version below. The LinkedIn skill (`marketing/create/linkedin/SKILL.md`) still governs the final post. Its P0s win any conflict.

**Two LinkedIn formats.**
- **LinkedIn post (default).** Body only, text only, 250 to 800 words, under 2,950 characters.
- **LinkedIn Article (long version).** Keeps all six sections and the "How to" title, 1,000 to 2,000 words. Use it when the X Article is the deliverable and the owner wants the same piece on LinkedIn.

**Template A on a LinkedIn post, element by element.**
- **Title:** no title line. The "How to" promise moves into lines 1 and 2, before the "see more" fold.
- **Share post:** dropped. "I probably shouldn't be sharing..." and "full breakdown below" are X-native and point off-platform.
- **01, unpopular opinion:** becomes line 1, the hook. Line 2 is first-person proof with a real number from the owner's own company.
- **Lede:** "You do X every day. Yet Y." moves to lines 3 and 4.
- **02, evidence:** no screenshots. One short first-person story with the real numbers.
- **03, the lens:** kept. The outside-field analogy and one quote. ❌ / ✅ rewrites become plain "Before:" and "After:" lines, no emojis.
- **04, the objection:** kept, one short paragraph.
- **05, the system:** kept as 3 to 5 numbered steps in the body. The honest failure stays. A copyable prompt or template goes in the first comment.
- **06, checklist:** goes in the first comment. The body ends on a line that lands, never a forced question.
- **Language:** founders and operators read it. Name the business idea, keep the machinery as evidence ("about 130 jobs that run my week", not "130 cron jobs").

**Artifact-post variation.** When a real, cleared artifact from `Efforts/Personal/Brand/Artifact Bank.md` fits an idea, write a third version: the artifact image, line 1 (open loop), line 2 (stakes) and a short first-person payoff, per `marketing/create/reference/artifact-post.md`. Run the sharing check before showing the image. Drafts only; LinkedIn stays text-only unless the owner lifts it for that post or the trial.

**Template B on LinkedIn:** the "How I built X" post type. Dated before and after in lines 1 and 2, day by day becomes 3 to 5 dated beats, steps in the body, link in the first comment. No emojis.

**Evidence for the LinkedIn side.** Template A's structure comes from a researched viral X Article. For the LinkedIn side, check the owner's own analytics if available; as a starting baseline, contrarian takes and first-person stories with specific numbers tend to outperform short posts and generic commentary. When a researched LinkedIn winner in the same shape exists, cite it under the batch too.

**Numbers.** Re-count every vault number the day it is used. Never reuse stale counts from earlier batches; verify every system or workspace count directly before drafting.


Create long-form articles for the owner's X/Twitter account. Treat `X article` and `Twitter article` as identical platform requests. Articles support rich text formatting, embedded images, and appear in a dedicated "Articles" tab on the profile. Requires X Premium subscription.

## Default Post-Writing System (canonical)

The owner-personal-brand X Articles follow the default post-writing system: source ideas from real vault/business/CRM material, run them through the idea-quality playbook, apply the QA discipline, and write in the owner's voice. Cross-surface doctrine: `marketing/create/reference/post-writing-system.md`. The long-form essay structure, five-decisions editorial standard, and social-proof rules below are the X-Article expression of that system. The `leverage` handling in the doctrine applies here (banned as filler verb, allowed as the operational-leverage noun).

## YourProduct is live: name it freely

YourProduct is launched and fully live. Posts, threads, articles, comments and captions from this skill may name and describe YourProduct on every platform. Every YourProduct copy rule still applies (introduce YourProduct fresh to new audiences, follow current brand messaging rules, verified claims only), and nothing posts under the owner's name without their approval of the exact post.

## Platform Constraints

- **API support:** None. X has no API endpoint for creating Articles as of April 2026. Publishing must happen through the X web UI, either manually or via Playwright browser automation.
- **Requirement:** X Premium subscription. As of Jan 2026, X opened Articles to all Premium tiers including Basic ($3/mo). The owner's `@owner` Premium subscription qualifies.
- **Format:** Rich text with headings, bold, italic, links, embedded images, block quotes
- **Cover image:** Required. Displayed at the top of the article and in the feed preview card.
- **Character limit:** Body has no hard cap (long-form, ~100,000+ chars supported). **Title hard cap: 100 characters.** Source: `marketing/create/reference/character-limits.md`.
- **Profile display:** Articles appear in a dedicated "Articles" tab on the author's profile.

## Hard Character Cap (Compose-Time Enforcement)

| Surface | Hard cap | Compose to | Notes |
|---|---|---|---|
| **X Article title** | **100** | **95** (5% buffer) | Skill default body target stays 600-1,200 words |
| X Article body | ~100,000+ | 600-1,200 words | No practical cap. Word target dominates. |

### After every draft (initial AND every revision):

1. Run exact byte count on title: `echo -n "$TITLE" | wc -c`
2. If title > 95: tighten. Do NOT present an over-cap title.
3. Word count on body: `echo "$BODY" | wc -w` and confirm in 400-1,200 range per skill format rules.
4. Record in working doc YAML frontmatter:
   ```yaml
   title-char-count: N
   title-char-cap: 100
   body-word-count: N
   char-cap-source: marketing/create/reference/character-limits.md
   ```

## Before Writing

**Review recent content first:**
- Scan `Efforts/Work/Create/x-article/` for recent articles. Note topics and angles to avoid repeating.
- Also scan `Efforts/Work/Create/linkedin/` and `Efforts/Work/Create/blog/` since articles often repurpose this content.

**Source from real material (default for the owner personal-brand articles):**
- Do not draft from a bare topic or a single source recap. Ground the article in real business/vault/CRM material: the owner's pillars, YourCompany/YourProduct strategy and real operating context, recent customer/sales calls, Slack and Microsoft Teams, shipped features, and the seven source categories in the idea-quality playbook. Full source list and connector contract: the "Content Sourcing: Team Activity" table in `marketing/create/linkedin/SKILL.md`; use equal windows, independent coverage states, and cross-post deduplication. (This is in addition to the Social Proof Requirement below, which governs external discourse sources.)
- Convert the raw material into a real idea before drafting: map to one of the owner's pillars, pick an `angle_type`, and land the sharp sentence (the five decisions in the Editorial Standard). If the sharp sentence is weak, sharpen the idea first.

**Load references:**
- `Atlas/Reference/Writing as Owner.md`
- `Efforts/Personal/Brand/owner-voice.md`
- `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` for the owner personal-brand idea quality.

## Content Strategy

X Articles are not long tweets and not LinkedIn posts. They are short essays packaged for X-native distribution.

The winning pattern is:

> essay depth, feed-native packaging.

The article itself should be deep, structured, specific, and original. Distribution comes from the X wrapper: title, cover image, launch post, quote post, excerpts, and replies.

X Articles work best for:

- **Deep dives** on topics that outgrew a thread format
- **Cross-posts** of LinkedIn or blog content adapted for X's audience
- **Evergreen pieces** that benefit from being on X's platform (discoverability, shares)
- **Category-shift arguments** where the owner has a sharper interpretation of a market story
- **Operator essays** that explain how work actually breaks or changes inside companies

### When to Cross-Post vs Write Original

- **Cross-post from LinkedIn:** Only if the post has enough depth to become an article. Rewrite into real paragraphs. Strip LinkedIn-specific CTAs, hashtags, and single-line cadence.
- **Cross-post from blog:** If the blog post delivers independent value without product context. Strip SEO scaffolding, internal-link clutter, and product-heavy sections.
- **Write original:** For topics that are X-native (AI discourse, tech hot takes, founder stories) and benefit from the X Article format's discoverability.

## Editorial Standard

Before drafting, reduce the article to five decisions:

```md
Specific thing: What happened, changed, shipped, broke, or became visible?
Misunderstanding: What are people reading wrong about it?
Sharp sentence: What is the owner's simplest strong take?
Reader payoff: What will the reader understand differently after reading?
Distribution hook: What short X post will make someone open the article?
```

If the `sharp sentence` is weak, stop. Do not write a polished weak article.

Good sharp sentence:

```md
Shadow IT used to be app access. MCP turns it into agent authority.
```

Weak sharp sentence:

```md
Companies need better governance for MCP and AI agents.
```

Every X Article should have one main take. Do not combine a story, a framework, a market prediction, product marketing, and a leadership lesson in the same article. Pick the strongest argument and cut the rest.

## Social Proof Requirement

When an X Article is inspired by current discourse, creator posts, launch threads, public arguments, or source articles, the draft must carry visible social proof inside the workflow, not only in hidden notes.

Minimum standard for discourse-driven articles:

- Include **at least 3 inspiration sources** when the piece is riffing on public conversation.
- For each source, capture:
  - author / handle or publication
  - title or short description
  - URL
  - date
  - observable metrics when available: likes, reposts, replies, views, upvotes, comments, shares, or rank
  - why the source matters to the article's thesis

Use this in two places:

1. **Working draft metadata**
   - Add a `Source And Trend Evidence` section near the top of the working copy.
   - Add a `Link And Mention Plan` section that tells the owner exactly:
     - which phrase in the article body gets linked
     - which source URL that phrase should link to
     - whether that source should be `@mentioned` in distribution
     - where that `@mention` belongs, if used

2. **Article body**
   - Reference multiple inspiration posts or sources in the prose when that strengthens credibility.
   - Name who wrote them and why they matter.
   - Include inline links on the first meaningful mention of each source in the body.
   - Prefer linked names or linked post descriptions over bare pasted URLs in prose.
   - Do not make the article feel like isolated opinion when strong operators or creators already support the underlying shift.

Rules:

- If you call a source trending, prove it with visible metrics in the draft.
- If metrics are unavailable, label it `related/current, not verified trending`.
- Do not rely on one weak citation when stronger social proof is available.
- Do not turn the article into a list of links. Social proof should support the argument, not replace it.
- For creator-led discourse pieces, inline source links are default, not optional.
- If the article cites posts, apps, tools, or products that materially shape the thesis, make those references concrete in the prose so the reader can verify what is being discussed.

## Article Structure

Use this structure for most the owner X Articles:

```md
# [Title under 100 characters]

[Opening: thesis or story in 2-4 real paragraphs. No throat-clearing.]

## [What changed]

[The specific story, product move, customer pattern, market shift, or operating moment.]

## [What people are missing]

[The misunderstanding, category error, lazy consensus, or wrong frame.]

## [How it actually works]

[The mechanism. Explain what happens inside companies, workflows, teams, tools, or decision loops.]

## [Why it matters]

[Concrete examples and implications. Show the reader the second-order consequence.]

## [Close]

[Memorable operating principle, warning, prediction, or category line. No generic CTA.]
```

Do not use every heading mechanically. Use headings when they improve readability. For articles under 600 words, 2-3 headings may be enough.

## Format Rules

- Title: clear, specific, under 100 characters.
- Target length: 600-900 words.
- Minimum for substantial X Articles: 400 words.
- Upper range: 1,200 words when the idea has real research, examples, or a stronger narrative arc.
- Body: real prose paragraphs. Default 2-4 sentences per paragraph.
- Do not use LinkedIn cadence. No one-sentence line stack unless a short paragraph is deliberately carrying emphasis.
- Use subheadings every 3-5 paragraphs for 700+ word pieces.
- Use bullets only when the list itself is useful. Do not use bullets to hold together a weak argument.
- Cover image: ONE header image only, at X's 5:2 header size (`2560x1024`), in the viral X cover design system (see "Header Image: One Image, 10 Variations" below). No inline images in the article body.
- NEVER use em dashes. Use commas, semicolons, periods, or restructure.
- NEVER include sensitive business data.
- No hashtags in the body. X Articles are not tweet-like.
- Links are allowed inline when they improve trust or utility.

## The owner Voice Rules

The article should sound like the owner explaining an operating shift to a smart founder/operator, not like a content marketer writing a trend essay.

Use:

- operator language
- company/workflow examples
- specific stories, tools, systems, and roles
- direct claims
- occasional "I think", "right?", "this is where it gets weird", or "kind of" only when natural
- concrete second-order consequences

Avoid:

- polished enterprise thought leadership
- generic "AI is changing everything" language
- fake drama
- SEO-style intros
- lecture-hall voice
- over-neat frameworks
- question stacks
- summary conclusions that repeat the intro

### Banned AI Structures

These structures make an article feel generated even when it looks polished:

- Mirror openings: do not restate the topic in the opening. Start with a scene, tension, number, decision, or specific fact.
- Three-point sermons: do not force the article into intro, point one, point two, point three, conclusion. Use the shape the argument actually needs.
- Bookend summaries: do not end by summarizing the article. End with the real next thought, a sharper implication, a warning, a prediction, or just stop.
- Balanced both-sides hedges: do not force fake balance. Take a position when the evidence supports one.
- Question-then-answer filler: do not ask a generic question and answer it in the next sentence. Build context before answering if the question matters.
- Ascending excitement: do not make every list climb to "most importantly." Put the strongest point where it naturally belongs.
- Negative parallelism: avoid formulaic "not X, but Y" unless the contrast is genuinely sharp.
- Synonym cycling: do not rotate through formal synonyms to avoid repetition. Use the plain word again if it is the right word.

Brutal voice test:

```md
Would the owner actually say this to a smart operator over coffee?
Could a generic AI SaaS founder have written this?
Could a content marketer write this from desk research?
```

If the answer is wrong, rewrite around a sharper observation, more specific story, or simpler sentence.

### Banned Internal Framing Vocabulary

Hard rule. Internal framing vocabulary must never appear in body copy. Words and phrases the content production system uses to describe itself (angle types, pillar names, scoring labels, five-decisions framework labels, skill-internal process terms) sound natural to a writer-in-process and immediately wrong to a reader.

Canonical list, with allowed-borderline-words and a mechanical check pattern: `x_System/Skills/marketing/create/reference/banned-internal-vocabulary.md`.

The most-failed literals to scan for before presenting any draft:

- `scar` / `scars` (from the `personal-scar` angle_type)
- `teardown` (when used as a framing move, not a real product teardown)
- pillar names used as labels: any name in `x_System/Assistant/content/pillars.md`
- five-decisions labels in body: `specific thing`, `misunderstanding`, `sharp sentence`, `reader payoff`, `distribution hook`
- skill-internal: `humanizer`, `load-bearing`, `structural-frame`, `the owner-only`, `operator over marketer`, `concrete over abstract`
- self-referential bridges: `Two scars, one shape`, `Two scales, one story`, any `Two X, one Y` where X is a writer-meta noun

Run the grep check from the canonical file and surface any hit before shipping. Do not assume the reader will not notice.

### Public Writing Quality Gate

Before presenting an X Article draft, check:

- Could anyone have written this? If yes, add the owner's specific story, number, company, date, or opinion.
- Does the opening restate the topic? If yes, rewrite it around a scene, tension, number, or decision.
- Does the ending summarize the article or drift into motivation? If yes, cut it or replace it with the real next thought.
- Is every factual claim supported by a known source from the vault, CRM, Drive, Gmail, or a linked external source?
- Would the owner say this out loud to a smart friend? If not, simplify it.
- Does it include at least one human marker: a specific number, named person or company, exact date, concrete tool, unresolved question, or direct opinion?

## High-Performance Pattern

Research from X's own Article guidance and recent creator discussion points to these quality signals:

- Strong purpose: know what the reader should think, feel, or do after reading.
- Specific title and first sentence: the title earns the open; the first sentence earns the read.
- Skimmability: short paragraphs, subheads, useful formatting, one idea per paragraph.
- Originality: first-hand examples, operator experience, original interpretation, or real research.
- Proof: screenshots, diagrams, examples, market stories, or observed operating details.
- Ruthless editing: cut 20-30% after drafting.
- Visuals: cover image, charts, screenshots, diagrams, or embedded posts when useful.
- Distribution: publish the article, then package the sharpest ideas as native X posts.

X is actively shifting incentives away from clickbait and aggregation. Do not write articles that feel like recycled news or bait. The article must add a new interpretation.

## Header Image: One Image, 10 Variations

Policy: X Articles should use the viral X cover design system rather than a site or blog design system, and include only a single header image at the top (10 images means 10 variations of that header, not 10 inline images).

- **One image per X Article:** the header at the top. No inline images in the body, and the copy-paste kit has no image slots between text blocks.
- **"Generate 10 images" for an X Article means 10 variations of that one header** for the owner to pick from, never 10 images placed in the post.
- **Design system: the viral X cover system, never a site design system.** owner-blog's orange-clay look (or any blog or brand look) is for that site only. Each variation is modeled on one real high-performing X article cover from the reference set in `x_System/Attachments/x-article/inspiration/` (from the October study of the top 80 X article covers): dark terminal plus pixel-dot illustration, big serif with command bar, dark mono mind map with orange branches, hand-drawn pastel doodle team, wide thin-line mind map, sketch flow diagram, sunlit cinematic still life, orange serif with black and white cutout, black mono big text, soft iOS card. One reference per variation, passed as the image reference to `image_provider.py` with the prompt "Use the attached image ONLY as a style and layout reference ... replace ALL of its content". Save successful prompt sets from prior builds in your logs directory as reusable references.
- **Size:** `2560x1024` (5:2) so X uploads it with no crop. Verify every file's dimensions before delivery.
- **Content on the cover:** the article title or its sharpest line, plus real numbers from the article. No faces, no logos, no copied words from the reference.
- **Delivery:** post all 10 in the thread, and put them on the paste kit as a picker for the single header slot (click a variation, then Copy image).

## Delivery Standard: 10 Header Variations + Paste Kit

Standard delivery format: deliver every X Article with 10 header variations and a ready-to-paste delivery kit (a local bundle, or a private paste-kit page if you run a static review site).

Every finished X Article is delivered as this package, every time. If you maintain a private web paste-kit site, reuse an existing paste-kit page in your site repo as the template for the next one.

1. **10 header variations.** Ten 2560x1024 headers in the viral X cover design system, one real top X article cover as the style reference per variation (rules in "Header Image: One Image, 10 Variations" above). Verify every file's dimensions. Save under `x_System/Attachments/x-article/{YYYY-MM-DD-slug}/headers/header-01.png` to `header-10.png` and upload the folder to Drive.
1b. **10 title variations.** Every delivery includes 10 titles, each under 95 characters (byte-count each). Lead with template A ("How to [result the reader wants]"), and include two or three other shapes (contrarian claim plus "Here's what will", "Why your X keeps Y"). Use only real numbers from the article. Name one pick.
2. **Paste kit (local package, or private web page if configured).** If publishing to your own private review site, verify the deployed page loads at HTTP 200 with a real render. The kit holds, in order:
   - Three short paste steps (header, title, body).
   - A header picker: the 10 variations as clickable thumbnails, a large preview of the chosen one, and **Copy image** and **Download** buttons for it.
   - **10 title variations**, each with its own Copy button, plus a pick recommendation (see step 1b). **Copy title** copies the working title.
   - **Copy full article** button. The body copies as rich HTML plus a plain-text fallback, so headings, bold, lists, quotes and links survive the paste into X's editor. No images in the body.
   - **Copy share post** for the short post that links the article.
   - The article itself rendered below in X's look, so the owner can read it before pasting.
3. **Test it in a headless browser before delivery.** Click a variation, press Copy image, press Copy full article, and confirm the pasted body keeps its formatting and has zero images. Screenshot the live kit.
4. **Thread reply.** Post all 10 headers attached in order with a one-line description each, a pick recommendation, the live paste kit link, the Drive folder link and the kit screenshot. Nothing is posted to X by an agent.

**No numbered headers.** Section headers are descriptive phrases only, never "01.", "1." or "Part 1" prefixes. Reasons: the X voice rule bans numbers-as-structure in content (`marketing/voice-lab/voice/x.md`); the researched 112K-view reference article used 01 to 06, but no source credits its reach to the numbering (the hook, share post and bookmarkable checklist carry it); and heading guidance (W3C, Microsoft style guide) favors headers that say what the section holds. A count inside a header is fine ("A 4-Step System You Can Use Today"). Numbered lists inside a section (steps, checklists) stay. The 01 to 06 labels in the captured templates name the section order for writers; they are never header text.

**Concrete, named headlines, never abstract wrappers.** Avoid abstract section headlines; edit them for immediate clarity. The same rule applies to topic titles so a reader immediately understands what each idea contains. Apply these five headline rules to every title and section header:
1. **Name the exact thing, cut generic wrapper nouns.** Replace vague placeholders ("rule", "opening", "memo", "method", "framework", "approach", "concept", "strategy") with the exact named format, tool, company, or claim.
2. **Keep the recognizable shorthand or defining detail in the headline.** Put "BLUF", "SCQA", and "6 page memo" in the heading itself so a skimming reader recognizes it instantly.
3. **Pass the skim test.** Reading only the section headers (or a list of titles) must tell the reader what is contained inside each section without reading a single body sentence.
4. **Pair [When / Use case] + [Exact named solution]** for parallel options.
5. **No coy teasers in subheadings.** Never withhold the name of the format or takeaway for a reveal in the first paragraph.

Before/after headline examples:
- Bad (abstract): `For a status update, use the Army's rule` -> Good (named): `For a status update, use the Army's BLUF`
- Bad (abstract): `For a decision, use the opening from McKinsey` -> Good (named): `For a decision, use SCQA from McKinsey`
- Bad (abstract): `For a big plan, use Amazon's memo` -> Good (named): `For a big plan, use Amazon's 6 page memo`

The paste kit is a private working page for the owner only. Never link it from a public property or from the article itself.

## Cover Image Guidance

The cover image is part of the open rate. It should not be decorative.

Good cover concepts:

- annotated screenshot
- operating model diagram
- before/after map
- authority or workflow map
- simple visual metaphor tied to the thesis

Bad cover concepts:

- generic robot
- abstract AI network
- person at laptop
- decorative gradient
- text-heavy quote card

For YourCompany topics, use YourCompany brand routing from `Efforts/YourCompany/Marketing/yourco-brand.md`. For personal-brand topics, prioritize editorial clarity over heavy brand polish unless the owner's brand guide says otherwise. Product lineup: feature only the owner's active products (as listed in USER.md) and exclude any sunset products.

## Distribution Package

Every X Article draft should include a distribution package:

```md
Launch post: 1 short X post that sells the core thesis.
Quote post: 1 version with a visual, meme, screenshot, or sharp excerpt.
Excerpt posts: 3-5 standalone posts pulled from the article.
Reply prompt: 1 substantive question or provocation to use in early replies.
Pin recommendation: article or best teaser post for first 24-72 hours.
```

The Article is the asset. The wrapper posts are the distribution.

### Two-step quote cadence (experimental)

Source: a single creator's report on X, not proven for the owner's account yet.

1. Day 0: publish the article. Same day, quote post it with "What's inside:" bullets plus screenshots.
2. Day 1 (24 hours later): read the article and quote post data.
3. Day 1: quote post the article again with one line and a short video. One-liners ("every founder should read this") beat bullets in their three biggest pushes.
4. The section or topic that drew the most engagement becomes part 2. Repeat.

Every distribution package includes both quote posts (bullets version and one-liner version). Record the day-1 numbers per article so the one-liner vs bullets result is tested on the owner's own account.

## Distribution Mention Rule

Inline links in the article body are attribution only. They are not a substitute for notification-bearing `@handles` in distribution copy.

Rules:

- If the owner wants sources pulled into the distribution surface, include explicit `@handles` in the relevant launch post, quote post, or reply copy.
- Do not assume a linked source in the article body will notify anyone.
- The `Link And Mention Plan` must state exactly which `@handle` appears in which distribution asset.
- Default pattern:
  - `Launch Post`: include the primary anchor handle when the article is clearly built on one lead source
  - `Quote Post`: include a handle only when the post directly frames, credits, or responds to that source
  - `Excerpt Posts`: no handles by default unless the excerpt is source-led
  - `Replies`: use handles selectively when engaging the original creator or connecting the article back to the discourse

## Hard Failure Modes

These are hard failures:

- Article reads like a LinkedIn post with every sentence on its own line.
- Article opens with generic background instead of thesis, story, or tension.
- Article has fewer than 400 words for a substantial topic.
- Article has no concrete examples.
- After editing the article draft, the assistant does not reprint the updated article body for review in the response.

## Response Rule

After any edit to an X Article draft:

- Reprint only the changed sections by default, not the entire draft.
- Include any metadata, `Source And Trend Evidence`, or `Link And Mention Plan` changes that affect execution.
- If the owner explicitly asks for the whole draft, then print the whole draft.
- Treat this as part of the review loop, not an optional courtesy.
- If the cover image was changed or generated, include the Drive link in the response every time.
- Article has no sharper interpretation than the source story.
- Article relies on a long question stack.
- Article ends with a generic CTA.
- Article cover image is generic or decorative.
- Article makes a market or trend claim with no visible cited sources.
- Article is clearly discourse-driven but references only one weak source when stronger social proof is available.

## Publishing Workflow

### Step 1: Prepare content

Write the article body following the owner's voice. Save to `Efforts/Work/Create/x-article/YYYY-MM-DD {Title}.md` with frontmatter:

```yaml
date: YYYY-MM-DD
status: draft
platform: X Article
property: owner
source: [linkedin-post-path or blog-post-path or "original"]
cover-image: [Drive URL or x_System/Attachments/... path]
specific-thing: [what happened, changed, shipped, broke, or became visible]
misunderstanding: [what people are reading wrong]
sharp-sentence: [simplest strong take]
reader-payoff: [what the reader understands differently]
distribution-hook: [short X post angle]
```

The working document must include:

- `Source And Trend Evidence` section with at least 3 inspiration sources when the article is discourse-driven.
- `Link And Mention Plan` section with exact link targets and distribution mention guidance.
- Full article body.
- Cover image concept and final Drive/local attachment link.
- Inline source links in the body for the major public references.
- Distribution package: launch post, quote post, 3-5 excerpt posts, reply prompt, pin recommendation.
- Draft history for material rewrites.

### Step 2: Generate cover image

Use the image generation skill (`marketing/create/image/SKILL.md`), but do not start by manually describing a fixed scene. The cover-image workflow must ingest the article content first, derive the best visual concept from the article, then write the final image-generation prompt from that concept.

Required architecture for X Article images:

1. Read the article content.
2. Extract:
   - `CORE_THESIS`
   - `VISUAL_MODE`
   - `EDITORIAL_METAPHOR`
   - `DOMINANT_HIERARCHY`
   - `SECONDARY_ELEMENTS`
   - `AVOID`
3. Use those outputs to write `FINAL_IMAGE_PROMPT`.
4. Render the image from `FINAL_IMAGE_PROMPT` through the image skill at 5:2 (`2560x1024`), with one viral X cover reference attached per variation (see "Header Image: One Image, 10 Variations").

The cover image should feel like a top design agency or elite editorial graphics team created it, not like a generic AI diagram, template composite, or over-literal app mockup.

Stable style grammar is allowed, for example:
- orange-led or topic-appropriate premium palette
- intricate editorial composition
- save-worthy magazine-quality finish

But the **subject matter, metaphor, and composition must come from the article itself**. Do not default to circuit boards, glowing AI heads, robot silhouettes, holograms, cyberpunk control rooms, or generic dashboard wallpaper unless the article genuinely belongs in that visual world.

Target the native 5:2 header size `2560x1024`. Do not crop after generation.

Do not save X Article images under `Efforts/Work/Create/x-article/images` or any other vault working folder. Render to `/tmp/`, upload to Drive for delivery, and if a retained vault copy is needed save it under `x_System/Attachments/content/x-article/{YYYY-MM-DD-slug}/`.

This step is required before presenting the draft as a completed reviewable article. Do not present an X Article draft without:

- a generated cover image
- a Google Drive share link for that image
- the Drive link written into the working draft
- evidence that the image concept was derived from the article content rather than hand-specified as a generic visual

Treat missing image generation or missing Drive upload as incomplete execution, not a follow-up option.

### Step 3: Publish via Playwright (requires logged-in X session)

**Pre-check:** Navigate to `https://x.com/home` and verify the user is logged in (check for the compose button or profile avatar in the sidebar). If not logged in, STOP and tell the owner to log in first.

**Article creation flow:**
1. Navigate to `https://x.com/compose/article`
2. Wait for the article editor to load
3. Set the title
4. Set the cover image (upload via the cover image button)
5. Type/paste the article body
6. Click publish
7. Capture the published article URL
8. Take a screenshot to verify

**If Playwright cannot access the article editor** (login required, Premium gate, UI changed), fall back to manual publish:
- Present the full article content in Discord
- Create a vault task for the owner to paste it manually
- Include the cover image Drive link

### Step 4: Post-publish

- Update working document with `status: published` and `publication-url`
- Update `_master.md` if the article originated from a content idea
- Post the article URL to Discord

## QA Checklist

- [ ] Title is clear and under 100 characters
- [ ] One header image only, 5:2 (2560x1024), viral X cover style, loads correctly; no inline images
- [ ] 10 header variations and 10 title variations delivered in the paste kit
- [ ] Section headers are concrete and named (pass the skim test, name the exact format/tool/thing instead of abstract wrappers like "rule", "opening", or "memo"), with no "01." style numbering
- [ ] Body follows the owner's voice (no corporate jargon)
- [ ] No sensitive business data
- [ ] Links are correct and clickable
- [ ] Content adapted for X audience (not a raw copy-paste from LinkedIn/blog)
- [ ] The draft passes the Public Writing Quality Gate
- [ ] The draft avoids the Banned AI Structures section, especially mirror openings, three-point-sermon structure, and bookend-summary endings
- [ ] The draft passes the Banned Internal Framing Vocabulary check. No `scar`/`scars`, no pillar labels, no five-decisions framework labels, no skill-internal process vocabulary in body. Run the grep pattern from `marketing/create/reference/banned-internal-vocabulary.md` and resolve every hit.
- [ ] **If the article mentions your company or its domain**, the draft passes your company's brand framing check. No `since 201X`, no `for ten years`, no `over a decade`, no `veteran/established/legacy/longstanding/incumbent/battle-tested`, no founding-year anchors, no tenure-based authority claims. Authority comes from CAPABILITY (what you ship, who runs on it, what it enables), not tenure. Run the grep pattern from your brand-framing reference file and resolve every hit.
- [ ] The article includes at least one human marker: a specific number, named person/company, exact date, concrete tool, unresolved question, or direct opinion
- [ ] Article renders correctly in browser (post-publish visual check)
- [ ] Cover image is delivered by Drive URL or stored locally only under `x_System/Attachments/`

## Related

- `marketing/create/tweet/SKILL.md` (single tweets)
- `marketing/create/twitter-thread/SKILL.md` (multi-tweet threads)
- `Atlas/Reference/Writing as Owner.md` (voice reference)
