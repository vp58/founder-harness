# Founder Harness

### 15 Open-Source Founder Agent Workflows + Code-Enforced Safety Engine

**Run a disciplined founder operating system across deals, growth, coaching, and operations with your existing local coding CLI (Claude Code, Codex, Gemini CLI, or local Ollama), backed by Python-enforced approval gates, pre-send context sweeps, and a fail-closed CLI router.**

> Independent open-source project (MIT). Not affiliated with Harness Inc.

---

## What ships in v0.2.0 (honest scope)

This repository contains two clean, inspectable layers with zero third-party dependencies:

1. **Runnable Python safety engine (`founder_harness/`):**
   - `rules_compiler.py`: compiles one `rules.yaml` into `CLAUDE.md`, `AGENTS.md`, and drift-checked task modules.
   - `approval_gate.py`: SHA-256 payload-pinned human approval cards with post-approval tamper detection and replay blocking.
   - `context_sweep.py`: multi-source pre-send checks catching already-replied threads, departed contacts, and prompt-injection patterns.
   - `router.py`: local CLI routing with a fail-closed consumption guard that strips metered API keys and halts at allowance caps.
   - `skill_resolver.py`: two-pass entity and action matching across `skills/` and `agents/`.
   - `checkpoint.py`: hash-verified, read-only (`chmod 0444`) step checkpoints with input invalidation and hard retry caps.
   - `demo.py`: offline 60-second safety walkthrough and 12-trap operational failure benchmark (`bench`).
2. **15 portable founder workflow specifications (`agents/`, plus 5 core safety skills in `skills/`):**
   - Anonymized `SKILL.md` playbooks extracted from the author's daily operating setup (394 custom skills, 177 local scheduled routines, and 238 compiled rules in private production).
   - **Important:** v0.2.0 does not ship a hosted daemon or live connector runtime for the 15 workflows yet. Pair them with Claude Code, Codex, Gemini CLI, or Ollama using the Python safety modules and [adapters/README.md](adapters/README.md).

---

## Try it offline in 30 seconds (zero API keys required)

Requires Python 3.10+. Zero third-party packages required.

```bash
git clone https://github.com/vp58/founder-harness.git
cd founder-harness

# 1. Inspect local workspace status (honest non-demo view)
python3 -m founder_harness fleet

# 2. Run the offline synthetic overnight simulation (exercises real ApprovalGate, ContextSweep, and Router code)
python3 -m founder_harness fleet --demo

# 3. Browse all 15 open-source founder workflow specs
python3 -m founder_harness agents

# 4. Run the 60-second safety walkthrough, 12-trap benchmark, and Level 6 checkpoint-freeze demo
python3 -m founder_harness demo
python3 -m founder_harness bench
python3 -m founder_harness checkpoint --demo
```

---

## Agent Workflow Catalog (`agents/`, 15 Open-Source Specs)

Every workflow spec distinguishes what `founder_harness/` enforces in Python today from workflow-level rules you configure in your connectors and prompts.

### Pack 1: Revenue & Pipeline (`find-revenue`)
| Workflow | Suggested Cadence | Summary | Spec |
|---|---|---|---|
| **Editorial & AI Search Outreach** (`backlink-aio-outreach`) | Daily (morning) | Tracks editorial guides cited by AI search engines and stages value-first inclusion drafts | [SKILL.md](agents/revenue-and-deals/backlink-aio-outreach/SKILL.md) |
| **Business Dev & Partnerships Pulse** (`bizdev-pulse`) | Weekdays | Ranks named channel partners, reconciles CRM state, and stages tailored outreach drafts | [SKILL.md](agents/revenue-and-deals/bizdev-pulse/SKILL.md) |
| **Paid Ads Optimizer** (`paid-ads-optimizer`) | Daily (morning) | Reviews cost per qualified signup with read-only KEEP / KILL / WAIT / RAISE calls | [SKILL.md](agents/revenue-and-deals/paid-ads-optimizer/SKILL.md) |

### Pack 2: Growth & Distribution (`get-famous`)
| Workflow | Suggested Cadence | Summary | Spec |
|---|---|---|---|
| **Daily Content Driver** (`daily-content-driver`) | Daily (morning) | Mines ship logs and wins into voice-matched social drafts with anti-slop review | [SKILL.md](agents/growth-and-fame/daily-content-driver/SKILL.md) |
| **Daily SEO & AI Search Agent** (`seo-aeo-agent`) | Daily (morning) | Monitors Search Console, rankings, and AI citations; queues striking-distance refreshes | [SKILL.md](agents/growth-and-fame/seo-aeo-agent/SKILL.md) |
| **Content Admin Command Center** (`content-admin`) | Daily (morning) | Audits live publishing queues across blog, social, YouTube, and newsletters | [SKILL.md](agents/growth-and-fame/content-admin/SKILL.md) |
| **Speaking & Podcast Scout** (`speaking-podcast-scout`) | Daily (morning) | Discovers buyer conferences, CFPs, and podcasts; checks calendar and stages pitches | [SKILL.md](agents/growth-and-fame/speaking-podcast-scout/SKILL.md) |

### Pack 3: Founder Performance (`founder-performance`)
| Workflow | Suggested Cadence | Summary | Spec |
|---|---|---|---|
| **Executive Coach** (`executive-coach`) | Daily + Weekly | Compares actual calendar and tasks against quarterly goals to expose bottlenecks | [SKILL.md](agents/founder-performance/executive-coach/SKILL.md) |
| **Accountability Coach** (`accountability-coach`) | Weekly | Fact-checks last week's stated priorities against real logs and locks 1 to 3 moves | [SKILL.md](agents/founder-performance/accountability-coach/SKILL.md) |
| **Wellness & Peak Energy Agent** (`wellness-agent`) | Daily (morning) | Local-model (Ollama) recommended founder energy, sleep, workout, and recovery log | [SKILL.md](agents/founder-performance/wellness-agent/SKILL.md) |
| **Team Leadership & Network Coach** (`team-spark-coach`) | Weekdays | Surfaces 1 real teammate win to recognize plus advisors/peers overdue for a check-in | [SKILL.md](agents/founder-performance/team-spark-coach/SKILL.md) |

### Pack 4: Operations & Leverage (`overnight-ops`)
| Workflow | Suggested Cadence | Summary | Spec |
|---|---|---|---|
| **Overnight Asset Factory** (`overnight-asset-factory`) | Nightly | Produces up to 3 read-only local research drafts waiting for morning review | [SKILL.md](agents/operations-and-leverage/overnight-asset-factory/SKILL.md) |
| **Autonomous Task Governor** (`task-governor`) | Hourly (active window) | Live-verifies stalled tasks across tools, finishes safe prep, and queues 1 decision | [SKILL.md](agents/operations-and-leverage/task-governor/SKILL.md) |
| **Agency & Vendor Admin** (`agency-vendor-admin`) | Daily (morning) | Audits paid agencies and retainers against shipped deliverables and opt-out dates | [SKILL.md](agents/operations-and-leverage/agency-vendor-admin/SKILL.md) |
| **Morning Pulse & Executive Rhythm** (`morning-pulse-brief`) | Daily (3 beats) | Three-beat read-only daily brief covering pipeline, meetings, and top 3 decisions | [SKILL.md](agents/operations-and-leverage/morning-pulse-brief/SKILL.md) |

Plus **5 core safety skills** in [`skills/`](skills/) (`inbox-triage`, `meeting-prep`, `pre-send-check`, `rule-authoring`, `task-liveness`).

---

## How it relates to OpenClaw and Hermes Agent

Founder Harness is designed to complement full agent runtimes rather than replace them:

| Project | Primary Focus | How Founder Harness Fits |
|---|---|---|
| **[OpenClaw](https://github.com/openclaw/openclaw)** | Multi-channel personal assistant gateway and plugin ecosystem | Pair Founder Harness `ApprovalGate` + `ContextSweep` as an outbound safety layer and reuse the 15 founder workflow specs |
| **[Hermes Agent](https://github.com/NousResearch/hermes-agent)** | Self-improving autonomous agent runtime by Nous Research | Use `rules_compiler.py` (`rules.yaml` drift checks) and SHA-pinned approvals alongside autonomous execution |
| **Founder Harness** | Founder-specific operating workflows + code-enforced outbound/spend guardrails | Lightweight Python safety toolkit and MIT workflow catalog with zero runtime lock-in |

See [docs/architecture.md](docs/architecture.md) and [adapters/README.md](adapters/README.md) for architecture details and GBrain MCP bridging.

---

## Verify everything locally

```bash
# Run the full unit test suite
python3 -m unittest discover -s tests -v

# Run the hardened zero-leak privacy and secret scanner (redacted logs, symlink-blocked)
python3 scripts/leak_audit.py .

# Compile example rules and verify zero drift
python3 -m founder_harness compile --config config/rules.example.yaml --out .harness-build
python3 -m founder_harness compile --config config/rules.example.yaml --out .harness-build --check
```

## Contributing & Security

- Contributions welcome! See [CONTRIBUTING.md](CONTRIBUTING.md).
- Security disclosures: see [SECURITY.md](SECURITY.md).

## About, Disclosure & License

MIT License. Created by [Vinay Patankar](https://abstract-living.com/).

**Affiliation disclosure:** I also co-founded [Dash](https://dashpup.ai/), a commercial hosted AI teammate for teams across Slack, Microsoft Teams, and email. Founder Harness is my independent MIT-licensed open-source project for solo self-hosted founder workflows. Founder Harness is not affiliated with Harness Inc.
