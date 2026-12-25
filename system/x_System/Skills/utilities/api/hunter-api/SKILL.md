---
name: hunter-api
description: Full Hunter.io v2 API catalogue for the vault. Discover (company search, natural language or filters, lookalikes via similar_to), Domain Search, Multi-Domain Search with pay-per-reveal, Email Finder, Email Verifier, company and person enrichment, Leads and Leads Lists CRUD, sequences, account and usage. Credit costs, rate limits, plan gating and the exact parameter shapes Hunter silently drops if wrong. Use for any Hunter call, lead-list build, email verification, or when a Hunter drip or feature comes up.
user-invocable: false
allowed-tools: Read, Bash
deps: []
version: 2.1
last_updated: 2026-12-22
exportable: false
---

# Hunter.io API

Canonical Hunter skill. `utilities/hunter/` points here and keeps only the email-hygiene rules. Reference: the Hunter v2 API documentation at `hunter.io/api-documentation/v2`.

## Credentials and helper

- Keychain account `hunter-api-key` (service `harness-secret`). Read only via `x_System/Scripts/get-secret.sh hunter-api-key`. Never print it, never put it in a URL you paste into a reply.
- Auth accepted three ways: `api_key` query param, `X-API-KEY` header, or `Authorization: Bearer`. The helper uses the header so keys never land in logs or shell history.
- Helper: `x_System/Skills/utilities/api/hunter-api/scripts/hunter_api.py`. No prompts, bounded failure (exit 2) if the key is unavailable.

```bash
H=x_System/Skills/utilities/api/hunter-api/scripts/hunter_api.py
python3 $H account                                           # plan, reset date, remaining credits
python3 $H GET  /v2/domain-search domain=example.com limit=10 department=executive
python3 $H GET  /v2/email-finder domain=example.com first_name=Jane last_name=Doe
python3 $H GET  /v2/email-verifier email=jane@example.com
python3 $H GET  /v2/companies/find domain=example.com          # company enrichment, 1 search credit
python3 $H POST /v2/discover --json-file body.json             # free
python3 $H --credits POST /v2/discover --json-file body.json   # prints credits before and after on stderr
```

Query params are `k=v`; repeat the key for arrays (`industry[include][]=Real Estate`). JSON bodies go through `--json` or `--json-file`. `--credits` wraps any call with an account read before and after, which is how every cost below was verified.

## Account checks

| Fact | Value |
|---|---|
| Plan | Check `python3 $H account` for your plan tier |
| Search credits | Check `account` for current balance and reset date |
| Verification credits | Check `account` for the remaining balance |
| Discover | Check for `no_discover_access` before building a discovery workflow |
| Premium-gated Discover filters | Verify plan access to `similar_to`, `technology`, `year_founded`, `funding`, `limit` and `offset` |
| Email accounts connected | Sending requires an authorized connected account |
| Connected apps (CRM push) | Check authorized integrations before syncing |


Budget search and verification credits separately. Design every workflow so the free endpoints do the discovery and the credit endpoints only fire on a shortlist.

## Credit model

One "search" credit is charged per successful call on the billable endpoints. "Successful" means at least one result: an empty Domain Search page, an Email Finder that finds nothing and a Verifier that returns 202 while still working do not charge (202 polls count once).

| Endpoint | Cost | Verified how |
|---|---|---|
| Discover, Discover People, saved searches | free | credits unchanged across 5 calls |
| Domain Count, Domain Finder, Domains Suggestion | free | docs, Domain Count probed |
| Multi-Domain Search (masked rows) | free | probed |
| Multi-Domain Search reveal | 1 search credit per personal email, 1 per domain for all its generic emails, re-reveals free within the period | docs |
| Domain Search | 1 search credit per query returning results, paginated pages are new queries | docs |
| Email Finder, Email Finder (found only) | 1 search credit when an email is returned, nothing otherwise | docs |
| Email Verifier | 1 verification credit | docs |
| Email Insight | free, no auth needed | docs |
| Email Count | free | docs |
| Company Enrichment | 1 search credit | probed |
| Email (person) Enrichment, Combined Enrichment | assume 1 search credit each, same family as Company Enrichment, not probed | inference |
| Leads, Leads Lists, folders, tags, custom attributes, companies, company lists, bulk ops | free | docs |
| Lookalikes (company list seed) | free, but 403 if not enabled on plan, untested (needs a static company list) | docs |
| Sequences, follow-ups, message templates, messages, email accounts | free API calls, sending uses the email account's daily limit | docs |
| Account, Account Stats, Usage, Usage History, Team, API keys, Webhooks, Feedback, Logos | free | docs, account probed |

`GET /v2/usage/history` lists every credit-consuming request for two years (product, source, credits, who). Use it to audit where search credits went before spending more.

## Rate limits

| Endpoint | Limit |
|---|---|
| Discover | 5 req/s, 50 req/min |
| Domain Search, Email Finder, Email Count, all Enrichment | 15 req/s, 500 req/min |
| Email Verifier | 10 req/s, 300 req/min |

403 means rate limit hit. 429 means quota exhausted. 451 means the person asked Hunter to stop processing them: drop the record, do not retry, do not store.

## Endpoint catalogue

Base `https://api.hunter.io/v2`. Responses are `{data, meta}` or `{errors:[{id, code, details}]}`.

### Company discovery (all free)

| Call | What it does |
|---|---|
| `POST /discover` | Companies matching filters or a natural-language `query`. Max 100 per page, `offset` up to 10000. Returns only `domain`, `organization`, `emails_count`. `meta.filters` echoes what was applied: when a filter is missing there, Hunter dropped it silently. |
| `GET /discover/people` | Same filters, same rows, plus `meta.total_emails` across all matches. Sizes reachable people before you spend. |
| `GET/POST/DELETE /discover/views` | Save and reuse filter sets. |
| `GET /domain-count` | Count of domains for `categories`, `technologies`, `languages`, `popularity`, `has`. Real estate category is `real_estate`. |
| `GET /domain-finder?company=` | Company name to domain, with `perfect_match=true` for one confident answer. |
| `GET /domains-suggestion?query=` | Older name-to-domain, 1 to 10 suggestions. |
| `GET /lookalikes?company_list_id=` | Seed a static company list, get up to 100 similar companies with `similarity_score`, `size`, `industry`. |

### Discover filter shapes (the ones we got wrong before)

```json
{
  "query": "natural language, optional if any filter is set",
  "organization": { "domain": ["a.com"], "name": ["Acme"] },
  "similar_to": { "domain": "example-icp.com" },
  "headquarters_location": { "include": [ { "country": "US", "state": "CA", "city": "San Diego" } ], "exclude": [] },
  "industry": { "include": ["Real Estate", "Leasing Residential Real Estate"], "exclude": [] },
  "headcount": ["1-10", "11-50"],
  "company_type": { "exclude": ["government agency", "non profit", "educational", "public company"] },
  "keywords": { "match": "any", "include": ["property management"], "exclude": [] },
  "technology": { "match": "any", "include": ["hubspot"] },
  "year_founded": { "from": 2005, "to": 2024 },
  "funding": { "series": ["seed"], "amount": { "from": 0, "to": 5000000 }, "date": { "from": "2020-01-01" } },
  "job_openings": { "hiring": true, "department": ["operations"], "job_title": { "include": ["property manager"] }, "posted_date": "last90d" },
  "limit": 100, "offset": 0
}
```

- `headcount` is always an array of the enum strings `1-10`, `11-50`, `51-200`, `201-500`, `501-1000`, `1001-5000`, `5001-10000`, `10001+`. A bare string is dropped.
- `technology` is singular and an object; `technologies` is ignored. Slugs come from `hunter.io/files/technologies.json` (website fingerprints only, about 2000 of them: php, hubspot, salesforce, google-analytics). Internal tools like Slack, Linear, or vertical ERPs are not in it.
- `industry` names come from `hunter.io/files/industries.json`. Example values: `Real Estate`, `Commercial Real Estate`, `Leasing Residential Real Estate`, `Leasing Non-residential Real Estate`, `Real Estate Agents and Brokers`.
- `company_type` values: `educational`, `educational institution`, `government agency`, `non profit`, `partnership`, `privately held`, `public company`, `self employed`, `self owned`, `sole proprietorship`.
- `state` only with `country: "US"`; `city` always needs a `country`.
- Rows are ranked by how many emails Hunter holds for the domain, which correlates with size, so big companies float up inside any headcount band. Qualify with enrichment, not with rank.
- When paginating an AI `query`, re-send `meta.filters` as explicit filters so the set stays stable.

### Email discovery

| Call | Cost | Notes |
|---|---|---|
| `GET/POST /domain-search?domain=` | 1 per query with results | `limit` up to 100, `offset`, `type=personal|generic`, `seniority=junior,senior,executive`, `department=` (executive, it, finance, management, sales, legal, support, hr, marketing, communication, education, design, health, operations, product, research, consulting, administrative, procurement), `decision_maker=true`, `required_field=full_name,position,phone_number`, `verification_status=valid,accept_all,unknown`, `job_titles=`, `aggregations=true` for a department breakdown. `location` filter requires POST. Returns pattern, `accept_all`, per-email confidence, sources, verification. |
| `POST /multi-domain-search` | free | Filters across every company at once: `location` (ISO codes), `industry` (numeric ids, not exposed in the public json), `headcount`, `company_type`, `founded_year`, `technology`, plus `department`, `seniority`, `type`, `decision_maker`, `verification_status`, `required_field`, `min_confidence`. Comma-separated multi-values. Rows show name initial, position, department, seniority, domain, company name and `reveal_handle`; the email stays hidden. Cursor pagination via `search_after`, 100 per page, 10000 max. `per_domain=true` gives counts per domain. Probed: US, 11-50, executive department and seniority returned 309697 rows, zero credits. There is no keyword filter, so seed it with a domain list or use industry ids. |
| `POST /multi-domain-search/reveal` | 1 per personal email, 1 per domain of generics | Up to 100 handles per call. `meta.credits_charged` is authoritative. 429 up front if balance is short. Cheapest way to buy exactly the decision-maker emails you want. |
| `GET /email-finder` | 1 when found | `domain` or `company` or `linkedin_handle`, plus `first_name`+`last_name` or `full_name`. `max_duration` 3 to 20 s. Auto-verified, `score`, `sources`. `/email-finder/found` returns only web-found addresses, never inferred. |
| `GET /email-verifier?email=` | 1 verification | `status`: valid, invalid, accept_all, webmail, disposable, unknown. 20 s budget, 202 means poll again, 222 means remote SMTP misbehaved, retry later. |
| `GET /email-insight?email=` | free, no key needed | gibberish, pattern known, mx, disposable, webmail. Cheap pre-filter before spending a verification. |
| `GET /email-count?domain=` | free | totals by department and seniority. |

### Enrichment (1 search credit each)

| Call | Returns |
|---|---|
| `GET /companies/find?domain=` | name, description, `tags` (e.g., vertical and sub-vertical descriptors), industry with GICS/SIC/NAICS, `metrics.employees` band and `employeesCount`, founded year, street address, city, state, phone, LinkedIn handle, email provider, website `tech`, funding rounds, parent domain. This is the qualifier Discover lacks. |
| `GET /people/find?email=` or `linkedin_handle=` | name, location, employment title and seniority, social handles, phone if known. 404 when unknown. |
| `GET /combined/find?email=` | person plus company in one call. |

`clearbit_format` flag returns Clearbit-shaped JSON for existing integrations.

### Leads and lists (all free, our CRM of record is still Attio)

- `GET/POST/PUT/DELETE /leads`, `PUT /leads` upserts by email, `PUT /leads/bulk` upserts up to 100 with per-row status, `POST /leads/bulk/move`, `POST /leads/bulk/delete`.
- `GET /leads/exist?email=` and `GET /leads/bulk/exist?emails[]=` for dedupe, free.
- Rich filters on list: `sending_status[]`, `verification_status[]`, `department[]`, `tags[]`, `campaign_ids[]`, `confidence_score[from|to]`, date ranges, `location[country][include][]`, `custom_attributes[slug]`, `query`. `limit` up to 1000, `offset` to 100000.
- `POST /leads/:id/enrich` fills empty fields in place from Hunter data, free.
- `GET/POST/PUT/DELETE /leads_lists` (alias `/leads-lists`), only `static` lists accept saved leads. Folders at `/leads_lists/folders`, favorites at `/leads_lists/:id/favorite`.
- Tags: `/tags`, attach with `POST /leads/:id/tags` (`tag_id`), detach `DELETE /leads/:id/tags/:tag_id`.
- Custom attributes: `/leads_custom_attributes`, referenced by slug in lead payloads; unknown slug is a 422.
- Companies workspace: `/companies` (domain must exist in Hunter's DB), `/company-lists` static or dynamic with filters, `/company-lists/:id/companies`, `/company-tags`, bulk move, copy, delete, tag under `/companies/bulk/*`.
- `POST /connected-apps/:id/push` syncs leads to HubSpot, Salesforce, Pipedrive, Zoho or Zapier.  Do not connect HubSpot without the owner: HubSpot is a contactability overlay, not the product database, and Attio is where YourProduct outreach lives.

### Sequences and sending (API calls are free)

- `/sequences` (legacy alias `/campaigns`): create draft (`name`, `email_account_ids`, `schedule_days` zero-indexed from Monday, `schedule_time_start`, `schedule_time_end`, `tracked`, `add_unsubscribe_link`, `bcc_recipient`, `start_at`), follow-ups CRUD with `{{first_name:"there"}}` fallbacks (every attribute needs one or the step is rejected), `pause`, `resume` (DELETE pause), `archive`, `test`, `stats`, `recipients` add up to 50 by `emails` or `lead_ids`, cancel, `start`.
- `/message-templates` CRUD. `/messages` read-only list of sent messages, `POST /messages` sends one email through a connected account with an `Idempotency-Key`.
- `/email-accounts` list, settings, `health-report`, `usage`, `capacities`, `warmup-report`, `/email-accounts/:id/sequences`.
- Sending requires a connected account. Do not connect one without explicit authorization. All YourProduct outbound is staged as a Gmail Approve card for the owner's tap; Hunter sequences would bypass the gate and are out of bounds.

### Account and admin (free)

`/account`, `/account-stats`, `/usage`, `/usage/history`, `/team/members`, `/api-keys` (create shows the token once, keep at least one), `/webhooks` (events: lead.created via Zapier only, message.sent, message.read, message.clicked, message.replied, export.completed, import.completed, sequence.paused, sequence.resumed), `POST /feedback` to report API problems to Hunter, `GET https://logos.hunter.io/<domain>` for a logo image with no auth. Remote MCP at `https://mcp.hunter.io/mcp` with `X-API-KEY` header exists; not configured here, the Python helper covers parity for Claude Code and Codex.

## Phone numbers

- Company office line: `/companies/find` returns `phone` plus `site.phoneNumbers`, 1 search credit. In testing, it returned the same office line listed on the company homepage. A free homepage scrape found the office line for 4 of 5 SMB test sites, so scrape first and spend the credit only as a fallback.
- Person phones: Multi-Domain Search masked rows carry `phone_number_exists` for free; `required_field=phone_number` filters to them. Coverage varies by company size and country, so try a small sample first.
- Compare contact providers on a small approved sample before paying for one.

## YourProduct plays (ranked by value per credit)

1. **Lookalike sweep, zero credits.** `POST /discover` with `similar_to: {domain: <known good YourProduct customer or ICP account>}`, `headquarters_location` US, `headcount ["1-10","11-50"]`, exclude public, government, non profit. Seeding with one strong customer domain returns dozens of closely matched lookalike accounts in the same vertical. Repeat per seed customer. Cross-check against Attio before any outreach.
2. **Filtered sweep, zero credits.** Filter by target industry, `keywords`, target `headcount` band (e.g., 11-50), US, and exclude public and government. Take the low-email-count tail as the small-operator band. Use `/discover/people` to size reachable contacts first.
3. **Qualify the shortlist, 1 credit each.** `GET /companies/find?domain=` gives employee count, description, tags, city and state. Only spend on domains that survived a free pass. Pace spend against your annual search credit budget.
4. **Buy exactly the right emails, 1 credit each.** `/multi-domain-search` masked with `department=executive` or `management`, `seniority=executive`, `decision_maker=true`, then reveal only the owner or operations lead per company. Or `email-finder` when Apollo already gave the name. Verify each address before adding it to Attio.
5. **Hygiene, free or verification credits.** `email-insight` and `email-verifier` on every address before a Gmail send. 

Use Apollo for list building when technology, revenue and location filters matter. Hunter can help discover similar companies and validate selected contacts.

## Hard rules

- No spend, no plan upgrade, no credit pack. The payment gate applies; report price and link only if asked.
- Never connect an email account, a CRM, or Zapier to Hunter without the owner's explicit instruction. Sending stays in the gated Gmail path.
- Leads written to Hunter are scratch. Attio is the record of truth for YourProduct outreach; check Attio before adding anyone to a list.
- Respect 451 `claimed_email`: drop the person everywhere, no retry, no storage.
- Never present an inferred Email Finder result as verified. Label verified, likely pattern-based, or not found.
- Check `meta.filters` after every Discover call; a missing filter means Hunter dropped a malformed one.
- Log every credit-spending batch in the relevant YourProduct note with credits before and after.

## References

- Live docs: `https://hunter.io/api-documentation/v2`, OpenAPI at `https://hunter.io/openapi.json` (182 operations).
- Catalogs: `https://hunter.io/files/industries.json`, `https://hunter.io/files/technologies.json`.

- Email hygiene rules: `x_System/Skills/utilities/hunter/SKILL.md`.
