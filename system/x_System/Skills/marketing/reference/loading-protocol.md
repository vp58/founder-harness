# Loading Protocol (marketing skill reference)
# Extracted from SKILL.md. Canonical detail for how to load product reference files.

## Step 0: Right problem first

Before creating or polishing any marketing, campaign, ad, script, email, positioning, or strategy work, run the check in `x_System/Skills/thinking/right-problem-first/SKILL.md`: is this the prospect's most painful problem / most valuable outcome? If the answer is no, or you cannot answer from buyer evidence, change the focus before loading files to polish language around the wrong problem.

## Step 1: Always load universal files
- `reference/copilot.md`
- `reference/outreach-framework.md` (for any email, outreach, or messaging work)
- `reference/registry.md` (product registry)

## Step 2: Identify the product
Resolve the product slug from user input or context. Match against the `aliases` field in `registry.md`. If ambiguous, ask.

## Step 3: Load product reference files
For the resolved product slug, look up its `reference_path` from `registry.md`, then load all files that exist at these paths:

| Type | Path |
|------|------|
| Facts | `{reference_path}/{slug}-facts.md` |
| Voice | `{reference_path}/{slug}-voice.md` |
| Brand system | `{reference_path}/{slug}-brand.md` (if product has a visual identity) |
| Positioning | `{reference_path}/{slug}-positioning.md` |
| Sales docs | `{reference_path}/{slug}-*.md` (all matching files) |
| Website pages | `{reference_path}/{slug}-website-pages.md` |

For the owner personal brand, also load `Atlas/Reference/Writing as Owner.md`.

## Step 4: Task-specific additions (load on top of the product set above)

| Task | Additional files |
|------|-----------------|
| Deep customer proof or case studies | `{reference_path}/{slug}-customer-stories.md`. For live subscription data (ARR, tenure, plan history, payment cadence) to substantiate claims, also pull from `chartmogul-api` skill or `customer-research` skill. |
| Competitive analysis or battle cards | `reference/competitive.md` |
| Channel strategy | `reference/channels.md` |
| SEO content | `{reference_path}/{slug}-seo-keywords.md` |
| Content themes | `{reference_path}/{slug}-content-themes.md` |
| Product feature detail | `{reference_path}/{slug}-products.md` (if exists) |
| Collateral audit | `{reference_path}/{slug}-collateral-inventory.md` |
| Purpose-specific content (deck, one-pager, flyer, email for a specific purpose) | `{reference_path}/{slug}-{purpose}.md` (replaces loading raw positioning + facts for that purpose) |
| Copywriting, persuasive rewrites, messaging strategy | `create/copy/SKILL.md` + `{reference_path}/{slug}-voice.md` + `{reference_path}/{slug}-positioning.md` + `{reference_path}/{slug}-{purpose}.md` (if purpose known) |
| Image generation | `{reference_path}/{slug}-voice.md` + `{reference_path}/{slug}-brand.md` (if exists) |
| Decks, presentations, visual design | `{reference_path}/{slug}-brand.md` (if exists) + `{reference_path}/{slug}-{purpose}.md` (if purpose known) |

Use YourCompany's designated product marketing source folder, if configured.
