---
name: marketing/websites/owner-pages
description: Build and deploy pages and private notes on pages.example using the shared Paper design system (off-white paper, near-black ink, one orange accent, Inter type, one 720px reading column with a small label above each heading, TL;DR cards, card grids, pull quotes, callouts, tables, timelines, HTML/CSS/SVG diagrams built with the diagram-design plugin). Older pages keep their dark look. Use this whenever creating, editing, or deploying anything on pages.example. Every long-form thesis must include at least one diagram.
user-invocable: true
allowed-tools: Read, Edit, Write, Bash, Glob, Grep
version: 2.3
last_updated: 2026-12-22
---

# pages.example

> **P0, enforced: never take a live page offline.** No unpublish, draft, private, trash, delete, future date, noindex, slug, category or URL change, redirect away, or deploy that drops a live page on this property without the owner approving the exact listed pages through `x_System/Scripts/live_page_gate.py` (one code per list; finding more pages than they approved means stop and ask again). A hook, a runtime guard in every python3 process and the deploy checks block everything else. Restoring a page with its original date is always allowed. Detail: AGENTS.md "Never Take a Live Page Offline".


Personal-brand publishing site for the owner. Astro static site, hosted on Cloudflare Pages.

## Company work goes here only when the owner asks for it here, P0

pages.example is the owner's personal site. What is at stake: the company cannot own, edit or keep anything published there, teammates cannot find it in the company workspace, and it leaves with the owner's account. So by default company work (YourCompany, YourProduct, and every company property) gets its home where the company owns it: a shared company document or workspace (for example, a Google Doc, Sheet, or Slides in a Shared Drive for company.example, if you use Google Workspace). That includes playbooks, launch and project files, trackers, team kits and anything meant for teammates. owner-pages is for the owner's personal writing and standalone artifacts. Before creating a page, ask: will a teammate need this, or does it describe company work? If yes, it does not go here unless the owner named owner-pages for this piece. Taking an existing work page down still runs `live_page_gate.py` with an enumerated manifest. Pages the owner asked for here by name stay.

## Retiring pages nobody uses

The weekly review lists pages with no recorded view, no edit and no link from active work in 90 days, using `scripts/page_retirement.py ask`. Nothing goes offline until the owner approves the exact list through `live_page_gate.py`. `page_retirement.py finish` then moves the approved sources to `retired/` in the site repo, so they stay in GitHub, and deploys. A deploy alone does not take a page down: Cloudflare Pages keeps its stored copy for up to a week in data centers that served it, and a zone purge does not clear that. So `finish` also adds a small function per retired address that answers from the current deploy only. A page put back works again without removing it. Cloudflare samples older traffic 1 in 10, so "no recorded views" is strong evidence, not proof. Full steps: `vault-ace/weekly-review/reference/unattended-mode.md` section 12.

## Standing publication authorization, P0

Publishing or updating an owner-pages page requires the owner's approval (standing auto-publish is off until the owner turns it on). Once approved, run the
complete normal publication workflow: commit the intended source changes, push them
to `origin/main`, run `./deploy.sh`, and verify the live custom-domain URL. Show the owner the page and get a yes before publishing or updating a page, unless the owner has turned on standing publish approval.

That permission, once given, is limited to ordinary requested owner-pages content. It
does not authorize publishing secrets, credentials, unrelated private work, spending,
permission changes, or an independently gated action involving a third party.

Two kinds of content:

- **Top-level pages** at `pages.example/<slug>/` (public, indexed only if `noindex` is removed). Used for the long-form thesis pieces meant to be shared.
- **Unlisted notes** at `pages.example/your-page/<readable-slug>-<hash>/`. `noindex, nofollow, noarchive` by default and omitted from any index page (use access control for sensitive material).

New top-level pages use the **Paper design system**: one stylesheet, `public/styles/paper.css`, switched on with `theme="paper"` on the Layout. Pages do not redeclare its styles. Just use the classes. See "Design system: Paper" below.

## Never link the private vault, P0

**Never link the private vault in shared surfaces:** other people cannot open the owner's private Harness GitHub repo (`github.com/your-github-user/harness`). Never put a Harness GitHub link, raw vault path or Obsidian link in anything another person reads: Google Docs, owner-pages pages, decks, Slack, Teams, email. Use a shareable equivalent instead (inline the content, a Google Doc shared with company.example, or the live public URL), or plain text. Org repos teammates can read (for example `yourcompany/*`) are fine. `deploy.sh` warns when a built page contains a Harness GitHub URL.

## Repo

```
__HOME__/Websites/owner-pages/
├── src/
│   ├── layouts/
│   │   └── Layout.astro           ← page shell; theme="paper" loads public/styles/paper.css
│   ├── pages/
│   │   ├── index.astro            ← root marker only
│   │   ├── 404.astro
│   │   ├── yourcompany-agentic-era.astro
│   │   └── n/[slug].astro         ← renders notes from content/notes/
│   └── content/
│       ├── content.config.ts
│       └── notes/
│           └── <slug>.md          ← private notes (one file per note)
├── astro.config.mjs
├── package.json
└── dist/                          ← build output, deployed to Cloudflare Pages
```

## Design system: Paper

The owner picked the Paper look. Every new page uses it. Paper is off-white paper, near-black ink and one orange accent, set in Inter, in one 720px reading column, centred, never full width. Its dark twin keeps the site's original near-black look.

**The look is the Paper direction, as the owner picked it.** One 720px column on off-white, Inter, a 40px headline, 24px section headings, 16.8px body at 1.7 line height, a plain white summary card with bullets, a small orange label above each heading, an orange outlined type badge under the subtitle, white cards with a 1px border, tables with no box and orange column heads, a pull quote between two thin orange rules. Never add a left label column (it wastes space and is not functional), never number the labels or the summary, and never squeeze it dense: a compact version reads as generic AI output.

- **Turn it on:** `<Layout title="..." description="..." image="/og/<slug>.png" theme="paper">`. Use `theme="paper-dark"` for the dark twin. The Layout then loads Inter, loads `/styles/paper.css`, sets `data-look="paper"` on `<html>` and puts class `vt` on `<body>`.
- **One stylesheet:** `public/styles/paper.css` in the site repo holds the tokens and every component class. Pages do not redeclare these styles. A page-level `<style is:global>` is only for parts unique to that page, and it uses the CSS variables, never raw hex colours.
- **Pages without `theme`** keep whatever styles they carry. Older pages are bespoke and mostly dark. Do not restyle an old page unless the owner asks.
- **Private notes** (`/n/<slug>/`) do not use Paper yet. `src/pages/n/[slug].astro` still renders them in the old look.
- **Reference pages built in Paper:** `/example-page/`, `/example-page/`, `/example-page/`. Copy their markup.
- **Interactive dashboards and tools use Liquid Glass controls.** Reading pages (reports, explainers, teardowns) stay Paper. When an owner-pages page is an interactive dashboard or tool (filters, toggles, trackers, live charts), render its controls with Liquid Glass UI as React islands (`@astrojs/react`, `client:load`) on the Paper page. Install and layout rules: `Atlas/Reference/Liquid Glass Internal Design Language.md`. Rule id: liquid-glass-internal-design-default.
- **Design canvas mirror:** if you mirror these tokens and components in Claude Design (`<your-claude-design-artifact-url>`) or another design tool for mocking pages before building, update that mirror whenever `paper.css` changes.

**Lesson from several rejected design rounds:** when the owner picks a mock, ship that mock as drawn; do not "improve" it. Still run `x_System/Skills/marketing/web-design/anti-slop/llm-ui-smells.md` on page content.

### Rules of the look

- **One column, room to breathe.** Everything sits in the 720px column. Nothing sits in a side column. Spacing and type follow the rule above.
- **One accent.** Orange does structure only: the bar beside a pull quote, status dots, link underlines, the highlighted diagram box. One or two orange focal points per view. Orange text uses `var(--accent-text)`, never `var(--accent)`, which is too light to read on paper.
- **Edges, not shadows.** Cards are white with a 1px border. No drop shadows, no gradients, no side-stripe cards.
- **Status by shape and words.** A filled dot means done or live, a hollow dot means waiting or planned, a grey dot means off or on hold. Never rely on a colour alone, and there is no green or red.
- **Headings state the point.** "From app-first to agent-first.", not "Background".
- **No logo.** The wordmark is the word "owner-pages" in plain type.

### Layout standard: every page, every width

Lesson from a past dashboard that had broken spacing on a phone. What is at stake: a page they open on their phone that scrolls sideways or jams text against the glass reads as broken, whatever the numbers say. Typical cause: the page skipped the Paper frame (`.page`, header, hero, `.sec`, `.table-wrap`), and Paper sets body padding to 0, so it rendered wider than a phone with text flush to both edges.

- **Always start from the frame.** Every Paper page sits inside `.page` with the `.site-header` and `.hero`. Report and dashboard pages use the report components below, never a hand-rolled layout. `paper.css` now pads any Paper page that forgets `.page`, but that is a safety net, not permission.
- **Spacing steps only.** Use `--space-1` to `--space-7`. Section to section 56px on desktop and 40px on a phone, heading to content 12px, block to block 24px. The wordmark sits at least 20px from the top.
- **Phone treatments, never shrinking.** Wide tables become stacked cards under 600px (`DataTable`, cells carry `data-label`). Labelled bars put the label on its own line on a phone (`BarList`). Column charts keep every label at 12px or more (`ColumnChart`). No text under 12px anywhere.
- **Hard bar at 375, 768 and 1440px:** no sideways scroll, no text within 12px of a screen edge, first content at least 16px from the top, nothing clipped or overlapping, nav and buttons at least 32px tall.
- **Never full width.** Body text sits in the 720px column at every desktop width. Paper resets the body to full width, so `paper.css` caps any page that skips `.page` at the 720px column too. A wide image, table or chart may break out with class `bleed` (up to 1200px, centred). Only a true full-width tool (a planner grid, a game) may opt out, with `data-wide` on its outer wrapper. The layout check fails any paragraph, list item or heading wider than 860px at 1200px and up (`measure`). Sweep every built page with `scripts/layout_check.py --dist dist --all --measure-only --widths 1440`.
- **Enforced in code.** `deploy.sh` runs `scripts/layout_check.py --dist dist --changed` and refuses the deploy when any Paper page touched in the last 2 days fails at any of the three widths (a change to shared styles also re-checks the reference pages). Run it yourself before deploying: `~/.local/share/harness/venv/bin/python scripts/layout_check.py --url http://localhost:4321/<slug>/ --shots .scratch/shots`, then open the 375 and 1440 screenshots and look at them. The checker catches overflow and edges; your eyes catch rhythm and hierarchy.

### Report and dashboard pages: use the report components

Any page that is mostly numbers (dashboards, metrics reports, scorecards, audits with tables) is built from `src/components/report/` in the site repo, styled by the "Report components" block in `paper.css`:

- `ReportPage` (Layout, `.page`, header with up to four section links, hero with badge, date, title and subtitle, footer), `Section` (label, heading, content), `StatTiles` (headline numbers), `BarList` (labelled bars, funnels, breakdowns), `ColumnChart` (weekly series), `DataTable` (every table, with the phone card treatment), `Note` (callouts: default, check, gap).
- Reference build: `src/pages/example-page/index.astro`. Copy it for the next report page.
- Design runs for these pages may go to Astra (`python3 __HARNESS_HOME__/x_System/Assistant/router/legacy_worker.py codex <job-name> exec --model gpt-6.3-astra -c model_reasoning_effort=high --sandbox danger-full-access`, prompt on stdin, after `codex_allowance.py check`), with Claude reviewing the diff, running the layout check and deploying.

### Tokens (CSS variables)

Colour: `--bg`, `--surface`, `--surface-2`, `--diagram-bg`, `--grid-dot`, `--border`, `--border-strong`, `--control-border` (anything clickable), `--rule` (hairlines), `--fg`, `--fg-quote`, `--fg-card`, `--fg-subtitle`, `--muted`, `--soft`, `--accent`, `--accent-text`, `--accent-tint`, `--accent-wash`, `--accent-line`, `--on-accent`, `--link-blue` (diagrams only). Size: `--space-1` to `--space-7` (4, 8, 16, 24, 32, 56, 72px), `--content-width` 720px, `--page-width` 784px (the 720px column plus side padding), `--radius-sm` 6, `--radius-md` 10, `--radius-lg` 14, `--radius-pill`. Type: `--font-sans` (Inter), `--font-mono` (JetBrains Mono, code and diagram labels only).

### Page structure

```astro
---
import Layout from "../../layouts/Layout.astro";
---
<Layout title="Title for browser tab" description="One line." image="/og/<slug>.png" theme="paper">
<div class="page">

<header class="site-header">
<a class="wordmark" href="#top">owner-pages</a>
<nav class="site-nav" aria-label="Sections">
<a href="#first">First section</a>
<a href="#second">Second section</a>
</nav>
</header>

<div class="hero" id="top">
<p class="meta"><span class="market-badge">Report</span><span aria-hidden="true">·</span><span>Dec 7, 2026</span></p>
<h1>The claim, in one line.</h1>
<p class="subtitle">One or two sentences under the title.</p>
</div>

<section class="tldr wide" aria-label="TL;DR">
<div class="tldr-head"><h3>TL;DR</h3><span class="tldr-note">20-second read</span></div>
<ol>
<li>Point one.</li>
<li>Point two.</li>
</ol>
</section>

<section class="sec" id="first">
<div><p class="section-label"><span class="sec-num">01</span>Short label</p></div>
<div class="essay">
<h2>Heading that states the point.</h2>
<p>Body text.</p>
</div>
</section>

<footer class="page-footer"><span>owner-pages</span><span>Dec 7, 2026</span></footer>
</div>
</Layout>
```

Each `.sec` is a single full-width block with a hairline above: the small numbered label sits directly on top of the `h2`. The first `<div>` holds the label and the `.essay` div holds the content. Inside `.essay`, plain paragraphs and plain lists are capped at 80 characters wide; tables, grids, cards, quote lists and diagrams take the full page width. The TL;DR numbers itself. Keep the header nav to four short links at most.

### Components

Everything below goes inside a `.sec` row's `<div class="essay">`.

```html
<!-- Lead paragraph -->
<p class="lead">A larger opening paragraph.</p>

<!-- Callout: one emphasised note -->
<div class="callout"><p class="callout-h">Rule of thumb</p><p>The note.</p></div>

<!-- Pull quote: one or two per page -->
<blockquote class="pullquote">Every agent needs a brain. The brain is the moat.<cite>Optional source</cite></blockquote>

<!-- Card grid -->
<div class="brand-grid">
  <div class="brand-card"><span class="brand-tag">Optional tag</span><h4>Card title</h4><p>Description.</p><ul><li>Optional list</li></ul></div>
</div>

<!-- Pills -->
<div class="pill-grid"><span class="pill highlight">Chosen</span><span class="pill">Plain</span><span class="pill negative">Ruled out</span></div>

<!-- Table: always inside .table-wrap, always with thead -->
<div class="table-wrap"><table class="data">
<thead><tr><th>Piece</th><th>Job</th><th>Status</th></tr></thead>
<tbody><tr><td>Name</td><td>What it does</td><td><span class="status">Live</span></td></tr></tbody>
</table></div>

<!-- Status dots: filled, hollow (planned), grey (off). Add "wrap" for long labels. -->
<span class="status">Ready now</span> <span class="status planned">Waiting on a yes</span> <span class="status off">On hold</span>

<!-- Timeline -->
<dl class="timeline"><dt>Step 1</dt><dd><strong>Write the claim</strong>The detail.</dd></dl>

<!-- Steps: a numbered chain of phases -->
<ol class="steps"><li>Frame</li><li>Build</li><li class="current">Enlist</li></ol>

<!-- Card with a header row, and a draft box for proposed wording -->
<div class="card">
  <div class="card-head"><span class="card-label">Slot 1 · where it goes</span><span class="status">Ready now</span></div>
  <p>What to do.</p>
  <div class="draft"><span class="draft-label">Line to add</span>The exact proposed words.</div>
</div>

<!-- Quote list: real quotes with who said them and their status -->
<div class="quote-list">
  <div class="quote-item">
    <div><blockquote>“The quote.”</blockquote><p class="quote-by"><b>Name</b>, role · context</p></div>
    <div class="quote-side"><span class="status wrap">Approved Dec 1</span><a href="...">Source</a></div>
  </div>
</div>

<!-- Figure: the frame for any diagram, with an optional toggle -->
<div class="flowswitch" data-v="new">
  <div class="figure-head"><div class="figure-title"><span>Fig 1</span>Title</div>
    <div class="fs-buttons"><button type="button" class="fs-btn">Before</button><button type="button" class="fs-btn active">After</button></div></div>
  <div class="figure-body"><div class="fs-diagram">
    <div class="fs-col"><div class="fs-h">Source</div><div class="fs-box">Email</div></div>
    <div class="fs-arrow" aria-hidden="true"></div>
    <div class="fs-col"><div class="fs-h">Brain</div><div class="fs-box fs-old" data-only="old">Scattered notes</div><div class="fs-box fs-new" data-only="new">Shared context</div></div>
    <div class="fs-arrow" aria-hidden="true"></div>
    <div class="fs-col"><div class="fs-h">Output</div><div class="fs-box">The work</div></div>
  </div></div>
  <p class="fs-caption">One line of caption.</p>
</div>

<!-- Buttons and the read-next card -->
<a class="btn btn-primary" href="#">Primary</a> <a class="btn btn-secondary btn-sm" href="#">Small secondary</a>
<a class="next" href="/next/"><span><span class="next-label">Read next</span><span class="next-title">Title</span></span><span class="next-arrow" aria-hidden="true">→</span></a>
```

The before and after toggle needs a few lines of plain JavaScript that set `data-v="old"` or `data-v="new"` on the `.flowswitch` and move the `active` class between the two buttons. Links in body text need no class: they get the orange underline. Give a link a class only when it is a button, the wordmark or the read-next card.

### Diagrams on Paper pages

Put every diagram inside a `.figure` (or `.flowswitch`) frame: `.figure-head` for the title, `.figure-body` for the drawing on its dot grid, `.figure-cap` for the caption. Draw with the CSS variables so the diagram follows the theme: boxes are `var(--surface)` with a `var(--border-strong)` edge, the one highlighted box uses `var(--accent)` with `var(--accent-wash)`, lines and arrows use `var(--control-border)`, labels use `var(--muted)`. The `diagram-design` profile named `owner-pages` uses the dark palette, so when you generate a diagram with the plugin for a Paper page, swap its colours to these variables before you embed it. The hand-built V1 and V2 patterns below are dark-only and belong to legacy pages.

## Legacy dark look (older pages only)

Legacy dark-theme pages use a dark look: background `#0a0a0a`, text `#ededed`, accent `#ff6a00`, a single 720px column. Each of those pages carries its own `<style>` block. `Layout.astro` only sets the dark background, the font and the 720px body. Class names such as `.tldr`, `.brand-grid`, `.pullquote`, `.callout`, `.timeline`, `table.data` and `.pill-grid` mean the same thing in both looks, so old markup moves to Paper with little change. Use this look only when editing an old page in place.

## Diagrams (every long-form thesis has at least one)

**Use diagrams.** the owner wants every long-form thesis on pages.example to include at least one HTML/CSS/SVG diagram, not just prose. The reader scans diagrams before reading; a good diagram does half the persuasion work.

#### Research and profile pages carry verified media

Any research or profile page that covers people or works includes, for every person and every work it names:

- **A headshot of each person** where a verified public one exists, such as a TMDB profile that carries their credits or a firm or studio bio page. Never guess a face. If none can be verified, show a neutral placeholder card that says so.
- **A poster or key art for each work.** Prefer TMDB (IDs via Wikidata) or Wikimedia. Serve the files locally from `public/media/<page-slug>/`, and check that each one is non-empty and has the right dimensions.
- **YouTube embeds** (`youtube-nocookie.com/embed`, lazy iframes) for trailers, episodes, interviews, talks and reels. Prefer official channels. Before embedding, confirm each video is public and embeddable with oEmbed (HTTP 200) or yt-dlp `playable_in_embed`. Confirm interview identity from the description or captions.
- **Gaps stated on the page.** If no verified image or video exists, the page says so.

#### Visuals and interaction are first-class citizens

Nobody reads a wall of text. Before you ship a page, assume the model's default instinct (a landing page made of stacked paragraphs) is wrong, and spend the effort on visuals and in-browser behaviour instead. Source: a public post on X.

- **Every idea that has a shape gets drawn.** Architecture, flowcharts, sequence diagrams, comparison matrices, before/after splits, timelines. If a paragraph is explaining how parts relate, that paragraph is a diagram wearing prose. Build it with `diagram-design` per the section below.
- **If the page describes a flow, make the flow playable.** A static arrow chain is the floor, not the ceiling. Use plain inline JavaScript and CSS transitions in the Astro page to step through the flow: a Play button that advances stages, a stepper with prev/next, hover-to-highlight a path, a toggle that swaps an old state for a new one. No framework and no external library; a few dozen lines of vanilla JS in a `<script>` tag at the bottom of the page is the whole job.
- **Use SVG properly.** Real `<text>` elements, `stroke-dasharray` plus `stroke-dashoffset` for drawing lines in, `<animate>` or CSS keyframes for motion along a path. Never a screenshot of a diagram, never a raster export.
- **Motion serves comprehension, not decoration.** Each animation should make one relationship easier to see. Respect `prefers-reduced-motion` and make the page fully readable with JavaScript disabled: the animated view is an enhancement over a correct static one.
- **Screenshot the live page and LOOK at it before you hand over the link (hard rule).** Load the deployed URL headlessly, capture desktop and mobile, and actually inspect the image. The recurring faults are overflowing labels, text spilling outside its node, crossed or overlapping connector lines, and diagrams that break below 420px. Fix them before posting the link, not after the owner finds them.

This raises the existing bar; it does not replace it. Diagrams still go through `diagram-design`, still embed inline in the `.diagram` wrapper, and still follow the marker-id and palette rules below.

#### Build diagrams with the diagram-design plugin (P0)

Any diagram, flow, timeline, comparison, architecture, sequence, or explanatory visual on a owner-pages page is generated with the **`diagram-design` plugin** (installed at user scope, `diagram-design@diagram-design`). It produces self-contained HTML with inline SVG across forty diagram types, so the text is real text, the visual stays editable, and the skin is applied once rather than re-prompted.

- The repo root carries a `.diagram-design` marker pinning `profile: owner-pages`, so the plugin resolves the site palette automatically: near-black paper `#0a0a0a`, off-white ink `#ededed`, signal-orange accent `#ff6a00`, with `muted` lifted to `#9a9a9a` for contrast. The profile lives at `~/.diagram-design/profiles/owner-pages.md`.
- Embed the generated SVG inline in the Astro page inside the existing `.diagram` wrapper. Do not link out to a standalone file, and do not paste a screenshot of a diagram.
- The marker-id uniqueness gotcha below still applies: every `<marker id="...">` must be unique per page.
- NEVER use the raster path (`marketing/create/diagram` and the image skill) for a diagram. That path is for illustrative art only.

The two hand-built patterns below stay in the design system and remain correct for the specific shapes they cover. Use them when one of them is exactly the shape you need; reach for diagram-design for everything else.

Two canonical diagram patterns are baked into the global design system in `Layout.astro`. They share a `.diagram` wrapper (dark card, orange-accented borders, hand-crafted geometry) and use SVG arrows for connectors. Both are responsive and degrade cleanly on mobile.

**When to pick which:**
- **V1 (triangle plus catchment).** Use when explaining "N products feed one backend" or "three sources flow into one catchment." Best for showing structural relationships at a glance.
- **V2 (linear pipeline).** Use when explaining "A becomes B becomes C, and demand from any step flows down to D." Best for showing sequential data flow and a catchment funnel.

Both patterns are baked into the design system. Use them as the canonical reference.

#### V1, Triangle plus catchment

Three product nodes at the corners of a triangle, a fourth "catchment" node below in an orange-accented card. Dashed orange SVG arrows connect the top node to the two base nodes and across the base.

```html
<div class="diagram d1">
  <div class="d1-tri">
    <!-- Top node (the foundation or root) -->
    <div class="d1-node d1-root">
      <div class="d1-tag">YourCompany</div>
      <div class="d1-sub">The Core Platform</div>
    </div>

    <!-- SVG connectors -->
    <svg class="d1-edges" viewBox="0 0 800 360" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <marker id="d1-arrow-unique" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto">
          <path d="M0,0 L0,6 L8,3 z" fill="#ff6a00"/>
        </marker>
      </defs>
      <path d="M 400 60 L 180 290" stroke="#ff6a00" stroke-width="1.5" stroke-dasharray="4 4" fill="none" marker-end="url(#d1-arrow-unique)"/>
      <path d="M 400 60 L 620 290" stroke="#ff6a00" stroke-width="1.5" stroke-dasharray="4 4" fill="none" marker-end="url(#d1-arrow-unique)"/>
      <path d="M 180 300 L 620 300" stroke="#ff6a00" stroke-width="1.5" stroke-dasharray="4 4" fill="none" marker-end="url(#d1-arrow-unique)"/>
    </svg>

    <!-- Base row -->
    <div class="d1-row">
      <div class="d1-node d1-left">
        <div class="d1-tag">Example Product</div>
        <div class="d1-sub">Shared Knowledge</div>
      </div>
      <div class="d1-node d1-right">
        <div class="d1-tag">YourProduct</div>
        <div class="d1-sub">Automation Layer</div>
      </div>
    </div>
  </div>

  <!-- Funnel down to catchment -->
  <div class="d1-flow-down">
    <div class="d1-arrow-down"></div>
    <div class="d1-flow-label">leads</div>
    <div class="d1-arrow-down"></div>
  </div>

  <!-- Catchment node -->
  <div class="d1-context">
    <div class="d1-context-tag">Services</div>
    <div class="d1-context-sub">Captures downstream demand surfaced by the products.</div>
  </div>
</div>
```

**Important.** The `<marker id="...">` inside the SVG `<defs>` block must be **unique per page**. If you put two V1 diagrams on the same page, give each marker a different id (e.g. `d1-arrow-a`, `d1-arrow-b`) and reference the matching id in `marker-end`. Otherwise the second diagram's arrows will silently break.

#### V2, Linear pipeline with catchment

Horizontal cards numbered 01, 02, 03 with labeled SVG arrows between them, then dashed arrows funneling all three down into a fourth card.

```html
<div class="diagram d2">
  <div class="d2-row">
    <div class="d2-card">
      <div class="d2-num">01</div>
      <div class="d2-name">YourCompany</div>
      <div class="d2-sub">Core rules and repeatable workflows</div>
    </div>
    <div class="d2-arrow">
      <svg viewBox="0 0 80 24" aria-hidden="true">
        <path d="M2 12 L70 12" stroke="#ff6a00" stroke-width="2" fill="none"/>
        <path d="M70 6 L78 12 L70 18 Z" fill="#ff6a00"/>
      </svg>
      <span class="d2-arrow-label">workflows</span>
    </div>
    <div class="d2-card">
      <div class="d2-num">02</div>
      <div class="d2-name">Example Product</div>
      <div class="d2-sub">Shared knowledge base and structured context</div>
    </div>
    <div class="d2-arrow">
      <svg viewBox="0 0 80 24" aria-hidden="true">
        <path d="M2 12 L70 12" stroke="#ff6a00" stroke-width="2" fill="none"/>
        <path d="M70 6 L78 12 L70 18 Z" fill="#ff6a00"/>
      </svg>
      <span class="d2-arrow-label">context</span>
    </div>
    <div class="d2-card">
      <div class="d2-num">03</div>
      <div class="d2-name">YourProduct</div>
      <div class="d2-sub">Automation tool that runs the work</div>
    </div>
  </div>

  <!-- Funnel + catchment -->
  <div class="d2-funnel">
    <div class="d2-funnel-arrows">
      <svg viewBox="0 0 600 60" aria-hidden="true">
        <path d="M100 4 L300 56" stroke="#ff6a00" stroke-width="1.5" stroke-dasharray="4 4" fill="none"/>
        <path d="M300 4 L300 56" stroke="#ff6a00" stroke-width="1.5" stroke-dasharray="4 4" fill="none"/>
        <path d="M500 4 L300 56" stroke="#ff6a00" stroke-width="1.5" stroke-dasharray="4 4" fill="none"/>
        <path d="M294 50 L300 58 L306 50 Z" fill="#ff6a00"/>
      </svg>
    </div>
    <div class="d2-context">
      <div class="d2-context-tag">04 · Services</div>
      <div class="d2-sub">Captures downstream implementation demand.</div>
    </div>
  </div>
</div>
```

V2 collapses to a vertical stack on mobile (single-column grid, arrows rotate 90 degrees).

#### Three more patterns to draw from

Live at the test URL `/diagram-test-<hash>/`, with their CSS still scoped to that page (not yet promoted to `Layout.astro`). Promote them to global only when an essay actually needs one of them:

- **V3, Layered stack.** Vertical architecture-diagram with four stacked layers (Foundation, Brain, Agent, Monetization) connected by upward arrows. Use when telling an "infrastructure stack" story.
- **V4, Bento grid.** Two-column bento where one card spans both rows (the moat) and three smaller cards take the remaining cells. Use when weighting brands by relative role.
- **V5, Flywheel.** Four nodes arranged on an SVG ring with quarter-arc connectors showing the loop. Use when telling a "compounding cycle" story.

When you want to ship one of these, copy the CSS block from `src/pages/diagram-test-<hash>.astro` into the `Layout.astro` global style block (matching the pattern used for V1 and V2), then use the classes (`.d3-*`, `.d4-*`, `.d5-*`) freely in any page or note.

#### How to add a new diagram pattern

1. Sketch the layout on paper or in a tool first. Decide what is in the boxes, what connects to what, and where the funnel or catchment lives.
2. Add the CSS to `src/layouts/Layout.astro` inside the existing `<style is:global>` block, using a unique class prefix (`.d6-*`, `.d7-*`, etc.) so it does not collide with the existing patterns.
3. Add the HTML to a test page first (e.g. `src/pages/diagram-test-<hash>.astro`) and verify it renders. Iterate there.
4. Once it works, copy the HTML into the canonical essay markdown and document the new pattern in this skill.
5. Always use SVG with `aria-hidden="true"` for purely decorative connectors. Keep alt text descriptive where the diagram is the primary information carrier.

#### Diagram authoring conventions

- **Dark cards with orange accents.** Stick to the design system colors. Boxes are `#161616` with a `#2a2a2a` border. The "important" or "destination" node gets an orange border and a subtle orange gradient background.
- **Dashed connectors for indirect relationships, solid arrows for direct.** Both styles already in the V1 and V2 SVGs.
- **Monospace small-caps for labels on arrows.** Use `font-family: ui-monospace, Menlo, monospace` and `letter-spacing: 0.15em` or higher. Already baked into `.d2-arrow-label`.
- **Numbers ahead of names** (01, 02, 03 ...) when the diagram is a sequence. Skip them when the diagram is structural.
- **One diagram per "act" of the essay.** Avoid stacking two diagrams in the same section. If two visual treatments of the same content are useful, put the structural diagram (V1) where the products are introduced, and the flow diagram (V2) in a separate "How they connect" section.

## Authoring workflows

### Adding a private note (most common)

1. Generate a hash:

   ```bash
   python3 -c "import secrets; print(secrets.token_hex(6))"
   ```

2. Choose a readable slug derived from the title. Append the hash.

   Example: `example-note-a1b2c3d4e5f6`

3. Create the markdown file:

   ```
   __HOME__/Websites/owner-pages/src/content/notes/<slug>.md
   ```

   Frontmatter:

   ```yaml
   ---
   title: Your Title
   date: 2026-05-18
   ---
   ```

   Then markdown body. **Inline HTML works**, so you can use `<aside class="tldr">`, `<div class="brand-grid">`, `<blockquote class="pullquote">`, etc., directly inside the markdown. Astro renders inline HTML through to the page.

4. Build and deploy (see Deployment below).

5. Resulting URL: `https://pages.example/your-page/<slug>/`

### Adding a top-level page

Use this when the piece is meant to be shared publicly with a clean URL (no random hash) and indexed (after explicitly removing the `noindex` meta from Layout for that page).

1. Create an Astro file at `src/pages/<slug>.astro`.

2. Use the Paper page structure from "Design system: Paper" above: `theme="paper"` on the Layout, then `.page`, `.site-header`, `.hero`, a `.tldr.wide` card, one `.sec` row per section and `.page-footer`. Copy `src/pages/example-page/index.astro` as a starting point.

3. Build and deploy.

4. Resulting URL: `https://pages.example/<slug>/`

### Editing an existing note or page

Just edit the relevant file in `src/content/notes/` or `src/pages/`, then build and deploy. The URL stays the same as long as the filename (note) or path (page) is unchanged.

## Deployment

### Source push and explicit deployment path

Routine page work must not build the entire site after every Git push. The
Cloudflare Pages project has no Git provider, and the repository has no
push-triggered GitHub Actions build. A source push does not build or deploy.

The normal path is:

1. Use `npm run dev` while editing. Open and visually inspect only the changed
   route on desktop and mobile. Do not create `dist/` merely to preview a page.
2. Commit only the intended page and asset files. Never sweep unrelated
   working-tree changes into the commit.
3. Push the exact source commit to `origin/main` in
   `git@github.com:your-github-user/owner-pages.git`.
4. Once the owner approves publication, run `./deploy.sh`. This is the one supported
   production path. It syncs `origin/main`, tests private asset restoration,
   performs one complete build, regenerates standalone pages, checks protected
   output, deploys to Cloudflare, and verifies the live site.
   Never hold, skip or delay a deploy because other sessions' uncommitted edits
   are in the tree (owner rule: do not hold deploys). Commit and push your own
   changes, run `./deploy.sh` anyway, and note the other edits in your report.
5. Verify the changed custom-domain URL and every new asset at the live URLs.
   Return only after the requested change is visibly live end to end. A source
   push, local preview, or successful build alone is not completion.

The complete production build remains mandatory immediately before deployment
because shared layouts and assets can affect multiple pages. It is not a
per-push check.

Standing auto-publish for routine source pushes and deployments is off until the owner turns it on;
until then, require the owner's approval before
either step. Independent gates still apply to secrets, spending, permission changes,
unrelated private material, and third-party actions.

### Build

The site builds with Astro. Cloudflare Pages is on the **personal** Cloudflare account.

```bash
cd __HOME__/Websites/owner-pages
npm run build
```

### Canonical deployment implementation

`deploys with the API token from the secret store. Account
Resources scope must include your account ID
`<your-account-id>` or the deploy will fail with
an authentication error. Keep the credential in memory through
command substitution. Never write it to `/tmp` or any other file. The expanded
command below documents the implementation, but operators should run
`./deploy.sh` rather than bypassing its safety checks.

```bash
cd __HOME__/Websites/owner-pages
CLOUDFLARE_API_TOKEN="$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh cloudflare-api-token)" \
CLOUDFLARE_ACCOUNT_ID="<your-account-id>" \
npx wrangler pages deploy dist \
  --project-name=owner-pages \
  --branch=main \
  --commit-dirty=true
```

Verify the deploy:

```bash
sleep 6
curl -sL -o /dev/null -w "%{http_code}\n" -A "Mozilla/5.0" "https://pages.example/<url>/"
```

CDN cache rolls over within a few minutes. If a path returns the old version, wait or query a deployment preview URL directly (e.g. `https://<deploy-hash>.owner-pages.pages.dev/<url>/`).

## Tick-off items: use the shared TickOff component

Any page where the owner ticks items off (checklists, trackers, reply queues) uses `public/tickoff-v1.js`, never a hand-rolled checkbox. Owners want visible feedback and an undo option when they complete something.

- **What it gives:** the box pops, the card flashes, a paw jumps (a paw burst every 10th item and on the last), then the card folds into a "Done" group under its list in under half a second. The next tap is never blocked. Reduced-motion is respected.
- **Undo:** a toast with an Undo button sits at the bottom for 6 seconds and puts the item back in its exact place and state. Done items stay reachable in the Done group; tapping their box un-ticks them.
- **How:** load `<script is:inline src="/tickoff-v1.js"></script>`, keep the page's own localStorage key, then call `TickOff({items, box, isDone, setDone, label, counter, counterEl})`. The page reads its saved ticks before calling it, so existing ticks survive. Reference pages: an engagement dashboard page and a product launch checklist page.
- **Changing the component:** ship a new file (`tickoff-v2.js`) instead of editing behaviour other pages rely on, and test complete, undo, un-tick from Done and reload at phone size on the live page.

## Privacy

All notes default to `noindex, nofollow, noarchive, nosnippet, noimageindex, notranslate, nocache` via Layout.astro's `<meta name="robots">`. Top-level pages inherit the same. To make a public-indexed page (e.g. a top-level thesis you want to rank), edit the Layout to remove or override the `noindex` for that page.

There is no index page that lists unlisted notes; put access controls in front of anything sensitive.

## Existing pages reference

| Path | Use |
|---|---|
| `/` | Root marker, just shows "owner-pages." |
| `/example-thesis/` | Public thesis page. |
| `/n/example-private-update/` | Example of a private update note. |
| `/n/example-howto/` | Notes-system how-to (canonical reference). |

## OG share image on every page

Every owner-pages page ships with an OG share image so the link unfurls with a picture in Discord, Slack, iMessage and email. A page without one is not finished.

1. **Pick the visual.** Use the page's best existing diagram or image (the money-flow SVG, the hero photo, the key chart). If the page has none, make a branded card anyway: title, subtitle and a simple visual.
2. **Render 1200x630.** `python3 scripts/make_og_card.py --out public/og/<slug>.png --label "<topic>" --title "<title>" --subtitle "<one line>" [--visual <diagram or photo>]`. For a diagram on a live page, screenshot the element first with Playwright (dark scheme, device scale 2), then pass it as `--visual`. `--screenshot-url URL --selector CSS` letterboxes a single element instead.
3. **Wire the meta tags.** Layout pages: `<Layout title="..." description="..." image="/og/<slug>.png">`. Layout.astro emits og:title, og:url, og:description, og:image (+ width/height), twitter:card summary_large_image and twitter:image. Standalone pages with their own `<head>` copy the pattern used by an existing standalone page.
4. **Look at it.** Open the image and check the text fits and the visual reads at thumbnail size.
5. **Verify live after deploy.** `curl` the page and confirm the og:image and twitter:image tags; `curl` the image URL and confirm HTTP 200 image at 1200x630.

`deploy.sh` runs `scripts/og_audit.sh` before upload and prints `WARN no og:image` for every page touched in the last two days that lacks one. Treat a warning on your page as a failed QA step. `OG_AUDIT_STRICT=1` turns the warnings into a hard failure.

## Quick reference card for new content

New page, top to bottom: `<Layout ... theme="paper">`, `.page`, `.site-header` (wordmark and up to four section links), `.hero` (`.meta` with a `.market-badge`, `h1`, `.subtitle`), `.tldr.wide`, then one `.sec` row per section (small numbered `.section-label` directly above the `h2`, content inside `.essay`, everything full width), then `.page-footer`. Inside sections use `.lead`, `.callout`, `.pullquote`, `.brand-grid`, `.pill-grid`, `.table-wrap` with `table.data`, `.status`, `.timeline`, `.steps`, `.card` with `.draft`, `.quote-list`, `.figure` or `.flowswitch`, `.btn` and `.next`. Full markup is in "Design system: Paper".

Every long-form thesis should include at least one diagram, and any page that describes a flow should let the reader play that flow rather than just read it. Screenshot the live page on desktop and mobile and inspect it before you share the link.

QA checklist before sharing any link: live HTTP 200 and real render; `scripts/layout_check.py` passes at 375, 768 and 1440px (deploy.sh enforces it); desktop and mobile screenshots inspected; og:image and twitter:image present on the live page; OG image URL returns 200 at 1200x630; no `WARN no og:image` for this page in the deploy output.

[[Work]]

## Taste checkpoint

At this skill's taste step, after the build and this skill's own checks and before its final QA and shipping, call `marketing/taste/SKILL.md` as a checkpoint. Pass it the rendered asset or captures, the property, the medium and any QA receipts this skill already has. Taste returns PASS or FAIL with exact fixes, then hands control back. Taste never ships, publishes, deploys or delivers. This skill applies the fixes it accepts (max 3 taste rounds), re-runs its own final QA on the final asset, and ships under its own rules. This skill's rules win any conflict with taste. Put the taste verdict line in the delivery message. The skip rule lives in the taste skill only.

## Audit and recommendation reports: default structure

Feedback on a past playbook audit: shipped items must move out of Recommendations into Done, and the recommendation list must be clear. Every audit, review or recommendation page (playbook audits, teardowns against an expert, system reviews) uses this order:

1. **Recommendations, ranked.** The first section after the TL;DR. Numbered, most valuable first. Each item: the change, the evidence with numbers and sources, the trade-off, and who acts. Only items still to do sit here. When the audit is about how something is run (tests, a process, a pipeline), the list must include changes to the method itself, not only to reporting.
2. **Done.** Items shipped and verified at the end asset, each with the date and the proof. Move an item here the moment it ships, in the same turn.
3. **Declined.** Items the owner rejected, with the reason, the date and a source link. Standing decisions that knowingly differ from the expert go here too, each with the rule it comes from.
4. **Open.** Decisions only the owner can make, and items blocked on someone else (name the person and the ask).
5. **Evidence.** Scorecard, what we do right, what we get wrong, method. Below the four lists, never above them.

Before publishing, run an adversarial review (Fable) of the numbers and the list, and an independent second reviewer (Codex, or a fresh Opus) against the full source the audit compares to. Reconcile both, then publish. The page footer names the reviewers and what they changed.
