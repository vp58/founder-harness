---
name: site-d
description: Manage and deploy the site-d.example website (Astro + Cloudflare Pages).
argument-hint: [action] [page]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch
version: 1.3
last_updated: 2026-12-22
---

# Sub-skill: site-d.example Website

> **Copy default:** every headline, subhead, body line and button on this site is written with `marketing/create/copy/value-equation/SKILL.md`. This site's voice, claims and length rules still win the wording.

> **P0, enforced: never take a live page offline.** No unpublish, draft, private, trash, delete, future date, noindex, slug, category or URL change, redirect away, or deploy that drops a live page on this property without the owner approving it through `x_System/Scripts/live_page_gate.py`: one approval per enumerated manifest (every page listed, one change, one two-digit code), never a series of per-page codes; pages beyond the listed manifest need a new approval. A hook, a runtime guard in every python3 process and the deploy checks block everything else. Restoring a page with its original date is always allowed. Detail: AGENTS.md "Never Take a Live Page Offline".


Manage the e-commerce education blog. Edit content, add posts, update styling, build, and deploy.

## Repository

- **Local path:** `__HOME__/Websites/site-d`
- **Repo:** private Git repository
- **Branch:** `main`
- **Framework:** Astro 5 (Bigspring Light theme by Themefisher) + Tailwind CSS v4
- **Hosting:** Cloudflare Pages (free tier). Unless Git auto-deploy is connected, deploy with `wrangler pages deploy`, see Deployment.
- **Domain:** site-d.example
- **Registrar:** your domain registrar
- **DNS:** Cloudflare nameservers

## Quick Commands

**Install (use temp cache to avoid permission issues):**
```bash
cd __HOME__/Websites/site-d && npm install --cache /tmp/npm-cache-site-d --legacy-peer-deps
```

**Build:**
```bash
cd __HOME__/Websites/site-d && npx astro build
```

**Preview:**
```bash
cd __HOME__/Websites/site-d && npx astro preview
```

**Dev server (hot reload):**
```bash
cd __HOME__/Websites/site-d && npx astro dev
```

**Deploy (git push does NOT deploy; wrangler is the real deploy):**
```bash
cd __HOME__/Websites/site-d && npx astro build && npx wrangler pages deploy dist --project-name site-d --branch main
```
Auth: Cloudflare API token from the system keychain (`CLOUDFLARE_API_TOKEN`). Still commit source to `main` for history, but committing/pushing alone does not deploy unless Git auto-deploy is connected.

## Site Structure

```
src/
  config/
    config.json           # Site title, base URL, pagination, metadata
    menu.json             # Navigation links (main + footer)
    social.json           # Social media links
    theme.json            # Theme colors and typography
  content/
    blog/                 # Blog posts (Markdown)
      -index.md           # Blog listing page config
    pages/                # Static pages (privacy-policy, terms-conditions, elements)
    homepage/             # Homepage config (-index.md: banner, features, services, CTA)
    contact/              # Contact page config
    faq/                  # FAQ page config
    pricing/              # Pricing page config (unused, can be removed)
  layouts/
    components/
      Post.astro          # Blog post card component
      SimilarPosts.astro  # Related posts component
      Cta.astro           # Call-to-action component
    partials/
      PostSingle.astro    # Single post layout
      Header.astro        # Site header
      Footer.astro        # Site footer
    Base.astro            # Base HTML layout
    shortcodes/           # MDX shortcode components (Tabs, Accordion, Video, etc.)
  pages/
    index.astro           # Homepage
    blog/
      index.astro         # Blog listing
      [single].astro      # Single blog post
      page/[slug].astro   # Blog pagination
    contact.astro         # Contact page
    faq.astro             # FAQ page
    [regular].astro       # Dynamic pages (privacy, terms, etc.)
  styles/
    main.css              # Main styles
    base.css              # Base typography and resets
    components.css        # Component styles
    buttons.css           # Button styles
    navigation.css        # Nav styles
    utilities.css         # Utility classes
public/
  images/                 # Static images
```

## Content Schema

**Blog Posts** (`src/content/blog/*.md`):
```yaml
---
title: "Post Title"
description: "Meta description..."
date: 2016-06-22T00:00:00Z
image: "https://site-d.example/wp-content/uploads/..." # optional, external URL
authors: ["the owner"]
categories: ["Business Systems"]                      # array of strings
tags: ["startup", "yourcompany"]                   # array of strings (max 5)
draft: false
---
```

**Pages** (`src/content/pages/*.md`):
```yaml
---
title: "Page Title"
description: "Meta description"
draft: false
---
```

**Homepage** (`src/content/homepage/-index.md`):
Uses structured YAML frontmatter with `banner`, `feature`, `services`, `workflow`, and `call_to_action` sections.

**Categories in use:** list them from the live site before you pick one.

## Design System

- **Theme:** Bigspring Light (Themefisher)
- **CSS:** Tailwind CSS v4
- **Fonts:** Lato (body, 300/400/700) + system defaults
- **Content width:** Standard Bigspring container
- **Post cards:** Title + author + date + category + excerpt
- **Homepage:** Hero banner + feature grid + service showcases + workflow + CTA

## Our Role

We manage content and styling. We are NOT redesigning the site.

**We do:**
- Add/edit blog posts in `src/content/blog/`
- Update pages in `src/content/pages/`
- Modify site config (title, nav, social links) in `src/config/`
- Update homepage content in `src/content/homepage/-index.md`
- Adjust component styling in `src/styles/`
- Build and deploy

**We do NOT:**
- Add new npm packages without explicit instruction
- Change the theme's core layout components
- Modify the build pipeline
- Deploy live changes without the owner's explicit approval of the exact live action

## Images (Mandatory Default Rule)

All new site-d posts MUST follow your site's configured image style unless explicitly overridden by the owner.

**Image Workflow:**
1. Pick subject (use literal/obvious if the owner doesn't specify)
2. Generate prompt using `image-generation/SKILL.md`
3. Render using `x_System/Skills/marketing/create/image/SKILL.md`
4. Default output: `1200x675` (16:9), save to `public/images/featured/[post-slug].png`
5. Set post frontmatter: `image: /images/featured/[post-slug].png`
6. Build and verify

## Adding a New Post

1. Create `src/content/blog/slug-name.md`
2. Add frontmatter matching the schema above
3. Write content in Markdown
4. Generate featured image using `image-generation/SKILL.md`
5. Build locally to verify
6. Push to deploy

## Alternatives / Demand Posts (eSW variant)

Alternatives articles should disclose shared ownership and commercial interests. site-d ships these as blog POSTS (the Astro site has no demand-page template). The governing spec lives in the YourCompany demand-page skill; this section covers the site-d-specific mechanics.

Canonical rules (read first, do not restate here):
- `marketing/websites/yourcompany/demand-page/SKILL.md` (cross-property hard rules: one product per numbered item, incumbent never listed as its own alternative, documented evaluation criteria, in-body JSON-LD hygiene)
- `marketing/websites/yourcompany/references/alternatives-product-funnel-spec.md` (use the shared research as a starting point, evaluate products against store-operator needs, explain ranking criteria and disclose affiliations)

Publishing mechanics for alternatives articles:
1. **Post, not page**: `src/content/blog/<keyword-slug>.md`, standard frontmatter, eSW ecommerce-operator framing.
2. **Images**: hero (featured) + one inline image per ranked tool, 1200x672, generated via `marketing/create/image/SKILL.md` daisy chain and QA-passed. Inline images live in `public/images/inline/`, hero per the Images rule above. Every image needs a correct per-tool alt.
3. **Structure**: comparison table ABOVE the numbered tool list, incumbent only in a labeled incumbent section placed at the TOP before the alternatives that describes what the core tool is (never numbered, never a table row, never a "Choose {X} when" bullet, never in the intro tool enumeration; see the demand-page incumbent rule parts a+b), FAQ section with matching FAQPage JSON-LD in the post, include relevant product links with clear commercial disclosures.
4. **Schema gotcha (fixed in src)**: `plainify()` used to leak a trailing newline into the BlogPosting `headline` / `og:title`. If titles look padded, check `Base.astro` / `PostSingle.astro` trimming before blaming content.
5. **Internal links**: 3 contextual outbound links from the new post to existing site-d posts, AND 3 inbound links added to existing site-d posts pointing at the new post (anchor on the keyword). Each inbound edit requires rebuild + wrangler deploy.
6. **Deploy + verify**: `npx astro build && npx wrangler pages deploy dist --project-name site-d --branch main` (git push does NOT deploy). Then QA from fresh live fetches: HTTP 200, BlogPosting + FAQPage JSON-LD both parse, no visible `@context` text, rankings match the stated evaluation criteria, affiliations are disclosed, all images 200 with alts. Cloudflare edge can serve a stale copy briefly; re-fetch cache-busted before declaring a miss.

## SEO

The site has comprehensive SEO built into `Base.astro`:
- Canonical URLs on every page
- JSON-LD structured data (WebSite + BlogPosting schemas)
- Open Graph + Twitter cards with full metadata
- Article-specific OG tags (published_time, author)
- Auto-generated sitemap at `/sitemap-index.xml`
- robots.txt allowing all, blocking `/api/*`



- Removed all empty `tags: []` lines (83 posts)
- Fixed empty `alt=""` attributes in layout components
- Added `title` attribute to all 54 YouTube iframes
- Upgraded ~70 `http://` links to `https://`
- Fixed broken `(url)` markdown links to proper `[text](url)` format
- Fixed truncated `...` meta descriptions
- Fixed footer duplicate topic links
- Remaining: ~63 files with `http://` links on dead/obscure domains (intentionally left)

## Migration History







## Deployment

- **Cloudflare Pages project:** `site-d`
- **Pages URL:** `https://site-d.pages.dev`
- **Custom domains:** `site-d.example`, `site-d.example`
- **Deploy command:** `cd __HOME__/Websites/site-d && npx astro build && npx wrangler pages deploy dist --project-name site-d --branch main`
- **Git push does NOT auto-deploy.** Unless GitHub integration is connected for your project, Wrangler is the deploy path. Token: stored in the system keychain.

## User-Facing Link Reporting (Mandatory)

When reporting outcomes to the owner, only share the live production URL on `https://site-d.example/...` unless they explicitly ask for an internal or non-production link.

- Do not include repo URLs in normal status updates
- Do not include Cloudflare preview or `pages.dev` URLs in normal status updates
- Do not include local file paths as the primary destination when the change is already live
- Preview URLs may be used internally for verification, but the user-facing response should still show only the live `site-d.example` link
- If the change is not live yet, say that plainly instead of sending a preview URL unless the owner explicitly asks for one

## TODO

- [ ] Connect to Cloudflare Pages
- [ ] Point DNS to Cloudflare
- Verify end-to-end contact form delivery.
- [x] Verify live site and cancel the old hosting

## Related

- Cloudflare skill: `x_System/Skills/utilities/cloudflare/SKILL.md`
- Migration plan: `Inbox/WordPress to Astro Migration Plan.md`
- Astro skill: `x_System/Skills/marketing/web-design/astro-websites/SKILL.md`
- Parent skill: `x_System/Skills/marketing/web-design/SKILL.md`
- owner-blog (sister site): `x_System/Skills/marketing/websites/owner-blog/SKILL.md`
- Related site: `x_System/Skills/marketing/websites/side-project/SKILL.md`

[[Work]]

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
