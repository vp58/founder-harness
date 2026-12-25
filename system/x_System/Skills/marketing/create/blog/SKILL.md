---
name: blog
description: Blog post creation for any product. Loads product-specific voice, facts, and positioning from the registry.
argument-hint: [product] [topic]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
deps: [marketing/reference/copilot, vault-ace]
version: 1.1
last_updated: 2026-04-05
exportable: true
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel blog --locked <file of the owner's own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

# Sub-skill: Blog Posts

## P0: Build from researched winners, never agent judgment

Editorial principle: Build posts from researched examples that demonstrate effective frameworks, language, structures and hooks. Trace each creative choice to evidence.

- Every social post and launch piece (X, threads, articles, LinkedIn, Instagram, TikTok, YourProduct launch posts and launch blogs) is built from a specific researched winning example.
- Study effective hooks, structures and calls to action. Develop original wording and angles grounded in the author's own material.
- Use researched examples to inform length and structure, adapting both to the subject and audience.
- Document research sources beneath each draft, including links, available engagement data and the editorial lessons applied.
- Adapt only with cleared claims. If a winner's element needs an uncleared claim (revenue, customers, price), drop that element and say so. Never fill the gap with an invented one.
- If no researched winner fits, research more first. Do not draft from judgment.
- Show the evidence per element. For the opening line, line two, body structure and CTA, give the count of researched winning posts that share that structure (only real matches from the researched set) and list those example posts with links.


## P0: Set the slug before publish

A title-derived slug can turn a short announcement URL into an entire headline. Set a concise slug such as `/announcing-yourproduct/` before publishing.

What is at stake: the slug is the public URL. Fixing it after publish is a live URL change that needs their approval code through `live_page_gate.py`, risks broken shared links and resets search signals. So the slug is chosen on purpose and set on the draft before the first publish, on every site we publish to.

- Pick the keyword or the news, not the title: lowercase words joined by hyphens, at most 5 words and 50 characters, no filler words, no year unless the year is the topic. Models: `the-operations-platform`, `company-milestone`, `yourcompany-for-enterprise`, `haccp-plan`, `announcing-yourproduct`.
- Set it explicitly in the draft payload (`slug`). Never leave it for WordPress to derive from the title.
- Confirm the slug is free on the site before publish. A `-2` suffix means it is taken: pick another.
- Gate: `python3 x_System/Skills/marketing/create/blog/scripts/slug_check.py --slug <slug> --title "<title>"` must exit 0 before publish. It fails the auto title slug, anything over 5 words or 50 characters, duplicate suffixes and filler-word slugs. `--self-test` checks that a title-derived slug fails and a concise announcement slug passes.
- After publish the slug is frozen. Any change goes through `live_page_gate.py` with the owner's code.

## P0: X post embeds are centered at 550px

Every X (Twitter) post embedded in a blog post, on every site, is centered in the article column at 550px, the widest X's widget draws. Never a bare X URL (it renders 500px, pinned left). Exact markup, the `twitter.com` rule and the live desktop and mobile check: `marketing/websites/yourcompany/blog/SKILL.md` "P0: X (Twitter) post embeds are centered at 550px".

Create blog posts for any product. Structure and voice derived from analysis of the owner's actual published posts.

## Before Writing

**Review recent content first:**
- Scan `Efforts/Work/Create/blog/` for the last 10 days of posts. Read them. Note topics, angles, and patterns to avoid repeating.

**Resolve the product slug from `reference/registry.md`, then load:**
- `reference/copilot.md` (marketing copilot directives)
- `Atlas/Reference/Writing as Owner.md`
- `{reference_path}/{slug}-facts.md` + `{reference_path}/{slug}-voice.md` (resolve reference_path from registry)
- `{reference_path}/{slug}-positioning.md`
- `{reference_path}/{slug}-seo-keywords.md` (for keyword targeting)
- `{reference_path}/{slug}-customer-stories.md` (for approved supporting evidence)

## Post Archetypes

The owner writes in five modes. Detect which archetype fits before writing.

### A. Manifesto / Positioning Piece

Short, dense, argumentative. Pure prose. No filler.

| Attribute | Value |
|-----------|-------|
| Length | 300-600 words |
| Headings | None or minimal. Flows as continuous argument. |
| Opening | Bold declarative statement. The thesis, first sentence. |
| Structure | Thesis > supporting argument > supporting argument > tie-back to YourCompany |
| Closing | Restate the thesis in different words. Connect to why the product exists. |
| Voice | Third person or "we." Authoritative. Every sentence carries weight. |
| Example | [The Operations Platform](https://company.example/the-operations-platform/) |

```
[Bold declarative thesis. One sentence.]

[Why this matters. 1-2 paragraphs of argument.]

[The current state. What most people get wrong. 1-2 paragraphs.]

[The alternative. What should be true. 1-2 paragraphs.]

[Tie-back: this is why we built X. 1 paragraph.]
```

### B. Case Study

Customer story with quantified results. Rigid skeleton.

| Attribute | Value |
|-----------|-------|
| Length | 800-1,100 words |
| Headings | 4-5 H2s following the skeleton below |
| Opening | One paragraph naming the company and the headline outcome. |
| Structure | Company intro > Challenge > Solution > Results > Forward look |
| Closing | General principle extrapolated from the specific story. |
| Voice | Third person, reportorial. Customer quotes do the heavy lifting. |
| Examples | [CompanyA case study](https://company.example/case-study-companyabc/), [CompanyB case study](https://company.example/case-study-companydef/), [CompanyC case study](https://company.example/case-study-companyghi/) |

```markdown
# How [Company] [Achieved Outcome] with YourCompany

[One paragraph: who they are, what they achieved. Name the company and the result immediately.]

## The Challenge

[2-3 numbered problems the company faced. Specific, not generic.]

1. [Problem 1]
2. [Problem 2]
3. [Problem 3]

## The Solution

[How YourCompany addressed each problem. Map features to challenges. Include customer quote.]

> "[Direct quote from customer contact]" - [Name], [Title] at [Company]

[3-4 features or approaches, each as a numbered item with bold label + description.]

## The Results

- **[Metric 1]**: [Quantified outcome]
- **[Metric 2]**: [Quantified outcome]
- **[Metric 3]**: [Quantified outcome]

[Optional second customer quote validating the results.]

## Looking Ahead

[1 paragraph. Forward-looking statement about the customer's growth. Extrapolate a general principle from the specific case.]
```

### C. Product / Company Announcement

CEO-voice announcement. Past > present > future narrative arc.

| Attribute | Value |
|-----------|-------|
| Length | 800-1,400 words |
| Headings | 3-5 H2s or H3s |
| Opening | The news, first paragraph. "Today, I'm pleased to announce..." or lead with the milestone. |
| Structure | The news > context/backstory > what it means > what's next |
| Closing | Forward-looking vision statement or community invitation. |
| Voice | First person ("I," "we"). CEO speaking directly. Confident, warm. |
| Examples | [Company milestone](https://company.example/company-milestone/), [YourProduct launch](https://company.example/announcing-yourproduct/), [Enterprise](https://company.example/yourcompany-for-enterprise/) |

```markdown
# [The Announcement]

[The news in 1-2 sentences. Don't bury it.]

[Why this matters. Context about the problem or the journey. 2-3 paragraphs.]

## [Section: The Story / Context]

[Backstory. Origin if relevant. Credibility anchors: customer names, investor names, years in market.]

## [Section: What This Means]

[Product details, features, or implications. Embedded CTAs to products/features.]

## [Section: What's Next]

[Vision for the future. 1-2 paragraphs. End with momentum, not summary.]
```

### D. Long-form Educational Guide

Comprehensive, heavily structured. SEO-driven.

| Attribute | Value |
|-----------|-------|
| Length | 2,000-4,000 words |
| Headings | 5-8 H2s with H3 sub-sections. Table of contents at top for long guides. |
| Opening | State what the article covers. Informational framing. |
| Structure | Roadmap > basics > implementation > advanced > YourCompany integration > community CTA |
| Closing | Community invitation: "Your experience is valuable." |
| Voice | Authoritative, educational. "You" focused. Minimal "I" or "we" except YourCompany integration. |
| Example | [ISO 27001 Guide](https://company.example/iso-27001/) |

```markdown
# [Title: Keyword-rich, under 70 characters]

[What this guide covers. 2-3 sentences.]

## [Basics / Overview]

[Foundation concepts. Define terms. Set the stage.]

## [Core Content Section 1]

### [Subsection]
[Detail with bullet lists for scannability.]

## [Core Content Section 2]

### [Subsection]
[Detail.]

## [Implementation / How-to]

[Practical steps. YourCompany woven in as the tool.]

## [Advanced / Edge Cases]

[Deeper content for experienced readers.]

---

[CTA: Try YourCompany for [use case]. Demo link.]
```

### E. First-Principles Argument

Deep thought leadership. Use rarely, when the goal is to change how the reader thinks, not just explain a topic.

| Attribute | Value |
|-----------|-------|
| Length | 1,500-3,000 words |
| Headings | 4-7 H2s that advance the argument |
| Opening | State the lazy consensus, then challenge it |
| Structure | Consensus > definitions > false distinction > mechanism through time > examples > falsifiable test > conclusion |
| Closing | Return to the title or core phrase, now earned |
| Voice | the owner operator voice. Concrete, direct, practical. No academic cosplay. |

```markdown
# [Title built around the core phrase]

[Name the market belief and why it is wrong or incomplete.]

## Define The Terms

[Rescue the key words. Separate cause from symptom. Say what the terms actually mean in practice.]

## The Distinction Everyone Misses

[Separate two things the market conflates. Example: access vs context, documentation vs process, automation vs execution.]

## The Mechanism

[Explain what actually happens through time. Who acts? What changes? What feedback loop appears? What gets better or worse?]

## A Simple Example

[Use one concrete analogy or operating story that makes the mechanism obvious.]

## The Test

[If the argument is true, what should we expect to see? If false, what would disprove it?]

## What This Means

[Apply the argument to the product, category, or operating decision.]
```

Writing rules for this archetype:

- Do not use this archetype as the default for blog posts.
- Most blog posts should remain case studies, announcements, guides, or practical explainers.
- Use this archetype for flagship category pieces, founder essays, or strategic narratives where the argument itself is the asset.
- Do not start with industry news. Start with the belief being challenged.
- Define terms before making claims with them.
- Use distinctions: cause versus symptom, good version versus bad version, static model versus operating reality.
- Explain the process through time. Avoid frozen-state analysis.
- Use named thinkers or companies only when they clarify the mechanism.
- Prefer simple examples from actual work over literary flourishes.
- End with a sentence that makes the title feel inevitable.

## Writing Rules (from actual posts)

### Opening
- Start with a bold declarative statement or the core news. First sentence.
- Never open with a question ("Have you ever wondered...?")
- Never open with a stat as a hook ("Did you know 73% of...?")
- Never open with "In today's...", "In this article...", or "Let's dive in"
- Stats appear mid-article as evidence, not as openers

### Paragraphs
- Maximum 3 sentences per paragraph. Prefer 1-2.
- Use single-sentence paragraphs for emphasis (stacked declaratives).
- NEVER use em dashes (---) under any circumstance. Not in titles, not in body copy, not in image text, not anywhere. Use a comma, semicolon, period, or restructure the sentence instead. This is a hard rule with zero exceptions.
- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.
- Simple sentence structure. Active voice. Declarative.

### Proof
- Name real companies, real dollar amounts, real user counts
- Replace vague phrases such as "many companies" with a named example and a verified, publication-approved measure of scale.
- **Always name people.** When referencing something a specific person said, did, or contributed, use their full name and title/company on first mention. Never write "a panelist said," "one expert mentioned," or "someone on the team" when the person's identity is known. Named attribution builds credibility, enables linking, and makes content more concrete.
- Customer quotes validate product claims. Include at least one in case studies.
- Pair every feature mention with a customer outcome

### CTAs
- Embed CTAs within body text at natural breakpoints, not just at the end
- Link to products, demos, and related content inline
- End with forward momentum: vision, community question, or invitation to act
- Never end with "In conclusion..." or a summary paragraph

### Filler to Avoid
These phrases never appear in the owner's posts:
- "Let's dive in"
- "Without further ado"
- "In this article, we'll cover"
- "In conclusion"
- "At the end of the day"
- "It goes without saying"
- "In today's fast-paced business environment"

### Thesis Repetition
The core thesis or value proposition appears at least twice: once in the opening and once in the closing, using different words.

## The Origin Anchor

For personal/CEO posts, draw on an approved founding story that connects an early operating challenge to the product the company built. Deploy this when the post needs a personal credibility beat. Don't overuse it.

## Images

**No placeholders or editable elements.** Every generated image must be 100% complete and final. Never generate images with placeholder zones, empty areas for user-added content, or any element requiring manual editing. If a concept calls for a real photo, use a stylized abstract representation instead.

Every blog post gets a hero image.

### YourCompany Blog Posts: Use yourco-illustrations MCP

For YourCompany blog posts, use the `yourco-illustrations` MCP server (`mcp__yourco-illustrations__generate_image`), not the standard image generation daisy chain.

**Why:** The yourco-illustrations MCP generates on-brand YourCompany photo-vector illustrations and returns a permanent public URL hosted on YourCompany infrastructure. That URL is inserted directly into the blog post frontmatter and used as the `<img>` src in the CMS. No Drive upload, no local file, no crop-and-resize script needed.

**Workflow:**
1. Call `mcp__yourco-illustrations__generate_concepts` with `industry`, `supporting_copy`, and `guidance` to get 3 scene options. If the returned concepts are off-topic, skip this step and write your own scene description.
2. Call `mcp__yourco-illustrations__generate_image` with:
   - `concept_description`: detailed scene (aim for 3-5 sentences, specific setting, person, activity, mood)
   - `industry`: comma-separated tags matching the post topic
   - `supporting_copy`: post title and key angle
   - `guidance`: style direction (YourCompany photo-vector, 16:9, professional editorial, etc.)
   - `size`: `1792x1024` for landscape blog hero
   - `resolution`: `2K` (default, good for web)
   - `style_ref`: `photo-vector-website-illustration` for YourCompany website/blog style
   - `crop`: `false` when the user asks for full-body people, full objects, or slide artwork that should not be trimmed
3. The response includes `image_url` (cropped) and `original_image_url` (uncropped, permanent Supabase URL). Use `original_image_url` as the canonical URL in the blog post. Store `feed_id` for future reference or edits.
4. Insert the URL into the blog post draft frontmatter:
   ```
   hero-image: <original_image_url>
   hero-image-cropped: <image_url>
   hero-image-feed-id: <feed_id>
   hero-image-alt: <descriptive alt text including primary keyword>
   ```

**Codex HTTP fallback:** If the current Codex session does not expose `mcp__yourco-illustrations__*` tools, still use the YourCompany image server. Read `.mcp.json` key `mcpServers.yourco-illustrations` or Codex config `mcp_servers.yourco-illustrations`, initialize the HTTP MCP session, preserve the `mcp-session-id` header, call `tools/call` with `name: "generate_image"`, parse Server-Sent Events if the response is streamed, then parse the nested JSON string in `result.content[0].text`. Select `original_image_url` explicitly. Do not grab the first URL in the response, because the response can also contain the style reference URL.

**Scene description tips:**
- Ground the scene in a person doing a specific activity in a specific place (office, workspace, meeting room)
- Add the tech or data element as the environment around them (glass wall with nodes, dashboard on screen, etc.)
- State the mood and color palette explicitly
- Mention "16:9 landscape composition for blog hero use" in the guidance field

| Image | Size param | Aspect ratio |
|-------|-----------|--------------|
| Hero | 1792x1024 | landscape default aligned to the vault-wide 16:9 policy |
| In-article (optional) | 1792x1024 | same |

**Blog screenshot rule:** Inline screenshots used in blog posts should default to landscape framing, not square crops. Preserve enough horizontal UI context to make the product and workflow legible. Only use square or portrait screenshots when the source interface is genuinely vertical-first and the tighter crop is clearly better.

### Other Content (personal brand, etc.)

Use the standard **image generation skill** (`marketing/create/image/SKILL.md`) which runs the GPT Image 1.5 daisy chain, uploads to Drive, and returns a Drive link.

**Storage for non-YourCompany posts:**
Generate to `/tmp/`, upload to Google Drive under `Efforts/Work/Images/`, return Drive share link.

## SEO Rules

- Target keyword in: title, H1, first paragraph, 1-2 H2s, naturally throughout
- Meta description: under 155 characters, includes keyword, ends with value statement
- URL slug: short, keyword-focused, hyphens between words. Required before first publish and checked by `scripts/slug_check.py` (see "P0: Set the slug before publish")
- Alt text on all images (descriptive, includes keyword where natural)
- One primary keyword per post, 1-2 secondary keywords


## Byline

- **the owner**: Manifestos, announcements, thought leadership, personal essays
- **YourCompany Team** or named team member: How-to guides, product updates, educational content

## Reference Posts

| Post | Type | URL |
|------|------|-----|
| The Operations Platform | Manifesto | company.example/the-operations-platform/ |
| CompanyA Case Study | Case study | company.example/case-study-companyabc/ |
| CompanyB Case Study | Case study | company.example/case-study-companydef/ |
| CompanyC Case Study | Case study | company.example/case-study-companyghi/ |
| Company Milestone | Announcement | company.example/company-milestone/ |
| YourProduct Launch | Announcement | company.example/announcing-yourproduct/ |
| YourCompany for Enterprise | Announcement | company.example/yourcompany-for-enterprise/ |
| ISO 27001 Guide | Educational | company.example/iso-27001/ |
| Business Systems Course | Personal essay | company.example/systematize-your-business/ |
| 2021 Retrospective | Retrospective | company.example/yourcompany-2021-retrospective/ |

## Headline and Section Header Clarity

Titles and H2/H3 section headers must name the exact thing inside, never an abstract wrapper word ("rule", "opening", "memo", "method", "framework", "approach", "strategy"). Every heading must pass the skim test on its own so a reader scanning only headings knows what each section covers without reading the paragraph underneath. Examples of more specific headings:
- `Use a clear rule for updates` -> `Start status updates with BLUF (Bottom Line Up Front)`
- `Use a structured opening for decisions` -> `Frame decisions with SCQA (Situation, Complication, Question, Answer)`
- `Write a memo for major plans` -> `Explain major plans in a 6 page memo`

Keep the recognizable shorthand or defining detail in the heading ("BLUF", "SCQA", "6 page memo"), pair `[When / Use case] + [Exact named solution]` for parallel sections, and never withhold the real name for a teaser reveal in the body.

## QA Checklist

Before publishing a blog draft, verify:
- [ ] The correct archetype was chosen and the opening paragraph matches that archetype
- [ ] Every title and H2/H3 passes the skim test: names the exact thing inside, no abstract wrapper nouns ("rule", "opening", "memo", "method", "framework")
- [ ] The post has a clear thesis, not just a broad topic summary
- [ ] Every major claim is backed by loaded facts, customer stories, or explicitly framed opinion
- [ ] The primary keyword appears naturally in the title, first paragraph, and supporting headings
- [ ] The piece is skimmable: useful headings where appropriate, tight paragraphs, and no filler sections
- [ ] No em dashes (---) anywhere in the post. Zero exceptions.
- [ ] **Banned Internal Framing Vocabulary check passed.** No `scar`/`scars`, no internal content pillar labels, no five-decisions framework labels (`specific thing`, `sharp sentence`, `reader payoff`, etc.), no skill-internal process vocabulary (`humanizer`, `load-bearing`, `the owner-only`, etc.) in body. Run the grep pattern from `marketing/create/reference/banned-internal-vocabulary.md` and resolve every hit. Canonical list with allowed-borderline-words is in that reference file.
- [ ] **YourCompany Brand Framing check passed (if post mentions YourCompany, YourCompany, or company.example).** No `since 201X`, no `for ten years`, no `over a decade`, no `veteran/established/legacy/longstanding/incumbent/battle-tested`, no founding-year anchors, no tenure-based authority claims. Authority comes from CAPABILITY (what we ship, who runs on us, what we enable), not tenure. Run the grep pattern from `marketing/create/reference/yourco-brand-framing.md` and resolve every hit.
- [ ] Meta description, URL slug, image brief, and byline are present if the draft is publication-ready
- [ ] **Slug set and checked (every site).** `python3 x_System/Skills/marketing/create/blog/scripts/slug_check.py --slug <slug> --title "<title>"` exits 0. A failing slug blocks publish.
- [ ] Design audit passed on hero image (run `x_System/Skills/utilities/design-auditor/SKILL.md` quick audit; no critical issues)
- [ ] If the hero image or inline visuals include devices/screens, any UI appears only on the actual visible screen area, never on the lid, bezel, chassis, or other impossible surfaces
- [ ] **[YourCompany only] Categories assigned**: Exactly 2 categories, picked from the post's topic. `yourcompany-2` only when the post is about YourCompany itself. Never Uncategorized. Category selection rules are in `x_System/Skills/marketing/websites/yourcompany/blog/SKILL.md` Step 2.
- [ ] **[YourCompany only] SEO/GEO checklist passed**: Run the full SEO/GEO Pre-Publish Checklist from `x_System/Skills/marketing/websites/yourcompany/blog/SKILL.md`. Gate rule: 3+ failures = fix first; 1-2 failures = flag to user. Note: if you are writing a YourCompany blog post, use that sub-skill directly rather than this one.

## Working Document (Mandatory)

Every blog post must be saved as a working document at:

`Efforts/Work/Create/blog/YYYY-MM-DD {Title}.md`

The document must include:
- YAML frontmatter: `date`, `status` (draft/review/published), `platform: Blog`, `archetype` (manifesto/case-study/announcement/guide), `content-idea` (if linked), `target-keyword`
- Full post copy
- SEO metadata (meta description, URL slug)
- Hero image Drive link
- Publication URL when live

Create this document when drafting begins. Update `status` to `published` with the URL when confirmed live.

## Related

- `reference/channels.md` > Blog / Website
- `{reference_path}/{slug}-seo-keywords.md`
- `{reference_path}/{slug}-customer-stories.md`
- Parent skill: `marketing/SKILL.md`

> **YourCompany blog posts**: Use `x_System/Skills/marketing/websites/yourcompany/blog/SKILL.md` instead of this skill. That sub-skill handles the full YourCompany WP workflow, yourco-illustrations image generation, category selection, and SEO/GEO checklist. This skill provides the archetype patterns referenced by that sub-skill.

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

## YourProduct messaging rules

- **Channel order.** List supported channels in the order specified by the current product messaging guide. Apply that order consistently across all content. Update older channel lists when revising existing copy.
- **Retired positioning.** Remove obsolete slogans and paraphrases that repeat the same claim. Review differentiators against current market capabilities before using them in copy. Use the current approved positioning reference as the source of truth. Lead with the product's approved differentiator.
