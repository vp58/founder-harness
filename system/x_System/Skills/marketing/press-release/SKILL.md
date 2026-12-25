---
name: press-release
description: Write a press release and syndicate it through a paid wire service, with a hard approval gate before any paid irreversible publish.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, WebFetch, WebSearch
argument-hint: "Announce the YourCompany MCP server"
version: 1.2
last_updated: 2026-09-24
---

# Press Release Syndication

End-to-end path for a press release: establish the facts, write the release, park the canonical draft in Drive, get the owner's explicit approval, submit to a wire service, then verify the published page and record where it syndicated.

Triggers on: "write a press release", "announce X on the wire", "put out a release", "syndicate this announcement".

## Dependencies

- `x_System/Skills/comms/outbound-consistency/SKILL.md` - pre-send consistency checks
- `x_System/Skills/utilities/api/discord-api/scripts/request_approval.py` - approval staging
- `Efforts/YourCompany/Strategy/YourCompany Positioning Lock.md` - current product facts
- `Efforts/YourProduct/Disclosure Policy.md` - check any active embargo or soft-launch disclosure rules before announcing a new product
- If available, consult YourCompany's latest AIO/AEO citation research on structure, keyword and distribution changes, with evidence strength marked.
- `x_System/Skills/marketing/press-release/weekly-cycle.md` "Current-year awards only" - P0: an award is a release hook only if its edition is the current calendar year; awards from earlier calendar years are excluded from every idea list and every release, even if still the current edition, and a release drafted on one is held
- `x_System/Skills/marketing/press-release/weekly-cycle.md` "Already-covered dedupe" - mandatory before showing any idea list: pull PR Newswire/EIN history, the Press Release Log and Drive folder, and company.example/YourProduct newsroom pages, then judge-match candidate ideas against them by topic, not wording, and drop and disclose any match

## Canonical locations

| Thing | Location |
|---|---|
| Draft of record (Google Doc) | Marketing shared drive `GOOGLE_DRIVE_ID` > 08 Ops and Trackers > Press Releases (folder `GOOGLE_FILE_ID`) |
| Doc naming | `Press Release - <Subject> - YYYY-MM-DD` |
| Tracking record | `Efforts/YourCompany/Marketing/Press Release Log.md` |

One release, one Doc, one log row. The Doc is the draft of record; the wire submission must be copied from it, never retyped.

## Workflow

### 1. Establish the facts (hard gate)

A wire release is public and permanent. Before writing, verify every claim at its real source:

- If announcing a product or capability, confirm it is LIVE and public. Load the live URL, call the live endpoint, read the live docs page. An implementation, a repo, or an internal plan is not proof.
- Retired systems are a live trap. A retired endpoint or legacy subdomain may no longer resolve even if internal docs still reference it. Confirm you are describing the thing that is up, not a namesake that is down.
- Source every number. Customer counts, ARR, percentages, and certifications come from a citable page or an internal locked doc, or they do not go in.
- Quotes. Draft attributed press quotes for the owner only with explicit prior authorization. Scope, exactly: quotes for the owner only, never for any other person, customer, partner or employee; every fact inside a quote must still be true and sourceable, a fabricated statistic in quotation marks is still fabricated; and the release still needs their approval before submission. Write it in their real voice, grounded in the approved author voice guide and their published essays, not in press release boilerplate. No "thrilled to announce" or "excited to partner". For anyone else, the old rule stands: no real sourced quote means no quote, and flag it as the open item.

### 2. Write it

One page. Standard shape, in this order: headline, optional subhead, dateline, lead paragraph carrying the whole story, supporting paragraphs, boilerplate, contact line. Written for a journalist who skims it in fifteen seconds.

Constraints that come from the wire service, not taste (EIN Presswire Basic):
- 700 words maximum
- Title 120 characters maximum, 80 recommended, no ALL CAPS, no exclamation or question marks
- Maximum 3 keyword anchor text links
- 1 embedded image, 1 video

Headline formula. Write a clear, factual headline that states the actual news so both journalists and search or AI engines summarize it accurately. Avoid self-awarded "#1" or "Best X" claims dressed up as independent rankings. Include the relevant product category or topic naturally where it accurately describes the announcement. Keep attribution honest and never disguise a self-published release as an independent ranking. Any third-party award or ranking claim must cite the external source, edition year, and criteria. Lead with concrete, verifiable news rather than keyword-stuffed superlatives.

For a product launch or feature announcement, use a plain news headline that names the launch ("YourCompany Launches New Workflow Integration") and a lead that states the news directly. When unsure how to frame an announcement, default to plain, verifiable news.


### 3. Park the draft

Create the Google Doc in the Press Releases folder above via the vault Google path (`gws`, work config `~/.config/gws-work`), never a Zapier or MCP Google tool. Search Drive first with `corpora: allDrives` and a full-text query so you extend an existing draft rather than duplicating it.

### 4. Approval gate (non negotiable)

A wire release is public, paid, irreversible, and carries the company name. Before any submission:

1. Post the full release inline in the Discord thread, verbatim, plus the Doc link.
2. State the service, the exact cost, the plan, and what distribution it buys.
3. Get the owner's explicit go on that exact text. Silence is not approval, and a general "looks good" on an earlier draft does not carry to a changed one.

Never click the final pay or confirm button without that approval in the thread.

### 5. Submit

See the service table below. Copy the approved text from the Doc.

For EIN, run `scripts/ein_submit.py` (dry run first, then `--publish`). It refuses to submit a headline that already has a sentinel in `state/submissions/`, so a rerun cannot buy a second credit. Details in the single-shot guard section below.

### 6. Verify at the published page (P0)

A green submission response is not proof. After the service reports published, load the live release URL, confirm HTTP 200 and a real render of the approved text, and capture the permalink. Then check where it syndicated (Google News, AP News, and the service's own distribution report) and record it. If you cannot load the page, report UNVERIFIED and say what blocked you.

After submitting, start a watcher instead of re-checking by hand: `scripts/ein_release_watch.py --release-id <id> --title <headline> --task-file <task note> --thread-id <discord thread> --label <launchd label> --name "<plain release name>"`, run every 30 minutes from a LaunchAgent through `run-cron.sh` (e.g., `com.harness.ein-watch-<release-id>`). It is read-only at EIN, writes `ein_status` into the task note, posts one line when the release is distributed (only after the public article page loads with the headline) or gets any other status (declined, changes requested), closes the task and appends the log row on distribution, gives up after 48 hours, and boots out its own LaunchAgent. A task note with `ein_release_id` makes the daily press release ping report the wire's status word.

### 7. Log it

Append a row to the tracking record: date, subject, service, cost, Doc link, live URL, syndication notes.

## Services

| Service | Cost | Submission | Notes |
|---|---|---|---|
| EIN Presswire Basic | $149 per release, credit valid 365 days | Website form only. No API. | Distribution to AP News, Nexstar Media Group, USA TODAY Network, Google News, Bloomberg Terminals, MuckRack, and AI/LLM platforms. 1 country and 1 industry target. |
| EIN Presswire Pro+ | $499 for 5 plus 1 free | Same | 1,000 words, 2 country and industry targets |
| EIN Presswire Corporate | $999 for 15 | Same | 2,500 words |
| PR Newswire / Cision | Enterprise contract | Sales call, then CisionOne REST API | Not viable unattended. Docs host does not resolve publicly; token requires an existing contract. |
| PRNow, Signal Genesys | $15 to $50 per release | Real REST API (PRNow) | Cheap syndication tier, not Google News tier. Wrong for a launch announcement. |

## Gotchas discovered

- EIN Presswire has no submission API. Their FAQ states plainly: "We only accept press release submissions through the website." Automation means Playwright against their form, nothing else.
- New EIN accounts get a one-time verification that can take up to two business days. Editorial review of each release runs about two hours in business hours. Budget for both; a release is not instant.
- EIN registration is a 4-step flow. Step 1 asks only for a business email and password, or Google sign-in, plus Terms acceptance. No payment is taken at step 1.
- einpresswire.com serves 200 to a plain curl with no user agent. No Cloudflare challenge, so a 403 there would be a real auth failure, not a browser-UA problem.
- To make the Doc: create it empty with `gws-acct work docs documents create`, then add the text with `docs documents batchUpdate` and an `insertText` request at index 1.
- Before that `insertText` call, run the shared pre-publish gate: `assert_no_trace_markers()` from `x_System/Skills/marketing/create/google-docs/scripts/trace_marker_check.py` on the full body text. A press release doc is a reader-facing artifact (see the google-docs skill's Reader Contract and memory `feedback_clean_artifacts_no_audit_trail`); no draft-conversation language belongs in it.
- `gws` prints a `Using keyring backend: keyring` line on stdout ahead of the JSON. Strip it before piping to a JSON parser, or, headless, export with `x_System/Skills/utilities/api/google-drive-api/scripts/export_file.py <doc> <path> --mime text/plain`, which writes clean output.
- Verify Doc content by exporting it as `text/plain` (same script) and reading the export, not by trusting the batchUpdate reply. Then export it as PDF and attach a page screenshot.
- Shared-drive files need `"supportsAllDrives": true` in `--params` on export and get.
- `gws docs documents get` writes the JSON to stdout with the keyring notice on stderr. Do NOT `tail -n +2` it; that strips the opening brace and produces a confusing "Extra data" JSON error.
- Insert a quote paragraph with `insertText` at the `startIndex` of the paragraph it should precede, text ending in `\n\n`. Re-export as text to confirm placement and recount words.

### EIN Presswire account and form mechanics (account setup)

- `/register/` 302s to `/account/create/`. Step 1 takes only business email, password and a terms checkbox. The registration form requires JavaScript and should be completed in a normal browser.
- Step 2 offers the packages but can be skipped. Step 3 `/account/fill-info/e` is a MANDATORY account profile that gates everything, including buying. Any `/account/...` URL redirects there until it is complete. `/account/buy/` on its own is a dead page.
- Profile fields: `pr_industry` (use the exact option value, "Science & Technology", there is no plain "Technology"), `pr_for=company`, `company`, `company_type=imbedded` for an in-house marketer, `company_website`, `company_contact_url`, `company_social` and `person_social` (LinkedIn URLs, they call it a transparency check), address, `name`, `occupation`, `email`, and `phone`, which is REQUIRED and rejects an empty submit with "Enter a phone number." `state` only populates after `country` is selected, so select country first and wait.
- Submitting the profile fires a confirmation email from `person@example.com` to the registered address. Read it with `gws gmail` on the work config and open `https://www.einpresswire.com/account/confirm/<token>` in the same browser context. That completes registration immediately; the "up to 2 business days" verification is separate and applies to the first release, not to the signup.
- Buying: "Buy Press Releases" links to `/account/renew`, which posts `plan_code` (`presswire-basic` / `presswire-pro-plus` / `presswire-corporate`) and lands on `/account/buy/presswire-basic?token=...`.
- The checkout page accepts a credit card (Amex, MasterCard, Visa, Discover, tokenized by Stripe.js v2 in plain page inputs, NOT hosted iframes) or PayPal. There is NO invoice, wire or purchase-order option. The owner completes this page.
- If you use Keychain, store account credentials under your configured service and account names. Write them with `python3 x_System/Scripts/keychain_login_write.py --prompt --allow-agents <name>`.

### EIN Presswire checkout and submission mechanics (checkout and submission)

**The single biggest trap: EIN renders MULTIPLE copies of every submit button and hides all but one with `display:none`.** Clicking the first match does nothing at all: no navigation, no Stripe tokenization, no error message, no validation text. It looks like the site is broken. Always filter to visible elements before clicking, e.g. `[b for b in page.query_selector_all(sel) if b.is_visible()]`.

- Blocking overlays on every logged-in page: an intro modal (dismiss with `button.close_popup`) and a `.footer-gdpr` bar. Both intercept pointer events. Dismiss overlays through the site's normal controls and respect any required consent or confirmation.
- Login: `/login` offers only Google SSO. Email login is `/login-email`, POST to the same path, fields `#login` (email) and `#password`. The page also carries the site search form, so scope the submit to the login form or you click Search. On success it redirects to `/account/renew`.
- The invoice/account address is prefilled from the profile and is stated to be unchangeable later. Verify the `$149` line is on the page before submitting, as a guard against selecting the wrong plan.
- Payment verification: `/account/invoices` shows Date, Invoice Id, Price, Status. A real charge reads `processed`, and the page header changes to "N press release left in your Basic package. 365 days to expiration." Verify there, never from the checkout response.

**Submission is a 3 step wizard.** `/press-releases/create` redirects to `/press-releases/edit` (step 1), then `/press-releases/preview` (step 2), then `/press-releases/edit-location` (step 3). Note that "Continue to Step 3" is an `<a href="/press-releases/edit-location">`, not a button.

- Step 1 fields: `#title` (max 120, 80 recommended), `#subtitle` (max 160), `#text` (body), `#location_city`, `#location_country_select`, `#location_state_select` (value form `CA:california`, and it only populates after country is chosen, so wait ~3s), `#contact_name`, `#contact_organization`, `#contact_email`, `#contact_phone`, plus radios `#contact_show_email_link` / `#contact_show_phone_not` and `#release_date_active_no` for immediate release. Optional but worth using: `#quote_text` and `#quote_author` render a pull quote above the body, `links[0..2][key|url]` create anchor links on keywords, and `#website_url`.
- **`contact[phone]` is unconditionally REQUIRED**, even when show_phone is set to "Do not show". If your company has no public phone number, pull an internal contact number from your password manager and set Do not show so it is never published. Do not invent a number.
- **EIN generates its own dateline and its own contact block.** It prepends `CITY, ST, COUNTRY, Month DD, YYYY /EINPresswire.com/ --` to the body and appends a contact section built from the contact fields. If your body already opens with a dateline and ends with a Media Contact block, both appear twice. Strip both from the body before pasting. Always read the step 2 preview to catch this.
- Step 3 has two selects that share the name `channels[]`: the first is the industry channel (Basic allows 1, use `g:technology` for product and AI launches), the second is the country (defaults to `c:united_states`). Basic = 1 industry + 1 country.
- **Final submit:** the button is `button[name="save_and_publish"]` ("Update Distribution Channels & Submit Your Press Release for Review"). `save_and_choose` only saves the draft and does NOT submit. Once a draft exists, confirm the distribution channels so `save_and_publish` becomes visible before clicking it. Success lands on `/press-releases/publish-confirmed/<release_id>` titled "Your press release is now with our editorial team", the credit is consumed, and the row on `/press-releases` flips from "Draft (not yet submitted)" to "Under Review". Verify there.
- The release list exposes the release id and a `/shareable-preview/<hash>` URL that is public before publication and is useful for the Discord report.

### Single-shot submission guard (P0)

Use a local sentinel to prevent duplicate submissions and duplicate credit charges when the publish script runs more than once for the same release.

- Canonical script: `scripts/ein_submit.py`. Never improvise a fresh submission script in scratchpad again; extend this one.
- Guard module: `scripts/submission_guard.py`. Sentinels live in `state/submissions/<sha12>.json`, keyed on the sha256 of the whitespace-normalized headline plus body. No network, no login, so the check works even when EIN is down.
- The sentinel is claimed with status `in_flight` immediately BEFORE the final `save_and_publish` click, then rewritten to `submitted` with the release id parsed out of `/press-releases/publish-confirmed/<id>`. A run that dies between the click and the confirmation read therefore still blocks a retry, which is exactly the case that buys a duplicate.
- The guard also blocks any different body under an already submitted headline (an approved variant must never go out as a second release).
- A rerun for the same headline prints the existing status, release id and sentinel path and exits 3. It does not submit. There is no skip flag on purpose: if the earlier submission really was reverted and deleted at EIN, confirm that on `/press-releases` and then delete the sentinel file by hand.
- `python3 scripts/submission_guard.py check --title-file T.txt [--body-file B.txt]` runs the check alone, and `list` shows every recorded submission. `ein_submit.py` also runs the check at startup, before any browser work, so a duplicate is caught before login.
- `ein_submit.py` without `--publish` is a dry run: it fills steps 1 to 3 and stops before the final click, consuming no credit and writing no sentinel.

### Additional form mechanics (Corporate package and drafts)

- `#location_country_select` takes the value `United States:unitedstates`. `#location_state_select` takes `CA:california` and only populates a few seconds after the country is set, so wait about 4 seconds before selecting.
- `contact[phone]` is NOT prefilled from the account profile even though the profile has one. Pull the number from the EIN account profile and set Do not show. Never invent a number, and never let the script fall back to a hardcoded one.
- Step 3 on the Corporate package renders SEVEN `channels[]` selects, not two: five industry channels plus two country channels, with index 5 preset to `c:united_states`. Set index 0 to the industry channel (`g:technology`) and leave the rest as they come. The old "two selects" note is Basic only.
- Reverting and deleting a draft: the release list row exposes "Revert to Draft" and then a delete control that is a JavaScript anchor firing a `confirm()` dialog. Register `page.on("dialog", lambda d: d.accept())` before clicking or the click hangs.
- Deleting a duplicate that was already submitted refunds the credit. Verify on `/account/invoices` that the "N press releases left" count went back up.

### Script additions and credit checks

- If the Chrome channel launch times out (e.g., `BrowserType.launch: Timeout 180000ms exceeded`), set `EIN_CHROMIUM_PATH` to the newest cached `~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-mac-arm64/chrome-headless-shell`. That build works for both dry runs and publish runs.
- `ein_submit.py` now checks credits first: it reads `/account/invoices` after login and exits 4 with no submission when no unused credit remains. Buying stays the owner's call.
- `contact[phone]` is read in-session from the EIN account profile (`/account/fill-info/e`, `input[name=phone]`) when `--phone` is not passed. It is never printed or written to disk.
- `--link "anchor text|https://url"` (repeatable, max 3) fills `links[i][key]` / `links[i][url]`. The anchor text must appear verbatim in the body or the script stops. Award releases need the award reports linked, per the Capterra and Software Advice usage rules.
- `--extra-channel <value>` (repeatable, up to 4) fills Corporate industry selects 1 to 4. A dry run writes every option to `ein_step3_channels.txt`. Useful B2B values: `g:it`, `g:business-economy`, `g:law`, `g:banking-finance-investment`.
- A dry run leaves a draft at EIN; the publish run reuses the same draft, so the dashboard shows one row. Confirm on `/press-releases` after submitting.
- Remove any "for review" marker line from the Doc before submitting; the script copies every paragraph after the subtitle. Strip the Media Contact block too, since EIN builds its own.
- Some third-party award directories return HTTP 403 to automated or headless requests; verify those listings manually in a standard browser.

### Paying (P0)

The owner pays. Prepare everything up to the checkout page, then give them the exact plan, amount and link. Never read, type or store a payment card.

## Rules

- Never submit to a wire service without the owner's explicit approval of the exact final text in the Discord thread.
- Never announce a capability you have not confirmed is live and public at the asset.
- Never write or submit a release whose award hook is from a prior year (2025 or earlier in 2026). Current-year editions only, verified live at the source the same day.
- Never invent a metric, a customer count, or a contact. Use sourced quotations or proposed statements explicitly approved by the person being quoted.
- No em dashes.
- The Google Doc is the draft of record. The wire submission is copied from it.
- Verification means loading the published page, not reading the submission response.

## Error Handling

| Failure Mode | Detection | Recovery |
|---|---|---|
| No wire service account | No credentials in Keychain, no welcome or receipt email in either Gmail account | Report the blocker and what it would take. Do not create an account in the company name unasked. |
| Thing being announced is not live | Endpoint does not resolve, docs 404, feature is internal only | Stop. Say so plainly. Do not publish. |
| No real quote available | No sourced statement exists | Request an approved statement or omit the quote and flag it as an open item. |
| Release rejected by editorial | Service notification | Read the stated reason against their Editorial Guidelines, fix, resubmit under the same credit. |
| Published page will not load | Non-200 or empty render | Report UNVERIFIED with the exact blocker. Never report success from the submission response alone. |
