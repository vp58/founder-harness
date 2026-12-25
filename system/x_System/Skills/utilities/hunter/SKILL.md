---
name: hunter
description: Pointer to the canonical Hunter.io API skill (utilities/api/hunter-api). Keeps the email-hygiene rules for using Hunter output in research and outreach.
user-invocable: false
allowed-tools: Read, Bash
version: 2.0
last_updated: 2026-09-23
exportable: true
---

# Hunter (pointer)

The full Hunter.io v2 API catalogue, credit costs, rate limits, plan facts, helper script and YourProduct plays live in `x_System/Skills/utilities/api/hunter-api/SKILL.md`. Read that first for any Hunter call.

Helper: `python3 x_System/Skills/utilities/api/hunter-api/scripts/hunter_api.py account` (Keychain `hunter-api-key` via `get-secret.sh`, no prompts, never prints the key).

## When to reach for Hunter

- a research workflow needs a work email for a person (Email Finder, 1 search credit when found)
- you need to confirm a company's email pattern or verify a specific address (Domain Search, Email Verifier; verification credits are plentiful, search credits are scarce)
- Apollo is missing, incomplete, or uncertain on email data
- you want free lookalike companies for a known good account (Discover `similar_to`)

## Output hygiene rules (unchanged)

1. Confirm the official company domain first (`/domain-finder` is free).
2. Record every Hunter result as one of: verified, likely pattern-based, not found.
3. Never present a guessed or inferred email as verified.
4. Never let Hunter override a clearly verified user-provided email.
5. If Hunter conflicts with Apollo, keep both findings and mark the conflict.
6. Only store work emails that are verified or clearly labelled likely or unverified.
7. A 451 `claimed_email` means drop the person everywhere, no retry, no storage.

[[Work]]
