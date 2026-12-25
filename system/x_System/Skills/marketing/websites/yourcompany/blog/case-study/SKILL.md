---
name: yourco-blog-case-study
description: Customer case study sub-skill for the YourCompany blog. Active System Crawl across Attio, Gong, Slack, HubSpot, Salesforce, YourCompany workflows, vault, Gmail, Drive, Apollo, and web pulls all available customer data into a Customer Story Brief. Drafts against a 7-section spine. Case-study-specific featured-image pipeline (6 templates + customer logo). Brief-review and customer-approval gates. Refuses to ingest drafts containing placeholder quotes.
argument-hint: [customer identifier or supplementary inputs]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, Bash, Write, Edit, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*, mcp__connector__*, mcp__attio__*, mcp__slack__*, mcp__hubspot__*, mcp__apollo__*
deps: [marketing/websites/yourcompany/blog]
version: 1.2
last_updated: 2026-05-25
---

## P0: WordPress Access Scope

If you use WordPress, limit agent access to the approved `yourco-wordpress` MCP tools (posts and pages) within their granted scope.

- In scope for us: the `yourco-wordpress` MCP tools only (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Request these changes from the site manager, never attempt them directly: themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Help centre changes are outside the `yourco-wordpress` MCP scope and should be requested through the site manager.
- Scope every job up front into MCP-supported content actions vs site-manager requests and say so before planning. Never propose a fix that requires theme, plugin or hosting access.
- Do not use any elevated or admin-level credentials to route around this access policy.

Detail: `Atlas/Reference/YourCompany WordPress Access Boundary.md`


# YourCompany Blog Case Study Sub-Skill

**YourProduct customer stories do not use this skill.** A YourProduct case study or customer story on product.example follows `x_System/Skills/marketing/websites/yourproduct-web/customer-story/SKILL.md` (product-customer-story), which links back here only for the system crawl and claims discipline.

Customer case study posts for company.example. Lives at the root URL pattern `company.example/case-study-{slug}/` (e.g., acme-corp, example-customer). Self-contained; a team member or agent with access to YourCompany reference files and MCP servers can execute this without additional context.

**Parent context:** This skill is a sub-skill of `yourcompany/blog/SKILL.md`. It is self-contained for execution. All WP mechanics (draft creation, payload validation, SEO/GEO checklist, internal links, publish) are specified inline below in Step 3. This file governs **content strategy, intake normalization, the case-study featured-image pipeline, and case-study-specific human gates**.

## Before Writing

Load these files from `Efforts/YourCompany/Marketing/` before drafting any case study:

1. `yourco-voice.md`
2. `yourco-positioning.md`
3. `yourco-facts.md`
4. `yourco-customer-stories.md`

Also load `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md`. When the case study describes how YourCompany integrated with the customer's stack, lead with the canonical phrase. Customer quotes that name Zapier/Tray/Power Automate are preserved as-is. The narrative framing YourCompany itself (intro, sidebars, CTA) uses the agentic lead.
5. `yourco-seo-keywords.md`

Also scan:
- `Efforts/Work/Create/blog/` for recent case-study working docs
- `Efforts/YourCompany/Marketing/Case Studies/` for prior published case-study structure

The most useful comparison reference is the most recent fully executed case-study draft with hero, inline images, quote cards, and preview URL all present. Use that as the operational bar, not just the written instructions.

## When to Use

Customer story with a quantified or qualitative outcome that warrants a long-form public reference. Triggered when a customer interview, completed YourCompany workflow run, Gong call, HubSpot call, or filled-out form is handed in and the ask is "turn this into a case study."

## Archetype

Case Study archetype. 800-1,100 words baseline. Up to 1,500 for tier-1 enterprise. Third person, reportorial. Quotes do the work. Customer is the protagonist; YourCompany appears in The Solution, named once at first mention with the linked anchor, then minimal.

## Hard Rules (Case-Study Specific)

These are the case-study hard rules. No exceptions.

```
NEVER lead with or highlight a very small headcount (P0 editorial rule):
  Avoid framing a small customer around tiny headcount unless customer size is the point of the story.
  Small customers are "a small team" (or "a growing team" when the record shows growth). No "solo", "alone",
  "one-person", "by themselves", and no headcount number at all, unless the customer's size is the approved point of the story.
  It must stay true: check the record for agents, staff or contractors before writing "team". Approved quotes are never edited
  to fix the impression; pick a different approved quote instead.

NEVER use a metric in the published post that is not flagged "verified" in the Customer Story Brief.
  Directional metrics get [TBD] in the draft and must be replaced or removed before publish.

NEVER stop at the customer's raw phrasing if a stronger derived metric can be calculated
cleanly from verified inputs.
  The skill should derive the most decision-useful framing available from verified source
  numbers: percentage reduction, absolute hours or days saved, per-unit savings, throughput
  increase, faster time-to-value, or avoided spend. Derived metrics are allowed only when:
  1. every source number is verified
  2. the math is explicit and reproducible
  3. any unit conversion assumptions are logged in the working doc
  4. the final claim does not overstate certainty

NEVER drop one end of a verified customer range to cherry-pick a more favorable endpoint
in public framing.
  If a customer gives a range (e.g., "3 to 4 months"), preserve the full verified range
  unless the customer explicitly approves a specific point figure. Record the full source
  range in the working doc and keep the public framing faithful to what the customer
  actually verified.

NEVER include a named stakeholder quote without explicit consent recorded in the brief.
  Use a "YourCompany customer" attribution or remove the quote.

NEVER ship a case study without exactly 2 quote cards from the interviewed customer stakeholder.
  Case studies must include 2 verbatim quote cards using the quote-card HTML format defined
  in the Quote Card HTML section below. Each card must include a 71x71 circular headshot
  for the quoted person, resolved via exhaustive real-web search first and only then, if
  that search fails, via a documented generic illustrated-character fallback. Do not substitute
  pull quotes, plain blockquotes,
  organization-only attributions, or text-only testimonial styling.

NEVER place a quote card directly above or directly below an inline image.
  There must be at least 1 full paragraph between any quote card and any inline image. Headings,
  spacer entities, or empty wrapper blocks do not count. If a section needs both a quote card and
  an inline image, separate them with body copy so the layout breathes and neither component feels
  jammed against the other.

NEVER publish without recorded customer PR or legal approval of the exact draft.
  The Customer Approval Gate (Step 5 below) is a HUMAN GATE. Warn and continue is the default
  for missing gate items, but the owner must explicitly type approval before publish_ai_post is called.

NEVER include sensitive data the customer did not authorize.
  Their ARR, headcount, financials, internal metrics. Customer-facing facts only.

NEVER use the customer's logo as the entire header picture, and never use it at all without
the customer's written permission.

NEVER accept a favicon, app icon, or icon-only mark as the customer logo if a fuller
wordmark or primary horizontal logo can be found.
  The logo search must prefer, in order:
  1. official full wordmark or primary horizontal logo
  2. official stacked logo
  3. official icon-only logo, but only if no wordmark variant is discoverable
  Record which tier was used in the working doc. If the best available asset is only an
  icon or favicon, the draft must explicitly log that as a visual-quality compromise.

NEVER show a made-up picture of the product, the customer or their people.
  A case study is a claim about a real customer, so every picture is one of these: a real photo the
  customer supplied or approved, a real capture of YourCompany (their account with written approval,
  or a demo account), a diagram drawn from facts in the story, or an illustration that says it is one.
  The rules and the record each picture needs are in `yourcompany/references/image-system.md`.

NEVER write the post around YourCompany features.
  The customer is the protagonist. YourCompany appears in The Solution, named once at first mention
  with the linked anchor, then minimal.

NEVER lead the title, lede, proof blocks, or quote-card headings with a metric that lacks
interpretability when a more decision-useful framing is available.
  Raw end-state numbers like elapsed days, user counts, or workflow totals are weaker than
  reduction percentages, delta framing, or before-vs-after comparisons unless the raw number
  is independently impressive and obviously meaningful to a buyer.

NEVER mix written-out number words with numerals inside the same metric framing when the copy
is presenting business results.
  In titles, ledes, results, metric callouts, and quote-card headings, default to numerals for
  all concrete quantities: `3 weeks`, `10 hours`, `25%`, `$5,000`.
  Do not switch to written words like "three" or "ten" unless there is a specific editorial
  reason outside performance copy.

NEVER surface a case-study draft that is structurally thin even if the facts are correct.
  A passing draft must be specific, scannable, and visibly customer-led. At minimum:
  - The Problem uses 3 named friction points, not one generic blob paragraph.
  - The Solution uses 2 or more named workflow or rollout subheads, not a flat feature summary.
  - The Results include at least 1 high-signal proof block: a metric callout, a sharply specific
    quantified result, or a tightly bounded operational outcome.
  - The closing section frames what happens next, not a generic SaaS conclusion.

ALWAYS choose the header picture in this order.
  1. A real photo the customer supplied or approved: their building, product, equipment or team.
  2. A real capture of the workflow in the story.
  3. A labelled illustration of the customer's industry, made with `generate_hero_b1.py` and
     `render_blog_header.py`. It must not look like a photograph of the customer.

NEVER skip the System Crawl when a customer identifier is provided.
  When invoked with a customer name, domain, Attio/HubSpot/Salesforce ID, or YourCompany workflow
  run that names a customer, the skill MUST run the full System Crawl in Step 0 before any
  drafting. Drafting from hand-fed inputs alone (without crawling Attio, Gong, Slack, vault,
  YourCompany workflows, etc.) is forbidden. Reason: it leads to invented quotes when real ones
  exist somewhere in the stack. The crawl ensures real quotes are surfaced whenever they exist.

NEVER ingest a draft containing [QUOTE PLACEHOLDER] blocks (or equivalent invented-quote
markers) as an `existing_draft` input shape. Such drafts may only be ingested as `notes`,
which means their structural framing carries forward but their placeholder quotes cannot
become draft quotes. The Step 0 input adapter MUST grep the candidate draft for
`[QUOTE PLACEHOLDER]`, `[INVENTED QUOTE]`, `[QUOTE TBD]`, or `_paraphrased: true` and
downgrade the input shape automatically. Reason: prevents contaminated drafts from leaking placeholder
or invented quotes into customer-facing posts.

NEVER report a case-study skill run as complete if the WordPress draft lacks the required
case-study surface area:
  - featured image set and embedded
  - 2 inline images minimum
  - 2 quote cards with images
  - 5 internal links
  - preview URL recorded in the working document
  If any of these are missing, the run is incomplete. Return the preview only as an
  incomplete draft plus explicit blockers.

NEVER assume sub-agent tooling is available just because the skill describes parallel
agents. If the runtime does not expose delegation tools, execute the same responsibilities
locally and still satisfy the end-state requirements.

NEVER declare a case-study draft complete without a passing deterministic verifier run.
  Run `verifier/verify.py` against the WordPress draft and the working document. A non-zero
  exit means the draft is incomplete, even if the operator-facing preview exists.

NEVER stop logo resolution after a single failed source.
  Logo search is a multi-path task. If one source fails, continue through first-party site
  markup, public brand/press pages, web search, image search, partner pages, cached assets,
  and fallback providers before declaring the logo unresolved.
```

## Execution Standard

Default mode is full end-to-end execution in a single run. The skill must leave behind:

1. A populated working document with case-study frontmatter and checklist state.
2. A real WordPress draft with:
   - preview URL
   - edit URL
   - featured image
   - 2 inline images minimum
   - 2 quote cards with person images
   - 5 internal links
3. A final operator handoff that states either:
   - draft complete for review, with preview URL
   - draft incomplete, with preview URL plus explicit blockers

The skill is allowed to stop short of a fully complete draft only when blocked by unavailable source material, missing customer assets, missing quote consent, or tool failure. In those cases it must still:
- produce the best possible draft safely
- record the blockers in the working document
- tell the operator exactly what is missing

## Inputs

The skill accepts a **customer identifier** as the primary input. Optional supplementary inputs may be added alongside it. The customer identifier triggers the System Crawl (Step 0); the supplementary inputs are folded in to fill any gaps the crawl cannot fill.

### Primary input (required): Customer Identifier

| Identifier shape | How to detect | What the crawl does with it |
|------------------|---------------|------------------------------|
| Company name | A human-readable name like "CompanyA" or "CompanyB" | Resolves to company IDs in your configured CRMs (such as Attio or HubSpot) and the customer's website domain. Use all available identifiers to query downstream systems |
| Company website / domain | URL like `customer.example` | Resolves to company records in your configured CRMs. Primary input to Apollo enrichment, if used, and favicon/logo resolution |
| Attio company ID | UUID from Attio | Direct query; expands to linked people, calls, notes, emails |
| HubSpot company ID | Numeric or UUID | Direct query; expands to deals, contacts, campaign engagement |
| Salesforce account ID | Salesforce-style ID | Resolves via YourCompany workflow form-field "Salesforce ID" or HubSpot mirror |
| YourCompany workflow run that names a customer | Run ID or URL | Adapter pulls customer name from form fields, then runs the crawl using that name |

### Supplementary inputs (optional, additive)

The user may hand in any combination of the following alongside the customer identifier. They get concatenated into the LLM extraction context after the crawl, with explicit `<source type=... ref=...>` tags.

| Input shape | How to detect | Pre-processing |
|-------------|---------------|----------------|
| YourCompany workflow run ID or URL | Argument matches `company.example/workflows/.../runs/...` or a 22-char run ID | `adapters/workflow_run.py <id>` emits partial Customer Story Brief from form fields |
| Call transcript file | Argument is a file path ending in `.md`, `.txt`, `.vtt`, or pasted block of dialog | Read directly; pass into LLM extraction |
| Gong call URL | Argument matches `*.gong.io/call/*` | `utilities/api/gong-api/` fetches transcript first |
| HubSpot call or recording review URL | Argument matches `app.hubspot.com/.../recording` or a HubSpot call activity URL | `utilities/api/hubspot/` fetches call metadata and recording review transcript first |
| Customer-completed form | Pasted Q+A block, Typeform export, Google Form CSV row | Read directly; pass into LLM extraction |
| Call script (populated or unpopulated) | Argument is a file with question prompts and answers | Read directly; pass into LLM extraction |
| Slack thread / email thread (specific) | Pasted export of a particular thread the user wants prioritized | Read directly; pass into LLM extraction at higher weight |
| Freeform notes | Any pasted text the user labels as customer story input | Read directly; pass into LLM extraction |
| **Existing draft / write-up** (special) | Argument is a Markdown file containing prose | Read directly. **Auto-downgrade rule**: grep for `[QUOTE PLACEHOLDER]`, `[INVENTED QUOTE]`, `[QUOTE TBD]`, or `_paraphrased: true`. If any match, downgrade the input shape from `existing_draft` to `notes` automatically and emit a WARN to the operator. The draft's structural framing carries forward; its placeholder quotes are stripped and never enter the new draft. |

The shape of the input is not constrained and may evolve. New supplementary input types need at most a thin pre-processor in `adapters/`; the schema and downstream pipeline do not change.

## Customer Story Brief (Schema)

The Customer Story Brief is the input-agnostic intermediate representation. Whatever shape the input arrives in, Step 0 ends with this schema populated. Defined in full at [`intake-schema.md`](intake-schema.md). One LLM extraction pass fills any slots the adapter did not pre-populate. Empty slots stay empty (flagged `_provenance: missing`); the LLM never invents metrics, quotes, or attributions.

## Workflow

Follow these steps in order. Steps marked `[AUTO]` proceed without human input. Steps marked `[HUMAN GATE]` require explicit written approval before continuing.

---

### [AUTO] Step 0: System Crawl + Input Intake

The skill is invoked with a customer identifier (and optional supplementary inputs). Step 0 fans out across every connected system, pulls everything that mentions the customer, and merges the results into a Customer Story Brief with full provenance. **The crawl is mandatory whenever a customer identifier is provided** (Hard Rule above).

#### Step 0.1: Resolve the customer identifier

Normalize whatever was provided into a `customer_resolution` block:

```yaml
customer_resolution:
  canonical_name:           # human-readable, used for searches
  domain:                   # primary website domain (no www, no protocol)
  attio_company_id:         # if found
  hubspot_company_id:       # if found
  salesforce_account_id:    # if found
  aliases:                  # any other names the customer goes by
```

Resolution flow:
1. If the user passed a domain, use it directly. If they passed a name, search Attio for the company and pull the domain from the company record.
2. Search Attio Companies for the canonical name to get `attio_company_id`.
3. Search HubSpot Companies for the same to get `hubspot_company_id`.
4. If a YourCompany workflow run was given, run `workflow_run.py` first to extract `salesforce_account_id` from the form fields.

#### Step 0.2: Fan out the System Crawl

Launch one sub-agent per system in parallel when delegation tools are available. If they are not, execute the same crawl locally in grouped batches. In both modes, each system pass has a narrow responsibility, returns a structured artifact, and never invents content. The main thread merges all returns at Step 0.3.

| # | System | What we pull | Tool path |
|---|--------|--------------|-----------|
| 1 | **Attio CRM (company)** | Company record, all linked people, all linked notes, all linked emails, all tasks, list memberships, deal stage, ARR, health score, account team | `mcp__attio... search-records`, `list-records-in-list`, `get-records-by-ids`, `list-comments` |
| 2 | **Gong + Attio + Wispr Flow + Google Meet call recordings** | All call recordings + transcripts that mention the customer; per-call metadata (date, duration, attendees, internal/external split). Also search Wispr Flow background meeting notes and list the Google Meet "Meet Recordings" shared-drive folder (work account) and read the "Notes by Gemini" Doc for any customer-matched meeting | `mcp__attio... search-call-recordings-by-metadata`, `semantic-search-call-recordings`, `get-call-recording`; `utilities/call-recordings/scripts/wispr_meetings.py search "<customer>" --json` (plus `wispr-flow` MCP); `utilities/call-recordings/scripts/meet_recordings.py list --hours 720 --json` (folder `GOOGLE_FILE_ID`), then `docs_to_md.py <doc-id> --account work`; canonical source list `utilities/call-recordings/CALL_SOURCES.md` |
| 3 | **Attio notes + emails** | Semantic search across all notes and emails for the customer name and the names of every linked person | `mcp__attio... semantic-search-notes`, `semantic-search-emails`, `search-emails-by-metadata`, `search-notes-by-metadata` |
| 4 | **HubSpot CRM + calls** | Contacts, companies, deals, campaign engagement, custom properties, all activities, associated call objects, Zoom/support call recordings, and recording review transcripts | `mcp__hubspot... search_crm_objects`, `get_crm_objects`, `get_campaign_analytics`, `get_campaign_contacts_by_type`; `utilities/api/hubspot/` for call objects and recording review transcripts |
| 5 | **Salesforce** (via YourCompany workflow form fields when a run exists, or via HubSpot mirror) | Salesforce ID, AI-generated company news summary, account team, opportunity history | `workflow_run.py` adapter (already built); HubSpot Salesforce sync if configured |
| 6 | **Slack** (if used) | Public channels: search the customer name + each named stakeholder; private channels: same searches limited to channels the bot has access to. Read full threads where matches surface | `mcp__slack... slack_search_public_and_private`, `slack_search_channels`, `slack_read_thread`, `slack_read_channel` |
| 7 | **YourCompany workflow runs** | If you use the "Create a customer case study" workflow (Workflow ID `<WORKFLOW_ID>`), find the case-study run for this customer. Read Task 1 ("CSM: Capture transcript and customer details") form fields: Company name, Company website, Salesforce ID, Industry, Contact full name, Contact role, Contact email, CSM owner, Interview date, Recording link, Transcript (paste or file), Customer logo, Customer photo, Notes for skill runner. Also surface any other customer-tagged runs (CS workflows, onboarding, support). | `yourcompany-api` skill: `/workflow-runs?workflowId=<WORKFLOW_ID>`, `/workflow-runs/{run_id}/form-fields` |
| 8 | **YourCompany WordPress** | Any existing pages/posts mentioning the customer (existing case studies, blog references, customers-page entries). Catches the case where a half-finished case study already exists | `mcp__yourco-wordpress... search_ai_content` |
| 9 | **Vault (memsearch)** | Semantic search across daily logs, morning pulses, nightly helper outputs, content ideas, voice notes | `memsearch search "<customer>"` (CLI) |
| 10 | **Vault (file grep)** | Direct text matches in `Atlas/People/`, `Atlas/Companies/`, `Efforts/YourCompany/`, `Inbox/Daily Briefs/` | `grep -r -l -i "<customer>" --include="*.md"` |
| 11 | **Gmail** | Sent + received emails to/from any verified customer email address; threads with any address ending in the customer's domain | `utilities/api/gmail-api/scripts/search.py` |
| 12 | **Google Drive** | Docs, decks, sheets named after or shared with the customer; meeting notes; case study working docs | `utilities/api/google-drive-api/` |
| 13 | **Apollo (enrichment)** | Public company facts (size, funding, recent news, LinkedIn-derived people list). **Skip if Attio already has rich data** for the customer | `mcp__apollo... apollo_enrich_company`, `apollo_search_news_articles` |
| 14 | **Web search** | Recent news, public earnings reports for listed companies, regulatory filings, blog mentions | `WebSearch`, `WebFetch` |

Each sub-agent returns a partial Customer Story Brief in the same conservative schema. Every quote, metric, and attribution carries a `provenance` field with source system, source URL or ID, and timestamp.

#### Step 0.3: Merge and intake supplementary inputs

1. Merge all 14 sub-agent returns into one Customer Story Brief.
   - Quotes: deduplicate on `(speaker, text)`. Keep the highest-fidelity version (verbatim from Gong beats paraphrased from Slack beats summarized from a vault note).
   - Metrics: when systems disagree (e.g. ARR differs between Attio and HubSpot), record both with their sources and flag for resolution at Step 1.
   - Stakeholders: union of named people across systems, deduplicated by email; record the role + last-known activity.
2. Apply the **placeholder-draft auto-downgrade rule**: if any supplementary input is an `existing_draft` containing `[QUOTE PLACEHOLDER]` or equivalent markers, automatically downgrade to `notes` and emit a WARN line into the `crawl_log`.
3. Concatenate all supplementary inputs (pre-populated YAML, transcripts, scripts, forms, pasted text) and run a single LLM extraction pass to fill any schema slots the crawl could not fill. Conservative extraction: never invent metrics, quotes, or attributions. Empty slots stay empty with `_provenance: missing`.
4. Persist the populated brief, including the full `crawl_log` (every system queried, results count, errors), to the working document under `## Customer Story Brief`.

#### Step 0.4: Crawl coverage gate

If the crawl returns:
- Zero quotes from Gong, HubSpot, and Slack AND no YourCompany workflow run with a captured transcript: warn the operator that no real customer voice has been captured. The brief can still be assembled, but it will likely fail Step 1 review.
- Zero matches across Attio + HubSpot + Salesforce: warn that the customer may not be a real YourCompany customer. Stop and ask the operator to confirm before proceeding.
- Crawl wall time over 5 minutes: report the slow systems but continue.

Reference: `system_crawl.md` (per-system playbook with auth patterns, query templates, and return shapes) is the canonical reference for any sub-agent implementing or maintaining a system adapter. Adapter Python code under `adapters/` (one module per system) is the production implementation; the manual flow above is the spec the adapters must satisfy.

---

### [HUMAN GATE] Step 1: Brief Review

Surface the populated Customer Story Brief to the owner. Explicitly call out:
- Empty fields (`_provenance: missing`).
- Quotes with `consent: pending` or `consent: no`.
- Metrics with `confidence: tbd` or `confidence: directional`.
- Stakeholders we lack contact info for.

Wait for explicit confirmation or corrections before drafting begins. This is the gate that prevents drafting around fabricated metrics or unconsented quotes.

---

### [AUTO] Step 1.5: Fan-out to parallel sub-agents

Once the brief is approved, fan out to parallel sub-agents when available. If delegation is unavailable, execute the same responsibilities locally in this order: Quote Extraction, Quote Headshot, Customer Research, Featured Image, Inline Images, Internal Links. Do not skip a responsibility just because the agent abstraction is unavailable.

| Sub-agent | Tools | Responsibility | Returns |
|-----------|-------|----------------|---------|
| **Customer Research Agent** | `Explore` with WebSearch + WebFetch | Deep web research on the customer: latest company news, funding, recent product launches, industry context, regulatory environment if relevant. Cross-references the brief. Feeds The Company section and supports the Lede. | Markdown summary with cited URLs. ~300 words. |
| **Quote Extraction Agent** | `Explore` reading transcript + notes | Reads every word of transcripts, scripts, notes. Extracts the 5-7 strongest verbatim quotes. Ranks by impact (operational specificity, emotional weight, named outcome, named pain). For each: speaker, role, lead-in question, exact quote, recommended placement section, consent flag. Filters out fillers and generalities. | Ranked YAML list of quote candidates. |
| **Quote Headshot Agent** | `Explore` with WebSearch + WebFetch | Finds the photo each quoted person supplied or approved. A photo found on the web is only a suggestion to send them: ask before using it. With no approved photo, the card shows the person's initials. | Dict of `person -> {photo_path or initials, source, approval_note}`. |
| **Featured Image Agent** | `Explore` with WebFetch + Bash | Finds or makes the header picture in the order set in the Hard Rules, writes its record, runs the check, uploads it and confirms the stored size. | `{attachment_id, hero_wp_url, kind, alt_text, caption}`. |
| **Inline Images Agent** | `Explore` + Bash | Supplies at least 2 inline pictures using the Inline Pictures section below: real captures first, then diagrams, then labelled illustrations. Writes a record for each and uploads the ones that pass. | Ordered list of `{slot, placement, kind, wp_url, attachment_id, alt, caption}`. |
| **Internal Links Agent** | `Explore` with `mcp__yourco-wordpress__search_ai_content` + WebSearch | Finds the 5 required internal links (1 blog post, 1 demand page, 1 landing page, 1 help article, 1 public template), all topically relevant to the customer's industry and use case. Prefer the relevant `/customers/{industry}/` landing page for slot 3 when one exists. | Dict of `slot → {url, anchor_text}`. |

Quote-headshot search standard:
- ask the customer contact for a photo first, along with permission to publish it
- a photo on a company page, a profile or a conference site belongs to someone; use it only after the person or the customer says yes, and record who said so and when
- with no approved photo, show the person's initials in a plain circle
- never generate a face for a real person, and never guess what they look like
- when a real person is quoted, link their name in the quote card to the public profile they prefer, and record that URL in the working doc

If any agent fails, the main thread surfaces the failure to the owner rather than fabricating the missing piece.

---

### [AUTO] Step 2: Draft against the spine

With all sub-agent outputs in hand, the main thread drafts against the case-study spine documented in [`spine.md`](spine.md):

1. **Headline.** Pattern: `How [Customer] [verb] [quantified outcome] with YourCompany`. 70 chars max. Primary keyword present. Contrarian variants allowed when warranted.
2. **Lede.** 60-100 words. Names customer, primary outcome, a tension. Uses the strongest verified quantified result if available.
3. **The Company.** 1-2 short paragraphs. Industry context, scale, why operations or compliance matters in their world. Pulls from Customer Research Agent's summary.
4. **The Problem.** 3 compound friction points, each with a specific anecdote or quote. Consent-flagged quotes only. Placeholders otherwise.
5. **The Decision Process** (optional, include only when the customer ran a real eval). Alternatives evaluated, criteria, decision owner, timeline.
6. **The Solution.** Workflows built, features used, integrations, rollout. Customer-centric framing ("they automated", not "the tool automates"). 4-6 named workflows is the sweet spot.
7. **The Results.** 2-3 quantified metrics with confidence flags, plus 1-2 qualitative wins. Capstone pull-quote belongs here. If a closing perspective helps, keep it to 1 short paragraph rooted in the achieved outcome.

Public-facing closeout rule:
- Do not publish a `What's Next` section by default.
- Do not air unresolved limitations, integration pain, roadmap asks, governance gaps, or "still room to improve" framing in the customer-facing draft.
- If those details are useful operational context, keep them in the working doc only.
- The public close should reinforce what changed, why it matters, and what other operators can learn from the result.

Quote placement uses the Quote Extraction Agent's ranked list and pulls headshots from the Quote Headshot Agent's image dict. Use the quote-card HTML format defined in the Quote Card HTML section below. Case studies require exactly 2 quote cards: one lead quote in The Problem and one capstone quote in The Results. Both should come from the primary interviewed stakeholder by default. If the interview source is ambiguous or multiple people were interviewed, record the chosen 2-card plan explicitly in the working doc before drafting.

Quote selection standard:
- Prefer quotes that carry a real fact, result, number, comparison, timing claim, or operational outcome.
- If outcome-linked quotes are unavailable, use the strongest quote that reveals implementation speed, decision logic, rollout shape, or concrete pain.
- Avoid low-signal quotes that are merely positive, generic, or interchangeable with any other customer.
- Do not invent a new quote component or alternative testimonial style. Improve the content of the selected quotes inside the existing parent quote-card format.

Quote card logic standard:
- The heading must ask a buyer-relevant question or frame a buyer-relevant proof point.
- The quote must directly answer that heading.
- The quote should ideally express one of these proof types:
  - outcome achieved
  - time to value
  - implementation effort avoided
  - operational pain removed
  - concrete decision reason
- Reject quote cards where the heading implies an outcome but the quote only gives a vague process anecdote.
- Reject quote cards where the quote is true but does not logically answer the question posed by the heading.

Inline metric callouts render as styled `<div>` blocks. Pattern in [`spine.md`](spine.md). Only `confidence: verified` metrics are eligible for callout treatment.

Metric framing standard:
- Build a shortlist of the customer's top proof points before drafting the headline or lede.
- Rank proof points by buyer value, not transcript order:
  1. derived percentage improvement or reduction from verified numbers
  2. hard savings or avoided spend
  3. time-to-value or implementation speed
  4. throughput, volume, or scale gains
  5. raw end-state metrics only when the number is obviously impressive on its own
- When a source provides a range, preserve the verified range in public framing and record the full source range in the working doc.
- When source numbers use mixed units, normalize them only if the conversion is defensible and the assumption is logged.
- The title, lede, The Results opener, metric callouts, and quote-card headings should all ladder up to the same primary proof point unless a secondary proof point is materially stronger in a specific slot.
- If a derived metric is stronger than the raw quoted number, use the derived metric in framing and keep the raw numbers in the body or quote for auditability.

Before hand-off, score the draft informally against this quality gate:
- source grounding
- customer protagonism
- scannability
- quote strength
- visual specificity
- operational correctness

Any dimension below 4/5 should trigger another draft pass before surfacing, unless the missing quality is blocked by unavailable source material and is explicitly called out in the working doc.

---

### [AUTO] Step 3: Execute WP draft creation flow (with case-study overrides)

Execute the WP draft creation flow (equivalent to blog SKILL Steps 6-12), passing:

- `drafted body` (from Step 2)
- `archetype: case-study`
- `suggested categories`: exactly 2: `case-study` plus the customer's industry or topic slug derived from the brief's `customer.industry_or_teams_page` field (blog/SKILL.md Step 2)
- `suggested title`: generated with the case-study title system below
- `suggested URL slug`: `case-study-{customer-slug}` (root path, evergreen, no dates, no year tokens)

**Case-study title system (mandatory):**
- Titles should usually be 8 to 14 words.
- Use the pattern `How {Company} {Achieved Specific Outcome}`.
- Prefer 1 clear result, not stacked claims.
- Prefer the shortest title that preserves the strongest proof point.
- Avoid `With YourCompany` in the title unless removing it creates ambiguity.
- Prefer an interpretable value metric over a raw end-state number when both are available.
- If a stronger derived metric can be calculated from verified numbers, prefer that over merely restating the raw before/after figures.
- If the source gives a range, preserve the verified range accurately in the public framing and log the full range in the working doc.
- Rank title options in this order:
  1. derived percentage or value metric tied to a buyer-relevant outcome
  2. quantified business outcome
  3. major time reduction
  4. major operational transformation
  5. clear workflow change when no hard metric exists

**Case-study slug system (mandatory):**
- Slug format is always `case-study-{normalized-company-name}`.
- Use the company name only.
- Lowercase, hyphenated, no dates.
- Do not include the outcome, product, industry, or keyword angle in the slug.
- Keep the slug stable even if the title angle changes later.

Then continue the WP draft creation flow in the same run through draft creation and review surface. The case-study skill is not done when the body draft is handed off. Minimum required step completion before returning to the operator:

1. Payload validation passes (`validate_ai_post_payload`).
2. WP draft exists (`create_ai_post_draft` or direct WP REST API).
3. Featured image is uploaded and attached, using the case-study hero override below.
4. Inline images are generated, uploaded, and embedded (2 minimum).
5. Draft is updated with hero, featured_media, categories, and SEO carry-forward fields.
6. Internal links are inserted (5 required: 1 blog post, 1 demand page, 1 landing page, 1 help article, 1 public template).
7. Real preview URL and edit URL are surfaced.

If any of these are missing, the case-study run is incomplete and must be reported as such.

Before returning control to the operator, run:

```bash
python3 x_System/Skills/marketing/websites/yourcompany/blog/case-study/verifier/verify.py \
  --post-id <draft_id> \
  --mode pre-publish \
  --working-doc "<absolute working doc path>"
```

Hard gate: if exit code is non-zero, do not present the draft as complete. Present the preview URL only with an explicit blocker list derived from the failed checks.

**Header picture:** the Featured Image Agent (Step 1.5) returns `attachment_id` and `hero_wp_url` for a picture chosen in the order set in the Hard Rules. Show it in the conversation before it is uploaded. Upload with `scripts/upload_blog_hero.py`, which refuses a picture whose record is missing or fails, then confirm the stored size matches the file.

If the customer's logo appears anywhere, it comes from the customer or their own press page, they have agreed to it in writing, and it is readable at the size readers see. Record the source and the permission in the working doc.

Then proceed to internal linking (5 required links, using the Internal Links Agent's output) and the SEO/GEO checklist.

Completion rule: if the operator asks to "run the skill" or otherwise execute the case-study flow end to end, the skill is not complete at the working-document stage. It must create or update a real WordPress draft and return the WP preview URL plus edit URL before control is handed back, unless a hard blocker prevents draft creation. If draft creation is blocked, surface the blocker explicitly.

**Inline pictures:** follow the Inline Pictures section below. Choose what to show from the customer's real story:
- the workflow they built
- the bottleneck they removed
- the permission model they needed
- the approval chain they automated


**Quote-card override:** Case studies do not invent a separate testimonial component. Use the exact quote-card HTML format defined in the Quote Card HTML section below.

Required method:
1. Select the 2 strongest verbatim quotes from the interview transcript or approved notes.
2. Prefer quotes in this order:
   - verbatim quote + verified outcome
   - verbatim quote + verified fact or timing claim
   - verbatim quote + concrete implementation detail
   - verbatim quote + directional early impression
   Generic praise ranks below all of the above and should usually be rejected.
3. Get an approved photo of the quoted person, or use their initials, as described in Step 1.5 above.
4. Embed exactly 2 quote cards with the HTML structure from the Quote Card HTML section below:
   - Card 1 in `The Problem`
   - Card 2 in `The Results`
   - For each card, write the heading only after the quote is chosen.
   - The heading must be a faithful question or label for the actual proof carried by the quote.
5. Ensure neither quote card is directly adjacent to an inline image. Leave at least 1 paragraph between them.
6. Record quote text, person, source transcript location, consent status, image source URL, and WP media URL in the working doc.
7. If either quote lacks consent or either image is unresolved, the draft is incomplete.

---

### [HUMAN GATE] Step 4: Customer approval (P0)

Sits between draft surface (Step 3 completion) and publish. A case study cannot be published without recorded customer approval of the exact draft and any quotes used.

1. Hand the WP preview URL back to the CSM (Task 1 `csm_owner` member) for relay to the customer. The CSM sends the draft to the customer for sign-off, then records the result on YourCompany workflow Task 3 ("CSM: Send preview to customer for approval"), filling `Sent to customer at`, `Delivery channel`, `Customer response`, and `Approval evidence URL`.
2. If `Customer response = "Needs changes"`, the YourCompany workflow's logic rule reveals Task 3a ("Skill Runner: Apply customer revisions"). The skill runner applies revisions, records the updated preview URL, then returns to Task 3 for another round.
3. **Block** publish until `Customer response = "Approved as-is"` on Task 3 of the YourCompany run, AND `approvals.customer_pr` and (if quotes from named legal/finance stakeholders are used) `approvals.customer_legal` are recorded in the working doc YAML with name and date.

Default behavior: **warn and continue** if the owner overrides explicitly with the exact phrase "publish without customer approval" plus a stated reason. Standard path is hard block.

If you use the four-task YourCompany workflow `<workflow-id>`, this is Task 3.

---

### [AUTO] Step 5: Downstream notifications (post-publish)

After publish succeeds, fill out YourCompany workflow Task 4 ("Skill Runner: Publish article and notify") fields (`Published URL`, `Publish date`, `Marketing announcement posted`, `Customer notified of publish`, `Archive canonical copy path`) AND:

1. Add a copy of the published Google Doc to Drive at `Customer Case Studies/{Customer Name}/`.
2. Email the customer with the live URL via `comms/email/SKILL.md` (CSM relays, never auto-send).
3. Post marketing announcement in `#marketing` Slack with the live URL.
4. Append a row to the case study master sheet (Google Sheet). **If the master sheet does not exist on first run, create it** with columns: `Customer | Industry | Live URL | Publish Date | ARR Reference | Approvals | YourCompany Workflow Run ID`. Save the sheet ID to `Atlas/Reference/case-study-master-sheet.md`.

Each step is a thin wrapper around an existing utility skill (`gmail-api`, `google-drive-api`, `google-sheets-api`). If any utility is missing or auth is expired, log an explicit TODO in the working doc rather than silently failing.

---

### [AUTO] Step 6: Archive canonical copy

Once the live URL is verified (post-publish QA), copy the final published body into `Efforts/YourCompany/Marketing/Case Studies/Case Study - {Customer Name} - {YYYY-MM-DD}.md` with frontmatter linking back to the working doc, the live URL, and the WP post ID. Matches the existing convention in that folder.

Automatic archiving is off until the owner enables it.

---

## Header Picture

Use the order in the Hard Rules: an approved customer photo, then a real capture, then a labelled illustration. 1920 by 1080 is a good size for all three. The older composite scripts in `scripts/` (`render_case_study_header.py`, `calibrate_template_coords.py`) place an illustration and the customer's logo on templates you supply. They are optional, and the result is still an illustration, so it carries that label.

## Inline Pictures

At least two, each placed beside the paragraph it explains.

1. **A real capture of the workflow.** Best from the customer's own account, with their written approval of that exact picture. Otherwise rebuild the workflow in a demo account with made-up records and capture that. Say which in the caption, for example "A demo account set up the way the customer describes."
2. **A diagram** of the process before and after, drawn only from steps and figures the customer confirmed.
3. **A labelled illustration** when there is nothing real to show. No app screens and no people a reader could take for the customer.

Before capturing a customer account, hide or crop personal data. Hiding is allowed. Changing what the screen says is not.

Do not draw a screen that looks like the product. If the product has changed since an old picture was taken, capture it again.

Write a record for every picture and run the check described in `yourcompany/references/image-system.md`. Save the picture kind, source, permission, alt text and caption in the working doc.

## Working Document

Working doc lives at `Efforts/Work/Create/blog/YYYY-MM-DD How {Customer} {Outcome}.md` (matches parent convention).

Required case-study frontmatter additions (on top of the standard working-doc fields):

```yaml
case-study-customer:    # full company name
case-study-industry:    # industry slug used for category
case-study-template:    # t1-t6, set by Featured Image Agent
case-study-logo-source: # brief | favicon | clearbit | manual
case-study-logo-tier:   # wordmark | stacked_logo | icon_only | fallback_text
case-study-logo-qa:     # short pass/fail rationale for the accepted asset
yourco-workflow-run-id:     # optional, only if input was a workflow run
yourco-workflow-run-url:    # optional
approvals:
  customer_pr:          # name + YYYY-MM-DD when received
  customer_legal:       # name + YYYY-MM-DD when received (if applicable)
  quote_consents:
    - stakeholder:
      granted: yes|no
      date: YYYY-MM-DD
  metrics_verified: yes|no
case-study-archive:     # path to archived copy in Efforts/YourCompany/Marketing/Case Studies/ once published
```

## Pre-Flight Checklist Additions

Case-study-specific pre-flight items. All must pass before surfacing the draft:

```
[ ] Step 0:    Input shape detected and Customer Story Brief populated (workflow_run.py adapter ran if applicable)
[ ] Step 1:    Brief Review human gate passed (empty fields / pending consents / TBD metrics flagged to the owner and resolved)
[ ] Step 1.5:  All 6 sub-agents returned successfully (Customer Research, Quote Extraction, Quote Headshot, Featured Image, Inline Images, Internal Links)
[ ] Step 2:    Draft matches the 7-section spine, hits 800-1100 words, customer is the protagonist
[ ] Step 2S:   Problem/Solution/Results are scannable and specific: 3 named friction points, 2+ named workflow/rollout subheads, and 1+ high-signal proof block
[ ] Step 2Q:   Exactly 2 quote cards embedded using parent quote-card HTML, both from the interviewed stakeholder, both with approved photos or initials
[ ] Step 2QL:  No quote card sits directly above or below an inline image; at least 1 paragraph separates each quote card from nearby inline images
[ ] Step 3F:   Featured image used render_case_study_header.py (NOT x_System/Skills/marketing/websites/yourcompany/scripts/render_blog_header.py), template number logged, customer logo legible at native output size, QA overlay checked
[ ] Step 3L:   Logo search exhausted multiple paths, accepted asset passed logo QA, and the working doc records both attempts and rationale
[ ] Step 9.6C: At least 2 inline pictures are embedded, each a real capture, a diagram or a labelled illustration, each with a passing record
[ ] Step 11.5C: Exactly 5 required internal-link types are inserted into the draft
[ ] Step 12A:  Real WP draft exists and preview URL is recorded in the working document before the skill returns
[ ] Step 12B:  Final operator handoff includes preview URL, edit URL, working doc path, and any explicit blockers
[ ] Step 12C:  `verifier/verify.py --post-id <id> --mode pre-publish --working-doc <path>` exits 0, or failed checks are explicitly surfaced as blockers
[ ] Step 4:    Customer Approval Gate cleared (approvals.customer_pr + customer_legal in working doc YAML, OR explicit "publish without customer approval" override with stated reason)
```

Parent Step 12 surfaces the draft only after all of the above are complete.

## Reference Files

- [`spine.md`](spine.md): Canonical 7-section template plus a worked example.
- [`intake-schema.md`](intake-schema.md): Customer Story Brief schema in full, including the `crawl_log` section and per-field `provenance`.
- [`system_crawl.md`](system_crawl.md): Per-system playbook (auth, query templates, return shape) for the 14 systems the Step 0 crawl covers. **Note: planned for v1.2; not yet written. Until it lands, this `SKILL.md` Step 0 is the canonical reference and operators should follow it directly.**
- [`interview-questions.md`](interview-questions.md): Question library + active-listening / laddering guide lifted from the YourCompany workflow PDF. Useful when prepping new interviews and when the input is something other than a workflow run.
- [`adapters/workflow_run.py`](adapters/workflow_run.py): Adapter that pulls form-field values from a completed YourCompany workflow run by ID and emits partial Customer Story Brief YAML.
- [`adapters/`](adapters/) (planned for v1.2): One Python module per system (`attio.py`, `gong.py`, `hubspot.py`, `slack.py`, `salesforce.py`, `gmail.py`, `drive.py`, `apollo.py`, `memsearch.py`, `web.py`, `yourco_workflows.py`, `yourco_wordpress.py`, `vault_grep.py`). Each takes a customer identifier and returns a partial Customer Story Brief YAML in the same conservative schema. Until written, the crawl is run manually using the `mcp__*` tools enumerated in Step 0.2.
- [`scripts/render_case_study_header.py`](scripts/render_case_study_header.py): Featured-image compositor.
- [`scripts/calibrate_template_coords.py`](scripts/calibrate_template_coords.py): One-time calibration script that detects white-circle center/radius and "Client:" slot coordinates from the templates.
- [`verifier/verify.py`](verifier/verify.py): Deterministic completion gate for case-study drafts.
- `x_System/Attachments/yourcompany-case-study-templates/`: optional. Your own header templates, if you make any. None ship with this package.

## Quote Card HTML

The canonical quote-card HTML format for case studies (matches live YourCompany blog styling):

```html
<div style="background-color: #f4f8fc;border-radius: 10px;padding: 20px;width: 100%;font-family: Manrope;line-height: 1.6;color: #333;margin-top: 52px">
<h3 style="margin-top: 0;margin-bottom: 10px;text-align: left;color: #2f6fed">Context heading as a question or topic label</h3>
<p style="margin: 0 0 20px">"Verbatim quote text here."</p>
<div style="display:flex;align-items:center;gap:15px;margin-top:20px;padding-bottom:12px;min-height:84px">
<span style="display:block;width:71px;height:71px;flex:0 0 71px"><img decoding="async" style="width:71px;height:71px;border-radius:50%;object-fit:cover;display:block" src="approved_photo_wp_media_url" alt="Person Name headshot" /></span>
<span style="display:block;min-width:0;line-height:1.45"><a href="source_url">Person Name</a><span style="display:block">Title, Company</span></span>
</div>
</div>
```

Place quote cards after the paragraph that introduces the source. Add `&nbsp;` after each card for spacing. Case studies use exactly 2 quote cards (one in The Problem, one in The Results). Do not create a quote card if the image requirement is unresolved.

When a quote card names a real person, link that person's displayed name to the strongest public profile or source page found during headshot search. Prefer, in order: a direct company bio or author page, a direct public profile page, a company org-chart page, or the exact source page where the person is publicly identified.

## Related

- Parent: `x_System/Skills/marketing/websites/yourcompany/blog/SKILL.md`
- Sibling sub-skills: `blog/opinion/SKILL.md`, `blog/seo/SKILL.md`
- Customer proof points: `Efforts/YourCompany/Marketing/yourco-customer-stories.md`
- Existing case study drafts (spine reference): `Efforts/YourCompany/Marketing/Case Studies/`
- YourCompany internal workflow: `company.example/workflows/<workflow-id>/dashboard`
- YourCompany workflow PDF (lifted into `interview-questions.md`): `~/Downloads/Create a customer case study _ YourCompany.pdf`
- YourCompany API skill: `x_System/Skills/utilities/api/yourcompany-api/SKILL.md`
- Gong API skill: `x_System/Skills/utilities/api/gong-api/`
- Email skill: `x_System/Skills/comms/email/SKILL.md`

[[Work]]
