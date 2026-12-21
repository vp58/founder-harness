# Founder Harness Agent Workflow Catalog (15 Open-Source Specs)

Each file below is a portable, anonymized Markdown workflow specification (`SKILL.md`) designed to pair with your local coding CLI (Claude Code, Codex, Gemini CLI, or Ollama) and the Python safety modules in `founder_harness/`.

Inspect the catalog and run the offline synthetic simulation (zero API keys required):

```bash
python3 -m founder_harness agents
python3 -m founder_harness fleet --demo
```

> Note: These 15 files are workflow specifications, not an autonomous cloud daemon. The Python runtime in v0.2.0 enforces compiled rules, SHA-256 approvals, cross-channel context sweeps, and fail-closed CLI routing; wiring connectors and cron schedules for each workflow is documented in [adapters/README.md](../adapters/README.md).

## Pack 1: Revenue & Pipeline (`find-revenue`)

Win editorial AI-search placements, grow partner channels, and run disciplined paid-acquisition reviews.

| Workflow | Suggested Cadence | Summary | Spec |
|---|---|---|---|
| **Editorial & AI Search Outreach** (`backlink-aio-outreach`) | Daily (morning) | Workflow spec for tracking high-authority editorial roundups cited by AI answer engines and drafting value-first inclusion pitches. | [SKILL.md](./revenue-and-deals/backlink-aio-outreach/SKILL.md) |
| **Business Development & Partnerships Pulse** (`bizdev-pulse`) | Weekdays | Weekday people-first partnership workflow that ranks high-leverage distribution partners, maps warm paths, and stages tailored outreach drafts. | [SKILL.md](./revenue-and-deals/bizdev-pulse/SKILL.md) |
| **Paid Ads Optimizer** (`paid-ads-optimizer`) | Daily (morning) | Daily performance-marketing workflow measuring cost per qualified signup with deterministic KEEP, KILL, WAIT, and RAISE recommendations. | [SKILL.md](./revenue-and-deals/paid-ads-optimizer/SKILL.md) |

## Pack 2: Growth & Distribution (`get-famous`)

Compound founder distribution across social, SEO/AI search, owned publishing queues, and speaking stages.

| Workflow | Suggested Cadence | Summary | Spec |
|---|---|---|---|
| **Daily Content Driver** (`daily-content-driver`) | Daily (morning) | Founder distribution workflow that mines daily build logs, wins, and transcripts into voice-matched social drafts with anti-slop review. | [SKILL.md](./growth-and-fame/daily-content-driver/SKILL.md) |
| **Daily SEO & AI Search Agent** (`seo-aeo-agent`) | Daily (morning) | Tracks Search Console, rankings, algorithm updates, and AI citation share, queuing high-intent page refreshes into staged CMS drafts. | [SKILL.md](./growth-and-fame/seo-aeo-agent/SKILL.md) |
| **Content Admin Command Center** (`content-admin`) | Daily (morning) | Portfolio workflow across blog, newsletter, social, YouTube, and case-study queues that verifies live publishes and prepares one daily unblock. | [SKILL.md](./growth-and-fame/content-admin/SKILL.md) |
| **Speaking & Podcast Scout** (`speaking-podcast-scout`) | Daily (morning) | Distribution scout discovering buyer conferences, open CFPs, and podcasts, checking calendar conflicts and staging tailored pitch drafts. | [SKILL.md](./growth-and-fame/speaking-podcast-scout/SKILL.md) |

## Pack 3: Founder Performance (`founder-performance`)

Maintain executive focus, weekly accountability, sustainable energy (local-model recommended), and team/network strength.

| Workflow | Suggested Cadence | Summary | Spec |
|---|---|---|---|
| **Executive Coach** (`executive-coach`) | Daily + Weekly | CEO performance workflow comparing actual calendar, messages, and open tasks against quarterly goals to expose bottlenecks in three bullets. | [SKILL.md](./founder-performance/executive-coach/SKILL.md) |
| **Accountability Coach** (`accountability-coach`) | Weekly | Weekly founder alignment audit scoring last week's stated commitments against real calendar and completion logs to lock 1 to 3 weekly moves. | [SKILL.md](./founder-performance/accountability-coach/SKILL.md) |
| **Wellness & Peak Energy Agent (Local-Model Recommended)** (`wellness-agent`) | Daily (morning) | Local-first founder stamina workflow tracking sleep, workouts, nutrition, and recovery so high-output sprints stay sustainable. | [SKILL.md](./founder-performance/wellness-agent/SKILL.md) |
| **Team Leadership & Network Coach** (`team-spark-coach`) | Weekdays | Weekday leadership and relationship workflow surfacing one specific teammate win to recognize plus key advisors or peers overdue for a check-in. | [SKILL.md](./founder-performance/team-spark-coach/SKILL.md) |

## Pack 4: Operations & Leverage (`overnight-ops`)

Stage overnight research drafts, verify stalled tasks against live state, audit vendor retainers, and run a crisp daily briefing rhythm.

| Workflow | Suggested Cadence | Summary | Spec |
|---|---|---|---|
| **Overnight Asset Factory** (`overnight-asset-factory`) | Nightly | Nightly workflow that scans active projects and blockers after hours to stage finished local research deliverables for your morning review. | [SKILL.md](./operations-and-leverage/overnight-asset-factory/SKILL.md) |
| **Autonomous Task Governor** (`task-governor`) | Hourly (active window) | Picks the highest-leverage stalled task, verifies live ground truth across email, chat, and CRM, completes safe read-only prep, and stages one decision. | [SKILL.md](./operations-and-leverage/task-governor/SKILL.md) |
| **Agency & Vendor Admin** (`agency-vendor-admin`) | Daily (morning) | Tracks active agencies, contractors, and retainers against live deliverables and renewal notice windows, staging accountability nudges before cash burns. | [SKILL.md](./operations-and-leverage/agency-vendor-admin/SKILL.md) |
| **Morning Pulse & Executive Rhythm** (`morning-pulse-brief`) | Daily (3 beats) | Three-beat read-only daily briefing (morning pulse, midday check, evening recap) combining calendar, calls, pipeline, and top three founder decisions. | [SKILL.md](./operations-and-leverage/morning-pulse-brief/SKILL.md) |

## Adding Workflows Safely

Before contributing or publishing any new anonymized workflow spec, run the built-in privacy scanner (`python3 scripts/leak_audit.py .`) plus Gitleaks and TruffleHog, and verify zero private company names, real deal numbers, or unverified claims remain. See [CONTRIBUTING.md](../CONTRIBUTING.md).
