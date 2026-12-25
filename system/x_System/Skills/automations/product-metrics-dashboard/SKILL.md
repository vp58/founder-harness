---
name: product-metrics-dashboard
description: Refresh the owner's configured private YourProduct traction dashboard (users, revenue, segments, use cases and requests, surfaces and integrations, competitors). Use when the owner asks for YourProduct traction, revenue, active users, segments, top use cases, integrations or competitor growth, or to refresh the private traction dashboard page.
version: 1.0
created: 2026-12-15
---

# YourProduct metrics dashboard

Live page: https://pages.example/<dashboard-slug>/ (unlisted, noindex). 

All reads are read only. Never change anything in YourProduct admin, Stripe, HubSpot or Slack.

## System map

| System | Holds | Route |
|---|---|---|
| YourProduct admin (admin portal) | workspaces, users, messages per day, sign-ups, surfaces (interactedVia), plans, app calls, skills, heartbeats | `scripts/pull_admin.py` in the signed-in Playwright MCP profile. If SIGNED OUT: `login.py`, wait 30 s, `login.py --finish` (re-authenticate via the configured admin login flow) |
| Stripe (YourProduct account, YourCompany account) | subscriptions, charges, refunds, top-ups | `scripts/ask_product.py <question file>` then `wait_product.py <askId>`; asks the YourProduct workspace (product_ask) through `x_System/Scripts/http_mcp_bridge.py yourproduct`. Direct Stripe calls are blocked by the payment hook by design. Put the answer into `state/billing.json` |
| HubSpot "YourProduct - Sales" | installs, activations, deals | `utilities/api/hubspot/scripts/hubspot_deals.py open --pipeline "YourProduct - Sales"` |
| Slack, HubSpot notes, Linear (customer use cases and requests) | quotes, counts | product_ask with the question in `state/q-requests.txt` (takes about 20 minutes) |
| Competitors | growth stories | `Atlas/Reference/<competitor-list>.md` list, then Codex web research with `state/q-competitors.txt`; check every link |
| Not reachable | per-message content and per-person usage | requires authorized read-only production database access |

If your admin API supports this schema, use the overview endpoint (windowed ranges), the paginated workspaces endpoint (with deactivated/ghosted flags), the cursor-paginated activity endpoint (watch for row caps), and feature engagement endpoints. Verify whether `totalSpendCents` represents credits used at list price or actual revenue, and whether workspace `messageCount` and overview top-workspace counts cover all time or the selected window.

## Refresh steps

1. `python3 scripts/pull_admin.py --out <scratch>/admin.json`
2. Re-ask billing and requests (questions in `state/`), update `state/billing.json` and the extra file.
3. `python3 scripts/build_data.py --admin <admin.json> --billing state/billing.json --extra <extra.json> --out <dashboard-data-path>`
4. With the owner's approval, commit, push and deploy using the configured dashboard repository's deployment procedure. Verify HTTP 200 and page rendering.

## Definitions (keep them on the page)

- Real workspace: not deactivated and not ghosted. Exclude internal, test, and app-review workspaces (such as YourCompany and staging/QA workspaces).
- Active N days: lastInteractionAt within N days. Weeks: Monday to Sunday UTC, full weeks only.
- Monthly recurring revenue: live subscriptions after discounts, yearly divided by 12, internal plan excluded.

## Reconciliation checks

- Stripe YourProduct-account subscriptions vs admin workspaces with planName (verify counts match). Note any billing mismatches between the billing system and admin.
- Weekly messages vs the series in `Atlas/Reference/YourProduct Main Metric - Weekly Messages Sent.md`.
- CRM deals vs paying subscriptions (flag any gap).
