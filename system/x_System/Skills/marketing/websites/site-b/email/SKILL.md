---
name: site-b-email
description: Create, QA, schedule, and post-check site-b marketing emails in HubSpot (configured portal). Use this skill whenever the request involves a site-b email, newsletter, blast, video email, product email, or send to the site-b audience, and whenever anyone asks which list to send site-b email to. It distinguishes the verified sending list from unverified lists that can trigger a campaign suspension.
argument-hint: "[create|qa|schedule|check] [topic or email id]"
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebFetch
deps: [utilities/api/hubspot, comms/outbound-consistency, marketing/websites/site-b, thinking/proactive-skill-design]
version: 1.3
last_updated: 2026-12-23
---

# site-b Email (HubSpot)

If you use HubSpot for site-b, build marketing emails in the configured portal and verify its settings against the live API. Schedule or send emails only with the owner's approval.

## P0: the only list you may send to

**Send to the approved verified ILS list.** Require DYNAMIC and COMPLETE status.
Use the verified list URL from your portal configuration.

Look up its corresponding legacy (v1) list ID. A HubSpot email object references BOTH: `to.contactIlsLists.include = ["<verifiedIlsId>"]` and `to.contactLists.include = ["<verifiedLegacyId>"]`. They are the same list.

Verified list filter (read back from `GET /crm/v3/lists/{listId}?includeFilters=true`), all ANDed:
- `site-b_audience` IS_ANY_OF `true`
- `site-b_mv_result` IS_ANY_OF `ok` (MillionVerifier verdict; enumeration values are `ok`, `catch_all`, `unknown`, `invalid`, `disposable`)
- `site-b_suppress` IS_NONE_OF `true`
- `hs_email_hard_bounce_reason_enum` IS_NONE_OF OTHER/POLICY/MAILBOX_FULL/CONTENT/SPAM/UNKNOWN_USER
- `hs_email_optout` is false

`includeObjectsWithNoValueSet` is FALSE on the `site-b_mv_result` clause by design: anything unverified cannot slip into the send.

### NEVER send to these

| List | Name | Size | Why it is a trap |
|---|---|---|---|
| Unverified | Safe To Send | Variable | A misleading name can conceal invalid, catch-all, unknown and disposable addresses despite bounce and opt-out suppression. |
| Raw | Configured raw audience list | Variable | The full raw audience is for record-keeping only. |
| Other brand | Another brand's marketing contacts, if applicable | Variable | Keep audiences separate while preserving legitimate overlap. Never target another brand's list or edit its filter to fix site-b. |

If a future list supersedes the verified list, it must carry the same `site-b_mv_result = ok` clause. A list without that clause is not safe, whatever it is named.

## Why verification is mandatory

Sending to an unverified list can trigger an automatic suspension. Inspect results using `GET /marketing/v3/emails/statistics/list`:

- Compare selected, sent, delivered, hard-bounced, dropped, opened and clicked counts.
- Check the bounce ratio and account for differences in snapshot timing.

Verify every imported audience and classify each address as ok, catch-all, unknown, invalid or disposable. Store each verdict in `site-b_mv_result` and exclude missing or unsuccessful verdicts from the verified list.

Rule that follows: **a site-b send that is not filtered on a verification verdict damages sender reputation for all brands sharing the sending domain.**

## Reference implementation: approved email template

Use an approved reference email. Clone this shape, do not invent one.

Example reference email and module layout. Use the owner's approved template, sender settings, brand assets and links for actual sends.

- Name: `[site-b - Blog] <Topic> Video - Send <n>`
- Subject: `New Video: <what the viewer will see>`
- Preview text: `<One line on what the reader can use today.>`
- State `SCHEDULED`, `publishDate` in UTC, `type` BATCH_EMAIL, `isAb` false, `jitterSendTime` false, `sendOnPublish` true
- `clonedFrom` <sourceEmailId>
- Campaign: `site-b`, guid `<campaignGuid>`, `campaignUtm` `<campaignUtm>`
- From: `fromName` `<approvedSenderName>`, `replyTo` `<approvedReplyTo>`, `customReplyTo` `<approvedCustomReplyTo>`
- Subscription: `Marketing Information`, id `<subscriptionId>`, office location id `<officeLocationId>`
- Audience: `contactIlsLists.include ["<verifiedIlsId>"]` / `contactLists.include ["<verifiedLegacyId>"]`, no exclusions, `suppressGraymail` false
- Template: `emailTemplateMode` DRAG_AND_DROP, `templatePath` `@hubspot/email/dnd/Start_from_scratch.html`

### Module stack (in order)

1. `module-0-0-0` @hubspot/image_email: site-b logo, 250x41, src `<approvedHubSpotLogoUrl>`, links to `https://site-b.example/`
2. `module_10000000000001` @hubspot/image_email: the clickable video still, 560x315, src `.../Imported%20sitepage%20images/<video-still-with-play-button>.jpg`, whole image links to the YouTube URL
3. `module-2-0-0` @hubspot/rich_text: H2 headline, 28px
4. `module-3-0-0` @hubspot/rich_text: two body paragraphs, line-height 175 percent
5. `module-4-0-0` @hubspot/rich_text: three checkmark bullets, the check is a `✓` in a 28px `#eef4ff` rounded block, tick color `#2f6fed`, bold lead-in then normal text in `#1a1a2e`
6. `module_10000000000002` button: text `Watch Video`, background `#22B07D`, white bold 14px Helvetica, corner_radius 8, destination the YouTube URL
7. `module-7-0-0` @hubspot/rich_text: the bottom video CTA card, `#eef4ff` panel, one line of copy matching the video, site-b green `#22B07D` "Watch on YouTube" button. If the owner uses video rotation, follow `reference-video-cta-rotation.md` and reserve this slot for the approved video CTA.
8. `module-8-0-0` @hubspot/follow_me_email: use only the brand's approved social profile URLs
9. `module-8-0-1` @hubspot/email_footer: `unsubscribe_link_type` `both`

### Style settings (email-level)

background `#F1F2F5`, body `#FFFFFF`, primary font Helvetica,Arial,sans-serif at 16px `#5F7482` / 125 percent, H1 36px `#434F5C`, H2 28px `#434F5C`, links `#2da3e1` underlined, button `#22B07D` white bold 14px, divider `#eef0f2`.

### Brand constants

Use the brand's approved CTA, heading and link colours. Use the configured brand asset directory, such as `x_System/Attachments/site-b-brand/`, for approved logos, icons and images. Images used in an email must be uploaded to HubSpot File Manager first and referenced by their hubfs URL; do not hotlink from site-b.example.

### Clickable video thumbnail recipe

For each new video: download `https://i.ytimg.com/vi/<videoId>/maxresdefault.jpg` (already 1280x720, never upscale), composite the approved play button with PIL, save to `x_System/Attachments/site-b-<topic>-manual-video-thumb-play.jpg`, VIEW it, then upload to File Manager. Example play button spec: white rounded rectangle outline 150x132, corner radius 24, stroke 7, with a white triangle 44x50 inside, offset 4px right of the rect centre. Place it over the photo without obscuring text or straddling a panel boundary. For a thumbnail with a text panel on the right third, try centring it around x=575, y=340. In the email the module renders it at 560x315 and the whole image links to the YouTube watch URL.

Follow the configured UTM convention, for example `utm_source=site-b&utm_medium=email&utm_campaign=<campaign-slug>&utm_content=<placement>` (example placements: `video-thumbnail`, `watch-cta`, `text-link`, `header-logo`).

## Procedure

### Step 0. Read before touching anything

```bash
TOKEN=$(__HARNESS_HOME__/x_System/Scripts/get-secret.sh hubspot-private-app-token)
curl -s -H "Authorization: Bearer $TOKEN" \
  "https://api.hubapi.com/marketing/v3/emails/<referenceEmailId>" > /tmp/site_b_ref_email.json
```
Never Zapier MCP, never `hubspot-api-key`. Details: `x_System/Skills/utilities/api/hubspot/SKILL.md`.

### Step 1. Confirm the audience is still clean

```bash
curl -s -H "Authorization: Bearer $TOKEN" "https://api.hubapi.com/crm/v3/lists/<verifiedIlsId>" \
 | python3 -c "import json,sys;d=json.load(sys.stdin)['list'];print(d['name'],d['processingType'],d['processingStatus'],d['size'])"
```
Expect DYNAMIC / COMPLETE and a size consistent with the last verified baseline. If `processingStatus` is not COMPLETE, wait; a recomputing list can send to a stale membership. If the size has moved by more than a few thousand, find out why before sending.

**New contacts added since the last MillionVerifier run have no `site-b_mv_result` and are therefore excluded from the verified list by design.** To include a new cohort you must verify it first: export their emails, run a MillionVerifier bulk job (API key in Keychain, `millionverifier-api-key`), then write the per-address verdict back to `site-b_mv_result` with a `crm/v3/objects/contacts/batch/update` job. Never widen the list filter instead of verifying.

### Step 2. Create the email

Clone the reference rather than building from scratch, so the template, from-address, subscription and audience carry over:

```bash
curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"id":"<referenceEmailId>","cloneName":"[site-b - Blog] <Topic> - Send N"}' \
  "https://api.hubapi.com/marketing/v3/emails/clone"
```
The source id goes in the BODY. `POST /marketing/v3/emails/{id}/clone` returns a bare HTML 404, not a JSON error, so it looks like a scope problem when it is actually the wrong path. The clone lands as `state: DRAFT` with `publishDate` reset to now, and carries over audience (ILS and legacy IDs), from, reply-to, subscription, campaign, template and every module.
Then `PATCH /marketing/v3/emails/{newId}` with the changed `subject`, `content.widgets.preview_text.value`, the rich-text module HTML, the image `src`/`link`, and the button `destination`/`text`. Confirm every change with a fresh GET; do not trust the 200.

Follow the configured naming convention, for example `[site-b - Blog] <Topic> - Send N`.

Verify marketing email read and write permissions on the configured private app and check workflow access if needed. Validate cloning, PATCH and File Manager upload on a draft. Do not silently fall back to a different audience.

Images: upload with `POST https://api.hubapi.com/files/v3/files` as multipart, `-F "file=@<path>" -F "folderPath=/Imported sitepage images" -F 'options={"access":"PUBLIC_INDEXABLE","overwrite":true,"duplicateValidationStrategy":"NONE","duplicateValidationScope":"ENTIRE_PORTAL"}'`. The response returns `url` (the hubfs URL to put in the module) plus `width`/`height`, which is your dimension proof.

PATCH shape that works: send the WHOLE `content.widgets` object back, not a partial. Read the clone's widgets, mutate the fields you need, then `PATCH /marketing/v3/emails/{id}` with `{"subject": ..., "content": {"widgets": {...}}}`. Preview text lives at `content.widgets.preview_text.body.value`, not in a top-level field.

### Step 3. QA gate (all of it, before scheduling)

1. Audience: `to.contactIlsLists.include == ["<approvedIlsId>"]`. STOP if any other list is selected.
2. Subscription matches the owner's approved marketing subscription; footer module present with `unsubscribe_link_type: both`.
3. Verify the sender name, reply-to address and custom reply-to address against the owner's approved sender settings.
4. Set the subject and preview text. Check the subject, preview and body against the brand's approved style guide.
5. Every link resolves (curl each URL, expect 200) and every outbound link carries the campaign UTMs.
6. Every image src is a hubfs URL, loads 200, and has explicit width and height. Verify dimensions on disk before upload per the asset-dimensions P0.
7. Run `x_System/Skills/comms/outbound-consistency/SKILL.md` on the copy. Any relative-time phrase ("today", "this week") must be verified against the actual scheduled send date or replaced with an absolute one.
8. **Link domain check (P0).** Verify every destination against the owner's approved domains for this campaign. Check the body, buttons, promo cards, image links, footer, signature and tracked URLs. Search the entire email JSON for prohibited domains and expect zero hits. If video rotation is enabled, use the next video in the rotation ledger (`reference-video-cta-rotation.md`) for the bottom CTA and avoid repeating the previous send's video.
9. With the owner's approval, send a test to the designated test inbox in the HubSpot UI and read it on desktop and mobile before scheduling.

### Step 4. Schedule

Scheduling and sending a marketing email to third parties is an outbound action: **The owner's explicit approval of the exact draft and the audience is required first.** Present subject, preview text, from, audience list id and size, send time, and the full body copy, then wait. Do not schedule off an ambiguous "go" that was answering a preview question.

The weekly agent sends through `weekly_email_agent.py approve`. Any other future-dated send is scheduled in the HubSpot UI only. **Never PATCH `publishDate` then POST `/publish` to schedule:** on a DRAFT, HubSpot saves `publishDate` as the save time, whatever date you send, and `/publish` with `sendOnPublish: true` then sends at once. Check the saved timestamp in the revision history (`GET /marketing/v3/emails/{id}/revisions`) to detect unintended immediate sends. No API-set future date has ever been shown to hold. Never test scheduling with a publish call on a real email or list. `publishDate` is UTC; convert carefully to the intended local time.

Never unschedule, modify, or cancel an already-scheduled email without a fresh instruction naming that email.

### Step 5. Post-send verification at the asset (P0)

A green schedule is not proof of anything. After the send time passes, read the real numbers:

```bash
curl -s -G -H "Authorization: Bearer $TOKEN" \
  "https://api.hubapi.com/marketing/v3/emails/statistics/list" \
  --data-urlencode "emailIds=<emailId>" \
  --data-urlencode "startTimestamp=2026-08-30T00:00:00Z" \
  --data-urlencode "endTimestamp=2026-09-02T00:00:00Z"
```
`startTimestamp` and `endTimestamp` are REQUIRED; omitting them returns `Unable to parse value for query parameter: startTimestamp`, not a helpful error.

Read `counters` (sent, delivered, hardbounced, dropped, open, click, spamreport, unsubscribed) and `ratios.hardbounceratio`.

- hardbounceratio under 2 percent: healthy, continue.
- 2 to 5 percent: stop scheduling the next send, investigate which cohort bounced, re-verify that cohort.
- above 5 percent: treat as an incident. HubSpot will likely have auto-stopped the send already. Do not send again from this domain until the audience is re-verified.

Also confirm in the UI performance tab, and report the real numbers to the owner rather than "it sent".

## Audience mechanics you will need

Custom contact properties in play: `site-b_audience` (bool, the brand stamp), `site-b_mv_result` (enum: ok / catch_all / unknown / invalid / disposable), `site-b_suppress` (bool), `site-b_yourco_overlap` (bool, legitimate pre-existing contacts shared with the other brand), plus the Sendy import fields `site-b_sendy_status`, `site-b_gdpr`, `site-b_optin_method`, `site-b_joined_date`, `site-b_last_activity`.

Use source attribution to identify the brand and independently confirm marketing eligibility before enrolling contacts. YourCompany contacts carry company.example URLs, which is what keeps the two audiences apart.

`hs_marketable_status` is a MANAGED property. A direct API write returns 200 and silently no-ops. Marketing status changes only via a HubSpot import job, the UI bulk action, or a workflow. Check for workflows that reverse marketing-status changes and monitor usage against the portal's contact limit.

## Open item

Confirm that signup automation sets the audience flag and appropriate marketing status. Verify new signups before admitting them to the sending list.

## Keeping the verified list fresh

The dynamic list depends on two properties. Maintain both with the following automation:

1. **HubSpot audience workflow** (contact-based, off until the owner enables it). Enrols contacts with confirmed marketing eligibility and an approved brand-specific signup source, AND `site-b_audience` is not already true. Action: set `site-b_audience = true`. Verify that signup sources are exclusive to the intended brand. Re-enrolment off. Check whether existing contacts need a backfill. Use the API for backfills only with the owner's approval.

2. **Daily cron `com.harness.site-b-verify-new-signups`** (script `scripts/verify_and_stamp_new_signups.py`). Keep it off until the owner approves the verification provider, credit usage and schedule in the configured time zone. Finds audience-flagged contacts with no `site-b_mv_result`, verifies each single-email against MillionVerifier, and stamps the result. Only marketing-eligible contacts with an `ok` verdict enter the verified list. Exclude all other verdicts. Apply the same eligibility checks to contacts missed by the workflow. Capped at 500 contacts per run. Monitor verification credits against signup volume.

For HTTP 403 responses, stop and check the provider's documented access requirements. Identify the client accurately.

## Optional weekly email agent

Keep the agent off until the owner enables a weekly site-b email cadence. Each send requires approval.

- **Runner:** If you use macOS, the LaunchAgent `com.harness.site-b-weekly-email` can run through `run-cron.sh` on your computer. Use the configured daily schedule, time zone and agent. Script: `scripts/weekly_email_agent.py` (`daily`, `pick-video`, `build`, `stage`, `approve --code NN`, `postcheck`, `status`). State per ISO week in `x_System/Assistant/state/site-b-weekly-email/`.
- **Each run moves the week forward:** post last week's actual send metrics once in the owner-approved thread. If there is no email yet, pick the newest unfeatured product video from the configured content source using the owner's topic priorities, write fresh copy, clone the approved reference email, upload the play-button thumbnail, QA; after QA passes, issue a two-digit code and post the approval manifest in the owner-approved thread. While awaiting approval, re-post once a day with the proposed send time rolled forward only if the owner has enabled reminders.
- **Send window:** a code typed on a weekday between 8 AM and 4 PM sends right away. Typed at any other time, it is held on the computer that runs the job (`approved_waiting`) and the 2-minute watcher sends it at 8 AM on the next weekday, after re-running every check. The owner typing `stop` in the thread cancels a held send.
- **Approval:** nothing sends without the owner typing the code. `approve --code NN` checks the content fingerprint, QA and live net recipients BEFORE the code is spent, redeems, points the email at the approved list, reads it back, then calls `/publish` once. On HubSpot `/publish` means send now, so it runs only inside the window. No future date is ever given to HubSpot: `hs()` refuses any `publishDate` PATCH. "Sending" is reported only after HubSpot's state reads PRE_PROCESSING, PROCESSING or PUBLISHED. If it does not within a minute, the owner is pinged and publish is never pressed again without a new code. Tests: `scripts/tests/test_schedule_safety.py`.
- **Post-send check:** timed from HubSpot's real send time (`publishedAt`), 20 hours after it, for this week's or last week's email (`refresh_sent`, `postcheck_due`).
- **Audience ladder (deliverability):** every tier is a subset of the verified list and initially excludes consumer freemail (consumer freemail: Gmail, US Yahoo, Outlook, Hotmail, Live, MSN, AOL, iCloud). Compare delivery and engagement by mailbox provider before widening the audience. Warm up new sending subdomains gradually.
  - Tier 1: engaged non-freemail contacts who clicked in the last 2 years.
  - Tier 2: verified contacts excluding consumer freemail. `START_TIER = 2`.
  - Subsequent tiers: Gmail and other freemail in slices of about 2,000 a send, only after tier 2 sends healthy and Google Postmaster shows news.site-b.example reputation.
  - `current_tier()` widens one tier after a healthy send (hard bounce at most 2 percent, soft at most 5, spam at most 0.1) and steps back one after an unhealthy send.
- **Audience on every approval post:** `stage` issues one two-digit code per option (recommended tier plus one smaller tier). The post shows, per option: list name linked to HubSpot, exact recipient count, email domain count, opened and clicked in 2 years, top domains, and how many verified addresses are held back. Provide aggregate audience counts and a restricted link to each recipient list in the CRM. `approve --code NN` points the email at that option's list, setting the list id AND its legacy id (HubSpot silently drops the include without the legacy id), reads it back, and refuses if the list size moved more than 5 percent since the code was issued.
- **Content rules:** use the owner's approved link domains, product names, product cards and style guidelines. Avoid relative dates.
- **Screenshots on every post:** every post to the owner about an email (draft, revision, approval manifest, daily re-post) attaches a desktop and a phone screenshot of the live draft through `post_email()`. `scripts/render_preview.py <email_id>` builds the email from the live HubSpot draft modules (HubSpot's own preview needs a login) and screenshots it headlessly into `~/.local/share/harness/site-b-weekly-email/previews/`. A render failure goes to `#errors` and the post says so; it never goes out silently without images. Any worker in the thread that changes the email also runs `render_preview.py` and attaches both images.
- **Never PATCH part of an email (data-loss prevention):** HubSpot's v3 email PATCH replaces the whole `content.widgets` map. A footer-only PATCH can erase other blocks. Restore the last complete revision if needed. `hs()` refuses any email PATCH that drops a block, and `render_preview.py` refuses to screenshot an email with under 6 blocks, no image or no button. Always GET, edit, and PATCH the full map. Restore path: `GET /marketing/v3/emails/{id}/revisions`, then `POST .../revisions/{revisionId}/restore`.
- **Codes work whenever the owner types them (P0):** a code approves the exact email and list under the send window above, for 7 days. An expired code, a changed email or a list that moved over 5 percent sends nothing, says so and posts fresh codes in the same run. The daily run re-posts once a weekday with the same codes.
- **No-AI code watcher:** On macOS, the configured LaunchAgent `com.harness.site-b-weekly-email-codes` runs `weekly_email_agent.py watch-codes` every 2 minutes with plain Python. When the owner's own message (author id checked) is exactly a live option code typed after staging, it sends (or holds until the window opens) and replies in the thread. Keep approval processing independent of AI service availability and usage limits. Thread workers may still run `approve --code NN`; a file lock and the stored `approved_code` make a double run send once and reply once.
- **Unsent email carries into the next week:** if the new ISO week starts while last week's email is still waiting on a code, `daily` moves it into the new week instead of building a second email.
- **Opening the email in HubSpot does not void a code:** HubSpot's editor auto-saves a re-encoded copy when opened (`&` to `&amp;`, hex colours lower case, line breaks between tags). `content_sha()` normalises exactly those three encodings, so a look in the editor keeps the code valid; any change to words, links, images, subject or sender still voids it.
- **Codes bind to content:** the approval manifest carries `content_sha256` of the live email (subject, from, widgets). Any content change gives a new code, and `approve` refuses if the email changed after the code was issued.
- **Failures** post to `#errors` with an unblock step.
- **Never write per-run files to iCloud :** Cloud-synced paths can block background jobs or be inaccessible to message senders. Recipient CSVs, previews and thumbnails go to `~/.local/share/harness/site-b-weekly-email/` (override with `SITE_B_WEEKLY_LOCAL_DIR`). HubSpot read calls (GET, batch read, search) retry transient network and 429/5xx errors up to 4 times; writes never retry.

## Goal, stakes, and self-healing self-learning pulse

Goal: improve delivery rate, expand sending capacity across eligible contacts as verification and deliverability permit, and lift real open and click-through rates, running on a self-healing, self-learning daily pulse.

What is at stake: Premature expansion can harm every brand sharing a sending domain. Unnecessary delays limit verified audience reach.

### Gmail entry gate (when we start emailing Gmail)

Start mailing Gmail on the very next weekly send after ONE clean send to the cleaned business list (verified business addresses with risky cohorts suppressed) passes every health bar:

1. Hard bounces under 2.0%.
2. Soft bounces under 5.0%, spam reports under 0.1%, unsubscribes under 0.5%, and overall delivery at least 97.0%.
3. Google Postmaster Tools verified on `news.site-b.example` so we can read Gmail's own spam rate for us before scaling Gmail past the first slice. `scripts/postmaster.py` does all of it by API: with the owner's approval, `ensure` adds the domain, adds Google's TXT record in Cloudflare, verifies, and reads the state back; `read` returns spam rate, delivery errors and compliance. The API has no reputation label (Bad, Low, Medium, High); that shows only on https://postmaster.google.com/v2/manage_domains. Only the owner may grant Google consent using `postmaster.py setup`. An agent never runs `setup`.
4. Every new tier re-verified with MillionVerifier (`site-b_mv_result = ok`) within 90 days before its first send.

Gmail warm-up ladder (requires explicit approval before implementation):
- Suppression list (excluded on EVERY send): a dynamic suppression list covering known delivery failures and repeat soft-bouncers with >=2 bounces and no recent opens.
- Tier 1: engaged non-freemail clickers after suppression.
- Tier 2 (Step 1): verified business contacts after suppression.
- Tier 3 (Step 2): add verified Gmail past openers.
- Tier 4 (Step 3): add the most recent verified Gmail cohort.
- Tier 5 (Step 4): add the next verified Gmail cohort by recency.
- Tier 6 (Step 5): expand to a larger verified Gmail cohort.
- Tier 7 (Step 6): add the remaining verified Gmail contacts, then other freemail and re-verified catch-all/unknown.
- Step-back rule: any send failing hard bounce >= 2%, spam >= 0.1%, unsubscribes >= 0.5%, overall delivery < 97%, Gmail delivery < 95%, or a Gmail low-reputation rejection drops back to the last clean tier and diagnoses the bouncing cohort before retrying.

### Daily self-healing, self-learning control loop

Run `python3 x_System/Skills/marketing/websites/site-b/email/scripts/control_loop.py` at the start of every daily run before `weekly_email_agent.py daily`:

1. **Sense and audit.** Read live HubSpot list health (verified, business, engaged, freemail, suppression and warm-up lists), live send stats for the latest campaign, DNS auth on `news.site-b.example` (SPF, DKIM `hs1`/`hs2`, DMARC), Google Postmaster state and spam rate from its API, `verify-new-signups.log` recency, and every reply in thread `<approvalThreadId>` since the last run.
2. **Self-heal first.** Track consecutive source failures in `state/source-health.json`. Retry transient read errors once; never turn missing data into zero. On two consecutive failures of any source or handoff (HubSpot read, list processing stuck, signup verifier stale over 48 hours, DNS auth break, or render failure), stop steering from that source, log a concrete repair in `Efforts/Tasks/Jobs/Job - site-b-weekly-email.md`, and post the exact unblock step to `#errors`.
3. **Evaluate the Gmail gate and audience health.** `control_loop.py` evaluates `evaluate_gmail_gate()` against live HubSpot stats and Postmaster verification status so every run knows whether Gmail is locked or ready to open. When its `postmaster` block says `needs_consent: false` and `verified: false`, run the following command only with the owner's approval for the domain and DNS changes: `python3 x_System/Skills/marketing/websites/site-b/email/scripts/postmaster.py ensure` and read the state again. Verified with `data: none` means Gmail has no numbers for us yet: report exactly that, never as a clean score.
4. **Learn every run.** Read `LESSONS.md`, `state/moves.jsonl`, `state/experiments.jsonl`, and `state/active-agent-learning.jsonl`. Mark each prior move `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running` from live evidence. Direct corrections from the owner update `LESSONS.md` immediately; repeated evidence updates playbook rules after two independent sends or runs.
5. **Run one bounded open/click experiment per weekly send.** Test one variable at a time (subject angle, plain-letter vs video card, template hook, CTA text) in `state/experiments.jsonl` with all eight contract fields, measured after 20+ hours via HubSpot stats.
6. **Respect every hard gate.** Never schedule, publish, or alter HubSpot lists without the owner's explicit approval code (sends follow the weekday 8 AM to 4 PM window and never set a future date in HubSpot). Never post status-only noise on quiet runs.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `site-b-weekly-email` (`routine_type: goal_driven`).

- **Outcome:** Improve site-b email delivery rate, expand sending capacity across the verified audience, and increase real open and click-through rates while protecting the shared HubSpot sending domain. **Owner role:** The owner or their designated marketing lead. Send approval remains with the owner. **Primary measure:** Hard bounce rate (< 2.0%), overall delivery (>= 97.0%), Gmail delivery (>= 95.0%), reachable clean audience size, and real human open and click-through rates from HubSpot statistics. **Review horizon:** Weekly send cycle (20+ hours post-send per send, gradual expansion to full verified reach as audience health permits). **Harm if stalled:** Sender reputation degrades across the shared portal, or eligible contacts remain unnecessarily excluded.
- **Move:** Run `scripts/control_loop.py` first to repair broken sources, list drift, or stale verification, evaluate the Gmail entry gate and post-send results, draft and QA the weekly email with one open/click experiment, and stage exact screenshots, aggregate audience summaries, and approval asks. Never stop at a status recap.
- **Experiment:** Whenever testing a copy, format, subject-line, send-time, or audience-hygiene change with uncertain lift, log one bounded experiment in `x_System/Skills/marketing/websites/site-b/email/state/experiments.jsonl` with all eight fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never send, schedule, spend, or mutate protected HubSpot lists without the owner's explicit approval code.
- **Learning:** Before each run, read `LESSONS.md`, `state/moves.jsonl`, `state/experiments.jsonl`, `state/active-agent-learning.jsonl`, and every reply in Discord thread `<approvalThreadId>` since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; promote repeated evidence into `LESSONS.md` after two independent runs or sends.
- **Discovery:** Inspect live HubSpot email statistics and bounce cohorts, HubSpot lists and contact properties, DNS auth and Google Postmaster readiness, MillionVerifier signup-verification logs, authorized Mailchimp audience history, and site-b product/video queues across up to 3 bounded rounds, recording any new productive sources in state.
- **Output:** Post to Discord thread `<approvalThreadId>` only when there is a real move, post-send measurement, Gmail-gate transition, approval ask with screenshots and aggregate audience summaries, or verified learning with direct links. Stay silent on quiet days and route blocking failures to `#errors`.
