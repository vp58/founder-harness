---
name: seo-daily-agent
description: Daily SEO agent for the owner's configured sites. Pulls Search Console, GA4, Ahrefs, the AI answer panel and live technical checks, finds the highest-value moves per site, steers configured refresh producers and makes small gated content fixes only with the owner's approval, and prepares a short report for approved posting. Use for "seo agent", "daily seo", "why is traffic down on company.example / site-b", or when changing what the SEO system works on next.
version: 1.2
created: 2026-12-07
last_updated: 2026-12-22
deps: [thinking/proactive-skill-design, thinking/principle-first, thinking/right-problem-first]
schedule: daily 7:30 AM, LaunchAgent com.harness.seo-daily-agent via run-cron.sh
report_thread: 100000000008370421
---

# Daily SEO Agent

Daily SEO agent for the owner's configured sites. The domains below are placeholders. Changes, deployments, pushes and external posts are off until the owner enables them for the relevant site or destination.

The agent is the brain above the existing SEO producers. It does not write a second refresh pipeline. It reads outcomes, decides what matters most, points the producers at it, then checks the result 14 and 28 days later.

## Goal and stakes

Run a self-healing, self-learning process aimed at growing organic SEO traffic and driving qualified signups.

Raw traffic can grow while the business gets nothing. A broken source or stuck producer can also make the agent believe it acted when no change reached the live system. Both failures compound because the agent keeps spending work on the wrong moves.

The north star is qualified organic acquisition, not publishing volume and not raw traffic alone. The agent optimizes two linked outcomes:

1. More non-brand organic clicks from real buyers.
2. More qualified signups or the closest verified commercial outcome available for that property.

For YourCompany, a qualified signup is an organization signup marked sales eligible in the source data. Use the org signups by UTM source BI report filtered to organic search and `is_sales_eligible=true`, and the landing-page signups BI report for page-level signup and customer outcomes. A signup without that evidence is a signup, never a qualified signup.

**A lead is a company we did not already serve, and every lead shows where it came from**. Check sales eligibility and existing-customer status independently before counting a new lead. `scripts/leads.py` traces every flagged search signup in the raw records and classes it as new company, existing account, paid ad click or app login. The number to report is `new_companies`, never the raw flagged count. For example, a raw count of sales-eligible signups can be heavily inflated when staff of existing customers create stray trial accounts while searching for the login page, leaving only a small fraction of true net-new companies.

**Demo requests lead the report, and the count matches the owner's HubSpot dashboard**. What matters is a buyer who raised a hand, however they did it. Tracking trials alone misses high-intent buyers who submit demo requests directly in the CRM, including prospects who convert directly into paying customers. `scripts/search_contacts.py` reads HubSpot, matches their chart week for week, sets YourProduct and existing customers apart, and shows each demo request with its deal. A demo request with no reply on record goes at the top of the post by name. Read each request before calling it a buyer: a sponsorship ask uses the same form.

**Historical conversion weights:** pull verified trial-to-paid conversion rates by page type (for example pricing, home page, product/comparison pages, templates, how-to, and blog posts) from your own BI data. Use these rates in the scoring step below until a fresh pull replaces them. How-to and general blog pages do not outrank pricing, product, comparison or alternatives pages on impressions.

**Ghost clicks are not traffic.** `ghost_clicks` in the Search Console section lists pages with clicks from below position 18 and none on a phone. Take them out before saying clicks rose, and never queue or praise such a page as a winner.

For any site without a verified qualified-signup definition, optimize for non-brand organic traffic with buyer intent and separately measure verified purchases, lead forms, or referred YourCompany signups when available. Never relabel visits or clicks as qualified signups. Finding and closing a missing conversion-measurement path outranks another low-confidence content refresh.

### Principle-first contract

- **Invariant:** work must move a verified business outcome, and a broken input or handoff must repair itself before it can keep steering future work.
- **Rule derived:** every action carries a hypothesis, a traffic target, a qualified-outcome target or explicit proxy, a baseline, a comparison group, an owner producer, delivery proof, and measurement dates. Every failed source or handoff enters the repair loop in the same run.
- **Neighbor case:** a page gains clicks but attracts no sales-eligible signups, so the agent lowers that tactic's priority even though the SEO number rose.

## Sites, levers and hard limits

| Site | Data | What the agent may change once enabled by the owner | Requires separate approval from the owner or the person who runs the website |
|---|---|---|---|
| company.example | GSC `sc-domain:company.example`, GA4 `properties/<company-ga4-id>`, Ahrefs, AI answer panel | Queue refreshes in the Blog Posts sheet with `blog-refresh-pick.py prioritize <url> "<evidence>"` (the scheduled blog-refresh job then edits through `yourco-wordpress` with every verifier gate) | Anything site-level (themes, templates, plugins, redirects, sitemaps, schema defaults, category templates, help centre): a written request to the person who runs the website. Read `Atlas/Reference/YourCompany WordPress Access Boundary.md` first. |
| site-b.example | GSC `https://site-b.example/`, GA4 `properties/<site-b-ga4-id>`, Ahrefs | Write refresh briefs to `x_System/Attachments/site-b-performance/briefs/seo-agent-<date>.json` (validated with `opportunity.brief_errors`); the picker ranks them first and the refresh job edits through `site-b-wordpress` | Consolidation or redirects of overlapping pages (live-page gate) |
| site-c.example | Search Console `sc-domain:site-c.example`, GA4 `properties/<site-c-ga4-id>`, Ahrefs, live checks | Content fixes in `~/Websites/site-c` (titles, descriptions, internal links, FAQ) shipped only through `scripts/deploy.sh` with all its gates, from a `git worktree` at `origin/main`. Keep editorial comparisons accurate and clearly disclose ownership when mentioning company products | Dropping, renaming or redirecting any route |

Rules that apply to every run, every site:

- **Never take a live page offline.** Never change a live page's status, date, slug, categories or URL, never delete, trash, noindex or redirect it. Only the owner's approval of an enumerated manifest through `x_System/Scripts/live_page_gate.py` (one code per list) allows that. More items than approved means stop and ask.
- **YourCompany copy:** follow approved brand proof-point claims and product naming rules.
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
7. **Measure causally.** At 14 and 28 days, compare the treated page with its own baseline and a same-period untreated comparison group from the same site and intent. Record non-brand clicks, position, organic sessions, qualified signups or verified proxy, and the sitewide or section trend. Label the result `win`, `loss`, or `inconclusive`.
8. **Learn and change behavior.** A result changes the ranking model only after two independent examples point the same way, or the owner corrects it directly. Promote winning page types, intents, and interventions. Lower or retire losing ones. Write the evidence and the resulting behavior change in `LESSONS.md`. Never repeat a failed tactic unchanged.
9. **Explore deliberately.** Each run considers at least one new hypothesis from winners, competitor gaps, buyer queries, conversion paths, or a newly discovered source. It acts only when that hypothesis beats the current queue on expected qualified outcome.

Every new action row in `ledger.jsonl` uses `schema: "seo-control-loop/v1"` and includes:

- `action_id`, `date`, `site`, `url`, `action`, `producer`
- `hypothesis` and the evidence that could disprove it
- `goal`: `traffic`, `qualified_signups`, or `both`
- `qualified_metric` or `proxy_metric`, with `proxy_reason` when used
- `baseline`, including non-brand clicks and the verified outcome when available
- `comparison_group`
- `measure_on` for 14 and 28 days
- `delivery_proof` after the live queue or page readback

Measurement rows use `measurement_for: <action_id>`, `window_days`, `result`, `traffic_delta`, `qualified_delta`, `comparison_delta`, and `lesson_candidate`.

## Run steps

1. `git pull` through `x_System/Scripts/safe-pull.sh`.
2. Read `LESSONS.md`, `source-health.json`, the last seven run reports, the ledger, and every reply in the report thread since the last run. Mark prior moves used, ignored, won, lost, stuck, or inconclusive from evidence.
3. Collect evidence: `~/.local/share/harness/venv/bin/python3 x_System/Skills/marketing/seo/daily-agent/scripts/collect.py` (writes `x_System/Assistant/seo/daily-agent/runs/<date>/{company,site-b,site-c}.json` and `sources.json`). The collector retries each failed source once.
4. Run `~/.local/share/harness/venv/bin/python3 x_System/Skills/marketing/seo/daily-agent/scripts/control_loop.py`. Complete every safe repair it names before choosing new work. A failed source is listed, never ignored: retry it once, then name it in the report and post to the configured error channel if the owner has enabled posting.
5. Pull the verified business outcomes. For YourCompany, read the configured organic signup and landing-page BI reports. Record organic sales-eligible signups and the landing pages that produced signups or customers. For the other sites, read only verified commercial outcomes. Record the conversion-source coverage independently for each site. For YourCompany, read `runs/<date>/leads.md` (written by `collect.py`): it lists each signup with its company, person, search engine, first page, signup page and likely searches. Report `new_companies`; the aggregate BI report is a cross-check only. If the lead source failed, report no signup count.
6. Measure first: for every `ledger.jsonl` row due at 14 or 28 days, compare the page against its baseline and a same-period untreated comparison group, then write a measurement row. Lessons that hold twice go in `x_System/Assistant/seo/daily-agent/LESSONS.md` and change the next ranking pass.
7. Diagnose each site with judgment, not a keyword rule. For each top loser read its lost queries, URL Inspection result, position change, GA4 trend, conversion path, and outcome history, then name the cause: ranking loss, snippet or title problem, intent mismatch, cannibalization, crawl or index problem, conversion-path failure, brand demand, or tracking noise. Look across sources: a GA4 loss with no Search Console loss is usually tracking.
8. Rank moves by expected qualified outcome, then confidence and time to learn. Real buyer-intent ranking losses and proven converting page types come first. Striking-distance and low-click-rate rows follow. Technical issues matter in proportion to the business outcome they block.
9. Act within the limits above. Log every action with the `seo-control-loop/v1` contract.
10. Verify each action at its end asset: re-read the queue row from the live sheet (`blog-refresh-pick.py stats` shows "Next up"), reload the site-b queue order with `opportunity.queue_key`, or load the live site-c page and confirm HTTP 200 and the new text. Any visible change gets a screenshot of the live page in the report (images to `x_System/Attachments/seo-daily-agent/`).
11. Re-run `control_loop.py`. The run is incomplete while a safe repair, overdue measurement, or missing action contract remains.
12. Write `x_System/Assistant/seo/daily-agent/runs/<date>/report.md` with the goal movement, repairs, measurements, actions, and source coverage. Commit only your own paths with the `[seo-daily-agent]` tag. Push only with the owner's approval and verify the push.
13. If the owner has enabled posting, post to the configured report thread (`send_message.py --channel-id <report-channel-id> --job-output status`) only if there is something new: a measured outcome, action taken, repair, new item for the owner or the person who runs the website, or source failure. Lead with what moved traffic or qualified acquisition, then the one next move. The post opens with the demo request block from `search-contacts.md` and links it. Any lead or signup number in the post carries the "Block for the post" from `leads.md`: one line per new company with its source, plus what was not counted and why. Link `leads.md`. No recap and no "no change" post. A run with nothing new posts nothing.
14. Write requests for the person who runs the website as ready-to-send drafts in the report. Stage a Slack card only if the owner uses Slack and asks for one. Never send the request.

## Known context (baseline setup)

- company.example: record initial 28-day GSC click and keyword baselines here, separating brand-query shifts (such as home page and careers traffic) from non-brand SEO changes.
- site-b.example: track 28-day GSC clicks and ranking keywords against the prior period.
- site-c.example: if the domain property needs verification, obtain the owner's approval before enabling the Site Verification API on the configured Google Cloud project, adding the DNS TXT verification record, verifying `sc-domain:site-c.example`, and submitting `/sitemap-index.xml`.
- Exclude logged-in app routes (such as `/reports` on company.example) from GA4 organic content analysis because they reflect app traffic, not marketing pages. Ignore it.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `seo-daily-agent` (`routine_type: goal_driven`).

- **Outcome:** Grow non-brand organic acquisition that produces verified qualified signups across `company.example`, `site-b.example`, and `site-c.example`. **Owner role:** CEO (fallback: Head of Marketing). **Primary measure:** Verified qualified organic signups and non-brand clicks versus matched control pages. **Review horizon:** 28 days. **Harm if stalled:** Organic pipeline erodes while competitors capture bottom-of-funnel search demand.
- **Move:** Repair broken sources and stuck producer handoffs first, measure due actions against controls, and queue or prepare up to 3 high-impact refreshes per site. Never stop at a traffic recap.
- **Experiment:** When a content, internal-link, or SERP-format change has uncertain signup lift, record one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never take a live page offline, bypass the person responsible for approving company.example site-level changes, or propose unprompted paid ads.
- **Learning:** Before each run, read `state/active-agent-learning.jsonl` (and the control-loop lesson store) plus every reply in the configured report thread since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; promote repeated evidence into playbook rules after two runs.
- **Discovery:** Search across current analytics, Search Console, Ahrefs, CRM, site queues, and competitor SERP sources by signal type for up to 3 rounds, expanding from newly discovered queries and winning pages, and log new productive sources.
- **Output:** Post to the owner's channel only when there is a concrete move, decision, or verified learning with a direct link; stay silent on quiet runs and route blocking failures to `#errors`.
