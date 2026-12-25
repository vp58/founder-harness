---
name: owner-blog
description: Manage and deploy the blog.example website (Astro + Cloudflare Pages).
argument-hint: [action] [page]
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch
deps: [slack-api, teams-api]
version: 1.3
last_updated: 2026-12-22
---

<!-- voice-first-step -->
> **Step 0, voice first.** Before writing a word in the owner's name, run `python3 x_System/Skills/marketing/voice-lab/scripts/voice_lab.py voice --channel blog --locked <file of their own words, optional> --task <label>` and read the whole pack it prints. It puts their voice guide first (`Atlas/Reference/Writing as Owner.md`; for email, `comms/email/VOICE.md` first), then the measured layers and real pieces that went out under their name, and ends with a VOICE RECEIPT id. This step comes before every other step in this file. The anti-slop checker refuses to run without the receipt, and their public posts and pasted social copy are refused without a voice-backed PASS. Their guide and their locked lines outrank every checker, writing system and template below. Entry point and routing: `marketing/voice-lab/SKILL.md` (Voice first).

> **Writing paths.** Before drafting, offer the writing paths printed at the end of the voice pack, Storyworthy first (`storyworthy-five-second-moment`, a true story built on one five-second moment of change). A path the owner names wins; otherwise rotate and label each variation with its path. Picking Storyworthy: rerun `voice_lab.py voice --channel <c> --system storyworthy-five-second-moment`. Canonical: `marketing/create/writing-systems/SKILL.md` (Writing paths).

# Sub-skill: blog.example Website

> **Copy default:** every headline, subhead, body line and button on this site is written with `marketing/create/copy/value-equation/SKILL.md`. This site's voice, claims and length rules still win the wording.

> **P0, enforced: never take a live page offline.** No unpublish, draft, private, trash, delete, future date, noindex, slug, category or URL change, redirect away, or deploy that drops a live page on this property without the owner approving it through `x_System/Scripts/live_page_gate.py`: one approval per enumerated manifest (every page listed, one change, one two-digit code), never a series of per-page codes; pages beyond the listed manifest need a new approval. A hook, a runtime guard in every python3 process and the deploy checks block everything else. Restoring a page with its original date is always allowed. Detail: AGENTS.md "Never Take a Live Page Offline".


Manage the owner's personal blog. Edit content, add posts, update styling, build, and deploy.

## One-Message-to-Live Contract (P0, standing rule)

"Post to owner-blog", "publish this to owner-blog", "run the full build", or any equivalent is a SINGLE-SHOT instruction. It authorizes and requires the full build + deploy + live verification in ONE turn. The owner must never send a second message to get a post live. Do not hold for a preview, a scope confirmation, or a "should I deploy?" question. Never leave a post built-but-not-deployed, staged-but-not-live, or committed-but-not-live. A post is DONE only when its live URL is confirmed live end to end.

The only acceptable reason to stop short is a genuine EXTERNAL block you cannot clear yourself (for example the build hard-fails on a missing hero you cannot generate, or the domain is down). A credential or wrangler error is NOT a blocker until `python3 __HARNESS_HOME__/x_System/Scripts/deploy-access-check.py --site owner-blog` says NO_ROUTE; if it says OK, deploy with the route it prints. Any blocker report must quote that output (the Discord send gate refuses a blocker report for a site the resolver can still deploy). In that case, report exactly what is blocked and what you tried. Never stop short for a judgment/preview reason.

Execute every publish through the isolation deploy helper so this is guaranteed mechanically, not by memory:

```bash
cd __HOME__/Websites/owner-blog
scripts/deploy-post.sh <post-slug> [<post-slug> ...]
```

`scripts/deploy-post.sh` does the whole one-shot flow: it holds every OTHER uncommitted post (and its images) out of the build (held-post guard), builds (validate:content + validate:heroes + astro build), runs `wrangler pages deploy` to the Pages project `owner-blog`, restores every held file byte-identical (even on crash), then verifies each target is live (HTTP 200, hero present, 0 em dashes) and exits non-zero if any target is not confirmed live. Use `--dry-run` first only if you want to prove isolation without deploying.

After the helper reports VERIFIED LIVE, commit ONLY the target post so git matches live (never "a commit that is not live"), leaving any held/held posts untracked:

```bash
git add src/content/posts/<slug>.md public/images/featured/<slug>.png public/images/posts/<slug>-*.png 2>/dev/null
git commit -m "Publish: <slug>" && git push origin main
```

Do NOT `git add -A` or `git commit -A`: that would sweep in unrelated held posts. Add only the target's files by name.

### Why the isolation exists (deploy hygiene, P0 held-post guard)

owner-blog deploys the WHOLE repo: `npm run build && wrangler pages deploy dist` ships everything in `dist/`, and Astro copies `public/` verbatim into `dist/`. So a naive deploy also publishes any other uncommitted post sitting in `src/content/posts/` AND any of its images in `public/images/`, even if that post's page is never linked. A held post leaking early is a real problem, not just untidiness. The isolation is therefore mandatory on every publish, not optional cleanup.

The isolation lever is real and verified: Astro's `getSinglePage()` (`src/lib/contentParser.astro`) drops `draft: true`, and a post file that is not present in `src/content/posts/` produces no route at all. The helper physically moves each held post AND its slug-scoped images (`public/images/featured/<slug>.png`, `public/images/posts/<slug>-*`) aside before the build so they cannot render or ship, then moves them back untouched. Any staged post that names or links YourProduct stays 404 as a side effect, every time.

### Hero up front (build hard-fails without it)

`npm run build` runs `npm run validate:heroes`, which hard-fails if any recent post lacks a 1200x675 orange-clay PNG hero. So a publish will stall on a missing hero unless you generate it FIRST. Before invoking the deploy helper, generate and validate the orange-clay 1200x675 hero for the target post (see the Hero Image Workflow below). The helper preflight also refuses a target whose `image:` file is missing, with a clear message, so you never discover it mid-deploy.

## Repository

- **Local path:** `__HOME__/Websites/owner-blog`
- **Repo:** `git@github.com:your-github-user/owner-blog.git`
- **Framework:** Astro 5 (configured for your theme) + Tailwind CSS v4
- **Hosting:** Cloudflare Pages project `owner-blog` (or your configured Pages project). Deploys locally via `scripts/deploy-post.sh` with your `cloudflare-api-token`. Does NOT auto-deploy on push.
- **Domain:** blog.example
- **Registrar:** <domain-registrar>

## Quick Commands

**Install (use temp cache to avoid permission issues):**
```bash
cd __HOME__/Websites/owner-blog && npm install --cache /tmp/npm-cache-blog
```

**Build:**
```bash
cd __HOME__/Websites/owner-blog && npx astro build
```

**Preview:**
```bash
cd __HOME__/Websites/owner-blog && npx astro preview
```

**Dev server (hot reload):**
```bash
cd __HOME__/Websites/owner-blog && npx astro dev
```

**Deploy a post (one-shot, isolated, verified) - PREFERRED for publishing content:**
```bash
cd __HOME__/Websites/owner-blog && scripts/deploy-post.sh <slug> [<slug> ...]
```
Use this for any content publish. It isolates the target from other uncommitted/held posts, deploys, and verifies live. See the One-Message-to-Live Contract at the top.

**Raw deploy (build + deploy the whole repo, NO isolation):**
```bash
# Do not use npm run deploy:cf-workers (disabled for Cloudflare Pages). For a non-content change with no
# uncommitted posts on disk, run the helper with the posts you want live, or:
cd __HOME__/Websites/owner-blog && npm run build && npx esbuild worker.mjs --bundle --format=esm --outfile=dist/_worker.js && CLOUDFLARE_API_TOKEN=<get-secret cloudflare-api-token> npx wrangler pages deploy dist --project-name=owner-blog --branch=main
```

WARNING: it ships EVERY uncommitted post in `src/content/posts/` plus every image in `public/`, with no held-post guard. Only use it for non-content changes (styling, config) when there are no uncommitted posts on disk. For publishing a post, always use `scripts/deploy-post.sh` instead. The site deploys on **Cloudflare Pages** (not Cloudflare Workers); `worker.mjs` redirects run as the Pages `_worker.js`.

**Full workflow (publish a post, commit + deploy):** use the isolation helper, then commit only the target:
```bash
cd __HOME__/Websites/owner-blog
scripts/deploy-post.sh <slug>
git add src/content/posts/<slug>.md public/images/featured/<slug>.png public/images/posts/<slug>-*.png 2>/dev/null
git commit -m "Publish: <slug>" && git push origin main
```

Never `git add -A` when uncommitted held posts may be on disk; it would commit them. Add target files by name. Git push alone does NOT deploy; the helper's `wrangler pages deploy` is what pushes the build to Cloudflare Pages.

## Site Structure

```
src/
  config/
    config.json           # Site title, base URL, pagination, metadata
    menu.json             # Navigation links (main + footer)
    social.json           # Social media links
    theme.json            # Theme colors and typography
  content/
    posts/                # Blog posts (appear in paginated feed)
    archived-posts/       # Archived legacy posts (same URLs at /posts/[slug] but excluded from feed, RSS, categories)
    pages/                # Static pages (about, contact, articles, around-the-web)
    authors/              # Author profiles (owner.md)
    homepage/             # Homepage config (-index.md: banner + CTA)
    contact/              # Contact page config
  layouts/
    components/
      Post.astro          # Blog post card component
    PostSingle.astro      # Single post layout
  pages/
    index.astro           # Homepage
    posts/[single].astro  # Single post page
    search.astro          # Search (FuseJS)
  styles/
    components.css        # Component styles (content prose, iframe, tabs, etc.)
    base.css              # Base typography and resets
public/
  images/                 # Static images
```

## Content Schema

**Posts** (`src/content/posts/*.md`):
```yaml
---
title: "Post Title"
date: 2026-01-01T00:00:00Z
image: "/images/featured/post-slug.png"  # required for every post
authors: ["the owner"]
categories: ["Business"]                 # array of strings
tags: ["startup", "yourcompany"]      # array of strings
description: "Meta description..."       # optional
draft: false                             # optional
---
```

**Pages** (`src/content/pages/*.md`):
```yaml
---
title: "Page Title"
description: "Meta description"
---
```

**Categories in use:** list them from the live site before you pick one.

## Design System

- **Theme:** Northendlab Light (Themefisher)
- **CSS:** Tailwind CSS v4 with Tailwind Typography plugin (prose classes)
- **Fonts:** System defaults per theme
- **Content width:** `max-w-[1140px]` container
- **Post cards:** Image + title + author + date + category + excerpt
- **Responsive iframes:** Full width with `aspect-video` (YouTube embeds)

## Build & Deploy

The site has a known peer dependency warning (`@digi4care/astro-google-tagmanager` doesn't officially support Astro 6) but it doesn't affect builds. Always clean the `dist/` directory before building (`rm -rf dist`) to avoid stale prerender chunk errors.

## Sensitive Data Rule

- NEVER include sensitive business data: ARR, MRR, revenue, churn rates, customer counts, deal sizes, internal metrics, team size. Zero exceptions. Use relative framing or anonymized figures the owner has explicitly approved.
- A "post/publish to owner-blog" instruction IS the owner's approval for that live deploy; execute it end to end in one turn per the One-Message-to-Live Contract above. Do not re-ask for deploy approval on a post they told you to publish.
- Editing local files or a bare styling change with NO publish instruction still does NOT authorize a deploy. Absent a publish instruction, do not deploy.
- The publish is scoped: only the named target post(s) go live. The isolation guard keeps every other uncommitted post (including any held post) unpublished.

## Our Role

We manage content and styling. We are NOT redesigning the site.

**We do:**
- Add/edit blog posts in `src/content/posts/`
- Update pages in `src/content/pages/`
- Modify site config (title, nav, social links) in `src/config/`
- Adjust component styling in `src/styles/`
- Generate/update post imagery using the owner-blog image sub-skill
- Build and deploy

**We do NOT:**
- Add new npm packages without explicit instruction
- Change the theme's core layout components
- Modify the build pipeline

## Adding a New Post

1. Create `src/content/posts/slug-name.md`
2. Add frontmatter matching the schema above (`draft: false`)
3. Write content in Markdown
4. Run the Hero Image workflow below. This is required for every new post and must be done BEFORE deploy (the build hard-fails without a valid hero).
5. Run the Internal Link workflow below. This is required for every new post.
6. If the post also needs screenshots, diagrams, embeds, or other supporting visuals, add them as inline images in the Markdown body. Inline images are additional content assets and never replace the required hero image.
7. Publish end to end in one shot with the isolation deploy helper (holds all other uncommitted/held posts out, deploys, verifies live):
   ```bash
   cd __HOME__/Websites/owner-blog && scripts/deploy-post.sh slug-name
   ```
8. After it reports VERIFIED LIVE, commit ONLY the target's files (see the One-Message-to-Live Contract above). Do not `git add -A`.

## Post Writing System (default)

Writing a NEW owner-blog post follows the owner's default post-writing system, adapted for the blog's long-form essay voice. This governs the WRITING; the deploy, hero-image, and isolation mechanics elsewhere in this file are unchanged. Cross-surface doctrine: `x_System/Skills/marketing/create/reference/post-writing-system.md`.

Apply the four disciplines by default on every new post:

1. **Source from real material, not a recap.** Do not spin a post from a bare topic or a single article. Ground it in real business/vault/CRM material: the owner's pillars, YourCompany/YourProduct strategy and the owner's real operating context, recent customer/sales calls, Slack and Microsoft Teams threads/chats, shipped features, and the seven source categories in the idea-quality playbook. Full source list and connector contract: the "Content Sourcing: Team Activity" table in `x_System/Skills/marketing/create/linkedin/SKILL.md`; use equal windows, independent coverage states, and cross-post deduplication. Never fabricate a story, number, or event (Factual Plausibility Rule in the LinkedIn skill).
2. **Run the idea-quality playbook** (`x_System/Skills/personal/content-idea-generation/reference/idea-quality-playbook.md`): map to one of the owner's pillars, pick an `angle_type`, land the sharp sentence before writing. A weak sharp sentence means sharpen the idea, not polish a weak essay.
3. **QA discipline:**; AI word/phrase blacklist and banned-internal-vocabulary (`marketing/create/reference/banned-internal-vocabulary.md`); internal company positioning stays internal; YourCompany brand framing if YourCompany is named (`marketing/create/reference/yourco-brand-framing.md`); competitor-promotion gate; sensitive-data rule (below); outbound-consistency check. The `leverage` reading in the doctrine applies (banned as filler verb, allowed as the operational-leverage noun).
4. **The owner's voice:** load `Atlas/Reference/Writing as Owner.md` and `Efforts/Personal/Brand/owner-voice.md`, apply the owner's structural and editorial preferences. When the post tells something that happened to them, also apply the story layer `x_System/Skills/marketing/voice-lab/voice/story.md` (the Storyworthy method; `voice_lab.py voice --channel blog` loads it). owner-blog is long-form essay prose (real paragraphs, essay depth), NOT LinkedIn one-line cadence and NOT a tweet. It is the owner's personal blog, so its register is a shade more reflective/essayistic than a LinkedIn post, while retaining the owner's voice and editorial standards.

Cross-posting an existing LinkedIn/X post into an owner-blog essay is handled by `cross-post/SKILL.md`; that path inherits this same system (the source post already passed it; expand to essay form while preserving the original argument and voice).

## Links and Sources

owner-blog posts should read like essays, not research reports.

Do not add a `Sources`, `References`, `Further reading`, citation appendix, raw URL list, or footnote-style source block at the bottom of a post.

When a source, company announcement, article, report, or supporting reference is worth including, link it inline where the claim appears. The linked anchor text must be short: 1-3 words only. Good examples: `[Azure MCP](...)`, `[agent security](...)`, `[All-In](...)`. Bad examples: full-sentence anchors, naked URLs, "click here", or long source titles.

Use only as many external links as the article genuinely needs. Prefer one or two high-signal links embedded naturally in the prose over a visible source list. Internal links follow the separate Internal Links workflow below.

Before deploying, run `npm run validate:content`. This guard checks recent posts for source/reference sections, naked URLs, banned generic anchors, and link anchors longer than three words.

## Images

### Hero Image Rule

Every new owner-blog blog post MUST have a generated hero image in frontmatter. This is mandatory even when the post contains an inline screenshot, diagram, embed, photo, or other in-post image. Inline images support the article body; they do not satisfy the hero-image requirement.

Default rule: all new owner-blog hero images must use the owner-blog image style defined in `image-generation/SKILL.md` unless the owner explicitly requests a different visual approach for a specific post.

The image style is: **chunky 3D orange (#EF6655) sculptural objects on pure white backgrounds.** Subjects can be objects, animals, figures, landmarks, logos, symbols, or multi-object compositions (2-3 items). The aesthetic is warm, friendly, and toy-like, like smooth clay or resin figurines. See the image-generation sub-skill for full prompt template and rules.

Hard priority: the featured/header image must always remain an owner-blog orange clay style image. Never replace, overwrite, or satisfy the `image:` frontmatter with an infographic, diagram, screenshot, source image, chart, or any in-body visual, even if that asset has the right dimensions or passes a technical background check. If the orange clay hero fails QA, regenerate it or stop and ask the owner; do not substitute a different visual style.

For post assets, keep the roles separate:
- Header/featured image: `public/images/featured/[post-slug].png`, orange clay style only.
- Body/supporting images: `public/images/posts/[post-slug]-[descriptor].png`, may be diagrams, screenshots, charts, or explanatory visuals.

Before deploying, run `npm run validate:heroes`. This guard checks recent post headers for 1200x675 PNG dimensions and the orange clay visual signature, and fails text-heavy or diagram-like headers.

### Hero Image Workflow

When adding or updating any post:

1. If the owner specifies the subject, use it directly. Otherwise, pick a literal/obvious subject from the post content.
2. Generate the prompt using `image-generation/SKILL.md`
3. Render using `x_System/Skills/marketing/create/image/SKILL.md`
4. Default output: `1200x675` (16:9), saved to `public/images/featured/[post-slug].png`
5. Set post `image:` frontmatter to `/images/featured/[post-slug].png`
6. Build and verify card + post rendering.

Do not ship placeholder/generic visuals for new posts. For new posts, style-compliant hero image generation is required.
If the generated hero fails background, clipping, or visual QA, regenerate from a stricter prompt. Do not use background removal, masking, thresholding, flood fill, or pixel replacement to make a failed image pass.
Request the correct dimensions/aspect ratio in the generation call. If the model cannot generate 1200x675 natively, use the closest landscape option and crop-and-resize to target.

Storage boundary: owner-blog website images belong in the owner-blog website repository (`__HOME__/Websites/owner-blog/public/images/...`). Do not copy or stage those assets inside Harness vault unless a separate vault-local copy is explicitly needed, and then only under `x_System/Attachments/`.

### Inline Images

Inline images are allowed when they add evidence or context inside the article body, such as screenshots, diagrams, or source visuals. Save them under `public/images/posts/[post-slug]-[descriptor].png` or a similarly specific path, then reference them from Markdown.

Inline images must not be used in the `image:` frontmatter unless they are also a properly generated owner-blog hero image at 1200x675. A screenshot can appear in the post body, but the post still needs a separate generated hero image.

Do not copy an inline image over `public/images/featured/[post-slug].png`. Do not resize an inline diagram into the featured image path. This is a brand violation even when it fixes a build or QA blocker.

## Internal Links

Every owner-blog blog post MUST include at least one relevant internal link to another owner-blog post. Search existing internal posts before publishing and choose a target that naturally supports the current article's topic.

Default search workflow:

1. Identify 2-4 topic keywords from the draft.
2. Search `src/content/posts/` first for a relevant post. If no strong match exists there, search `src/content/archived-posts/`.
3. Do not link to the post itself.
4. Add exactly one natural in-body Markdown link unless the owner asks for more.
5. Link only 1-3 words of anchor text. Never link a full clause, sentence, or long phrase. Keep the surrounding sentence unlinked if more context is needed.
6. Prefer contextual sentence links over standalone "read more" lines.
7. Build and verify the linked URL exists.

For existing posts that lack internal links, apply the same workflow in batches. Keep edits minimal: add one relevant internal link without rewriting the article.

### Batch workflow

When updating multiple images in one session:
1. Generate all images (use batch Python scripts for efficiency)
2. Visually verify each image
3. Deploy: if the changes are only images on already-live posts and NO uncommitted held post is on disk, a single `rm -rf dist && npx astro build` + `npx wrangler deploy` is fine. If any uncommitted/held post is present, publish via `scripts/deploy-post.sh <slug> [<slug> ...]` (multiple slugs allowed) so nothing unrelated ships.
4. Single git commit covering the intended files by name (never `git add -A` with held posts on disk), then push

## Archived Posts Collection

Older archived posts live in `src/content/archived-posts/`. They:
- **Render at `/posts/[slug]`**: same URLs as regular posts, preventing broken links
- **Are in the sitemap and search**: so existing links and site search still resolve
- **Are NOT in** the paginated blog feed, category pages, or RSS

The `archived-posts` collection uses the same schema as `posts`. The route at `src/pages/posts/[single].astro` combines both collections for URL generation. The `PostSingle` component accepts both types.

**Important:** When moving posts between collections, always verify no duplicate files exist in both `posts/` and `archived-posts/`. Run: `for f in src/content/archived-posts/*.md; do [ -f "src/content/posts/$(basename $f)" ] && echo "DUP: $(basename $f)"; done`

## Migration History






- **Previous monitoring:** Sucuri (cancelled post-migration)
- **Email hosting:** managed independently of web hosting

## Cross-Posting from LinkedIn

To repurpose a LinkedIn post as an owner-blog blog post, use the cross-post sub-skill at `cross-post/SKILL.md`. It strips hashtags, generates a new owner-blog style featured image, and publishes.

## Design Audit (Post-Deploy QA)

After deploying any new or updated page, run a design audit:
- Load `x_System/Skills/utilities/design-auditor/SKILL.md`
- Run a quick audit (typography, color, spacing, hierarchy, accessibility) on the live page
- No critical (red) issues allowed before reporting completion

## Related

- Cross-post skill: `x_System/Skills/marketing/websites/owner-blog/cross-post/SKILL.md`
- Migration plan: `Inbox/WordPress to Astro Migration Plan.md`
- Migration task: `Efforts/Tasks/Active/Migrate All WordPress Sites to Self-Managed Host.md`
- Astro skill: `x_System/Skills/marketing/web-design/astro-websites/SKILL.md`
- owner-blog image prompt skill: `x_System/Skills/marketing/websites/owner-blog/image-generation/SKILL.md`
- Image render skill: `x_System/Skills/marketing/create/image/SKILL.md`
- Parent skill: `x_System/Skills/marketing/web-design/SKILL.md`

[[Work]]

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.
