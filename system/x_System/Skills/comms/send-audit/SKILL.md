---
name: send-audit
description: Multi-pass outbound send audit. Verifies hooks, enforced wrappers, and QA gates are active and not bypassed.
user-invocable: true
allowed-tools: Read, Bash, Grep
version: 1.0
last_updated: 2026-03-04
exportable: true
---

# Send Audit Skill

Run this when validating outbound safety controls after any incident.

## Audit Phases

1. **Gate audit**
   - Confirm `send_with_gate.py` requires:
     - `--approved-draft-sha`
     - `--qa-level triple`
   - Confirm email QA script exists and is executable.

2. **Hook audit**
   - Confirm `.claude/hooks/security-validator.sh` blocks:
     - direct Gmail send API calls via curl/wget
     - `send_with_gate.py` calls missing required flags

3. **Behavior audit**
   - Negative test: run QA on known bad draft and ensure `pass: false`.
   - Positive test: run QA on known good draft and ensure `pass: true`.
   - Dry run send wrapper with `--dry-run` and verify gate outputs are present.

## Minimum Commands

```bash
rg -n "approved-draft-sha|qa-level|dry-run|email_qa_gate" x_System/Skills/utilities/api/gmail-api/scripts/send_with_gate.py -S
rg -n "gmail\\.googleapis\\.com|send_with_gate\\.py.*approved-draft-sha|qa-level" .claude/hooks/security-validator.sh -S
```

## Completion Criteria

Do not report complete until all three phases pass and outputs are captured.

[[Work]]
