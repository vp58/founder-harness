---
name: linkedin
description: LinkedIn post creation for the owner's personal brand and company pages. Enforces hard character cap (3,000 personal post) at compose time per marketing/create/reference/character-limits.md.
argument-hint: [product] [topic]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
deps: [slack-api, teams-api]
version: 3.3
last_updated: 2026-12-22
exportable: true
---

# Read this first: the whole job, in order

> **No UTM in social posts.** Every post, reply, first comment, quote post and caption uses the clean link with no utm_ tags, on every platform and account. Ads and emails keep their own rules. Enforced by `voice-lab/scripts/social_checks.py` in `voice_lab.py slop` and `blotato-api/scripts/post.py`. Rule no-utm-in-social-posts.

> **Every relevant skill before any social post.** Run `voice_lab.py voice --channel <platform> --brand <product>` (brand flag for any YourProduct copy). It prints the voice guide, this platform skill, the writing-systems, publishing and Blotato skills and the YourProduct brand files, and records them. Read and run every step. `voice_lab.py slop` refuses a social post whose receipt lacks them. Lock only lines the owner wrote as copy, never an instruction they gave a worker (for example, a planning remark about an upcoming theme is an instruction, not approved copy to open a draft). Rule every-skill-before-social-post.

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).


This block is the skill. Everything below it is reference for the step that names it. Read this block in full before anything else.

1. **Voice first, by command.** Run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel linkedin --locked <file of their own words and lines they approved, one per line> --task <label>`. It prints their full voice guide (`Atlas/Reference/Writing as Owner.md`) first, then the measured layers, real posts that went out under their name and the locked lines, and ends with a VOICE RECEIPT id. Read the whole pack before drafting. The checker in step 6 refuses to run without that receipt, and `blotato-api/scripts/post.py` and the Discord sender refuse their post without a voice-backed PASS.
2. **Source:** real material only (Before Writing, Content Sourcing). Their own words from the thread go in the locked file verbatim.
3. **Shape:** one named writing system (`marketing/create/writing-systems`, rule never-write-without-a-writing-system) and the researched-winner P0 below.
4. **Draft** from the voice pack. Where a writing system or a winner's shape disagrees with their guide, the guide wins.
5. **Rules that always hold:** text only, no title line, 3,000 characters max, no links in the body and no pointer to one (Format Rules, Links), the YourProduct copy rules, the claims ledger.
6. **Check:** `voice_lab.py slop --channel linkedin --voice-receipt <id> --locked <same file> --file <exact text>`. The checker judges against their guide and examples. It never fails a locked line. Where it disagrees with the guide it reports a guide conflict instead of a fail. Fix only real flags, then rerun. Show guide conflicts to the owner rather than rewriting their words to satisfy the checker.
7. **Deliver:** the exact text in a clean copy block (rule copy-paste-blocks-exact-and-clean), the first comment as its own block if a link is needed. Nothing goes on LinkedIn without their approval of the exact text.

> **Anti-slop gate:** every draft under the owner's name passes `marketing/voice-lab/scripts/voice_lab.py slop --voice-receipt <id>` (step 6 above) after every revision, before any code, card or publish. Judge-based, two samples, either FAIL vetoes. `blotato-api/scripts/post.py` refuses their personal LinkedIn, X and Facebook without a PASS receipt for the exact bytes. Details: `marketing/voice-lab/SKILL.md`.

> **Credentials note:** Credentials are stored in macOS Keychain (service `harness-secret`). Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading plaintext files directly. See [[Secrets Management]] for the canonical pattern.


## Pasting into LinkedIn: how line breaks survive



- **Empty lines get dropped.** LinkedIn's composer keeps single line breaks but removes truly empty lines when text is pasted, on web and in the app, so double-spaced paragraphs collapse. Plain text with real blank lines (such as from `navigator.clipboard.writeText`) still collapses.
- **Fix: one invisible character per blank line.** Put U+2800 (Braille blank, renders as nothing) on every blank line. LinkedIn treats the line as content and keeps it. It survives both a Copy button and selecting the text by hand.
- **Clipboard flavours.** Copy buttons write both text/plain (lines joined by newline) and text/html (one `<p>` per line, the blank lines as `<p>U+2800</p>`), the shape LinkedIn's own editor makes. Rich editors read the HTML; plain targets read the text.
- **No real rich text.** LinkedIn posts have no bold, italics or headings. "Bold" posts use Unicode math letters, which screen readers and search cannot read, so we do not use them. Bullets are plain characters (a dash or a dot) typed at line start. Emoji paste fine.
- **Reference build:** the Copy script on https://pages.example/<social-copy-reference>/. Every page that hands the owner social copy reuses it.
- **Sources:** [linkedinpreview.com line breaks guide](https://linkedinpreview.com/blog/linkedin-line-breaks), [AdaptlyPost line break generator guide](https://adaptlypost.com/blog/social-media-line-break-generator-guide), [LinkedIn formatter line breaks](https://linkedin-formatter.pages.dev/blog/linkedin-line-breaks), [AdaptlyPost LinkedIn line break generator](https://adaptlypost.com/en/free-tools/linkedin-line-break-generator). No official LinkedIn documentation covers paste handling; these are practitioner and tool-vendor sources, confirmed by the owner's own failed paste.

# Sub-skill: LinkedIn Posts

## P0: Build from researched winners, never agent judgment

Standing rule: never draft posts from agent judgment; use only frameworks, language, structure, and hooks from researched winning posts, constructing elements from proven examples rather than inventing new ones.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Every element (hook, line two, body structure, list, CTA, length) traces to a named winner. No invented hooks, angles or elements.
- Match the winner's full length and structure (line count, paragraphs, lists, video, CTA, links), not a shortened version.
- Each draft cites its source under it: link, views and follower count, and which framework, structure and hook it borrows.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.


## Idea generation from a winning X post

When the owner shares a strong X post or Article as an idea source, run the method in `marketing/create/x-article/SKILL.md` (section "Idea generation: reverse-engineer a winning post"). Its "LinkedIn adaptation" subsection maps each part of the winner onto a LinkedIn post or LinkedIn Article. Every idea batch includes LinkedIn versions. This skill's P0s still win any conflict.

### Captured LinkedIn templates

**A. Artifact image plus open loop hook.** Self-reported proof: about 130K LinkedIn followers, 11.86M impressions over 365 days, top 15 posts at 256K to 763K impressions each. Breakdown: `Atlas/Sources/LinkedIn Artifact Image and Open Loop Hook Format.md`.
- **Image:** one vertical image of a real artifact (memo, chart, screenshot, results sheet, logo grid). Never a designed graphic.
- **Line 1:** open loop, story ("1980. A memo lands on every desk at Apple.") or promise of value ("The most underrated concept in marketing:").
- **Line 2:** raises the stakes ("The company was dying."), then the see-more fold.
- **Reuse:** a proven story gets reposted with a new hook (one strong product story ranked 1st, 2nd and 8th).
- **The owner's edge:** their own artifacts from YourCompany and their agent-run company, told in first person. Never borrowed or invented ones.
- **Standing content type.** Idea batches and variation sets produce artifact posts as `format:artifact-post` ideas, variations and unsent drafts. Full spec, Artifact Bank and sharing check: `marketing/create/reference/artifact-post.md`.
- **Gate:** producing artifact ideas, variations and drafts is allowed. Going live with one still needs the owner to lift the text-only P0 for that post or approve the 9-post trial, plus their approval of the exact text and image, through the Blotato relay only.

**B. Ten hook shapes with measured lift.** Researched post, 1.5M views, 20K bookmarks; times each account's usual reach that week: "POV: you [situation]" 11x, "[Thing] before and after [change]" 11x, "Day [N] of [goal]" 9.7x, "If you [situation], know this" 9.6x, "Ranking every [choice] by tier" 9.5x, "I did this and what happened" 8.9x, "Why do people [habit]?" 8.8x, "Nobody tells you [hidden fact]" 8.7x, "How to [result]" 8.5x. Measured on short video; used here as text hook shapes. Reference: "Top 10 Viral Short-Video Hook Formats".

**C. Result, time, tool story with dated before and after.** 420K and 340K view X Articles. Dated start and end, an honest caveat up front, where I started, the day I changed course, what it does today, copyable steps. LinkedIn mapping: `marketing/create/x-article/SKILL.md` "LinkedIn adaptation".

**D. Plain first-person build note.** Say what you built, what it did, with real numbers, in plain words. Also the reuse mechanic: repurpose a post that already broke out, with a new hook (same as format A's reuse rule).

**E. Words that mark AI writing.** The anti-slop gate enforces these: "not X, it's Y", stock openers, one sentence per line throughout, slogan last lines, triads.

### Variation sets use the proven formats

**Registry:** formats A to E now live, with every other system we have found, in `marketing/create/writing-systems/registry.json`. Pick with `writing_systems.py rotate`, tag every draft with `writing_systems.py tag` (post.py refuses untagged text), add new ones with `intake`. Skill: `marketing/create/writing-systems/SKILL.md`.

Any variation set (daily content driver, idea engine, the owner asking for more versions) spreads across formats A to D: several per format, never rewordings of one draft. Each variation is labelled with its format and whose system it comes from, and image-led ones (A) carry a one-line image description. Rank the set and name a top pick. The anti-slop gate (E) runs last on every variation.

A bare formula hook ("Nobody tells you...", "The most underrated...", "How to...") fails as a slogan hook. Keep the shape, then anchor it in a dated, specific moment in the same line. Section headers from C fail on LinkedIn; tell C as dated paragraphs. End on a real fact or a plan, never an aphorism, and never invent an outcome to get a concrete ending.

## Default Post-Writing System (canonical)

This skill IS the reference implementation of the owner's default post-writing system: source ideas from real vault/business/CRM material, run them through the idea-quality playbook, apply the QA discipline, and write in the owner's voice. That system is now the standing default across LinkedIn, X posts/threads, X Articles, and owner-blog. The cross-surface doctrine lives at `marketing/create/reference/post-writing-system.md`. Everything below is the LinkedIn-specific expression of it, plus the LinkedIn hard rules (text-only, body-only, 3,000 cap).

## YourProduct is live: name it freely

YourProduct is launched and fully live. Posts, threads, articles, comments and captions from this skill may name and describe YourProduct on every platform. Every YourProduct copy rule still applies (introduce YourProduct fresh to new audiences, no "no credit card", approval never the headline, verified claims only), and nothing posts under the owner's name without their approval of the exact post.

## P0: No title/subject/header line + mandatory platform-format QA

Social posts for LinkedIn (and X, and every non-blog platform) are BODY-ONLY. They must NEVER open with a subject line, a header, a blog-style title, or a label like `LINKEDIN 2:` or `The nudge that was wrong...`. The post starts with the first line of the body (the hook). Blog and newsletter titles belong only on the blog, never on a social post. If a draft you are handed (from the content pipeline, a conversation transcript, or another skill) has a title line sitting above the body, STRIP it before posting and post from the body.

Mandatory pre-post platform-format QA, run for EVERY post before the post call:
1. No title, subject, header, or label line at the top. The first line is the hook, not a heading.
2. Length is valid for THIS platform's cap.
3. X only: no thread-position numbering (`1/`, `2/`, `1.`, etc.).
4. Formatting and structure fit THIS specific platform (body-only social copy for LinkedIn and X, not a blog post, not a doc, not an email).
5. No em dashes.

Ask explicitly before every post: is this the correct format and structure for the specific place I am posting to? If not, fix it first. Never place a blog-style title line above the body on X or LinkedIn; start directly with the body hook.

## P0: Default to text-only LinkedIn posts unless the owner asks for media

Unless the owner prefers visuals (check their voice or brand guide, or ask), default LinkedIn posts to **text only**—do not generate, upload, or attach images, carousels, infographics, or other visuals unless the owner explicitly asks for them or updates this default.

This rule OVERRIDES every image-related instruction later in this file. Wherever a section below says images are "mandatory" for LinkedIn (Format Rules, the Image Generation section, Generation Rules, Carousel rules, the Visual Options Workflow, the QA visual checks, the Working Document image fields, the review steps), treat that as superseded for LinkedIn: skip image generation entirely.

Scope: LinkedIn only. This does not change image behavior for X, Instagram, or any other platform; cross-platform publishing is handled in `marketing/post/SKILL.md`. The image-generation machinery is kept in this file (not deleted) only as reference in case the owner reverses this; until they say otherwise, never run it for a LinkedIn post.

When publishing, post LinkedIn text only via the publishing path (no `--image` / media argument). `blotato-api/scripts/post.py` refuses media on their personal LinkedIn; the only way through is `--owner-allowed-media` with their own words lifting the rule for that exact post plus `--owner-allowed-source` with the link to them.







### Media option: page scroll recording video

Separate from images. When the owner asks for video on a LinkedIn post, one option is a **page scroll recording**: build a web page for the idea (on your own site or local HTML page), record a smooth scroll of it, attach the recording as native video. Best when the idea is visual or long (gallery, progression, teardown, data page).

LinkedIn spec: 1:1 at 1080x1080 or 4:5 at 1080x1350 for feed presence, 16:9 at 1920x1080 acceptable, 15 to 90s. Native upload, never a link. Silent autoplay, so the page must read without sound.

```
python3 x_System/Skills/marketing/create/video/formats/page-scroll-recording/record_page_scroll.py \
  --url <page url> --duration 20 --out <path>.mp4
```

This does NOT loosen the text-only default above. Attach a scroll video only when the owner explicitly asks for video on that specific post, the same way the image exception works. Format note, specs and open questions: `Efforts/Personal/Brand/Page Scroll Recording - Social Video Format.md`. Posting approval gates are unchanged.

---

Create LinkedIn posts for the owner's personal profile or the YourCompany company page, depending on the owner's preference. Product lineup: feature only active products per your positioning doc and exclude any sunset or retired products.

**Personal vs company page:** Default to the owner's personal profile. Company pages get a fraction of the reach of personal accounts. Only use the company page for official announcements or product launches. For everything else, post from the owner and tag @YourCompany when relevant.

## P0: Write for the owner's target audience

Write for the readers named in `x_System/Assistant/content/pillars.md`. Engineering vocabulary is a defect in a personal post, not a credential. Lines of code, classifiers, enumeration versus defaults, rebuild counts, exit codes, cron jobs, pipelines and repo mechanics all read as a programming anecdote and get skipped.

The test: a founder with no engineering background must get the point in the first two lines and feel it applies to their own company.

Almost every good lesson that comes out of the owner's systems is not actually technical. Write the business idea as the subject of the post and keep the engineering detail only as evidence underneath it. Do not strip the specifics, since vague leadership copy is worse than technical copy. Keep the exact numbers, dates and names, just stop making the machine the subject.

Match vocabulary and framing to the audience defined in the owner's voice guide or positioning doc; avoid engineering or internal jargon unless that is who they are addressing.

## P0: Personal posts lead with first person experience

An owner personal post must make it obvious in the first two lines that this happened to them, in their own company or their own systems, and that they are the one who found it. Third person observation about how companies behave reads as generic business advice from nobody and gets scrolled.

Required in every personal-brand draft: what they noticed, why they cared enough to dig, and what the digging turned up. The personal stake usually IS the story, not decoration around it.

This holds at the same time as the founders-and-operators rule above. Do not solve a "too technical" note by removing them from the post, and do not solve a "no personal connection" note by putting the engineering back. First person and specific about their own experience, plain language for the machinery.

Only what actually happened. Never invent a feeling, a scene, a quote, or an anecdote to manufacture the personal angle.

Open personal posts with concrete first-person experience rather than abstract or generic framing.

## P0: Concrete is not the same as technical

Removing engineering vocabulary must never turn into removing the subject. A draft that says "something kept slipping past me" or "one of my systems" tells the reader nothing and is a worse failure than a technical draft, because nobody can tell what the post is even about.

Name the thing in ordinary English. Not "a classifier that enumerates allowed senders", not "something", but "a system that sorts my incoming mail and decides what reaches me". Every founder understands that sentence, it is completely specific, and it contains no engineering words. That plain middle register is the target for every personal post.

Test before presenting a draft: can a reader say in one sentence what the post is about, using only words from the post itself? If the answer relies on a vague placeholder, rewrite the noun.

This holds alongside the target-audience rule and the first-person rule, and does not soften either. Avoiding technical jargon should never leave a draft vague—keep concrete details, numbers, and named specifics.

## P0: Claim ledger before any product post (truth validator)

Same rule as `marketing/create/tweet/SKILL.md`, which holds the canonical text. Before presenting any draft that describes a product, a tool, a competitor, or a capability gap, build a claim ledger of its hard facts (vendor capabilities, numbers, dates, customers, quotes; never sales language or small inexact wording, rule `marketing-copy-performance-first`): each one quoted, marked TRUE, FALSE or NEEDS REWORDING, with the source that settles it checked the same day. Claims about third-party products must be checked against that vendor's current official docs today, since these products ship weekly. False claims are blocked, not softened. Show the ledger with the draft. Applies to copy the owner dictates themselves. Memory: `feedback_truth_validator_claim_ledger_before_product_posts`.

## Hard Character Cap (Compose-Time Enforcement)

This is a hard rule. Never present an over-cap draft to the owner. The check runs after every draft, not at post time.

| Surface | Hard cap | Compose to | Source |
|---|---|---|---|
| **LinkedIn personal post (text)** | **3,000** | **2,950** (50-char buffer) | `marketing/create/reference/character-limits.md` |
| LinkedIn comment | 1,250 | 1,200 | same |
| LinkedIn article (long-form) | 125,000 | 1,000-2,000 words target | same |
| LinkedIn connection request note | 300 | 285 | same |

### After every draft (initial AND every revision):

1. Run exact byte count: `echo -n "$DRAFT" | wc -c`
2. If count > 2,950 (LinkedIn personal post): redraft tighter. Do NOT present an over-cap draft.
3. If count > 2,800 and <= 2,950: present with explicit `char-count: N / cap: 3000` flag and propose specific cuts before user review.
4. Record verified count in working doc YAML frontmatter:
   ```yaml
   char-count: N
   char-cap: 3000
   char-cap-source: marketing/create/reference/character-limits.md (verified 2026-04-25)
   ```

### Failure mode

A draft that exceeds 3,000 chars is a **research note**, not a draft. Do not present it. Redraft tighter. If the idea cannot survive at <= 2,950 chars, move it to the LinkedIn article format (125,000 cap) instead, or split into multiple posts.

Enforce LinkedIn's 3,000-character limit before presenting a draft for approval so it is not rejected at publish time and forced into last-minute trimming. See `marketing/create/reference/character-limits.md`.

## Before Writing

**Review recent content first:**
- Scan `Efforts/Work/Create/linkedin/` for the last 10 days of posts. Read them. Note hook types used, topics covered, tone, and any patterns to avoid repeating.
- This is mandatory before writing any new post. Never draft cold.

**Mine team activity for raw material:**
- Scan recent customer calls and sales calls via Attio call recordings, Wispr Flow background meeting notes (`python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py list --days 14 --json` + `wispr-flow` MCP), HubSpot call records and recording review transcripts, the Google Meet "Meet Recordings" folder (id `GOOGLE_FILE_ID`, WORK account `you@company.example`, via `meet_recordings.py list --hours 720 --json`, see `utilities/call-recordings` Phase F; canonical source list `utilities/call-recordings/CALL_SOURCES.md`), and notes
- Search Slack and Microsoft Teams for interesting threads, chats, team debates, shared content, and customer reactions from the last few days. Load both API skills and use the verified YourCompany tenant for Teams.
- Check for recently shipped features, product announcements, or competitor moves the team is discussing
- Look for the human story, specific detail, or surprising moment that could anchor a post
- This is mandatory. See the **Content Sourcing: Team Activity** section for the full checklist.

**Load references:**
- `reference/copilot.md` (marketing copilot directives)
- `Atlas/Reference/Writing as Owner.md`
- `x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md` (mandatory for the owner personal-brand posts)
- `{reference_path}/owner-voice.md` (resolve reference_path from registry)
- `{reference_path}/{slug}-facts.md` (if product-specific, resolve from registry)
- `{reference_path}/{slug}-content-themes.md` (for themes and talking points, resolve from registry)

**Idea-quality input contract for the owner posts:**

Before writing an owner personal-brand post, identify the source idea's:

- pillar: one of the names in `x_System/Assistant/content/pillars.md`
- pillar argument
- angle_type from the 10-angle matrix
- idea_score and quality_gate if the draft comes from the content pipeline

If the user gives only a topic, convert it into a proper idea first: pillar, angle_type, hook, why the owner, why now, and quality score. Do not draft from a topic-only brief unless the owner explicitly asks for a quick unscored draft.

## Format Rules

- Default range: 250-800 words. Use the length the idea earns. A sharp 220-word post beats a padded 700-word post.
- Paragraphs should feel spoken, not formatted. Use 1-3 sentence paragraphs, but do not turn every sentence into a dramatic standalone line.
- Extra line break between every paragraph (LinkedIn collapses whitespace)
- Hook must land in first 2 lines (before "see more" fold)
- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.
- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.
- ALWAYS generate all 3 visual options (see Visual Options Workflow below) as part of the draft. Never present a draft without all images already generated, uploaded to Drive, and linked in the working copy. Images are not a follow-up step; they are part of the draft. Default: 1 carousel or visual-metaphor single + 1 infographic + 1 additional single image. Short personal stories: 2 singles + 1 lightweight infographic/visual summary.
- No emojis in professional posts
- Hashtags are optional. If used, keep to 3-5 max at the very bottom. Do not weaken a good ending to include them.
- **Links: one rule.** The post body delivers the whole value and never points away from itself: no URL, no "check out our blog", no "read the full story", no "link in the first comment". If a link must travel with the post (a launch, a blog post), it goes in the first comment only, which the owner adds themselves.
- **Event and location references.** When mentioning an event the owner attended, match their voice guide; for a concise, conversational tone, prefer the common short name over the full official title (e.g. "SXSW" not "South by Southwest Conference & Festivals") and natural shorthand for the city if that fits their style. Example: "I was at a partner session at SXSW in ATX today" not "I attended a partner event at the SXSW conference in Austin."
- **Tag people by name.** When referencing something a specific person said, did, or built, always mention them by full name (and title/company if it's their first appearance in the post). On LinkedIn, this means @-tagging them when possible. This is not optional. Named attribution makes the post more credible, more shareable (the tagged person's network sees it), and more human. Never say "a panelist" or "someone on the team" when you know who it was.

## Editorial Writing Loop

Do not start by filling a LinkedIn template. Start by finding the sharpest thought.

Before drafting a full post, write the core paragraph first. If this paragraph is weak, stop. Do not produce a polished weak draft.

The core paragraph should answer four questions in plain language:

1. What specific thing happened?
2. What does everyone misunderstand about it?
3. What is the owner's sharper interpretation?
4. What is the simplest way to say it?

Good core paragraph:

```
The thing people are missing about MCP governance is that the risk is not tool access. It is operational authority. Once an agent can read context, call tools, and complete workflows, it stops behaving like software and starts behaving like a junior employee with API permissions.
```

Bad core paragraph:

```
AI agents need better governance so companies can adopt them safely and responsibly.
```

Once the core paragraph is strong, choose one simple post shape:

| Shape | Use when |
|---|---|
| Story -> hidden implication | A specific event reveals a bigger shift. |
| Common belief -> why it is wrong | The market consensus is lazy or incomplete. |
| Specific change -> second-order consequence | A product, policy, or behavior changed and the real effect is downstream. |
| Personal scar -> operating principle | the owner learned something the expensive way. |
| Category confusion -> better definition | People are using the wrong words for the new category. |

Avoid the default creator structure of hook, three points, conclusion, question. The post should feel like a founder noticed something specific and is working through the implication in public.

### One-Take Rule

Every post gets one main take.

Do not combine a story, a framework, a market prediction, a product point, and a leadership lesson in the same draft. Pick the strongest one and cut the rest.

If the draft needs bullets to hold together, the idea is probably not sharp enough yet.

### Story-To-Argument Bridge

When using a trend, news item, customer call, or market story, the draft must make the bridge from event to interpretation:

```
This story is not interesting because [surface-level news].
It is interesting because it reveals [deeper operating shift].
```

Example:

```
Microsoft shipping hundreds of MCP tools is not interesting because Azure got more integrations.

It is interesting because the permission surface of software is moving from users clicking buttons to agents taking operational actions.
```

If the LinkedIn post is drafted from a source-derived content idea, preserve the source artifact in the working copy. Include the `trend_post:` or `source_post:` value from `_master.md` in frontmatter or notes so the original article/post/report remains attached to the draft record.

### Endings

Do not force a CTA. End with the strongest implication.

Good ending modes:

- Reversal: flip the reader's starting assumption.
- Test: give the reader a diagnostic question.
- Implication: say what this means next.
- Warning: name the cost of ignoring it.
- Prediction: say where the category is going.

Avoid weak endings: "What do you think?", "Would love your thoughts", "Agree or disagree?", or a recap that merely repeats the post.

### Banned AI Structures

These structures make a LinkedIn post sound generated even when the copy is clean:

- Mirror openings: do not restate the topic in the first line. Open with a scene, tension, number, decision, or specific fact.
- Three-point sermons: do not default to intro, point one, point two, point three, conclusion. Use the structure the idea actually needs.
- Bookend summaries: do not end by summarizing the post. End with the real next thought, a question worth asking, a specific CTA, or just stop.
- Balanced both-sides hedges: do not force fake balance. Take a position when the evidence supports one.
- Question-then-answer filler: do not ask a generic question and answer it immediately. Let context build first if the question matters.
- Ascending excitement: do not make every list climb to "most importantly." Put the strongest point where it naturally belongs.
- Negative parallelism: avoid formulaic "not X, but Y" unless the contrast is genuinely sharp.
- Synonym cycling: do not rotate through formal synonyms to avoid repetition. Use the plain word again if it is the right word.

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

## Argument Depth Upgrade

For occasional stronger thought leadership posts, borrow one move from deep essay structure without copying its length or voice. This is not required for every LinkedIn post.

Available moves:

- **Name the lazy consensus.** What does the market believe by default?
- **Fix the definition.** What word is being used sloppily?
- **Separate false twins.** What two things are being conflated?
- **Reverse causality.** What do people think is the cause that is actually the symptom?
- **Show the mechanism.** What is the operating process through time?
- **Use a simple analogy.** The analogy should make the mechanism obvious.
- **Offer a test.** If this is true, what would we expect to see?
- **Return to the hook.** End by making the opening phrase feel earned.

Frequency rule:

- Most LinkedIn posts should use zero or one of these moves.
- In a 3-5 post run, at least one post can skip this lens entirely.
- Two or three moves in one post is acceptable only when the post is meant to be a longer argument for one of the owner's pillars.
- Do not use four or more moves in a LinkedIn post unless the owner explicitly asks for a manifesto.

Keep the tone practical. The owner should sound like a CEO explaining what they have seen inside companies, not an academic essayist.

Good pattern:

```
Everyone says AI agents need more tools.

I think that is backwards.

The problem is not tool access. It is context access.

[specific company/workflow example]

Once you see the mechanism, the mistake is obvious...
```

Bad pattern: long literary sarcasm, abstract economics-style language, or name-dropping thinkers without tying them to a real operating example.

## Hook Patterns That Work

Hooks are packaging, not the idea. Never choose a hook pattern before the core paragraph is strong.

| Pattern | Example |
|---------|---------|
| Contrarian | "The best founders I know don't have morning routines." |
| Confession | "I almost shut down my company in 2022." |
| Specific number | "We cut onboarding time from 3 weeks to 4 days." |
| Challenge | "Your hiring process is optimized for the wrong thing." |
| Behind the scenes | "Here's exactly how I use AI agents to run my company." |
| Personal / vulnerable | "I surfed for 3 hours yesterday instead of taking a board call." |
| Humor-first | "My AI assistant just mass-declined every meeting on my calendar. I'm keeping it." |
| Outside-tech insight | "A book about 16th century navigation taught me more about management than any business book." |

**Beat the base rate.** The registry's hook systems carry outside hit rates against a base rate (`writing_systems.py hooks`). Prefer above-base openers. "The one question..." (6 percent) and "I used to think..." (7 percent) open below it. Note: "Nobody talks about how..." scores above base in that data (29 percent, 82 posts), while similar phrasing appears in the Bad hooks list below as an AI tell—resolve according to the owner's voice guide. The dated-moment anchor rule still applies to every base-rate opener—never leave a bare formula hook unanchored.

### Failure Framing vs Technique Framing (Consideration)

Same idea, different hook. Most insights have two natural framings:

- **Failure framing.** A specific story of wasted time, an embarrassing mistake, a confusing debugging spiral. First-person, concrete, slightly self-deprecating. Example: "I spent three hours debugging a thing that turned out to be a typo."
- **Technique framing.** The abstracted lesson. Example: "Here's how to avoid a typo in your config." "Three ways to prevent X."

Failure framing usually outperforms technique framing for the same underlying insight. It reads as a person telling a story, not a tutorial. It gives readers something to identify with before it teaches. It earns the lesson rather than asserting it.

Not every post should be failure-framed. Skip the move when there is no real scar behind the lesson, when the draft would force a fake mistake to set up a known answer, or when the technique itself is genuinely the story. But before shipping a "here's how to do X" or "here's how to avoid X" draft, do one pass: is there a failure-story version of this same idea that would hit harder? If yes, draft both and pick.

Source: https://www.moltbook.com/post/00000000-0000-4000-8000-887232800578

## Content Themes (from the owner's brand)

1. **Building in public** - what they're building, screenshots, real numbers
2. **AI operations** - practical AI use cases, not hype
3. **Founder journey** - building YourCompany, decisions, mistakes, lessons
4. **Systems thinking** - how to build systems that scale
5. **Compliance + AI** - the intersection of automation and regulation
6. **Leadership & management** - hiring, firing, team dynamics, hard conversations, org design
7. **Personal life & humanity** - surfing, fitness, travel, relationships, mental health, identity as a founder outside of work
8. **Industry hot takes** - contrarian opinions on SaaS, AI hype cycles, startup culture, remote work, VC, tech trends
9. **Humor & absurdity** - the ridiculous side of startup life, corporate comedy, relatable pain points played for laughs
10. **Lessons from outside tech** - books, sports, history, psychology, philosophy applied to business

See `{reference_path}/{slug}-content-themes.md` for detailed angles and talking points (resolve from registry).

### Content Sourcing: Team Activity (Mandatory)

Before drafting any post, mine the team's recent activity for raw material. These sources surface real stories, real numbers, and real moments that make posts specific and authentic instead of abstract and generic.

**Sources to check:**

| Source | What to look for | How to check |
|--------|-----------------|--------------|
| **Customer calls** | Pain points customers describe in their own words, surprising use cases, emotional moments, before/after stories, specific metrics customers share | Search call recordings via Attio, HubSpot, and the Google Meet "Meet Recordings" folder (`meet_recordings.py`, work account, see `utilities/call-recordings` Phase F), check recent call notes in vault |
| **Sales calls** | Objections prospects raise (great for contrarian posts), competitive insights, industry trends prospects mention, specific problems they're trying to solve | Search Attio, HubSpot, and Google Meet "Meet Recordings" call recordings/transcripts (`meet_recordings.py`, work account), check Attio and HubSpot deal notes |
| **Slack and Microsoft Teams conversations** | Team debates, interesting questions from customers in shared channels or chats, internal reactions to news, funny moments, problems being solved in real time | Search both systems over the same recent window: key Slack channels, Teams channels, threads, and chats across product, sales, customer success, leadership, and general surfaces |
| **Content shared by team** | Articles, tweets, competitor moves, industry reports the team is passing around and reacting to | Search Slack and Microsoft Teams for links shared in the last week |
| **Features shipped** | New capabilities, why they were built (the customer story behind the feature), how they work, early results | Check product channels in Slack and Microsoft Teams, release notes, product docs |
| **Product announcements** | Competitor launches, partner announcements, industry news the team is buzzing about | Search Slack and Microsoft Teams, including industry news surfaces |

**How to use team sourcing:**
0. Load `utilities/api/slack-api/SKILL.md` and `utilities/api/teams-api/SKILL.md`. Resolve Teams channels live in the verified YourCompany tenant. Report `Slack=ok|empty|blocked` and `Teams=ok|empty|blocked` independently. Keep results from the working connector if the other is blocked, and deduplicate cross-posted events or links while retaining both source references.
1. Don't just report what happened ("we shipped feature X"). Find the human story behind it: why was it built? What customer conversation sparked it? What did the team argue about during development?
2. Anonymize customer details unless you have explicit permission to name them.
3. Credit team members by first name when appropriate ("my head of product said something that stuck with me").
4. The best posts come from the intersection of team activity + the owner's personal take. The team provides the raw material; the post is the owner's lens on it.

**This check is not optional.** Every drafting session should start with a quick scan of recent team activity, even if the post topic is already decided. A 5-minute scan often surfaces a better angle, a stronger hook, or a specific detail that elevates the post.

### Content Diversity Rule (Mandatory)

Before drafting, scan the last 10 posts in `Efforts/Work/Create/linkedin/` and categorize each by theme (from the list above). The new post **must not repeat a theme used in the last 3 posts**. If the last 3 were all work-focused (themes 1-5), the next must be personal, humor, hot take, or outside-tech. If the last 3 were all serious, the next should have a lighter tone.

**Diversity targets across any 10-post window:**
- No more than 3 posts on the same theme
- At least 2 posts from themes 6-10 (non-core-work themes)
- At least 1 humor-forward post
- At least 1 personal/life post
- Conference/event content: max 2 per 10-post window (conferences are moments, not an identity)

## Voice Checklist

Before publishing, verify only the checks that affect the writing:
- [ ] First sentence creates tension, specificity, or curiosity without sounding like a content prompt
- [ ] The post has a strong core paragraph that could stand alone
- [ ] Paragraph rhythm feels spoken, with a mix of short and medium paragraphs
- [ ] No em dashes (---) anywhere. Zero exceptions.
- [ ] No corporate jargon: "leverage" as a vague verb ("leverage AI"), "synergy," "solution." The noun "operational/founder leverage" is allowed when that concept is the real subject (see the leverage conflict-resolution note in `marketing/create/reference/post-writing-system.md`).
- [ ] Reads like a person talking, not a press release
- [ ] Has at least one specific detail (name, number, date, tool)
- [ ] Ending earns the post: reversal, test, implication, warning, prediction, or no CTA

## Competitor Promotion Gate (Mandatory, P0)

YourCompany competes in a defined product category. Any LinkedIn post (the owner personal, YourCompany company, or cross-property) that references a competitor must pass this gate before drafting and again before presenting.

**Competitor list (maintain your own list):** Direct and adjacent competitors in your category (including platform vendors when referenced in your category's framing). Treat any company shipping overlapping core capabilities or adjacent category positioning as a competitor in this gate even if not on the list above.

**Allowed (report, contextualize, evidence):**
- Report competitor news as a market signal. ("Competitor A shipped X. Competitor B announced Y. The category is shifting toward Z.")
- Use competitor moves as evidence that YourCompany's category thesis is right.
- Name a competitor when contrasting their approach against YourCompany's. ("Competitor A gave teams freedom to automate X. They forgot to give them a reliable foundation to follow.")

**Not allowed (competitor promotion):**
- End the post with a takeaway that sends YourCompany's buyer toward the competitor.
- Describe a competitor's solution as the missing piece, moat, runway, or path forward without naming what is missing from THEIR version.
- Cluster multiple competitors (e.g. Competitor A + Competitor B + Competitor C) and praise them collectively as the category definers.

**Mandatory pivot rule:** every competitor news anchor must redirect to YourCompany's category position. Template: "X announced this. The problem is they are bolting it onto the wrong layer. The companies that win this category are the ones with [YourCompany's core foundation] underneath." Or: "X is selling Y. YourCompany's bet is that Y only matters when [core prerequisite] is already in place. Without that, Y falls short."

**Pre-draft check** (before writing the core paragraph):
If yes, kill the angle or rewrite before drafting.

**Pre-present check** (before showing the draft to the owner or posting to review):
If yes, rewrite.
- [ ] Does the takeaway send YourCompany's buyer toward the competitor? If yes, rewrite.
- [ ] Is YourCompany's category position visible in the conclusion (your core category thesis and product foundation)? If no, add it.
- [ ] If competitors are clustered, does the post explain what is missing from their approach? If no, add it.
- [ ] Are competitor product names the loudest specific nouns in the post? If yes, dilute (use them as evidence, not heroes).

**Failure precedent:** A prior draft covering a competitor launch opened by framing the competitor as the likely category winner and "planting a flag," while clustering several competitors together as the category definers. The owner flagged this as competitor promotion and required rewrite. Do not repeat.

See also: `x_System/Skills/comms/outbound-consistency/SKILL.md` for the same gate at the comms layer, and `__HOME__/.claude/projects/-harness/memory/feedback_never_promote_competitors.md` for the canonical rule.

## Idea Quality Checklist

Before presenting an owner personal-brand post, verify:

- [ ] The draft strengthens one of the owner's pillar arguments from the idea-quality playbook.
- [ ] The source idea's `angle_type` is visible in the copy, not lost during drafting.
- [ ] The post has a concrete idea, insight, trend, story, enemy, or reveal. It is not merely a polished narrative.
- [ ] The draft makes the story-to-argument bridge clear: what happened, and what it reveals.
- [ ] The draft attacks or corrects a bad assumption, weak definition, lazy consensus, or broken operating habit.
- [ ] The reader can answer: "Why is this worth attention now, from the owner specifically?"
- [ ] The post would still be interesting if the hook were removed, because the underlying idea is strong.
- [ ] The draft is not generic founder advice, AI commentary, productivity advice, or product marketing disguised as thought leadership.

If this checklist fails, rewrite the idea before rewriting the post.

## Sounding Human, Not AI (Mandatory)

Generic, templated LinkedIn posts get ignored while clear, specific writing gets far more engagement. Every draft must pass the natural-writing bar.

### Opening Rule
Open with the strongest entry point for the idea. Do not force every post to open with a personal anecdote.

Valid openings:

- A specific story the owner witnessed or lived.
- A named market event with a sharper interpretation.
- A contrarian sentence that names the bad assumption.
- A concrete number or detail.
- A personal scar, if the scar is real and relevant.

The opening must feel specific, not generated. It should sound like the owner noticed something, not like a content writer chose a hook type.

### Public Writing Quality Gate

Before presenting a draft for review, check:

- Could anyone have written this? If yes, add the owner's specific story, number, company, date, or opinion.
- Does the opening restate the topic? If yes, rewrite it around a scene, tension, number, or decision.
- Does the ending summarize the post or drift into motivation? If yes, cut it or replace it with the real next thought.
- Is every factual claim supported by a known source from the vault, CRM, Drive, Gmail, or a linked external source?
- Would the owner say this out loud to a smart friend? If not, simplify it.
- Does it include at least one human marker: a specific number, named person or company, exact date, concrete tool, unresolved question, or direct opinion?

**Hook categories** (rotate across these, never repeat the same category within 2 weeks):

| Category | Example | Max frequency |
|----------|---------|---------------|
| Someone contacted me | "A founder called me last week asking how we handle X..." | 2x/month |
| I observed something | "I was watching a barista handle a morning rush and realized..." | 2x/month |
| Teammate interaction | "A teammate sent me a screenshot that stopped me cold..." | 2x/month |
| Near-miss / failure | "I spent $40K on a strategy that a 22-year-old intern dismantled in one sentence." | 2x/month |
| Specific number / result | "30 hours. That's how much time one team was burning every week on..." | 2x/month |
| Contrarian opener | "The obsession with 'founder mode' is making worse companies." | 2x/month |
| Behind the scenes | "Here's exactly what happened in our Monday ops meeting." | 2x/month |
| Micro-confession | "I ghosted my own product for two weeks and nobody noticed." | 2x/month |
| Personal life / humor | "I wiped out surfing yesterday and had a genuine management insight on the way down." | 2x/month |
| Hot take / cultural | "LinkedIn is becoming TikTok for people who wear Patagonia vests." | 2x/month |

**Before writing any hook:** Scan `Efforts/Work/Create/linkedin/` for recent posts (last 30 days). Check which hook categories were used. Pick a different one.

**Hook log:** Every working document must include a `hook-type` field in the YAML frontmatter so future posts can check what's been used recently.

**Bad hooks (AI tells):** "The AI projects nobody talks about are...", "In today's fast-paced world...", "Here's what most companies get wrong about..."

### Factual Plausibility Rule (Mandatory)

Personal hooks must be things that actually happened to the owner. AI drafts tend to fabricate specific experiences. Every story detail must pass these checks:

1. **Don't fabricate specifics.** Never claim the owner attended a specific event, had a specific conversation, or experienced a specific moment unless confirmed in the vault (calendar, daily logs, task files, Attio/Gong/HubSpot/Google Meet call recordings). If unsure, use general framing or ask the owner. **This includes numbers and timeframes.** Never invent durations ("for the last six months"), quantities ("I talked to 30 founders"), dollar amounts, or any numeric detail. If the vault doesn't confirm a number, either find the real one or drop it entirely.
2. **Research before writing.** When a post references a specific event, trip, meeting, or conversation, check the vault first: Google Calendar, Gmail, daily logs, Attio/Gong/HubSpot/Google Meet call recordings, and relevant docs in `Efforts/`. Get the real details. This applies to conferences, customer calls, team meetings, personal moments, anything specific.
3. **Don't misplace people or contexts.** Think about where people actually work and what the owner's realistic touchpoints are. A SaaS CEO's plausible contexts include: customer calls, product demos, team meetings, investor conversations, personal projects, daily life, travel, hobbies, reading, conversations with other founders.
4. **The full range of the owner's life is fair game.** Don't default to work contexts. The owner surfs, exercises, reads, travels, has relationships, makes mistakes in their personal life, has opinions about culture and society. Posts about these are just as valid as posts about work. The plausibility check is about accuracy, not limiting scope.

When in doubt, ask the owner rather than inventing a backstory. A vague but true detail beats a specific but implausible one.

### Anti-AI Structural Rules
1. **Never follow the hook > 3 points > conclusion > question template.** Vary the structure every time.
2. **Vary rhythm without performing.** Mix short, blunt sentences with normal explanatory paragraphs. Do not make every line a punchline.
3. **Match the author's natural cadence.** Use conversational phrasing, parenthetical asides, and natural sentence fragments rather than stiff prose.
4. **Ground the post in a concrete detail.** Include a name, a verified quote from a conversation, or a specific date.
5. **No smooth transitions.** Cut "Furthermore," "Moreover," "Additionally." Use line breaks instead.
6. **Rough edges are good.** A slightly imperfect sentence that sounds like speech is better than a polished sentence that sounds like a press release.
7. **Don't over-explain.** AI restates what it just said. State it once and move on.
8. **Include the real-life backstory.** Every good AI/productivity post has a messy, human origin story. Before writing about "what AI did," search the vault for the real-life context: Why did the owner need this? What weird, funny, or stressful situation caused it? A flooded garage, a last-minute airport scramble, a 2 AM realization. These details are what make content memorable and shareable. AI-generated content strips out the chaos. The owner's content should lean into it. Search `Inbox/`, `Calendar/`, `Atlas/Stories/`, and call recordings for the backstory before drafting.
9. **Compress other people's frameworks, don't present them.** When retelling something a speaker, author, or colleague said, never reproduce their structure as a labeled list (Phase 1, Phase 2, Phase 3 / Step 1, Step 2, Step 3). That reads like a slide deck, not a person talking. The owner compresses other people's ideas into one or two sentences in their own words, then reacts with their own take. The post is about the owner's perspective, not a transcript of someone else's talk.
10. **No fake drama.** Don't inflate the emotional stakes of ordinary events. "Made the whole room go quiet" at a partner day talk is AI drama. The owner is matter-of-fact. They'd say "one thing they said kind of stuck with me" not "they dropped a bombshell that changed everything." Match the emotional register to what actually happened. A conference talk is interesting, not life-changing. A customer call is informative, not "eye-opening." Reserve strong reactions for genuinely strong moments.

### Taste Examples

Use examples to calibrate the writing before adding more rules.

Weak:

```
AI agents need governance before enterprises can adopt them safely.
```

Better:

```
The next shadow IT problem will not look like an unauthorized SaaS app.

It will look like an approved AI agent quietly taking actions nobody mapped.
```

Weak:

```
Companies need better knowledge management so employees can find the information they need.
```

Better:

```
Most company knowledge does not disappear.

It gets trapped in the last person who solved the problem.
```

Weak:

```
Workflow automation helps teams become more efficient and scalable.
```

Better:

```
The best operators do not scale by remembering more.

They scale by making the right action harder to forget.
```

### Brutal Editorial Test

Before presenting the draft, ask:

```
Would the owner actually say this to a smart operator over coffee?
Could a generic AI SaaS founder have written this?
Could a content marketer write this from desk research?
```

If the answer is wrong, do not add polish. Rewrite around a sharper observation, a more specific story, or a simpler sentence.

### AI Word Blacklist
Never use these words in LinkedIn posts: delve, leverage, tapestry, synergy, paradigm, robust, unprecedented, landscape, realm, harness, spearhead, embark, foster, underscoring, pivotal, nuanced, multifaceted, utilize, navigate, game-changer, unlock, unleash, demystify.

Exception for `leverage`: banned as a vague verb or filler ("leverage AI to...", "leverage synergies"). ALLOWED as the genuine economic noun when borrowing, bargaining power or output per person is the actual subject. Canonical reading: `marketing/create/reference/post-writing-system.md`.

### AI Phrase Blacklist
Never use: "In the ever-evolving...", "I am thrilled to announce...", "Let me tell you a story...", "Here are my three takeaways...", "It is worth noting...", "In today's fast-paced...", "Not just a tool, but...", "Harnessing the power of...", "Imagine a world where...", "In conclusion...", "At the end of the day..."

### The Authenticity Test
Before publishing, ask: "Could someone who knows the owner read this with their name hidden and know it's them?" If not, rewrite. Also: "Does this read like generic, templated copy?" If yes, rewrite.

Reference: `Inbox/LinkedIn Post Writing - Anti-AI Research.md` and `Atlas/Reference/LinkedIn Post Creation Prompt.md` for examples of posts that sound human.

## Post Types

| Type | When to use |
|------|-------------|
| Story post | Personal experience with a business lesson |
| Hot take | Contrarian opinion backed by evidence |
| How I built X | Walkthrough of a system, tool, or process |
| Lesson learned | Failure or mistake with the takeaway |
| Industry observation | Trend analysis with a unique angle |
| Customer spotlight | Real results with permission to share |
| Thread/carousel | Multi-part deep dive (use document/PDF format). See Carousel Structure below. |
| Lead magnet | Offer a resource (template, checklist, guide) in exchange for engagement. Tease the value, show a preview or key stat, CTA = "Comment [keyword] and I'll send it." |

## Carousel Structure

Carousels are the highest-performing LinkedIn format (6.60% engagement rate, 596% above text-only). **Carousels should be the default visual format for most posts**, not an exception. See the detailed **Carousel Design Rules** section under Image Generation for slide structure, pattern interrupt techniques, and visual continuity tricks.

Quick reference:
- **5-8 slides** (sweet spot). Export as PDF via "Add a document."
- **Slide 1 = hook** (earn the swipe). **Slide 2 = pattern interrupt** (fight the drop-off).
- **One idea per slide.** 28px+ text. Readable on phone.
- **Last slide = CTA** with a stylized avatar or abstract representation (never a placeholder photo area).
- **Dimensions:** 1080x1350 (4:5 portrait) per slide.
- Design elements that bleed across slide edges to force swiping.

Pair every carousel with a short text post (3-5 lines) that hooks the reader and tells them what they'll get from swiping through.

## What Kills LinkedIn Posts

- Leading with company age or founding year instead of current capability. Use experience-based framing instead: "across our customer base", "we've learned the hard way", "deep domain knowledge."
- Opening with "In today's..." or "As a CEO, I..." or any generic observation
- Generic advice that applies to everyone and no one
- Posts that are clearly written by AI (too polished, too even, no personality, uniform sentence length, smooth transitions, the hook-3 points-conclusion-question formula)
- Humble-bragging disguised as lessons
- No specific details (all abstract, no proof)
- Links in the post body (algorithm deprioritizes)
- Forced concluding questions ("What do you think?" "I'd love to hear your thoughts!")
- Posts optimized so hard for LinkedIn that they no longer sound like a real person thinking
- Clean frameworks with no scar, story, enemy, or operating detail behind them
- AI blacklist words (see Sounding Human section above)

## Existing Backlog

- Content ideas: link your own ideas file here, if you keep one
- Tracking: link your own tracking sheet here, if you use one

## Images

LinkedIn posts default to text only unless the owner asks for visuals (see above). When attaching images or posting to a company page, follow the image rules in `reference/images.md`.

## QA Checklist

Before marking a LinkedIn draft done, verify:
- [ ] The hook lands in the first two lines and earns the click on "see more"
- [ ] The core paragraph is strong enough to stand alone
- [ ] The post follows one clear shape from the Editorial Writing Loop, not the generic hook > 3 points > conclusion template
- [ ] The story-to-argument bridge is clear when using a trend, news item, customer call, or market story
- [ ] Length is earned by the idea; no padded setup, recap, or forced framework
- [ ] Paragraph rhythm feels spoken, with blank lines for LinkedIn readability
- [ ] The post includes at least one concrete detail, metric, named example, or observed lesson
- [ ] There are no links in the post body and no line pointing to one (see the Links rule) (---) anywhere, and no polished-but-generic filler
- [ ] The ending is a reversal, test, implication, warning, prediction, or intentionally no CTA
- [ ] The draft passes the Public Writing Quality Gate
- [ ] The draft avoids the Banned AI Structures section, especially mirror openings, three-point-sermon structure, and bookend-summary endings
- [ ] The draft passes the Banned Internal Framing Vocabulary check. No `scar`/`scars`, no pillar labels, no five-decisions framework labels, no skill-internal process vocabulary in body. Run the grep pattern from `marketing/create/reference/banned-internal-vocabulary.md` and resolve every hit.
- [ ] **If the post mentions YourCompany, YourCompany, or company.example**, the draft passes the YourCompany Brand Framing check. No `since 201X`, no `for ten years`, no `over a decade`, no `veteran/established/legacy/longstanding/incumbent/battle-tested`, no founding-year anchors, no tenure-based authority claims. Authority comes from CAPABILITY, not tenure. Run the grep pattern from `marketing/create/reference/yourco-brand-framing.md` and resolve every hit.
- [ ] The post includes at least one human marker: a specific number, named person/company, exact date, concrete tool, unresolved question, or direct opinion
- [ ] Hashtags, if used, are 3-5 max and placed only at the bottom; no hashtags if they weaken the finish
- [ ] Text-only confirmed: NO image was generated or attached for this LinkedIn post (per the P0 text-only rule at the top of this file). The image checklist items below are skipped for LinkedIn.

## Working Document (Mandatory)

Every LinkedIn post must be saved as a working document at:

`Efforts/Work/Create/linkedin/YYYY-MM-DD {Title}.md`

The document must include:
- YAML frontmatter: `date`, `status` (draft/published), `platform`, `content-idea` (if linked), `hook-type` (from hook category table), `image-format` (carousel/single/multi-image), `image-categories` (which categories were used, including `infographic`), `images` (Drive links), `selected-image`
- Full post copy
- Image options with descriptions and Drive links inline (every version, grouped by round e.g. v1, v2, v3). The selected image should be marked.
- Notes (first comment link, etc.)

Create this document when drafting begins. Update `status` to `published` with the post URL when confirmed live.

**Always open the working document in Obsidian after creating or updating it** so the owner can review the draft directly. Use `obsidian://open?path=...` with the full vault path.

**Always print the full post copy in the chat.** Every time a draft is created or updated, the complete post text must be printed in the conversation (not just saved to the working doc). This applies to initial drafts and every revision. The user should never have to open a file to read the current version.

## Discord #content Channel

Post all content drafts, iterations, and updates to the owner's channel via the Discord API skill. This channel is the live feed of the content pipeline.

**What to post:**
- Initial draft (full post copy + image concepts)
- Each revision (what changed + updated copy)
- Final version with selected image Drive link
- Publish confirmation with live URL

**Format:** Keep messages concise. Use the post title as a header, then the key update. Do not dump the entire post copy every time, just the first 2-3 lines (hook) and what changed.

**Example messages:**
- `📝 DRAFT: "My AI second brain made me $4,000 this month", LinkedIn text post. Hook: specific dollar amount + how-to promise. 3 image concepts generating...`
- `🔄 REVISION: Trimmed from 1,200 to 950 words. Removed compliance section, sharpened the $4K breakdown.`
- `🖼️ IMAGES: 3 options uploaded → [Drive links]. Recommend #2 (split-screen before/after).`
- `✅ PUBLISHED: https://linkedin.com/feed/update/urn:li:share/..., Image #1 selected.`

**This does NOT replace review channel.** Review channel is for final review staging with all assets ready. #content is for the full creation journey.

## Publishing

When the user says "post it" or "publish," hand off to `x_System/Skills/marketing/post/SKILL.md`. That skill handles Blotato API posting, status polling, working doc updates, and content idea tracking.

## Related

- `reference/channels.md` > LinkedIn
- `{reference_path}/{slug}-content-themes.md`
- `Efforts/Personal/Brand/owner-voice.md`
- `x_System/Skills/marketing/post/SKILL.md` (publishing)
- `x_System/Skills/utilities/api/blotato-api/SKILL.md` (API)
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

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
