---
name: owner-blog-cross-post
description: Cross-post LinkedIn content to blog.example as a blog post.
argument-hint: [linkedin-post-path]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
version: 1.1
last_updated: 2026-04-25
---

# Sub-Skill: Cross-Post to owner-blog

Repurpose a LinkedIn post as a blog post on blog.example.

## When to Use

When the owner asks to post LinkedIn content to owner-blog, or says "cross-post" referencing a LinkedIn post.

## Input

A LinkedIn post working document from `Efforts/Work/Create/linkedin/`.

## Procedure

### Step 1: Extract post copy

Read the LinkedIn working document. Use the published "Post Copy" section (not drafts).

### Step 2: Strip LinkedIn-specific elements

- Remove all hashtags (lines starting with `#` that are tags, not headings)
- Remove any CTA questions that are LinkedIn-engagement-specific (e.g., "What would you point yours at first?"). Keep CTAs that work as blog conclusions.
- Keep the body text exactly as written. Do not rewrite, expand, or polish.

### Step 3: Generate slug

Create a URL-friendly slug from the post title:
- Lowercase
- Replace spaces with hyphens
- Remove special characters
- Keep it under 60 characters
- Example: "How I built an AI workflow (in 1 weekend!)" → `how-i-built-an-ai-workflow-in-1-weekend`

**EVERGREEN RULE (mandatory):** Slugs must NEVER include a year (`2026`), month (`april`, `q2`), or "current/latest/now/today" tokens. The URL is permanent; the post `date` field in frontmatter handles time-anchoring. Bad: `agent-gate-2026`, `every-autonomous-agent-needs-a-gate-april-2026`. Good: `agent-gate`, `every-autonomous-agent-needs-a-gate`. See `~/.claude/projects/-harness/memory/feedback_evergreen_slugs.md`.

### Step 4: Generate featured image

Follow the owner-blog image generation skill (`image-generation/SKILL.md`):
- Extract the core idea from the post
- Run the 8-step prompt construction workflow
- Generate a native 16:9 image via the owner-blog image-generation skill
- Save to `public/images/posts/{slug}.png`

### Step 5: Choose categories and tags

Map the LinkedIn post topic to existing owner-blog categories. Check `src/content/posts/` for the full category list. Use 1-2 categories max. Generate 3-5 relevant tags.

### Step 6: Create post file

Write to `src/content/posts/{slug}.md` with this frontmatter:

```yaml
---
title: "{Post Title}"
date: {today's date}T00:00:00Z
image: "/images/posts/{slug}.png"
authors: ["the owner"]
categories: ["{category}"]
tags: ["{tag1}", "{tag2}"]
description: "{First 150 chars of post body, no quotes or special chars}"
---
```

Body content is the cleaned post copy from Step 2.

### Step 7: Make post evergreen

When cross-posting, clean the copy for blog context:
- Remove any time-specific references that won't age well ("tonight", "this week", "tomorrow") unless they add essential narrative value. Reframe as past tense or general context.
- Remove LinkedIn-specific engagement CTAs ("come find me at our conference booth")
- Keep the core story, insight, and conclusion intact. Do not rewrite or expand.

### Step 8: Build, commit, push, deploy

Site uses Cloudflare Workers (not Pages). Git push does NOT auto-deploy. Must run `wrangler deploy` after push.

This step is a human gate. Do not push or deploy until the owner explicitly approves the exact live action.

```bash
cd __HOME__/Websites/owner-blog
git add public/images/posts/{slug}.png src/content/posts/{slug}.md
git commit -m "Add post: {title}"
git push origin main
npm run deploy:cf-workers
```

`npm run deploy:cf-workers` runs `npm run build && wrangler deploy`.

## Rules

- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.
- Never rewrite or expand the LinkedIn copy. The blog post should be the same words minus hashtags.
- Always generate a new owner-blog style image (1200x675, 16:9). **Never reuse the LinkedIn image** (which is 4:5 portrait) or any other platform's image. Each platform gets its own image at its optimal dimensions.
- Use today's date for the post date.
- The LinkedIn working document should NOT be modified by this skill.
- Never treat approval to prepare the cross-post as approval to push or deploy it.

## Related

- Parent: `x_System/Skills/marketing/websites/owner-blog/SKILL.md`
- Image generation: `x_System/Skills/marketing/websites/owner-blog/image-generation/SKILL.md`
- LinkedIn skill: `x_System/Skills/marketing/create/linkedin/SKILL.md`

[[Work]]
