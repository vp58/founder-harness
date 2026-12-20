# Architecture: Why Code Floors Beat Prompt Wishes

Prompt instructions degrade under long context, conflicting tool outputs, and untrusted inbound text. Founder Harness separates **policy authoring** (`rules.yaml`) from **mechanical enforcement** (Python guards).

## 1. Compiled Constitution (`rules_compiler.py`)

- One single `rules.yaml` defines core P0 rules and task-scoped modules.
- Every rule must carry a non-empty `invariant` explaining what is at stake.
- `founder-harness compile` writes compact `CLAUDE.md` / `AGENTS.md` files plus `rules/<module>.md` and `rules/index.json`.
- `founder-harness compile --check` catches manual prompt drift in CI.

## 2. Multi-Source Pre-Send Context Sweep (`context_sweep.py`)

Before an outbound draft can even be staged for human approval:

1. Inbound third-party text is screened for prompt injection patterns.
2. Draft text is screened for unapproved purchase or contract commitments.
3. All connected `ContextSource` adapters (inbox, chat, CRM, memory) are searched.
4. Any core-source failure **fails closed** instead of silently approving a blind send.

## 3. Cryptographic One-Tap Approval Gate (`approval_gate.py`)

1. `ApprovalGate.stage(draft)` serializes `(channel, recipients, subject, body, spend_usd)` canonically and computes its SHA-256 fingerprint.
2. `ApprovalGate.approve(sha, approver)` records explicit human approval against that exact hash.
3. `ApprovalGate.execute(draft, approved_sha, sender, verifier)` re-hashes the live draft bytes. If even one character changed after approval, execution raises `GateBlockedError`.
4. After sending, `verifier(delivery)` checks the real destination receipt (for example, confirming a `SENT` label rather than `DRAFT`) before marking the record `executed`.

## 4. Local-CLI Router and Consumption Guard (`router.py`)

- Selects an eligible local CLI runner (Claude Code, Codex, Gemini CLI, Ollama) respecting cooldown windows and usage caps.
- Strips metered API environment variables (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`, etc.) and fails closed when all subscription runners hit their ceiling rather than silently incurring metered API bills.
