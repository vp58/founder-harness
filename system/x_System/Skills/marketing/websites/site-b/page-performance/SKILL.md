---
name: site-b-page-performance
description: Daily sitewide site-b recovery and optimization agent. Works every day through the full website recovery plan (technical and indexation hygiene, the owner-gated index pruning prep, lead-magnet and commercial landing pages, flagship product or store pages and internal linking, blog coordination, comparison pages with experimental controls, conversion attribution, and AI answer visibility). Reads fresh Google numbers, proposes or (once live edits are enabled by the owner) makes at most one careful body-only edit a day, confirms it live, scores it later against controls and learns. Use for "fix the site-b website", "why is site-b traffic down", "optimize site-b pages", "what did the daily site-b agent change", or when changing what the site-b agent works on.
version: 2.0
created: 2026-12-25
last_updated: 2026-12-25
deps: [marketing/websites/site-b, thinking/proactive-skill-design, automations/always-on]
schedule: off until the owner turns it on (optional daily schedule via LaunchAgent com.harness.site-b-page-performance and run-cron.sh; failover only if enabled by the owner)
report_thread: REPORT_THREAD_ID
---

# site-b sitewide recovery and page performance

Run daily optimization experiments and measure whether they improve page performance.
Maintain a sitewide improvement plan and work through it daily.

Canonical recovery plan: your configured site recovery plan (if you maintain one).

## What is at stake

When a website experiences a sustained decline in Google search traffic, establish a baseline using weekly visits, rolling 28-day clicks and Google AI answer clicks. Investigate potential sitewide causes, including index bloat, intermittent `noindex` headers, attribution gaps and commercial page performance. Equally, reckless bulk edits or unapproved page removals could destroy working revenue pages (including pages with verified sales, if present) or wipe out Google AI answer earners. For a sitewide recovery, fix what is safe every day, prove every move with controls, prepare clean gated approval packets for anything that takes a live page offline, and learn from real numbers.

## What to investigate

- **Compare each site section across consecutive 28-day periods:**
  - Dictionary (`/library/*`): measure clicks, impression share, CTR, purchases and the proportion of pages with no visits or impressions over a longer period.
  - Blog posts (`/*.html`): compare organic clicks and Google AI answer clicks.
  - WooCommerce forms: compare organic and AI clicks against other sections.
  - WooCommerce procedures: compare organic and AI clicks.
  - WooCommerce flagship products and categories: evaluate traffic alongside verified orders.
  - Free-sample and commercial landing pages: identify high-impression pages with low CTR or room to improve ranking.
  - Alternatives and comparison pages: measure organic and AI clicks against controls.
  - Legacy pages: audit the sitemap for obsolete homepages, test pages, confirmation pages, download instructions and discontinued products.
- **Hypothesis to test:** Bulk reference content and obsolete pages may affect sitewide performance. Compare section trends and investigate competing explanations before pruning.
- **Technical check:** Look for intermittent `X-Robots-Tag: noindex` headers affecting important blog posts and comparison pages. Clean headers at one point in time do not rule out intermittent problems. Monitor daily and sweep the site via URL Inspection.
- **Hub drift:** Run `site_b_alternatives_hub.py audit` to identify missing comparison links. Keep control pages untouched during the trial.
- **Technical and attribution checks:** Audit unused plugin scripts, footer navigation and whether HubSpot preserves the buyer's original landing page. Verify GA4 event mapping and whether WP REST exposes the required Yoast metadata. Obtain owner approval before any bulk `noindex` change.
- **What would prove the dictionary hypothesis wrong:** non-dictionary sections recover strongly while `/library/` stays unchanged, `/library/` recovers while other sections stay flat, or the full URL Inspection sweep reveals a broader technical block.
- **Search ranking updates:** Expect noise during rollouts and judge changes against untouched controls.

## Protected groups and hard locks

| Group | Pages | Rule |
|---|---|---|
| Comparison control (`LEFT_ALONE`) | Pages assigned to the untouched control cohort | Never edited and never given new inbound links while the configured trial runs. |
| Initial rewrite cohort (`FIVE`) | Pages assigned to the initial rewrite cohort | Left alone until the configured review date, after `site_b_five_fix_check.py` posts its scheduled checkpoint verdicts. |
| Dictionary (`/library/*`) | All children of the configured dictionary parent page | Never edited ad hoc. Handled only through the owner-gated pruning approval. |
| Active winners & AI earners | Any page ranking on Page 1 or Page 2, or earning Google AI answer clicks | Never aggressively rewritten. Only surgical defect fixes (broken link, broken markup, verified factual error) with explicit `--allow-protected-fix`. |
| Blog-refresh active claims | Any post marked `in-progress` in your configured content database or refreshed in the last 28 days | Never edited here; coordinate with `site-b-blog-refresh`. |
| Everything else (commercial, sample, blog link bridges, eligible comparison pages) | Eligible for safe body-only edits | Only when live edits are enabled by the owner: at most **1 live page/post edit a day** across the whole site, **3 comparison-page edits in 7 days**, and **28 days rest per edited page**. |

`site_b_page_perf.py` enforces these locks in code. A refusal is the answer, never something to bypass.

## Coordination with sibling site-b jobs

- **`seo-daily-agent`** (if enabled by the owner): reads portfolio metrics and writes blog-refresh briefs for your configured sites. Read its latest `x_System/Assistant/seo/daily-agent/runs/<date>/bm.json` before duplicating work. It leaves the comparison pages and direct site-b sitewide execution to this job.
- **`site-b-blog-refresh`** (if enabled by the owner): executes full blog refreshes (with image generation and verifier) from your configured content database + `x_System/Attachments/site-b-performance/briefs/`. When a Page 3+ blog post needs a full rewrite, write a validated brief (`opportunity.brief_errors` clean) to `x_System/Attachments/site-b-performance/briefs/` rather than doing a full blog rewrite here. Use direct `--kind posts --scope blog` edits here for surgical internal links, broken-link fixes, and noindex-recovery nudges on unclaimed posts.
- **`site-b-performance`** (if enabled by the owner): writes `x_System/Attachments/site-b-performance/latest.json` (including consolidation candidates).
- **`site-b-five-fix-check`** (on configured checkpoint dates, if enabled by the owner): posts controlled verdicts on the initial rewrite cohort.
- **`site-b-aeo-page`**: Respect the configured disabled state. Do not re-enable without authorization.
- **`primeindexer-owned-sites`** (off until the owner turns it on): submits new/refreshed site-b sitemap URLs to your configured indexing service.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first (`routine_type: goal_driven`).

- **Outcome:** Improve non-brand organic traffic, verified store sales (e.g., WooCommerce, if used) and qualified buyer leads across all sections. Measure whether comparison pages generate visits and leads. **Owner role:** the person who runs SEO for the site (or the company owner). **Primary measure:** Whole-site non-brand Google visits (28d, ghost clicks removed), Google AI answer clicks, verified organic store orders (e.g., WooCommerce, if used) and buyer leads, plus Google visits to the comparison pages. **Review horizon:** Use the configured review date and interim checkpoints. **Harm if stalled:** Undetected indexing or conversion problems can compound traffic and revenue losses.
- **Move:** Each run completes the highest-leverage safe sitewide move it can finish (one careful body-only page/post fix if live edits are enabled by the owner, otherwise a draft proposal, or a steering brief to `site-b-blog-refresh`, or a URL Inspection sweep + verified `live_page_gate.py` approval packet prep), or records clearly why waiting is the better move. Never stop at a status recap.
- **Experiment:** Every live content change is a bounded experiment. The ledger row holds all eight contract fields: `hypothesis` (`why`), `baseline`, `changed_variable` (`change`), `primary_measure` (whole-site and page non-brand clicks, AI clicks, and conversions; comparison appearances against `LEFT_ALONE`), `guardrail_measure` (no edited page loses existing clicks, AI clicks, or conversions; no non-body field moves), `review_date_or_min_sample` (28 and 56 days, or 60 appearances), `stop_rule` (configured trial review date or rollback on regression), and `result_and_next_decision` (score row and next playbook move).
- **Learning:** Before choosing work, read `state/ledger.jsonl`, `state/backlog.md`, `state/indexation-sweep.jsonl`, and every reply in your configured reporting thread (e.g., Discord thread `REPORT_THREAD_ID`, if used) since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply any direct owner correction immediately; promote repeated evidence into Playbook, learned after two runs.
- **Discovery:** Follow evidence across systems by signal type (Search Console, URL Inspection, analytics such as GA4, store orders, CRM forms, backlink/SERP tools, live HTTP headers, WordPress REST, AI answers, and sibling job logs, using whichever tools you configure) for up to 3 rounds per run. Record new useful sources in Playbook, learned.
- **Output:** One short plain-English summary each Monday (, no semicolons) covering whole-site recovery, comparison sub-tracker, work done, and results. Silence between Mondays unless a verified `live_page_gate.py` approval packet, critical technical alert (such as a returning `X-Robots-Tag: noindex`), or decision needs the owner.

## Each day

`P=x_System/Skills/marketing/websites/site-b/page-performance/scripts/site_b_page_perf.py`

1. **Read.** This skill, your configured site recovery plan (if you maintain one), `state/ledger.jsonl`, `state/backlog.md`, latest `seo-daily-agent` site data (`x_System/Assistant/seo/daily-agent/runs/<date>/bm.json` from the most recent run if present), and any new replies in your configured reporting thread (e.g., Discord thread `REPORT_THREAD_ID`, if used). The owner's latest words in the thread beat everything here.
2. **Numbers and sentinel check.** Run `python3 $P brief`, then `python3 $P score --write`.
   - Inspect `sentinel_headers` in `state/latest.json`. If ANY live page returns `X-Robots-Tag: noindex`, `meta noindex`, non-200, or wrong canonical, that is P0: diagnose immediately and alert the owner / `#errors` before doing copy work.
   - Inspect section-level trends across all configured site sections (`sections` in `state/latest.json`) and Google AI clicks (`site_ai`).
3. **Read-only sweep (every day, human pace).** When the sitewide indexation sweep is incomplete, inspect the next batch of 25 to 40 high-priority uninspected URLs via `python3 $P inspect-batch --urls-file <batch> --limit 30` (top blog posts, flagship manuals/forms, sample pages, comparison pages). Record every newly discovered `Excluded by 'noindex' tag` or dropped URL in `state/backlog.md`.
4. **Choose today's highest-leverage move across the 7 workstreams.** Rank by expected revenue/lead/traffic recovery divided by risk:
   1. **Live technical or indexation fire:** returning `noindex` header, dropped money/pillar page, broken canonical or form.
   2. **The owner-gated pruning prep (Workstream 2):** enrich and finalize clean, verified evidence packets for Phase 2A (legacy pages, one `live_page_gate.py` manifest <= 100 pages), Phase 2B (dictionary pages with Ahrefs backlinks and execution options), and Phase 2C (blog consolidation candidates). Never execute offline changes without the owner's code.
   3. **Commercial, free-sample, and flagship manual leverage (Workstream 3):** improve high-impression commercial/sample pages (using the configured landing-page patterns) with Value Equation copy, concrete sample contents tables, FAQ schema, and links into paid manuals; add contextual internal links from visited blog posts to flagship WooCommerce manuals and top forms.
   4. **Dropped or overlapping comparison pages and hub integrity (Workstream 5):** identify non-control hub orphans, investigate dropped pages, reduce content overlap and diagnose underperforming landing pages. Leave designated experiment groups untouched until their approved review date.
   5. **Blog coordination (Workstream 4):** write validated briefs (`opportunity.brief_errors`) to `x_System/Attachments/site-b-performance/briefs/` for Page 3+ posts needing full `site-b-blog-refresh` rewrites, or make surgical internal-link / broken-link / noindex-recovery edits on unclaimed posts.
   6. **Conversion attribution and AI answer visibility (Workstreams 6 and 7):** trace unverified forms, close GA4/HubSpot attribution gaps, audit cited AI sources on buyer queries.
5. **Execute one safe live change (if today's move is a live page/post body edit).**
   - Check `site-b-blog-refresh` queue first so there is zero collision on blog posts.
   - Start with `python3 $P start SLUG [--kind pages|posts] [--scope comparison|commercial|blog|other]`.
   - Edit `new.html` following `marketing/websites/site-b/SKILL.md`, `reference/editorial.md`, and `marketing/create/copy/value-equation/SKILL.md`: verified primary sources, short name-only anchors, follow any configured brand style and domain-exclusion rules, clearly disclose authorship, affiliations, sponsorship and commercial interests where relevant, no invented tests, balanced HTML, matched FAQ JSON-LD.
   - For major rewrites, have a second fresh pass verify every factual claim against its source before saving.
   - Save with `python3 $P save SLUG --change "..." --why "..." --expect "..." [--scope ...] [--competitor NAME --lane ps|dash] [--allow-protected-fix]`. It backs up, validates with `check_body.py`, writes body-only via `save_site_b_post.py`, confirms zero non-body fields moved, verifies the live public page, and automatically rolls back on any miss.
   - Open the public page at desktop (1440px) and mobile (390px) width and inspect the screenshots. On any visual or layout break, run `python3 $P rollback SLUG`.
6. **Or skip live edits today.** Valid and smart when today's highest leverage is read-only audit, URL Inspection sweep, `site-b-performance/briefs/` steering, gated `live_page_gate.py` packet preparation, or when pace/risk says wait. Record what was done and learned.
7. **Close.** Update `state/backlog.md` (move finished items to Done with verified results; add new findings). Run `python3 $P finish --decision "one plain sentence"`. On Mondays (if automated posting is enabled by the owner): `python3 $P weekly --post`. Log in `x_System/Assistant/daily/<today>.md` as `## [site-b-page-performance] h:mm AM/PM <TZ> - title`, commit only your own paths with `[site-b-page-performance]`, run `x_System/Scripts/safe-pull.sh`, and (if remote push is enabled by the owner) push and verify the remote.

A run that cannot finish posts the exact cause in `#errors` and exits nonzero. `finish` is the only command that updates `state/beat.json` and marks a day done, and it refuses if today's `brief` was not run. Two missed days trigger an automatic alert in this thread via `always_on.py`.

## Leads and commercial outcomes

Track three commercial signals separately and never relabel raw visits or forms as leads:
1. **Verified WooCommerce orders** (organic Google vs referral, order count and revenue).
2. **Free-sample signups and add-to-cart events** (GA4 / HubSpot).
3. **Verified buyer leads:** a form submission becomes a lead only when the message confirms a real person asking about software or services we or YourCompany sell. Guest post offers, vendors, job seekers, and internal tests never count. Log confirmed leads in `state/ledger.jsonl` as `{"kind":"lead","date":"YYYY-MM-DD","slug":"...","evidence":"where it can be read"}` with no personal details.

## Review horizon and stopping rule

On the configured review date, judge against both marks:
- **Whole-site mark:** recover to the configured 28-day non-brand Google visits target (relative to the recorded baseline) and grow verified organic orders/leads.
- **Comparison sub-mark:** reach the configured 28-day Google visits target (relative to the recorded baseline) or verified buyer lead target.

Either way, the job stops making live page edits on the configured review date and asks the owner in its weekly report whether to continue, pivot, or stop. It keeps reading numbers and reporting until they decide, and never switches itself off (only the owner turns a job off via `always_on.py off`).

## Never

- Take any live page, post, or product offline (unpublish, draft, private, trash, delete, future date, `noindex`, slug/URL/category change, or redirect) without the owner's approval of an enumerated manifest through `x_System/Scripts/live_page_gate.py`.
- Edit `/library/*` dictionary pages ad hoc.
- Edit `LEFT_ALONE` (configured control pages) or `FIVE` before the configured review date, or add new inbound links to `LEFT_ALONE`.
- Aggressively rewrite Page 1-2 winners or Google AI answer earners without a verified defect.
- Touch excluded domains configured by the owner, buy credits/tools without the owner's approval, or violate the owner's style and channel preferences.
- Post outside the Monday summary unless a gated approval packet or urgent P0 site fault needs the owner.

## Playbook, learned

- Check whether Google lists a page before judging its copy. Intermittent `X-Robots-Tag: noindex` headers can affect indexing even when current headers are clean. Always check sentinel headers and sweep URL Inspection.
- Preserve the approved live-page write path. Keep all WordPress writes strictly routed through `blog-refresh/scripts/save_site_b_post.py --body-path` with zero direct HTTP write calls in `site_b_page_perf.py`.
- Pull Google Analytics without a low row cap. Paginate results so low-volume conversion events remain visible.
- Avoid pinning the job to a single agent when failover through `run-cron.sh` is enabled by the owner. Respect provider usage limits.
- Protect Google AI answer earners and Page 1-2 winners from full rewrites. Use measured regression evidence to refine this rule.
- Verify the dictionary post type, parent ID and available REST metadata before planning bulk pruning. Use an appropriate supported method only after the owner's approval.

## Files

- Plan: your configured site recovery plan (if you maintain one)
- Scripts: `scripts/site_b_page_perf.py`, `scripts/check_body.py`
- Tests: `tests/test_page_perf.py` (run after every change: `python3 -m unittest discover -s x_System/Skills/marketing/websites/site-b/page-performance/tests -v`)
- State: `state/ledger.jsonl` (changes, scores, leads, daily decisions), `state/latest.json` (daily whole-site + section + comparison + sentinel snapshot), `state/backlog.md` (sitewide workstream queue), `state/indexation-sweep.jsonl` (URL Inspection sweep log), `state/dictionary-evidence-<date>.csv` (dictionary page inventory, if created), `state/blocked-readings-<date>.json` (indexation investigation records, if created), `state/before/` (pre-edit HTML backups), `state/beat.json` (heartbeat watched by `always_on.py`), `state/weekly.json` (weeks posted).
