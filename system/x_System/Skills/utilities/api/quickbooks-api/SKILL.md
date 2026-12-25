---
name: quickbooks-api
description: QuickBooks Online API reference for YourCompany. OAuth 2.0, read-only financials (transactions, expenses, invoices, vendor spend, P&L reports). stdlib only (urllib.request).
user-invocable: false
allowed-tools: Read, Bash
version: 3.0
last_updated: 2026-10-09
exportable: true
---

> **Credential contract:** Follow `security/credential-access/SKILL.md`. Client id and secret: System Keychain `qbo-creds`. Token bundle: LOGIN Keychain `qbo-token-login`, a named exception registered in `keychain_login_write.py`, `keychain_read_login.py` and `get-secret.sh`. All reads and writes are UI-suppressed; no plaintext, browser, password-manager or sudo fallback. Do not use the legacy System `qbo-token` slot.

## QuickBooks Online API Access

| Company | Realm ID | Intuit sign-in | Token | Creds |
|---------|----------|----------------|-------|-------|
| YourCompany Inc | <realm-id> | you@company.example (app owner, receives Intuit developer mail) | login `qbo-token-login` | System `qbo-creds` |

Intuit app: production keys, redirect URI is the Intuit OAuth Playground page `https://developer.intuit.com/v2/OAuth2Playground/RedirectUrl` (Intuit rejects localhost for production apps, so there is no local callback listener). It asks for accounting access only. Intuit has no read-only choice, so the script itself refuses to write.

## How it works and how to troubleshoot it

- **Initial connection:** use the Playground redirect and a pasted authorization code.
- **Failure:** Intuit rotates the refresh token. Writing rotated tokens to a root-owned System Keychain slot can fail with errSecWrPerm in user context. A lost rotation can cause subsequent refresh requests to return `invalid_grant`.
- **Fix:** the bundle now lives in the login slot, which the reviewed writer can update unattended, so rotations persist. A failed writeback raises loudly instead of silently dropping the new token.

## Shared launcher (Claude Code and Codex CLI)

No MCP server is configured. Intuit's MCP server takes tokens from env/config files, which the credential rules forbid. Both clients use one shell launcher, read-only (GET only, SELECT only):

```bash
Q=__HARNESS_HOME__/x_System/Skills/utilities/api/quickbooks-api/scripts/qbo_read.py
/usr/bin/python3 $Q status                 # value-free, shows connected true/false
/usr/bin/python3 $Q company
/usr/bin/python3 $Q report ProfitAndLoss --start 2026-09-01 --end 2026-09-30 --param accounting_method=Accrual
/usr/bin/python3 $Q query "SELECT * FROM Vendor MAXRESULTS 50"
/usr/bin/python3 $Q get preferences
```

Python callers: `sys.path.insert(0, <scripts dir>); import qbo_read; qbo_read.qbo_get(...)`, `qbo_read.qbo_query(...)`. Refresh is serialized with a file lock, re-reads the bundle under the lock, writes back through `keychain_login_write.py` and verifies by readback. Minor version 75 (Intuit retired 1 to 74).

Use the launcher for UI-suppressed access to the login slot.

## Reconnect (attended, the owner only)

When `status` says `connected: false` or refresh returns `invalid_grant`, the owner runs the following in a terminal on the computer configured for QuickBooks access:

```bash
/usr/bin/python3 __HARNESS_HOME__/x_System/Skills/utilities/api/quickbooks-api/scripts/qbo_connect.py --open
```

The script rehearses the login-slot write before consent and prints the Intuit link. The owner signs in with the authorized Intuit account, selects the intended company, clicks Connect, copies the Playground page address and pastes it at the hidden prompt. The script exchanges the code (single use, about 10 minutes), stores the bundle, and proves it with CompanyInfo plus last month's P&L. `--check` runs the rehearsal only. Agents never run the consent step and never ask for the code in chat. Use this flow instead of `qbo_authorize.py`.

## Queries

QBO uses a SQL-like query language. All queries go through `qbo_query()` from `qbo_read.py` (`from qbo_read import qbo_get, qbo_query`; `realm_id` comes from `qbo_read.status()`).

```python
# List all vendors
vendors = qbo_query("SELECT * FROM Vendor")

# Vendor by name
vendor = qbo_query("SELECT * FROM Vendor WHERE DisplayName = 'Amazon Web Services'")

# All invoices in a date range
invoices = qbo_query("SELECT * FROM Invoice WHERE TxnDate >= '2026-01-01' AND TxnDate <= '2026-01-31'")

# All bills (AP)
bills = qbo_query("SELECT * FROM Bill WHERE TxnDate >= '2026-01-01'")

# All purchases (expenses, checks, credit card charges)
purchases = qbo_query("SELECT * FROM Purchase WHERE TxnDate >= '2026-01-01'")

# Accounts (chart of accounts)
accounts = qbo_query("SELECT * FROM Account")

# Expense accounts only
expenses = qbo_query("SELECT * FROM Account WHERE AccountType = 'Expense'")

# Journal entries
journals = qbo_query("SELECT * FROM JournalEntry WHERE TxnDate >= '2026-01-01'")

# Payments received
payments = qbo_query("SELECT * FROM Payment WHERE TxnDate >= '2026-01-01'")

# Recurring transactions (scheduled)
# Note: use the dedicated endpoint, not query
recurring = qbo_get('recurringtransaction')

# Company info
company = qbo_query("SELECT * FROM CompanyInfo")
```

### Pagination

QBO returns max 1000 rows per query. For large result sets:

```python
def qbo_query_all(sql):
    """Paginate through all results for a query."""
    all_rows = []
    pos = 1
    while True:
        result = qbo_query(sql, start_position=pos, max_results=1000)
        qr = result.get('QueryResponse', {})
        # Entity name is the first key that isn't 'startPosition', 'maxResults', 'totalCount'
        entity_key = next((k for k in qr if k not in ('startPosition', 'maxResults', 'totalCount')), None)
        if not entity_key:
            break
        rows = qr[entity_key]
        all_rows.extend(rows)
        if len(rows) < 1000:
            break
        pos += 1000
    return all_rows
```

## Reports

Reports use dedicated endpoints (not the query API). Use `qbo_get()` with report-specific params.

```python
# Profit & Loss
pnl = qbo_get('reports/ProfitAndLoss', {
    'start_date': '2026-01-01',
    'end_date': '2026-01-31',
    'accounting_method': 'Accrual'
})

# P&L by month (columnar)
pnl_monthly = qbo_get('reports/ProfitAndLoss', {
    'start_date': '2026-01-01',
    'end_date': '2026-06-30',
    'summarize_column_by': 'Month',
    'accounting_method': 'Accrual'
})

# Balance Sheet
bs = qbo_get('reports/BalanceSheet', {
    'date': '2026-01-31',
    'accounting_method': 'Accrual'
})

# Cash Flow Statement
cf = qbo_get('reports/CashFlow', {
    'start_date': '2026-01-01',
    'end_date': '2026-01-31'
})

# Trial Balance
tb = qbo_get('reports/TrialBalance', {
    'start_date': '2026-01-01',
    'end_date': '2026-01-31'
})

# General Ledger
gl = qbo_get('reports/GeneralLedger', {
    'start_date': '2026-01-01',
    'end_date': '2026-01-31'
})

# Vendor expenses (A/P Aging)
ap = qbo_get('reports/AgedPayableDetail', {
    'report_date': '2026-01-31'
})
```

### Parsing Report Data

QBO reports return nested rows/columns. This flattener extracts tabular data:

```python
def flatten_report(report):
    """Flatten a QBO report into a list of dicts with column headers as keys."""
    columns = [c['ColTitle'] for c in report['Columns']['Column']]
    rows = []

    def walk(row_data, depth=0):
        for row in row_data:
            rtype = row.get('type', '')
            if rtype == 'Data':
                vals = [col.get('value', '') for col in row.get('ColData', [])]
                rows.append(dict(zip(columns, vals)))
            if 'Rows' in row:
                walk(row['Rows'].get('Row', []), depth + 1)
            if 'Summary' in row:
                vals = [col.get('value', '') for col in row['Summary'].get('ColData', [])]
                rows.append(dict(zip(columns, vals)))

    walk(report.get('Rows', {}).get('Row', []))
    return rows

# Usage
rows = flatten_report(pnl)
for r in rows:
    print(r)
```

## Company Info

```python
# Get company info (name, address, fiscal year)
info = qbo_get('companyinfo/' + load_token()['realm_id'])

# Preferences (accounting, time zone, currency)
prefs = qbo_get('preferences')
```

## Notes

- **Token refresh**: `qbo_read.access()` refreshes under a lock and persists the rotated token to the login slot. Refresh failure stops the operation without interactive recovery.
- **Rate limits**: 500 requests/minute per realm. Throttle batch operations.
- **Read-only**: This skill only uses GET requests. No create/update/delete operations.
- **Sandbox**: For testing, use `https://sandbox-quickbooks.api.intuit.com/v3/company` instead. Production URL is used by default.
- **Minor version**: launcher uses `minorversion=75`.
- **Entity reference**: Full list of queryable entities at https://developer.intuit.com/app/developer/qbo/docs/api/accounting/most-commonly-used/account
- Credentials remain encrypted at rest. No credential values in ordinary files, command arguments, logs or Git; existing encrypted recovery remains intact.

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| API authentication rejected | 401 "AuthenticationFailed" | Check the intended account and existing bounded refresh path; do not infer revocation or start interactive auth |
| Refresh rejected | 400 "invalid_grant" on refresh | Report to #errors with the attended reconnect command above; no fallback |
| Rotation not persisted | "rotated token was NOT persisted" | P0: report to #errors at once; the old refresh token will lapse |
| Rate limit | 429 or "ThrottleExceeded" | Wait 60 seconds, retry |
| Entity not found | 400 "ObjectNotFound" | Verify entity ID, log warning |
| Network timeout | ConnectionError | Inform user, suggest retry |

[[Work]]
