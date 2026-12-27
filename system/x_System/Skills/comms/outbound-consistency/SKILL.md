---
name: outbound-consistency
description: Mandatory outbound intent safety gate that prevents contradictory messages across email, Slack, Microsoft Teams, WhatsApp, LinkedIn, and delegated EA sends.
user-invocable: false
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
deps: [utilities/api/teams-api]
version: 2.2
last_updated: 2026-12-22
exportable: true
---

# Skill: Outbound Consistency Gate

## Weekly send reviewer: retest every check against past mistakes

`scripts/send_reviewer.py run` (LaunchAgent `send-reviewer-weekly`, Mondays 6:10 AM) runs every send-check test file in this skill, gmail-api, slack-api and discord-api, harvests every voided Approve card whose reason is a content mistake (the corpus grows by itself, `regression/send_mistakes.jsonl`), replays each exact draft through today's content gate with the model judges on, and writes `Atlas/Reference/Send Reviewer - Latest Report.md`. It posts to #errors only when a passing test now fails or a caught draft now gets through. When you fix a check or add one, add its golden case, then run `send_reviewer.py run --no-alert` and read the report. When you void a card for a content mistake, write the reason as what was wrong with the words, never only "replaced", so the reviewer can learn from it.

## AI reviewers are not re-run after the card

Send-time AI reviewer rules (two narrow rules; widen or loosen only with the owner's approval):

- Invariant: a tap on a card the owner has read sends what they read, unless something in the conversation changed after the reviewers read it; a real change always gets a fresh review.
- Rule: (1) After a card is shown, the send step skips the four AI reviewers (repeats-old-news `prior_context_check.py`, claim check `provenance_leak_judge.py`, answered-asks `ask_coverage_check.py`, promises-later `deferred_action_check.py`) only when they passed on the exact bytes before the card and a fresh Gmail read matches the snapshot `request_approval.py` took before they ran: same reply-thread messages, no new email to or from any recipient in any configured account, same recipients and cc (`scripts/reviewer_fingerprint.py`, `send_time_checks.ai_review_current`). Any difference, read error, 90 second timeout or missing record re-runs every reviewer. A reviewer still owed always runs. (2) Repeats-old-news blocks only a sentence the owner already sent that person, word for word or nearly, or the same ask within 14 days; a short thank-you note passes those two tests. Its other tests stay. Code in `prior_context_check.filter_repeat_findings` holds the judge to this bar.

- Neighbor case: a recipient writes again between staging and the tap: the snapshot differs, so every reviewer re-runs and can still block.
- Known trade-off: if answered-asks passes a draft at staging even though it missed a recipient's follow-up request, skipping the send-time re-run will not catch it later. Card staging is where answered-asks must catch that.

Still run after every tap, unchanged: The owner's approval of the exact draft, recipient and account checks, opt-out and do-not-contact screens (the Gmail-copy screen, and any owed screen at send), holds, duplicate and 14-day recency protection, purchase-intent and spend gates, sensitive-deal rules, secret and private-link checks. A flag raised after the card posts always blocks. Any third relaxation, a wider reading, or a change to another check needs a new list and a new code from the owner; never revert this without their word. Rule `ai-reviewers-not-rerun-after-card` in `x_System/Assistant/bootstrap/rules.yaml`. Tests: `scripts/tests/test_code31_reviewers.py`.

## Every card opens with the story so far


- Invariant: The owner never decides on a message without knowing what led to it. They approve words that go out under their name, often weeks after they last read the thread.
- How: `request_approval.py` runs `scripts/card_story.py` for every single card (Gmail, Slack, Teams, WhatsApp) and posts the story as the first part of the card, above the draft: what this is about, what happened before with dates, what is still open, why this message, and the thread link. The worker writes nothing extra and cannot skip it.
- Their words first: every reply card opens with "You are replying to" and each message the other person sent since the owner last wrote, word for word, with name, time and link. Code copies it, no model writes it, and it still shows when the summary fails or times out. The worker's own reply to the owner also quotes those words.
- True, not just fluent: code checks every event date, dollar figure and quote against the real messages. A failed summary gets one rewrite, then the card shows the latest messages themselves. A story problem never blocks a card and never replaces a send check.
- What the worker still owes: a real `--email-topic` and `--task`, because a new email has no thread and its story comes from those. The staging output shows `story_status`; on `fallback` or `unreadable`, put the background in the reply yourself.
- Read the story before you post your reply. If it says the draft repeats an email already sent, or does not answer the newest message, the draft is wrong: fix it and restage.
- Not covered: batch cards (many cold emails, one tap), which carry their own manifest.
- Preview on any staged card: `card_story.py --pending <pending json>`. Tests: `scripts/test_card_story.py`.
- Example: a reply card for an active deal showed check lines and a draft, and never said that the counterparty had made an offer or was waiting for a go-ahead.

Rule id: `card-comes-with-its-story`.

## Drafts are never blocked by these checks

A Gmail draft or an Approve card is not a send. The employment, relationship, prior-context, provenance and do-not-contact checks below warn at draft and staging time and block only the send: `request_approval.py` stages every email card with any uncleared check shown on it, records it with `scripts/send_time_checks.py`, and the send gate re-runs it after the tap, fail closed. Rule `drafts-never-blocked-by-send-gates`.

## FAIL: Revision Silently Drops Earlier Material

A revision request ADDS scope (rule iterative-feedback-is-additive). Start every revision from the previous version and add or reword in place. Never rewrite from scratch around the new point. Never remove a sentence, paragraph, link, ask or next step unless the owner explicitly asked for that cut. When a checker flags a line, reword that line and keep its meaning; do not delete the section around it. If a P0 rule truly forces a removal (for example internal provenance), say so in your reply and name the line. Before staging, run `scripts/additive_revision_check.py --old <previous parts> --new <new parts>`; exit 3 lists every dropped sentence. `request_approval.py` runs the same check on the final part of every card and prints a "Removed since the last version" block on the card, so a cut is never silent (warning only, never a block). Golden set: `tests/test_additive_revision_golden.py`.

## FAIL: Draft to Someone Who Changed Jobs

**Fresh employment check before any outreach.** Before drafting, proposing or staging any outbound message to a person, run a fresh current-employment check: a current web search plus contact enrichment if configured (such as Apollo or LinkedIn when available) confirming they still hold that role at that company and that the address belongs to their current employer. Record it, dated with a source link, via `x_System/Skills/comms/outbound-consistency/scripts/employment_check.py record`. `request_approval.py` runs `employment_check.py check` on every Gmail card and fails closed unless each external recipient (to and cc) has a `current` verification within 30 days or wrote to us from that exact address within 30 days; a `left` or `stale` row blocks that address. The card shows the verification line. If the person moved, void any card and Gmail draft, update the CRM named in USER.md if you use one (e.g., Attio: role, note quoting the source, and mark the list entry Left company), and only propose new outreach if the new role fits the goal.

**Existing relationship check before any outreach.** Checking the person is not enough: before drafting, proposing or staging any outbound message to someone at a company, search that company in Slack, Google Drive and every connected mailbox, plus the vault (`Atlas/Companies/`), Attio and HubSpot, for any existing tie: investor, customer, former customer, partner, integration, vendor or board seat. Write the email to reflect it (an investor gets a portfolio-company note that names the tie, never a cold intro) and keep the relationship owner in the loop. Record it, dated with evidence links and a framing line, via `x_System/Skills/comms/outbound-consistency/scripts/relationship_check.py record --domain <domain> --company <name> --relationship <type> --searched slack --searched drive --searched gmail [--searched vault --searched attio --searched hubspot] --evidence <url> --framing "<how the email reflects it>"`. Use `--relationship none` only after all three required searches found nothing. `request_approval.py` runs `relationship_check.py check` on every Gmail card and fails closed unless each external recipient's company has a record within 30 days covering Slack, Drive and Gmail; the card shows the relationship and framing line.

**Prior-context sweep before any draft.** Before proposing or drafting any message to a person, read what that person already has from us: every email from, to or cc their address in every connected mailbox (sent and received, by address, not by keyword), the full thread being replied in, Slack and Teams mentions of them, calendar and call recordings with them, and their Attio, HubSpot and vault notes. Then ask: is any news, update or ask in this draft something they already got, answered or acted on? If yes, drop the draft or rewrite it to fit where the conversation stands. Never re-announce old news as an update, least of all inside the thread that already holds it. `request_approval.py` enforces the email half on every Gmail card through `x_System/Skills/comms/outbound-consistency/scripts/prior_context_check.py` (real history pull from every connected mailbox plus Slack, two-sample model judge, fails closed when Gmail cannot be read); the card shows how many emails were read. Golden test: `scripts/tests/test_prior_context_person_hpf.py`.

## FAIL: Internal Provenance in a Draft

Keep private source material confidential and represent the owner's instructions accurately. Do not misrepresent authorship. It does not leak internal workspace artifacts such as private voice-note references, raw notes, the vault, notes apps, task trackers, CRM lookups, or "you asked me to send this". The brief an agent receives ("use my recording as the script idea") describes the agent's INPUT, not content for the recipient. Keep a source only when it helps this recipient act: a call they were on, a doc or link being shared, a public article that backs a claim. AI as the SUBJECT of the message (for example, when discussing an AI product or feature) is fine. Enforced by a model judge, `scripts/provenance_leak_judge.py`, which `request_approval.py` runs before staging any Slack, Teams or Gmail send (fail closed; `--allow-provenance-mention` only when the owner directed the wording).

**When the judge is unavailable.** "Provenance judge unavailable (fail closed)" means the model calls timed out or failed. It is not a finding about the draft, so do not rewrite the draft for it. A real finding always names the phrase. Under heavy load, a child model call can take several minutes, so re-run staging with a longer limit: `PROVENANCE_JUDGE_TIMEOUT=540 python3 .../request_approval.py ...`, adding `PIN_AGENT=claude` if your default model (e.g., Codex) is out of allowance. Run it in the background and wait. Never pass `--allow-provenance-mention` to get past a timeout: that flag is only for wording the owner directed. If it still fails, report the exact error in the thread and in your error channel (if configured).

## FAIL: Repeating What a Teammate Already Told Them

Before any draft, read every reply in every related thread: each Slack and Teams thread the recipient is in (parent plus all replies, via `slack_read.py thread` or `history`, and Teams `read_channel.py`, replies on by default) and the full email thread. If the owner or a teammate already told the recipient a fact, already asked the question, or already got the answer, cut it from the draft. Record the threads read in the gate JSON `query` field.

## YourProduct do-not-contact screen

Trigger: a contact who had already signed up and another whose company already used YourProduct were both drafted.

- **The screen:** `x_System/Skills/comms/outbound-consistency/scripts/product_contact_screen.py`. It reads your configured sources via `product_contact_comms_evidence.py` (such as the CRM(s) named in USER.md — e.g., HubSpot for opt-out, outreach hold, YourProduct first use, owner, deals, and workspaces on the same domain, or Attio for tags, notes, and lists — plus your configured email inboxes, the vault, team chat such as Slack or Microsoft Teams, and your calendars), then a model judges each person against `x_System/Skills/comms/outbound-consistency/reference/product-do-not-contact-principles.md`. Verdicts: suppress, review, wait (timing only), not_outreach, contact. No keyword lists: the judge names new categories itself. **Suppression criteria:** The screen may suppress only for the person's own opt-out or stop request, a person or group the owner named themselves, an invalid recipient, or a protection that is not about YourProduct (competitor, hiring context, staff, a sensitive personal situation). Being an investor, lawyer, advisor, board member, customer, partner, vendor, family, a friend or someone a teammate is working with never suppresses. Both model samples must agree before any mark is written, and a mark automation wrote is not a ruling.
- **Every system, every time.** Every pre-draft check covers all of your configured systems (such as the CRM(s) named in USER.md, email inboxes, YourProduct signups if applicable, team chat tools, calendars, and the vault), for every recipient. No "not checked" gaps: a report never says a system was not searched. If a source errors, rerun it; if it still fails, name the system and the exact error, and hold those drafts as review. The screen turns any unchecked source into review automatically.
- **Pre-draft gate:** `create_html_draft.py` runs the screen on every YourProduct draft to an outside address. A draft is never blocked by default (rule drafts-never-blocked-by-send-gates): a suppress prints a warning and the draft is still written. Bot-initiated outreach batches (lead lists, AIO outreach, counter-pitches) MUST pass `--strict-gates` so a suppress still refuses (exit 10) and no draft is made for that person. `--dnc-override-reason` only when the owner named that person for that message. It calls `screen_bounded()`, which runs the whole screen under one time limit (`DNC_SCREEN_BUDGET`, default 300 seconds) in its own process group. A timeout or crash kills every helper the screen started and refuses the draft with a clear error (exit 11), never a silent clearance. Our lawyers and outside counsel (exact addresses or counsel firm domains in `reference/product-screen-skip-recipients.json`, never keyword guesses, since law firms can be YourProduct prospects) and internal addresses are skipped as not outreach.
- **Before every batch:** screen the candidate list first: `product_contact_screen.py --emails-file <candidates> --apply`.
- **Slack coverage, every person:** when the Slack token lacks message-search scope, the screen runs ONE `slack_sweep.py` pass per batch over the last 90 days of every conversation the owner can read and matches each person's address, domain and full name. Role inboxes (hello@, info@) and contacts not yet in the CRM named in USER.md (such as Attio or HubSpot, if used) are covered too. For first-touch batches pass researched names with `--people-file <[{email,name}]>` (or `screen(..., name_hint=)` in code) so Slack member, Teams and calendar checks run by name. Reuse a finished sweep with `--slack-mentions-file`. An incomplete sweep is still reported as unchecked, never as a clean zero. **Caching:** `slack_sweep.py` caches thread replies host-locally (outside the vault, 0600) keyed by thread and its latest reply, fetches only new or changed threads, and reads them with 6 parallel workers. The first pass after a cache loss is slow; later passes reuse it.
- **Daily (off until the owner turns it on):** the product-crm-audit run sweeps every unsent YourProduct draft: `product_contact_screen.py --sweep-drafts --apply --delete-suppressed-drafts` (automatic draft deletion requires the owner's approval; draft text is saved to the person's CRM note, e.g. in Attio if used, before removal), and reports suppress, review and wait counts with names.
- **CRM list (in the CRM named in USER.md, e.g. Attio):** "YourProduct Do Not Contact" (people list: reason category, reason, evidence, date, source) plus the person tag "Do not contact (YourProduct)" and a dated note. Everyone on it is skipped by every YourProduct outreach flow. The list holds only the four kinds of reason in the note above, not general relationship or teammate-owned reasons.
- **New scenarios:** when the owner rules on a new case, add it to "Cases the owner has ruled on" in the principles file with their words and date. That updates the judge; no code change.

## Private community exclusion

**Private community exclusion.** Never select, draft, queue or send YourProduct marketing outreach (first touch, follow-up, nudge, check-in, launch note, text or batch row) to members of an excluded private peer or founder community. Match on Attio `tag_1` values starting with the community tag (core group, retreats, chapters) or "No YourProduct marketing (<Community>)", the community's email domains, and HubSpot `outreach_hold`. A note with a coincidental place or event name collision (not community membership): not a match. Personal and non-marketing conversations with community members (such as technical or personal threads) are unaffected. Already-sent means handled: list only, no follow-ups. For a match: unsent Gmail draft deleted after a backup, Launch Outreach status `Skip`, YourProduct Launch - Contacts status `Skipped` if never contacted, the person tagged "No YourProduct marketing (<Community>)" with a dated Attio note. `launch-ticker/scripts/launch_outreach_list.py add` refuses community-excluded people (exit 3) unless the status is Skip, Sent, Replied or Supported launch.

## FAIL: Private Vault Link in a Shared Surface

**Never link the private vault in shared surfaces:** other people cannot open the owner's private Harness GitHub repo (`github.com/your-github-user/harness`). Never put a Harness GitHub link, raw vault path or Obsidian link in anything another person reads: Google Docs, hosted web pages, decks, Slack, Teams, email. Use a shareable equivalent instead (inline the content, a Google Doc shared with company.example, or the live public URL), or plain text. Org repos teammates can read (for example `yourcompany/*`) are fine. Any draft or shared doc containing `github.com/your-github-user/harness` or a vault path fails.

## FAIL: pages.example Link on a Public Property

**No pages.example on public properties:** Never link pages.example on public properties; use owner-blog for personal links. pages.example is private. It is never one of our public properties, never an author, bio, `sameAs` or footer link, and never linked or named on any public page, listing, profile, post or external page. Where a personal site or author link is wanted, use owner-blog (https://blog.example/). Gate: `x_System/Scripts/offsite_third_party_check.py` and `x_System/Scripts/public_private_link_check.py <dist-or-file>` hard-fail on it. Any draft, page, listing or offsite piece meant for the public that contains pages.example FAILS. Swap in blog.example for a personal link, or drop the link.

## FAIL: Engineering Time Estimate Nobody Gave

Any draft (Slack, Teams, email, Discord, Jira, Linear) that states how long engineering work will take ("5 to 8 eng days", "about two weeks", "a quick build") fails, unless the figure is quoted from an engineer with its source. We never tell engineering how long something takes. Describe the scope; let engineering size it.

## FAIL: YourProduct Slack and Teams First Positioning

Any YourProduct draft on any channel that presents YourProduct as a Slack or Teams product FAILS, even when the wording comes from an older email, deck or note being summarized. Judge the meaning, not just the words. An older source supplies facts and figures, never the product description. Use the line in `x_System/Skills/comms/email/VOICE.md`.

Mechanical veto (customize or disable to match the owner's positioning rules): `check_product_channel_positioning` in `scripts/email_qa_gate.py`, run for email by the QA gate and for Slack and Teams when `request_approval.py` stages a send. It catches "lives in Slack", "lives where your team works", "AI teammate in Slack", "YourProduct for Slack", "Slack-native" or "Slack-first", and "add it to Slack or Teams" without text and email in the same sentence. Passing it does not pass this rule. `--allow-dash-channel-wording` on `request_approval.py` is only for wording the owner directed, or an internal message about the rule itself. Also FAIL any link to off-positioning or deprecated product videos unless the owner asks for it.

## FAIL: YourProduct Launch Claim Before the Launch


YourProduct is live and launched. Saying YourProduct is live or launched is fine on every channel.

Updated positioning rule: launch copy must assume the audience has never seen YourProduct before and introduce it fresh across all surfaces rather than framing text and email as newly added. Launch, cold and new-audience copy (launch post, launch and teaser emails, in-app cards, creator briefs, ads, site copy, anyone who has not used YourProduct) introduces YourProduct fresh: what it is, who it is for and every way to reach it. FAIL any "you can now text or email YourProduct", "no Slack or Teams needed" or "without setting up Slack or Teams" line there. Only a message to someone who already uses YourProduct in Slack or Teams may say they can now text or email it too. Mechanical flag: `check_product_now_text_email_framing` (warn, because a regex cannot tell the audience).


Mechanical veto: `check_product_launch_claim` in `scripts/email_qa_gate.py`, run by `create_html_draft.py` for every Gmail draft, by the QA gate on send, and by `request_approval.py` for Slack and Teams. Tests: `tests/test_product_launch_claim.py`.

## FAIL: Outdated Customer Count Claim


Any draft on any channel FAILS if it cites a retired specific customer count instead of approved evergreen phrasing (e.g. "thousands of customers"). A stale web page is not a source.

Mechanical veto: `check_yourco_customer_count` in `scripts/email_qa_gate.py`, run by `create_html_draft.py`, by the QA gate on send, and by `request_approval.py` for Slack and Teams. Tests: `tests/test_yourco_customer_count.py`.

## FAIL: Claiming Unscheduled Roadmap Work Is Already Done


Any draft on any channel FAILS if it claims an unscheduled feature or roadmap item is done or underway. Say what is true now and clearly label future roadmap direction as a plan.

Mechanical veto: `check_unscheduled_roadmap_claim` in `scripts/email_qa_gate.py`, run by `create_html_draft.py`, by the QA gate on send, and by `request_approval.py` for Slack and Teams. Tests: `tests/test_unscheduled_roadmap_claim.py`.

## FAIL: YourProduct "No Credit Card" Claim


Any YourProduct draft on any channel (email, text, Slack, Teams, LinkedIn, ad, video, listing, post, deck) FAILS if it uses pricing, billing, or trial claims that are deprecated in the owner's current messaging rules (for example, outdated "no credit card" wording). Use only the current approved phrasing for that product. Do not copy deprecated claims from older web pages into new outbound messages.

Mechanical veto: `check_product_no_credit_card_claim` in `scripts/email_qa_gate.py`, run by `create_html_draft.py` for every Gmail draft, by the QA gate before delivery, and by `request_approval.py` for Slack and Teams. Tests: `tests/test_product_no_credit_card.py`.

## FAIL: YourProduct Approval as Headline

Overused approval slogans are also banned.

Any YourProduct draft on any channel (email, text, Slack, Teams, LinkedIn, ad, video script, landing copy, listing, post, deck) FAILS if it leads with a secondary feature or uses a slogan banned in the owner's positioning rules. Lead with the core value defined in the owner's messaging rules, and do not edit any live website or live ads without the owner's approval.

Mechanical veto: `check_product_approval_headline` in `scripts/email_qa_gate.py`, run by `create_html_draft.py` for every Gmail draft, by the QA gate before delivery, and by `request_approval.py` for Slack and Teams. Tests: `tests/test_product_approval_headline.py`.

## FAIL: Renaming YourProduct or Changing Their Personality

Any YourProduct draft on any surface (post, blog, page, ad, email, onboarding email, help doc, video script, sales reply) FAILS if it claims or implies product capabilities, settings, or customization options that YourProduct does not actually offer. Verify every capability claim against the live product and the owner's approved claims list. Canonical: the YourProduct messaging rules in `Efforts/YourProduct/Handbook/What We Can and Cannot Claim.md`.

## FAIL: "Busywork" in YourProduct Copy

Any YourProduct draft (post, blog, ad, page, email, video script) that uses vague buzzwords or phrases on the owner's banned list FAILS. Name a concrete outcome or task YourProduct delivers instead. Banned list: `Efforts/YourProduct/Brand/YourProduct - Brand Line.md`.

## FAIL: YourProduct Competitor Answer Without the Canonical List

Any draft, form answer or brief that names, ranks or says anything about YourProduct competitors must first read `Atlas/Reference/YourProduct Competitors.md` and the live https://product.example/alternatives/ hub. Saying "no competitor data exists" or guessing is a FAIL.

## FAIL: Email Does Not Read the Way the owner Writes

Every email draft should follow the owner's communication preferences: a "Hey/Hi [Name]," greeting, a warm first line, the true reason for writing, a natural lead-in to anything shared ("I wanted to share something I've been working on called YourProduct"), sentences that connect, and a soft, grateful ask. Cold, curt, contextless or stacked-block emails FAIL. Canonical guide: `x_System/Skills/comms/email/VOICE.md`. Drafts that sound impolite, lack smooth transitions, or miss context fail review.

Enforced in code: `create_html_draft.py` runs the deterministic greeting veto (`email_qa_gate.py check_greeting`, also in the send-time QA) and then `scripts/email_voice_judge.py`, a two-sample judge that checks the draft against the approved style guide and fails closed. Its verdict is a warning by default (the draft is still written, rule drafts-never-blocked-by-send-gates); bot-initiated drafts pass `--strict-gates` to keep the refusal. Revise a refused draft for clarity and tone while preserving its substance. Regression set: `tests/voice_regression/run_voice_regression.py` (rejected examples must fail, approved examples must pass); run it after any change to email rules, templates or the judge.

## FAIL: Reply Not Nested In The Original Thread

**Replies are always nested in the original thread.** Whenever we reply to someone, the draft or send carries the original Gmail thread: same threadId, In-Reply-To and References set to the last message, subject "Re: <original>". This is a hard rule with no casual exceptions. Enforced in code in `create_html_draft.py` and `send_with_gate.py` (`thread_reply_guard()`): if the recipient has a direct 1:1 exchange with that mailbox in the last 12 months (they wrote to us, or we wrote to them in To), an unthreaded draft or send, a draft in a different thread, or a threaded reply without In-Reply-To is refused. Broadcasts, calendar notices and group mail (two or more other people on it) do not count; for group-only history, start a new 1:1 thread that names the group (outbound-consistency 2f). The only exception is an explicit `--new-thread-reason "<why>"` for a genuinely new topic the owner asked for; `--new-thread-confirmed` does not bypass this guard. A thread with newsletter or bulk messages still allows a reply to the human who wrote in it.

## FAIL: Self-Centred Opener With No Prior Relationship

Open with a greeting, a warm line and the true reason for writing, never with who we are. Never open outreach with "I am the founder of YourCompany", "I'm one of the founders", "My name is", "I run", "We built", and never open on a scraped fact about their role or talk ("Given your remit...", "You spoke at..."). Shape: "Hey [Name], hope you're well. [why I'm writing]. I wanted to share something I've been working on called YourProduct...". Who the owner is comes in passing, only if the reader may not know them. Full guide: `x_System/Skills/comms/email/VOICE.md`. For replies, open by thanking them for what they said or gave. Enforced: `email_qa_gate.py` check `self_intro_opener` (blocks first-touch, warns on replies) and `create_html_draft.py` refuses a first-touch self-intro opener unless `--allow-self-intro-opener` is passed on the owner's explicit instruction. The AIO first-touch generator (`draft_pitches.py`) already opens with the recipient's roundup and the gap; keep it that way.

## FAIL: Partner Link Reply Before Our Link Is Live

When a partner has asked us to link to them (for example an agreed integration or partner listing), our reply goes out only AFTER their link is live on our site. The reply must include the live URL where we placed it and say exactly what we added (page, section, anchor, target). FAIL any draft that says "we'll add it", "send me the page and anchor you'd like considered", or puts our side in the future tense. If the link is not live yet, do not draft a hold and do not ask the owner: publish the agreed link on our site yourself, verify it live and screenshot it, then draft the done reply. Only a real blocker gets reported, with unblock steps. `email_qa_gate.py` `check_no_future_link_promise` blocks future-tense link promises in replies and any `[HOLD: link not live]` subject. Check the live page (HTTP 200 and the target href present) before removing the HOLD prefix. 

**Do it, then write.** FAIL any draft that promises to check, look into, find out, confirm, ask the team, follow up or come back later on something an agent can do or look up now. Do the work first and state the result. A deferral passes only when it waits on a decision only the owner or another named person can make, a third party, or a future event. Enforced at send time by `scripts/deferred_action_check.py` (phrase screen, then a two-sample model judge, fail closed) through `email_qa_gate.py`; golden set `scripts/test_deferred_action_golden.py`. Rule id: no-deferred-agent-work-in-outbound.

**Answer every ask.** Before drafting a reply, list every question, request and piece of information the other person asked that we have not answered yet, in the whole thread, do the work for each, then answer each one directly. A brushed-off "I'll send that separately" is not an answer. Enforced on every threaded email at staging and send by `scripts/ask_coverage_check.py` through `email_qa_gate.py` (two-sample model judge over the whole thread, names each missed ask, fail closed); golden `scripts/test_ask_coverage_golden.py`. Rule id: answer-every-ask.

## FAIL: YourCompany Integrations Named a Middleware

Any YourCompany customer-facing draft (email, Slack, Teams, LinkedIn, video script, deck, page copy) that describes how YourCompany integrates should use the approved integration positioning rather than naming a single third-party middleware/iPaaS product as the sole integration path. YourCompany has many ways to integrate; naming a specific middleware wrongly implies the recipient must buy or set up that separate tool. Canonical rule and mechanical check: `x_System/Skills/marketing/create/reference/yourco-integration-positioning.md`.

Exception: content that TEACHES a user how to use a specific existing Zapier/Tray/Power Automate/n8n connection they already chose (help articles, tutorials, in-app training, the Zapier marketplace listing) is out of scope. This does not apply to YourProduct; YourProduct is a separate product.





## FAIL: No Gratitude Where Gratitude Is Owed

FAIL any reply that goes straight to a link, a deliverable, or an ask when the recipient has given us something.

Owed whenever the person: did us a favour, did work for us, replied at all, offered time, a call, an intro, a listing or access to their people, agreed to look at something we asked them to look at, gave feedback, or told us a straight no.

The check, run it on every reply draft:

1. Did this person give us anything? If no, skip. If yes, continue.
2. Does the FIRST paragraph acknowledge it, before any link or ask? If no, FAIL.
3. Is the acknowledgement specific to what they actually did, rather than a generic thanks? If generic, FAIL.
4. Is the same acknowledgement sentence used in another draft in this batch? If yes, FAIL, it is a template.

Openers that FAIL on sight when the recipient gave us something: "Here it is." "Video first." "Watch this first." "As promised, here is the link." Anything that hands over the deliverable before recognising the person.

This applies on every channel, not just email: Slack, Teams, LinkedIn and anything an EA sends on their behalf. Canonical: `x_System/Skills/comms/email/SKILL.md`, "Gratitude and Respect".

## Never Link the owner's Personal-Life Pages in Work Email or Slack

Never put a link to the owner's personal-life content (travel, family, private finances, or similar) into a work Slack message or a work email, including internal ops threads. Personal documents and links must never bridge personal life and work channels.

If the owner uses a shared personal/work hosting domain, work artifacts (product images, explainers, hosted decks and similar product or company content) are NOT covered by this rule and are fine in work Slack and email. The domain itself is not the issue; their personal-life content is. Do not flag a link on that domain as a violation just because of the domain; check what the page actually shows.


Check Slack first, before staging any fix and before telling the owner a live message is or is not corrected. Read the actual live message text (and its edited marker) rather than assuming a claimed edit happened or that a staged fix is stale. Do not cancel a pending fix, and do not report a fix as done, on a claim alone; confirm it against the live Slack message first.

## Never Draft Purchase Intent (P0 hard rule)

Never draft, propose, or dispatch anything that expresses intent to purchase, requests pricing or a quote, asks for a proposal, SOW or contract, selects or shortlists a package, tier or plan, asks about scope of work, deliverables or what a first month or phase would cover, asks a vendor to break out or re-cut a number, or otherwise advances a commercial engagement. The only authorisation is the owner explicitly and specifically instructing that message, for that vendor.

Interest they showed on a call, in a meeting, or in a transcript is NOT authorisation. Neither is a vendor following up, an existing thread, a prior meeting they took, or an agent's inference.

**Scoped exception (off until the owner turns it on): Pre-approved directory listings and disclosed sponsorships.** Never raise pricing first; pursue free listings first and require clear sponsorship disclosure if paid. This applies only to pre-approved directory or disclosed sponsorship outreach. What is at stake is their money and their word, so a price is negotiated before it is agreed and never after. **Before we agree:** never accept a stated price on the first reply. Counter at least twice, and "we are open to your price" counts as accepting it. Stay within pre-approved budget limits; never pay for undisclosed rankings. **After we agree:** once any message from us accepted or said we are open to their price, never counter it. Confirm it and report the amount for the owner to pay. PASS a reply that makes the free-placement case and then counters within these limits. FAIL a draft that raises pricing, budget or paid options when the vendor did not, that introduces tiers they did not offer, that accepts or says we are open to their price before two declined counters, that counters an agreed price, or that writes off a paid placement on the first reply. Enforced by `price_agreement_guard.py` and `placement_price_policy.py`. Rounds and amounts: `marketing/aio-outreach/SKILL.md`, "Negotiate every price at least twice". Vendor-requested tasks come first: when the owner has approved completing vendor-requested submission tasks and a vendor's reply asks us to do something (fill a submission form, submit a listing, send copy or assets, create a profile, answer a questionnaire), do it before replying, using accurate public information, and the reply says it is done (with confirmation or link). Never reply "we'll do it" or ask them to do it for us. Hard stops: no payment step (stop, screenshot, report amount and link), no credential prompts, no commitment of the owner's time; screenshot the submitted form or confirmation into x_System/Attachments. Completing vendor-requested submission tasks for directory outreach is off until the owner turns it on; otherwise ask for the owner's approval first. Payment itself stays under the spend gate. Everything outside pre-approved listings stays under the full rule. Canonical: `Atlas/Reference/Purchase Intent Gate.md`.

**Directory and editorial outreach: Use verified public proof only.** Pitch YourCompany using current public awards, verified review ratings, use-case fit, public integrations, and approved public customer logos; never pay for undisclosed #1 rankings.

Default when a vendor shares pricing, packages, a proposal or an SOW: no reply, or a neutral acknowledgement that commits to nothing and asks for nothing. Do not name a preferred package, ask what is included, or request a breakdown. Surface it to the owner and ask what they want. When in doubt, ask them first.

This binds DRAFTS as much as live dispatches, and it holds on every channel. It sits alongside the zero-spend payment gate: that rule stops us paying, this one stops us moving them toward paying. Detail: `Atlas/Reference/Purchase Intent Gate.md`.

## YourProduct First Email Carries the Full Link Kit

A first YourProduct email, cold or warm, gives the person everything they need to try it: the short
explainer, the walkthrough and the `https://product.example` get-started link. A product.example link in a
first email is never a reason to fail it; a first email with no way to look at YourProduct is. Which
video or post each link uses is set in `x_System/Skills/comms/email/SKILL.md` ("YourProduct Outreach
Cadence, Five Touches"). One exception: an explicitly no-link partner sequence keeps its no-link,
reply-for-a-link ask.

FOLLOW-UPS AFTER A MEETING: FAIL any follow-up to someone
who had or discussed a call unless every CALL_SOURCES.md source was swept and
the draft matches the real transcript or notes. Follow-ups after a meeting must read the call first by checking all call recordings and meeting notes. Before drafting any follow-up, nudge or check-in, check whether a call or meeting with that person was held or discussed (email thread, Attio meetings, HubSpot, every connected calendar). If one was, sweep every confirmed source in `x_System/Skills/utilities/call-recordings/CALL_SOURCES.md` and scan the likely ones, read the actual transcript or notes, and ground the nudge in what was really said and agreed (quote the agreed next step). A call that was booked but never happened is never described as having happened. Where a meeting happened but no recording or notes exist, say so and add no invented detail; fail closed. Group forum sessions and in-person meetings are confirmed from the calendar and thread only, never paraphrased.
Every claim about what was said on the call ("as promised", "as discussed", "like we talked about", "you mentioned", "I said I'd send") must match a line in the transcript or the owner's own notes. If neither shows it, drop the claim and give the recipient real context instead: why the owner is sending this now, tied to something the notes do show (for example, "since you're going to try YourProduct and think through campaign ideas"). When the owner asks to send something after a call, that request is their idea now, not a promise made on the call.

FOLLOW-UPS AND NUDGES: a follow-up, bump or check-in to
someone who has not replied is one to three warm sentences in the same thread and
FAILS if it repeats any link an earlier message in that thread already carried.
The link kit applies to the first interest reply and the first touch only.
Canonical: `x_System/Skills/comms/email/SKILL.md`, "Follow-ups and nudges never
resend links".
It also FAILS if it re-thanks or re-mentions the first email's small-talk hook
("thanks again for asking about the trip") or names how someone knows the owner with
an internal label, tag or address ("the [Street] crowd").
Canonical: `x_System/Skills/comms/email/SKILL.md`, "Nudges never recycle the
first email's hook".

Once someone has shown INTEREST in YourProduct, the YourProduct Interest Reply Link Kit applies: the site, the 90 second explainer, the 12
minute walkthrough, plus an industry page ONLY when one of the seven use-case
pages genuinely fits their business.

The CTA is self serve and must be strong. Send them to
`https://product.example` to hit "Get started for free" and choose how to start
themselves, using the sign-in or channel options currently supported by the live
product (verify in the live product, not stale docs). Never narrow
the supported options beyond what the live product offers. FAIL the draft if it asks for setup or platform details that are not required, says we
will send them an install link, or otherwise implies they are waiting on the owner
to begin. A per-platform install link is optional colour when their platform is
already certain, never a gate. Canonical: `x_System/Skills/comms/email/SKILL.md`,
"YourProduct Interest Reply Link Kit", and the owner's YourProduct link kit doc (if configured).

**Exception, launch post share asks.** When a message asks someone to share, repost, feature or look at the X launch post, do not add the separate 90 second overview link. The post already carries the video, and a second link pulls attention away from the post. The first-interest-reply rule (site, 90 second explainer, 12 minute walkthrough) still stands for messages that do not link the launch post.

**Launch share asks carry the launch post's own language.** Any share, repost, newsletter or partner ask about the YourProduct launch, and any ready-to-paste blurb in it, uses the live X launch post's own line, word for word, so what partners repeat matches the launch. In a personal note it is one natural line; in a blurb it leads. Do not invent a new slogan, and keep the rest of the YourProduct copy rules (channel order, verified claims, no approval headline).

**Manual check, before every YourProduct interest reply:** confirm the draft contains all required links from the owner's link kit before staging it, even though the rule above already states this. Nothing mechanically blocks missing links: `email_qa_gate.py` / `email_format_gate.py` (called by `send_with_gate.py` and `request_approval.py`) check signoff, signature, and formatting, but do not check for link-kit presence. Closing that gate gap in code is an open follow-up, not yet done. One documented exception stands and is not overridden by this: an explicitly no-link partner sequence, when the owner requests no product link and a reply-for-link CTA instead.

This skill is a mandatory pre-send and pre-draft safety gate for any outbound communication sent as the owner.

Primary objective: prevent contradictory intent being sent to the same person or thread across channels.
Secondary objective: block malformed outbound content (for example path-only body, placeholder text, MIME corruption artifacts).

## Applies To

Run this gate before:

- any email draft or send
- any Slack DM or channel message that communicates a decision to an external party or to the EA for external follow-through
- any LinkedIn draft delegated to the EA
- any message generated from triage, marketing, call-prep follow-up, task workflows, or ad hoc replies

If a workflow can create or send outbound text, this gate applies.

## Hard Stop Rule

If the new outbound intent conflicts with recent outbound intent to the same contact/topic, STOP and do not draft/send until the owner explicitly approves an intent override.

No exceptions.

## Never Commit the owner's Time (P0, hard gate)

Same principle as the commercial-commitment gate below: do not commit the owner to anything, **including their time.** Money and calendar are one rule.

**Two-part test. A draft failing either check does NOT get presented to the owner.**

1. **Does this message offer the owner's time in any form?** A call or meeting proposal, an offer to find time, a suggested or listed time, a statement of availability, "happy to jump on a quick call", an offer to meet in person, a calendar or scheduling link (Calendly, `calendly.com/owner/30min`, or any booking link), or copying an EA so she can find a slot. If yes, block it and cut the offer.

2. **Did the counterparty offer or ask for a call? If so, does the draft handle it according to the owner's delegation rules?** Accepting a call THEY proposed for the owner is still spending their time, and silence on their offer is a FAIL, not a pass. If the owner has designated a teammate to screen those calls, the draft introduces and CCs that delegate and recommends they take the call, then asks for anything needed in writing (the owner joins only if the delegate finds it worth their time). Otherwise, do not accept the call without the owner's approval.

**Exception, owner-only calls: never route them to a call delegate.** Calls designated for the owner directly are not delegated screening calls. Scheduling is handled by the owner's assistant, if they have one, or by the owner directly. Agents still never book or accept the call themselves: hand scheduling to the owner's assistant (if configured) or the owner, and never name or cc a delegate.

The default is to protect their calendar, not fill it. This applies even when the recipient's own format or an intro template requests a calendar link: omit it and flag that they can ask to add it back.

Referring back to a call that already happened is fine. Offering a future one is not.


**Never announce an email preference.** If the owner prefers to keep discussions on email, treat that as internal strategy and never announce it to the counterparty, even when they push for a call. Do not write "I prefer to work on email," "happy to keep this on email," "email works best," "keep this in writing," "could we start in writing," or similar in any draft. When they ask for a call, follow the delegate handoff above (if the owner has one) or defer to the owner, never a stated email preference. Keep any email preference internal. `email_qa_gate.py` blocks this phrasing. Where a delegate is not configured or not a fit (such as a personal matter outside work), answer in writing and do not commit the owner to a call without approval.

## No Volunteered Sensitive or Non-Public Information (P0, hard gate)

Before any outbound draft or send passes this gate, scan for sensitive or non-public information about the owner or YourCompany and strip it unless the owner explicitly asked to include it in this specific case. Block the draft if it discloses, and the owner did not ask for: financials (ARR, revenue, margins, burn, runway, valuation), exact customer counts, headcount, growth rates, or any figure or fact a recipient could not already find on the public web. A number that is not on the company's own public site, a press release, or a filing is non-public by default. Never let the draft be the FIRST to offer such information. Reciprocal-disclosure exception (narrow): allow it only when the thread shows every relevant party already disclosed the same class of information, and even then prefer directional or qualitative framing. When unsure, strip it and ask the owner. 

## No Placeholders or Unrequested Items in Any Draft (P0, hard gate)

Before any draft, message, ticket, form, or artifact you hand the owner passes this gate, remove every fill-in-the-blank placeholder, bracketed variable, "to be added" / "insert X" / "TBD" field, and every unrequested item such as an extra ID, a required field, or a "you will also need X" requirement, unless the owner explicitly asked for placeholders or the item is specifically grounded in the provided context (the recipient's message, the form itself, the source document, or the owner's own words). Do not invent a requirement the source never stated. If a value is unknown, rewrite so the message does not need it, or omit it cleanly; never leave a blank for the owner to fill. A draft must be complete and usable exactly as written.

## No Commercial Commitment or Purchase Intent in Any Draft (P0, hard gate)

Before any draft or send passes this gate, ask one question: does this message commit the owner to anything, reserve anything, or signal that they want to buy? If the answer is yes, it does not pass. Rewrite it as an information request.

Block the draft if it does any of these, unless the owner explicitly asked for that exact commercial move in this specific case:

- asks a vendor to hold, reserve, block, or pencil in inventory, capacity, a slot, or a date
- asks for a quote, a contract, an invoice, or a start date in a way that reads as intent to buy
- says they want it, is going ahead, is moving forward, is ready to start, or is taking it to procurement
- accepts a price, agrees a scope, or commits to a next step they have not agreed to
- signals urgency that a seller would read as a closing signal ("before this goes", "while it is still available")

What is always fine: asking what something costs, what is included, how it works, what the terms are, what results they have produced, who else they have done it for, and how long an offer is open. Gathering information does not commit them. Signalling that they want it does.

Why this matters commercially: a hold request puts them in the vendor's pipeline as a committed buyer, tells them they have decided before they have compared options, and weakens their position on price and terms. A soft commitment is still a commitment, and it is not ours to make on their behalf. This sits under the P0 rule that no action involving third parties happens without their explicit approval; a draft that reserves something is exactly that kind of action even though it is only a draft.

**Negotiating is committing.** This gate also fails a draft that pushes back on price, asks for a leaner or cheaper version, asks whether two costs can be counted together, asks for a quote's validity to be extended, or trades terms. Positioning the owner as a buyer mid-deal is the same failure as reserving a date.

**Default posture for all vendor and venue correspondence is information gathering.** Ask what is available, what it costs, what is included, what the capacity is. Nothing that moves toward a transaction. A general approval to send a batch ("send all the drafts") is NOT approval for a reserving, holding, or negotiating ask buried inside one of them. That specific ask needs their explicit approval of that exact sentence. When in doubt, cut the paragraph and send the questions; do not escalate to them for permission to negotiate.

Same underlying failure each time: negotiating or reserving on their behalf when they only wanted information.

## Drafts Do What They Asked, Not What Moves the Deal Forward

This is the posture behind two separate rules, and it is worth stating as one thing rather than two checks. The failure is a draft written to advance a transaction rather than to do the job they actually gave. It shows up as inventory being reserved, as a next step being agreed, as a meeting being offered, as a new thread being started because that felt cleaner. In every case the draft did something extra that no one asked for. Before handing them a draft, name the thing they asked for, and confirm the draft does that and nothing beyond it.

## Failure Pattern This Prevents

Typical contradiction sequence:

1. inbound message arrives
2. one response expresses `accept/schedule/interest`
3. another response in the same thread or to same contact expresses `decline/not pursuing`
4. EA or system continues scheduling from the earlier intent
5. recipient sees mixed intent

This gate blocks step 3 unless there is explicit override approval.

## Speech-Act Gate For Voice Extraction (P0)

Applies whenever copy is built from the owner's actual speech: transcripts, call recordings, Slack messages, podcast prep, meeting notes. Pitches, bios, LinkedIn posts, positioning docs, decks, any "in their voice" deliverable.

**Provenance is necessary but not sufficient.** Verifying that they really said a line does NOT make it usable. You must also verify WHAT KIND OF SPEECH ACT it was. A verbatim quote can be entirely their words and still be unusable copy.

**The test. For every extracted line, ask what they were doing when they said it:**

| Speech act | Usable? |
|---|---|
| Pitching, selling, or persuading the target audience | Yes |
| Describing the product cold to an outsider who does not know it | Yes |
| Explaining internally how to pitch, or what something could be called | NO, this is framing talk |
| Thinking aloud, hedging, exploring options, weighing alternatives | NO |
| Briefing a supplier, agency, or partner; competitor-mapping | NO |
| Answering one person's specific question in a context that does not generalise | Usually NO |
| Builder rationale, "the goal of X is", why we built it | NO, that is not why they should buy it |

The speech act is only visible IN CONTEXT, so go back to the surrounding transcript turns. A quote pulled from a quote file cannot be cleared, because the file stripped the context that determines the answer.

**Record the speech act in the provenance, not just the quote and its source file.** Every line's provenance must state both: they said it, and they were doing X when they said it.

**Composition rule.** Once a line clears the speech-act test, do not stitch verbatim strings. Verbatim assembly produces stilted copy. Use their vocabulary, phrasing and cadence as the constraint, and compose sentences that fit the actual context: who is speaking, who is listening, what the situation is. Mark composed connective tissue as composed. Never invent claims, and never reach for marketing words they would not use.

Use language the owner actually uses for the intended purpose. For a pitch, distinguish pitching from discussing how to pitch. Prefer a real sales conversation over an agency briefing, product rationale or media interview when they cover the same point.

## Canonical Intent Types

Every outbound draft must be tagged with one intent:

- `schedule_accept`
- `schedule_decline`
- `interest_continue`
- `decline_no_fit`
- `defer_later`
- `info_only`
- `internal_only`

If intent is ambiguous, do not draft. Ask one clarifying question.

## Mandatory Preflight

### 0. Full company and domain history gate before any email draft (P0)

Run the `comms/person-research` P0 pre-draft sweep before writing any email copy. Search each of the following separately: the person's full name and variants, every known email, the company name and variants, and every known root domain.

Required systems are Attio, HubSpot, every connected mailbox across all time, both calendars across all time plus future events, YourCompany Slack, and Microsoft Teams over the same logical window. In Attio and HubSpot, enumerate other people at the same company or domain. In Gmail, Calendar, Slack, and Teams, identify communications involving those colleagues and name the YourCompany or YourProduct teammate who owns or participates in them.

Read the underlying records, complete email threads, calendar events, and Slack or Teams threads. Snippets, search-result rows, and the absence of the owner's direct correspondence do not clear a company.

The draft is blocked when:

- another YourCompany or YourProduct teammate already owns the relationship or campaign;
- anyone at the company is in an active or upcoming related conversation;
- the proposed message duplicates, crosses, or contradicts existing communication;
- any required system is unavailable or identity resolution is incomplete.

Record one conclusion per recipient: `CLEAR TO DRAFT`, `HOLD`, or `BLOCKED`. Only `CLEAR TO DRAFT` permits drafting. This gate applies before the existing 14-day intent check, which still runs and may impose a stricter hold.

### 1. Resolve identity and topic

- canonical person: email + full name + company
- canonical thread/topic: thread ID if email, otherwise stable topic label

Recipient ambiguity hard stop:
- if multiple plausible email addresses exist for the same person, mark preflight as `FAIL` until the owner explicitly confirms the exact recipient address
- if the request is name-only and no confirmed target email is specified, mark preflight as `FAIL`
- do not run send path until this is resolved

### 2. Pull recent outbound history

Look back at least 14 days for:

- same thread
- same person email/domain
- same topic keywords

Include all channels when available: Gmail sent, Slack sent, Microsoft Teams channel/chat history, LinkedIn delegated drafts/tasks, EA scheduling messages. Search Slack and Teams over the same logical window, use the verified YourCompany tenant for Teams, deduplicate cross-posts, and report both connector coverage states independently. A blocked connector must not suppress evidence from the other. Keyword search: `python3 x_System/Skills/utilities/api/slack-api/scripts/slack_search.py --terms "..." --hours N --json` is the canonical path and works in headless runs where the Slack MCP connector is not loaded; never report Slack as unsearchable (see slack-api "Slack search").

Also pull forward-looking activity for the same person/account:

- HubSpot contact/company `notes_next_activity_date`, `hs_last_booked_meeting_date`, open activities/tasks, and recent note updates
- Attio open tasks, follow-up tasks, and next activity/due dates
- Google Calendar future meetings with the person, domain, or account
- active scheduling threads in Gmail, Slack, or Microsoft Teams

If upcoming activity exists, the relationship is active. Do not classify the person as stale, untouched, or lacking follow-up just because recent sent mail is absent.

### 2b. Cross-Channel Dedupe Gate Before Drafting (P0)

This runs BEFORE a draft is written, not before it goes out. A batch drafted without it is already defective, because the wrong premise is baked into every draft.

For every recipient in any outreach batch, resolve these four questions and record the answer per person:

1. Has this person already been contacted about the SAME product or offer on ANY other channel? LinkedIn is the one that gets missed. The authoritative LinkedIn record is the campaign list in Attio and its per-entry status, not anyone's memory of who was messaged. For YourProduct that is the `YourProduct Launch Contacts` list (`00000000-0000-4000-8000-278545749006`); any entry whose status is set at all (`1st Outreach`, `Post 7 days Follow up`, `Booked Call`, `Not Interested`, `Selected`) means the person has already been worked on LinkedIn. Cross-reference every campaign list against every other campaign list by Attio `record_id`, never by name or email string.
2. Has this person already RESPONDED to us anywhere? A reply on any channel makes them a live conversation. Never drop a templated pitch into a live conversation.
3. Is the template's PREMISE actually true for this person? If the copy says "thanks for your pitch", verify they personally pitched. Read the anchor message headers: `List-Unsubscribe`, `Precedence: bulk`, or `List-Id` mean it was a broadcast to a mailing list, not a pitch to the owner, and the premise is false. A person can be a real founder and still never have pitched us.
4. Is this person actually a peer, customer, investor, or friend rather than a prospect? Check Attio tags, calendar history, and existing notes. A prior meeting or a peer-community tag outranks the fact that their address surfaced in a prospecting sweep.

Any yes to 1, 2, or 4, or any no to 3, is a HOLD on that recipient. Remove them from the batch and record why in Attio before drafting. Do not draft anyway and decide later; drafts get shipped.

### 2b.1 Semantic grounding of every included detail (P0)

Before any source label, proper noun, shorthand, event, address, venue, company, product, group, trip, relationship tag, or inferred concept becomes email copy, search the vault for the exact term and obvious variants, then corroborate it against the relevant connected source. A CRM tag is a lead to investigate, not language to paraphrase.

For every detail considered for inclusion, record:
1. the exact source field or sentence,
2. vault search results and the real-world meaning,
3. connected-source corroboration,
4. whether it is safe and natural to use externally,
5. the final wording, or `OMIT`.

FAIL the draft if any included detail lacks this record. FAIL if a private address, home-event label, internal shorthand, or ambiguous tag has been converted into outward-facing prose. When research does not settle the meaning, omit it rather than infer.

Exact-term vault search is now mandatory for every detail, not only unusual-looking ones.

Report the dedupe result as counts before presenting any batch: how many recipients checked, how many held, and on what evidence. If a channel cannot be read, name it and treat its coverage as UNVERIFIED rather than clear.


### 2c. Product Activity Grounding Gate (P0)

Any outreach or follow-up to a person whose company has a YourProduct workspace must be written from that workspace's ACTUAL product activity, never from a summary row in a list, a spreadsheet, an analytics export, or an admin summary table. The row tells you a number. It does not tell you their actual activation state, whether onboarding stuck, or whether the thing you are about to offer them is something they already have.

Before a word of the draft, pull and print the workspace's real activity:

- Live source: your product's admin API or analytics backend (read-only authenticated access).
- Workspace record: id, surface, created date, seats, tools, messages, scheduled tasks, credits, plan, last interaction.
- Usage summary: aggregate session counts, active channels, and last activity date (never individual conversation contents or titles).
- Adoption telemetry: enabled integration count, onboarding progress, and active workspace features.
- Members and channels: active seats and installed surfaces.

Print a block above the draft, with real values:

```
YOURPRODUCT ACTIVITY [org]
- Installed / onboarded: [date, by whom]
- Seats: [n] ([active count] active)
- Tools connected: [n] ([the ones that matter])
- Messages / sessions: [n] / [n], shape: [single burst | recurring | tapering]
- Last activity: [date]
- Recurring work: [active | none]
- Credits: [used] of [granted] ([percent]) on [plan]
```

Then read it before you write. Specifically:

- The ONE thing the message is built around comes from this block, not from the campaign template.
- Never offer what they already have. A credit top-up to a workspace using 3 percent of its grant is proof we did not look. The same applies to offering a demo to someone who installed on the call, or an install link to someone already installed.
- Low seat activation or incomplete onboarding in the aggregate metrics indicates where the workspace may need help.
- If the activity says the account is dead or that the person is not the user, that is a legitimate answer. Say do not contact rather than manufacturing a reason to write.

FAIL CLOSED. If the activity cannot be pulled, say UNVERIFIED and name what blocked it. Do not fall back to drafting from the list row; that is the exact failure this gate exists to stop.


### 2d. Rational Sanity Check (holistic, not a checklist) (P0)

Before any outreach draft is created, the drafting agent must run a holistic judgment pass that is explicitly NOT rule-matching against this or any other checklist. Absorb full thread history, CRM research (Attio, HubSpot), and the owner's actual goal to judge holistically whether following up makes sense.

Procedure:
1. Absorb the full picture first: the entire email thread (who wrote each message and in which direction), Attio notes and history, the HubSpot record, YourProduct workspace activity if any, and who the recipient actually is.
2. Write out, before drafting, a short first-person reasoning paragraph in the owner's shoes: "Given what we are trying to do (get business owners to install YourProduct) and who I am (the owner, founder, targeting operators), does it make sense for ME to send THIS person THIS message right now?" Name the reason.
3. Only a confident yes with an articulable reason may produce a draft. No, unsure, or "the template fits the thread shape" produces no draft.
4. When presenting a draft for approval, this reasoning paragraph appears ABOVE the draft.

Check that the message makes sense for the owner to send. Verify the sender, recipient and direction of the conversation. Never draft a reply to the owner's own outbound message in the recipient's voice. This step precedes and does not replace sections 2 to 2c.

### 2e. Pre-Draft Thread History Gate (P0)

Never, under any circumstance, generate a draft message (any campaign, any system, any tool, any channel: Gmail, Slack, Teams, LinkedIn, Discord DMs, Attio sequences) without FIRST reading the full prior history with that recipient. This binds every drafting agent, script, cron, and worker across the vault. Three mandatory steps before a single word of a draft exists:

1. **Fetch and read the full prior thread/history with that recipient on the relevant channel.** For email: search every connected mailbox (gws-work and gws-personal) for the recipient address and read every message, ours and theirs, in date order. For Slack/Teams/LinkedIn/Discord: pull the full DM or thread history. A draft created into a thread nobody has read is defective regardless of its content.
2. **Run the rational first-person-as-the owner assessment (section 2d) against that history**, not against the latest inbound message alone. "Given everything already said between us, does it make sense for ME to send THIS person THIS message right now?" A reply from the recipient means a LIVE conversation: the next message must respond to what they actually said, never a template.
3. **Hard-block any draft that substantially duplicates a message already sent to that recipient on ANY channel.** It never makes sense to send the same message twice to somebody, no matter the channel or system. Same template, same pitch, same ask = duplicate, even reworded. If a prior send exists and the new draft does not materially advance the conversation from it, no draft.

FAIL CLOSED: if the history cannot be fetched, no draft is created. Enforced in code for triage counter-pitch drafts by `thread_blocks_draft()` in `x_System/Skills/triage/email/auto-process/scripts/counter_pitch.py` (refuses when the thread contains a SENT message, has more than one message, or cannot be read). Also enforced universally in `x_System/Skills/utilities/api/gmail-api/scripts/create_html_draft.py` (`predraft_history_gate()`): every draft creation checks 60 days of Sent to the recipient for >=70 percent similar content and refuses duplicates, and refuses replies into a thread whose latest inbound carries List-Unsubscribe or Precedence bulk/list. Override only via `--allow-duplicate-history` with explicit human approval.


### 2g. Research Brief Required, Never Tell People What They Already Know

Rule: if the owner already knows someone through a peer group, they already know the owner founded YourCompany. Never tell people what they already know; research every recipient before drafting.

Before drafting ANY YourProduct outreach email, build a short text research brief for that recipient and save it next to the outreach batch (`Efforts/YourProduct/Marketing/Outreach Research Briefs <date>/<Name>.md`). Sources to check, in order of value: Attio person/company notes and history; HubSpot (customer status, YourProduct install and usage); full Gmail history on every connected mailbox; Slack and Teams mentions; calendar meetings; call transcripts per `x_System/Skills/utilities/call-recordings/CALL_SOURCES.md`; vault `Atlas/People` notes and peer-group rosters; public info (current role, company news) via web search, including LinkedIn via search results only, never by browsing the page directly.

The brief records whether the recipient already knows who the owner is (anyone in a peer group with them, a friend, a past colleague, an existing YourCompany customer). If so, the draft never re-introduces them as "one of the founders of YourCompany" or explains what YourCompany or YourProduct is as if new information; it opens with a greeting and something specific and current to THEM, then a natural lead-in to YourProduct and why it fits their business, in the owner's email voice (`x_System/Skills/comms/email/VOICE.md`) (see `x_System/Assistant/SOUL.md` and memory `feedback_owner_voice_peer_chat`).

A cold recipient with no findable real relationship (no peer-group/Attio/Gmail/call history, only a professional-fit guess) gets FLAGGED, not drafted-and-sent. Say so explicitly rather than manufacturing warmth from a LinkedIn bio.

Enforced in code: `x_System/Skills/utilities/api/gmail-api/scripts/create_html_draft.py` accepts `--relationship-brief <path>`. When the brief marks the relationship as known (contains "do not reintroduce" or equivalent) and the draft body still matches a founder-reintroduction pattern, the draft is refused. See `research_brief_gate()`.


### 2f. Every YourProduct Outreach Draft States the Real Connection, In-Thread When One Exists (P0)

A YourProduct outreach draft (any campaign or follow-up batch) may never open cold and context-free. Before drafting, search every connected mailbox for ANY prior mail with the recipient, not just Sent to them:

1. **If a real one-to-one prior conversation with this recipient exists** (a support thread, a direct exchange, a call), reply IN-THREAD: same `threadId`, `In-Reply-To`, `References`, subject `Re: <original subject>`. Never start a fresh thread over the top of a live conversation. See "Reply In-Thread By Default" in `x_System/Skills/comms/email/SKILL.md`.
2. **If the only prior contact is a group event** (a shared advisory group, a multi-recipient calendar thread, a mailing list), do NOT reply into that old group thread. Start a new one-to-one thread, but the first line must name the real connection (the group, the mutual person, the event) exactly as it happened. See `x_System/Skills/comms/email/SKILL.md` line ~243.
3. **The first line of the body must always state the connection**, in plain words: they use or used YourCompany, they installed YourProduct, they emailed us about YourProduct, or the specific shared network context. "I'm the founder of YourCompany, we built YourProduct" with nothing else is a defect, not an outreach email.
   - **Natural, not forensic:** The connection line states the shared context concisely ("Great meeting you at SummitConf", "Good to see you at the founders dinner") without unnecessary logistics such as booth details, city, or date. The research is for accuracy, not for reciting evidence. Defect example: "Great meeting you at the YourProduct booth at SummitConf in Chicago". Fix: "Great meeting you at SummitConf".
4. **Include the applicable assets from the owner's YourProduct link kit**, such as an explainer, a walkthrough and a self-serve link, if available. Layout for these and any links: a short lead-in line ending in a colon, the bare link directly under it with no blank line, one blank line between pairs; never inline in one sentence, never a blank line between lead-in and link. The format gate flags `crowded_links` and `spaced_link` (warn, source) and `crowded_links_html` (block, built HTML).
5. **If no real connection can be found for a recipient**, flag the draft rather than sending a context-free cold note. Do not fabricate a connection.
6. **Subjects**: do not randomize per-recipient. Reuse a small set of plain, purpose-matching subjects across a batch; on a reply, always keep the thread's own `Re: <subject>`, never a new one.

Enforced in code in `x_System/Skills/utilities/api/gmail-api/scripts/create_html_draft.py`, `predraft_history_gate()`: any draft created with no `--thread-id` is refused if the recipient has ANY prior non-bulk mail on file, unless `--new-thread-confirmed` is passed after a human has verified the prior contact is genuinely not relevant to reply into (e.g. a group-event thread per case 2 above).

Reply in the existing support thread when it is relevant. If the only prior contact is a shared group-event thread, mention the real group connection in the opening.

### 3. Classify prior intent and new intent

- classify each recent outbound item into canonical intent types
- classify the proposed message

### 4. Run contradiction detection

Treat as contradiction if any pair matches:

- `schedule_accept` vs `schedule_decline`
- `interest_continue` vs `decline_no_fit`
- `defer_later` vs immediate firm decline in same decision window

### 5. Check explicit override evidence

Allowed override evidence must include BOTH:

- a recent user instruction changing direction
- explicit acknowledgment of previous outbound stance

If missing either item, fail the gate.

### 6. Produce gate output block

Every draft review must include this block:

```
Outbound Consistency Check
Contact: [name] <[email]>
Topic: [thread/topic]
New intent: [intent]
Prior intent in last 14d: [intent + date + link]
Upcoming activity: [date + source + summary | none found | blocked]
Contradiction scan: PASS|FAIL
Override present: YES|NO
```

### 7. Send authorization

Send is allowed only when:

- contradiction scan is PASS, or
- contradiction scan is FAIL and the owner explicitly approves override with full draft shown
- recipient address is explicitly confirmed when ambiguity exists
- any upcoming activity has been reviewed and the draft is still appropriate in that context

### 8. Post-send verification + report-back (Mandatory, using the owner's reporting channel)

For Slack sends specifically, the gate does not end at "sent". After any approved Slack send (`post_with_gate.py` or `update_with_gate.py`), you MUST confirm the message is live by reading Slack back and report the result, success OR error, to the originating Discord thread. An approved send may never complete silently. Use `x_System/Skills/utilities/api/slack-api/scripts/verify_slack_message.py` (waits ~60s, reads `conversations.history`/`conversations.replies`, reports "Verified live in Slack" with permalink or "NOT live, error: ..." to Discord). The marker-watcher daemon sends after the Approve tap and runs this check itself; agents never run the send scripts. Full mechanics: `x_System/Skills/utilities/api/slack-api/SKILL.md` (Post-Send Verification section).

For Gmail sends, the Discord approval executor must read the returned Gmail message ID back from the sending account and confirm the `SENT` label. It reports `SENT VERIFIED`, `SEND FAILED`, or `SEND UNVERIFIED` to the originating Discord thread. A successful process exit without Sent-mail readback is not proof of delivery and must never trigger an automatic retry.

## Automation Hook

Use this script for Gmail-backed checks:

`x_System/Skills/comms/outbound-consistency/scripts/check_intent_conflict.py`

Example:

```bash
python3 x_System/Skills/comms/outbound-consistency/scripts/check_intent_conflict.py \
  --account work \
  --recipient person@example.com \
  --topic "Partnership discussion" \
  --new-intent schedule_accept
```

Use script output directly in the draft review block.

Agents stage every send as an Approve card (`request_approval.py --no-wait --send-operation slack_post|slack_update|gmail_send|teams_post`) and never run a send script. After the owner's tap the daemon runs:

- Gmail: `x_System/Skills/utilities/api/gmail-api/scripts/send_with_gate.py`
- Slack: `x_System/Skills/utilities/api/slack-api/scripts/post_with_gate.py`
- Teams: `x_System/Skills/utilities/api/teams-api/scripts/send_channel_message.py`

## Mandatory Email QA Gate (Triple System)

All Gmail sends must pass `x_System/Skills/comms/outbound-consistency/scripts/email_qa_gate.py` with `--qa-level triple`.

Required systems:
1. `static_content` (placeholders, empty content, path-only body, invalid recipients)
2. `policy_compliance` (greeting, signoff, full signature, punctuation constraints)
3. `transport_roundtrip` (MIME integrity check)

If any blocking finding is returned, do not send.

This gate explicitly blocks incidents where a local file path is sent as message body (for example `/tmp/...txt`).

## Mandatory Semantic Email QA

In addition to triple structural QA, all Gmail sends must pass:
`x_System/Skills/comms/outbound-consistency/scripts/semantic_email_qa_gate.py`

Semantic systems:
1. `recipient_alignment`
2. `intent_alignment`
3. `confidentiality` (internal metadata leak detection)
4. `from_account_context`

Blocking semantic findings stop send.

## Subject Line Specificity (P0)

Every email subject the system originates must name the specific company, person, or matter. Bare category subjects ("Case Study", "Follow up", "Intro") and relative time in a subject ("Follow-ups from today") are blocked. Canonical rule, examples, and bad-to-good rewrites: `x_System/Skills/comms/email/SKILL.md` section "Subject Lines Must Be Specific". Applies to every skill that composes an email, not just the email skill.

## Typographic Hygiene In All Outbound Copy (P0)

Applies to every outbound surface, not just email: Gmail, Slack, LinkedIn, Attio sequence copy, and the vault template files those are written from.

**How a URL is written in prose.** Never pad a URL with a space to protect it from the sentence's punctuation. Write `https://product.example.`, never `https://product.example .`

The space existed for a real reason (a naive client-side autolinker can swallow a trailing period into the href and produce a dead link), but it is the wrong fix. `create_html_draft.build_html_body()` now emits a real `<a href>` whose href stops before any trailing `.,;:!?`, so the punctuation is outside the link in every client. If a sentence-final URL is ever genuinely unsafe on a target surface, restructure the sentence so the URL is not sentence-final. Never reintroduce the space.

**The class this belongs to.** Sweep and fix all of these, not just the instance reported:
- a space before `.` `,` `;` `:` `!` `?`
- runs of two or more spaces
- stray spaces just inside `(` `[` `)` `]`
- inconsistent link formatting (bare vs `https://` vs a stray space inside the path)

`email_format_gate.detect_typographic_defects()` flags all of these at `warn` severity, and `create_html_draft.fix_typography()` auto-normalizes them on every draft and send. Copy that does not pass through the helper is your responsibility to check by hand.

This is the same standard as the punctuation and clean-artifacts rules: small formatting defects distract from clear, professional writing. Typography only, never wording. Fixing spacing must never change a word of approved copy.

Remove stray spaces before punctuation, including after URLs.

## Approval Prompt For Conflicts

Use this exact style when a conflict exists:

`Intent conflict detected. Last outbound on [date] said [prior intent]. New draft says [new intent]. Reply "override and send" to proceed, or choose a consistent alternative.`

## Reinforcement Hooks

When this gate fails:

1. append a note to triage session log or task log with the conflict
2. add/update a triage rule if a new failure pattern was discovered
3. keep the message unsent

When this gate passes and message is sent:

1. log intent + send link in Attio note/comment
2. run mention-sync
3. sent means handled: only if something is still owed (an unanswered ask, a promise, a deadline), update its one task note in `Efforts/Tasks/Active/` with the same intent context

## Emergency Repair Protocol

If contradictory messages were already sent:

1. freeze additional outbound on that thread
2. draft one reconciliation message that states the current single intent clearly
3. get explicit approval
4. send reconciliation
5. log incident in vault (postmortem + prevention update)

## Related Files

- `x_System/Skills/comms/SKILL.md`
- `x_System/Skills/comms/email/SKILL.md`
- `x_System/Skills/comms/slack/SKILL.md`
- `x_System/Skills/comms/linkedin/SKILL.md`
- `x_System/Skills/triage/email/SKILL.md`
- `x_System/Skills/utilities/api/gmail-api/SKILL.md`
- `x_System/Skills/utilities/api/slack-api/SKILL.md`
- `x_System/Assistant/triage/rules.md`
- `x_System/Templates/Outbound Consistency Check.md`

[[Work]]


## Opener logic check

Every outreach draft's first line gets a logic check before it is saved or shown. The check applies to every connection claim: a meeting, an event, an offer, a shared group, a "good to see you" or a "great to reconnect".

1. **Source.** Name the concrete source for the claim: an email, a calendar event, a call transcript, an Attio note written from the owner's words, or the owner's own statement. A tag, a list membership or a group roster is not evidence that two people met.
2. **Truth.** Check that the thing happened between these two people. Check that it happened when the wording implies. "Good to see you" means a recent meeting. "Great to reconnect" means a reconnection already happened. If the evidence is old, say so plainly ("It's been a while since...").
3. **Direction.** Check who did what. If they made the offer, the line says they offered.
4. **Sense.** Read the line as the recipient would. If it would confuse them, it fails, whatever the data says. Example: "Good to see you at Founders Club". The club is a membership group, not a place, and it is not an event they attended.
5. **Fail closed.** If a line fails any step, rewrite it to what the evidence supports. If nothing is evidenced, fall back to "Hope you're well." with an honest reason for writing.


## YourProduct outreach: already-engaged hold and deep research

Applies to every YourProduct outreach drafting path (install check-ins, follow-ups, nudges, campaigns). Before drafting, check the configured CRM's outreach hold flag (`outreach_hold` in HubSpot) and research the contact. Skip anyone on hold at their own request or the owner's. If a teammate is working the account or the owner is already talking to the person, draft in the existing thread as part of that conversation. Send any heads-up to the teammate only with the owner's approval. Research the person across all connected inboxes and available chat, call, CRM, event, LinkedIn and contact records. The draft opens with the real, evidenced connection. Full procedure: `automations/product-crm-audit/SKILL.md` step 2c.

## No pitch in hiring context

Before any draft, check whether the thread is hiring-related: a job applicant, candidate, recruiter, staffing or contractor agency, job board or vacancy-posting vendor. If it is, the draft carries no YourProduct or YourCompany pitch at all: a short gracious decline, or the canned jobs-portal reply for applicants. Enforced in code only for triage counter-pitch drafts (`counter_pitch.is_hiring_context()`). Known gap: `create_html_draft.py` and `email_qa_gate.py` have no hiring-context pitch check yet, so hand-written drafts rely on this checklist line.

## Creator Links Are Raw URLs

**Creator links are raw URLs.** Every link we give an X, YouTube, TikTok, Instagram, newsletter or podcast creator, influencer, or partner is the plain URL, such as `https://product.example`, with no UTM tags, no per-creator tracking parameters and no shortener. This is a named exception to the UTM attribution rule (paid-attribution) for creator-facing links. Creator results come from other signals: creator-shared post analytics (impressions, engagements, and link clicks), product.example referral traffic from t.co and each platform in the post window, and the signup spike in the hours after each post. Those results are reported as reach and assisted signups, never as proven conversions, because no UTM means not counted. Our own ads keep their UTMs; our own social posts never carry them. Enforced by `check_creator_utm_links` in `email_qa_gate.py`, which `request_approval.py` also runs on Slack and Teams drafts.

## Full-Context Sweep Before Proposing or Drafting

Rule `full-context-sweep-before-proposing`. `prior_context_check.py` is the shared sweep for every job. It fans terms out from names, proper nouns, numbers and distinctive words, runs up to three rounds that add terms from the best hits, and reads every connected mailbox, Slack, the owner's assistant threads (their word there closes an item), task files and MEMORY suppressions before a two-sample judge. Modes: `--to` (Gmail cards, by address), `--chat-target` (Slack and Teams cards, run by `request_approval.py`), `--propose` (any item about to be presented to the owner as open; exit 1 means drop it). Golden set: `scripts/tests/test_full_context_golden.py`. Every mode also runs the source registry, `scripts/context_sources.py` (`--list` prints it): every connected mailbox, Slack, Teams, Attio, Drive, calendar, HubSpot, Linear, the vault, and stubs for Outlook, WhatsApp, Signal, Gong and Attio recordings that report as unchecked with the unblock step until connected. iMessage and SMS are banned. A core source error fails closed. To add a source, drop `scripts/context_sources.d/<name>.py` defining `SOURCE = {id, label, core, search(terms, person, domains)}`; it auto-joins. Golden set for the registry: `scripts/tests/test_registry_sources.py` (Teams-only and WhatsApp-only prior shares).

**Commitment lines need a done-check.** A short reply such as "Got it, I'll take care of it" carries no topic words, so the sweep now takes its topic from the thread: `check()` accepts `thread_id`, `topic` and `subject` (`request_approval.py` passes them; CLI `--thread-id`, `--topic`, `--subject`), reads the latest inbound subject and body, follows every task tied to that Gmail thread one wikilink hop (Active and Completed), and extracts amounts, reference numbers, acronyms and proper nouns as anchors. Synonyms and related systems (tax: ATO, IRS, BPAY, EasyPay) and, when the draft commits the owner to act, done-signals (paid, receipt, confirmation) join as weak terms that count only beside an anchor. The vault sweep now also reads Completed tasks and the last 14 daily logs, and reserves slots for anchor-plus-done-signal evidence. Judge rule 6 fails a commitment line that evidence shows is already done. Golden test: `scripts/tests/test_commitment_done_golden.py` (a bill already marked paid the prior day, drafted as "I'll take care of it").

- **No mascot line on the website:** never propose a line built on the product's mascot as product.example copy (headline, hero, title, subhead, footer). Rule `website-copy-exclusions`; enforced by `check_product_dog_line_on_website` in `email_qa_gate.py`.

## Send holds

When the owner says not to send a person something until a condition is met, record a hold in `state/send_holds.json` (addresses, held thread ids, topic terms, release condition, their verbatim words, source link). `request_approval.py` runs `scripts/send_holds.py` on every Gmail card. A held recipient on a held topic or thread still gets the card and the Gmail mirror, with a bold HOLD banner at the top of the card naming the release condition. A hold never drops the card and never means no card. Topic terms never approve anything. Release only with an evidence link that meets the condition (`send_holds.py release --id ... --evidence ... --note ...`); release never sends, the next draft still needs the owner's Approve tap. Example: holding a sensitive document send until a prerequisite sign-off is logged by a pulse task (`automations/project-pulse`).

## Channel coverage: WhatsApp

WhatsApp drafts get the same gate as Slack and Teams. `request_approval.py --send-operation whatsapp_send` runs the dash scan, the YourProduct and YourCompany positioning checks, the prior-context sweep (`check_chat`) and the provenance judge before the card posts, then `wa_send_gated.py --validate-only`. WhatsApp is also a source in every prior-context sweep through `scripts/context_sources.d/whatsapp.py` (non-core: unreadable means a labeled warning). Skill: `x_System/Skills/utilities/api/whatsapp-api/SKILL.md`.
