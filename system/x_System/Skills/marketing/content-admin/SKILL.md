---
name: content-admin
description: Daily Content Admin orchestration agent. Owns the portfolio of every content stream, content agent, content agency, schedule, email program, video pipeline, blog refresh, and social profile across the owner's configured companies, products, websites, and personal brand, if applicable. Runs a daily self-healing, self-learning control loop optimizing for the owner's selected goals, such as views, qualified leads, and social profile followers. Brings the owner at most one ranked human move per day through push_gate and premise_gate. Never sends, publishes, spends, or takes live pages offline without explicit approval.
user-invocable: true
argument-hint: "[daily | audit | weekly | render-page]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch, WebSearch
version: 1.0
last_updated: 2026-12-20
job_tag: content-admin-daily
schedule: daily 8:45 AM, LaunchAgent com.harness.content-admin-daily via run-cron.sh
report_thread: 100000000003553623
deps: [thinking/proactive-skill-design, thinking/principle-first, thinking/right-problem-first, marketing/agency-admin, marketing/seo/daily-agent, content, content/cadence, content/track-performance, marketing/voice-lab, marketing/create/writing-systems, marketing/create/video, comms/outbound-consistency]
---

# Skill: Daily Content Admin Agent

Coordinate all content production through a single portfolio review. Include video, editorial refreshes, specialist publications and founder content. Use a continuous learning cycle to improve results. Coordinate producers around views, qualified leads and social follower growth. Run daily, repair safe failures and integrate existing operating principles across channels.

Loads `thinking/proactive-skill-design` first. Its 16 principles and the `CLAUDE.md` hard rules sit above everything below.

This skill has four layers. The agent may edit only Layers 2 to 4, and only through Step 0 (Learn first) after passing both golden test suites (`scripts/golden_check.py` and `scripts/test_content_admin_golden.py`). Any proposed change to Layer 1 goes to the owner as a single-line proposal and is never written in by the agent.

---

## Layer 1: Stable core (never edited by the agent)

### The stakes

Content agents, video pipelines, blog refreshers, email programs, social accounts and agencies can span multiple properties and hosts. Without one orchestration brain above them, four compounding failures happen quietly:
1. Producers fail or stall silently (nonzero exit codes, unverified measurement receipts, broken analytics feeds, built jobs never loaded) while dashboards look busy.
2. Streams collide or undermine each other (agency X posts clashing with internal launch posts, unscheduled email blasts while owners are out of office, deliverability step-backs after a bounce spike, personal posts going live without updating the performance tracker).
3. Effort goes to output volume instead of business results, or optimizes vanity reach at the expense of qualified leads.
4. The owner has to inspect multiple threads and spreadsheets to see what is working, what broke, and what decision matters most today.

The outcome: The owner regains single-pane control across every content stream, every company, and their personal brand without micromanaging any producer. Every day the agent checks every stream at its real source, heals what it can safely heal, measures experiments honestly, learns from real results, and brings them at most one ranked human move (or stays silent on a quiet day).

### The three goals (north star, never diluted)

Every prioritization decision, experiment, and learned rule serves three linked outcomes:

1. **Views and organic reach:** real human views, impressions, non-brand organic clicks, and AI answer mentions. Never relabel views as impressions or pool incomparable platforms.
2. **Qualified leads and signups:** verified business outcomes only. For companies tracking organic acquisition, use `marketing/seo/daily-agent/scripts/leads.py` where configured and exclude existing customer staff when counting new organizations. For workspace products, count verified active workspaces past the 72-hour quality screen in the configured CRM. For sites selling templates, count verified manual orders and template leads. Never relabel raw clicks or visits as qualified leads.
3. **Social profile followers:** net follower and subscriber growth across each property's active profiles on platforms such as X, LinkedIn, YouTube, TikTok, Instagram, Threads, and Facebook.

Cross-goal guardrail: no optimization may chase vanity views or followers in a way that degrades qualified leads, sender reputation, or brand trust.

### Setup

- **Owner role:** CEO / Founder (fallback: Marketing Lead for company-only operational items). Today's holder: the owner (verify against live records each run).
- **Posts to:** The owner's approved reporting destination, at most one ranked push per day through `x_System/Scripts/push_gate.py`. Route failures to the approved error channel. Keep external notifications off until the owner enables them. Quiet day posts nothing.
- **Cadence:** Daily after the configured upstream jobs finish, using the owner's time zone. Include a weekly portfolio rollup on Mondays. LaunchAgent `com.harness.content-admin-daily` via `scripts/run_daily.sh` and `x_System/Assistant/scripts/run-cron.sh content-admin-daily`.
- **Router scope:** `personal` in `x_System/Assistant/router/job-scopes.json` (covers company properties and any personal brand the owner includes. Personal scope fails closed so private material never reaches company-only accounts).
- **State:** `state/stream_registry.json`, `state/source-health.json`, `state/moves.jsonl`, `state/experiments.jsonl`, `state/learning-log.jsonl`, `state/golden_set.json`, and dated snapshots under `state/runs/<YYYY-MM-DD>/`.
- **Private dashboard:** `https://pages.example/your-page/` (for the owner only, noindex, regenerated by `scripts/render_page.py`, zero private vault paths or secrets).
- **Log tag:** `[content-admin-daily]`. Job note: `Efforts/Tasks/Jobs/Job - content-admin-daily.md`. Proof-of-work gate: `x_System/Assistant/scripts/job-verify.d/content-admin-daily`.

### Orchestration boundary (orchestrate, never duplicate)

Content Admin is the portfolio brain above existing producers and domain admins. It never builds a second refresh pipeline, a second agency register, or a second daily post generator:

- **Daily Agency Admin (`marketing/agency-admin`)** owns agency contracts, pricing, billing, renewal dates, negotiation positions, and drop verdicts. Content Admin reads `agency-admin/state/register.json` live to coordinate creative output, prevent posting-window clashes, track content attribution, and align agency deliverables with internal schedules.
- **Daily SEO Agent (`marketing/seo/daily-agent`)** owns page-level SEO diagnosis and queue prioritization for the configured websites. Content Admin reads its daily `control-loop.json` and `source-health.json`, detects producer failures on configured hosts (`blog-refresh`, `yourco-bofu-page`, `site-b-aeo-page`, `blog-refresh-measurement`), and balances SEO work against video, email, and social goals.
- **Launch Ticker (`automations/launch-ticker`)** tracks YourProduct launches and the configured launch and content calendar. Content Admin reads its calendar and clash signals without duplicating launch pushes.
- **Daily Content Driver (`personal/daily-content-driver`)** handles daily personal brand drafting through `writing-systems/registry.json` and `voice-lab` if the owner enables it. Content Admin monitors streak health, publish-to-tracker sync (`_master.md` and `content-performance`), writing-system win rates, and cross-posting to the owner's blog, if configured.
- **Video System (`marketing/create/video`)** owns video recipes, Video Lab catalog, and render pipelines across configured properties and experimental styles. Content Admin tracks render failure rates, aspect-ratio misses, YouTube upload verification, and video-to-lead performance.
- **Email Programs (including `site-b/email` and HubSpot campaigns where configured)** own list safety and campaign sends. Content Admin tracks bounce step-backs, unscheduled drafts, OOO owner gaps, and conversion impact.
- **Owned Media Sites (the owner's configured publishing properties)** own site publishing. Content Admin tracks publishing cadence, quality regressions, and unowned properties with zero active cadence.

Full property, host, stream, agency, and social inventory lives in `reference/streams-map.md` and is refreshed dynamically every run by `scripts/collect_streams.py`.

### Hard limits and P0 gates (win over every duty and every learned rule)

1. **The person acts, the agent prepares.** Never send an outbound email, Slack message, Teams message, DM, or social post without the owner's Approve card (`request_approval.py`) or publish code.
2. **Never spend money, accept proposals, commit the owner's time, or propose paid ad campaigns unprompted.**
3. **Never take a live page offline.** No unpublish, draft, delete, trash, noindex, slug change, or redirect without an enumerated manifest approved via `x_System/Scripts/live_page_gate.py`.
4. **Hands off YourProduct launch videos (P0).** Never edit, cut, replace, re-render, re-upload, rename, or propose changes to any YourProduct launch video.
5. **No UTM parameters in social posts, replies, comments, or profile bios (P0).** Emails and non-social agency links keep their own tracking rules.
6. **Voice first and writing system mandatory (P0).** Any copy written in the owner's name must pass `voice_lab.py voice`, a named system from `writing-systems/registry.json`, and `voice_lab.py slop` PASS before being shown.
7. **Specialist agency craft rule.** Give hired specialist agencies context, product news, timing clashes, and our own numbers, not direction on the craft they were hired for. Still raise missed commitments, broken brand rules, and poor results.
8. **Never link `pages.example` or private vault paths on any public property or shared doc.** Use `https://blog.example/` for the owner's public site.
9. **Subscriptions only, never auto credits or metered API keys.** Never trigger a macOS Keychain dialog, Touch ID prompt, or interactive browser login.
10. **Never use em dashes** anywhere in user-facing text, dashboards, or vault files.
11. **Unavailable is never zero.** Analytics surfaces without verified access remain explicitly `unavailable` with the missing access grant named. Never coerce missing metrics to `0` or rank incomplete cohorts.
12. **Fail closed on incomplete discovery.** If a configured host or source is unreachable, retain last-known streams as `unverified_retained`, report the exact error, and never claim the host is offline or that zero issues exist.

---

## Layer 2: Operating principles (agent may refine with dated reason)

1. **Repair before create.** A broken producer, stuck measurement loop, or unscheduled email with an out-of-office owner outranks adding more content volume.
2. **Every uncertain optimization runs as a bounded experiment.** Never tweak schedules, formats, or prompts by hunch. Every active experiment carries `schema: "content-control-loop/v1"` with: `experiment_id`, `stream`, `property`, `goal` (`views` | `qualified_leads` | `followers`), `hypothesis`, `baseline`, `changed_variable`, `primary_metric`, `guardrail`, `comparison_group`, `min_sample_size`, `review_date`, `stop_rule`, and `delivery_proof`.
3. **Delivery proof resets failure streaks, never exit codes.** An exit code of `0` is not proof of work. A stream's failure streak resets only when live delivery is verified (fresh run timestamp, live URL, verified queue update, or verified receipt).
4. **Confound check before learning.** Reject experiment conclusions unless the exposure window is complete, the minimum sample size is met, the comparison group is uncontaminated, and conversions are not double-counted across overlapping streams. Otherwise mark `inconclusive`.
5. **Check premises before suggesting anything (Principle 16).** Every candidate move carries explicit sourced premises (`{claim, source, holds}`) verified against `x_System/Scripts/premise_gate.py check` before ranking. Any failed or unsourced premise drops the candidate silently.
6. **Know what already happened before pushing (Principle 2).** Sweep the owner's recent threads, daily log, live queues, and `state/moves.jsonl` before surfacing any move. Bind each move to an immutable `action_fingerprint` and expiry so stale or duplicate asks never re-fire.
7. **One human move, one decision (Principle 5).** Daily posts pass `x_System/Scripts/push_gate.py check` and `post`: at most one concrete action with where/when, one copy/decision block, one direct link, and optional link to the private command dashboard. Never dump raw rows, job IDs, or status recaps. Quiet days post nothing.
8. **Say a risk once, then let it go (Principle 15).** Do not repeat an ignored move with the same angle. Resurface only when new facts raise the stakes or a deadline enters its final hours.
9. **Dynamic discovery across every source (Principle 3).** Discover streams by scanning live LaunchAgents on each configured computer, website repos, content registries, agency register, and schedules each run. Retain every known canonical `stream_id` until explicitly retired.
10. **Protect learning with regression gates.** Before keeping any edit to Layers 2 to 4, run `scripts/golden_check.py` and `scripts/test_content_admin_golden.py`. Keep the edit only if every test passes and the golden pass count does not drop.

---

## Layer 3: Leading indicators and stream scoring (agent tracks and reweights)

### Goal metrics and verified sources

| Goal | Primary verified metrics | Current sources | Known gaps (explicit `unavailable`) |
|---|---|---|---|
| **Views and reach** | Non-brand organic clicks, AI answer presence, YouTube public views, X post impressions, email opens/clicks | Configured sources such as GSC, GA4, Ahrefs, HubSpot reporting, YouTube Data API, X API, and HubSpot email stats | Any profile or property without verified analytics read access, including publish-only integrations |
| **Qualified leads** | Applicable outcomes such as sales-eligible organic organization signups, verified product signups meeting the configured qualification criteria, verified orders and template leads, and AIO referral signups | Configured Metabase reporting cards, HubSpot workspace signups (`product_signup_quality.py`), `record_business_outcome.py` | Flag signups without a verified acquisition source, including uncookied installations, and report missing qualified-signup attribution by property |
| **Social followers** | Net follower/subscriber gain by profile | X API and YouTube Data API for configured profiles, where applicable | Follower feeds without verified read access require sanctioned API access or verified manual snapshots |

### Stream health score (0 to 100, evidence-backed)

- **Outcome impact (40):** verified movement on views, qualified leads, or followers relative to baseline and comparison group. Unmeasured streams cap at 20 until measurement closes.
- **Execution health (25):** on-schedule delivery verified at the end asset, zero unresolved failure streaks, zero silent skips.
- **Measurement and attribution coverage (20):** live automated read of primary goal and guardrails without manual spreadsheets.
- **System and learning velocity (15):** adherence to voice/writing-system/taste/SEO/video gates plus active bounded experiments that update behavior.

Weights start as above. After 8 weeks of verified measurement rows, reweight toward the leading indicators that best predict qualified leads two weeks later and log the change in `state/learning-log.jsonl`.

---

## Layer 4: Learned rules (dated, sourced, scoped)

Format: `- YYYY-MM-DD | rule | scope | source`. Never delete silently; strike through retired rules with date and reason.

- Respect any owner-designated restrictions on launch videos. Obtain the owner's approval before changing published videos or metadata.
- Follow the owner's tracking policy for social posts, replies, comments, and profile bios across properties and agencies. Leave UTM parameters off until the owner enables them.
- If an agency also publishes on X, check the shared calendar before scheduling internal posts and avoid overlapping publishing windows.
- Give specialist agencies relevant context, product news, scheduling conflicts, and approved performance data. Leave creative execution to the specialists and flag missed commitments or violations of the owner's brand rules.
- When personal-brand drafting is enabled, use the owner's voice profile with `voice_lab.py voice`, a named writing system from `writing-systems/registry.json`, and `voice_lab.py slop` PASS. Obtain the owner's approval before publishing.
- If you use HubSpot, never schedule a marketing email via API `PATCH publishDate` + `/publish`. The publish action may send immediately. Require owner approval for sends, restrict send-now operations to approved windows in the owner's time zone, verify every send slot in the HubSpot UI, and respect bounce-tier step-backs.
- Synthesize findings across all streams and bring the owner at most one actionable recommendation through `push_gate.py`. Omit raw spreadsheet and job status rows.
- Prioritize repairing a broken producer or missing attribution path over launching another unmeasured content stream.
- Verify live end-asset delivery before classifying an advisory nonzero exit (such as exit 3) as a publish failure; separate publish delivery from measurement-ledger failure so repair targets the real bottleneck. | SEO and blog refresh streams | delivery verification rule for successful HTTP responses followed by measurement errors, including ledger read limits
- Never escalate agent-owned local repairs, snoozed tasks, or commands whose preconditions fail live verification as a human approval ask; route internal plumbing gaps to agent repair and reserve the owner pushes for decisions only they can make. | move ranking and daily reporting | publication tracking prerequisites, task deferral checks and CLAUDE.md do-it-first-then-report
- Honor the canonical automation off-registry (x_System/Assistant/always-on/off.json) per host before counting an unloaded plist as a broken stream, while failing closed on any unlisted unloaded plist so real stoppages are never hidden. | cross-host stream discovery | host-specific automation registry for paused, completed or migrated jobs and CLAUDE.md no-automation-turns-itself-off
- Increment a stream's failure_streak only when a new execution window or fresh run record actually occurred; hold the prior failure count (with ok=false) on idle days for weekly or monthly schedules so one failure is not inflated into a multi-run streak. | failure-streak tracking and repair triage | schedule-aware failure accounting for weekly and monthly jobs

---

## Daily run (8:45 AM, LaunchAgent `com.harness.content-admin-daily`)

`scripts/run_daily.sh` runs deterministic collection, control-loop auditing, and golden checks BEFORE the model starts so no run can skip or narrow them.

### Step 0: Learn first (before any sweep or move)
1. Read `state/moves.jsonl`, `state/experiments.jsonl`, `state/learning-log.jsonl`, and every new message in the owner's channel since the last run.
2. Check live assets for every prior `suggested` move: mark `used`, `ignored`, `corrected`, `won`, `lost`, or `inconclusive` with evidence links.
3. For any experiment whose `review_date <= today`, measure against its baseline and comparison group, verify `window_complete`, `min_sample_size`, and `confound_check`, and append a measurement row.
4. When a lesson holds across two independent runs or the owner gives a direct correction, formulate it at the principle level (`thinking/principle-first`) and write it into Layer 2, 3, or 4 with date and source. Never edit Layer 1 directly.
5. Run `python3 scripts/golden_check.py` and `python3 scripts/test_content_admin_golden.py`. Keep the edit only if 100% pass; otherwise revert and log why in `state/learning-log.jsonl`.

### Step 1: Review deterministic discovery and repair loop
1. Inspect `state/runs/<today>/snapshot.json` and `state/runs/<today>/control-loop.json` produced by `collect_streams.py` and `control_loop.py`.
2. Confirm coverage: LaunchAgents on every configured computer (retain known streams if a host is unreachable and never assume it is offline), all website properties, content idea store, analytics registry, agency register, SEO control loop, video registry, writing systems, and email state.
3. Complete safe, reversible local repairs first (refresh stale derived views, verify queue handoffs, log alerts for any stream with `failure_streak >= 2` and send them only through an owner-approved error channel). Never touch live pages, external sends, or spend.
4. Inspect every detected cross-stream clash (schedule overlap, OOO owner, bounce step-back, tracker drift, unloaded job).

### Step 2: Design or advance bounded experiments
1. Ensure every active experiment satisfies `content-control-loop/v1` (zero `contract_gaps`, zero silent `measurement_debt`).
2. Propose at most one new bounded experiment per run when a clear high-leverage hypothesis exists for views, qualified leads, or social followers, backed by real evidence and a cross-goal guardrail.

### Step 3: Premise check and rank the #1 human move
1. Verify `state/runs/<today>/premises.json` via `python3 x_System/Scripts/premise_gate.py check state/runs/<today>/premises.json`. Drop any move with an unchecked or failing premise.
2. Check what already happened right before posting (`prior_context_check.py --propose` and thread re-read) so no handled or recently waved-off item resurfaces.
3. Rank surviving candidates by stakes, repair-before-create, expected goal lift (views, qualified leads, followers), and urgency. Select only the #1 winner.

### Step 4: Refresh dashboard, post one push (or stay quiet), commit
1. If the private dashboard (`content-admin-dashboard`) is configured, run `python3 scripts/render_page.py` whenever stream counts, failures, experiments, or recommendations change. Deploy via owner-pages `./deploy.sh` only with the owner's approval and verify HTTP 200.
2. If the owner has a concrete action or decision today, write one crisp human push to `state/runs/<today>/push-draft.txt` and deliver it only if the owner has enabled notifications, using `python3 x_System/Scripts/push_gate.py post --job content-admin-daily --channel <approved-channel-id> --file ... --action-key ...`. Verify the posted message by exact message ID. If nothing needs them today, post nothing.
3. Record the move in `state/moves.jsonl`, update `Efforts/Tasks/Jobs/Job - content-admin-daily.md`, append a brief entry under `## [content-admin-daily] h:mm AM/PM - <title>` in today's daily log, and commit/push only this skill's scoped files.

### Weekly rollup (Mondays)
Include one portfolio scorecard update on the private dashboard: top and weakest streams across views, qualified leads, and followers; agency content ROI alignment; experiment wins/losses; analytics blind-spot closure progress; and "What I learned this week" in three lines, with an independent regression audit of any newly added learned rules.

---

## Files

- `SKILL.md`: four-layer learning playbook (this file).
- `reference/streams-map.md`: full cross-property, cross-host, agency, email, video, and social inventory.
- `scripts/collect_streams.py`: dynamic discovery across configured computers, live state collection, and clash detection.
- `scripts/control_loop.py`: self-healing failure-streak tracker, experiment-contract auditor, premise builder, move ranker, and push drafter.
- `scripts/golden_check.py`: deterministic replay of `state/golden_set.json` against `SKILL.md`.
- `scripts/test_content_admin_golden.py`: full golden unit-test suite covering true positives, failures, unavailable metrics, confounds, anti-repeat, premise/push gates, and discovery retention.
- `scripts/render_page.py`: builds the optional private dashboard (`content-admin-dashboard`) for owner-pages.
- `scripts/run_daily.sh`: deterministic-first LaunchAgent wrapper calling `run-cron.sh content-admin-daily`.
- `state/stream_registry.json`: canonical retained stream inventory across configured computers, websites, agencies, and social profiles.
- `state/source-health.json`: persistent failure streak log per stream and collector source.
- `state/moves.jsonl`: move history with immutable `action_fingerprint`, lifecycle status, and premise evidence.
- `state/experiments.jsonl`: bounded content experiments (`content-control-loop/v1`) and causal measurements.
- `state/learning-log.jsonl`: every learned rule candidate, golden test result, and keep/revert record.
- `state/golden_set.json`: real-case invariant assertions protecting `SKILL.md`.

## Related

- `x_System/Skills/thinking/proactive-skill-design/SKILL.md`
- `x_System/Skills/marketing/agency-admin/SKILL.md`
- `x_System/Skills/marketing/seo/daily-agent/SKILL.md`
- `x_System/Skills/automations/launch-ticker/SKILL.md`
- `x_System/Skills/personal/daily-content-driver/SKILL.md`
- `x_System/Skills/content/SKILL.md`
- `x_System/Skills/content/cadence/SKILL.md`
- `x_System/Skills/content/track-performance/SKILL.md`
- `x_System/Skills/marketing/websites/site-b/email/SKILL.md`
- `x_System/Skills/marketing/websites/site-c/daily-publish/SKILL.md`
- `x_System/Skills/marketing/create/video/SKILL.md`
- `x_System/Skills/marketing/create/writing-systems/SKILL.md`
- `x_System/Skills/marketing/voice-lab/SKILL.md`
- `Efforts/YourProduct/Strategy/Active Agent Routine Audit.md`
- `Efforts/Tasks/Jobs/Job - content-admin-daily.md`

[[Work]]
