---
name: clearbit-api
description: Clearbit API reference for logo retrieval and company/person enrichment. All endpoints require a Clearbit API key. The old free logo.clearbit.com endpoint is dead - use the company enrichment logo field instead.
user-invocable: false
allowed-tools: Read, Bash
version: 1.1
last_updated: 2026-03-07
exportable: true
---

> **Credentials note:** If you use macOS Keychain, store this skill's credentials under a configured service name. Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading `.txt` files directly. See [[Secrets Management]] for the canonical pattern. Use the configured secret store for all new credential access.

# Clearbit API

Company and person data enrichment, plus free logo retrieval. Clearbit was acquired by HubSpot - enrichment is also available through HubSpot's API if you have a HubSpot account.

## Credentials

Credential sources:

1. Environment variable
- `CLEARBIT_API_KEY`

2. Protected credential file supplied by a secret manager
- `/path/to/protected/example-api-key`

Auth model: Bearer token in Authorization header.

## Logo Retrieval

**The old `logo.clearbit.com` free endpoint is dead** (DNS no longer resolves, post-HubSpot acquisition).

**Use the Company Enrichment API instead.** The `logo` field in the company enrichment response returns a working URL on `brandbadge.clearbit.com`. This requires an API key.

```python
import json, urllib.request

api_key = open("/path/to/protected/example-api-key").read().strip()
domain = "company.example"

req = urllib.request.Request(
    f"https://company.clearbit.com/v2/companies/find?domain={domain}",
    headers={"Authorization": f"Bearer {api_key}"},
)
with urllib.request.urlopen(req, timeout=30) as resp:
    company = json.loads(resp.read())

logo_url = company.get("logo")  # e.g. https://brandbadge.clearbit.com/...
if logo_url:
    urllib.request.urlretrieve(logo_url, f"{domain.replace('.', '_')}_logo.png")
```

The `logo` field returns a URL to a PNG image hosted on `brandbadge.clearbit.com`.

## Company Enrichment API

```
GET https://company.clearbit.com/v2/companies/find?domain={domain}
```

```python
import json
import urllib.request

api_key = open("/path/to/protected/example-api-key").read().strip()
domain = "stripe.com"

req = urllib.request.Request(
    f"https://company.clearbit.com/v2/companies/find?domain={domain}",
    headers={"Authorization": f"Bearer {api_key}"},
)
with urllib.request.urlopen(req, timeout=30) as resp:
    company = json.loads(resp.read())
```

Key fields returned:
- `name`, `legalName`, `domain`
- `category.sector`, `category.industryGroup`, `category.industry`, `category.subIndustry`
- `metrics.employees`, `metrics.employeesRange`, `metrics.raised`, `metrics.annualRevenue` (some fields may be null depending on company coverage)
- `description`, `url`, `logo` (logo URL on `brandbadge.clearbit.com`, downloadable PNG)
- `location`, `geo`
- `tech` (technology stack - may be empty for smaller companies)
- `tags`, `type` (private/public)
- `foundedYear`, `ticker`

## Person Enrichment API

```
GET https://person.clearbit.com/v2/people/find?email={email}
```

```python
import json
import urllib.request

api_key = open("/path/to/protected/example-api-key").read().strip()
email = "person@example.com"

req = urllib.request.Request(
    f"https://person.clearbit.com/v2/people/find?email={email}",
    headers={"Authorization": f"Bearer {api_key}"},
)
with urllib.request.urlopen(req, timeout=30) as resp:
    person = json.loads(resp.read())
```

Key fields returned:
- `fullName`, `firstName`, `lastName` (may be null even when other fields are populated)
- `email`, `avatar`
- `employment.name`, `employment.title`, `employment.role`, `employment.seniority`, `employment.domain`
- `linkedin.handle`, `twitter.handle`
- `location`, `timeZone`
- `bio`

Note: Some fields like `fullName` can be null even when the person is found. Always check `employment` fields as a secondary identity source.

## Combined Enrichment

Look up a person and their company in one call:

```
GET https://person.clearbit.com/v2/combined/find?email={email}
```

Returns `{ "person": {...}, "company": {...} }`.

## HubSpot Alternative

If no Clearbit API key is available, enrichment data may be accessible through HubSpot MCP tools (contact and company properties include Clearbit-enriched fields when HubSpot's Clearbit integration is enabled).

## Rate Limits

- Enrichment APIs: varies by plan (typically 600 requests/minute)
- On `429`, respect `Retry-After` header

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| Missing API key | missing env/file | add `CLEARBIT_API_KEY` or credential file |
| Auth failure | 401/403 | verify API key is valid and active |
| Person not found | 202 or 404 | 202 means queued (async lookup in progress, not cached). 404 means definitively not found. For 202, poll again after 5-10 seconds or treat as not found for real-time workflows. |
| Company not found | 404 | try alternate domain or check spelling |
| Rate limit | 429 | wait `Retry-After`, retry with backoff |

## Common Use Cases in This Vault

1. **Logo sourcing** (product/proposal, two-pager, pitch-deck): Use the Company Enrichment API `logo` field to get the logo URL, then download the PNG
2. **Company research** (customer-research, call-prep): Enrich company data for prospect/customer profiles
3. **Person research** (person-research, record-enrichment): Enrich contact data with title, company, social handles

## Sources

- https://dashboard.clearbit.com/docs

[[Work]]
