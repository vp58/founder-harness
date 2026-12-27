---
name: yourco-blog-case-study
description: Customer case study sub-skill for the YourCompany blog. Active System Crawl across Attio, Gong, Slack, HubSpot, Salesforce, YourCompany workflows, vault, Gmail, Drive, Apollo, and web pulls all available customer data into a Customer Story Brief. Drafts against a 7-section spine. Case-study-specific featured-image pipeline (6 templates + customer logo). Brief-review and customer-approval gates. Refuses to ingest drafts containing placeholder quotes.
argument-hint: [customer identifier or supplementary inputs]
user-invocable: false
allowed-tools: Read, Grep, Glob, WebSearch, WebFetch, Bash, Write, Edit, mcp__yourco-wordpress__*, mcp__yourco-illustrations__*, mcp__00000000-0000-4000-8000-411232315418__*, mcp__00000000-0000-4000-8000-883890951959__*, mcp__00000000-0000-4000-8000-908892390767__*, mcp__00000000-0000-4000-8000-238391077078__*, mcp__apollo__*
deps: [marketing/websites/yourcompany/blog]
version: 1.2
last_updated: 2026-05-25
---

## P0: WordPress Content-Only Scope

Use only explicitly authorized WordPress content permissions. Refer administrative changes to a site administrator.

- In scope for this skill: the `yourco-wordpress` content MCP tools (create/update/publish post, page, demand page, battle page, BOFU page and hub drafts, upload media, list categories, search content).
- Out of scope for automated runs (handle via a site administrator): themes, templates, page builders, plugins, redirects, hosting, DNS, global or site-wide settings, SEO plugin defaults, sitemaps, schema defaults, users, roles, database.
- Verify permissions separately for each WordPress installation and escalate out-of-scope changes to a site administrator.
- Separate content tasks from administrative changes up front before planning, and do not propose theme, plugin, or hosting changes inside an automated content run.
- Keep automated runs strictly within content-level permissions.




# YourCompany Blog Case Study Sub-Skill

**YourProduct customer stories do not use this skill.** A YourProduct case study or customer story on product.example follows `x_System/Skills/marketing/websites/yourproduct-web/customer-story/SKILL.md` (product-customer-story), which links back here only for the system crawl and claims discipline.

Customer case study posts for company.example. Lives at the root URL pattern `company.example/case-study-{slug}/` (verified against published case-study slugs). Self-contained; a team member or agent with access to YourCompany reference files and MCP servers can execute this without additional context.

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
NEVER misstate customer headcount or organization size (
  describe organization size accurately and include headcount only when verified and relevant to the story).
  Only describe a customer as a "team" when the verified record reflects multiple people.
  
  Approved quotes are never edited to alter the reader's impression of customer size.
  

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

ALWAYS preserve verified customer ranges accurately rather than reporting only one extreme
endpoint without qualification.
  If a customer says "3 to 4 months", publish the verified range (or a customer-approved
  qualified phrasing such as "up to 4 months"). Record the exact source range in the
  working doc alongside the published phrasing.
  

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
  The Customer Approval Gate (Step 4 below) is a hard HUMAN GATE. Do not publish when
  customer approval is missing; recorded customer approval and explicit owner confirmation are required before publish_ai_post is called.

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

ALWAYS use the standard blog hero template for a case-study hero.
  A case study is a blog post and its hero uses the SAME pipeline as every other blog post:
  `generate_hero_b1.py` for the B1 subject, then `render_blog_header.py` for the 1920x1080
  branded composite, per `yourcompany/blog/SKILL.md` Hero Image Generation. The old
  case-study-only B2 composite (the 1946x974 `t1.png` to `t6.png` pack with the "Case Study"
  wordmark, "Client:" logo slot and white circle) is RETIRED for heroes. Do not use it, and do
  not fall back to the older 1600px pack either.

  The B1 subject must be relevant to the CUSTOMER: their building, their product, their
  equipment, or their industry. Write the hero brief around the thing the customer actually
  does, not around a generic B2B office scene and not around YourCompany's product. Read
  the case study body first and name the customer's business in `page_topic`,
  `physical_object` and `why_this_object_belongs`. Worked example:
  For a payment-gateway customer, the hero subject is a person holding a
  chip-and-PIN payment terminal. Brand rules are unchanged: black-and-white photoreal person
  cutout, two brand colors, one or two solid shapes.

NEVER skip the System Crawl when a customer identifier is provided.
  When invoked with a customer name, domain, Attio/HubSpot/Salesforce ID, or YourCompany workflow
  run that names a customer, the skill MUST run the full System Crawl in Step 0 before any
  drafting. Drafting from hand-fed inputs alone (without crawling Attio, Gong, Slack, vault,
  YourCompany workflows, etc.) is forbidden. Reason: it leads to invented quotes when real ones
  exist somewhere in the stack. The crawl is the answer to "why can't we use real quotes."

NEVER ingest a draft containing [QUOTE PLACEHOLDER] blocks (or equivalent invented-quote
markers) as an `existing_draft` input shape. Such drafts may only be ingested as `notes`,
which means their structural framing carries forward but their placeholder quotes cannot
become draft quotes. The Step 0 input adapter MUST grep the candidate draft for
`[QUOTE PLACEHOLDER]`, `[INVENTED QUOTE]`, `[QUOTE TBD]`, or `_paraphrased: true` and
downgrade the input shape automatically. Reason: prevents contaminated drafts from leaking
placeholder quotes into customer-facing posts.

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
| Company name | A human-readable name like "CompanyA" or "CompanyB" | Resolves to your configured CRM company record(s) (e.g., Attio or HubSpot, if used) and the customer's website domain to query downstream systems |
| Company website / domain | URL like `customer.example` | Resolves to your configured CRM company record(s) (e.g., Attio or HubSpot, if used); primary input to enrichment (e.g., Apollo, if used) + favicon/logo resolution |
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
| 6 | **Team chat (e.g., Slack, if used)** | Public channels: search the customer name + each named stakeholder; private channels: same searches limited to channels the bot has access to. Read full threads where matches surface | `mcp__slack... slack_search_public_and_private`, `slack_search_channels`, `slack_read_thread`, `slack_read_channel` |
| 7 | **YourCompany workflow runs (if used)** | The canonical case-study run for this customer (Workflow ID `<WORKFLOW_ID>`, "Create a customer case study", a 4-task skill-driven flow). Read Task 1 ("CSM: Capture transcript and customer details") form fields: Company name, Company website, CRM ID (e.g., Salesforce ID, if used), Industry, Contact full name, Contact role, Contact email, CSM owner, Interview date, Recording link, Transcript (paste or file), Customer logo, Customer photo, Notes for skill runner. Also surface any other customer-tagged runs (CS workflows, onboarding, support). | `yourcompany-api` skill: `/workflow-runs?workflowId=<WORKFLOW_ID>`, `/workflow-runs/{run_id}/form-fields` |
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
- When a source provides a range, preserve the verified range (or use customer-approved qualification) and record the full source range in the working doc.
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
- If the source gives a range, preserve the verified range (or use customer-approved qualification) and log the full range in the working doc.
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

**Featured-image rule:** Case studies use the SAME hero as every other blog post. The Featured Image Agent (Step 1.5) runs `x_System/Skills/marketing/websites/yourcompany/scripts/generate_hero_b1.py` then `x_System/Skills/marketing/websites/yourcompany/scripts/render_blog_header.py`, ships the 1920x1080 composite, and returns `attachment_id` and `hero_wp_url` to the main thread. Use the standard blog hero pipeline rather than a separate case-study header template. The one case-study-specific requirement is the SUBJECT: the B1 brief must be built around the customer's own building, product, equipment or industry, read out of the case study body, never a generic B2B scene. From the reference notes below, apply only the concept-selection guidance:

1. **Pick template.** Randomly select one of `t1.png` through `t6.png` from `x_System/Attachments/yourcompany-case-study-templates/`. Log template number to working doc. Template geometry is not hardcoded in the renderer; it comes from `scripts/template_metadata.json`.
2. **Generate illustration (B1).** `x_System/Skills/marketing/websites/yourcompany/scripts/generate_hero_b1.py` with the customer's industry and use case as concept input. Same 5-concept brainstorm rule as parent (anchored to customer's role: e.g. compliance officer for an insurer, asset manager for an investment firm). Same disqualification rules apply.
   - Concept standard: prefer customer-specific anchors over generic workflow metaphors.
     Pull from the brief in this order:
     1. A concrete workflow scene from the story
     2. The customer's product, environment, or asset class
     3. Brand or naming motifs that can be represented without becoming a logo wallpaper
     4. Only then, a generic industry/operator scene
   - Avoid concepts that could fit any B2B customer with only the logo swapped.
   - Choose a composition profile before B2 compositing:
     - `wide_desk_scene`: landscape workflow scenes, desks, multi-object scenes
     - `centered_portrait`: tighter human or bust compositions
     - `product_or_landmark`: UI-led, building-led, or object-led concepts
     Record the chosen profile in the working doc beside the template number.
3. **Resolve customer logo.** Priority chain:
   - (a) `assets.customer_logo` from the brief (workflow Step 4 collects this when the input is a workflow run)
   - (b) Customer website markup: header/logo images, inline SVGs, CSS background images, Open Graph image candidates, and any `/logo`, `/brand`, `/press`, `/about`, or media-kit pages on the first-party domain
   - (c) Web and image search focused on the exact company + logo / wordmark / press-kit terms
   - (d) Partner, investor, app marketplace, and speaker pages that may host the official logo asset
   - (e) Fallback provider: Clearbit logo API `https://logo.clearbit.com/{domain}`
   - (f) Manual gate: ask the owner to drop a file into `/tmp/customer_logo_<slug>.png`

   Required search behavior:
   - If delegation tools are available, spin a dedicated logo-search sub-agent whose only job is to mine the best customer logo asset aggressively.
   - If delegation tools are unavailable, execute the same search locally and continue until at least 3 materially different paths have been tried or an acceptable logo is found.
   - Do not treat a single DNS failure, blocked host, or broken CDN path as the end of the search.

   Required logo QA before acceptance:
   - asset type: full wordmark or primary logo preferred; icon-only allowed only as a documented last resort
   - source confidence: first-party source preferred over third-party mirrors
   - background: transparent or clean removable background
   - edge quality: no visible compression halos, jagged edges, or blurry scaling
   - legibility: must remain readable in roughly the client slot size used by the template
   - sizing: rendered width should target 150% of the YourCompany logo width unless a documented aspect-ratio constraint prevents it
   - brand accuracy: text, casing, spacing, and mark shape match the company's real branding
   - suitability: reject favicon-sized files, social-avatar crops, or screenshots of the logo inside a page chrome

   Record in the working doc:
   - every logo source attempted
   - why the accepted candidate passed QA
   - why rejected candidates failed QA
   - whether the final asset is wordmark, stacked logo, icon-only logo, or fallback text
4. **Composite (B2).** `render_case_study_header.py`:
   ```bash
   python3 x_System/Skills/marketing/websites/yourcompany/blog/case-study/scripts/render_case_study_header.py \
     <b1_subject_url> \
     <customer_name> \
     <customer_logo_path> \
     /tmp/case_study_hero_<customer-slug>.png \
     [template_num] \
     [profile_name]
   ```
   Removes white bg from B1 illustration, scales into the white circle, places the customer logo at the "Client:" slot, optionally renders customer name as text fallback if logo missing. Geometry comes from `scripts/template_metadata.json`, not hardcoded constants.

**QA gate** (mandatory): subject not cut off at top/right, customer logo legible at native template size and at WP-served thumbnail sizes, illustration centered in circle, customer name reads correctly, and the rendered logo box sits fully inside the calibrated "Client:" slot. `render_case_study_header.py` now emits `<output>.qa.png` and `<output>.qa.json` for this check. Failure regenerates B1 + B2.
Hard QA: template dimensions match metadata, rendered logo remains within the logo slot.

Logo placement QA:
- the visible logo should sit directly under `Client:` with a small intentional gap
- reject renders where transparent padding makes the logo appear artificially low
- reject renders where the logo spacing drifts materially from the approved case-study template rhythm even if the box technically fits
Soft QA: subject coverage inside the circle, left/right whitespace balance, and minimum edge clearance. If the JSON soft checks fail, do not hand-wave it, either switch profile, regenerate B1, or recalibrate metadata.
Also verify the subject materially fills the circle. If the render leaves conspicuous empty white space that weakens the composition, regenerate B1 or adjust the concept rather than accepting a small centered subject.
Logo QA: reject the render if the logo in the client slot reads as an icon substitute, is too soft to read, appears visually weaker than the YourCompany logo, or materially misses the 150% width target without a documented constraint. Re-run logo search before accepting a poor asset unless the working doc already records an explicit "best available logo is limited" blocker.

**Upload pattern**: Direct WP REST API to `/wp-json/wp/v2/media` (NEVER `upload_media_image` MCP, which silently truncates). Use `requests.post` with auth and Content-Disposition header per the WP upload code pattern. Verify upload dimensions match the active template pack's native output.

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

Default behavior: **hard block** until recorded customer approval is logged in the workflow run and working doc.

This is Task 3 in the 4-task skill-driven YourCompany workflow `<workflow_id>` (if used).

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

Once the live URL is verified (post-publish QA), copy the final published body into `Efforts/YourCompany/Marketing/Case Studies/Case Study - {Customer Name} - {YYYY-MM-DD}.md` with frontmatter linking back to the working doc, the live URL, and the WP post ID. Matches the existing naming convention in that folder.

Auto-archive is off until the owner turns it on; archive only with the owner's approval.

---

## Featured Image System

**Current rule: case-study heroes use the standard blog hero
template.** Run `generate_hero_b1.py` then `render_blog_header.py` and ship the 1920x1080
composite, exactly as a normal blog post does (`yourcompany/blog/SKILL.md` Hero Image
Generation). The image subject must be relevant to the customer: their building, product,
equipment or industry, taken from the case study body. Everything below in this section
describes the RETIRED case-study-only composite and is kept for historical reference only.
Do not build a new case-study hero from it.

The case-study featured image is a deterministically composited PNG at the active template pack's native size, currently 1946x974: one of 6 pre-made templates (background, "Case Study" wordmark, "Client:" label, faded YourCompany card accent, company.example logo, white circle), the generated B1 illustration composited into the white circle, the customer logo placed in the "Client:" slot, optional customer-name text fallback.

**Templates currently ship at 1946x974.** Reason in the Hard Rules section above.

In the active template pack, the built-in YourCompany logo measures approximately 222px wide by 43px tall. Customer-logo sizing is calibrated against that baseline, not against the full client-slot width.

Layout (all 6 share identical coordinates, only background tint differs):
- "Case Study" wordmark: top-left, dark navy
- "Client:" label: mid-left
- Faded YourCompany card geometric accent: lower-left
- company.example logo: bottom-left
- White circle: right side, for the generated illustration

Background tints: `t1` pale blue, `t2` mint, `t3` blush pink, `t4` lavender, `t5` cream/butter yellow, `t6` peach.

**Composite geometry and profiles** live in `scripts/template_metadata.json`. That file is the source of truth for:
- Native canvas size
- White-circle center and radius
- Customer-logo slot box
- Named composition profiles (`wide_desk_scene`, `centered_portrait`, `product_or_landmark`)

When the template pack changes, run `scripts/calibrate_template_coords.py` to get a JSON-friendly starting point, then tune the metadata with one real render and inspect the emitted QA overlay and QA JSON. The renderer should not need code changes for ordinary template or composition tuning.

## Inline Image System

Case-study inline images are not a separate art direction. They use the canonical YourCompany Product Screenshot Replacement System (inlined below from the blog-refresh reference). Seed briefs (worked examples) live at `x_System/Skills/marketing/websites/yourcompany/blog-refresh/reference/screenshot-system-seed-briefs.md`.

Use this system whenever the post is showing a workflow, permission, approval, automation, run state, or product-led transformation. The case-study-specific adaptation is only in subject selection: the screenshots should visualize the customer's actual use case, not a generic product example.

### YourCompany Product Screenshot Replacement System

When a YourCompany product screenshot fails the image audit (outdated UI chrome, pre-rebrand terminology, low resolution, broken render, mismatched style), replace it with an evergreen UI illustration generated through the system below. The system is subject-agnostic and adapts to any post.

The system has six locked dimensions and one generative dimension:

| Dimension | Locked or Generative |
|-----------|----------------------|
| Composition variant frame (A / B / C) | Locked |
| Variant skeleton (fixed chrome zones inside the frame) | Locked |
| Brand color binding | Locked |
| Background shape rules (color + type) | Locked |
| Variant A person diversity rules | Locked |
| Page background and panel separation | Locked |
| UI inside the flexible content zone | Generative, derived from a mandatory subject brief |

The generative dimension is constrained: the agent never invents UI styling. It composes the inner content zone from primitives in a fixed library, populated with copy strings drawn from a stable copy library, sequenced by a mandatory five-step translation method.

#### Composition Variants

Every replacement uses one of three composition variants. The variant is the compositional frame; whatever the original screenshot was illustrating lives inside it.

- **Variant A. Editorial with browser wrapper.** A single black-and-white photographic person beside a UI panel framed by a restrained editorial browser wrapper. The person looks toward the UI panel. Two flat paper-cutout polygon shapes sit behind the person as accent. This variant carries the most "real product" believability and is the dominant lane in any post.
- **Variant B. Single-card focus.** A single dominant UI card occupies most of the frame, anchored by a colored top header strip in the dominant brand color of the moment. The photographic person is reduced to a small flanking accent at the right edge, partially cropped. One paper-cutout shape sits behind the upper-right corner. Strips the composition to a single concept and a single screen.
- **Variant C. Two-surface comparison.** A single photographic person stands on the left. The right of the frame holds two stacked product UI cards comparing two states of the concept (such as limited vs full access, before vs after, owner vs collaborator, restricted vs open) connected by a vertical dashed line. A single paper-cutout shape sits behind the person.

#### Variant Skeletons (locked chrome per variant)

The skeleton is the fixed chrome that every instance of a variant inherits. The agent never modifies skeleton specs; only the inner content zone is generative.

**Variant A skeleton:**
- Browser wrapper: 16-pixel rounded outer corners; 32-pixel top bar in Smoke #EEF0F2; three 12-pixel traffic-light dots top-left in muted Red #FC5E77 / Yellow #FFBE00 / Green #22B07D at 60 percent opacity; soft empty rounded URL pill in Snow #F9FAFB; 1-pixel Fog #DEE4E8 divider beneath the bar; no toolbar, tabs, reload, or visible URL text.
- Card body inside wrapper: pure white #FFFFFF.
- Top-left of card: no logo, chevron, wordmark, or reserved logo slot.
- Title zone: title in Peppercorn #1E2B36 24-point bold + subtitle in Slate #5F7482 14-point regular.
- Left sidebar: 56-pixel column, Smoke #EEF0F2 fill, four small icon tiles stacked (plus-circle, folder, checklist square, bar chart), each in dominant brand color with 2-pixel stroke.
- Main content zone: split or single-column based on the subject brief.
- Optional right column: a mock-viewport primitive showing a recipient or downstream perspective.
- Optional footer caption row: small icon + 12-point Slate caption.
- Person zone: B&W photographic person to LEFT or RIGHT of the wrapper per the diversity slot plan.
- Two paper-cutout shapes behind the person, per the shape rules.

**Variant B skeleton:**
- Single dominant card, pure white #FFFFFF body, 16-pixel rounded corners.
- Top header bar: 48 pixels tall, full card width, fill in dominant brand color of the moment, white 22-point bold title, optional white icon left of title.
- Card body content: small uppercase letter-spaced label in Charcoal #434F5C, 1-pixel Fog divider, then a stack of status rows separated by 1-pixel Fog dividers.
- Optional footer caption row: small icon + 12-point Slate caption.
- Card edge: 1.5-pixel Dolphin #C2CDD6 border + subtle drop shadow (12-pixel blur, 6-pixel y-offset, ~8 percent opacity black).
- Person zone: B&W photographic person partial right-edge crop.
- One paper-cutout shape behind the upper-right corner of the card.

**Variant C skeleton:**
- Two stacked cards on the right two-thirds of the frame.
- Top card: pure white, 12-pixel rounded corners, 2-pixel border in dominant brand color at 35 percent opacity. Header strip 36 pixels tall in dominant-color light tint, 18-point bold dominant-color title, optional icon left of title.
- Bottom card: pure white, 12-pixel rounded corners, 2-pixel border in dominant brand color at 100 percent opacity. Header strip 36 pixels tall in solid dominant brand color, 18-point bold white title, optional white icon left of title.
- Each card: four 44-pixel status rows.
- Connector: vertical dashed line between the two cards, dominant brand color at 60 percent opacity, 6-pixel dashes with 4-pixel gaps.
- Subtle drop shadow on both cards (12 / 6 / ~8 percent).
- Person zone: B&W photographic person, full figure on the left third.
- One paper-cutout shape behind the person.

#### Translation Method (mandatory, every replacement)

Every screenshot replacement goes through this five-step process before any prompt is composed. The output is a written subject brief stored in the working document. No image is prompted without one.

1. **Read the original.** Pull the original screenshot URL, image alt text, the H2 / H3 it sits under, and one to two body paragraphs of context around the image.
2. **Name the concept in current YourCompany terminology.** Write a one-line YourCompany concept name using current rebrand terms. Translate any legacy terms in the source (template, checklist) immediately at this step (workflow, workflow run, library, organization, group).
3. **Identify primary action and surface.** What is the user doing? Pick from a finite verb set: invite, view, edit, approve, schedule, automate, compare, configure, monitor, archive, copy, export, run, route, assign, notify. What is the surface? Pick from: modal, drawer, panel, inline card, full screen, list, comparison, status board, confirmation.
4. **Decompose into primitives.** List the primitives from the UI Primitives Library that should appear in the inner content zone, in reading order. Pull from the library; never invent a new primitive shape inline.
5. **Pick the variant and explain.** Concept that needs a full app surface and supporting context maps to Variant A. Single state or single concept maps to Variant B. Two-state comparison maps to Variant C. Record the reason in one sentence.

Subject brief format (one per replacement):

```
Slot:
Original screenshot URL:
Alt text + section H2/H3 + 1-2 surrounding paragraphs:
Original concept (legacy terms allowed):
Current YourCompany concept (current terms only):
Primary action (from finite verb set):
Surface type:
Variant chosen + reason:
Inner-zone primitives, in reading order:
- [primitive name from library + what it carries]
- ...
Copy strings (exact text the agent will use):
- title:
- subtitle:
- field labels:
- button labels:
- row labels:
- status text:
- caption:
Placeholder identities (drawn from copy library):
- people:
- companies:
- role chips:
- status values:
```

#### UI Primitives Library

The finite, fully-specified set of building blocks. Every YourCompany UI screen the system might need to render is composed of some combination of these. The agent never invents primitive styling.

| Primitive | Spec |
|-----------|------|
| **Status indicator circle** | 24-28 pixel filled circle. Variants: Allowed (dominant brand color fill, white check, 2-pixel stroke), Denied (Dolphin #C2CDD6 fill, white X), Locked (Dolphin fill, white padlock inside), Warning (Yellow fill, white exclamation), Error (Red fill, white slash). Crisp endpoints. |
| **Status row** | Status indicator circle + 14-15 point bold label in Peppercorn (50 percent opacity if restricted) + 12-13 point description in Slate. Row height 44-56 pixels. |
| **Email input field** | 380x40 pixels, white fill, 1-pixel Dolphin border, 8-pixel rounded corners, 14-point Fossil #8E9EAC placeholder, 12-pixel horizontal padding. |
| **Dropdown** | 130x40 pixels, white fill, 1-pixel Dolphin border, 8-pixel rounded corners, 14-point Peppercorn value, chevron-down arrow on the right. |
| **Action button (primary)** | Variable width x 40 pixels, dominant-color fill, 14-point white bold label, 8-pixel rounded corners. |
| **Soft button (secondary)** | Variable x 28-32 pixels, dominant-color light-tint fill, 12-point dominant-color bold label, 6-pixel rounded corners. |
| **Role chip** | Variable x 24-28 pixels, dominant-color light-tint fill, 12-point dominant-color bold text, 6-pixel rounded corners, 8-pixel horizontal padding. |
| **Avatar list row** | 32-pixel circular B&W photo avatar + 14-point Peppercorn label + role chip right-aligned. Used in shares, members, approvals, access lists, watchers, assignees. |
| **Sidebar (Variant A standard)** | 56-pixel column, Smoke #EEF0F2 fill, four icon tiles stacked: plus-circle, folder, checklist square, bar chart, in dominant brand color, 2-pixel stroke. |
| **Modal / panel header** | 24-point Peppercorn bold title + 14-point Slate regular subtitle. No logo, chevron, wordmark, or reserved logo slot. |
| **Section header strip** | Full-card-width, 36-48 pixels tall, dominant brand color fill, white bold title, optional white icon left of title. Used for Variant B card top and Variant C card tops. |
| **Section divider** | 1-pixel line in Fog #DEE4E8 between content rows. |
| **Field row** | Uppercase letter-spaced 13-point Charcoal label + horizontal arrangement of input + dropdown + action button. |
| **Copy-link affordance** | Chain-link icon in dominant color + 14-point bold dominant-color label + soft button on the right + 12-point Slate caption below. |
| **Status footer caption** | Small icon (lock, info, check, warning) + 12-point Slate caption. |
| **Mock viewport (Variant A optional right column)** | 40-pixel rounded rectangle with gray header strip (3 small dots) + content below showing a folder icon + title placeholder bar + 4 placeholder rows with small dominant-color checks. Represents a recipient or downstream view. |
| **Comparison card pair (Variant C)** | Two stacked cards with header strips per the Variant C skeleton, each holding 4 status rows, vertical dashed connector between. |
| **Browser wrapper (Variant A standard)** | Per the Variant A skeleton above. |

When a subject needs a UI shape that is not in the primitives library, the agent does NOT invent one inline. It either expresses the concept using existing primitives, or it falls back to the Recovery and Override path below and flags the gap so the library can be extended through a deliberate spec update.

#### Copy Library

A small stable cast of fictional placeholders. Used across all replacements so the same names, emails, and labels recur predictably.

**People + emails (rotate to fit the brief, B&W avatars vary by visual diversity rules):**
- Elena Alvarez. `person@example.com`
- Tom Reeves. `person@example.com`
- Jay Patel. `person@example.com`
- Configure the people in your company who should review or be notified (name and email).


- Diego Romero. `person@example.com`

**Companies (fictional):**
- acme.com (general)
- clientco.com (client-side placeholder)
- summithealth.com (healthcare)
- bluerivercap.com (finance)
- northwind.io (tech)

**Role chip values (current YourCompany roles):**
- Owner / Admin / Can edit / Can run / Can view / Member / Guest / Viewer

**Status text values (used in status rows):**
- Allowed / Restricted / Visible / Locked / Editable / View-only / Pending / Approved / Active / Disabled / Public / Private

**Step labels (workflow runs):**
- Intake / Review / Edit / Approval / Send / Schedule / Notify / Archive

**Folder / library names:**
- Onboarding / Operations / HR / Finance / Compliance / Sales / Support

Real person names, emails, or company names from YourCompany customers must NEVER appear. Use only the cast above.

#### Variant Mix Across a Post

Variant A is the dominant lane and carries the majority of replacements. The remaining slots split between Variant B and Variant C as compositional rhythm breaks so the set does not feel templated. Variant C carries slightly more weight than Variant B in that split.

#### Brand Color Binding by Variant

- **Variant A is always dominated by Brand Blue #2F6FED.** Brand Blue appears in panel headers, status indicator circles, button fills, role chips, link affordances, and sidebar icons. Do not generate Variant A in any other dominant brand color.
- **Variants B and C rotate across the rest of the brand palette.** Use Brand Green #22B07D, Brand Purple #8A4FFF, Orange #FF931A, or Yellow #FFBE00 as the dominant. Each B or C instance in a post takes a different dominant brand color. Brand Red is reserved for error and destructive semantics; do not use Red as a dominant.

Use only canonical YourCompany brand hex codes from `Efforts/YourCompany/Marketing/Brand/YourCompany Brand System - yourco-brand.md`. Never invent purples, blues, or other shades.

#### Background Shape Diversity

Every image carries one or two flat paper-cutout background shapes (per the YourCompany brand "max 2 shapes, max 2 colors" rule). Background shapes vary across a post in BOTH color and shape type.

Shape colors use only YourCompany Light tints, never full-saturation brand colors:

| Light tint | Hex |
|------------|-----|
| Light Blue | #CFE4F6 |
| Light Green | #D6F2E8 |
| Light Yellow | #FFEFBF |
| Light Red | #F8D8DD |
| Light Purple | #DAD1F9 |
| Light Orange | #FFE4C6 |

The two shapes within a single image use two different Light tints. Across consecutive images, the dominant shape's Light color is different. Every Light tint should appear at least once across a post; Light Red is used sparingly. Pair shape colors so they complement (do not duplicate) the dominant brand color of the same image.

Shape types rotate across geometric primitives: circle, triangle (3-sided), quadrilateral (4-sided: square, rectangle, parallelogram, diamond), pentagon (5-sided), hexagon (6-sided). The two shapes in a single image are different types. Across consecutive images, the dominant shape's type is different. Mix angular and round types across the set.

#### Variant A Person Diversity

Because Variant A is the dominant lane, it must not feel monocultural. Every Variant A instance varies along five dimensions:

1. **Person side.** Rotate position between LEFT of the UI panel and RIGHT of the UI panel.
2. **Person identity.** Vary race and gender across instances. Aim for balance across the post.
3. **Stance and posture.** Vary stance: standing relaxed, leaning, gesturing, walking past, looking down at a device, looking up toward the UI panel.
4. **Action.** Vary the action: presenting to camera, reviewing notes, typing, scrolling a phone, sketching on a tablet, holding documents.
5. **Object or prop.** Vary the prop: phone, laptop, tablet, notebook, document folder, mug, headphones, no prop at all. Apply the Person + Prop Geometric Consistency rule: printed prop graphics must face the camera AND be plausibly readable from the person's angle.

Before generating a multi-image set, write a diversity slot plan in the working document:

| slot | variant | side | person identity | stance | action | prop | shape color 1 | shape color 2 | shape type 1 | shape type 2 |

#### Page Background and Panel Separation

The page background of every replacement is pure white #FFFFFF. The UI card body is also white. To prevent the white card from disappearing into the white page, every panel uses three mechanical separators in combination:

- A 1.5 to 2 pixel border around the card or browser wrapper in Dolphin #C2CDD6.
- A subtle drop shadow on the card or wrapper (~12-pixel blur, ~6-pixel y-offset, ~8 percent opacity black). Subtle, not heavy.
- A colored top header strip on the panel itself in the dominant brand color of the moment.

Do not use tinted, cream, or warm-gray page backgrounds. Do not rely on shadow alone or border alone; the combination is what makes the panel read as separated from the page.

#### Post-Generation QA

Mandatory for every newly-generated image before upload. Every newly-generated image gets a written per-criterion QA in the working document before upload:

| criterion | verdict | note |
|-----------|---------|------|
| not dead, not failed load | PASS / FAIL | |
| no cut-off text | PASS / FAIL | |
| no cropped UI hiding context | PASS / FAIL / N/A | |
| not square or portrait crop | PASS / FAIL | |
| no outdated product UI in image | PASS / FAIL / N/A | |
| no outdated company or product names in image | PASS / FAIL / N/A | |
| no outdated stats inside image | PASS / FAIL / N/A | |
| not blurry, stretched, or low-resolution | PASS / FAIL | |
| no broken or jagged interface lines | PASS / FAIL / N/A | |
| not mismatched style relative to current YourCompany blog standard | PASS / FAIL | |
| no border, frame, or separator artefacts | PASS / FAIL | |
| no impossible UI placement on prop surface | PASS / FAIL | |
| no impossible person+prop geometry | PASS / FAIL / N/A | |
| named anchor is visually identifiable in the image (Specificity) | PASS / FAIL | |
| not a generic stock-archetype subject | PASS / FAIL | |
| no baked-in editorial text (article title, section heading, captions, dates) | PASS / FAIL | |
| no YourCompany logo, chevron, wordmark, reserved logo slot, logo patch, or post-generation logo insertion is present | PASS / FAIL | inline images do not carry a YourCompany logo path |
| no AI rendering artifacts on person's face, skin, or hands | PASS / FAIL / N/A | |
| no AI-hallucinated, smudged, or nonsensical text in any UI element | PASS / FAIL | |

Hard-fail conditions (any single FAIL triggers regenerate, do not upload):
- impossible UI placement on prop surface
- impossible person+prop geometry
- blurry, low-resolution, or artifact-damaged surface detail
- specificity FAIL (anchor not identifiable)
- generic stock-archetype FAIL
- baked-in editorial text
- YourCompany logo, chevron, wordmark, reserved slot, or post-generation logo repair FAIL
- AI person rendering artifact FAIL
- AI gibberish text FAIL

Any two FAILs across all criteria triggers regenerate.

#### Recovery and Override

If a screenshot subject cannot be cleanly expressed using the primitives library and one of the three composition variants:

1. First attempt: re-read the source context and try a different decomposition into the existing primitives.
2. Second attempt: relax the variant choice (try B or C instead of the obvious A).
3. If the subject still cannot be expressed, fall back to `x_System/Skills/marketing/websites/yourcompany/scripts/generate_hero_b1.py` with a section-specific concept. Record the fallback in the working doc with the exact reason.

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
[ ] Step 4:    Customer Approval Gate cleared (approvals.customer_pr + customer_legal in working doc YAML)
```

Parent Step 12 surfaces the draft only after all of the above are complete.

## Reference Files

- [`spine.md`](spine.md): Canonical 7-section template plus a fictional worked example.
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
