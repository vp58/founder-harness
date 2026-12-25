---
products:
  yourcompany:
    name: YourCompany
    slug: yourcompany
    aliases: [yourcompany, yourcompany]
    company: yourcompany-inc
    type: saas-platform
    website: https://company.example
    website_repo: null
    website_skill: marketing/websites/yourcompany
    reference_path: Efforts/YourCompany/Marketing
    active: true
  # Example retired product entry: set active: false when a product is removed from
  # the active lineup so skills know never to include a retired product in
  # any generated content. Entry preserved for historical reference only.
  # Optional: link to a sunset decision doc in Efforts/YourCompany/Strategy/
  oldproduct:
    name: OldProduct
    slug: oldproduct
    aliases: [old-product]
    company: yourcompany-inc
    type: managed-service
    website: https://oldproduct.example
    website_repo: yourcompany/oldproduct-web
    reference_path: Efforts/OldProduct/Marketing
    active: false
    sunset: YYYY-MM-DD
  owner:
    name: the owner
    slug: owner
    aliases: [personal, personal-brand]
    company: null
    type: personal-brand
    website: null
    website_repo: null
    reference_path: Efforts/Personal/Brand
    active: true

companies:
  yourcompany-inc:
    name: "YourCompany, Inc."
    products: [yourcompany]  # active product slugs only (exclude sunset products)
    shared_teams: [engineering, sales, marketing, support, customer-success]
    crm: attio
    slack_workspace: yourcompany
    google_workspace: company.example
---

# Product & Company Registry

Single source of truth for all products and companies. Every product-aware skill reads this file to discover products dynamically instead of hardcoding product lists.

## Reference File Convention

Each active product has a `reference_path` field in its registry entry. Entity-specific reference files live flat in that folder (no topic subfolders). Cross-entity/shared files remain in `reference/`.

| Type | Path pattern | Required |
|------|-------------|----------|
| Facts | `{reference_path}/{slug}-facts.md` | Yes |
| Voice | `{reference_path}/{slug}-voice.md` | Yes |
| Brand system | `{reference_path}/{slug}-brand.md` | If product has a visual identity |
| Positioning | `{reference_path}/{slug}-positioning.md` | As needed |
| Content briefs | `{reference_path}/{slug}-{purpose}.md` | As needed (one per purpose) |
| Sales docs | `{reference_path}/{slug}-*.md` | As needed |
| Website pages | `{reference_path}/{slug}-website-pages.md` | If product has a website |
| Customer stories | `{reference_path}/{slug}-customer-stories.md` | As needed |
| SEO keywords | `{reference_path}/{slug}-seo-keywords.md` | As needed |
| SEO competitors | `{reference_path}/{slug}-seo-competitors.md` | As needed |
| Content themes | `{reference_path}/{slug}-content-themes.md` | As needed |
| Collateral inventory | `{reference_path}/{slug}-collateral-inventory.md` | As needed |

Other discoverable locations:

| Type | Path pattern |
|------|-------------|
| Deck theme | `marketing/create/pitch-deck/themes/{slug}/SKILL.md` |
| Content briefs | `{reference_path}/{slug}-{purpose}.md` |
| Website skill | `marketing/websites/{slug}/SKILL.md` (only if `website_repo` is set) |

## Adding a New Product

1. Add an entry to the `products` YAML above (include `reference_path` pointing to the entity's marketing folder)
2. Create the `reference_path` folder if it doesn't exist
3. Create the two required reference files in that folder: `{slug}-facts.md`, `{slug}-voice.md`. A `{slug}-positioning.md` is optional, add one only if the product needs a dedicated positioning doc.
4. If the product has a full visual identity, create `{slug}-brand.md` in the same folder (include deck section with slide templates)
5. If the product needs a deck theme, create `marketing/create/pitch-deck/themes/{slug}/SKILL.md` referencing the brand file
6. If the product has a website repo, set `website_repo` and create `marketing/websites/{slug}/SKILL.md`
7. If the product needs purpose-specific content guidelines (e.g., a sales brief, fundraising brief), create files at `{reference_path}/{slug}-{purpose}.md`
8. No changes needed to `marketing/SKILL.md`, `marketing/create/pitch-deck/SKILL.md`, `copilot.md`, or any content-type sub-skill

## Adding a New Company

1. Add an entry to the `companies` YAML above
2. List which products it owns in the `products` array
3. List shared teams, CRM, Slack workspace, and Google Workspace

Products inherit teams from their parent company. If a product needs to override (different support team, etc.), add a `team_overrides` field to the product entry.

## Shared vs Product-Specific Resources

| Resource | Scope | Location |
|----------|-------|----------|
| Content type templates (blog, linkedin, etc.) | Shared | `create/{type}/SKILL.md` |
| Copilot directives | Shared | `reference/copilot.md` |
| Outreach framework | Shared | `reference/outreach-framework.md` |
| Channel playbooks | Shared | `reference/channels.md` |
| Image generation core | Shared | `marketing/create/image/SKILL.md` |
| Deck rendering engine | Shared | `marketing/create/pitch-deck/SKILL.md` |
| Customer stories | Per-product | `{reference_path}/{slug}-customer-stories.md` |
| SEO keywords | Per-product | `{reference_path}/{slug}-seo-keywords.md` |
| Brand voice | Per-product | `{reference_path}/{slug}-voice.md` |
| Visual identity | Per-product | `{reference_path}/{slug}-brand.md` |
| Deck theme | Per-product | `marketing/create/pitch-deck/themes/{slug}/SKILL.md` |
| Facts and metrics | Per-product | `{reference_path}/{slug}-facts.md` |
| Sales docs | Per-product | `{reference_path}/{slug}-*.md` |
| Competitive landscape | Shared | `reference/competitive.md` |
