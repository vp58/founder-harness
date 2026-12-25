---
name: email-qa
description: Triple-pass outbound email QA gate. Validates content quality, policy compliance, and MIME transport integrity before send.
user-invocable: true
allowed-tools: Read, Bash
version: 1.2
last_updated: 2026-12-22
exportable: true
---

# Email QA Skill

Use this skill whenever an outbound email draft is about to be sent.

## Objective

Prevent malformed or junk outbound emails, including:
- file path sent as body (for example `/tmp/file.txt`)
- unresolved placeholders
- missing signoff/signature
- MIME corruption artifacts

## Required QA Systems

Run all three checks:
1. static content QA
2. policy compliance QA
3. transport roundtrip QA

All three are executed by:
`x_System/Skills/comms/outbound-consistency/scripts/email_qa_gate.py`

Then run semantic QA:
`x_System/Skills/comms/outbound-consistency/scripts/semantic_email_qa_gate.py`

## Command

```bash
python3 x_System/Skills/comms/outbound-consistency/scripts/email_qa_gate.py \
  --to "recipient@example.com" \
  --subject "Subject" \
  --body "Body" \
  --from-account "you@company.example" \
  --qa-level triple
```

## Pass/Fail Rule

- If `pass: false`, do not send.
- Fix all `blocking_findings`, then rerun.
- Warnings can be reviewed but do not auto-block unless promoted by policy.

## HubSpot marketing email sign-off layout

For letter-style HubSpot marketing emails:

- Keep the sign-off at the bottom of the body, directly above the call-to-action box. Never place it under the button.
- Use the normal 12px paragraph gap above the sign-off. Do not stack a body paragraph bottom margin with a sign-off section top padding and accidentally create a 24px gap.
- Put a closing such as `Warmly,` or `Happy new year,` on its own line, then use a 12px gap before the sender name.
- Keep the sender name and title together with no gap, using a real pipe in `CEO | YourProduct`.
- Use 12px below the title before the call-to-action box.
- Render screenshots from the saved `flexAreas` section and widget order. Do not manually hardcode module order in the proof renderer.
- Before sharing proofs, verify the live HubSpot editor visually on desktop and mobile. Keep the email in `DRAFT` and never send or schedule it during QA.

## Integration

Primary enforced path:
`x_System/Skills/utilities/api/gmail-api/scripts/send_with_gate.py`

The daemon runs this wrapper after the owner's Approve tap, and it runs email QA before sending. Agents stage the card with `request_approval.py`; they never run the wrapper.

[[Work]]
