---
name: yourco-blog-seo
description: SEO-optimized blog posts for company.example. Structured for both human readers and AI engines. Follows 2026 blog post best practices from competitive analysis of HubSpot, Buffer, Zapier, GrooveHQ.
argument-hint: [keyword] [topic]
user-invocable: false
version: 1.0
last_updated: 2026-04-09
---

## P0: WordPress Access Boundaries

Use only the permissions explicitly granted by the WordPress site manager.

- Use only approved WordPress tools and operations within their granted scope.
- Request these changes from the site manager, never attempt them directly: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Verify help centre permissions separately and route changes outside the granted scope to the site manager.
- Scope every job up front into "our granted controls" vs "needs the site manager" and say so before planning. Never propose a fix that requires theme, plugin or hosting access as if we could do it.
- Do NOT use any higher-privilege credentials or alternate login paths to route around this policy. Always respect the granted access boundary.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# YourCompany Blog SEO Post

SEO-driven blog posts optimized for both traditional search and AI engine citability. Based on competitive analysis of top SaaS blogs (HubSpot, Buffer, Zapier, GrooveHQ, April 2026) and the 2026 blog post structure guide.

**When to use:** Educational guides, how-to content, comparison posts, feature-anchored content, keyword-targeted posts. Anything where organic search traffic is the primary goal.

**Parent workflow:** Follow `yourcompany/blog/SKILL.md` for all WP mechanics (draft creation, image generation, categories, internal links, publish gate). This file governs content strategy and structure.

## Archetype

Guide (Type D) or Announcement (Type C) from the parent blog skill, depending on the topic.

## 2026 Blog Post Structure (14 Elements)

Every SEO post must include these elements in this order. AI engines extract answers top-down, so structure matters more than ever.

### 1. Title (H1)
- Primary keyword present, naturally
- Under 70 characters
- Clear value proposition or question answered

### 2. TL;DR / Key Takeaway (immediately after H1)
- 2-4 sentence summary answering the post's core question directly
- This is the most important paragraph for AI citability
- Content grounding happens in the first ~540 words. If your direct answer isn't here, you lose to pages that put it here first.
- Bold the TL;DR label

### 3. Author Byline with Credentials
- Named author (the owner for thought leadership, YourCompany Team for how-to guides)
- Title and brief credential ("CEO of YourCompany")
- Links to author page
- Person schema in JSON-LD (handled by WP theme, but verify it's present)

### 4. Hook / Introduction (2-3 paragraphs)
- Relatable problem, surprising fact, or bold statement
- Establish credibility (real first-hand experience where the author has it, cited sources where they do not)
- Clear promise of what the reader will learn
- Primary keyword in the first paragraph

### 5. Body Content (H2/H3 sections)
- 3-6 H2 sections, each covering a distinct subtopic
- Primary keyword in at least one H2
- Short paragraphs (1-3 sentences)
- Bullet lists and numbered lists for scannability
- Real examples, specific numbers, named companies
- First-person framing ("I tested", "we found") only for things the author really did, with the notes or results saved in the working document

### 6. Practical How-To / Steps Section
- At least one section with numbered steps or actionable framework
- This is what gets bookmarked and cited by AI engines
- Each step: bold label + 1-2 sentence explanation

### 7. Visual Content (integrated throughout)
- YourCompany-branded diagram via the diagram sub-skill (mandatory, 1-2 per post)
- Screenshots, charts, or tables where they add clarity
- All images have descriptive alt text with primary keyword

### 8. Quote Cards (1-2 per post)
- External expert quotes with verified source URLs
- Use the YourCompany quote card HTML format from the parent blog skill
- Builds E-E-A-T authority signals

### 9. Internal Links (5 required, per parent skill Step 11.5)
- 1 blog post, 1 demand page, 1 landing page, 1 help article, 1 template
- Woven into body copy as natural anchor text
- These are mandatory for all post types (5 required per parent skill Step 11.5)

### 10. Product Integration (subtle, earned)
- YourCompany appears as a natural tool in the how-to or as a case study
- Never a standalone pitch paragraph
- Model: HubSpot's 70/30 approach (70% standalone value, 30% product context)
- Link first mention of "YourCompany" to homepage
- **Integration positioning:** when the post mentions how YourCompany integrates with other systems, lead with the canonical phrase from `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md`. Do not lead with Zapier, Tray, or Power Automate. Help-content patterns ("automate X with Zapier") used as a structural reference in the competitive analysis below are about LEARNING from those blogs' structure, not about positioning YourCompany.

### 11. FAQ Section (3-5 questions)
- H2 heading: "Frequently asked questions"
- H3 for each question, paragraph answer
- FAQPage schema in JSON-LD (add to post or request from dev)
- Questions should match real search queries (use "People Also Ask" from Google)
- Direct, concise answers (2-4 sentences each)

### 12. Conclusion / Forward Look
- Restate the core insight in different words
- Forward-looking statement or community invitation
- No "In conclusion..." phrasing

### 13. CTA
- Embedded CTAs at natural breakpoints (not just at the end)
- Link to relevant YourCompany product pages, demos, templates
- End with forward momentum, not a summary

### 14. Schema Markup
- BlogPosting schema (headline, description, datePublished, author, publisher)
- FAQPage schema for the FAQ section
- Person schema for the author
- (Most handled by WP theme, but verify on publish)

## Content Rules

### Word Count
- Minimum 1,500 words for guides
- 800-1,200 for how-to and comparison posts
- Prioritize depth over padding

### SEO Targeting
- One primary keyword per post, 1-2 secondary keywords
- Primary keyword in: title, first paragraph, 1-2 H2s, meta description, URL slug, alt text
- Keyword appears 3-5 times naturally in body (no stuffing)
- Meta description: under 155 chars, includes keyword, ends with value statement
- URL slug: short, keyword-focused, hyphens between words

### AI Citability (GEO)
- Answer the post's core question directly in the first 2 paragraphs
- Define all specialized terms explicitly
- Include at least one specific, concrete example with named entities
- First-hand evidence (real product feature, named customer use case, specific data point)

### Voice
- Educational, authoritative, practical
- Second person "you" for guides, first person "I/we" for experience-based posts
- The owner's voice for thought leadership angles, YourCompany Team for pure how-to

## Competitive Reference

| Blog | Approach | What to Learn |
|------|----------|---------------|
| HubSpot | 70/30 value-to-product, downloadable framework CTAs, ~1,600 words | Product as a framework, not a pitch |
| Buffer | 90% standalone value, first-person "I tested" framing, ~2,000 words | Product as a natural tool at the end of the story |
| Zapier | Product-heavy how-to, "automate X with Zapier" pattern, ~1,500 words | Strong H2 structure, practical steps |
| GrooveHQ | Data-heavy listicles, statistics-led content | Leading with numbers and research |

**Best model for YourCompany:** Buffer's approach for thought-leadership SEO. HubSpot's approach for product-anchored SEO.

## Source

Competitive analysis: Google Sheet `GOOGLE_FILE_ID` (HubSpot, Zapier, Buffer, GrooveHQ top posts, April 2026).
Structure guide: rebeccavandenberg.com/what-does-an-ideal-blog-post-look-like-in-2026-seo-ai-guide/

## Related

- Parent workflow: `yourcompany/blog/SKILL.md`
- Opinion posts: `yourcompany/blog/opinion/SKILL.md`
- Diagram generation: `yourcompany/blog/diagram/SKILL.md`
- YourCompany reference files: `Efforts/YourCompany/Marketing/`
- Integration positioning canon: `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md`
