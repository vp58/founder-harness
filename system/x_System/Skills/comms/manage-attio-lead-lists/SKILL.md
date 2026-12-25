---
name: manage-attio-lead-lists
description: Manage YourProduct Launch outreach lists and funnel statuses with a synchronized Attio and HubSpot audit trail. Use when adding, reviewing, moving, classifying, deduplicating, or auditing YourProduct contacts or agencies, including selections, sends, delivery failures, explicit declines, skipped prospects, replies, follow-ups, booked calls, and list cleanup.
deps: [utilities/api/teams-api]
version: 1.1
last_updated: 2026-08-28
---

# Manage Attio Lead Lists

Follow `x_System/Skills/utilities/attio/SKILL.md` first. Use direct Attio REST for reads and Attio MCP for supported record, entry, and comment writes. Never send outreach from this workflow.

## YourProduct do-not-contact screen

Run an intelligent pre-outreach screen (not keyword matching) to prevent contacting people who should be excluded, capturing new exclusion scenarios as they arise and continuously maintaining the Attio do-not-contact list as part of the daily check. Trigger: outreach drafts could otherwise reach people who should be excluded.

- **The screen:** `x_System/Skills/comms/outbound-consistency/scripts/product_contact_screen.py`. It reads HubSpot (opt-out, outreach hold, YourProduct first use, owner, deals, every YourProduct workspace on the same domain), Attio (tags, notes, lists), every connected mailbox, the vault, Slack, Microsoft Teams and every connected calendar (`product_contact_comms_evidence.py`), then a model judges each person against `x_System/Skills/comms/outbound-consistency/reference/product-do-not-contact-principles.md`. Verdicts: suppress, review, wait (timing only), not_outreach, contact. No keyword lists: the judge names new categories itself.
- **Every system, every time.** For every recipient, check every configured CRM, mailbox, YourProduct signup source, messaging service, calendar and vault. No "not checked" gaps: a report never says a system was not searched. If a source errors, rerun it; if it still fails, name the system and the exact error, and hold those drafts as review. The screen turns any unchecked source into review automatically. For example, missing coverage for a configured Slack or Teams account requires review.
- **Pre-draft gate:** `create_html_draft.py` runs the screen on every YourProduct draft to an outside address. A draft is never blocked by default (rule drafts-never-blocked-by-send-gates): a suppress prints a warning and the draft is still written. Bot-initiated outreach batches (lead lists, AIO outreach, counter-pitches) MUST pass `--strict-gates` so a suppress still refuses (exit 10) and no draft is made for that person. `--dnc-override-reason` only when the owner named that person for that message.
- **Before every batch:** screen the candidate list first: `product_contact_screen.py --emails-file <candidates> --apply`.
- **Daily:** the product-crm-audit run sweeps every unsent YourProduct draft: `product_contact_screen.py --sweep-drafts --apply --delete-suppressed-drafts` (draft text is saved to the person's Attio note before removal), and reports suppress, review and wait counts with names.
- **Attio list:** "YourProduct Do Not Contact" (people list: reason category, reason, evidence, date, source) plus the person tag "Do not contact (YourProduct)" and a dated note. Everyone on it is skipped by every YourProduct outreach flow.
- **New scenarios:** when the owner rules on a new case, add it to "Cases the owner has ruled on" in the principles file with their words and date. That updates the judge; no code change.

## Canonical lists

- `YourProduct Launch - Contacts`, people only: `00000000-0000-4000-8000-278545749006`
- `YourProduct Launch - Agencies`, companies only: `00000000-0000-4000-8000-309313955523`

Keep these populations mutually exclusive by purpose. A person employed by a company being evaluated as an agency or vendor belongs with the agency research workflow, not Contacts, unless the owner explicitly identifies that person as an independent network relationship for YourProduct product outreach.

## Required workflow

1. Preflight Attio with `attio_read.py whoami`.
2. Resolve the exact record in Attio before checking other systems.
3. Read the current list entry and status.
4. Inspect the underlying evidence. Prefer the full inbound reply or user-provided record link over snippets, inferred sentiment, or silence.
5. Apply exactly one truthful status.
6. Create a dated Attio comment on the parent record with the source, evidence, old status, new status, and reason.
7. Mirror the same material audit event to the exact HubSpot contact or company as a dated note or native activity.
8. Verify the live Attio list entry and comment, then re-read the HubSpot record and audit entry.

Do not create a separate list for each outcome. Outcomes are statuses on the canonical list.

## Dual-CRM audit trail

Every meaningful YourProduct outreach action or decision must leave a dated, evidence-backed audit event in both Attio and HubSpot. This applies across LinkedIn, email, Slack, Teams, calls, events, referrals, and manual decisions.

Audit these events:

- candidate selected, approved, paused, skipped, or reclassified
- outreach draft approved when that approval changes readiness or next action
- message actually sent, including channel and exact or complete copy
- delivery failure, bounced email, disabled communications, or wrong route
- inbound reply, explicit decline, interest, referral, or request to follow up later
- funnel status change
- follow-up sent, rescheduled, completed, or canceled
- YourProduct call booked, completed, or no-show
- material enrichment used to decide fit, such as verified Slack, Teams, admin, company-size, or regulatory evidence

Do not create audit noise for passive profile views, searches that produced no decision, or repeated reads of unchanged data.

Use the same core facts in both systems:

```text
YourProduct outreach audit | YYYY-MM-DD HH:MM timezone
Campaign: <campaign or cohort>
Channel: <LinkedIn, email, Slack, Teams, call, referral, or internal decision>
Action: <selected, approved, sent, channel_blocked, replied, status_changed, follow_up, meeting, or skipped>
Evidence: <exact source link or identifier plus concise supporting evidence>
Message: <exact outbound or inbound copy when applicable>
Status: <old> -> <new, or unchanged>
Reason: <why the action and status are truthful>
Next action: <specific action and date, or none>
```

Attio is the personal relationship and funnel record. Put ongoing events in comments, not provenance notes. HubSpot is the shared CRM record. Use a native communication activity when it exists and is verified; otherwise attach a note to the exact contact or company.

Resolve identity independently in each CRM. Deduplicate by canonical record ID, verified email, exact LinkedIn URL, and company agreement. Never attach an event to a fuzzy same-name match. Never invent missing fields merely to make the systems symmetrical.

Writes must be idempotent. Before creating an audit event, check for an existing event with the same person or company, campaign, channel, action, and source identifier. Reuse or update the existing event instead of duplicating it.

## Status rules

| Status | Use only when |
|---|---|
| Selected | Approved for outreach, but no message has been sent. |
| 1st Outreach | The first message was actually sent. |
| Post 7 days Follow up | A follow-up is due or sent under the approved cadence. |
| Booked Call | A call is confirmed on the calendar. |
| Rescheduling | A previously agreed call needs a new time. |
| Met | A substantive meeting specifically about YourProduct occurred as part of this outreach funnel. Historical meetings, friendships, customer calls, investor conversations, conferences, retreats, and unrelated YourCompany interactions do not qualify. |
| Proposal Received | A proposal was actually received. |
| Paused | Outreach started or was considered, but is temporarily on hold and may resume. |
| Not Interested | The person explicitly declined, passed, opted out, or clearly said the product is not relevant. Requires affirmative evidence from the person or the owner's direct confirmation. |
| Skipped | We decided before outreach not to contact the person. No outreach was sent. Use for poor fit, wrong audience, duplicate route, agency or vendor classification, or a deliberate exclusion. |

## YourProduct initial-outreach ICP

Prioritize owner-led SMBs with relatively low security, procurement, and regulatory friction. Strong first-wave categories include agencies, events businesses, ecommerce companies, creative companies, and similar operationally complex SMBs that coordinate day-to-day work over text, email, Slack or Microsoft Teams. Do not exclude a company for having no Slack or Teams.

Apply the campaign's approved industry and eligibility filters before prioritizing outreach. A warm relationship does not override campaign eligibility. Preserve the relationship context for future review.

**Dedicated-campaign exclusion.** Never select, draft, or send YourProduct personal-network outreach to anyone affiliated with an account group covered by a dedicated campaign. Those contacts run through their own separate dedicated campaign rather than this personal-network list. Match on the excluded brand name or acronym (verify it is actually the excluded brand and not a same-acronym false positive or an unrelated company whose name merely contains the same substring), on the brand's email domains, and on Attio notes or tags referencing that dedicated campaign. Set status `Skipped` for any such contact already on the list, with a dated Attio comment. Before setting `Selected`, `1st Outreach`, or `LinkedIn Draft Ready` on any new candidate, check the company and email domain against this exclusion first.

**Community exclusion.** Never select, draft, queue or send YourProduct marketing outreach (first touch, follow-up, nudge, check-in, launch note, text or batch row) to anyone in an excluded community (including sub-groups). Match on Attio `tag_1` values matching the excluded community (including sub-group or retreat tags) or a "No YourProduct marketing (<Community>)" opt-out tag, the community's own email domains, and HubSpot `outreach_hold`. Verify false-positive name collisions (for example, a geographic location or unrelated event sharing the community's name is not a match). Personal and non-marketing conversations with members of the excluded community (such as technical collaboration threads or personal check-ins) are unaffected. Already-sent means handled: list only, no follow-ups. For a match: unsent Gmail draft deleted after a backup, Launch Outreach status `Skip`, YourProduct Launch - Contacts status `Skipped` if never contacted, the person tagged "No YourProduct marketing (<Community>)" with a dated Attio note. `launch-ticker/scripts/launch_outreach_list.py add` refuses excluded-community-tagged people (exit 3) unless the status is Skip, Sent, Replied or Supported launch. Log any cleanup sweep in a dated vault note before deleting unsent drafts.

**YourCompany competitor exclusion.** Never select, draft, or send YourProduct outreach to anyone whose CURRENT employer is a YourCompany competitor. The competitor set is canonical, not copied here: the table in `x_System/Skills/marketing/reference/competitive.md` plus `excluded_competitor_domains` in `x_System/Skills/marketing/aio-outreach/config.json`. Match on the person's current Attio company name and company domains, and on a current work email domain. A former employer's old email address on the record is NOT a match, so leave former employees alone. If the current employer is ambiguous, leave the row unchanged and flag it for the owner. Adjacent ecosystem or automation vendors that are not on the canonical set are not excluded unless the owner adds them to `competitive.md`. For a match already on the list, set status `Skipped` with a dated Attio comment containing "Excluded from YourProduct outreach: YourCompany competitor" (state whether a first email had already gone out), delete any unsent Gmail draft to them after backing up its text to a vault note, and void any staged approval packet. Check every new candidate against this exclusion before `Selected`, `1st Outreach`, `LinkedIn Draft Ready`, or a check-in draft. Log each cleanup sweep in a dated vault note before deleting unsent drafts.

Before setting `Selected` or `LinkedIn Draft Ready`, verify both:

1. The person is a plausible owner, founder, or operating decision-maker at an SMB.
2. The company fits the low-friction initial-outreach profile and is not primarily a regulated or security-sensitive operator.

### Terminal-state distinction

- `Not Interested` is an externally evidenced response after contact.
- `Skipped` is an internal decision made before contact.
- Silence is neither. Keep the person in the applicable outreach or paused state.
- A failed delivery is neither. Correct the contact route or pause it.
- A LinkedIn `disabled all communications` message is a channel block, not a prospect response. Add the exact evidence to Attio and HubSpot, do not retry LinkedIn, and leave the funnel status unchanged unless the owner separately chooses another truthful status.
- Never infer `Not Interested` from tone, lack of response, unsubscribe automation, or an unrelated old email.

### Relationship context is not funnel state

- Prior meetings and personal history belong in the person's profile, research notes, and personalized outreach draft.
- Never set `Met`, `Booked Call`, or another funnel status from a historical or unrelated interaction.
- `Met` requires direct evidence that a YourProduct-related meeting actually occurred.
- If a candidate has only historical relationship evidence and a draft is awaiting review, use `LinkedIn Draft Ready`. If approved but no draft is being reviewed, use `Selected`.

## Evidence and audit comment

Use this format:

```text
YourProduct Launch status update | YYYY-MM-DD
Source: <email, LinkedIn message, Slack message, Teams message, Attio comment, or the owner confirmation>
Evidence: <concise paraphrase or short exact excerpt>
Status: <old> -> <new>
Reason: <why the status definition is satisfied>
Next action: <none for terminal states, or the concrete follow-up>
```

For `Not Interested`, retain the person record and the inbound evidence. Set next action to none and do not create another outreach task. For `Skipped`, retain the record and state that no outreach was sent.

## Bulk review

Review every candidate individually. Build a manifest with record URL, identity, current status, evidence source, proposed status, and confidence. Only mutate rows with direct evidence. Leave ambiguous rows unchanged and flag them for review.

When sweeping replies, check the channels used for the campaign, including Attio-synced email, Gmail, LinkedIn messages, Slack, Microsoft Teams channels/chats, and recorded manual notes. Teams reads use `utilities/api/teams-api` and the verified YourCompany tenant. Search Slack and Teams over the same logical window, deduplicate cross-posts by Attio person record ID and normalized email, and report `Slack=ok|empty|blocked` plus `Teams=ok|empty|blocked` independently. Never treat a keyword-only hit as sufficient without reading the surrounding message or thread.

## Verification gate

Finish only after confirming:

- Contacts contains people only.
- Agencies contains companies only.
- No agency or vendor contact leaked into Contacts without an explicit independent-network exception.
- Every changed status has a dated audit comment.
- Every meaningful outreach action or decision has matching material evidence in Attio and HubSpot.
- Every mirrored event was re-read from both live CRM records.
- No duplicate audit event exists for the same campaign, channel, action, and source identifier.
- Every `Not Interested` row has explicit decline evidence.
- Every `Skipped` row states that outreach was not sent.
- Terminal records have no newly created follow-up task.
