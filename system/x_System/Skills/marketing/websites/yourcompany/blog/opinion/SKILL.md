---
name: yourco-blog-opinion
description: Opinion/manifesto blog posts for company.example. Thought leadership, CEO perspective, contrarian takes. Independent value first, minimal product mentions.
argument-hint: [topic]
user-invocable: false
version: 1.0
last_updated: 2026-04-09
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel blog --locked <file of the owner's own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

## P0: WordPress access boundaries

Use only the permissions explicitly granted through the configured WordPress integration.

- Check the configured integration for authorized content, publishing and media operations.
- Refer privileged changes to the authorized site administrator, including themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Verify help centre permissions independently and refer changes outside the granted scope to its administrator.
- Identify which changes are authorized and which require administrator involvement before planning.
- Do NOT use any higher-privilege credentials or alternate login paths to route around this policy. Always respect the granted access boundary.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# YourCompany Blog Opinion Post

Thought leadership and opinion posts by the owner. These are manifesto-style posts that deliver independent value. The reader should get the full insight without needing to know or care about YourCompany.

**When to use:** Contrarian takes, industry observations, lessons learned, "here's what I'm seeing" posts. Voice notes from the owner. Thought leadership.

**Parent workflow:** Follow `yourcompany/blog/SKILL.md` for all WP mechanics (draft creation, image generation, categories, internal links, publish gate). This file governs content strategy only.

## Archetype

Manifesto (Type A from the parent blog skill). Short, dense, argumentative. Pure prose with minimal headings.

## Content Rules

### Independent Value First

The post must stand alone as useful insight for anyone, not just YourCompany customers. A reader who has never heard of YourCompany should find the post valuable.

- **Zero product pitch paragraphs.** No "this is why we built X" sections. No "at YourCompany, we solve this by..." closings.
- **Product mentions: 0-1 maximum.** If YourCompany appears at all, it's as natural context ("skills in our own system") not as a CTA. Most opinion posts should have zero product mentions.
- **Internal links: 5 required** (1 blog post, 1 demand page, 1 landing page, 1 help article, 1 template) per parent skill Step 11.5. Woven into body copy as natural anchor text. Even opinion posts need internal links for SEO value.
- **No CTA at the end.** Close with the thesis restated, not an invitation to try the product.

### First-Person Voice

- Write in the owner's voice, and only from things they really said, saw or did.
- Every first-person claim ("I watched", "a customer told me", "we tried") needs a source: the owner's own words in a voice note, message, call or note, or an answer they gave you for this post. List each claim and its source in the working document.
- No source, no first person. Ask the owner for the story, or make the point as an argument with a cited example.
- Never invent an observation, a customer, a conversation or a number, and never merge several people into one without saying so.
- Leave out names and private details unless the owner has permission to use them.
- The owner reads the whole post and says yes before it goes out under their name. If they or the site have a policy on saying how AI was used, follow it. If someone asks, the answer is the true one.

### Structure

```
[Opening thesis. 1-2 sentences. Bold declarative.]

[Context/observation. 3-5 short paragraphs. What prompted this, what you're seeing.]

[The insight. The split, the framework, the counterintuitive truth. This is the core value.]

[Why it matters now. 2-3 paragraphs connecting to the current moment.]

[Closing thesis. Restate in different words. No CTA, no product plug.]
```

### Opening Punch

The opening must be scroll-stopping. Avoid "I keep hearing from my team" or passive observations. Instead:
- Use a specific true story from the owner's sources. If the story is made up to show a point, say so in the text ("Imagine two people...").
- The third short paragraph is the twist. Make it land hard. Humor and bluntness work when they sound like the owner.
- Front-load the conflict. The reader should feel the tension in 3 paragraphs, not 5.

### Format

- 400-800 words (sweet spot: 500-650)
- 0-3 H2 headings. Manifestos can flow as continuous argument with no headings.
- Very short paragraphs: 1-3 sentences max
- 1 diagram (mandatory). Call the diagram sub-skill per parent skill Step 9.5. Even opinion posts benefit from a single visual that crystallizes the core argument.
- No TL;DR (opinion posts are already concise)
- No FAQ section (that's for SEO posts)
- No sensitive data

### The Balance

Almost all of the post is useful by itself. If the product appears, it is a natural tool in the story, not the point.

## SEO Approach

Light touch. Opinion posts rank on authority and social sharing, not keyword targeting.

- Primary keyword in title and first paragraph, naturally
- Meta description under 155 chars
- URL slug: keyword-focused but editorial (not stuffed)
- No keyword density targets
- No forced keyword insertions

## Related

- Parent workflow: `yourcompany/blog/SKILL.md`
- Voice: `Atlas/Reference/Writing as Owner.md`
- YourCompany voice: `Efforts/YourCompany/Marketing/yourco-voice.md`
