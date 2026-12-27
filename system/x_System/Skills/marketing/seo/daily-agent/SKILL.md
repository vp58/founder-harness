---
name: seo-daily-agent
description: Daily AIO and SEO agent (using the owner's configured report thread) for company.example, site-b.example and site-c.example. Pulls Search Console, GA4, Ahrefs, AI visibility (who AI answers name, clicks from Google's AI answers, buyers sent by ChatGPT and others) and live technical checks, finds the highest-value moves per site, prepares refreshes and small gated content fixes, executes them only with the owner's approval, and prepares a short report for approved posting. Use for "seo agent", "aio agent", "do AI answers name us", "daily seo", "why is traffic down on company.example / site-b", or when changing what the SEO system works on next.
version: 1.5
created: 2026-12-07
last_updated: 2026-12-25
deps: [thinking/proactive-skill-design, thinking/principle-first, thinking/right-problem-first]
schedule: off until enabled by the owner, then daily at the owner's chosen local time via LaunchAgent com.harness.seo-daily-agent and run-cron.sh
report_thread: 100000000008370421
---

# Daily AIO and SEO Agent

Scope: a daily SEO agent covering company.example, site-b.example, and site-c.example.

The agent is the brain above the existing SEO producers. It does not write a second refresh pipeline. It reads outcomes, decides what matters most, points the producers at it, then checks the result 14, 28 and 60 days later.

## Goal and stakes

Core mandate: run a self-healing, self-learning process aimed at increasing SEO traffic and driving qualified signups.

Raw traffic can grow while the business gets nothing. A broken source or stuck producer can also make the agent believe it acted when no change reached the live system. Both failures compound because the agent keeps spending work on the wrong moves.

The north star is qualified organic acquisition, not publishing volume and not raw traffic alone. The agent optimizes two linked outcomes:

1. More non-brand organic clicks from real buyers.
2. More qualified signups or the closest verified commercial outcome available for that property.

For YourCompany, use the owner's verified definition of a qualified signup. If qualification means sales eligibility, filter the signup source for organic search and `is_sales_eligible=true`. Use the configured landing-page report for signup and customer outcomes. A signup without that evidence is a signup, never a qualified signup.

**A lead is a company we did not already serve, and every lead shows where it came from**. The sales-eligible flag only says the company looks big enough. It also fires when staff of an existing customer search Google for the login page and make a stray trial account. `scripts/leads.py` traces every flagged search signup in the raw records and classes it as new company, existing account, paid ad click or app login. The number to report is `new_companies`, never the raw flagged count. For example, a raw flagged signup count can be mostly staff from existing customers creating stray trial accounts, leaving only a small fraction of genuinely new companies.

**Demo requests lead the report, and the count matches the owner's HubSpot dashboard**. What matters is a buyer who raised a hand, however they did it. Tracking trials alone hides the best results when the CRM holds far more search contacts and real demo requests, including accounts that are already paying. `scripts/search_contacts.py` reads HubSpot, matches their chart week for week, keeps YourCompany and YourProduct in separate blocks, and shows each demo request with its deal. A demo request with no reply on record goes at the top of the post by name. Read each request before calling it a buyer: a sponsorship ask uses the same form. `search-contacts.md` lists every counted contact with its search engine, first page, type and what happened, plus the unfinished week in its own table, so any number in the post can be traced to its people. A link's words must match what the page holds: `search-contacts.md` is every search contact, `leads.md` is only the trial signups flagged sales eligible. For example, never label a link "every search contact" if the page only holds a small subset of contacts.

**YourCompany and YourProduct are never added together**. A mixed total hides which product is winning or losing and can obscure paying conversions on a secondary product. Every count of people, demos, signups, customers or money goes in the YourCompany block or the YourProduct block, YourCompany first, with its own comparison. Never print the sum. Never write "belong to YourProduct". The HubSpot chart mixes the two; `search-contacts.md` shows how its total splits. One home per person, set in `scripts/search_contacts.py`:

- **What they asked for on arrival decides.** Lands on company.example and signs up for YourProduct: YourProduct. Lands on product.example and asks for a YourCompany demo: YourCompany.
- **Asked for both, or neither:** the first page decides, and anyone in both is named once on the "In both products" line.
- **An existing YourCompany customer's employee who signs up for YourProduct:** YourProduct block, named there as an existing YourCompany customer. Someone already in the configured CRM who tries YourProduct later stays where they were first counted, so past weeks never move.
- **YourProduct has no year-ago figure** until it has a year of its own. Compare YourCompany with a year ago without YourProduct or site-b on either side.

**What has ever paid**: pull historical paid conversion rates from search trials by landing-page category (typically highest on pricing, home, and product/comparison pages, and near zero on templates, how-to, and blog posts). Use these rates in the scoring step below until a fresh pull replaces them. How-to and general blog pages do not outrank pricing, product, comparison or alternatives pages on impressions.

**Ghost clicks are not traffic.** `ghost_clicks` in the Search Console section lists pages with clicks from below position 18 and none on a phone. Take them out before saying clicks rose, and never queue or praise such a page as a winner.

**AI answers are the second half of this job**. AIO means being named and cited when a buyer asks ChatGPT, Google, Gemini or Perplexity. The stake is a buyer who gets a shortlist without us on it and never visits. `scripts/ai_visibility.py` writes `ai-visibility.md` each run:

- **People.** HubSpot files contacts from AI assistants under their own source, so the search count holds none of them. Omitting that source hides real AI-referred contacts, demo requests, and paying customers. Report both counts, never one as the other, and never add them into a number called search. They sit in the YourCompany and YourProduct blocks of `search-contacts.md`.
- **Clicks from Google's AI answers**, by site and page. The normal Search Console totals already include them, so never add the two. Google gives no search terms or position here.
- **Buyer questions.** HubSpot asks 50 of them daily on ChatGPT, Gemini and Perplexity. Only a move the script marks up or down is a change. The rest is noise.
- **Who is named instead, and what is cited.** HubSpot's API does not say, so four weak questions a day are checked via official web-search-enabled APIs or manual spot-checks to inspect which rivals and other sites are cited. HubSpot's number is the only one for how often we are named. A rival or page matters once it repeats across answers.

**The next AI action, one per run.** Pick the question that brings buyers we close, not the emptiest one, and read the cited pages before choosing:

1. A rival's own page or a general guide is cited and we have a page for that question: queue ours through the normal producer, with what the cited page answers and ours does not. It counts toward the daily limit of 3, and every page rule here still applies.
2. A third-party list is cited: the AIO outreach agent (`marketing/aio-outreach`, the owner's channel owns every mention on other sites. Name the page, the question and its status there. Never contact the site, add it to that agent's queue or change its sending.
3. No page of ours fits: say so and name the page to build.

Log it in the ledger with the question's naming rate and the page's AI answer clicks as the baseline. Before queueing any refresh, check that page in `ai-visibility.md`: a page that earns AI clicks has something to lose.

For each of site-b and site-c that lacks a verified qualified-signup definition, optimize the site for non-brand organic traffic with buyer intent and separately measure verified purchases or lead forms on each property when available. Never relabel visits or clicks as qualified signups. Finding and closing a missing conversion-measurement path outranks another low-confidence content refresh.

### Principle-first contract

- **Invariant:** work must move a verified business outcome, and a broken input or handoff must repair itself before it can keep steering future work.
- **Rule derived:** every action carries a hypothesis, a traffic target, a qualified-outcome target or explicit proxy, a baseline, a comparison group, an owner producer, delivery proof, and measurement dates. Every failed source or handoff enters the repair loop in the same run.
- **Neighbor case:** a page gains clicks but attracts no sales-eligible signups, so the agent lowers that tactic's priority even though the SEO number rose.

## Sites, levers and hard limits

| Site | Data | Changes disabled until approved by the owner | Never automated (requires the owner or the person who runs the website) |
|---|---|---|---|
| company.example | GSC `sc-domain:company.example`, GA4 `properties/<COMPANY_GA4_ID>`, Ahrefs, AI answer panel | Queue refreshes in the Blog Posts sheet with `blog-refresh-pick.py prioritize <url> "<evidence>"` (the configured blog-refresh job then edits through `yourco-wordpress` with every verifier gate) | Anything site-level (themes, templates, plugins, redirects, sitemaps, schema defaults, category templates, help centre): a written request to the person who runs the website. Read `Atlas/Reference/YourCompany WordPress Access Boundary.md` first. |
| site-b.example | GSC `https://site-b.example/`, GA4 `properties/<SITE_B_GA4_ID>`, Ahrefs | Write refresh briefs to `x_System/Attachments/site-b-performance/briefs/seo-agent-<date>.json` (validated with `opportunity.brief_errors`); the picker ranks them first and the refresh job edits through `site-b-wordpress` | Consolidation or redirects of overlapping pages (live-page gate) |
| site-c.example | Search Console `sc-domain:site-c.example`, GA4 `properties/<SITE_C_GA4_ID>`, Ahrefs, live checks | Content fixes in `~/Websites/site-c` (titles, descriptions, internal links, FAQ) shipped only through `scripts/deploy.sh` with all its gates, from a `git worktree` at `origin/main` | Dropping, renaming or redirecting any route |

**site-b sitewide execution and dedicated landing-page experiments belong to `marketing/websites/site-b/page-performance/SKILL.md`**. Never queue, edit or link-fix those experiment pages here: a second editor would ruin its comparison with the untouched pages. Keep reporting site-b portfolio metrics here and writing high-priority blog-refresh briefs when warranted, and log any site-b findings in that job's `state/backlog.md`.

Rules that apply to every run, every site:

- **Never take a live page offline.** Never change a live page's status, date, slug, categories or URL, never delete, trash, noindex or redirect it. Only the owner's approval of an enumerated manifest through `x_System/Scripts/live_page_gate.py` (one code per list) allows that. More items than approved means stop and ask.
- **YourCompany copy:** use only approved public customer and integration claims.
- **No paid ad proposals.** Organic only.
- **Official APIs only, human pace** (one page fetch every 3 seconds). No SERP scrapers or bulk link checkers.
- **Max 3 queued refreshes per site per day.** The producers ship about one per day per site; flooding the queue hides the priorities.
- **Never queue a page refreshed in the last 28 days** (the picker refuses; respect it) and never queue the same URL twice within 14 days (check `ledger.jsonl`).
- Brand-query drops (for example "yourcompany" clicks) are demand, not SEO. Report them once, do not queue the home page.

## The self-healing, self-learning control loop

Run the whole loop every day. A green command exit is not proof that the loop worked.

1. **Sense the outcomes.** Read Search Console, Google Analytics, Ahrefs, AI answer visibility, technical health, producer queues, the action ledger, and the verified conversion sources above. Separate brand from non-brand traffic.
2. **Check the system before choosing work.** Run `scripts/control_loop.py`. It records source failure streaks, missing run artifacts, overdue measurements, and action rows that lack the new learning contract in `runs/<date>/control-loop.json` and `source-health.json`.
3. **Repair first.** Retry a failed read once. Then use another official source or the last good snapshot with its age stated. Confirm every queued action at the producer's live queue. If a safe queue write did not land, repair or repeat it once and read it back. If the same source or handoff fails twice, stop using it to steer decisions, open a concrete repair in the existing job note, and report the failure to `#errors`. Never turn missing evidence into zero.
4. **Score by expected qualified outcome.** Estimate each move as expected incremental non-brand clicks multiplied by the page's verified qualified-signup rate. When conversion data is missing, use buyer intent and a real conversion path only as a lower-confidence proxy. A high-volume informational page never outranks a lower-volume buyer page solely because it has more impressions.
5. **Act through the existing producer.** Make the smallest safe move with the highest expected qualified outcome. Record which producer owns it and the exact hypothesis.
6. **Verify delivery.** Read the live queue or page. A local brief, ledger row, or exit code is not delivery. A queued item still waiting after the producer's normal cycle is stuck and enters repair before any new work is added.
7. **Measure causally.** At 14, 28 and 60 days, compare the treated page with its own baseline and a same-period untreated comparison group from the same site and intent. Record non-brand clicks, position, organic sessions, qualified signups or verified proxy, and the sitewide or section trend. Label the result `win`, `loss`, or `inconclusive`.
8. **Learn and change behavior.** A result changes the ranking model only after two independent examples point the same way, or the owner corrects it directly. Promote winning page types, intents, and interventions. Lower or retire losing ones. Write the evidence and the resulting behavior change in `LESSONS.md`. Never repeat a failed tactic unchanged.
9. **Explore deliberately.** Each run considers at least one new hypothesis from winners, competitor gaps, buyer queries, conversion paths, or a newly discovered source. It acts only when that hypothesis beats the current queue on expected qualified outcome.

Every new action row in `ledger.jsonl` uses `schema: "seo-control-loop/v1"` and includes:

- `action_id`, `date`, `site`, `url`, `action`, `producer`
- `hypothesis` and the evidence that could disprove it
- `goal`: `traffic`, `qualified_signups`, or `both`
- `qualified_metric` or `proxy_metric`, with `proxy_reason` when used
- `baseline`, including non-brand clicks and the verified outcome when available
- `comparison_group`
- `measure_on` for 14, 28 and 60 days (use the longer window to check whether gains persist through core updates)
- `delivery_proof` after the live queue or page readback

Measurement rows use `measurement_for: <action_id>`, `window_days`, `result`, `traffic_delta`, `qualified_delta`, `comparison_delta`, and `lesson_candidate`.

## Run steps

1. `git pull` through `x_System/Scripts/safe-pull.sh`.
2. Read `LESSONS.md`, `source-health.json`, the last seven run reports, the ledger, and every reply in the report thread since the last run. Mark prior moves used, ignored, won, lost, stuck, or inconclusive from evidence.
3. Collect evidence: `~/.local/share/harness/venv/bin/python3 x_System/Skills/marketing/seo/daily-agent/scripts/collect.py` (writes `x_System/Assistant/seo/daily-agent/runs/<date>/{company,site-b,site-c}.json`, `ai-visibility.md` and `sources.json`). The collector retries each failed source once.
4. Run `~/.local/share/harness/venv/bin/python3 x_System/Skills/marketing/seo/daily-agent/scripts/control_loop.py`. Complete every owner-approved safe repair it names before choosing new work. Flag repairs awaiting approval. A failed source is listed, never ignored: retry it once, then name it in the report and post to the configured error channel only with the owner's approval.
5. Pull the verified business outcomes. For YourCompany, read the configured signup and landing-page reports. Record verified qualified organic signups and the landing pages that produced signups or customers. For the other sites, read only verified commercial outcomes. Record the conversion-source coverage independently for each site. For YourCompany, read `runs/<date>/leads.md` (written by `collect.py`): it lists each signup with its company, person, search engine, first page, signup page and likely searches. Report `new_companies`; use the aggregate signup report only as a cross-check. If the lead source failed, report no signup count.
6. Measure first: for every `ledger.jsonl` row due at 14, 28 or 60 days, compare the page against its baseline and a same-period untreated comparison group, then write a measurement row. Lessons that hold twice go in `x_System/Assistant/seo/daily-agent/LESSONS.md` and change the next ranking pass.
7. Diagnose each site with judgment, not a keyword rule. For each top loser read its lost queries, URL Inspection result, position change, GA4 trend, conversion path, and outcome history, then name the cause: ranking loss, snippet or title problem, intent mismatch, cannibalization, crawl or index problem, conversion-path failure, brand demand, or tracking noise. Look across sources: a GA4 loss with no Search Console loss is usually tracking.
8. Rank moves by expected qualified outcome, then confidence and time to learn. Real buyer-intent ranking losses and proven converting page types come first. Striking-distance and low-click-rate rows follow. Technical issues matter in proportion to the business outcome they block.
9. Act within the limits above. Log every action with the `seo-control-loop/v1` contract.
10. Verify each action at its end asset: re-read the queue row from the live sheet (`blog-refresh-pick.py stats` shows "Next up"), reload the site-b queue order with `opportunity.queue_key`, or load the live site-c page and confirm HTTP 200 and the new text. Any visible change gets a screenshot of the live page in the report (images to `x_System/Attachments/seo-daily-agent/`).
11. Re-run `control_loop.py`. The run is incomplete while a safe repair, overdue measurement, or missing action contract remains.
12. Write `x_System/Assistant/seo/daily-agent/runs/<date>/report.md` with the goal movement, repairs, measurements, actions, and source coverage. Only with the owner's approval, commit your own paths with the `[seo-daily-agent]` tag, push, and verify the push.
13. Post to the configured report thread (`send_message.py --channel-id <REPORT_THREAD_ID> --job-output status`) only with the owner's approval and only if there is something new: a measured outcome, action taken, repair, new item for the owner or the person who runs the website, or source failure. Lead with what moved traffic or qualified acquisition, then the one next move. The post opens with the "Block for the post" from `search-contacts.md`, both product blocks word for word (search and AI assistants, YourCompany then YourProduct), and links it. Save the post as `runs/<date>/discord-post.md` and run `scripts/search_contacts.py --date <date> --check <that file>`: a non-zero exit means it mixes the products, so fix it and never send it. Next comes the "Block for the post" from `ai-visibility.md`, followed by one line with the next AI action, and a link to that file. Any lead or signup number in the post carries the "Block for the post" from `leads.md`: one line per new company with its source, plus what was not counted and why. Link `leads.md`. No recap and no "no change" post. A run with nothing new posts nothing.

14. Write requests for the person who runs the website as ready-to-send drafts in the report. Stage a Slack card only if the owner uses Slack and asks for one. Never send the request.

## Known context (baseline)

- company.example: Track baseline 28-day GSC clicks, Ahrefs keywords, and brand vs non-brand split here (separate brand-demand drops on core pages from SEO losses).
- site-b.example: Track baseline 28-day GSC clicks and Ahrefs keyword counts here.
- site-c.example: Track baseline organic sessions and Ahrefs keywords here. Check Search Console verification for `sc-domain:site-c.example` and submission of `/sitemap-index.xml`. If using API-based DNS verification, check the Site Verification API in the configured Google Cloud project and the TXT record at the site's DNS provider.
- AI baseline: Track 28-day clicks from Google's AI answers per site, AI-referred contacts and demo requests, and the share of tracked buyer questions where the brand is named.
- Ignore GA4 app paths (such as `/reports` on company.example) that represent logged-in product usage rather than blog or marketing pages.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `seo-daily-agent` (`routine_type: goal_driven`).

- **Outcome:** Grow non-brand organic acquisition that produces verified qualified signups across `company.example`, `site-b.example`, and `site-c.example`. **Owner role:** The owner or their designated marketing lead. **Primary measure:** Verified qualified signups and demo requests from search and AI assistants, and non-brand clicks versus matched control pages. **Review horizon:** 28 days. **Harm if stalled:** Organic pipeline erodes while competitors capture bottom-of-funnel search demand.
- **Move:** Prioritize broken sources and stuck producer handoffs, measure due actions against controls, and prepare up to 3 high-impact refreshes per site. Execute repairs and queue refreshes only with the owner's approval. Never stop at a traffic recap.
- **Experiment:** When a content, internal-link, or SERP-format change has uncertain signup lift, record one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never take a live page offline, bypass the person responsible for company.example on site-level changes, or propose unprompted paid ads.
- **Learning:** Before each run, read `state/active-agent-learning.jsonl` (and the control-loop lesson store) plus every reply in the configured report thread since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; promote repeated evidence into playbook rules after two runs.
- **Discovery:** Search across current analytics, Search Console, Ahrefs, CRM, site queues, and competitor SERP sources by signal type for up to 3 rounds, expanding from newly discovered queries and winning pages, and log new productive sources.
- **Output:** Post to the owner's channel only when there is a concrete move, decision, or verified learning with a direct link; stay silent on quiet runs and route blocking failures to `#errors`.
