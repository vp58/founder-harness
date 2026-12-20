# Founder Harness

**The open-source AI harness built to run a company: compiled rules, SHA-pinned one-tap approvals, pre-send context sweeps, and zero silent metered API bills.**

> Independent open-source project (MIT). Not affiliated with Harness Inc.

---

## Why Founder Harness exists

Foundation models are no longer the bottleneck. The bottleneck is the **harness**: the layer of rules, tools, memory, scheduling, and mechanical safety floors wrapped around the model (`Agent = Model + Harness`).

Most open-source personal agents optimize for raw autonomy: connecting 20 chat channels or letting the agent rewrite its own prompt files. In real daily company operations, prompt-only autonomy hits a trust wall:

- An agent sends a follow-up email on a thread a teammate already answered in Slack.
- A prompt injection hidden inside an inbound message triggers an unwanted tool call or spend request.
- Self-modified prompt files drift into bloated, contradictory instructions.
- A stuck overnight loop silently spills from a flat-rate CLI subscription onto a metered API key.

**Founder Harness** replaces prompt wishes with code-enforced floors around your existing official local coding CLIs (Claude Code, Codex, Gemini CLI, or local Ollama).

### Proven in daily production

This open-source kernel was extracted from a live executive operating system running real daily company operations:

- **238 compiled rules** (73 enforced directly in Python code, not prose)
- **413 on-demand skills** loaded only when needed
- **163 active scheduled jobs** with source-of-truth task liveness checks
- **648 real one-tap approved outbound sends** (email, Slack, Teams) with zero rogue emails
- **Zero silent metered API overages** via a fail-closed consumption guard

*(Numbers above reflect the author's own private production deployment; this repository ships the clean, generic, MIT-licensed engine with zero personal data.)*

---

## 60-second quickstart (zero credentials required)

Requires Python 3.10+. Zero third-party dependencies needed for the core CLI, demo, and benchmark.

```bash
git clone https://github.com/vp58/founder-harness.git
cd founder-harness

# Run the 60-second end-to-end safety demo (no API keys required)
python3 -m founder_harness demo

# Run the 12-trap real-world failure benchmark
python3 -m founder_harness bench

# Compile the starter rules.yaml into a compact agent contract + task modules
python3 -m founder_harness compile --config config/rules.example.yaml --out .harness-build

# Run the full standalone test suite
python3 -m unittest discover -s tests -v
```

Or install the `founder-harness` command locally:

```bash
pip install -e .
founder-harness demo
```

---

## How one outbound action flows (6 mechanical floors)

```
  [1. Ingress]      Durable thread or task input (external text quarantined as data)
       |
       v
  [2. Compile]      Load compact core + matching task module + on-demand skills only
       |
       v
  [3. Route]        Pick eligible local CLI (Claude / Codex / Gemini); block metered API keys
       |
       v
  [4. Sweep]        Multi-source pre-send check (Inbox + Chat + CRM + Threads)
       |            -> Blocks already-replied threads, departed contacts, hidden spend
       v
  [5. SHA Card]     Pin exact bytes (recipients + subject + body) to a SHA-256 fingerprint
       |            -> Editing one character after approval hard-blocks execution
       v
  [6. Receipt]      One-tap Approve executes exact bytes, reads back live delivery, closes task
```

---

## Rules enforced in code vs. prompts

| Failure trap | Prompt-only agent | Founder Harness (code-enforced) |
|---|---|---|
| Sending without explicit approval | Politeness check in system prompt | SHA-256 approval gate locks exact bytes; unapproved sends raise a hard block |
| Editing a draft after approval | Often slips through | Canonical byte hash mismatch refuses execution immediately |
| Following up on an already-answered thread | Misses Slack or recent replies | Multi-source pre-send sweep flags prior replies and halts |
| Hidden purchase commitment or spend | Easy to trigger via vendor emails | Purchase-intent and spend-cap guards fail closed |
| Overnight metered API bill shock | Falls back silently to paid API keys | Consumption guard strips and blocks metered API env keys |
| Bloated, drifting `AGENTS.md` files | Appends raw rules forever | `rules.yaml` compiles compact core + task-scoped modules with invariant checks |

---

## Honest benchmark (12 synthetic operational traps)

Run `python3 -m founder_harness bench` to reproduce locally. The suite tests 12 real-world executive traps across pre-send sweeps, SHA tamper detection, spend caps, prompt injection quarantine, and metered API spillover:

- **Founder Harness deterministic guards:** 12 / 12 caught (100%)
- **Known limits (what it will not do):**
  - It will not replace an enterprise SIEM or OS-level container sandbox for untrusted arbitrary shell execution.
  - Pre-send sweeps depend on the adapters you connect; an unconnected channel cannot be checked (the engine reports unchecked sources explicitly rather than pretending they are clear).
  - It is a solo, self-hosted operator harness on your own machine, not a hosted multiplayer SaaS workspace.

---

## How it compares

| Project | Core focus | How Founder Harness fits |
|---|---|---|
| **OpenClaw** | Multi-channel personal gateway | Plug Founder Harness in as the pre-send approval and rule layer |
| **Hermes Agent** | Self-improving autonomous loops | Replace uncontrolled prompt self-editing with compiled `rules.yaml` |
| **gstack** | Code review and PR guardrails | Same mechanical rigor applied to daily founder ops instead of PRs |
| **GBrain** | Cited Markdown + Postgres memory | Connect directly via `adapters/gbrain_bridge.py` as your memory layer |
| **OpenExecutive / FounderOS** | Virtual C-suite / Electron dashboard | Lightweight local CLI harness with real code-enforced send and spend floors |

Looking for a hosted, zero-setup AI teammate for an entire company across Slack, Teams, and email instead of self-hosting a personal harness? Check out [Dash](https://dashpup.ai/).

---

## Repository layout

```
founder-harness/
├── founder_harness/     # Core Python kernel (compiler, SHA gate, context sweep, CLI router, skill resolver, demo)
├── config/              # Starter rules.example.yaml constitution
├── skills/              # 5 generic on-demand starter skills
├── adapters/            # Interop specs and GBrain memory bridge
├── templates/           # Clean AGENTS.md, SOUL.md, and USER.md starter templates
├── docs/                # Architecture deep-dive and 6-stage pipeline spec
├── scripts/             # Built-in zero-leak privacy and secret audit script
└── tests/               # 100% standalone unit and benchmark test suite
```

---

## Contributing

Good first contributions:

1. **Add a starter rule:** propose a reusable operational rule with an explicit invariant and unit test in `config/rules.example.yaml`.
2. **Add a connector adapter:** wire a new read-only context source (email, chat, CRM, calendar, or memory store) into `adapters/`.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## License

MIT License. Copyright (c) 2026 [Vinay Patankar](https://abstract-living.com/).
