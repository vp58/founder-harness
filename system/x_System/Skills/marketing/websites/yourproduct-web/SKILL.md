---
name: marketing/websites/yourproduct-web
description: Build and ship pages on the YourProduct marketing site product.example (repo yourcompany/product-website, working copy __HOME__/Websites/yourproduct-web). Covers the use case page contract, the mandatory three-demo strip, structural integrity for new sections, the audit structural pass, localization, and deploy verification. Use when building or editing any product.example page, especially a new use case page.
user-invocable: true
allowed-tools: Read, Edit, Write, Bash, Glob, Grep
deps: [marketing/websites/product-demos]
version: 1.2
last_updated: 2026-12-22
---

# product.example (product-website)

> **Copy default:** every headline, subhead, body line and button on this site is written with `marketing/create/copy/value-equation/SKILL.md`. This site's voice, claims and length rules still win the wording.

> **P0, enforced: never take a live page offline.** No unpublish, draft, private, trash, delete, future date, noindex, slug, category or URL change, redirect away, or deploy that drops a live page on this property without the owner approving it through `x_System/Scripts/live_page_gate.py`: one approval per enumerated manifest (every page listed, one change, one two-digit code), never a series of per-page codes; pages beyond the listed manifest need a new approval. A hook, a runtime guard in every python3 process and the deploy checks block everything else. Restoring a page with its original date is always allowed. Detail: AGENTS.md "Never Take a Live Page Offline".


## Tracker routing (P0)

Work on this site is **YourProduct / yourproduct** work, so tickets go to **Linear**, workspace `yourcompany`, YourProduct teams (for example `EPD` for engineering and `GTM` for go-to-market), via `x_System/Skills/utilities/api/linear-api/SKILL.md`.

YourCompany website work goes to the same workspace's **Websites (WEB)** team, never a YourProduct team. The deciding factor is which company's website the change lands on, not who asked.


The YourProduct marketing site. Not the demos site (`product.example`, see
`marketing/websites/product-demos`) and not the product app (`product.example`).

## Site

- **Repo:** `yourcompany/product-website`, working copy `__HOME__/Websites/yourproduct-web/`
- **Production:** `https://product.example/`
- **Deploy:** CI on push to `main` (`.github/workflows/deploy.yml`, Cloudflare Pages project `yourproduct`)
- **Repo rules:** `main` is PR only, CI green, 500 LOC limit, `gh` shim picks the work account
- **Repo-level guidance:** `__HOME__/Websites/yourproduct-web/AGENTS.md` (copy, portraits, widget parity)

## Channel framing (P0)

Slack and Microsoft Teams are **peers** in the product. Neither is the default
in copy. Never write a product.example page that presents Slack as the primary or
only way to use YourProduct.

This holds on every page, including vertical and use-case pages: no vertical
(property management included) leads with Teams or with Slack. Treat the two
identically everywhere.

Verify what YourProduct actually supports against your current product documentation or backend source before writing channel copy (update this table for your product):

| Channel | Status |
|---|---|
| Slack | Shipped workspace surface |
| Microsoft Teams | Shipped, peer of Slack, machine-checked parity table in `src/domain/surface-parity.ts` |
| SMS / Text | Document whether SMS/text is live, who it is scoped to, and link to your live SMS legal pages (if supported) |
| Email | Document current status from your product source; never leave stale "coming soon" copy on live pages once a channel has launched |

Known Slack-first defaults still in the repo, so do not compensate by making
prose Slack-first too: `src/scripts/platformPreference.ts` defaults to `slack`,
`/install` 302s to `/install/slack`, both toggle components ship the Slack tab
`is-active`, `media-and-conferences.astro` has no toggle at all, and the
`UseCaseDemos` default eyebrow reads "Real workflows, rendered in Slack".

Repo-level mirror: `__HOME__/Websites/yourproduct-web/AGENTS.md`,
section "Channel Framing".

## Concurrency

When multiple agents work on a repository, protect against overlapping
in-flight edits. **Always use a separate git
worktree off current `origin/main`, and fetch first.** Several PRs can land in
the time it takes to do one task; rebase before opening yours.

```
cd __HOME__/Websites/yourproduct-web && git fetch origin
git worktree add /tmp/<name> origin/main -b <branch>
```

`npm ci` in a worktree is slow. `cp -Rc <main checkout>/node_modules ./node_modules`
clones instantly on APFS. Do NOT symlink node_modules; Astro's Vite plugin
resolves the real path and the build fails with a cached-compile-metadata error.

## Use case pages: the contract

Use case pages live at `src/pages/use-cases/<industry>.astro` and render through
`src/components/UseCaseDetailPage.astro`. The index at
`src/pages/use-cases/index.astro` carries the tiles and the catch-all.

### Every use case surface carries exactly three demos above the final CTA

This is enforced in code, in three layers, because a convention gets forgotten
and a template does not:

1. `demos` is a **required** prop on `UseCaseDetailPage` and is rendered
   unconditionally, so omitting it cannot silently render short.
2. `src/components/UseCaseDemos.astro` **throws at build time** on: not exactly
   three, a remote `imageSrc`, a card image that disagrees with the demo it
   links to, a missing title or body, or duplicate demos.
3. `scripts/validate-use-cases.mjs` catches what the component cannot see: a
   page that never renders the strip at all, and a card image referenced but
   never committed. It runs in `npm run build` and as a pull request check.


If you are adding a page, you do not need to remember this rule; you need to
know that the build will stop you.

### Pick three different shapes of work

Not three variations of one. The set that reads well is:

1. **Answer a question** across systems.
2. **Draft and hold for approval**, nothing sent.
3. **Run a multi-step process** end to end.

Three lookups in a row make the product look narrow. This is the single
judgement call in the whole task, and it is worth spending time on.

### Verify every demo URL by content, never by status code

**`product.example` returns HTTP 200 and serves its homepage for any missing
route.** A 200 is not proof the demo exists. This trap has already produced one
false verification.

Read the page back and confirm its own `<h1>` or `<title>`:

```
curl -s "https://product.example/<slug>/" > /tmp/p.html
grep -o '<h1[^>]*>[^<]*</h1>' /tmp/p.html | head -1
# the fallback looks like: <title>YourProduct Demos: AI Teammate Workflows in Slack</title>
```

### Serve the card images locally

Copy each demo's social card into the repo. Never hotlink `product.example`.

```
curl -o public/demos/<slug>.jpg https://product.example/demos/<slug>/og.jpg
```

The file must be exactly 1200x630 (the card CSS sets that `aspect-ratio`) and
non-zero. The validator checks it exists and is not a stub; the asset-dimensions
P0 rule still applies.

### If an industry has no native demos, build them

Do not borrow demos that nearly fit from another vertical. Build real ones in
`product-demos` first (see `marketing/websites/product-demos`), ship and deploy them,
verify each renders, and only then wire them into the page. Demos were
built this way for several industries.

## Localization

Every new user-facing string needs `pt`, `es` and `fr` or the localized build
**hard-fails**. Add them to a file under `src/i18n/manual-translations/`; every
file in that directory is loaded automatically, so a new one needs no
registration. Format is a `{"entries": [[en, pt, es, fr], ...]}` list.

Production builds the translated pages from the finished English HTML (`scripts/localize-built-site.mjs`), so an `if locale is English` branch in a page never reaches them; it only works in the dev server. To give a translated page a different link, add it to `TRANSLATED_ALTERNATIVE` in that script. A preview's `preview-NNN` address can serve an older cached copy: check the per-build address from the bot comment.

Use case detail pages are slug-translated (see `useCase(...)` rows in
`src/i18n/config.ts`), so one English page produces four URLs. Verify all four.

## Never hardcode a demo count

The catch-all tile shipped with a hardcoded conversation count in four
locales while the library had grown past it. If a count must be hardcoded, the
line needs a comment saying where the real number comes from and that it needs
updating; better, derive it.

The live number is the demo JSON count in `product-demos`:

```
ls __HOME__/Websites/product-demos/src/data/demos/*.json | wc -l
# cross-check against the live sitemap:
# curl -s https://product.example/sitemap.xml | grep -c "<loc>"
# (that total also includes the homepage, /browse/, and the indexed category
#  and industry pages, so it is larger than the demo count)
```

## Case study and customer story heroes

A case study is a blog post. Its hero uses the SAME hero template and pipeline as
every other blog post on the property, never a separate case-study-only template
with a client logo slot. The image subject must be relevant to the CUSTOMER: their
building, their product, their equipment, or their industry, taken from the case
study body itself, not a generic B2B office scene and not the YourProduct product UI.

Same ruling as the YourCompany side, which carries the reference implementation
(`x_System/Skills/marketing/websites/yourcompany/blog/case-study/SKILL.md`, and the
standard hero pipeline in `yourcompany/blog/SKILL.md`: `generate_hero_b1.py` for
the subject, then `render_blog_header.py` for the branded composite). If YourProduct ships
its own hero renderer later, it inherits this rule unchanged.

## Structural integrity: a new section must adopt the page pattern (P0)

A page is a system, not a stack of strings. Copy that was approved as a *line*
is not approved as a *section*. The moment approved copy becomes a new block on
the page, it inherits a second obligation: it must look like it belongs.

**Never ship a section whose entire body is an `h2` plus a `p`.** That is the
signature of the defect. On product.example every real band carries four things, and
a new one carries all four or it reads as orphaned:

1. **Container.** The same wrapper as its neighbours (`agency-wrap` on use-case
   pages, `home-wrap` on the homepage). Never a bare div, never a different
   max width.
2. **Heading treatment.** An eyebrow plus `h2` in the page's heading font and
   clamp, matching the sections above and below, not a default `h2`.
3. **Background.** Participate in the page's light/tint/dark alternation. A
   white band wedged between a white band and a dark band has no edges and
   reads as a stray paragraph.
4. **Visual furniture.** Imagery, icons, compliance badges, cards, a logo wall
   or a link. Text-only is reserved for the hero lead and the closing CTA,
   both of which earn it with scale and background.

**Reuse a band, do not invent one.** The catalogue, with a working
implementation to copy:

| Need | Pattern | Reference implementation |
|---|---|---|
| Trust, control, approval, security | Two-column band: eyebrow, h2, lead, security link, SOC 2 and ISO badges, three fact cards | `home-security-band` in `src/pages/index.astro`; use-case adaptation is `property-approval` in `use-cases/property-management.astro` |
| Tool or vendor breadth | Heading grid plus scrolling logo marquees | `property-software` |
| Watch or demo | Eyebrow, centered h2, `ContentCard` with a 16:9 poster | `#property-demos` |
| Per-workflow proof | `UseCaseWorkflows` rows | shared component |
| Closing ask | Dark full-bleed, eyebrow, split h2, body, button | `agency-close` |

**Compliance badges live in a band, not in the hero.** The hero micro line is
`$100 in free credits · No credit card` and nothing else, matching the homepage
hero. (Verify payment requirements before making signup claims. Obtain owner approval before changing live pages.) SOC 2 and ISO/IEC 27001 belong in the trust band with their logos. A
hero that lists all three as bare text wraps badly at desktop and orphans the
third item.

**Strings you reuse verbatim from another page are already translated.** All of
`src/i18n/manual-translations/*.json` merges into one global lookup, so copying
the homepage trust cards into a use-case band needs no new pt/es/fr work. Only
genuinely new strings need entries. This makes reusing a band cheaper than
inventing one, which is the point.

## The audit must include a structural pass, not just a copy pass (P0)

A page audit that reads every section's words and reports "clean" has audited
half the page. A copy-only audit checked copy, claims,
links, locale parity, console errors, and style across every section, and
reported clean while an orphaned text-only band sat above the closing CTA. It
never asked whether a section *looked* like the page.

Every audit runs this first, before reading a single line of copy. It prints
the anatomy of every top-level section, which makes an orphan obvious as a row
with no eyebrow, no images and no background:

```
python3 - <<'PY'
import asyncio
from playwright.async_api import async_playwright
URL = "https://product.example/use-cases/<slug>/"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width":1440,"height":1000})
        await pg.goto(URL, wait_until="networkidle", timeout=90000); await pg.wait_for_timeout(2000)
        for r in await pg.evaluate("""() => [...document.querySelectorAll('main > section')].map(s => {
            const cs = getComputedStyle(s), i = s.firstElementChild, ir = i && i.getBoundingClientRect();
            return {cls: s.className.toString().slice(0,40), bg: cs.backgroundColor, grad: cs.backgroundImage !== 'none',
                    innerW: ir && Math.round(ir.width), innerLeft: ir && Math.round(ir.left),
                    eyebrow: !!s.querySelector('.agency-eyebrow,.text-eyebrow'),
                    imgs: s.querySelectorAll('img').length,
                    h2: (s.querySelector('h2')||{}).textContent?.trim().slice(0,40)};
        })"""): print(r)
        await b.close()
asyncio.run(main())
PY
```

Read the output as a table and fail the audit on any of these:

- `innerW` or `innerLeft` that disagrees with the other sections (container drift).
- `eyebrow: False` **and** `imgs: 0` in the same row (no heading treatment, no furniture).
- Three consecutive rows with the same background and no gradient (no rhythm).
- Any section whose only children are a heading and a paragraph.

Then look at the rendered page, not only the numbers: screenshot the section
with roughly 600px of the neighbour above and below it in frame, and ask
whether a stranger could tell where one section ends and the next begins. Ship
that same screenshot to the owner. A section is only "clean" once it has been seen
next to its neighbours.

## Compare and alternatives pages: Search Console first

Before adding a new entry to the compare or alternatives data files (which
creates `/compare/product-vs-<slug>/` or `/alternatives/<slug>/`), run:

```
python3 __HARNESS_HOME__/x_System/Scripts/seo_gsc_cannibalization.py --site yourproduct --keyword "<target keyword, e.g. almanac alternatives>"
```

`refresh <url>` (exit 1) means an existing product.example page already earns
impressions or clicks for that query or a close variant: extend that page
instead of shipping a second one that splits the ranking. `new page OK` (exit 0)
proceeds. `unavailable` (exit 3) is reported as UNVERIFIED in the PR body, never
as checked.

### One page per query across product.example and company.example

The Search Console check above covers one property. Check related
pages across all managed properties for overlapping search intent.
Disclose commercial relationships in comparison articles and use documented ranking criteria.
Before any new YourProduct page or brief on either site:

1. Read `x_System/Assistant/seo/product_query_owner_map.json` (rebuilt every Monday by
   `aio-outreach/scripts/product_cross_site_overlap.py`). If the query has an owner page,
   extend that page instead of adding another.
2. Run `seo_gsc_cannibalization.py` on BOTH `--site yourproduct` and `--site yourco` for the query.
3. Read the latest `x_System/Assistant/seo/product_citation_targets/` report for the matching
   buyer question and build the format AI answers actually cite (video, listicle, guide).
4. Give every new page links from at least two related live pages, and link the non-owner
   page to the owner page.

Never redirect, canonicalise, noindex or merge a live page for this without the owner's
enumerated list through `live_page_gate.py`.

## Content diff gate in CI

The Validate workflow runs `scripts/content-diff-gate.py dist` after the live
page gate. It compares every live sitemap page with the PR build and fails when
a page loses a table, an FAQ item, a JSON-LD schema type, an H2 section, or
more than 15% of its words. Restore the material; a deliberate loss needs a
per-page reason line in `content-diff-approvals.txt` (`/path reason`).
`scripts/seo_content_diff_gate.py` is vendored from the vault copy at
`x_System/Scripts/seo_content_diff_gate.py`: change both together.

## Verify at the live page, not at CI

A green deploy is not proof. After the deploy run completes, load the real URLs
and confirm the section renders, in every locale:

```
python3 - <<'PY'
import urllib.request, re
for u in ["https://product.example/use-cases/<slug>/", "https://product.example/fr/cas-d-utilisation/<slug-fr>/"]:
    h = urllib.request.urlopen(u, timeout=45).read().decode()
    print(u, h.count('class="use-case-demo-card'), 'aboveCTA', 0 < h.find('class="use-case-demos') < h.rfind('cta-band'))
PY
```

Check desktop and mobile widths with Playwright, and send the owner a screenshot.

## Checklist for a new use case page

1. Worktree off current `origin/main`.
2. Does this industry have three native demos in `product-demos`? If not, build
   them there first and deploy them.
3. Choose three that are three different shapes of work.
4. Verify each URL by reading back its own H1.
5. `curl` each card image into `public/demos/<slug>.jpg`, confirm 1200x630.
6. Write the page, pass `demos={demos}` and a `demosHeading`.
7. Add every new string to `src/i18n/manual-translations/` in pt, es and fr.
8. `npm run build` locally. The gate runs first and will tell you what is wrong.
9. PR, CI green, merge, wait for the deploy run.
10. Verify the live URLs in all four locales, desktop and mobile. Screenshot.
10b. Structural pass: run the section anatomy dump above on the live page and
    confirm every new band carries a container, an eyebrow, a background and
    visual furniture. Screenshot each new section with its neighbours in frame.
11. Easter egg check: the page carries at least one Easter egg, and you name it when you report the page. Canonical rule: `x_System/Skills/marketing/create/reference/product-easter-eggs.md`. Transparent-background images placed on the page (cutouts, mascot assets) carry no Easter egg stamps: run `x_System/Skills/marketing/create/image/scripts/check_transparent_stamps.py` on every PNG and WebP with alpha before shipping, and put the page egg in the page itself.

## Blog hero variety

Several consecutive blog heroes shipped as the same composition: the mascot on the left, a chart or data card on the right. On the index they read as one image repeated. Rule, mirrored in the repo's AGENTS.md:

1. Before generating a hero, list the last six heroes on `https://product.example/blog/`. The new one must differ from every one of them on at least three of: setting, YourProduct's role or outfit, action or pose, dominant palette, framing.
2. No charts, tables, numbers, UI cards or text in a hero. Data belongs in the article body.
3. Generate with `marketing/create/image/character/scripts/generate_character.py --body-plan biped --size 2048x1152` (image-to-image on your canonical brand character reference, if your brand uses one, following your brand's visual rules).
4. Ship `hero.webp` for the index card and `hero.png` for OG. Add the batch to your team's image gallery (if you keep one).

Example scenes: newspaper courier at dawn, orchestra conductor, flower-shop counter, hotel bellhop knocking with a sealed envelope, building super on a brick stoop at dusk.

## Page redesigns stay in the site's own design system

Feedback on one redesign round: the variations drifted from the homepage's look, with big dark bars and scenery images. The ask was to keep the homepage style and improve only spacing and hierarchy.

What is at stake: one page that looks like a different website breaks trust in the whole site, and every later round built on it inherits the drift. A redesign or "improve the design" ask on any product.example page means better spacing, rhythm and hierarchy inside the existing system, never a new look.

1. **Start from the live site, not the last design.** Capture the homepage and two other live pages (desktop 1440 and phone 390) before designing. If the page itself was recently restyled away from the system, start from its last on-system version in git history.
2. **Build only from parts the homepage or other live pages already ship:** the shared use case hero, the "Your tools. Working together." strip, the homepage quote (photo, quote, name line), workflow rows with tinted chat panels, white bordered homepage cards, the light tint and lavender security bands, the "Give YourProduct your next task" card, and the one dark close above the footer. Copy their tokens; do not invent new ones.
3. **Never add:** a full-width dark band anywhere except the shared close, scenery or illustrations (houses, streets, trees) that no other page uses, a new illustration style, or a component that exists on this page only.
4. **Design models get the constraint in the prompt.** When Astra, Fable or any design model is asked to restyle, its prompt names this rule, lists the allowed parts above and attaches the homepage captures. "From first principles" applies to hierarchy and spacing, never to style.
5. **Variations differ in order, density, where the tools sit and spacing, and the section the owner is asking about gets a genuinely different treatment in each one.** Staying on-system limits the parts, not the number of looks. When they name a section (logos, quote, cards), no two variations may share its framing device (no frame, moving row, soft tile, one panel, hairline grid, and so on), at most one may use a border and its label says so, and every variation is checked against the others before they see them. A border, grouping or label that they did not ask for never appears in all five by default.
7. **Logo walls are one set.** Keep the visual treatment consistent while clearly identifying direct integrations, indirect workflows and connections requiring custom development. Verify the heading accurately describes every logo.
6. **The outside judge answers one question first:** shown each variation beside the homepage in one image, "do these look like the same website?", with every mismatch listed. A variation that fails is fixed or dropped before the owner sees it. A before and after quality score never replaces this question.

Example: a design-model redesign of one use case page shipped an illustrated hero, a dark video band and a cream story band, and variations were then built on top of it. The redo started from the pre-Astra page and the homepage's components.

## Icon sections follow their own pattern

Rule from review feedback: in sections that use icons, follow the pattern. Do not add a logo with a name when the pattern is bare icons.

What is at stake: one odd item in a row of icons reads as a mistake and makes the whole section look unfinished, on every page and locale that uses the component.

1. **Every item in a section takes the treatment of its neighbours.** A row of bare icons holds only bare icons, the same size. A wall of wordmark tiles holds only wordmark tiles. Never mix a logo-plus-name pill, a different tile, a different size or a stray text label into it, not even to promote a property app.
2. **The name goes in `alt` and `title`, never as visible text** in an icon-only row.
3. **No wordmark on file means source one, not label one.** Use the logo sourcing waterfall (official site header or press kit first). Check it on the tile colour it sits on: a white wordmark from a dark site header vanishes on a pale tile, so ship a dark variant.
4. **Enforced in code:** `scripts/validate-icon-rows.mjs` runs inside `npm run build` on every built page and locale. It fails when a row of bare icons holds an item with a visible label, or a bare icon more than 25% off its same-class neighbours. Example it caught: a workflows section showed several vendor names as name pills beside bare Gmail and Teams icons, and some logo-wall tiles were an icon plus a name instead of a wordmark.
5. **Trim every logo file before it goes in.** A logo file with blank space baked in draws at the right size but its mark looks tiny, because favicons often sit in the middle of an empty canvas. The visible mark must fill at least 80% of the frame on its longer side. The same script measures every logo shown in an icon row on every built page and fails the build below that. Example: several logos on one page had the same fault, and many files across the site did too. Trim the file, never scale one icon in CSS. A wide wordmark in a square slot is the same fault (HOA software logos drew 2 to 8 pixels tall): fetch the company's square icon from its site. The check fails any mark under 35% on its shorter side.

## Component variations: restyle inside the same shape

Feedback on button variations: after options that changed the button's form and position, the ask was to keep the same button shape and vary only fonts, colors, and icon.

When the owner asks for variations of an existing component (a button, a card, a badge), vary its styling only: typeface and type treatment from your brand's font set, colour (fill, text, border, hover and pressed) from your design tokens, and icon (glyph, side, size, colour). Keep the shape, corner radius, size, padding, position, wording and tap target identical, and measure the footprint against today's version to the pixel. New layouts, positions or forms only when the owner asks for them. Every option gets a measured contrast check (text and icon against the fill, edge against the page).

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.


## Use-Case Page Copy, Line-Wrap, and Stack Picker Standards

Every `/use-cases/<slug>/` page must obey these hard editorial, SEO, typography, and tool-depth rules:

1. **Direct, plain voice (adapt to your brand voice in USER.md):**
   - Write short, plain, concrete sentences. Never stack three clauses into one headline or lead.
   - Include the exact use-case SEO keyword cleanly inside the **H1 headline** itself (for example: `"Your AI agent for Capital Markets."`, `"Your AI agent for Insurance Brokers."`, `"Your AI agent for Financial Planners."`).
   - **Distinguish search terminology from brand positioning.** What is at stake is whether anyone finds the page: compare search demand for alternative descriptions of the product. Use the strongest relevant search phrase in the search title, eyebrow and H1. Include the approved brand positioning elsewhere on the page.
   - **X is the phrase buyers search, not the team name.** Check it in Ahrefs before naming a page. Check volumes for each candidate: for example, "customer support" may out-search "support teams", and "IT support" "IT teams". Exception: when a different phrase wins clearly, use it (for example, a topic may keep "AI property management software" when it clearly out-searches the alternative).
   - **Pick the phrase from data, and let the page address follow it.** For each topic, sum the US searches across every agent wording ("AI agent for X", "AI agents for X", "X AI agent", "AI X agent", "best AI agents for X", "agentic AI for X") for each candidate X, check difficulty, read what Google already ranks, and check Search Console so two of our pages do not chase the same phrase. Highest honest fit wins. The winner goes in the slug, search title, H1, eyebrow, first words of the description (158 characters max) and share card. Runner-up phrases go in the search title or description. Example: "insurance" may beat "insurance brokers", and "HR" and "recruiting" can each earn their own page. Record keyword choices and search volumes in a research sheet. A live page keeps its address whatever the data says; only unpublished slugs are renamed freely.
   - **A kind of company and a job inside a company are separate pages.** Money pages and who each is for: Accounting Firms (`accounting`, firms serving many clients), Bookkeeping (one company's own books), Accounts Payable (bills coming in, including invoice processing), Accounts Receivable (collecting on invoices already sent), Invoicing (creating and checking invoices before they go out). Keep copy and keywords on the right side of those lines so the pages do not compete.
   - **Never fold a live page into a new one with a redirect inside a build PR.** `/use-cases/media-and-conferences/` and `/use-cases/insurance-and-capital-markets/` stay up in four languages. Require explicit owner approval through `live_page_gate.py` before redirecting any live page. Check redirects separately during review.
   - **Every use case page carries its own FAQ, related links and a sitemap entry.** A page nobody can find or quote brings no signups. Answers live in `src/data/use-case-faqs.json`: five written for that page (what it is, how to use it, which AI is best, one searched question about the trade, which tools), plus the price answer, which is written once for all pages. Choose questions from Ahrefs matching terms and Google's People also ask. Each answer names its topic in the first sentence so it makes sense when quoted alone, says honestly when a specialist tool fits better, and lists channels as text, email, Slack, Microsoft Teams. Each page lists five related pages. Pages that exist in pt, es and fr need the new strings in `src/i18n/manual-translations/use-case-faqs.json`. `scripts/validate-use-case-seo.mjs` runs in the build and fails on a page missing from the sitemap, FAQ data that differs from the visible text, too few inbound links, a related link to the same page, or a price that no longer matches the pricing page. After go-live, resubmit the sitemap in Search Console.
   - **QA every page, not a sample:** `scripts/qa_use_case_pages.mjs` in this skill folder checks all of them on a preview or production address and clicks every tool in the picker. Then have a reviewer who did not write the copy check sample numbers (they must agree across the chat scenes on one page) and tool names (products get renamed, so confirm current names).
2. **Strict desktop line-wrap ceilings (1440px):**
   - **H1 headline:** **3 lines max** (target 2 to 3 lines).
   - **Hero subheadline (`.agency-lead`):** **2 lines max** (target 65 to 95 characters, 1 crisp sentence).
   - **Section subheadings and closing CTA copy (`.uc-close-copy`, `.uc-firm-lead`, `.pm-lead`):** **2 lines max**, enforced both by concise copy (<= 16 words or two tight short sentences split with `<br />`) and CSS measure (`max-width: 52ch; margin-inline: auto;` on centered closing copy so lines never run edge to edge across wide viewports).
   - **Workflow row H2s:** **2 to 3 lines max**.
   - **Every subheading on every landing page is 2 lines max at BOTH 1440px desktop and 390px phone.** A subheading is any paragraph directly under an H1 or H2 (hero lead, workflow row body `.workflow-body`, security lead `.pm-lead`, whole-firm lead `.uc-firm-lead`, closing copy) plus any `p` whose class contains `lead`, `subhead` or `close-copy`. Fix by cutting copy, never by shrinking type or widening the column. Measured limit: 85 characters fits two lines in the narrowest column, so write 55 to 82. Two gates, both required before any landing page ships or is shown to the owner:
     1. `npm run validate:use-cases` (runs in CI) fails any use-case data field (`lead`, `closeCopy`, `securityLead`, `wholeFirmMap.lead`, `useCases[].body`) over 85 characters.
     2. `npm run qa:subheading-lines -- <preview-or-prod-base-url> [paths]` renders every page at 1440px and 390px and fails any H1 over 3 lines, any subheading over 2 lines, or less than 24px between the hero `$100 in free credits` line and the top of YourProduct's speech text. With no paths it checks every page linked from `/use-cases/`; pass other landing page paths to check them too. Put its OK line in the delivery message.
   - **Hero breathing room above YourProduct:** `.lh7-belt` carries `margin-top:40px` on desktop and `44px` at 1000px and below in both `UseCaseHeroBelt.astro` and `PropertyHeroBelt.astro`. Any new hero that puts YourProduct under the credit line keeps at least 24px measured clearance (gate 2 above).
3. **Deep industry-specific Stack Picker (`UseCaseStackExplorer`):**
   - **Left searchable column:** Focus on **real industry-specific / vertical platforms** (15 to 25+ authentic vertical tools per industry or function). Do NOT pad a vertical industry page's left list with generic email/chat apps (`Gmail`, `Outlook`, `Slack`, `Teams`) when dedicated vertical tools exist.
   - **Right workflow cards (`inputs -> output`) MUST be researched per tool:** NEVER stamp a swap-the-noun copy-paste template across different platforms in the left column. Every platform in the left column must show workflows, tags, and companion tool chains genuinely researched and designed around what THAT specific platform actually does (for example, on Capital Markets: Dealpath = deal pipeline & IC memos; Juniper Square = LP portal, capital calls & K-1s; PitchBook = private comps & target screening; Intralinks/Datasite = VDR diligence & Q&A; Carta = cap tables & waterfalls; Argus = DCF cash-flow models). Clicking through platforms in the left column must visibly change the workflow titles, descriptions, tags, and companion tools.
   - **Zero duplicates & zero same-category clashes per card:** Every icon chain `[A, B] -> C` must contain distinct tools with zero same-category repetition. Never show `Gmail + Gmail -> Gmail`, `Outlook + Gmail`, `Slack + Microsoft Teams`, or `Google Docs + Microsoft 365` in the same workflow card.
   - **Match each industry's real productivity suite (Microsoft shop vs Google shop):**
     - **Microsoft shops** (`Microsoft Teams`, `Outlook`, `Microsoft Excel`, `Microsoft Word`, `SharePoint`, `PowerPoint`): Capital Markets, Insurance Brokers, Financial Planners, Law Firms, Accounting Firms, Real Estate, HOA Management, Healthcare Clinics, Manufacturing, Construction, Facilities Management, Logistics, Schools, Accounts Payable, Compliance Audits.
     - **Google / Slack shops** (`Slack`, `Gmail`, `Google Sheets`, `Google Docs`, `Google Drive`, `Google Calendar`): Founders and Executives, Marketing Agencies, Ecommerce, Consulting Firms, Franchise Operations, Event Management, Media and Publishing, Sales Teams, Customer Success, Customer Support, HR and Recruiting, IT Teams, Engineering Teams, Executive Assistants, Operations Teams, Client Onboarding, Employee Onboarding, Employee Training, Project Management.
   - **Crisp square brand icons only:** Commit local square brand icons under `public/icons/integrations/` (never hotlink, never squish wide wordmarks into 24x24 icon slots).
4. **Centered 6-App Hero Belt:**
   - Every `/use-cases/<slug>/` page uses the centered lavender-to-white hero with eyebrow, SEO H1 (`<= 3` lines), concise lead (`<= 2` lines), paired YourProduct Blue `Get started for free` + Typing Dots `Text YourProduct` CTA, `$100 in free credits · See pricing`, the **6-app horizontal belt** (`Email`, `Text / SMS iPhone`, `Slack`, `Microsoft Teams`, `YourProduct Web`, `Video Call`, opening on SMS iPhone with swipe dots on mobile), and SOC 2 Type II + ISO/IEC 27001 badges below the belt.
   - Populate all 6 windows and speech bubbles with authentic vertical-specific scenarios and real industry tool chips (never a Slack-only hero and never leftover Property Management copy on non-PM pages).
5. **Whole-Firm Map:**
   - **Left panel:** Always shows a balanced **3x3 grid of 9 industry-specific vertical tools** pulled from that page's core vertical platforms (`leftKicker` names the vertical software category, e.g. `"Capital markets software"`, `"Insurance brokerage software"`, followed by `"+ N more <vertical> tools"`). NEVER put generic chat/email apps (`Slack`, `Teams`, `Gmail`, `Outlook`) on the left panel.
   - **Middle hub:** Always shows YourProduct bridging the two panels.
   - **Right panel:** Always shows **5 cross-company workflow rows** (`4` crisp bare icons per row) combining those left-side industry-specific tools with general business tools across communication & collaboration, finance & accounting, documents & legal, sales/CRM/marketing, and HR & operations. Each row's short 1-line subtitle names the concrete cross-tool workflow (matching `PropertyWholeFirmMap.astro` 1-for-1).
   - **Share card, one per page, in template 18 "Three Exposures".** What is at stake is whether someone scrolling a chat sees their own job in the link. Each page's image is `public/use-cases/share/<slug>.jpg`: YourProduct logo, "AI agent for <searched name>", one photoreal scene of that persona at work seen through three panels, then two rows of five icons in one identical tile. Top row: five apps from that page's own tool list, most recognised first. Bottom row, always in this order: text, email, Slack, Microsoft Teams, Google Meet. Never a full-bleed photo with text on it, never a white bar behind icons, never one image shared across pages.
     - **One type size and one baseline on every card.** The name is set at one standard size (81px) with its last line on one fixed baseline (368px), so the gap to the icons never changes. Never let a name grow to fill its box, which makes short titles scale inconsistently against longer ones. A long name goes on two lines in `cards.json`; only a single word too wide for the column shrinks (Manufacturing, 74px). The generator opens a fresh page per card, because reusing a page can leave ghost pixels from the previous card.
     - To add a page: (1) shoot the scene with `scripts/share_card_scene.py` in this skill folder; (2) add the slug to `scripts/share-cards/cards.json` in the site repo: `name` lines, `focus` (where the person stands, 0 left to 1 right) and five `tools`; (3) `npm run share-cards <slug>`; (4) look at the card full size and at 300 px wide. Renaming a page only needs steps 2 and 3. `validate:use-cases` fails a page without a card, and the generator refuses fewer than five different apps or a name that does not fit.
     - Check the top row icon by icon. Skip a logo that is a tiny mark in white space, a wordmark, or blurry, and use another app from the page's list.
     - Keep the designs that were not chosen in an archive folder for reference.
   - **FAQ on every use case page.** What is at stake is whether a buyer or an AI assistant can lift one answer and find it true and useful alone. Questions come from data, never from guesses: Ahrefs matching terms with `terms=questions` on "ai <topic>" and "ai agent <topic>", plus the People Also Ask rows in the Ahrefs SERP overview. The two biggest groups are "how is AI used in X" and "will AI replace X" (each is a large share of question searches). "What is an AI agent for X" is usually small but stays as the definition answer. Skip salary, stock pick, student cheating and vendor-name questions.
     - Answers: the first sentence answers and names the topic (never opens "It depends" or "They can"), 40 to 75 words, real tasks and tools from that page, one plain-language description of YourProduct matching your positioning, and your supported channels in a consistent order (if applicable). "Best AI for X" gives buyer tests and says when a specialist tool fits better, never that YourProduct is ranked best. Regulated trades say the licensed person decides. Never make unverified billing or compliance claims (such as "no credit card" or HIPAA) unless confirmed for your product.
     - No written answer repeats across pages. The price answer is shared and must match the pricing page. FAQPage data must match the visible text. Google retired FAQ rich results in May 2026, so never promise one.
6. **Automated Playwright verification gate before pushing:**
   - Measure rendered line counts across ALL `/use-cases/` pages at `1440px` desktop (`h1_lines <= 3`, `lead_lines <= 2`, `close_copy_lines <= 2`), confirm SEO keyword in H1, confirm the 6-app hero belt renders cleanly on desktop and mobile, click through multiple platforms in the Stack Picker to confirm workflow titles, summaries, and companion icons meaningfully change per tool (`>= 15` vertical tools, zero duplicates, zero suite clashes), confirm the Whole-Firm Map puts 9 vertical tools on the left and 5 cross-functional workflow rows on the right, and confirm 0 broken images, 0 overflow, and 0 em dashes.
