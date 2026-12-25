---
name: customer-research
description: YourCompany customer research assistant. Resolves the right org in DIM_ORGANIZATIONS, validates billing in ChartMogul, and produces a full customer profile: ARR/plan/health, workflow usage, team map, HubSpot CRM context, plus company/person news, events, updates, and relevant content.
user-invocable: true
argument-hint: "[company name]"
allowed-tools: Read, Bash, Grep, Glob, ToolSearch
deps: [saas-analyst, chartmogul-api]
version: 1.7
last_updated: 2026-12-20
---

> **Credentials note:** Credentials are now stored in macOS Keychain (service `<keychain-service>`). Read them via `x_System/Scripts/get-secret.sh <name>` rather than reading plaintext files directly. See [[Secrets Management]] for the canonical pattern.

# Customer Research Skill

**Invocation:** `/customer-research [company name]`
**Category:** domain

Looks up a YourCompany customer by name and returns a complete profile. Resolve the correct organization in the configured analytics source first, then validate subscription state and billing history against the billing system. Use Metabase and the ChartMogul API if configured. This skill must also profile how the customer uses YourCompany, which teams and people are involved, and what the designated CRM says about the account.

> **CRM system of record:** Use the designated CRM for deals, renewals, expansions, account owner and CSM. If HubSpot has replaced Salesforce, treat Salesforce records as historical and use **HubSpot** (deals via `python3 x_System/Skills/utilities/api/hubspot/scripts/hubspot_deals.py search --query "<company>"`; company owner and CSM on the HubSpot company record). If the `SALESFORCE_*` columns in `DIM_ORGANIZATIONS` (name, CSM, account manager, URL) are frozen at cutover, use `SALESFORCE_NAME` only as a matching alias and label any Salesforce-sourced owner or link as historical. Do not query a retired Salesforce instance for current account information. Canonical: `Atlas/Reference/CRM System of Record.md`.

## Execution Standard (No Shortcut Mode)

When invoked, run a full customer profile pass, not just a yes/no customer check.

Required coverage on every run:
1. Organization resolution in the configured analytics source (`DIM_ORGANIZATIONS` if using this Metabase schema)
2. Billing and subscription validation in the configured billing system (ChartMogul if used)
3. Process usage and workflow/process signal extraction
4. Team and people mapping ("who is in there")
5. HubSpot company/contact/deal lookup (deals are the system of record: open, renewal and closed deals with owner and stage)
6. Vault meetings context
7. Revenue history and expansion/contraction timeline
8. Customer tenure and renewal window
9. Dropbox Sign agreement history, including order forms, SOWs, renewals, and NDAs

### Required Intelligence Coverage (must run)

Every customer-research run must also include:
1. Company news and notable events
2. Attendee/person-specific updates and news
3. Relevant public content (press, interviews, posts, talks, podcasts, videos)
4. Dated updates that could affect customer health, expansion, risk, or call strategy

If a category has no reliable results, mark `no-hit` and include the exact searches executed.

If any required source is blocked, label it as `blocked` with exact reason and keep going.

---

## CRITICAL: Data Model Knowledge

### Primary lookup table: DIM_ORGANIZATIONS

`ANALYTICS.DIM_ORGANIZATIONS` is the master customer table. One row per organization. 250+ columns covering every dimension of an account.

**DO NOT query `FCT_REVENUE` by name.** FCT_REVENUE has no NAME column. It only has ORGANIZATION_ID. Always resolve the name to an org ID via `DIM_ORGANIZATIONS` first, then join if needed.

**Key identifying fields:**
- `ORGANIZATION_ID` - UUID, primary key, used in FCT_REVENUE joins
- `NAME` - what the org named themselves on signup (can be anything, e.g., "Documents", "My Company")
- `YOURCO_ORG_NAME` - same as NAME usually
- `SALESFORCE_NAME` - what the sales team calls them in Salesforce (often more accurate for companies)
- `CB_COMPANY_NAME` - Clearbit-enriched company name
- `EMAIL_DOMAIN` - domain of the creator's email
- `WEBSITE` - company website
- `CB_COMPANY_DOMAIN` - Clearbit company domain

**Search across all name fields simultaneously:**
```sql
WHERE LOWER(NAME) LIKE '%{query}%'
   OR LOWER(SALESFORCE_NAME) LIKE '%{query}%'
   OR LOWER(CB_COMPANY_NAME) LIKE '%{query}%'
   OR LOWER(EMAIL_DOMAIN) LIKE '%{query}%'
   OR LOWER(WEBSITE) LIKE '%{query}%'
   OR LOWER(CB_COMPANY_DOMAIN) LIKE '%{query}%'
```

### Multiple-org problem

One company can have multiple orgs in DIM_ORGANIZATIONS (e.g., a churned trial from 2019 and an active account from 2017). Always sort by `ARR DESC` and check `ACCOUNT_STATUS`. Prefer `ACCOUNT_STATUS = 'Customer'` with `MRR > 0`.

**ACCOUNT_STATUS values:**
- `Customer` - active paying customer
- `FreeCancelled` - trialed and cancelled, never paid
- `Churned` - was paying, now cancelled
- `FreeTrial` - currently in trial

**SUBSCRIPTION_STATUS values:**
- `active` - subscription is active
- `canceled` - subscription cancelled
- `trialing` - in free trial

### If using Metabase, check silent empty results

If a column doesn't exist, Metabase returns `cols: []` and `rows: []` with no error. Always validate column names before concluding "no results." Use this file as a schema reference if it matches your warehouse.

---

## Lookup Workflow

When asked "is [company] a customer?" or "look up [company]":

1. Run the fuzzy name search query below
2. If multiple results: present all, flag the active one(s) with ARR > 0
3. If no results: try domain-only search (e.g., search `companyabc` if `company abc` fails)
4. Resolve the best matching customer in ChartMogul and pull customer, subscription, and invoice data
5. Build product-usage and workflow/process profile from YourCompany data
6. Build people/team profile and ownership map
7. Pull HubSpot company/contact/deal context
8. Format as a full customer card (see template below)
9. If asked for revenue history beyond ChartMogul detail, join with FCT_REVENUE using the ORGANIZATION_ID

### Verdict Contract (required output)

Every run must end with a machine-readable verdict block:

```markdown
### Customer Verdict
- status: Existing customer | Former customer | Not a customer | Ambiguous
- confidence: High | Medium | Low
- primary_evidence: DIM_ORGANIZATIONS | ChartMogul | Both | Blocked
- matched_org_ids: [org ids]
- matched_chartmogul_customers: [customer uuids or names]
- conflict_notes: [none or mismatch details]
```

`Not a customer` is only allowed if:
- no active DIM_ORGANIZATIONS customer rows are found, and
- no active ChartMogul customer is found for company domain, company name, or known attendee emails, and
- required systems were queried successfully (not blocked).

### Step 1: Fuzzy lookup query

```python
import urllib.request, json

METABASE_URL = 'https://your-service.metabaseapp.com'
import subprocess
API_KEY = subprocess.run(['x_System/Scripts/get-secret.sh', 'metabase-api-key'], capture_output=True, text=True, check=True).stdout.strip()

def lookup_customer(query):
    sql = f"""
    SELECT
        ORGANIZATION_ID,
        NAME,
        SALESFORCE_NAME,
        EMAIL_DOMAIN,
        ACCOUNT_STATUS,
        SUBSCRIPTION_STATUS,
        MRR,
        ARR,
        YOURCO_SEGMENT,
        PLAN_NAME,
        PLAN_INTERVAL,
        NUM_SEATS_PURCHASED,
        CUSTOMER_SUCCESS_TIER,
        SALESFORCE_CSM_NAME,
        FIRST_PAYMENT_AT,
        SUBSCRIPTION_CURRENT_PERIOD_END_AT,
        NEXT_PAYMENT_AT,
        TOTAL_CHARGES,
        HEALTH_SCORE,
        IS_ACTIVE_LAST_30_DAYS,
        NUM_UNIQUE_BILLABLE_USER_LOGINS_LAST_30_DAYS,
        LAST_LOGIN_AT,
        MAX_SEAT_UTILIZATION,
        NUM_CHECKLISTS_LAST_30_DAYS,
        NUM_CHECKLISTS_TOTAL,
        NUM_TASKS_CHECKED_TOTAL,
        AVG_NPS_RATING,
        LAST_NPS_SCORE_AT,
        LAST_QBR_AT,
        CB_INDUSTRY,
        CB_EMPLOYEES,
        CB_COMPANY_DESCRIPTION,
        COUNTRY,
        ACCOUNT_OVERVIEW_URL,
        SALESFORCE_URL,
        CHARTMOGUL_URL,
        INTERCOM_URL,
        CREATED_AT,
        AGE
    FROM ANALYTICS.DIM_ORGANIZATIONS
    WHERE LOWER(NAME) LIKE '%{query.lower()}%'
       OR LOWER(SALESFORCE_NAME) LIKE '%{query.lower()}%'
       OR LOWER(CB_COMPANY_NAME) LIKE '%{query.lower()}%'
       OR LOWER(EMAIL_DOMAIN) LIKE '%{query.lower()}%'
       OR LOWER(WEBSITE) LIKE '%{query.lower()}%'
       OR LOWER(CB_COMPANY_DOMAIN) LIKE '%{query.lower()}%'
    ORDER BY ARR DESC, FIRST_PAYMENT_AT DESC NULLS LAST
    """
    data = json.dumps({"database": 2, "type": "native", "native": {"query": sql}}).encode()
    req = urllib.request.Request(f'{METABASE_URL}/api/dataset', data=data,
        headers={'Content-Type': 'application/json', 'x-api-key': API_KEY})
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read())
    cols = [c['name'] for c in result['data']['cols']]
    return cols, result['data']['rows']
```

### Step 1.5: Dropbox Sign agreements (always run)

Search the customer name, every domain and the main contacts. `python3 x_System/Skills/utilities/api/dropbox-sign-api/scripts/dropbox_sign.py lookup "<company>" <domain> <email>` lists every YourCompany agreement with them (order forms, SOWs, NDAs, consulting and partner agreements): status, who signed and on what date, and the request id. `files <id>` saves the signed PDF to `x_System/Attachments/Dropbox Sign/`. Calls queue themselves, so never run lookups in parallel by hand. Details: `utilities/api/dropbox-sign-api/SKILL.md` "Research and legal lookups". Put each agreement in the profile (order forms, SOWs, renewals, NDAs) with its signed date. A missing order form for a paying customer is worth one line in the verdict, not a conclusion.

### Step 2: ChartMogul lookup (always run)

After identifying the likely active org in `DIM_ORGANIZATIONS`, always use the `chartmogul-api` skill to cross-check billing and subscription truth. Prefer matching by `EMAIL_DOMAIN` first, then fall back to company name if needed.

Minimum required calls:

- **Search customer**: `cm_get("/customers", {"email": f"@{email_domain}"})` or search by company name when domain is missing
- **Search by known attendee emails** (when available from call-prep): `cm_get("/customers", {"email": "[attendee_email]"})` for each attendee email
- **Fetch customer**: `cm_get(f"/customers/{customer_uuid}")`
- **Subscriptions**: `cm_get(f"/customers/{customer_uuid}/subscriptions")`
- **Invoices**: `cm_get(f"/customers/{customer_uuid}/invoices")`

Use ChartMogul to confirm:
- current status (`Active`, `Cancelled`, etc.)
- customer-since date
- current MRR / ARR from the billing system
- active plan(s), billing cycle, quantity, and start/end dates
- recent invoice cadence and payment history

If ChartMogul and `DIM_ORGANIZATIONS` disagree, call out the mismatch explicitly and treat ChartMogul as the source of truth for subscription and billing state, while still using `DIM_ORGANIZATIONS` for product usage and CS health fields.

Classification precedence:
- Active DIM_ORGANIZATIONS customer row and active ChartMogul billing: `Existing customer` (High confidence).
- Active signal in either DIM_ORGANIZATIONS or ChartMogul only: `Ambiguous` (Medium confidence) unless conflict is resolved.
- Historical only (churned/cancelled, no active billing): `Former customer`.
- No signal in either system with successful queries: `Not a customer`.

### Step 3: Process and Product Usage Profile (always run)

Use the active `ORGANIZATION_ID` and extract how they are using YourCompany now.

Minimum required usage signals:
- `NUM_CHECKLISTS_LAST_30_DAYS`
- `NUM_CHECKLISTS_TOTAL`
- `NUM_TASKS_CHECKED_LAST_30_DAYS`
- `NUM_TASKS_CHECKED_TOTAL`
- `NUM_ACTIVE_TEMPLATES`
- `NUM_AUTOMATIONS_TOTAL`
- `NUM_UNIQUE_BILLABLE_USER_LOGINS_LAST_30_DAYS`
- `NUM_SEATS_PURCHASED`
- `MAX_SEAT_UTILIZATION` and `PAID_SEAT_UTILIZATION`

Interpretation requirement:
- Summarize primary usage pattern (for example, high run volume with low template breadth, or broad template base with low run cadence).
- State likely process categories in use based on available data plus vault/CRM evidence.
- Flag adoption risks (seat underutilization, activity drop, low active templates, stale logins).
- Explicitly list top workflow families (for example: onboarding, compliance, finance ops, vendor management) with evidence.

### Step 4: People and Team Map (always run)

Build a "who is in there" profile using these sources, in order:
1. HubSpot company owner, CSM and deal owners (current), then `DIM_ORGANIZATIONS` fields (`CREATOR_EMAIL`, CS tier; `SALESFORCE_CSM_NAME` and `SALESFORCE_ACCOUNT_MANAGER_NAME` are historical after CRM migration)
2. ChartMogul customer attributes (`sign_up_email`, `sign_up_name`, account manager, usage-related custom attributes)
3. HubSpot contacts associated to the company/domain
4. Vault meetings and known attendee emails from call-prep (if provided)

Output requirement:
- Named/identified champions, operators, decision-makers (or best-known proxies)
- Team hypothesis (for example, finance ops, compliance, people ops) with confidence
- Gaps: unknown key stakeholders that still need identification
- Most active users: provide top known active users by available signal, with date window and source.
- If user-level telemetry is unavailable in this runtime, mark it as `blocked` and provide best-known proxies from CRM, meeting attendance, and creator/admin fields.

### Step 5: HubSpot CRM Context (always run)

Use `mcp__claude_ai_HubSpot__search_crm_objects` for:
- `companies` by company/domain
- `contacts` tied to the company
- `deals` tied to the company

Capture:
- Lifecycle stage
- Open/closed deals and recent activity
- Key contacts and titles
- Owner(s) and next/overdue tasks

If HubSpot is unavailable, mark `blocked` with exact reason.

### Step 5b: News, Events, Updates, and Content (always run)

Use web search and available internal context to collect:
- recent company news (announcements, launches, partnerships, leadership changes)
- notable events relevant to account trajectory (market, regulatory, strategic)
- attendee/person updates (role changes, interviews, posts, public mentions)
- public content artifacts (press releases, blogs, podcasts, talks, videos)

Minimum query set:
- `"[Company Name]" news 2025 OR 2026`
- `"[Company Name]" funding OR partnership OR launch OR acquisition`
- `"[Attendee Name]" "[Company Name]" news OR interview OR podcast OR post`
- `site:linkedin.com/company "[Company Name]"`

Output requirement:
- at least 2 company-level items and 1 person-level item when available
- date and source for each item
- one-line relevance note for call/customer strategy

### Step 6: Revenue and Expansion History (always run for Existing/Former/Ambiguous)

```sql
SELECT MONTH, MRR, MOVEMENT_TYPE, MRR_DIFF_FROM_LAST_MONTH
FROM ANALYTICS.FCT_REVENUE
WHERE ORGANIZATION_ID = '{org_id}'
ORDER BY MONTH DESC
LIMIT 36
```

Required output from this step:
- Customer since date and tenure
- 12 to 36 month MRR trajectory summary
- Expansion events (plan/seat increases, MRR up-movements)
- Contraction events (downgrades, seat reductions, MRR down-movements)
- Churn/reactivation signals when present
- Current renewal window or next billing anchor

### Step 7: Gong/HubSpot activity (optional, if asked about recent conversations)

```sql
SELECT STARTED_AT, TITLE, DURATION_SECONDS
FROM ANALYTICS.STG_GONG__CALLS
WHERE LOWER(ACCOUNT_NAME) LIKE '%{query}%'
ORDER BY STARTED_AT DESC
LIMIT 5
```

### Step 8: Vault Meetings Check (always run)

Grep `Efforts/Work/Meetings & Sessions/` for meeting notes involving this customer. Search by company name and any known contact names. These notes may contain QBR notes, demo call summaries, strategic conversations, or Attio, HubSpot, or Gong recordings.

Also check HubSpot associated calls for the company and known contacts. If `hs_call_has_transcript=true`, fetch the recording review transcript per `x_System/Skills/utilities/api/hubspot/SKILL.md`.

Also check the Google Meet "Meet Recordings" shared-drive folder (id `GOOGLE_FILE_ID`, WORK account `you@company.example`): `python3 x_System/Skills/utilities/call-recordings/scripts/meet_recordings.py list --hours 720 --json`, then match by title/time/attendee against this customer. Prefer the "Notes by Gemini" Doc for text (read via `docs_to_md.py <doc-id> --account work`). These Gemini-notes Docs live in Drive and may not yet be filed to the vault Meetings folder. See `utilities/call-recordings` Phase F; canonical source list: `utilities/call-recordings/CALL_SOURCES.md`.

Also check Wispr Flow background meeting notes: `python3 x_System/Skills/utilities/call-recordings/scripts/wispr_meetings.py search "<customer or contact>" --json` (then `show <id>` for full speaker-resolved summary, typed notes, and transcript; plus `wispr-flow` MCP for cross-device synced meetings).

If matches are found, include a "Vault Meetings" section in the customer card with filenames and dates.

### Step 9: ChartMogul deep dive (default, go deeper when useful)

Because ChartMogul is required for this skill, always inspect the returned customer, subscriptions, and invoices. Go deeper when the user asks questions like:

- "how long have they been a customer?"
- "what have they paid historically?"
- "did they churn and reactivate?"
- "what plan are they on and when did that change?"

For deeper billing history:

- inspect full subscription history from `cm_get(f"/customers/{customer_uuid}/subscriptions")`
- inspect invoice history from `cm_get(f"/customers/{customer_uuid}/invoices")`
- cross-reference customer UUID against relevant subscription events when needed

The `CHARTMOGUL_URL` field in `DIM_ORGANIZATIONS` links directly to the customer's ChartMogul page if you prefer the UI.

---

## Customer Card Format

Present results as a clean card. Use the active org (highest ARR, ACCOUNT_STATUS = 'Customer').

```
## [Company Name]
**Status:** Customer / Churned / Trial
**ARR:** $X,XXX | **MRR:** $XXX | **Plan:** [Plan Name] ([interval])
**Seats:** XX purchased | **Seat utilization:** XX%
**Customer since:** [FIRST_PAYMENT_AT] ([AGE] days)
**Next renewal:** [NEXT_PAYMENT_AT]
**Lifetime charges:** $XX,XXX

**Health**
- Health score: X.XX | Active last 30 days: Yes/No
- Billable logins (L30D): XX | Last login: [date]
- Checklists (L30D): XX | Total: XX | Tasks checked total: XX,XXX
- NPS: X.X avg | Last QBR: [date]

**Process Usage Snapshot**
- Active templates: XX | Automations configured: XX
- Seat utilization: XX% max | XX% paid
- Usage pattern: [short interpretation of how they run work in YourCompany]
- Workflow families in use: [top workflow categories + evidence]
- Adoption risk flags: [none or list]

**Account team**
- CSM: [HubSpot company CSM/owner; Salesforce CSM only if labelled historical] | CS Tier: [CUSTOMER_SUCCESS_TIER]

**People and Team Map**
- Known users/champions: [names/emails]
- Most active users (L30D/L90D if available): [names/emails/role or blocked reason]
- Decision-makers or executive sponsors: [names if known]
- Team(s) likely owning workflows: [team hypothesis + confidence]
- Unknown roles to identify: [list]

**Customer Tenure and Commercial History**
- Customer since: [date] | Tenure: [duration]
- Current plan and billing interval: [plan]
- Revenue trajectory (12 to 36 months): [up/down/flat + key changes]
- Expansion events: [dated list]
- Contraction/churn/reactivation events: [dated list]
- Next renewal/billing anchor: [date]

**Dropbox Sign Agreements**
- [Agreement title]: [complete|pending|declined] | Created: [date] | Signed: [date or pending]
- Signers: [name, email, status]
- Source: [Dropbox Sign request id, or no-hit|blocked with reason]

**HubSpot CRM Snapshot**
- Lifecycle stage: [stage or unknown]
- Active deals: [count + brief]
- Key contacts: [names/titles]
- Owner and next action: [owner/task or unknown]

**News, Events, and Updates**
- Recent company news with dates
- Notable events with dates
- Person-specific updates (attendees, champions, decision-makers) with dates
- Why these items matter for customer strategy now

**Public Content**
- Key content artifacts (blog, press, interview, podcast, talk, post)
- One-line takeaway per item

**Company**
- Industry: [CB_INDUSTRY] | Size: [CB_EMPLOYEES] employees | Country: [COUNTRY]
- [CB_COMPANY_DESCRIPTION truncated to 100 chars]

**Links**
- [Account overview]([ACCOUNT_OVERVIEW_URL])
- [Company and deals]([CRM record URL])
- [Salesforce, historical only]([SALESFORCE_URL])
- [ChartMogul]([CHARTMOGUL_URL])
```

Include the `Customer Verdict` block directly below the customer card on every run.

### Completion Contract (required)

A run is complete only when all are present:
1. Customer verdict block
2. Billing truth (reconcile billing and analytics records)
3. Process usage snapshot
4. People and team map
5. HubSpot CRM snapshot (or explicit blocked reason)
6. Vault meetings check result
7. News, Events, and Updates section
8. Public Content section
9. Customer tenure and commercial history section
10. Dropbox Sign agreement history, or an explicit `no-hit` or `blocked` result

If ACCOUNT_STATUS is not 'Customer' (churned, trial, etc.), lead with a clear callout:
> **Not a current customer.** [ACCOUNT_STATUS] since [SUBSCRIPTION_CANCELED_AT]. Lifetime charges: $[TOTAL_CHARGES].

---

## Multiple Orgs Disambiguation

If multiple rows returned for the same company name, present them in a disambiguation table before showing the full card:

```
Found [N] orgs named "[query]":

| Org ID | Status | ARR | First Payment | Last Login |
|--------|--------|-----|---------------|------------|
| [short ID] | Customer | $X,XXX | [date] | [date] |
| [short ID] | Churned | $0 | never | [date] |

Showing full profile for the active account ([short ID]). Let me know if you want details on another.
```

---

## Key DIM_ORGANIZATIONS Fields Reference

### Identity
| Field | Description |
|-------|-------------|
| ORGANIZATION_ID | UUID primary key. Use for FCT_REVENUE joins. |
| NAME | Self-reported org name (often just the team workspace name) |
| SALESFORCE_NAME | Salesforce account name (usually cleaner for companies) |
| CB_COMPANY_NAME | Clearbit enriched company name |
| EMAIL_DOMAIN | Creator email domain |
| CREATOR_EMAIL | Email of account creator |
| ACCOUNT_OVERVIEW_URL | Direct link to the account overview dashboard, if configured |

### Subscription
| Field | Description |
|-------|-------------|
| ACCOUNT_STATUS | Customer / Churned / FreeCancelled / FreeTrial |
| SUBSCRIPTION_STATUS | active / canceled / trialing |
| MRR | Current MRR (from ChartMogul) |
| ARR | Current ARR (MRR x 12) |
| STRIPE_MRR | MRR from Stripe (may differ slightly from ChartMogul MRR) |
| PLAN_NAME | Full plan name string |
| PLAN_LEVEL | enterprise / standard / null |
| PLAN_INTERVAL | year / month |
| NUM_SEATS_PURCHASED | Contracted seats |
| FIRST_PAYMENT_AT | Date of first payment |
| SUBSCRIPTION_CURRENT_PERIOD_END_AT | Current period end (renewal date) |
| NEXT_PAYMENT_AT | Next payment date |
| TOTAL_CHARGES | Lifetime charges in Stripe |
| YOURCO_SEGMENT | ARR bucket (ARR>=1200 / ARR<1200) |
| YOURCO_ACCOUNT_TYPE | SMB / Velocity / Enterprise |

### Health and Engagement
| Field | Description |
|-------|-------------|
| HEALTH_SCORE | 0.0-1.0 composite health score |
| IS_ACTIVE_LAST_30_DAYS | Boolean |
| NUM_UNIQUE_BILLABLE_USER_LOGINS_LAST_30_DAYS | Paid user logins in last 30 days |
| LAST_LOGIN_AT | Most recent login across any user |
| MAX_SEAT_UTILIZATION | % of purchased seats that have ever logged in |
| PAID_SEAT_UTILIZATION | % of purchased seats active recently |
| AVERAGE_CHECKLISTS_PER_DAY | All-time average |
| AVERAGE_CHECKLISTS_PER_DAY_LAST_30_DAYS | Trailing 30 days |
| NUM_CHECKLISTS_TOTAL | Total checklists ever created |
| NUM_CHECKLISTS_LAST_30_DAYS | Checklists in last 30 days |
| NUM_TASKS_CHECKED_TOTAL | Total task completions ever |
| NUM_TASKS_CHECKED_LAST_30_DAYS | Task completions last 30 days |
| NUM_ACTIVE_TEMPLATES | Templates with recent runs |
| NUM_AUTOMATIONS_TOTAL | Automations configured |

### NPS and CS
| Field | Description |
|-------|-------------|
| AVG_NPS_RATING | All-time average NPS score (0-10) |
| NUM_NPS_RESPONSES | Total NPS responses |
| LAST_NPS_SCORE_AT | Date of most recent NPS response |
| LAST_QBR_AT | Date of last QBR |
| SALESFORCE_CSM_NAME | Assigned CSM |
| SALESFORCE_ACCOUNT_MANAGER_NAME | Assigned AM |
| CUSTOMER_SUCCESS_TIER | CS Managed / Self-Serve / etc. |

### Company Intelligence (Clearbit)

These fields come from Clearbit enrichment stored in DIM_ORGANIZATIONS. For real-time enrichment beyond what's cached here, use the Clearbit API directly via `x_System/Skills/utilities/api/clearbit-api/SKILL.md` (company enrichment by domain returns live industry taxonomy, employee count, funding, tech stack, annual revenue, and more).

| Field | Description |
|-------|-------------|
| CB_COMPANY_NAME | Official company name |
| CB_COMPANY_DESCRIPTION | Company description |
| CB_INDUSTRY | e.g., "Capital Markets" |
| CB_INDUSTRY_GROUP | e.g., "Diversified Financials" |
| CB_EMPLOYEES | Employee count |
| CB_COMPANY_GEO_CITY / STATE / COUNTRY | Location |
| CB_RAISED | Total funding raised |
| CB_LINKEDIN / CB_TWITTER / CB_CRUNCHBASE | Social/profile links |

### External System Links
| Field | Description |
|-------|-------------|
| ACCOUNT_OVERVIEW_URL | Analytics dashboard for this account, if configured |
| SALESFORCE_URL | Direct Salesforce account link |
| CHARTMOGUL_URL | ChartMogul customer page |
| STRIPE_URL | Stripe customer page |
| INTERCOM_URL | Intercom company page |

---

## Important Gotchas

1. **FCT_REVENUE has no NAME column.** Always use DIM_ORGANIZATIONS for name-based lookups.

2. **Multiple orgs per company name.** Sort by ARR DESC, prefer ACCOUNT_STATUS = 'Customer'.

3. **Metabase returns empty silently on bad column names.** If you get `cols: []`, the column doesn't exist. Check this schema.

4. **MRR in DIM_ORGANIZATIONS vs FCT_REVENUE.** DIM_ORGANIZATIONS.MRR is current from ChartMogul. FCT_REVENUE has monthly history. They should match for the current month but may differ slightly.

5. **STRIPE_MRR vs MRR.** STRIPE_MRR comes from Stripe. MRR comes from ChartMogul. ChartMogul MRR is the authoritative revenue figure (it handles multi-currency, deferred revenue, etc.).

6. **Seat swap noise in engagement metrics.** NUM_UNIQUE_USER_LOGINS_LAST_30_DAYS counts individual user logins. With seat-based pricing and employee turnover, this can fluctuate. Focus on trend over time rather than point-in-time values.

7. **Email domain search caution.** Searching by EMAIL_DOMAIN can surface orgs from individuals at large companies (e.g., searching "companyabc.example" may return individual workspaces instead of the main corporate account). Prefer NAME / SALESFORCE_NAME / CB_COMPANY_NAME for company lookups.

[[Work]]
