---
name: chartmogul-api
description: ChartMogul API reference for YourCompany. Read-only metrics (MRR, ARR, churn, LTV, ARPA) and customer/subscription data. HTTP Basic Auth. stdlib only (urllib.request).
user-invocable: false
allowed-tools: Read, Bash
version: 1.1
last_updated: 2026-09-19
exportable: true
---

> **Credentials note:** If you use macOS Keychain, store this skill's credentials under a configured service name. Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading `.txt` files directly. See [[Secrets Management]] for the canonical pattern. Use the configured secret store for all new credential access.

# ChartMogul API

## P0: which system answers which question

ChartMogul is authoritative for **which organizations pay, their plan, and MRR/ARR**. It is not authoritative for who the users are.

- **Who pays:** Use ChartMogul if it is your billing source of truth.
- **Who the users are, member vs guest, org account status, last product activity:** Use your product data warehouse, via Metabase (`mcp__metabase__*`) if configured.
- **Whether we may email someone (opt-out, marketable, bounce, Do Not Contact):** Use your authoritative contact-permissions system, such as HubSpot. CRM contact records alone do not establish product usage or payment status.

Build audiences by identifying paying organizations, finding their product users, excluding guests and checking contact permissions last.

Reconcile the ChartMogul metrics endpoint against full customer enumeration, separating Active and Past Due accounts. Compare the results with organization counts from your product data warehouse, accounting for differences in status definitions and billing timing. Marketable CRM contacts can exceed actual product users. Re-measure before quoting customer or user counts.

Full rule and the worked funnel: `utilities/api/hubspot/SKILL.md`, "HubSpot is a CRM overlay".

Read-only access to YourCompany's ChartMogul account. Covers metrics, customer data, and subscription analytics.

## Credentials

Retrieve the API key from the configured secret manager. The example uses a placeholder credential file path.

```python
import urllib.request, urllib.parse, json, base64

CREDS = "/path/to/protected/example-api-key"
with open(CREDS) as f:
    api_key = f.read().strip()

BASE_URL = "https://api.chartmogul.com/v1"

# HTTP Basic Auth: API key as username, empty password
token = base64.b64encode(f"{api_key}:".encode()).decode()
HEADERS = {
    "Authorization": f"Basic {token}",
    "Content-Type": "application/json",
}

def cm_get(path, params=None):
    url = f"{BASE_URL}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())
```

## Test Connection

```python
data = cm_get("/ping")
print(data)  # {"data": "pong!"}
```

## Metrics API

All monetary values are returned in **cents**. Divide by 100 for dollars.

### Shared Parameters

| Parameter | Required | Format | Notes |
|-----------|----------|--------|-------|
| `start-date` | Yes | YYYY-MM-DD | Start of period |
| `end-date` | Yes | YYYY-MM-DD | End of period |
| `interval` | No | day/week/month/quarter/year | Default: month |
| `geo` | No | ISO 3166-1 Alpha-2 | Filter by country |
| `plans` | No | comma-separated | Filter by plan name |

### All Key Metrics (single call)

```python
data = cm_get("/metrics/all", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# Returns: mrr, arr, arpa, asp, customer-count, customer-churn-rate, mrr-churn-rate, ltv
```

### MRR

```python
data = cm_get("/metrics/mrr", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# entries[]: date, mrr (cents), percentage-change,
#            mrr-new-business, mrr-expansion, mrr-contraction,
#            mrr-churn, mrr-reactivation
# summary: current, previous, percentage-change

for entry in data["entries"]:
    print(f"{entry['date']}: ${entry['mrr'] / 100:,.0f} MRR ({entry['percentage-change']:+.1f}%)")
```

### ARR

```python
data = cm_get("/metrics/arr", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# entries[]: date, arr (cents), percentage-change
```

### ARPA (Average Revenue Per Account)

```python
data = cm_get("/metrics/arpa", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# entries[]: date, arpa (cents), percentage-change
```

### ASP (Average Sale Price)

```python
data = cm_get("/metrics/asp", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# entries[]: date, asp (cents), percentage-change
```

### Customer Count

```python
data = cm_get("/metrics/customer-count", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# entries[]: date, customers (integer count), percentage-change
```

### Customer Churn Rate

```python
data = cm_get("/metrics/customer-churn-rate", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# entries[]: date, customer-churn-rate (percentage), percentage-change
```

### MRR Churn Rate

```python
data = cm_get("/metrics/mrr-churn-rate", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# entries[]: date, mrr-churn-rate (percentage), percentage-change
```

### LTV (Lifetime Value)

```python
data = cm_get("/metrics/ltv", {
    "start-date": "2025-01-01",
    "end-date": "2026-01-01",
    "interval": "month",
})
# entries[]: date, ltv (cents), percentage-change
```

## Customer API

### List Customers

```python
data = cm_get("/customers", {
    "page": 1,
    "per_page": 200,  # max 200
    "status": "Active",  # Active | Past_Due | Cancelled | Unknown
})
# Returns: entries[], total_pages, current_page, total_count
# Each entry: id, uuid, external_id, name, email, status,
#             mrr (cents), arr (cents), billing-system-url,
#             country, state, city, customer-since
```

### Get Single Customer

```python
data = cm_get(f"/customers/{customer_uuid}")
# Full customer profile including subscription history
```

### Search Customers by Email

```python
data = cm_get("/customers", {"email": "user@example.com"})
```

### List Customer Subscriptions

```python
data = cm_get(f"/customers/{customer_uuid}/subscriptions")
# entries[]: uuid, external_id, plan_uuid, quantity, mrr (cents),
#            arr (cents), status, billing-cycle, billing-cycle-count,
#            start-date, end-date
```

### List Customer Invoices

```python
data = cm_get(f"/customers/{customer_uuid}/invoices")
# entries[]: uuid, external_id, date, due_date, currency,
#            line_items[], transactions[]
```

## Subscription Events

```python
# List subscription events (audit trail)
data = cm_get("/subscription_events", {
    "start-date": "2026-01-01",
    "end-date": "2026-02-01",
    "type": "subscription_cancelled",  # or subscription_started, etc.
})
```

## Data Sources

```python
# List all data sources (Stripe, manual, etc.)
data = cm_get("/data_sources")
# entries[]: uuid, name, created_at, system, status
```

## Common Patterns

### Monthly MRR Dashboard

```python
import datetime

today = datetime.date.today()
start = today.replace(month=1, day=1)  # Jan 1 this year

data = cm_get("/metrics/all", {
    "start-date": str(start),
    "end-date": str(today),
    "interval": "month",
})

for key, series in data.items():
    if isinstance(series, dict) and "summary" in series:
        current = series["summary"].get("current", 0)
        change = series["summary"].get("percentage-change", 0)
        unit = "¢" if key in ("mrr", "arr", "arpa", "asp", "ltv") else ""
        display = f"${current/100:,.0f}" if unit == "¢" else str(current)
        print(f"{key}: {display} ({change:+.1f}%)")
```

### MRR Movement Breakdown (last 30 days)

```python
import datetime

end = datetime.date.today()
start = end - datetime.timedelta(days=30)

data = cm_get("/metrics/mrr", {
    "start-date": str(start),
    "end-date": str(end),
    "interval": "day",
})

total_new = sum(e["mrr-new-business"] for e in data["entries"])
total_expansion = sum(e["mrr-expansion"] for e in data["entries"])
total_contraction = sum(e["mrr-contraction"] for e in data["entries"])
total_churn = sum(e["mrr-churn"] for e in data["entries"])
total_reactivation = sum(e["mrr-reactivation"] for e in data["entries"])
net = total_new + total_expansion + total_contraction + total_churn + total_reactivation

print(f"New Business:  ${total_new/100:+,.0f}")
print(f"Expansion:     ${total_expansion/100:+,.0f}")
print(f"Contraction:   ${total_contraction/100:+,.0f}")
print(f"Churn:         ${total_churn/100:+,.0f}")
print(f"Reactivation:  ${total_reactivation/100:+,.0f}")
print(f"Net MRR:       ${net/100:+,.0f}")
```

## Notes

- All monetary values in cents. Always divide by 100 before displaying.
- Rates (churn, percentage-change) are already percentages (e.g., 5.2 = 5.2%).
- Pagination: use `page` and `per_page` (max 200) for list endpoints.
- Rate limits: not publicly documented; add `time.sleep(0.5)` between bulk calls.
- This is read-only. No write operations used here.

## Related

- `x_System/Skills/yourcompany/saas-analyst/SKILL.md` - YourCompany revenue analysis
- `x_System/Skills/yourcompany/yourcompany-metrics/SKILL.md` - YourCompany metrics orchestrator
- `<financial-metrics-reference-path>` - NRR/GRR methodology and benchmarks
- API key retrieval: see [[Secrets Management]]

[[Work]]
