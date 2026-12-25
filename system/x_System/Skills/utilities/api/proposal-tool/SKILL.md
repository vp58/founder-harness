---
name: proposal-tool
description: Create proposal templates and proposal instances via MCP/API. Default path is Zapier MCP with Qwilr actions; fallback path is direct PandaDoc or Qwilr API calls. Use when the owner asks to create a reusable proposal template, generate a proposal from a template, or send a proposal for e-signature.
user-invocable: false
allowed-tools: Read, Bash
exportable: true
---

# Proposal Tool

## Overview

This tool standardizes proposal operations so proposal work is not manual each time.

Primary route:
- MCP route: Zapier MCP with Qwilr actions

Fallback routes:
- Qwilr API (template/page creation)
- PandaDoc API (document generation + signature workflow)

## Supported Actions

1. Create proposal template
2. Generate proposal from template + variables
3. Send proposal for signature
4. Fetch proposal status

## Inputs

Minimum fields:

- `client_name`
- `proposal_title`
- `template_key` (example: `standard_proposal_v1`)
- `monthly_fee`
- `term_months`

Optional fields:

- `valid_until`
- `workflows`
- `account_lead`
- `governing_law`: the country or state the owner chose. There is no default. Ask, and suggest their lawyer confirms it.

## Files

- Canonical template source: `yourcompany/yourproduct-web` -> `src/templates/proposal/evergreen-proposal-template.astro`
- Use the proposal template in the configured repository, for example `yourcompany/yourproduct-web` -> `src/templates/proposal/evergreen-proposal-template.astro`.
- Example draft: `Efforts/YourProduct/Sales/YourProduct - Proposal - ExampleClient.md`
- Payload helper script: `x_System/Skills/utilities/api/proposal-tool/scripts/build_payload.py`

## MCP Configuration

Set `zapier_qwilr` in `.mcp.json`:

```json
"zapier_qwilr": {
  "type": "http",
  "url": "https://mcp.zapier.com/<your-workspace-endpoint>",
  "headers": {
    "Authorization": "Bearer ${ZAPIER_MCP_TOKEN}"
  }
}
```

Store token in env and inject via your launcher, do not hardcode secrets.

## Workflow

1. Confirm template exists in target system.
2. Build payload from vault template variables.
3. Create proposal via MCP action.
4. If signature is requested, send signature request.
5. Save returned proposal URL/ID into task note.

## Commands

Build JSON payload from defaults:

```bash
python3 'x_System/Skills/utilities/api/proposal-tool/scripts/build_payload.py' \
  --client-name "Captain Example" \
  --proposal-title "Fictional Moonbase Museum Design Partner Proposal" \
  --template-key "standard_proposal_v1" \
  --monthly-fee "<monthly_fee>" \
  --term-months "<term_months>"
```

With output file:

```bash
python3 'x_System/Skills/utilities/api/proposal-tool/scripts/build_payload.py' \
  --client-name "Captain Example" \
  --proposal-title "Fictional Moonbase Museum Design Partner Proposal" \
  --template-key "standard_proposal_v1" \
  --monthly-fee "<monthly_fee>" \
  --term-months "<term_months>" \
  --out '/tmp/proposal_payload_example.json'
```

## Notes

- For API-driven outbound sends (Qwilr/PandaDoc), do not send proposals or signature requests without the owner approval of exact content.
- Web proposal publishing follows `x_System/Skills/yourproduct/proposal/SKILL.md` and requires the owner's approval of the exact content before publication.
- Always write back proposal URL and proposal ID to the source task after creation.
- For web proposal pages using the evergreen template, the H1 must keep the recipient name/company on one line (wrap recipient in a non-breaking span with `white-space: nowrap`).
