---
name: investing
description: Portfolio tracking, due diligence, and investment management across stocks, VC/angel, crypto, real estate equity, and YourCompany equity.
argument-hint: review, portfolio, due-diligence "[ticker]", real-estate, crypto, vc-angel
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch, WebFetch, ToolSearch
version: 1.0
last_updated: 2026-03-01
---

# Skill: Investing

Tracks and manages the owner's investment portfolio across all asset classes. Provides portfolio reviews, supports due diligence, monitors positions, and maintains investment records in the vault.

## Dependencies

- `x_System/Skills/vault-ace/SKILL.md` - filing and tagging rules
- `x_System/Skills/task-management/SKILL.md` - investment task creation
- `x_System/Skills/utilities/api/google-drive-api/SKILL.md` - tax document filing
- `x_System/Skills/utilities/api/gmail-api/SKILL.md` - K-1s, statements, investment correspondence
- `x_System/Skills/utilities/api/ibkr-api/SKILL.md` - Interactive Brokers portfolio snapshots (Flex Web Service)

## Vault Locations

- `Efforts/Personal/Finance/Investing/` - stock analysis, due diligence files
- `Efforts/Personal/Finance/Real Estate/` - property tracking files
- `Efforts/Personal/Finance/Tax/` - tax-related investment docs
- `Atlas/Companies/` - company profiles for portfolio companies
- `Efforts/Tasks/Active/` - investment-related tasks

## Commands

### /personal/investing review
Full portfolio review across all asset classes:
1. **Equities** - Brokerage and managed account positions, unrealized P&L
   - For IBKR, run `python3 x_System/Skills/utilities/api/ibkr-api/scripts/fetch_snapshot.py` to pull current NAV, cash, and positions. Snapshot is filed to `Efforts/Personal/Finance/Investing/IBKR Snapshots/`.
2. **VC/Angel** - Angel and fund portfolio status, notable exits or markups
3. **Real Estate** - property values, rental income, equity positions
4. **Crypto** - Exchange and self-custody wallet balances
5. **YourCompany Equity** - YourCompany common stock + options estimate
6. **Net worth summary** - aggregate across classes

### /personal/investing due-diligence "[ticker or company]"
Create a structured due diligence note following the template below:
- Company overview, market position, financials
- Revenue growth, margins, burn rate
- Key investors, insider ownership
- Bull case / bear case
- Valuation and analyst targets
- Save to `Efforts/Personal/Finance/Investing/Due Diligence [Company] [Ticker] YYYY-MM-DD.md`

### /personal/investing real-estate
Review real estate portfolio: property values, rental yields, management status, pending actions.

### /personal/investing crypto
Pull current crypto positions. Summarize balances and recent activity.

### /personal/investing vc-angel
Review VC/angel portfolio. Summarize fund commitments, K-1 status, notable portfolio company updates.

## Portfolio Structure

### Equities

| Account | Est. Value | Strategy | Notes |
|---------|-----------|----------|-------|
| [Brokerage account] | [Estimated value] | [Strategy] | [Performance notes] |
| [Managed account] | [Estimated value] | [Strategy] | [Management method] |

Link each key position to its latest due diligence note and review status.

### VC/Angel

| Vehicle | Est. Value | Notes |
|---------|-----------|-------|
| [Syndicates] | [Estimated value] | [Expected tax documents] |
| [Fund] | [Estimated value] | [Investment status] |
| [Private company] | [Estimated value] | [Investment structure] |
| [Direct angel investments] | [Estimated value per investment] | [Stage] |

### Crypto

| Wallet | Est. Value | Assets |
|--------|-----------|--------|
| [Exchange] | [Estimated value] | [Assets] |
| [Wallet] | [Estimated value] | [Assets] |
| [Additional wallet] | [Estimated value] | [Assets] |

Record the transaction tracking tool used, such as Koinly.

### Real Estate

| Property | Value | Ownership | Income | Status |
|----------|-------|-----------|--------|--------|
| [Property reference] | [Value and currency] | [Ownership share] | [Use or income] | [Status] |
| [Rental property reference] | [Value and currency] | [Ownership share] | [Rental income] | [Pending actions] |

Archive disposed properties separately from active holdings.

### YourCompany Equity

| Type | Est. Value |
|------|-----------|
| Common stock | [Estimated value] |
| Options | [Estimated value] |

Document the valuation date, supporting business metrics and valuation assumptions.

### Retirement Accounts

- [Retirement account provider and plan type]

## Due Diligence Template

When creating analysis for a new investment, follow this structure:

```markdown
# Due Diligence: [Company] ([Ticker]) YYYY-MM-DD

## Company Overview
- What they do, market position, founding story
- Key products/services
- Geographic presence

## Financial Summary
- Revenue (last 4 quarters), growth rate
- Margins (gross, operating, net)
- Cash position, burn rate, runway
- CapEx plans

## Key Investors & Ownership
- Major institutional holders
- Insider ownership percentage
- Recent transactions

## Bull Case
1. ...
2. ...
3. ...

## Bear Case
1. ...
2. ...
3. ...

## Valuation
- Current price, market cap
- P/S, P/E, EV/Revenue multiples
- Analyst consensus and price targets

## Decision
- Buy / Hold / Watch / Pass
- Position size rationale
- Entry/exit triggers
```

## Tax Implications

Track applicable reporting requirements by jurisdiction and asset class:

- **Primary jurisdiction:** Track applicable capital gains, partnership income, and foreign account reporting requirements.
- **Additional jurisdictions:** Track applicable rental income, retirement accounts, and capital gains reporting requirements.
- **Crypto:** Reconcile transaction records with applicable reporting requirements.
- **Preparers:** Keep adviser contact details in private records for each jurisdiction.
- **Skills:** Route to any configured jurisdiction-specific tax skills for document organization

## Triage Integration

During email triage, activate this skill for:
- Brokerage statements (monthly and quarterly account statements)
- VC/angel capital call notices, K-1 distributions, portfolio updates
- Crypto exchange notifications (account statements, significant price alerts)
- Real estate: rental statements, property management updates, formal notices
- Investment newsletters or research (file to R&D if worth reading)

Actions: create task, file to appropriate folder, update portfolio tracking if material change.

## Rules

- Never make investment recommendations. Present data and analysis only.
- Always note "estimates" when values are approximate (most VC valuations are)
- Investment tax documents route to the relevant tax filing skill
- Real estate management docs route to `/personal/real-estate` skill for property-specific filing
- When writing due diligence, always include both bull and bear cases
- Update portfolio values only when the owner provides new data (don't guess)
- Crypto values are volatile; always note the date of any valuation

## Related

- Tax filing skill - annual tax filing and investment tax forms


- [[task-management]] - investment action items
