---
name: promote
description: Content promotion system. Reusable checklist and outreach engine that runs every time content is published or a product is launched. Maximizes distribution and organic amplification through structured outreach, mention-notification, and channel sequencing.
argument-hint: "[content-url or content-title]"
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep, WebFetch, WebSearch
version: 1.0
last_updated: 2026-04-08
parent: marketing/SKILL.md
exportable: true
---

# Skill: Content Promotion System

Systematic promotion engine for every content publish or product launch. Core insight: when your content mentions, references, or is inspired by other people, products, or tools, notify those people directly. They are motivated to share because you cited them.

**Triggered by:** Publishing a blog post, case study, LinkedIn article, product page, two-pager, launch announcement, or any content asset.

**Primary output:** A filled-in promotion checklist saved to `Inbox/Promote - [Content Title] - YYYY-MM-DD.md`.

---

## Workflow

### Step 1: Load Content

Read the content to be promoted. Extract:

- **Title** and primary URL (or vault path if pre-publish)
- **Publish date** (or target date)
- **Product** (YourCompany / personal brand / relevant blog or website)
- **Audience** (B2B SaaS / executive / developer / consumer)
- **All named mentions:** people, companies, tools, research, quotes, statistics, frameworks
- **Channel where it was or will be published:** blog / LinkedIn / Twitter/X / email / other

Store these as the Promotion Brief at the top of the output doc.

---

### Step 2: Mention and Notify Extraction

For every person, company, product, or tool mentioned in the content:

1. Find their social handles (Twitter/X, LinkedIn) via vault search or web search
2. Determine the best notification channel: Twitter @mention, LinkedIn comment, email, or Twitter DM
3. Draft a short, genuine notification message (see templates below)
4. Log in the output doc under `## Mention Outreach`

**Prioritize:** Named individuals and founders > companies with active social presence > tools and products with community managers > research sources.

**Skip:** Household brands where no relationship exists (Google, Microsoft, etc.) and any mention that would feel spammy or transactional with zero prior relationship.

**Recipient verification gate:** Before drafting any email or DM, confirm the exact recipient identity and channel from a source record, prior thread, vault profile, CRM record, or user-provided address/profile. If the named person is ambiguous, leave the draft marked `identity not verified`, do not create a Gmail draft, and set the next action to verify the recipient. This prevents sending or preparing outreach to the wrong person after content names someone only by first name, company, or anecdotal context.

---

### Step 3: Execute the Promotion Checklist

Work through phases in order. Complete all applicable items. Mark each `[x]` as done in the output doc.

---

## Promotion Checklist

### Phase 0: Pre-Publish Prep (do before going live)

- [ ] Set canonical URL and confirm it is live (or scheduled)
- [ ] Create shortened URL (use bit.ly or utm.io for tracking)
- [ ] Write 3 headline/hook variations for different channels
- [ ] Write a one-sentence hook (for Twitter/X)
- [ ] Write a 2-3 sentence hook (for LinkedIn)
- [ ] Extract 1-2 pull quotes from the content
- [ ] Identify all named mentions (people, tools, companies) and log handles
- [ ] Confirm product reference files loaded (if this is product-specific content)

---

### Phase 1: Publish Day (day 0)

**Primary channel post**
- [ ] Post on the primary platform (blog, LinkedIn, or Twitter/X) with the hook optimized for that channel
- [ ] If blog: share teaser on LinkedIn and Twitter/X the same day
- [ ] If LinkedIn article: cross-post the hook tweet on Twitter/X with a link
- [ ] If Twitter thread: re-share the hook tweet as a LinkedIn post

**Blotato scheduling**
- [ ] Schedule 2-3 additional share variations over the next 7 days via Blotato (`mcp__blotato__blotato_create_post`)
- [ ] Use different hooks and angles each time (not the same post copy)

**Internal amplification**
- [ ] Post the content link in the relevant Slack channel (#marketing, #sales, #customer-success-team, or #directors)
- [ ] Ask 1-2 team members to like/comment to seed engagement

---

### Phase 2: Mention Outreach (day 0-2)

For each person/tool identified in Step 2:

**Twitter/X @mention:**
- [ ] @mention them in a tweet referencing the content (see templates)
- [ ] Keep it specific: "Your [X] insight shaped how I think about [Y]"

**LinkedIn comment/tag:**
- [ ] Comment on a recent LinkedIn post of theirs referencing the content
- [ ] Or post directly tagging them with specific credit

**Direct DM (for close contacts only):**
- [ ] Send a brief DM to personal contacts who are named or inspired the content
- [ ] One sentence, no ask, just notification

**Email outreach (for influencers / bloggers):**
- [ ] Identify any influencer or blogger mentioned or relevant to the content
- [ ] Send a one-paragraph personalized email with a subject line referencing their work
- [ ] Use template: "I referenced your [specific work] in [content title]. Wanted to make sure you saw it."

---

### Phase 3: Community Distribution (day 1-5)

**Relevant communities (choose applicable):**
- [ ] Reddit: find the most relevant subreddit(s), post with native-feeling title (no spam)
- [ ] Hacker News: if technical or founder-relevant, submit and engage in comments
- [ ] LinkedIn Groups: share in 1-3 relevant professional groups with a context note
- [ ] Slack communities: share in any external Slack or Discord communities the owner is active in
- [ ] Product Hunt: if it is a product launch, submit to Product Hunt

**Niche directories:**
- [ ] If it is a template or checklist: submit to YourCompany template library
- [ ] If it is an AI/agent tool announcement: submit to relevant MCP directories (see MCP Directory spreadsheet)
- [ ] If it is a case study: add to Atlas/Sources/ and link from Atlas/Companies/[company].md

---

### Phase 4: SEO and Internal Linking (day 1-7)

- [ ] Find 2-3 existing high-traffic pages or blog posts on the relevant company website that should link to this content
- [ ] Coordinate internal links with the person responsible for the website or SEO. Send a task or email only with the owner's approval.
- [ ] Submit URL to Google Search Console for indexing (if blog)
- [ ] Add to the relevant content inventory or sitemap update

---

### Phase 5: Repurposing (day 3-14)

Turn the content into additional formats to extend reach:

**Quick wins:**
- [ ] Extract 3-5 standalone tweet-worthy quotes or stats from the content and schedule them over 2 weeks
- [ ] Convert key framework or checklist into a LinkedIn carousel (use `marketing/create/linkedin/SKILL.md`)
- [ ] Pull out one insight for a short Twitter/X thread (use `marketing/create/twitter-thread/SKILL.md`)

**Medium effort:**
- [ ] If blog post: record a short Loom walkthrough (2-3 min) and post to LinkedIn
- [ ] If long-form: condense into a one-pager for sales enablement use

**High effort (if content is strategic):**
- [ ] Pitch for syndication on a relevant publication (Business Insider, Inc, Medium partner program)
- [ ] Pitch as a guest post to a relevant blog in the same niche

---

### Phase 6: Email (if applicable)

- [ ] If there is an email list: include in next scheduled newsletter
- [ ] If it is a product update: send a standalone product announcement email via HubSpot
- [ ] If it is a case study: add to the post-demo follow-up email sequence

---

### Phase 7: Link Roundups (day 3-10)

- [ ] Search for weekly link roundups in the content's niche ("weekly roundup" + keyword)
- [ ] Email 3-5 roundup curators with a one-sentence pitch
- [ ] Track pitches in the output doc

---

### Phase 8: Retrospective (day 14-30)

- [ ] Check traffic/views on the primary platform
- [ ] Check LinkedIn post impressions and engagement
- [ ] Check Twitter impressions and bookmarks
- [ ] Note which distribution channels drove the most traffic
- [ ] Update `x_System/Skills/marketing/promote/learnings.md` with channel performance notes

---

## Creator and Influencer Links: Raw URLs Only

**Creator links are raw URLs.** Every link we give an X, YouTube, TikTok, Instagram, newsletter or podcast creator or partner is the plain URL, such as `https://product.example`, with no UTM tags, no per-creator tracking parameters and no shortener. Creator results come from other signals: each creator's X post analytics (impressions, engagements and link clicks), product.example referral traffic from t.co and each platform in the post window, and the signup spike in the hours after each post. Those results are reported as reach and assisted signups, never as proven conversions, because no UTM means not counted. Our own ads keep their UTMs; our own social posts never carry them. Enforced by `check_creator_utm_links` in `email_qa_gate.py`, which `request_approval.py` also runs on Slack and Teams drafts.

## Mention Outreach Templates

### Twitter @mention
```
Just published [content title]. Your [specific work/quote/insight] was a direct influence. [URL]
```

### LinkedIn tag
```
I cited [Name]'s work on [specific topic] in my latest [article/post]. If you haven't read their [work], it's worth your time. [URL]
```

### DM (close contacts)
```
Hey [Name], wrote something you might find interesting: [URL]. You're mentioned in it for [specific reason].
```

### Email (influencers/bloggers)
```
Subject: Referenced your [specific article/research] in my latest post

Hi [Name],

I published [title] today: [URL]

I referenced your [specific piece] in section [X] -- it shaped my thinking on [topic].

Wanted to make sure you saw it. No ask, just wanted to give you credit.

[the owner's signature]
```

---

## Output Document Format

Save to `Inbox/Promote - [Content Title] - YYYY-MM-DD.md`:

```markdown
---
content_title: [Title]
content_url: [URL]
publish_date: YYYY-MM-DD
product: [YourCompany / Personal / relevant blog or website]
source_task: [link to originating task]
---

# Promotion Brief

**Title:** [Title]
**URL:** [URL]
**Audience:** [description]
**Named mentions:** [list all people, tools, companies mentioned]

## Mention Outreach

| Person/Tool | Handle | Channel | Draft | Sent? |
|---|---|---|---|---|
| [Name] | @handle | Twitter | [draft text] | [ ] |

## Checklist Progress

[paste the promotion checklist with checkboxes]

## Retrospective (fill in at day 14-30)

- Primary channel: [impressions/views]
- Best-performing distribution: [channel]
- Mention responses received: [Y/N, from whom]
- Key learning: [one sentence]
```

---

## Rules

- Never send outbound messages directly. Create drafts. All email and DM drafts save to `Inbox/` for the owner to approve and send.
- Follow all comms safety rules. Before any draft, run `x_System/Skills/comms/outbound-consistency/SKILL.md`.
- No em dashes in any output.
- No sensitive data (ARR, MRR, revenue, customer counts) in any public-facing content.
- The mention-notification step is the highest-leverage activity. Prioritize it over generic distribution channels.
- Focus on the channels the owner is actually active on: LinkedIn and Twitter/X are primary. Reddit and Hacker News only if the content is a genuine fit.
- Quality over quantity. Three genuine outreach messages beat thirty generic submissions.

---

## Integration

- For creating repurposed content, delegate to: `marketing/create/linkedin/SKILL.md`, `marketing/create/twitter-thread/SKILL.md`, `marketing/create/tweet/SKILL.md`
- For publishing live, use: `x_System/Skills/utilities/api/x-api/SKILL.md` (Twitter) and Blotato MCP (scheduling)
- For SEO internal linking, coordinate with the person responsible for the website or SEO.
- For email campaigns, use the configured email platform, such as HubSpot via `x_System/Skills/utilities/api/` or gws CLI.
- For content pipeline tracking, see: `x_System/Assistant/content/_master.md`

---

## Related Tasks / State

- Source task: [[Design Content Promotion System]]
- Use YourCompany's content promotion checklist, if available.


[[Work]]
