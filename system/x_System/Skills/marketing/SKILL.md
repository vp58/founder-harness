---
name: marketing
description: Marketing machine. Meta-skill that orchestrates content creation, brand management, social media, image generation, copy, positioning, and collateral maintenance across all products and channels.
argument-hint: [action] [product] [channel]
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.1
last_updated: 2026-03-02
exportable: true
---

# Skill: Marketing Machine

Meta-skill that orchestrates all marketing functions across products and channels. Generates content, maintains collateral, audits brand consistency, and executes across channels. Knows where everything lives and how the pieces connect.

**STOP. Before writing anything, load all required files for the product. Do not write from memory.**

**Right problem first.** Before polishing wording, ads, scripts, emails, campaigns, or a strategy itself, identify the prospect's most painful problem and the most valuable outcome for their business. Rough wording about the highest-value thing converts better than smooth wording about something low-value. Practical check: "Before polishing: is this the prospect's most painful problem / most valuable outcome?" Canonical: `x_System/Skills/thinking/right-problem-first/SKILL.md`.

## Reference Structure

- **Cross-entity/shared files** stay in `reference/`: `registry.md`, `copilot.md`, `outreach-framework.md`, `competitive.md`, `channels.md`, plus the four extracted reference files below.
- **Entity-specific files** live at `{reference_path}/{slug}-{type}.md`, where `reference_path` is defined per product in `reference/registry.md`. Files are flat in the entity folder with no topic subfolders.

## Loading Protocol

Load universal files first, identify the product slug from `registry.md`, then load entity-specific reference files by path convention. Task-specific files (customer stories, competitive, SEO, collateral) layer on top.

See `reference/loading-protocol.md` for the full step-by-step protocol, path tables, and task-specific additions.

## Scope

Argument: $ARGUMENTS (default: `status`)

### Core Actions

| Action | Description |
|--------|-------------|
| `status` | Dashboard of collateral health, content pipeline, channel activity |
| `audit [product]` | Audit all collateral for a product. Flag stale, missing, inconsistent |
| `create [type] [product]` | Create new marketing content (see Content Types) |
| `update [file]` | Update existing collateral to match current positioning and brand guide |
| `publish [channel] [content]` | Prepare content for a specific channel (format, length, tone) |
| `campaign [product] [goal]` | Plan a multi-channel campaign with content calendar |
| `copy [type] [product]` | Write marketing copy (email, landing page, ad, social post, etc.) |
| `image [type] [product]` | Generate image prompts or creative briefs for visual assets |
| `brand check [content]` | Check any content against the Brand Style Guide |
| `collateral [product]` | List all existing collateral for a product with locations |
| `ideas [product] [channel]` | Generate content ideas for a product/channel combination |
| `competitive [topic]` | Competitive positioning analysis |
| `google-ads [action]` | Run any Google Ads action. Delegates to `google-ads/SKILL.md`. |
| `seo [product] [action]` | Run any SEO action. Delegates to `seo/SKILL.md`. |
| `pipeline` | Show content pipeline across all products and channels |
| `website [product] [action]` | Update product website (clone, edit, build, deploy). See Websites section. |

### Product Scope

Product keys and aliases are defined in `reference/registry.md`. Resolve the product slug from the registry, then load reference files using the path conventions in the Loading Protocol above. If no product specified, infer from context or ask.

## Content Types

Each content type with a sub-skill has detailed templates and platform-specific rules. **Load the sub-skill before creating that type.** Includes sub-skills for blog, copy, linkedin, tweet, twitter-thread, youtube, tiktok, instagram, security-dispatch, video-edit, pitch-deck, meta-ad, two-pager, one-pager, and flyer. Also covers content types without sub-skills (email-marketing, landing-page, case-study, etc.) and visual content types (social-graphic, ad-creative, infographic, thumbnail, hero-image, diagram).

See `reference/content-types.md` for the full sub-skill directory, other content types, and visual content types.

## Content Creation Rules

0. **No em dashes.** Never use em dashes (, ) anywhere in marketing content. Use a period, comma, or restructure. This applies to all deliverables: copy, decks, one-pagers, two-pagers, blog posts, social posts, ads, dispatches, and proposals.
1. **Voice and format are law.** Follow `x_System/Skills/comms/SKILL.md` for shared voice and persona alignment, and route to channel skills (`comms/email`, `comms/slack`, `comms/linkedin`) when drafting channel-specific outbound copy. Follow `Atlas/Reference/Writing as Owner.md` for voice. No exceptions.
1a. **Outbound consistency gate is mandatory.** Before any outbound draft, publish action, or delegated send instruction, run `x_System/Skills/comms/outbound-consistency/SKILL.md`. If contradiction result is FAIL, stop and request explicit override.
1b. **Collateral auto-execution is mandatory.** For renderable collateral sub-skills (especially `two-pager` and `pitch-deck`), run end-to-end by default: draft, render, PDF assembly, Drive upload, and return link in one pass. Do not pause to ask whether to render or upload unless the user explicitly requests draft-only output.
2. **Product positioning is context.** Load the product reference before writing. Use current positioning, not outdated framings. Use the latest approved product category and retire superseded descriptions.
3. **Draw from real material.** Reference actual customer stories, actual product capabilities, actual metrics. Check vault for existing case studies, sales calls, and customer data before inventing examples.
4. **Channel-native formatting.** Each channel has its own formatting rules. A LinkedIn post is not a blog post reformatted. See `reference/channels.md` for channel-specific guidelines.
5. **Source everything.** If referencing a stat, customer, or claim, include the source. Link back to vault notes, Drive files, or external URLs.
5a. **Claim verification gate is mandatory.** For any Tier 1 or Tier 2 output (investor materials, proposals, decks, external content), run `x_System/Skills/comms/claim-verification/SKILL.md`. Every factual assertion must meet the minimum evidence level for the output tier. Do not inflate, infer, or fabricate claims.
6. **Personal-brand integration is mandatory.** If output is for the owner's personal brand, capture and update ideas via `x_System/Skills/content/capture/SKILL.md` (universal content system). Source of truth is `x_System/Assistant/content/_master.md` (filter `property:[owner]`):
   - idea-only request -> `/content capture "[idea]"` -> lands in `## Inbox`
   - draft generated -> move idea to `Drafting` via `content/SKILL.md move [id] drafting`
   - published confirmed -> mark published via `content/SKILL.md publish [id] [url]`
   - check pipeline state before creating content: filter `_master.md` by `property:[owner]` and `status:next-14-days`
   - if the idea comes from a trending article, social post, newsletter, report, or external URL, capture the exact source artifact as `trend_post:` or `source_post:` on the `_master.md` idea line
7. **Google Docs formatting contract is mandatory.** If delivering a Google Doc, route through `x_System/Skills/marketing/create/google-docs/SKILL.md` and enforce structured heading/list/table styles before sharing links.

## Collateral Maintenance

### Audit Process (`audit [product]`)

1. Load the collateral inventory from `{reference_path}/{slug}-collateral-inventory.md`
2. Check each item for freshness (>90 days stale), positioning alignment, brand consistency, completeness, and cross-references
3. Output an audit report with severity levels: Critical, Stale, Gap, Minor
4. Save audit report to `x_System/Assistant/marketing/audit-YYYY-MM-DD.md`

### Update Process (`update [file]`)

1. Read the file
2. Load current product positioning and brand voice
3. Identify what needs changing, show proposed changes to the owner
4. Apply after approval

## Campaign Planning

Plan multi-channel campaigns with goal definition, audience, channels, content calendar, assets, measurement, and dependencies.

**Split, never bundle:** treat independently usable features as separate campaign subjects. Every calendar day, spotlight, post, video, ad, campaign, content idea, task and talking point gives each its own moment, angle, asset and owner line, without combining distinct features into one item. Split any other features that can stand alone the same way. A sentence that lists channels side by side (text, email, Slack, Teams, then web chat) is not a bundle. Rule id: split-features-never-bundle.

See `reference/campaign-planning.md` for the full campaign structure, output format template, pipeline management, pipeline file format, and Growth Ideas Database triggers.

## Image Generation

Use `marketing/create/image/SKILL.md` as the single rendering abstraction for generated images. Keep prompts narrative (not keyword lists), include target aspect ratio in the prompt, and rely on the image skill's `crop_and_resize` workflow (never raw `.resize()`).

See `reference/image-generation.md` for the generation script pattern, prompt structure, and platform dimension table.

## Design Audit (Universal Visual QA Gate)

**Every skill that produces visual output must run a design audit before delivery.** This applies to: decks, two-pagers, one-pagers, flyers, images, social media posts, blog hero images, ad creatives, website pages, landing pages, proposals, videos, and any other rendered visual content.

**Skill:** `x_System/Skills/utilities/design-auditor/SKILL.md`

**When to run:** After rendering is complete and before final delivery (Drive upload, deploy, or presenting to the user). Run on the final rendered output (screenshot, image file, or code).

**Audit scope for automated runs:** Use "Quick audit" mode (typography, color, spacing, hierarchy, accessibility) unless the user requests a full 17-category audit. This keeps the QA fast while catching the most impactful issues.

**What to audit:**
- For image-based content (decks, two-pagers, one-pagers, flyers): audit a representative sample of rendered pages/slides (first, middle, last at minimum)
- For web pages (proposals, landing pages, websites): audit the live page or a screenshot
- For social media images: audit each generated image
- For video: audit the thumbnail and key frame screenshots

**Pass criteria:** No critical (red) issues. Warnings (yellow) are acceptable but should be noted. Tips (green) are informational only.

**If critical issues are found:** Fix and re-render before delivery. Do not ship visual content with critical design issues.

## Competitive Positioning

When doing competitive analysis (`competitive [topic]`):

1. Check `Atlas/Companies/YourCompany.md` for existing competitive landscape
2. Search vault for any competitive notes or battle cards
3. Use web search for current competitor positioning
4. Output: positioning map, messaging differentiation, proof points, content opportunities

## Integration with Other Skills

Delegates to: `l-and-d` (training as marketing), `gmail-api` (emails, testimonials), `google-drive-api` (assets, shared folders), `slack-api` (coordination, draft review), `vault-ace` (filing), `task-management` (action items), `research` (R&D enrichment), `youtube-transcript` (video repurposing), `video` (production pipeline), `frontend-design` (new websites), `google-ads` (sub-skill at `google-ads/SKILL.md`), `seo` (sub-skill at `seo/SKILL.md`), Apollo MCP (lead enrichment, contact search).

For live X/Twitter posting after the owner approves the content and its publication, use `x_System/Skills/utilities/api/x-api/SKILL.md`. Use the official X API via `x_client.py`, with OAuth 1.0a static keys for writes and an app-only bearer for reads. Store keys in the configured credential store. Do not use browser-cookie auth or the bird CLI.

## Key Files

**Reference files** (in `reference/`): `registry.md` (product registry, source of truth), `copilot.md`, `outreach-framework.md`, `channels.md`, `competitive.md`, `loading-protocol.md`, `campaign-planning.md`, `image-generation.md`, `content-types.md`.

**Entity-specific** (in `{reference_path}/`): Resolve path from `registry.md`. Pattern: `{slug}-facts.md`, `{slug}-voice.md`, `{slug}-brand.md`, `{slug}-positioning.md`, `{slug}-products.md`, `{slug}-{purpose}.md`, `{slug}-customer-stories.md`, `{slug}-content-themes.md`, `{slug}-seo-keywords.md`, `{slug}-collateral-inventory.md`, `{slug}-website-pages.md`.

**Swipe file**: Swipe file: every ad, video, post or campaign the owner flags as a good example goes in the one unified swipe file, the configured marketing examples library, under its section (YourCompany, YourProduct or General) with the next entry number. Tag every entry with a `**Tags:**` line of nested tags (`#swipe/for/`, `/format/`, `/channel/`, `/technique/`, `/goal/`, `/source/`, at least one per facet, reuse existing values) and add its row to the file's Index table. Never start a new swipe file in a skill folder, effort folder, Drive or Doc.

**Vault files**: [[Example Author Voice Guide]], [[YourCompany]], [[Fictional Moonbeam Museum Marketing Plan]], [[Fictional Moonbeam Museum Social Ideas]], [[Fictional Moonbeam Museum Advertising Guide]], [[Example Knowledge Management Guide]], [[Example Personal Knowledge Guide]].

## Safety Rules

### Tier 1 - No confirmation needed
- Read any vault or Drive files
- Generate drafts (saved to vault, not published)
- Run audits and reports
- Generate image prompts
- Create content pipeline entries
- For `two-pager` and `pitch-deck`, automatically render and upload final PDFs, then return Drive links

### Tier 2 - Soft confirmation
- Update existing collateral files
- Modify pipeline status
- Batch operations on content

### Tier 3 - Hard confirmation
- Publish anything externally (social media, email sends)
- Delete or retire content
- Send outreach emails
- Post on behalf of the owner anywhere

## State

State file: `x_System/Assistant/marketing/_state.json`

```json
{
  "last_audit": null,
  "last_pipeline_update": null,
  "content_created_count": 0,
  "audits_run": 0
}
```

## Websites

For any website work, load `web-design/SKILL.md` first. It is the orchestrator that routes to the right sub-skill and carries universal rules (images, quality, safety).

| Skill | Path | When to Use |
|-------|------|-------------|
| Web Design (orchestrator) | `marketing/web-design/SKILL.md` | **Start here for all web work** |
| Product Website | `marketing/websites/{slug}/SKILL.md` | Adding pages or content to a specific product website |
| Astro Websites | `marketing/web-design/astro-websites/SKILL.md` | Any Astro framework configuration |
| Web Quality Audit | `marketing/web-design/web-quality-audit/SKILL.md` | Post-build audits, Lighthouse, accessibility |
| Frontend Design | `marketing/web-design/frontend-design/SKILL.md` | New website from scratch, design system, visual aesthetics |

When the `website` action is invoked, read `web-design/SKILL.md` first, then the site-specific sub-skill.

## Retired Products

Check the approved product registry before creating content. Exclude retired products. Never present a discontinued feature or service as a current offering in generated content. See `reference/registry.md` for current product scope.

## Related

- `x_System/Skills/thinking/right-problem-first/SKILL.md`
- [[Example Author Voice Guide]]
- [[YourCompany]]
- [[Fictional Moonbeam Museum Marketing Plan]]
- [[Fictional Moonbeam Museum Social Ideas]]

[[Work]]
