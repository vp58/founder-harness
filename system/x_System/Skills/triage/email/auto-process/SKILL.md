---
name: auto-process
description: Autonomous inbox triage. Classifies every email, surfaces Important/Personal eyes-on in the brief without archiving, and auto-processes explicit low-risk sections only (brief + archive). Runs unattended at morning pulse and 6x/day at :15 (00/04/08/12/16/20) via launchd. Live mode with Gmail-label rollback.
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash
deps: [triage/email, triage, gmail-api, task-management, comms/outbound-consistency]
version: 2.3
last_updated: 2026-12-22
exportable: true
---

# Skill: Inbox Auto-Process

**Validate Before Presenting #rule #validation #task-presentation #triage #stale-items #p0:** Before presenting any task, update or item to the owner (open threads, action items, follow-ups, reply-needed lists), search the relevant systems (Slack, email, Linear, calendar, the vault and so on) to confirm it is still current and has not already been answered or resolved. Never present stale or already-handled items.

**Close on Decide, Hand-off or Park #rule #closure #open-items #triage #daily-brief #p0:** When the owner says an item is decided, handed off, or parked, close it immediately: tasks get `task_status: completed` and move to `Efforts/Tasks/Completed/`; non-task topics get `status: parked` and the Obsidian tag `parked`, plus a MEMORY.md `## Suppression:` entry. Briefs and triage must skip those items.

Autonomous variant of `triage/email/SKILL.md` for cron use. Bypasses the human approval gate ONLY for categories explicitly designated `auto`. Important and Personal classifications are written into the daily brief as eyes-on items but remain in Gmail inbox. Awaiting Signature / allowlist senders / first-touch senders / low-confidence classifications remain eyes-on in Gmail and are not archived by cron.

## THE THREE-WAY ROUTING RULE

Every email goes to exactly ONE of three destinations, and the same rule applies to
EVERY type with no exception (finance, tax, legal, real estate, receipts, investor,
customer, personal, security, shipping, everything). The inbox must end up holding
ONLY things the owner must action.

1. **NEEDS ACTION from the owner** (sign, pay, reply, decide, approve, a deadline /
   dispute / objection window) -> **STAYS IN THE INBOX** (eyes-on).
2. **Informational, worth VIEWING, no action** -> **BRIEF** (Notifications / FYI),
   removed from inbox. `side_effects: ["brief"]`.
3. **No-action DOCUMENT to FILE AWAY** -> **FILED to Drive + noted in the brief**,
   removed from inbox. `side_effects: ["file"]`.

There is NO finance / tax exception. Do not pin
finance/tax "auto-file to Drive" documents eyes-on: those rules
(`file_side_effect` on a compiled rule) now route to the Phase 2 judge like every
other document, and the judge applies the three-way rule. The safety is the judge's
CONSERVATIVE action test, not a blanket pin: any payment due / signature / deadline /
decision / dispute window keeps the item in the inbox, and in ANY doubt on a
finance/tax/legal action it fails closed to the inbox. The finance TRIPWIRE floor
(clear action-required finance -> inbox) stays; it is the action test at the floor,
not an exception. Genuinely unperformable side effects (create task, draft, forward,
Attio) still keep their email eyes-on. Per-item safety, failover, the golden-test
staged promotion guard, and the #errors alert all stay. Shadow mode stays deleted.

## P0 GOVERNANCE PRINCIPLE: the invariant is ONE universal negative, and it is structurally enforced

**The single invariant.** An email STAYS eyes-on in the inbox IF AND ONLY IF it carries an UNMET OBLIGATION the owner must PERSONALLY discharge (reply to a human waiting on them, sign, pay something they still owe, confirm/verify/dispute a SPECIFIC transaction, take a named SECURITY action, or personally lodge an action by a deadline). EVERY other email leaves, with NO exception for any category (finance, tax, legal, real estate, investing, receipts, security notices, product/service announcements new OR existing, price/terms/policy FYIs, digests, newsletters, cold outbound, past events) and NO exception for a brand-new sender or an un-enumerated no-action subtype. The deciding input is the OBLIGATION, never the sender identity, the domain, the category, or whether the subtype was seen before. Default outcome for a no-obligation email is LEAVE; KEEP is reachable only by a genuine obligation verdict or a hard Tier-A protection pin.

**Completed self-initiated actions are receipts, including person-to-person actions.**
When an automated message says an action is already complete (`you paid`, `you sent`,
`you added`, `you enabled`, `status: completed`) and asks for nothing further, it
leaves the inbox. This is true whether the counterparty, merchant, payee, account,
or provider is familiar or brand-new. Novelty alone creates no obligation. Standard
conditional remediation text (`if you do not recognize this`, `if this was not you`,
`you can dispute`) is hypothetical boilerplate, not a live fraud assertion. Keep only
when the message affirmatively reports a problem, asks the owner to verify or confirm the
specific action, says the action is pending or failed, or identifies an outstanding
deadline. This is a semantic rule for every sender and action type, never a sender or
payment-app allowlist.

This includes completed authentication-factor lifecycle changes such as adding or
removing a passkey, security key, authenticator, or MFA method. They are briefed and
removed from the inbox when the change is complete and the only remediation is
conditional on the owner not recognizing it. Keep the message eyes-on when enrollment is
pending, another actor is affirmatively named, a compromise is asserted, or the change
affects a password, recovery contact, authorized user, ownership, or beneficiary. The
brief preserves visibility without turning every completed security-setting receipt
into an inbox obligation. This is category-level behavior, never a provider rule.

It also includes completed commercial configuration changes: a subscription, plan,
service tier, billing cycle, seat count, or license count was updated, upgraded,
downgraded, renewed, or canceled. These are briefable receipts when complete, even if
the provider offers an optional dashboard-review link or conditional "if you did not
make this change" support path. Keep them eyes-on when a payment failed or remains
due, the change is pending or needs confirmation, service continuity requires action,
or another independent obligation exists. Do not create vendor-specific plan rules.

**Reconcile obligations across threads by chronology, not sender rules.** Automated
reminders often use a different Gmail thread from the human correspondence or portal
transaction that resolves them. Before keeping a machine reminder, search recent Sent
mail to the related organization. A later, topically related outbound response or
progress update supersedes only reminders that predate it, so those older reminders
leave the inbox and are briefed. A reminder arriving after the response is evaluated
fresh and may stay if it asserts the obligation is still open. An earlier response,
unrelated sent mail, or a question with no progress/completion statement never clears
the reminder. This is a universal temporal rule across tax, finance, legal, vendor,
customer, account, document, and future reminder systems. It never keys on a sender.

**Why this replaced the old design.** For months the "leave" decision was implemented as a finite, positive-match WHITELIST spread across three layers: the floor defaulted to KEEP and only archived on a positive hit against ~15 hardcoded sender/keyword tables; `phase2_tier()` was a GATEKEEPER that only forwarded an email to the judge when the floor's reason string was in a hand-maintained eligible-set; and the judge's own archive intents were an enumerated list of subtypes. So "leave" was opt-in per sender and per subtype, and every novel sender / phrasing / un-enumerated no-action subtype silently fell through to the KEEP default and piled up. Every past "fix" widened one of those lists, which is exactly why it regressed on the next unseen case. That enumerated allowlist WAS the sender/subtype whitelist the owner banned.

**The structural fix (do not undo it).**
- `phase2_tier()` eligibility is now simply **"NOT Tier-A"**: every non-pinned floor keep is handed to the obligation judge (Tier B/C). The enumerated eligible-reason allowlist is DELETED. `phase2_tier()` never returns None for a floor keep. See `run-auto-process.py`.
- The judge has ONE universal archive intent, `informational-broadcast-no-action`, that closes the whole no-action class by STRUCTURE (broadcast + no obligation), not by subtype. **All the other enumerated notification subtypes are EXEMPLARS OF this one intent, never the mechanism.** Future "this came back" feedback refines the SIGNAL DEFINITION of this one intent; it NEVER spawns a new per-subtype intent or a new sender rule.
- There are NO category keep-pins as the mechanism. Finance/tax/legal Tier-A markers are retained ONLY as genuine TRIPWIRES (a specific unmet action). A file-only tax/investment document, a settled receipt, a completed money-movement, a statement-ready notice, or an investing confirmation routes through the SAME judge as everything else.
- The KEEP-PATH GUARD (in `tests/test_named_regression.py`) asserts the ONLY terminal-keep floor path is a Tier-A pin (phase2_tier never routes a floor keep to None). A future change that re-adds a silent terminal-keep path (a new eligible-reason string, a category pin) fails the build.

**Start in preview: list what it would do and change nothing. Go live only when the owner says so. The owner can pause it at any time.** Any unset or invalid state defaults to preview/off until the owner explicitly enables live mode. Fail-closed is preserved but split: genuine per-email ACTION ambiguity fails closed to eyes-on (correct); an INFRA failure of the judge (timeout, non-JSON, model-unavailable, usage limit) is an incident that fails closed to keep AND re-judges on the next run (the inbox is the durable retry queue) AND fires a loud #errors alert on a failsafe storm; it is never mistaken for "ambiguous, keep". A HARD pre-flight gate runs the bidirectional regression contract before every live archive pass and suppresses archiving (keeping everything eyes-on, not off) if a protected email would be auto-archived or a no-action example would be terminally kept.

**Regression harness (the permanent contract).** `tests/fixtures/golden_regression_named.json` + `tests/test_named_regression.py` encode every type the owner named, in BOTH directions: NO-ACTION-MUST-LEAVE (announcements new/existing, price/terms/policy FYI, completed money-movements, investing confirmations, receipts, statements, notice-available, social digests, executed documents, cold outbound, and the two historically-missing classes: a product/feature announcement from a brand-NEW sender and a price/terms/privacy-policy change FYI) and ACTION-REQUIRED-MUST-STAY (live signature ask, wire-to-authorize, security reset-now, dispute-by-date, a human question, a consent needing a reply). The named MUST-LEAVE release-valve recall and the MUST-STAY protection recall must BOTH stay 1.0. This gate runs (a) as the runner pre-flight and (b) against a staged learned-store candidate with durable quarantine before activation, so no code change and no learned promotion ships unless every named example routes correctly in both directions. The deterministic gate verifies floor protection and judge routing; it does not certify a downstream model verdict.

## P0: A REPLY OWED TO A HUMAN HE KNOWS IS KEPT BEFORE ANY JUDGE

**Failure mode.** An explicit-ask test can incorrectly archive warm human replies
from established contacts. The inadequate test was "does the message
contain an explicit ask of the owner". A thank-you, a favour done, a yes, or a decline has no
ask in it, yet it still requires attention when the owner wrote first. Guard both
counter-pitch drafts and archiving across both classifier paths.


**Rule 1, deterministic keep gate (`scripts/reply_owed.py`).** A PERSON wrote the latest
non-draft message, the owner has not answered it, and they have a relationship with them
established by any one structural fact: they sent a message in the thread, they have EVER
written to that address (Sent search), or that address has RSVPd to a meeting with them
(Google Calendar Accepted / Declined / Tentative reply exists from it).
Then it stays in the inbox. "Person" is structural: no bulk or list headers, no
Auto-Submitted, no unattended-mailbox localpart on From or Sender, not their own address,
not a colleague on their own company domain. For the Sent and calendar facts the message
must also be addressed to them directly. No sender list, no topic lexicon.

It runs in THREE places, and the last one is the guarantee:
1. `shape_classifier._classify_disposition`, hard keep #3, BEFORE any judge sample, so no
   sample can call it a receipt or a cold pitch; the judge is never consulted.
2. `run-shape-triage.build_inputs` computes the facts (`latest_from_owner`,
   `met_on_calendar`; the calendar lookup is only paid for a human sender they have not
   written to, so it costs nothing on newsletters and receipts).
3. `run-auto-process.archive_with_guarantee`, the ONLY archive path on BOTH classifiers,
   runs `reply_owed_backstop` before the log, the brief line and the label write. A
   refusal is logged (`source: reply-owed-backstop`, `action: refused-archive`), briefed
   under Replies Awaiting You and recorded in `REPLY_OWED_REFUSALS` so the shape runner
   reports it as kept, not failed.

**Rule 2, reciprocity (judge prompt).** A thank-you after a call or interview, a favour
done, a yes, a soft yes, an answer to HIS question, a decline, or a friendly noncommittal
reaction from a person they know is a reply owed, never a "completed transaction",
"receipt" or "informational". Classify `human-request`, keep.

**Rule 3, never bucketed (`_known_human_never_bucketed`).** Once they have written to a human
sender (or had them on their calendar), a judge label of cold-pitch, transactional,
notification, security-fyi or bulk-list is re-shaped to `human-fyi` (Other FYI). This
covers the case the gate does not reach: their own message is the latest, so nothing is
owed right now, but the bucket is still wrong and a "cold-pitch" label would draft a
counter-pitch at someone they pitched. Disposition is untouched.

**Rule 4, the surface.** `Replies Awaiting You` is a KEPT section (like Legal & Contracts
(URGENT)), second in `SECTION_ORDER` after Suspected Phishing, mirrored in
`x_System/Assistant/scripts/reorder-daily-brief.py`, merged in place into the canonical
daily brief. The per-run report summary lists the same items first under "Replies
awaiting you".

**Rule 5, golden fixtures.** `tests/fixtures/golden_reply_owed.json` +
`tests/test_reply_owed.py`: representative relationship fixtures must be kept on
both paths with zero judge calls; a subscribed newsletter, a vendor notification, a
stranger cold pitch and its follow-up, a machine receipt, a calendar RSVP wearing a
human From, a thread where the owner wrote last, a colleague's internal note and a known
human's list mail must all still archive. Zero network. `scripts/reply_owed.py` is in the
learned-store snapshot `CODE_FILES` so the promotion gate can import the runner.

What did NOT change: every other archive rule, the judge's NOT-a-reason-to-keep list,
fail-closed behaviour, the live-only guarantee. A refusal here only ever keeps.

## P0: INNER CIRCLE AND FIVE ACTIONABLE CLASSES STAY

**Coverage.** Protect personal correspondence and actionable operational notices.


**Rule 1, inner circle (deterministic, `reply_owed.INNER_CIRCLE`).** Mail from a designated close contact,
at any of her addresses, never auto-files. `reply_owed.evaluate` fires for her as the
latest sender (shape path hard keep #3, no judge), and `reply_owed_backstop` in
`archive_with_guarantee` refuses any thread she wrote in on both paths. The one
deliberate person list in triage; it only ever keeps.

**Rule 2, judge prompt (`shape_classifier.PROMPT`).** Added to REASONS TO KEEP, by
structure, never by vendor: an admin deadline on a tool their company runs (change,
migrate, re-authorise before a date not yet passed); live logistics they must meet in
person (pickup, return, drop-off, check-in) until the date is behind them; a personal
invitation from a named host they have not answered, even through an RSVP platform; a
failure or breakage report about something they run. Mirror exception (e): a failed
build or deploy, an errored automation, a bounce of their own outbound mail, or a
sending-reputation, throttle or suspension warning is not a routine in-app mirror and
stays until it reports itself resolved.

Tests: `tests/test_reply_owed.py` inner-circle checks.

## P0: a PERIODIC STATEMENT OR INVOICE-POSTED NOTICE leaves

A recurring machine-sent notice that the statement, bill or invoice for the cycle has
been issued, posted or is now available is a RECORD, not a demand. It archives to
Payments & Billing even when it names a due date, names an amount, or sits behind a
portal login. The judge may not keep it by inventing "they still have to pay it", "the
minimum payment is due", or "they should confirm autopay covers it".

Only three signals flip it back to keep: a FAILED, declined or returned payment or a
past-due / overdue / suspended account; a request to supply or update a payment
method, authorise a one-off payment, or answer a dispute; or a one-off bill or renewal
from a party they have no standing recurring arrangement with, which lapses unless they
pays it themselves. Lives in the NOT-a-reason-to-keep list in shape_classifier.py.


## P0: identity follows the ORIGINATOR, not the RELAY

**The email.** `'the owner via Slack' via Example Group <group@company.example>`,
"the owner's message to you expires soon". A Slack notification redistributed by a
company Google Group. It sat in the inbox for four days across ~90 hourly runs.

**Three independent defects, all universal, none sender-specific.**

1. **Relay provenance.** A mailing list REWRITES `From:` to the list address, so
   third-party machine mail arrives wearing an internal `company.example` address, which is a
   `HUMAN_DOMAIN`. It was therefore granted "a real person wrote this" standing: the
   clutter detectors were skipped and `phase2_tier` narrowed the judge to Tier B. The
   true originator (`X-Original-Sender: person@example.com`, `Auto-Submitted:
   auto-generated`) was never consulted. **Fix:** `list_relay_origin_kind()` recovers the
   originator from `X-Original-Sender` / `X-Original-From` / `Sender` / `Reply-To` and
   classifies it `machine` or `human`; `relayed_identity_void()` voids a borrowed
   `HUMAN_DOMAIN` identity only when the origin is a MACHINE off that domain.
   **The nuance that makes it correct:** a colleague posting to the same group has an
   origin ON the human domain, so their relationship standing survives untouched.
2. **The same bug's mirror image** (found by the named-regression gate while fixing 1):
   list software also STAMPS the bulk corroborators (one-click unsubscribe, `List-Id`,
   `Precedence: list`) onto everything it redistributes, so a colleague posting a genuine
   question to an internal group looked exactly like a marketing blast and was silently
   auto-archived by `is_obvious_bulk_newsletter()` and the bare `rec.list_headers`
   newsletter signal. Those headers prove **redistribution, not broadcast**. Both paths
   now stand down when the relay origin is human.
3. **No channel-of-record concept.** The veto's `access` tripwire could not distinguish a
   real permission grant from a MIRROR of activity inside an app the owner already lives in,
   and read a Slack message-expiry nudge as a "workspace membership invitation". **Fix:**
   the universal `in-app-activity-mirror` intent in `rule-intents.md` plus an IN-APP
   ACTIVITY MIRROR clause in the veto's bulk rules. The principle: **an email mirroring an
   event inside an interactive system the owner already uses is not the system of record for
   that event; any obligation is discharged in the app, never by acting on the email.**
   Urgency/expiry/unread wording in a mirror describes the lifetime of in-app content, not
   a deadline on them. The access tripwire now requires a grant that would CHANGE theirs
   account permissions, which keeps a genuine "join the Stripe account" invite eyes-on.

Defined by STRUCTURE, so it covers Slack, Teams, Discord, Linear, Jira, Notion, and every
platform of this shape that does not exist yet. No vendor is named as a mechanism.

## P0: a KEEP verdict DECAYS; only an OK is terminal

**This is what made the misjudgement permanent, and it is category-agnostic.** The LLM
veto cached verdicts forever keyed on `(version, structure, message_id, content_hash)`.
A kept email's content never changes, so a KEEP was replayed from cache on every
subsequent run with no re-judgement. Proof it was a coin flip and not a signal: the
identical-shape sibling that arrived hours earlier drew `OK` and was archived, while this
one drew `KEEP` and was then re-served from cache ~90 consecutive times.

The two verdicts are not equally safe to freeze:

- **OK is terminal.** The email was archived; there is nothing to revisit. Cached forever.
- **KEEP is a DEFERRAL.** It expires after `VETO_KEEP_TTL_DAYS` (3). The email is then
  re-judged from scratch, and the re-judge is handed the age of the still-undischarged
  obligation as a PRIOR-RESCUE EVIDENCE block (a verified system fact, outside the
  untrusted email block) that asks one question: **is the obligation still live TODAY?**

This is the past-dated-event logic the deterministic floor already trusts, applied to the
veto's own claim. Nothing can be lost: a genuinely unmet obligation (an unsigned document,
money still owed, a future deadline) is re-affirmed and stays; only a claim whose sole pull
was urgency wording whose window has since passed is released. Every failure mode still
fails closed to KEEP, and an unparseable/missing timestamp leaves the cached KEEP standing.
Telemetry: `heartbeat.llm_veto_stats.keep_ttl_rejudged` / `keep_ttl_released`.

**Do not re-introduce a permanent KEEP.** A verdict that cannot be revisited turns any
single misjudgement, on any sender or class, into a permanent inbox resident.

## P0: the judge must always receive intent definitions

Found while adding the intent above. `phase2-intent-judge.py` had `MAX_INTENTS = 12000`
and `load_intents_text()` was a bare `txt[:MAX_INTENTS]` over the whole file.
`rule-intents.md` opens with an ~11,800-character prose preamble, so **the cap fell before
the very first `### intent:` heading**: for as long as the file has exceeded 12K characters,
the judge received the preamble and not one intent definition. Meanwhile that file's own
header promises "to add coverage for a new scenario, edit THIS file", and the governance
principle below names it as layer 1, the preferred home for every universal semantic rule.
The system kept working only because `SYSTEM_HEADER` separately inlines the core contract.

`load_intents_text()` now starts at the first intent grouping heading (dropping the
preamble, which `SYSTEM_HEADER` already restates) and delivers all 27 intents; overflow
drops WHOLE intents, stamps a visible marker into the prompt, and warns on stderr, so a
silent mid-sentence cut cannot recur. Judge cache bumped to v12 (every cached verdict was
produced against a policy the model never saw). Guarded by
`tests/test_relay_provenance_and_keep_decay.py`, which asserts the intent count actually
delivered. **When you add an intent, run that test: it is the only thing standing between
you and writing policy into a file nobody reads.**

## P0: THE SECOND AXIS. Obligation is not the only question; TRUST is the other one

**Threat pattern.** A credential lure can use generic document-sharing language ("You requested access
to your proposal", "VIEW MY DOCUMENTS") over a button pointing at a raw HTML file in an
Amazon S3 bucket, with the PandaDoc product footer copied underneath to make it look
like a document share, extensive padding, and a quoted
conversation pasted below as borrowed context. An automated summary may
repeat the attacker's framing as legitimate business.

**The cause, and why no previous fix could ever have caught it.** Every layer of this
pipeline asks exactly ONE question: *does this email carry an unmet obligation the owner
must personally discharge?* That is a question about EFFORT, and it implicitly trusts
the sender's account of itself. A credential lure answers it with a confident YES
("open your documents"), so it was routed exactly like legitimate work: pinned eyes-on,
briefed as a genuine proposal awaiting them. Meanwhile the routing table below has had a
`Phishing -> trash` row and `rules.md` defines a phishing rule,
so the deterministic pipeline must assign that section rather than
matching only emails ABOUT phishing (such as a vendor's
security alert), never a phish itself. It was dead policy, and the whole obligation
axis was structurally incapable of noticing.

**The fix: a second, orthogonal axis.**

```
obligation axis  ->  does this need work from the owner?      (every layer before this)
trust axis       ->  is this email what it claims to be?  (deception_signals.py)
```

- **Universal by construction.** `scripts/deception_signals.py` names no sender, no
  domain, no company and no document type. Every signal is a STRUCTURAL CONSISTENCY
  CHECK: an internal contradiction between what the email CLAIMS and what it
  STRUCTURALLY IS. Contradiction is what makes a thing a lie, so it generalises to
  every brand, host and sender that will ever exist. Signals: a named delivery
  platform whose links do not resolve to it; a CTA on anonymous file/site hosting or
  a shortener; no link on the sender's own domain; 1:1 prose delivered as a hidden
  Bcc blast with no mailing-list headers; a manufactured prior request; pretext
  padding above a borrowed quoted thread; Reply-To/Return-Path divergence; a bolted-on
  opaque reference token. The brand table is a CLAIM VOCABULARY (what the email says
  delivered it, vs where that would actually resolve), not an allow/block list.
- **A lure precondition gates everything.** Nothing scores unless the email's ask is
  "follow this link to a gated resource". Quarantine needs the lure AND either one
  high-precision structural divergence or an accumulation of weaker tells.
- **Authentication and reputation cannot clear a suspected lure.** A
  message can pass SPF, DKIM and DMARC even when sent from a
  compromised mailbox. A future "false-positive fix" adding
  `if dmarc == pass: return clean` would re-open this exact hole; the test suite
  asserts a fully-authenticated, established-relationship message still quarantines.
- **Runs at step 0 of `classify_record`, BEFORE the eyes-on allowlist**, because the
  allowlist and the personal/family branch are IDENTITY checks and identity is
  precisely what a compromised mailbox borrows. Trust is the one check a positive
  identity match cannot suppress.
- **Its only power is to QUARANTINE.** Like the LLM veto, its sole possible effect is
  the SAFE action: return the protected section `Suspected Phishing` with `auto=False`,
  which is a Tier-A pin. It cannot archive, trash, hide or reclassify anything. A false
  positive costs a warning line in the brief; a false negative is exactly the old
  behaviour. That asymmetry is why it is safe to run first and unconditionally.
- **It never trashes, despite `rules.md` saying phishing goes to trash.** Trash is a
  destructive, human-confirmed verdict; a heuristic only ever gets to say *suspected*.
  `rules.md` now splits CONFIRMED (human, trash) from SUSPECTED (machine, quarantine).
- **Hard-blocks every downstream automation.** The Tier-A pin keeps the obligation
  judge from ever seeing it (the judge would answer YES), and with it file-and-clear,
  attachment download, link following, task creation, drafting, forwarding and Attio
  enrichment.
- **The brief shows the EVIDENCE, never the snippet.** The snippet IS the lure, and
  repeating it is what made the email read as genuine work. The line reads
  "⚠️ DO NOT CLICK ... Why: claims delivery via pandadoc but no link resolves to
  pandadoc.com (goes to ...s3...amazonaws.com); ...".
- **Gate:** `tests/test_deception_signals.py`, run inside `preflight_safety_gate()`.
  Bidirectional: the reported lure and five novel disguises (unseen brand, unseen
  host, lookalike domain, shortener, BEC reply-path) must quarantine, and the
  legitimate mail that most resembles them (a real e-sign envelope, a real invoice, a
  real newsletter, a real human file share, a real bank statement) must stay clean.
  Two anti-regressions are asserted structurally: auth/reputation is not an
  exculpatory input, and no sender, domain or brand from the original report appears
  anywhere in the detector's logic.

## P0 GOVERNANCE PRINCIPLE: universal rules first, sender-specific is the absolute last resort

**Read this before writing ANY rule in response to email feedback.** When the owner gives feedback about how an email should have been handled, creating a sender-specific or domain-specific rule (adding one address / one domain / one vendor to a list) is the ABSOLUTE LAST RESORT, never the default.

The default and FIRST approach is ALWAYS to design a universal, higher-level, semantic rule that generalizes across every sender present and future, so the system NEVER accumulates one rule per sender. We do not want a billion rules, one for every bank, broker, SaaS tool, or newsletter. We want higher-level systems and thinking.

The required order of preference, most-general first:

1. **Semantic / intent rule.** Encode the GOAL in `rule-intents.md` so the Phase-2 judge generalizes it to any sender by meaning. This is almost always the right layer.
2. **Universal structural signal.** A vendor-agnostic term, header, or behavioral pattern (list-headers, no-reply localpart, a money-movement phrase, a completion signal) that applies to a whole CLASS of mail regardless of who sent it.
3. **Category floor.** A bounded, documented protection over a whole category (e.g. the finance eyes-on floor) that is fail-closed and does not fork routing per vendor.
4. **Sender/domain-specific rule (LAST RESORT ONLY).** Add a single sender or domain to a list ONLY when the case is so genuinely niche that, after exploring many general designs, there is provably no way a generic rule could work, AND you state in the rule comment exactly why no general rule was possible. If you cannot articulate why a universal rule is impossible, you have not finished designing the universal rule.

Never reach for step 4 because it is faster. A per-sender rule that could have been universal is a defect: it will silently fail for the next new bank/tool/sender and force yet another one-off rule. Before adding any sender/domain entry, you MUST have tried and ruled out steps 1 to 3 and be able to say why. The existing `FINANCE_PROTECT_DOMAINS` list is a grandfathered fail-closed floor (see "Finance floor" below); it is capped, not a pattern to extend. New coverage goes into universal terms and `rule-intents.md`, not new vendor entries.

### Finance floor: why the domain list is NOT a per-vendor routing rule

The `FINANCE_PROTECT_DOMAINS` list (your bank, tax office, payment processor, etc.) exists ONLY as a bounded fail-closed EYES-ON FLOOR: it guarantees mail from a known financial institution is never silently swept by the clutter detectors. It does NOT decide routing. The eyes-on-vs-Notifications decision is made 100% universally and semantically for every bank, listed or not: a finance match (by domain OR by universal `FINANCE_PROTECT_TERMS`) enters the finance block, a genuine TRIPWIRE (fraud/security, new payee/account change, failed/overdue/due payment, wire-to-authorize, tax doc, live signature) stays Tier A eyes-on, and everything else INFORMATIONAL is offered to the Phase-2 judge (Tier C) which routes no-action notices to Notifications. Bank of America is handled by the identical universal rules as a bank we have never seen. The list is not extended for new banks; universal terms + the semantic judge cover them. Do not grow this list without exhausting steps 1 to 3 above.

### The one action-required test: login/security and investment opportunities

Every email is decided by ONE universal, vendor-agnostic test, applied by the Phase-2 second pass to every class: **does it require the owner to reply or take an action (a reply to send, a link/button they must click to DO something, verify/secure/authorize)?** If NO, it is a NOTIFICATION: brief it and archive it out of the inbox. If YES, it stays eyes-on. This is meaning, not sender: a brand-new bank or a new investment platform they have never seen is handled by the same test, with zero new rules.

Two classes were explicitly folded into this test:

- **Login / security.** A routine "you signed in on a new device / new login / new sign-in" FYI has no required action, so it is a NOTIFICATION (routes to the brief Notifications section for ANY provider). The blanket "all new-device/login is a tripwire" behavior was LOOSENED: `SECURITY_INFO_TERMS` (new device / new sign-in / new login) with NO `SECURITY_ACTION_TERMS` present is demoted from tripwire to the informational path and offered to the judge, in BOTH the finance block and the structural-notification path. A genuine action-required alert (`SECURITY_ACTION_TERMS`: unauthorized/suspicious activity, fraud, verify-your-identity, secure/lock account, compromised, reset-password-now) still stays eyes-on. `SECURITY_ACTION_TERMS` is deliberately narrow: only phrases a routine new-device FYI would not contain, so conditional boilerplate ("if this wasn't you, contact us") does not pin a routine notice. The judge is fail-closed, so an ambiguous alert is kept.
- **Investment opportunities.** A deal invite / syndicate-SPV allocation / fundraise memo / deal-flow reminder (any VC/deal/syndicate) is optional, never a required action, so it is a NOTIFICATION and archives to Investing Opportunities. Kept simple: no per-sender rule; the universal `INVESTING_DIGEST_*` floor plus `rule-intents.md` cover every sender.

### Login/security is a THREE-way split: the ephemeral authentication challenge

The split above was two-way (ACTION alarm vs INFO new-device FYI) and had no concept of a **third** class: a **self-initiated, time-boxed authentication challenge**, i.e. the delivery of a short-lived single-use credential the owner caused themselves seconds earlier by logging in, signing up, or requesting a reset (a one-time passcode / 2FA / verification / security / login code, a magic or sign-in link, an email-verification or password-reset link).

That class says "verify your identity" as the **instruction for using the code**, which is verbatim `SECURITY_ACTION_TERMS`, so **every provider's OTP mail** hit the terminal Tier-A security pin, was never offered to the judge, and could never leave the inbox. Not one sender's bug: a structural hole under every sender, present and future. (Observed: a client-portal login verification code email.)

**The universal principle** (the same one already applied to meetings by `past-event-reference`): *an authentication challenge is action-required only inside its validity window; past it the obligation is structurally impossible to discharge, so it converts to a NOTIFICATION.* Shape plus clock, never a sender, so it covers every provider present and future with zero new rules.

- **Floor** (`run-auto-process.py`): `is_ephemeral_credential` (a strong credential-delivery phrase, or an identity-challenge phrase corroborated by a code artifact sitting next to a code cue word) + `credential_window_expired` + `demote_expired_credential` (applies the alarm vetoes). Wired at all three security chokepoints: the notification branch, the finance-protected branch, and `action_required_hold` via `_body_or_unread_hold`.
- **It never archives.** It only DEMOTES an expired challenge from the Tier-A pin onto the security-informational path, where the body-reading judge decides and fails closed to keep. Worst case is the pre-existing behavior.
- **Reads the FULL BODY, not just subject+snippet.** Gmail truncates `snippet` at ~200 chars; on a real OTP mail that cutoff discards both the code and the "use the code below" instruction. Detection reads subject + snippet + body; the alarm vetoes read the same full text, so a buried alarm still cancels the demotion.
- **Safety.** `CREDENTIAL_DEMOTION_VETO_TERMS` is exactly `SECURITY_ACTION_TERMS` MINUS the four bare identity-verification phrasings a legitimate OTP necessarily contains, plus affirmative someone-else-acted signals ("someone tried to sign in", "multiple failed attempts"), plus the hard-action and breach sets. So a challenge the owner did NOT initiate, or one carrying a real incident, still pins Tier A; an unknown timestamp fails closed; a code less than an hour old stays pinned and clears on the next scheduled run (6x/day cadence, so up to ~4h later); and "verify your identity" with no code at all is not this class.
- **Judge** (`phase2-intent-judge.py` `SYSTEM_HEADER`, `rule-intents.md` intent `expired-authentication-challenge`): the prompt clause is three-way and **veto-first** (do not treat bare "confirm your identity" as keep-forever). The runner passes the message's exact age (`describe_message_age`) rather than date-only context, and includes that age in the cache key so a code judged while live cannot pin a cached keep after it expires.
- **Gate**: `tests/test_expired_auth_challenge.py` (16 cases, both directions, the only suite that builds real MIME bodies so the snippet-truncation regression is caught) plus fixtures 60-65 / 121-125 in `golden_regression_named.json`. Both run in `preflight_safety_gate()`.
- **Live shape path enforcement.** The live path is `run-shape-triage.py` + `shape_classifier.py` (not `run-auto-process.py`), and it enforces the same one-hour credential-expiry rule. Never maintain a rule only on the legacy `run-auto-process.py` path.
  - **Enforce at the classifier, not at the query.** `run-shape-triage.py` computes the credential facts for every message from the CANONICAL `run-auto-process` predicates (`is_ephemeral_credential`, `CREDENTIAL_DEMOTION_VETO_TERMS`, `SECURITY_HARD_ACTION_TERMS`, `BREACH_INCIDENT_TERMS`, `CREDENTIAL_VALIDITY_MINUTES`, `_message_datetime`), so the window and the vocabulary keep exactly one home and the two paths cannot drift. They are handed to the judge as structural facts (`Shape.credential_delivery` / `credential_expired` / `credential_alarm` / `message_age`), never as a disposition.
  - **The prompt uses the one-hour window** and states that an expired code is a notification that must not be surfaced in a brief or a summary. Because this is the single chokepoint every surface reads from, the brief, the pulse and the per-run summary all inherit it; there is no per-surface filter to keep in sync.
  - **Where the line is drawn, explicitly.** DISPOSABLE once the hour is up: the delivery of a one-time passcode, verification or login or security code, magic sign-in link, 2FA challenge, email-verification or password-reset link. NEVER disposable, always eyes-on, no matter the age: a security alert, a new or unrecognised device sign-in, a sign-in from a new location, a password / email / phone change confirmation, an MFA method change, a breach or incident notice, or any code they did not ask for. Those are how an account takeover is discovered and they do not expire.
  - **Fails closed.** Unknown age, unparseable timestamp or any exception leaves the facts unknown, and unknown never archives. A fresh code inside the hour still surfaces, since they may be mid login.
  - **Gate**: `tests/test_shape_credential_window.py` (deterministic, no model call) guards both the facts and the prompt wording, including a check that "roughly the last day" can never come back.

### A completed self-service change is a RECEIPT, not an obligation

**The report.** A bank's "Payee Added in Online Banking" notice ("Payee: ExamplePayee
/ Date Added: a recent date / This payee has been added to your list of payees
... If you did not intend to add this payee, please contact us") must not stay eyes-on:
it is a routine confirmation of an action the owner initiated and should archive.

**The cause, and why it was universal.** `FINANCE_TRIPWIRE_TERMS` pins on the
PRESENCE of the strings "payee added" / "new payee" / "recipient added" / "account
details changed". Presence, not obligation. So EVERY provider's self-service change
receipt, present and future, was terminally Tier-A pinned by the very phrase that
describes the completed change, was never offered to the obligation judge, and could
never leave. Not one provider's bug: the same shape as the two holes already closed here
(a past meeting, a dead one-time code), where the phrase that NAMES the class was
mistaken for the obligation.

**The universal principle** (third instance of the one already applied by
`past-event-reference` and `expired-authentication-challenge`): *an obligation must be
OUTSTANDING and ACTUALLY ASKED FOR.* A notice that a change has ALREADY BEEN MADE,
with nothing left to approve, confirm, activate, sign, or pay, asks for nothing. It is
a RECEIPT, and a receipt is a NOTIFICATION.

**The safety line is drawn on the OBJECT of the change, never on the sender.**
- **WHO CAN ACCESS OR CONTROL the account** (password / passcode / PIN, MFA or
  authenticator, security question, username, the login email or phone, a recovery
  contact, an authorized user, a joint owner, a beneficiary) -> **stays eyes-on**.
  Such a change can lock the owner out or hand over control; the earlier password ruling stands. `is_access_vector_change` makes this a
  DETERMINISTIC pin for any provider, which it was not before: only a couple of these
  phrasings existed in `FINANCE_TRIPWIRE_TERMS`, so a novel provider's "your recovery
  phone was updated" or "an authorized user was added" had no floor protection at all.
  This half of the change is purely additive protection.
- **WHAT THE ACCOUNT IS CONFIGURED TO DO** (a payee / recipient / biller, a transfer
  destination or linked external account, autopay, a payment method, statement / alert
  / communication preferences, a nickname, a card control) -> a completed receipt is
  DEMOTED to the obligation judge. Money DESTINATIONS are deliberately in this half: a
  destination is not a disbursement, and the transfer that would move money trips its
  own guards (`PAYMENT_DUE_TERMS`, wire/authorize, fraud/dispute).

**The conditional footer is not an obligation, and this is what makes the rule
general.** Providers word it a dozen ways ("if you did not intend to add this payee",
"if you did not authorize this change", "if this was not you"). Vetoing on those
strings would have fixed one bank and reproduced the identical complaint at the
next bank, which is exactly the per-sender ratchet this system forbids. So the vetoes
run over `_contingency_stripped(assertive_only_text(...))`: an unfulfilled conditional
asserts nothing and cannot veto, while "We detected", "was added by an administrator",
"your account has been locked" still do. The PENDING check runs on the same stripped
text, because "if you did not AUTHORIZE THIS CHANGE" is the footer wearing the exact
words of a pending-approval demand.

**Fail closed, never silent.** `is_completed_change_receipt` NEVER archives: it only
rewrites a terminal Tier-A pin into `_CHANGE_RECEIPT_JUDGE_REASON` (no Tier-A marker),
and the body-reading judge fails closed to keep. Worst case is today's behavior. When
it does leave, it leaves as a BRIEFED notification into Payments & Billing or
Notifications, never Silent Archive, so an account change the owner did NOT make is still
put in front of them the same day. Wired at the same three chokepoints as every other
demotion (the notification branch, the finance-protected branch, `action_required_hold`
via `_body_or_unread_hold`).

**Judge + gates.** The hardcoded judge prompt carried the identical conflation ("ANY
COMPLETED credential/account change ... is a takeover signal, never an FYI"), so the
floor fix alone would have been inert end to end; it is now the same two-way split by
object, with the contingency named as boilerplate. `CACHE_VERSION` bumped to `v13`.
`rule-intents.md` intent `completed-account-change-receipt`. Gate:
fixtures 150-156 in
`golden_regression_named.json`; both run in `preflight_safety_gate()`. Three older
fixtures used a bare completed "a new payee was added to your account" as their
money-tripwire exemplar; their exemplars were narrowed to a third-party-actor / pending
payee so they still prove the hole they were written for.

### The `has_side_effect` negated-phrase rule

A compiled rule was force-pinned eyes-on whenever its prose contained an `UNSUPPORTED_RULE_ACTION_TERM` (e.g. "create a task"). The guard used a bare substring test, so a rule saying "**never** create a task for them" (the deal-flow newsletter rules) matched "create a task" inside the NEGATION and was pinned eyes-on on every run, silently overriding its own archive routing and keeping investment/deal-flow mail stuck in the inbox. Fixed with `has_affirmative_side_effect`: a side effect only counts when the action phrase is an AFFIRMATIVE directive (no negation word within a 60-char, word-boundary-matched window before it). This clears the 2 deal-flow false positives and preserves the genuine side-effect rules (superhuman "create a vault task", tax "file to drive", compliance "forward to"), which use affirmative phrasing. Purely subtractive: it can only remove false positives, never weaken a real side effect. Verified by `tests/test_phase2_intent.py`.

## Architecture (v2)

### Cross-message lifecycle reconciliation

An obligation is a state, not a permanent property of the email that first announced
it. Before judging a real account, workspace, organization, project, repository, or
permission invitation, the runner searches All Mail for a newer message from the
same registrable service domain and reads each candidate in full. The invitation is
superseded and routed to Notifications only when that later message affirmatively
confirms completion, such as account activated, registration complete, invitation
accepted, access active, or a welcome message establishing that the requested account
state now exists. A newer completed operational receipt can also prove the transition,
such as a resource, credential, payment, subscription, deployment, or integration
successfully created inside the account, but only when the invitation and receipt share
a meaningful non-generic account, project, or organization identity token.

This is a universal state-transition rule. It never keys on a named sender or vendor.
Age alone, a same-domain message alone, a reminder, generic product update, event or
webinar invitation, marketing invitation, or ambiguous welcome copy is insufficient.
Operational activity for a different account on the same platform is also insufficient.
Missing or unreadable evidence fails closed to the ordinary obligation judge. The
permanent bidirectional gate is `tests/test_lifecycle_reconciliation.py`, and it runs
inside the live preflight safety gate.

### Sequential obligations: not-yet is not now

A workflow notice that announces a future obligation is informational when it
explicitly says the owner's precondition has not occurred, for example, another signer
must act first, there is nothing to do yet, and the system will send a new message
when it becomes their turn. Generic future-purpose language such as `review and sign`
does not override that explicit state. The process-start notice routes to
Notifications. A later turn-specific request is a new current obligation and stays
eyes-on. A later all-parties-complete receipt closes the workflow.

This rule is based on present obligation state, not an e-sign vendor, document type,
sender, or signer. Signature-platform identity alone never proves that a signature is
currently owed. The runner reads the full body because the deferral commonly appears
after Gmail's snippet cutoff. The permanent bidirectional gate is
`tests/test_deferred_signature_obligation.py`, and it runs inside live preflight.

### Cross-system obligation state

When an email mirrors an invitation or obligation owned by an interactive system,
the email is not authoritative about whether the obligation is still open. Before
keeping a supported connection invitation eyes-on, query the owning system and verify
the relationship state at the asset. Archive to Notifications only when the source
system proves acceptance or subsequent two-way activity with the same identified
person. Missing access, ambiguous identity, one-sided activity, or an API error fails
closed to the normal inbox path.

The policy is universal and provider-neutral. API mechanics live in adapters behind
`scripts/external_obligation_state.py`; they are not sender rules. The first adapter
handles Slack Connect by enumerating externally shared direct-message conversations,
matching the invited person's identity, and reading full DM history for Slack's native
acceptance event or two-way activity. Other interactive platforms add adapters to the
same interface. The network-free bidirectional gate is
`tests/test_external_obligation_state.py`, and it runs inside live preflight.

The classifier was rebuilt to a deterministic, test-gated design after an audit found a fuzzy word-overlap matcher silently misfiling ~58 of 97 inbox emails. The agreed expert-panel architecture:

1. **Pure, I/O-free classifier.** `classify_record(record, compiled_rules, allowlist)` takes one frozen feature `Record` and returns `(section, reason, auto)`. It makes ZERO network calls, reads no clock, and cannot be flipped by a rate-limit or 401. All enrichment (the single `is_first_touch` fact, and `owner_participated` from thread messages) is pre-fetched into the record at the I/O boundary (`build_record`).
2. **Exact matching only.** `rules.md` COMPILES into exact-email and registrable-domain tables (`compile_rules`). Matching is exact email OR registrable domain (public-suffix aware via `registrable_domain`), most-specific key wins. There is NO fuzzy token overlap, no length floor, no reverse-walk. Generic free-mail domains (gmail.com, etc.) and bare public suffixes (.com, .com.au) are never domain keys; those senders match only by exact address. Content-based rules with no concrete sender key (podcast invitations, tax-content topics, "clearly from/about a named person") are deliberately NOT compiled so they can never over-match.
3. **Hardwired safe default.** Any sender not positively matched and not structurally junk returns `(Important, keep_in_inbox)`. Unknown always lands in the inbox by construction.
4. **Single safety gate.** A thread auto-archives ONLY if it positively matched an archive-eligible bucket. Any exception, fetch failure, or degraded run keeps the item in the inbox; nothing ever global-flips to Important.
5. **Circuit breaker.** If `is_first_touch` enrichment fails persistently (3+ times, e.g. auth/rate limit), the archive phase aborts for the rest of the run. Nothing moves. Status = anomaly, alert to #errors.
6. **Date logic.** `parse_date` makes past-dated events/appointments a real predicate: a past appointment silent-archives instead of sitting eyes-on forever.
7. **Telemetry + drift.** Each run records per-bucket counts, per-rule hit rates, and compares the auto ratio + Important ratio against a rolling baseline kept in `_state.json.auto_process_baseline`. Out-of-band runs set heartbeat status=anomaly and alert #errors.
8. **Frozen fixture test gate.** `tests/test_classifier.py` runs the classifier against `tests/fixtures/golden_inbox_2026-06-20.json` (hand-verified regression cases). HARD INVARIANT: any fixture whose expected section is Important/Personal/Awaiting Signature MUST classify `auto=False`. Run it before shipping any change to the classifier OR `rules.md`:

```bash
python3 x_System/Skills/triage/email/auto-process/tests/test_classifier.py
```

The six historical defects are eliminated by construction: D1 fuzzy "mail" match (deleted), D2 unsupported-side-effect-forces-Important (a matched archive rule now archives; genuine side-effect rules like Drive-filing route eyes-on instead of half-executing), D3 first-touch flip overriding a notification (first-touch can only route an unknown sender, never override a positive match), D4 fail-unsafe 401 (classifier is I/O-free; enrichment failure aborts archive, never flips), D5 no date logic (parse_date added), D6 zero tests (golden fixtures + invariant gate).

### Recurring-clutter auto-archive policy

The v2 rewrite was so conservative it only auto-archived obvious clutter and parked ~170 threads in the Important safe-default, so the inbox never got clean of recurring junk. The classifier now CONFIDENTLY auto-archives the recurring clutter classes so every scheduled run keeps the inbox clean going forward:

- **Auto-archive (clutter):** Investing-Digest (syndicate/VC fundraise blasts), Tool-Notice (SaaS machine notifications, AI meeting-notes, trials, LinkedIn lead blasts, daily digests), Shipping (USPS Informed Delivery, carriers, Narvar), Promo (marketing phrasing), and a broadened Cold-Outbound (first-touch cold sales). Detectors live in `classify_record` after every protection layer, routing to existing `AUTO_SECTIONS` (`Investing Opportunities`, `Notifications`, `Shipping & Deliveries`, `Silent Archive`). Constants: `INVESTING_DIGEST_*`, `TOOL_NOTICE_*`, `SHIPPING_*`, `PROMO_TERMS`, `COLD_OUTBOUND_PHRASES_EXTRA`.
- **Protected, NEVER auto-archived:** Real human threads, Personal-Action, Awaiting Signature, and **Finance-Notice** (bank/broker/card/tax: statements, fraud alerts, tax docs). Finance is matched FIRST (`FINANCE_PROTECT_DOMAINS` / `FINANCE_PROTECT_TERMS`) only to KEEP it eyes-on. Precision over recall on all protected classes.
- **Relationship guard (the key safety):** the clutter detectors are SKIPPED entirely when the sender is on a real-person `HUMAN_DOMAIN` (company.example, the owner's professional advisers) OR the owner has participated in the thread (`owner_participated`). A genuine relationship is never clutter, even if a reply contains a clutter keyword. This is what keeps the golden invariant at important-recall 1.0.

This policy is enforced by the same single safety gate, circuit breaker, and golden fixture test. The test stays green (important-recall 1.0, archive precision 1.0) WITH these rules, which is the proof they never archive a protected sender.

- **Signature/security carve-out:** a no-reply / notification sender (e-signature, cap-table, or account-security senders) whose body carries signature-request, board-consent, stock-option-grant, or account-security-alert phrasing is held eyes-on (Important), NOT auto-archived as a routine notification. Without this, the structural-notification branch runs before the important-keyword check and would archive a signature request or security alert. The carve-out only ever moves an item from archive to the inbox, so it cannot cause a false archive; the golden test stays green.

### Learning loop from your own archives (Phase 2)

The learning loop nominates repeat machine/bulk senders from archived mailbox state. Excluding `triage/auto-processed` avoids learning directly from labeled automation output, but does not prove who archived a thread or why. Archive and rescue observations carry `signal_trust: inferred_mailbox_observation`; they are not explicit corrections or approval and must not become general skill instructions.

- **Script:** `scripts/learn-from-archives.py`. `--scan` uses `-in:inbox -in:sent -in:trash -in:spam -label:triage/auto-processed newer_than:60d` and counts eligible senders. It is read-only on Gmail. Sent/inbox observations retain the conservative rescue policy without claiming the action occurred after promotion or was performed by the owner.
- **Store:** `x_System/Assistant/triage/learned-senders.json` with `archive`, `proposed`, `demoted` and durable `gate_blocked` quarantine. Existing entries retain their prior policy and are labeled `legacy_unverified` by the loader; this update does not retroactively certify them. New active entries carry their validation binding. Only explicit human promotion may reactivate a quarantined key.
- **Propose, do not silently apply.** A sender archived `PROPOSE_THRESHOLD` (2) times becomes a `proposed` entry. It only goes active via an explicit `--promote <key>` (one-tap approval) or `--auto-promote` (opt-in; activates at `PROMOTE_THRESHOLD`, 3). `--demote <key>` un-learns it (symmetric, reversible).
- **NEVER learns a human/financial sender.** `protected_sender()` rejects any sender that is on a `HUMAN_DOMAIN`, a free-mail domain (a real person), a `FINANCE_PROTECT` domain, an eyes-on allowlist / rules.md keep sender, or one you ever replied to (`owner_participated`). Only no-reply / list-header / machine-localpart senders are ever eligible.
- **Where it acts in the classifier:** step 11b, AFTER finance protection returned and AFTER the relationship guard, gated again on `not has_relationship`. A learned entry can never override a protected sender, which is why the golden test stays green with the store wired in.
- **Test before activation:** `scripts/learned_store.py` freezes candidate bytes, rules, the eyes-on state projection, classifier code and both fixture suites in a private attempt directory under the existing system temporary directory. Both reviewed deterministic gates run through an explicit snapshot adapter with fixed clocks, an explicit empty synthetic signature-ledger context, required nonzero case counts and production-loader hash proof. Missing, malformed, failed or timed-out evidence never passes. Snapshots are removed after the attempt; only hashes, counts and results enter the store. The Python API guard rejects external operations and reads outside the snapshot/runtime libraries. It is not an OS sandbox and must never execute correction-supplied code.
- **One versioned writer contract:** scan, promotion, demotion and quarantine use a short shared lock and compare-and-swap revision. Successful promotion rechecks dependency hashes and uses a unique temporary file, fsync and atomic replacement. A changed store or dependency requires reload and retest; a failed candidate is quarantined without first becoming active. Concurrent changes are never overwritten by stale rollback.
- **Consumer binding:** the loader checks current dependency hashes. At classification, new entries must also match the actual compiled rules, eyes-on set and loaded classifier fingerprint. A captured mapping cannot be combined with changed in-memory policy. A running consumer may finish using its exact validated immutable inputs after source files change; a fresh loader rejects the stale binding. Legacy entries retain their existing policy without being upgraded to verified evidence.

Offline regression: `python3 -B x_System/Skills/triage/email/auto-process/tests/test_learned_store.py`. It uses fabricated stores and transports in private temporary directories. Implementation verification never scans Gmail, changes the live learned store, invokes a model, or triggers a scheduled job. Future natural production uses remain separate evidence.

### Daily at-the-asset summary (Phase 3)

After every run the runner posts a human "reviewed N, archived M (by category), kept K eyes-on, here is what stayed and why" summary to the owner's channel (the triage asset), so you SEE it working without opening Gmail. Built by `build_run_summary()`; the per-bucket archive counts and the grouped keep-reasons are also written to the heartbeat (`archive_by_section`, `kept_by_reason`) for audit. Use `--print-summary` to print it to stdout for verification.

**Standing thread update:** every triage run ALSO posts a SHORT update to a designated Discord thread (the "Morning pulse + inbox triage" thread): line 1 = what was processed (2 sentences: volume reviewed/archived/eyes-on, then the notable outcome), line 2 = what NEW mail arrived since the previous run (count plus up to 5 named sender/subject pairs, deduped, computed from message `internalDate` vs the state key `auto_process_last_run`; the first tracked run posts a baseline note instead). Built by `build_thread_summary()` and posted by `post_thread_summary()` at the end of `run()`, so both scheduled (cron, morning pulse) and manual invocations of the runner hit it. The post is best-effort and NON-FATAL: a Discord failure never breaks or blocks triage. Manual/LLM-driven triage runs that do not go through the runner must post the same short update to that thread themselves. PER-RUN IDEMPOTENCY: only this thread update fires every run; the FULL at-the-asset summary post to #daily-brief is throttled to a ~4-hour cadence (state key `auto_process_last_brief_summary_post`), and the daily brief FILE still merges its sections in place every run (one canonical doc per date, never appended addendum runs). #errors alerts are never throttled.

**Per-run summary from the shape runner:** the scheduled job (`run-shape-triage.py`) uses its own `build_run_summary()` / `post_run_summary()` (separate from `post_thread_summary()` in `run-auto-process.py`) and posts a plain-English paragraph to the standing Discord thread at the end of EVERY run, including quiet ones ("Nothing needed your attention") and aborted ones. No jargon, no counter dumps, and no message ids, thread ids, account keys, file names, paths, ISO dates or raw error strings: dates read like "Monday 8 September at 11:25 AM" and error detail is referred to the errors channel rather than pasted. Best-effort and non-fatal: a Discord failure never breaks triage. Failures also go to the owner's channel. Do not remove or gate this post.

**Per-run summary layout:** the summary is never one paragraph. `build_run_summary()` in `run-shape-triage.py` emits a bold headline line (when and which inboxes), a blank line, one labelled line per number (Read, Filed away, Left in your inbox, Reply drafts written), then a "Needs your eyes" list with one item per line, then any problem line, or "Nothing needed your attention." No paragraph over 3 sentences, no sentence-joining of counters. Any manual or LLM-driven run posting to the thread uses the same layout. Same rule for the #daily-brief at-the-asset summary.

### Additive-safety LLM veto (Phase 4)

The deterministic floor is the sole decider of archive-eligibility. On top of it sits an **additive-safety per-email LLM veto** wired in as a second key: it is shown ONLY emails the floor already wants to archive, it can only ever vote KEEP or OK, and it FAILS CLOSED (any error/timeout/non-JSON/prompt-injection = KEEP). No LLM failure can lose mail, because the veto's only power is to move an email FROM the archive list back TO the inbox.

- **Combine rule (the heart):** `archive = floor_says_archive AND (not borderline OR veto_says_OK)`; equivalently `keep = (not floor_archive) OR (borderline AND veto_objects)`. AND-gate on the dangerous action (archive), OR-gate on the safe action (keep). Two keys must both turn for an archive; either alone keeps. The veto never sees the kept pile, so it can never turn a keep into an archive.
- **Borderline-only scope.** The veto runs ONLY on the floor's heuristic (borderline) archive candidates, never on high-confidence matches or protected mail. Borderline = the floor's `reason` starts with one of: cold-outbound, past-dated, tool/machine notification, promotional/marketing content, investing digest, shipping/delivery notice, learned sender (`BORDERLINE_REASON_PREFIXES` / `is_borderline_archive()` in `run-auto-process.py`). High-confidence archives (`rules.md auto:`, `structural notification sender`, `newsletter / list-header signal`, `marketing/promo sender`) bypass the LLM. Protected/eyes-on mail is never `auto`, so it never reaches the veto at all.
- **Script:** `scripts/llm-veto.py`. Given one archive-candidate's from/subject/body + the floor reason, it returns `{objects, verdict, reason, source}`. `objects=False` (OK, allow archive) is returned ONLY when the model explicitly and parseably answers `{"verdict":"OK"}`; every other outcome (error, timeout, empty, non-JSON, non-OK verdict, raised exception, prompt injection) returns `objects=True` (KEEP). Verdicts are cached per `(message_id, content_hash)` in `llm-veto-cache.json` so re-runs are stable and tokens are not re-spent. The veto is read-only and text-only; it has no tools and can never archive.
- **Model (no model change):** the veto reuses the EXACT default codex model the launch agents already use. Like `scripts/agents/codex.sh`, it invokes `codex exec` with **no `--model` flag**, so the model resolves from `~/.codex/config.toml` (`model = "gpt-5.5"`, reasoning effort high) under ChatGPT/subscription auth (`OPENAI_API_KEY` is unset via `env -u`). The only difference from the launch-agent invocation is `--sandbox read-only` (strictly safer, since the veto never writes). No new model, API key, or model config is introduced anywhere.
- **Prompt-injection resistance is structural, not prompt-based.** The email body is wrapped in an UNTRUSTED block and the system prompt says it is data, but the real guarantee is that the veto's only possible effect is KEEP vs OK, and KEEP is the safe action. An injected email that begs to be archived can at most produce OK, which merely lets the floor's EXISTING archive of THAT SAME email stand; it can never archive a different email and is never shown a protected one. Worst case an injection fails to rescue itself.

**Mode: SHADOW FIRST.** The veto mode is independent of `auto_process_mode` and lives in `_state.json -> auto_process_llm_veto` (or `--llm-veto off|shadow|live`). Default is **`shadow`**: the veto runs on borderline candidates and LOGS what it WOULD rescue to `x_System/Assistant/triage/llm-veto-shadow.log` (one JSONL line per candidate: floor section/reason, verdict, would_change_live), WITHOUT altering the live archive decision. The daily summary shows a "LLM veto (SHADOW, not applied): would rescue N of M" line. Review the shadow log, then promote:

```bash
# Review what the veto WOULD have rescued (read-only, shadow):
cat x_System/Assistant/triage/llm-veto-shadow.log | python3 -m json.tool 2>/dev/null || cat x_System/Assistant/triage/llm-veto-shadow.log

# Promote shadow -> live (the veto now actually rescues borderline archives):
jq '.auto_process_llm_veto = "live"' x_System/Assistant/triage/_state.json > /tmp/s.json && mv /tmp/s.json x_System/Assistant/triage/_state.json
# Or per-run without persisting: run-auto-process.py --llm-veto live
```

In `live` mode a KEEP verdict moves the email back to the inbox (`kept_by_reason` records "LLM veto rescued (...)"). Everything stays reversible (the floor still applies the dated rollback label before any archive) and the golden test stays the gate. Telemetry: `heartbeat.llm_veto_mode` + `heartbeat.llm_veto_stats` (borderline_seen, would_rescue, rescued_live, verdict_KEEP/OK, failsafe).

**Symmetric LLM-adjudicated archive of the unknown pile.** The veto above only RESCUES floor-archives back to the inbox; on its own it cannot clear the long tail, because the floor's hardwired safe default keeps every unrecognised sender (cold sales on plain `.com` domains, slipped machine notifications, promos the static lists do not name yet) in the inbox. The symmetric pass closes this: when the floor falls through to its safe default (`is_unknown_safe_default()` -> reason contains "safe default"/"low-confidence") AND the LLM layer is `live`, the SAME fail-closed judge is asked whether this unknown thread is genuinely archivable clutter. Only an explicit `{"verdict":"OK"}` archives it (to `Other FYI`, under the dated rollback label); any KEEP/error/timeout/non-JSON keeps it (fail-closed). This runs ONLY on the unknown-safe-default pile, which every protection layer (allowlist, personal/family, explicit rules, finance-protect, relationship guard, important keywords) already declined to claim, so a matched/protected/human/finance email never reaches it. Net: the deterministic floor stays the source of truth for everything important; the LLM both rescues borderline archives AND clears the unknown clutter, giving the hybrid real recall without sacrificing the never-lose-an-important-email guarantee. In `shadow` it only LOGS what it would archive (shadow log line carries `"pass":"unknown-archive"`). Telemetry: `unknown_seen`, `unknown_verdict_OK/KEEP`, `unknown_would_archive`, `unknown_archived_live`, `unknown_failsafe`. When enabled by the owner (`_state.json -> auto_process_llm_veto = "live"`; stays in `shadow` until turned on), scheduled runs (cron + morning pulse) run the full hybrid.

**Adversarial test gate:** `tests/test_llm_veto.py` proves the fail-safe properties deterministically (no live model call): every failure mode -> KEEP, prompt-injection cannot lose mail, borderline-only scope, the combine-rule math, and that the veto can never originate an archive. Run it alongside the golden test before shipping any veto change:

```bash
python3 x_System/Skills/triage/email/auto-process/tests/test_llm_veto.py
```

### File-and-clear documents (general auto-file rule, Phase 5)

The owner's rule: any email whose ONLY needed action is to FILE a document for the
record must be filed to Google Drive and cleared from the inbox, every cycle, for
ANY document type / property / entity / scenario, including new ones, never a
hardcoded real-estate or tax list. A document that only needs filing should not sit
in the inbox.

- **Decision (generalized, judge-driven, not hardcoded):** the Phase 2 intent judge
  (`rule-intents.md` intent `document-file-and-clear`) classifies an email as a
  no-action document to file and returns `disposition=archive, side_effects=["file"]`
  at high confidence, plus `file_category` (a general category: Tax, Legal, Property,
  Insurance, Financial, Contracts, Receipts, Government, Investment) and `file_entity`
  (the specific property/company/fund/account/person; empty if none). Because the
  judge decides by intent, a brand-new document type or a new property is handled
  with no rule edit. The judge runs through `agent_failover.py`, so it keeps working
  (on Claude) even when Codex is rate-limited.
- **Action (executor `scripts/file_and_clear.py`):** downloads every attachment via
  the Gmail API and best-effort follows direct document links (headless), resolves
  or creates the Drive folder `Documents / <file_category> / <file_entity>` (reusing
  an existing folder, creating a sensibly named one for a new type/property, NEVER
  dumping at Drive root), uploads each doc with a descriptive filename, VERIFIES each
  upload (real fileId + `webViewLink`), writes an FYI line to that day's Morning Brief
  (section `Auto-Filed Documents`, merged in place through `archive_with_guarantee`
  so the brief+log P0 invariant holds), then archives the email. It never deletes
  mail, never changes Drive sharing, never forwards. Multi-account (personal + work).
- **Notice-available -> brief, not file:**
  a login-gated "your X is now available / ready to view" alert
  with nothing attached and no downloadable document (a bank's "your account
  notices are now available", "your statement is ready to view", a wire-transfer
  advice where money already moved) has NOTHING to file. The judge routes it to
  `disposition=archive, side_effects=["brief"], bucket Notifications` (verified live: such a wire-advice notice returns exactly that). It still obeys the action test:
  a notice that genuinely needs an action stays `keep` (verified live: an
  action-required wire-approval notice returns `keep`). DEFENSE IN DEPTH: even if the
  judge routes such a notice to `["file"]`, the executor returns the structured
  `no_document` flag and the runner (`notice_falls_back_to_brief`) falls it back to
  the brief Notifications lane and clears the inbox. This is scoped STRICTLY to
  "nothing to file"; a real document that fails to upload/verify still fails closed
  to eyes-on (guardrail below untouched for genuine documents).
- **Fail closed (guardrails):** if the document ALSO needs an action from the owner (they
  must sign, pay, reply, or personally meet a deadline) the judge returns `keep`
  (verified: an awaiting-signature agreement judged `keep, side_effects=["sign"]`).
  If a REAL document was captured but ANY upload cannot be verified, the executor
  returns `ok=False` (no `no_document` flag) and the email stays in the inbox (the
  source is never archived without a verified filed copy). Every auto-file is briefed,
  so nothing is invisible.
- **Mode: live-only once enabled by the owner (no shadow or dry-run mode).**
  Keep auto-filing off until the owner turns it on; once enabled, it runs live only, with no rollback path.
  No shadow or dry-run mode exists in the code: there is no
  `auto_process_mode`, no `--dry-run`/`--llm-veto`/`--phase2`/`--file-and-clear`
  flag, no `mode == "shadow"` branch, and no `dry_run` plumbing anywhere in
  `run-auto-process.py`. The deterministic floor, the additive-safety veto, the
  Phase 2 intent judge, and the file-and-clear executor ALWAYS run live. There is
  deliberately NO state key, CLI flag, or code branch a future reader could flip to
  turn triage off, shadow it, or pause it. Do NOT re-introduce any of them. The
  per-email fail-closed guardrails (ambiguous / needs-their-action mail stays in the
  inbox; nothing archived without a verified filed copy; finance protection) are
  correctness protections, NOT an off switch, and stay in force. The Codex->Claude
  failover and the #errors alert also stay (they keep it running and visible).
  `run-cron.sh` was also fixed so its all-agents-rate-limited "skip run" bail no
  longer applies to the deterministic triage EXEC job (a rate-limit cannot turn
  triage off).

- **Runs every cycle:** the file-and-clear branch is inside the Phase 2 gate of
  `run-auto-process.py`, which runs on the scheduled inbox-triage cron (several times a day) and in the morning pulse, so it fires live on
  every triage run.
- **Telemetry:** `heartbeat.llm_veto_stats` keys `phase2_fac_seen`,
  `phase2_fac_filed_live`, `phase2_fac_held` (fail-closed keeps).

### P0: a rule's DERIVED SECTION may never pin an email eyes-on

**Failure mode.** A recurring statement with
PDFs attached and no outstanding obligation can remain in the inbox instead of being filed to
Drive and briefed.

**The cause, and why it was universal.** `section_from_rule_action()` infers a
brief BUCKET by scanning a rules.md rule's WHOLE prose (title + condition + action
+ rule + notes) for bare substrings. The tax-documents rule contains the word
"personal" several times, in its Drive destination (`Personal Finance > Tax`) and in an example ("a completed personal tax return"), so its derived section
was `Personal`. `Personal` is in `PROTECTED_SECTIONS`, whose branch returns the
floor reason `rules.md eyes-on bucket: ...`, which carries the Tier-A marker
`rules.md eyes-on`, so `phase2_tier()` pinned the email TERMINALLY eyes-on and the
obligation judge never saw it. The rule whose own Action reads "file to Google
Drive tax folder + brief + archive" and whose Confirmation reads `auto` therefore
produced the exact OPPOSITE outcome, for every statement / K-1 / activity statement
/ investment document it matched, from any sender, forever. It also made the
`file_side_effect` judge route DEAD CODE, because the section branch ran
first.

**The fix (structural, do not undo).** Section is PRESENTATION; the rule's own
DIRECTIVE is the obligation. A rules.md match may pin eyes-on ONLY via the rule's
own directive: an explicit `always-ask`/`soft-confirm`, or a side effect this
runner genuinely cannot perform (task/draft/forward/Attio). A rule marked `auto`,
or one carrying a document-FILING directive, expresses a LEAVE intent and is handed
to the obligation judge, which applies the action test by meaning and fails closed
to keep. The reason string `rules.md auto non-archive section` and its Tier-A
marker are deleted. Enforced by `tests/test_rule_pin_guard.py`, which fails the
build if any `auto`/file rule can produce a terminal Tier-A pin. Explicit
protections that run BEFORE rule matching (`auto_process_allowlist_eyes_on`,
personal/family domains) are deliberate and remain terminal by design.

### Eyes-on allowlist hygiene: a pin may never silently disable a rule

`auto_process_allowlist_eyes_on` pins a sender BEFORE any rule is matched, and the
pin is terminal (Tier A), so the obligation judge never sees the email. That is
correct for a person the owner deliberately wants to lay eyes on, and a silent trap for
anything else. The list held exactly three entries, and all three were senders of
the very statement documents the file-and-clear rule exists to file and clear,
so the rule was dead for them and their statements accumulated in the inbox looking
like a deliberate decision. The owner did not remember adding any of them, and the list
is now EMPTY (prior contents preserved in `_state.json` under
`auto_process_allowlist_eyes_on_removed_2026_08_15`).

Deleting three strings would fix today and not the class, so the contradiction is
made impossible to be silent. `allowlist_hygiene()` reports, on every run, any
entry that (a) collides with a rule whose directive is auto-archive or file, or (b)
has no reason recorded in the new `auto_process_allowlist_eyes_on_notes` map. The
findings go into `heartbeat.allowlist_findings` and, for a rule collision, into a
loud the owner's channel post. It is REPORT-ONLY and never edits the allowlist or changes any
routing decision: the allowlist is the owner's explicit instrument, and the system's job
is to make what it is doing visible rather than to overrule them. Gate:
`tests/test_allowlist_hygiene.py`. When adding an entry, add a matching note.

### Structure-aware Drive filing

The same report asked for the document to be "filed away correctly in Google
Drive". It was not: `file_and_clear.py` filed EVERY document into a self-invented
`My Drive/Documents/<Category>/<Entity>` tree, while an existing filing system may
use a different hierarchy organized by category, year, or entity.
Without normalization, a fictional property such as Moonbeam Cottage could accumulate
multiple folders differing only by a postcode suffix, and the next verdict could have
minted a fourth.

`scripts/drive_destination.py` resolves the destination against the folders that
ACTUALLY exist, in four stages: **memory** (a learned `(category, entity) -> folder`
map, so the second statement for a property files where the first did), **candidates**
(deterministic ranking over a cached index of every Drive folder: normalized entity
match so `Rd`/`Road`/state and postcode variants are one address, word-level category match with
synonyms, AU financial-year refinement, synced code trees excluded, legacy and
archived trees removed whenever a live folder exists), **tiebreak** (one focused LLM
call choosing from the CLOSED SET of existing paths, so it can never invent one),
and **fallback** (the historical `Documents/<Category>/<Entity>`, still never Drive
root). Every stage is fail-safe: any error degrades to the next, and the caller
still verifies each upload and still fails closed to eyes-on when a real document
cannot be filed. Nothing in it names a sender, vendor, property, or document type;
new entities are handled by matching what the owner has and creating sensibly-parented
folders when they have nothing. Tests: `tests/test_drive_destination.py` (offline).

### The substantive-body test: footer / template boilerplate is not an obligation

**Rule.** Clear retail sale blasts and promotions must not remain in the work inbox.



**Root cause (a whole-class defect, not a promo miss).** The mail's visible content
was nine words of sale copy. Below its unsubscribe footer sat 6.3KB of generic
security-awareness boilerplate ("data breach", "unauthorized access", "suspicious
activity", "verify your identity", "Take Action Now: click the following link to
verify your account: `[Insert Link Here]`"), still carrying unfilled `[Company Name]`
merge placeholders. The body-aware fail-closed guard (`action_required_hold` via
`_body_or_unread_hold`) reads the FULL body by design, so it fired the finance/fraud
tripwire and pinned the mail **Tier A**. Tier A is TERMINAL: never offered to the
Phase-2 obligation judge, never seen by the LLM veto. So the email could never leave,
and no amount of promo-detector tuning could help, because the clutter detectors
(including `PROMO_TERMS`, which its `50% OFF` subject matches) run AFTER the guard and
were never reached. Every bulk sender on Klaviyo / Shopify / Mailchimp / Braze rails
ships a footer of this shape, so the guard was reading the wrong text for EVERY
broadcast.

**The universal rule (this is the fix; the token lists are only its mechanics).** An
OBLIGATION must be stated in the SUBSTANTIVE body of a message addressed to the owner.
Obligation-shaped language that survives ONLY in NON-SUBSTANTIVE furniture is a
RECITAL, not an obligation, and must never terminally pin an email out of the judge's
reach. Two universal, sender-agnostic furniture zones exist in mass mail: (1) the
POST-FOOTER zone (everything below the unsubscribe / preferences / (c)-rights block),
and (2) UNFILLED MERGE PLACEHOLDERS (`[Company Name]`, `[Insert Link Here]`,
`{{...}}`, `*|...|*`, `%%...%%`), which prove the text is an un-personalized template
addressed to nobody. The deciding input is WHERE the signal sits, never the sender,
the domain, the category, or the word "promo".

**Mechanics.** `substantive_broadcast_text()` (pure, I/O-free) returns the text above
the compliance terminator minus any unfilled-template tail, declining the cut if too
little would survive. In `_body_or_unread_hold`, when `is_obvious_bulk_newsletter(rec)`
is true (mass-mail DELIVERY RAILS: one-click unsubscribe, List-Id, `Precedence: bulk`,
an ESP Feedback-ID, or a known bulk-ESP sending host, never body words), the SAME
obligation scan is re-run against the substantive text. If every obligation signal
lived only in the furniture, the Tier-A pin is demoted to a judge-offered eyes-on
(`_BOILERPLATE_ONLY_JUDGE_REASON`, which carries no Tier-A marker). The same gate also
widens the pre-existing money/fraud-topic demotion from editorial-newsletter identity
to any obvious broadcast, per an owner rule ("an obvious newsletter is obvious from
HOW it was sent, so a topical body word must never hold it eyes-on"), with
`_has_hard_action_signal` now evaluated on the substantive text so a footer recital
cannot block the demotion either.

**Why this cannot lose mail.** The segmentation chooses only TERMINAL-PIN vs
OFFERED-TO-THE-JUDGE. It never archives, and it never changes what the judge or the
veto READ: both still receive the FULL body, and the judge still fails closed to KEEP
on any genuine obligation and on any infra failure. It is gated on obvious bulk rails,
so 1:1 human mail, transactional notices, and the owner-participated threads never reach
it. The worst case of an over-aggressive cut is a fail-closed judge opinion the email
would not otherwise have received.

**Why this is not a sender/category rule.** It adds no sender, no domain, no vendor,
no "retail" or "promo" category. It corrects WHICH TEXT counts as an obligation, so a
sale blast, a product announcement, an event blast, a loyalty notice, and any future
broadcast shape are all covered with no new rule, while a genuine mass-mailed breach,
fraud, or arbitration-opt-out notice states its obligation above the footer and still
pins Tier A.

**Contract.** `tests/test_boilerplate_substantive.py` (the segmentation primitive, the
reported email, protection preserved on identical rails, the bulk-only scope gate, and
the never-originates-an-archive proof). Named fixtures 130 (MUST-LEAVE, the promo),
131 (MUST-STAY, real breach above the footer, same rails), 132 (MUST-STAY, arbitration
opt-out window) are in `golden_regression_named.json`; that harness now also accepts
optional `body` and `headers` per fixture so body-aware guards and bulk-infrastructure
predicates are exercised deterministically. Signal definition mirrored into
`rule-intents.md` under `informational-broadcast-no-action` (a SIGNAL refinement of the
one universal intent, never a new intent). Verified end-to-end: the judge returns
`archive / informational-broadcast-no-action / Notifications` at high confidence, and a
53-thread differential over both live inboxes changed exactly this one thread, with
zero newly auto-archived and zero protection lost.

### Account-Security Notices Are Notifications, Never Tasks or Priorities

Routine sign-in receipts belong in Notifications. Distinguish them from actionable security alerts.

- **Class:** new sign-in, new device, new location, login or device approval requests ("approve or reject this sign-in"), verification or one-time codes, 2FA prompts and routine security alerts, from any provider.
- **Never** create a task from one, never list one on an action list, a top-N, a nudge or a pulse priority section, and never rank one. At most, recent ones get a single low-priority "Security notices" digest line in the brief's Notifications section.
- **Approving or rejecting a device is the owner's own account action.** Agents never do it and never chase it.
- **Security exception:** Treat asserted threats separately from routine event receipts. See the account-access rules below.
- **Relevant code:** `triage/email/auto-process/scripts/reply_owed.py`, the shape judge prompt in `shape_classifier.py`, and `urgency.py`. Tests: `tests/test_reply_owed.py` (golden fixture "new device sign-in approval") and `tests/test_urgency.py`.

### Account-access event receipts: observation is not obligation

Routine login, sign-in, and new-device notices belong in the brief when they only
report an access event and make remediation conditional on the owner not recognizing it.
This is an event receipt, not an action-required alert. The sender, provider, and
device wording do not decide the route.

The universal split is semantic. An observed access event (`login attempt`, `new
sign-in`, `untrusted device`, `unrecognized device`) is security-informational and is
offered to the obligation judge, which may brief and archive it. An asserted threat
(`unauthorized`, `suspicious`, `fraud`, `compromised`, locked/suspended account) or an
unconditional remediation demand (`reset your password now`, `secure your account
now`, identity verification required) stays Tier A eyes-on. Conditional safety copy
such as "reset your password if this wasn't you" does not turn the receipt into an
obligation.

Do not add providers or sender domains for this class. Do not use bare phrases such
as "we detected" as threat evidence, because they describe both benign observations
and real alarms. Threat meaning must come from what was detected and what the owner is
unconditionally required to do. Contract: `tests/test_access_event_receipt.py`.

### Adding a rule (the safe path)

Edit `rules.md` as before. To make the autonomous runner act on a sender, give the rule a concrete sender key: put the address/domain in the Title parenthetical (e.g. `### Gong (person@example.com)`) OR write a sender-scoped Condition (`from <address or domain>`). Then run the fixture test. A rule that would archive a protected sender turns the test red and must be fixed before the live run.

**Mode:** The live-only runner performs writes. Use offline fixtures for verification.

## Execution Model

The deterministic runner is:

```bash
python3 x_System/Skills/triage/email/auto-process/scripts/run-auto-process.py
```

The runner reads this skill as policy, parses `x_System/Assistant/triage/rules.md`, reads `_state.json`, fetches every connected mailbox with `gws`, applies the rollback label before archive, upserts Daily Brief sections, updates state, writes a heartbeat at `x_System/Assistant/triage/auto-process-heartbeat.json`, and posts a compact report summary.

Use the offline regression suites for non-destructive verification.

## Before Starting

Load the same references as `triage/email/SKILL.md`, plus:
- `x_System/Assistant/triage/rules.md` (sender allowlist, auto rules)
- `x_System/Assistant/triage/_state.json` (read `auto_process_mode`, `auto_process_allowlist_eyes_on`)


## Hard Boundary

This skill executes writes. It is NOT a preview. It is invoked only by:
1. By hand, or from a schedule the owner turned on, which runs `run-auto-process.py` directly.
2. The launchd job `com.harness.inbox-triage-1pm`, 6x/day at 00:15/04:15/08:15/12:15/16:15/20:15 local time (label keeps its historical 1pm name). **This cron runs `run-auto-process.py` as a deterministic `EXEC` direct command via `run-cron.sh`, NOT an LLM agent.** The Python entry point owns the archive decision, the protected invariant, the circuit breaker, and the applied/rollback label. The runner invokes model-based classification where configured. Never point the plist at an LLM agent as the runner, because that bypasses the deterministic engine and the test gate.
3. Explicit `/triage email auto-process` invocation

It must NOT be invoked from an owner-typed `preview`, `bulk preview`, `review`, `show`, or `audit` request. Those route through `triage/email/SKILL.md` (preview mode).

## Flow

### 1. Load state and confirm live mode

```bash
mode=$(jq -r '.auto_process_mode // "shadow"' x_System/Assistant/triage/_state.json)
if [ "$mode" != "live" ] && [ "$mode" != "shadow" ]; then
  # default safety: bail
  echo "auto_process_mode invalid; aborting"; exit 1
fi
```

In shadow mode: classify and log, do not archive/label/trash.
In live mode: classify, label `triage/auto-processed` (single static label), then archive.

### 2. Fetch inbox (every connected mailbox)

Per `triage/email/SKILL.md` Step 1, fetch full thread-level inbox via `gws gmail users threads list q=in:inbox maxResults=500` for both `you@personal.example` and `you@company.example`. Full coverage, no recent-only slicing. The runner uses `~/.config/gws-personal` and `~/.config/gws-work`.

### 3. Classify per item

For every thread, in order:

1. **Rule check** (`x_System/Assistant/triage/rules.md`): parse every `###` rule block and extract `Condition`, `Rule`, `Action`, and `Confirmation`. If a matching rule is marked `auto`, apply it directly. If a matching rule is `always-ask` / `soft-confirm`, route eyes-on. If a matching `auto` rule requires an unsupported side effect in this runner (task creation, draft/send, Drive filing, Attio update, signature ledger write), route eyes-on rather than half-executing it.
2. **Eyes-on hard block check** (in this order):
   - Sender domain or email matches `rules.md` `Action: Important` OR P1 family allowlist -> **eyes-on**
   - Sender matches `_state.json.auto_process_allowlist_eyes_on` -> **eyes-on**
   - Subject or vendor matches Awaiting Signature detection per `triage/email/SKILL.md` Section 4b -> route to signature ledger (separate stateful path)
   - First-touch sender (no prior thread with this sender in last 90d AND no Attio record AND no `rules.md` entry) -> **eyes-on**
   - Classifier confidence < 0.85 -> **eyes-on**
3. **Section classification** (daily-brief.md sections):
   - Important: inbound interest, deadlines, customer escalation, CEO-only decisions
   - Personal: family, close friends
   - Notifications: Stripe, GitHub, Linear, Notion, security alerts, SaaS sign-ins, stack-tool digests
   - Events: pickleball, meetups, conferences (no calendar-add)
   - Confirmations: gov receipts, signed agreements
   - Payments & Billing: every money-touching email
   - Shipping & Deliveries
   - Newsletters: Substack, Beehiiv, publications
   - Investing Opportunities: deal invites, syndicates
   - Real Estate Listings
   - Other FYI
   - Silent Archive: cold marketing, spam, dead vendors per `rules.md` mega-list
   - Phishing: auto-trash

### 4. Per-section auto-actions

| Section | Action | Brief? |
|---------|--------|--------|
| Suspected Phishing | EYES-ON, quarantined: no archive, no trash, no filing, no link/attachment access, no task/draft/forward/Attio | Yes, warning line with the evidence |
| Important | EYES-ON (no archive) | Yes, eyes-on brief line |
| Personal | EYES-ON (no archive) | Yes, eyes-on brief line |
| Awaiting Signature | Append to ledger, archive source | Yes (Awaiting Signature section) |
| Notifications | label + archive | Brief line |
| Events | label + archive (no calendar-add) | Brief line |
| Confirmations | label + archive | Brief line |
| Payments & Billing | label + archive (with amount + due date) | Brief line (NEVER silent) |
| Shipping & Deliveries | label + archive (with tracking) | Brief line |
| Newsletters | label + archive | Brief line (NEVER silent) |
| Investing Opportunities | label + archive (traction + backers) | Brief line (NEVER silent) |
| Real Estate Listings | label + archive | Brief line |
| Other FYI | label + archive | Brief line |
| Silent Archive | label + archive | Audit-only inline `## Silent Archive` |
| Phishing (CONFIRMED by a human only) | trash | Audit-only inline `## Silent Archive` (phishing tag) |

"label" means apply the single static Gmail label `triage/auto-processed` (auto-create if absent) BEFORE archiving, on both personal and work labels (use account-specific ID from `_state.json.label_ids` / `label_ids_work`). One label is reused across all runs; rollback day-scopes it via Gmail `after:/before:`.

### 5. Money rule

Every Payments & Billing item gets a brief line with extracted amount and due date. Never silent-archived.

### 6. First-touch rule

A "first-touch" sender is one with:
- No thread history in last 90 days (search `from:<sender>` with date range)
- No matching Attio record
- No entry in `rules.md`

First-touch senders are auto-classified as **Important + eyes-on** so a rule can be captured the next time the owner invokes `/triage email`. This prevents auto-archiving a customer escalation that looks like a notification.

### 7. Write daily brief sections

Use `x_System/Skills/triage/reference/upsert_daily_brief_section.py` to merge items into the canonical Daily Brief at `Inbox/Daily Briefs/Daily Brief YYYY-MM-DD.md` in-place. Never append. Sections written: Important and Personal eyes-on items, Notifications, Events, Confirmations, Payments & Billing, Shipping & Deliveries, Newsletters, Investing Opportunities, Real Estate Listings, Other FYI, Silent Archive, and any explicit non-eyes-on signature ledger items. Important and Personal brief lines are visibility only: do not apply rollback labels, archive, trash, or otherwise process them.

Add a final `## Auto-Process Run` section with:
- Run time
- Total items processed (auto + eyes-on)
- Counts per section
- Rollback command: `python3 x_System/Assistant/scripts/triage-auto-process-rollback.py YYYY-MM-DD`

### 8. Update state

```json
{
  "auto_process_mode": "shadow",
  "auto_process_last_run": "<ISO timestamp>",
  "auto_process_runs_today": <int>,
  "auto_process_allowlist_eyes_on": [
    "partner@...", "teammate@company.example", ...
  ]
}
```

### 9. Report post

Post compact summary to the owner's channel via `x_System/Scripts/notify.py`:

```
Auto-triage 2026-05-25 13:15 ET
- Auto: 47 (8 notif, 2 events, 12 billing, 3 shipping, 9 newsletter, 13 silent)
- Eyes-on: 5 (3 Important, 2 Personal)
- Rollback: python3 .../triage-auto-process-rollback.py 2026-05-25
```

## Rollback

Single command:
```bash
python3 x_System/Assistant/scripts/triage-auto-process-rollback.py 2026-05-25
```

Re-applies INBOX label to every thread carrying the static `triage/auto-processed` label dated 2026-05-25, day-scoped via Gmail `after:/before:`, on every connected mailbox. The window matches on the message's received date (aligns with the run date for same-day inbox arrivals).

## Mode Flip (Suspend)

The following legacy setting does not suspend the live-only runner:
```json
"auto_process_mode": "shadow"
```

Or:
```bash
launchctl unload ~/Library/LaunchAgents/com.harness.inbox-triage-1pm.plist
```

## Hard Constraints

- Never auto-archive an Important, Personal, Awaiting Signature, Suspected Phishing, first-touch, allowlist, or low-confidence item.
- Never let an unattended run trash an email. The cron may only ever say *suspected* phishing and quarantine it eyes-on; escalating to CONFIRMED (and therefore to the trash rule) is a human decision.
- Never make authentication results (SPF/DKIM/DMARC), domain age, sender reputation, or an existing relationship an input that can CLEAR an email on the trust axis. The dominant threat is a compromised real mailbox, where all four look perfect.
- Important and Personal items must be written to the daily brief as eyes-on items while remaining in Gmail inbox.
- Explicit `rules.md` auto rules are evaluated before keyword fallback. Later, more-specific `rules.md` entries override older broad entries.
- Every auto-processed item gets a brief line (except Silent Archive / Phishing which use compact audit).
- Every auto-processed item gets the dated rollback label BEFORE archive.
- Payments & Billing, Newsletters, Investing Opportunities are NEVER silent-archived per `brief-rules.md`.
- Phishing goes to Trash; everything else to Archive (searchable).
- The 1pm cron writes into the SAME daily brief file (`Daily Brief YYYY-MM-DD.md`), upserting sections in place.
- Rollback and live archive use Gmail label IDs, not label display names, when modifying threads.

## Failure Modes

| Failure | Action |
|---------|--------|
| Gmail API token expired | Skip run, post error to the owner's channel, retry next cycle |
| Daily brief file missing | Create from template, log warning |
| Classifier confidence < 0.85 for ALL items | Post to the owner's channel, flip to shadow auto, alert |
| Rollback label cannot be applied | Skip archive (do not silently archive without rollback label) |
| Every connected mailbox has 0 inbox items | Write "Inbox zero." to Auto-Process Run section, exit clean |

[[Work]]

## P0: COLD OUTREACH = ARCHIVE **AND** COUNTER-PITCH DRAFT

**PRESS-OPPORTUNITY OVERRIDE.** Press, media, podcast, interview, award, ranking and listicle invitations are opportunities, never cold pitches. `run-shape-triage.py` relabels a non-bulk `cold-pitch` that matches `counter_pitch.is_press_context()` as `press-opportunity`: kept in the inbox, priority high, briefed under Press Opportunities. `create_draft()` also vetoes any counter-pitch into press mail. `counter_pitch.pay_to_play_signals()` flags reserved slots, guaranteed placements, sponsored features and PR-agency retainers in the reason line, so the yes reply states editorial only and commits to no purchase. The yes draft is written by the session handling the brief, not by triage. 

**HIRING-CONTEXT VETO.** No counter-pitch, ever, to anything hiring-related: job applicants, candidates, recruiters, staffing or contractor agencies, job boards, vacancy-posting vendors. Enforced by `counter_pitch.is_hiring_context()` in `create_draft()` (subject, pitched phrase and inbound body). Applicants get the canned jobs-portal reply only; vendors get a short gracious decline with no pitch, or nothing. 

Standing rule. Every inbound cold pitch is now a two-part action, not an archive:

1. **Archive** the thread (it was never an obligation on them; a stranger's sales close is soliciting, not asking).
2. **Create a Gmail DRAFT reply, in their own thread**, returning the pitch with YourProduct.

Both must happen. Archiving without the draft loses the campaign; drafting without archiving leaves the inbox dirty.

### Never sent, always drafted
The draft is created and left in Drafts. Nothing is sent, no `send sha:` token is minted, no pending send context is staged. The owner sends from Drafts, or it is staged as a normal Approve card for their tap. This is deliberate: the classification is automatic, the outbound is not.

### The copy is fixed, not invented per message
Canonical wording is the owner-approved counter-pitch template held in `counter_pitch.py` (`DRAFT2_TEMPLATE`; customize and approve it before enabling counter-pitch drafts). Do not write a second variant. Only two tokens vary: the sender's first name, and a short factual noun phrase for what they actually pitched, so the opener reads "Thanks for the note about a personalised 90-day YouTube strategy roadmap for YourCompany."

Copy constraints, all enforced or checked before the draft is written: real anchor on the `https://product.example` link with **no space before the following period**;; no call ask, no calendar link, no availability, no pricing, no discount, no custom build, nothing that reads as us offering to buy from them; full signature; no cc.

### What counts as cold outreach (the false-positive boundary)
The judge must label the shape `cold-pitch`, and only when ALL of these hold:
- a human or human-shaped sales agent wrote it, addressed to the owner,
- it is a first or early **unsolicited** contact with no prior relationship,
- it sells or promotes a product, service, agency, fund, candidate roster, introduction, or their own time,
- The owner never asked for it.

Explicitly NOT cold outreach: a subscribed marketing newsletter (`bulk-list`), a machine notification (`notification`), and above all **inbound value**, which is a genuine lead, applicant, customer, tenant, or counterparty replying to something they or the company put into the world, or anyone they already have a relationship or account with. Those keep, and must never be counter-pitched.

**Fail closed on the relationship question.** If it is plainly a pitch but the prior relationship is unclear, do NOT use `cold-pitch`. Fall back to keep. Drafting a return pitch to an existing customer or partner is a worse error than leaving one email in the inbox.

### Outbound eligibility: the draft decision is its own decision

Design principle: do not bandage individual rules; build a system that self-audits, self-heals, validates and retests using multiple independent methods.

**A counter-pitch draft is written IF AND ONLY IF it has been positively established that a named individual human personally wrote to the owner to sell them something they never asked for.** Not "no rule refused it". Established, with evidence, twice, independently. Everything else refuses.

Why the rebuild. Drafts were landing on an "You're All Set" account-approval notice from `person@example.com` and a Chrome Web Store publisher invitation from `person@example.com`. Two structural defects, both the same class the archive path already fixed once:

1. **The draft decision was a byproduct, not a decision.** `shape_classifier` is asked one question, does this email stay in the inbox. Its `shape` field is a label emitted on the way past. Archiving requires two independent samples to agree on the DISPOSITION; nothing ever required them to agree on the SHAPE. One sample's stray `cold-pitch` was enough to write mail to an outside party.
2. **The only guard was a finite keyword list.** `GENERIC_LOCALPARTS` is an exact-match set of mailbox names, so every name nobody enumerated defaulted to eligible. That is fail-OPEN on an outbound artifact, and it is the enumerate-what-may-leave design that produced years of triage regressions.

**The architecture, mirroring the archive path.** `scripts/outbound_eligibility.py`:
- **Candidate gathering.** The archive judge's `cold-pitch` label now only nominates. It decides nothing about drafting.
- **Structural vetoes, refuse-only.** Machine-mailbox and role-mailbox morphology by REGEX (compound-aware, so `chromewebstore-noreply` and `accounts` both fail, and so does every mailbox name that does not exist yet), bulk and list headers, mail-infrastructure subdomains, plus-addressing, firm-name localparts, no identifiable human behind the address, an existing relationship, an unknown relationship, a multi-message thread, an existing draft, an unreadable body, a legal-review item. **These can only ever refuse. Nothing here can approve.** Adding a name to a list expecting it to fix a miss is a regression.
- **A veto-first judge, twice.** Seven vetoes answered first (system-generated, broadcast, a service they use, about their own account, inbound value, prior contact, anything unclear). Only then five checks that must each be POSITIVELY evidenced: a named human, addressed to them, selling their own thing, unsolicited, outreach rather than a system event. Two independent samples must BOTH approve at high confidence AND agree on who the human is, and both must carry evidence for all five checks. Any refusal, any disagreement, any low confidence, any judge error: no draft.
- **Multiple independent methods, so no single signal carries it:** RFC header structure, sender identity morphology, thread and relationship state, the semantic judge twice, and the adversarial auditor below.

**Self-audit and self-heal (`scripts/outbound_audit.py`).** Every draft created is immediately re-read by a second judge framed ADVERSARIALLY, asked to break the case rather than make it, against the original email and the draft text. Disagreement, low confidence, or an unreachable auditor DELETES the draft, before the archive and before the brief line, so a retracted draft is never announced to the owner as real. Verified live: a draft written to a press-release notification is overturned as `notification`, and a genuine human cold pitch is cleared as `genuine-cold-pitch`.

**Retest (`outbound_audit.retest()`).** Run representative positive and negative cases from `tests/fixtures/outbound_golden.json` through the live decision path on the first triage run of each day. It rides the existing LaunchAgent schedule; no new job. Any regression in either direction reports to the owner's channel.

**Drift alarm and audit trail.** Every decision, approve or refuse, with the judge's own rationale and the checks it cited, is appended to `x_System/Assistant/triage/outbound-decisions.jsonl`. If the auditor overturns more than 20 percent of a run's drafts, or a draft cannot be deleted, or the retest fails, the run reports to the owner's channel with specifics.

**Fail closed, everywhere.** `counter_pitch.create_draft()` refuses unless the caller passes `eligibility_ok=True`. A caller that forgets, a judge that errors, a signal that is unknown: no draft. The email is archived either way, so the cost of refusing is zero and the cost of approving wrongly is a sales pitch from the CEO to a robot.

**Gate:** `tests/test_outbound_eligibility.py` (deterministic, no LLM) plus the daily golden retest (semantic). Run both before shipping any change to `outbound_eligibility.py`, `outbound_audit.py` or `counter_pitch.py`.

### Operator-only gate: never draft to a support box, now a veto only
Principle: do not draft pitch emails to support boxes; only when the outreach is from an operator who could be a user of the product.

A counter-pitch draft is only created when the inbound sender is an **identifiable operator, a real person who could personally use YourProduct**. Never draft a YourProduct pitch to `support@`, `info@`, `sales@`, `hello@`, `contact@`, `admin@`, `portal@`, `noreply@`, `founders@`, `webinar@`, plus-addressed, list, or any other non-person mailbox, nor to bulk-mail subdomains (`mail.`, `updates.`, `outbound.`, ...), nor to a localpart that is just the firm's own name. Also never draft into a **newsletter or bulk send**: if the inbound message carries a `List-Unsubscribe` header or `Precedence: bulk/list`, it is a broadcast, not an operator writing to the owner, and gets no draft regardless of how personal the sender address looks. Enforced in code by `counter_pitch.is_person_mailbox()` plus the `bulk_sender` header check passed from `run-shape-triage.py`; both fail closed: unsure means no draft. **These lists are a VETO ONLY and do not decide eligibility** (a denylist alone fails open on unenumerated mailbox names). Eligibility comes only from `outbound_eligibility.evaluate()`; these checks run afterwards and can refuse a draft but never authorise one. The thread is still archived per the shape verdict; only the draft is skipped, and the brief line must not claim a draft exists when it was skipped.

Useful corroborating signal, worth reading but never sufficient on its own: Superhuman's `[Superhuman]/AI/Pitch` label on the thread. Superhuman classifies inbound pitches independently, so its label agreeing with the judge raises confidence. It is third-party AI output, so it is a hint, not a verdict, and its absence does not clear a pitch.

### Thread history gate: read the thread before any draft
Rule: never generate a draft without first reading the previous messages in the thread and judging that the draft makes sense. It never makes sense to send the same message twice to somebody.

Enforced in code by `counter_pitch.thread_blocks_draft()` (called inside `create_draft()`): before drafting, the FULL Gmail thread is fetched and read. No draft is created when (a) any message in the thread carries SENT, meaning we already replied there; (b) the thread holds more than one message, meaning it is a live conversation and never a fresh cold pitch; or (c) the thread cannot be read at all (fail closed). The thread still archives per the shape verdict; only the draft is skipped, with the reason recorded.

A reply to an earlier counter-pitch must never trigger another copy of the same template. Canonical vault-wide rule: `x_System/Skills/comms/outbound-consistency/SKILL.md` section 2e.

### Mechanics
- Shape `cold-pitch` is emitted by `shape_classifier.py`, along with a `pitched` field naming what they offered.
- `run-shape-triage.py` calls `counter_pitch.create_draft()` BEFORE archiving, stitching the draft into their thread with a real `In-Reply-To` (`create_html_draft.py --thread-id --in-reply-to-message-id`).
- **If the draft cannot be created, the thread is KEPT** and the failure goes to the errors channel. A silent failure surfaces as an email still in the inbox, never as a pitch archived with no reply drafted.
- Blast-radius cap: `COUNTER_PITCH_MAX_PER_RUN` (default 15). Past the cap, threads are kept, not archived.
- Brief section: `Cold Outreach`, one line per pitch saying the reply was drafted and is unsent. These are Gmail-only drafts by design (a decline or no-reply pitch, never shown as draft text in the owner's channel); any reply that needs the owner's review is staged as its Approve card with `request_approval.py`.

## Research at the point of decision, and no pollers

**Event-driven, never scheduled.** If an email is already reaching us, that email IS
the trigger. Do not add a cron that re-reads a system to rediscover what an arriving
message already told us. A calendar-watch LaunchAgent installed earlier this day was
removed for exactly this reason: it polled 14 days of calendar five times daily to
answer a question that one booking email raises a few times a week. The next person
who feels the urge to add a poller here should make it an inline check instead.

**Decide from the systems, not from the email text.** Never assert
an obligation from an email's own wording without
loading the thing it referred to. The first failure demanded a signature
from a subject line without opening the signing link; the quarantine bug turned a
legitimate signature request into a false phishing warning. The
structural fix is to research at the moment of decision.

First instance, live: `calendar_context.calendar_answer()`. When the judge returns
shape `calendar-event`, triage reads the ACTUAL calendar, confirms the event is
there, and answers whether it genuinely overlaps anything. The brief line then
carries the answer ("On the calendar: Wed 02 Sep 2:30 PM. No conflict.") instead of
restating the email. Overlap logic is reused from `Assistant/scripts/calendar-watch.py`
so the self-referential case (a booking notice apparently conflicting with the event
that booking created) and cross-calendar mirrors stay handled.

**Scope discipline.** Research is NOT per email. Newsletters, receipts, marketing and
digests stay on the cheap classify-and-archive path. Only a shape that genuinely
raises an outside question pays for a lookup. Widen the trigger shapes one at a time.

**Read-only by default.** A research step investigates and recommends. It never
sends, replies, signs, pays, or acts on a third party. Archiving stays on the
existing `archive_with_guarantee` brief-and-log path.

## P0: LEGAL AND CONTRACT DOCUMENTS ARE URGENT AND MUST ALWAYS SURFACE

**The rule.** A document that needs the owner's review, approval, turn or signature, whether it comes from our own outside counsel, from a customer's or prospect's lawyer, or from the customer's own legal ops or procurement people, is the highest priority item in the inbox. It is pinned `keep` at `priority: urgent` with shape `legal-review`, and it is surfaced in its own brief section, `Legal & Contracts (URGENT)`, which sits directly below `Suspected Phishing` and ABOVE `Important`.

**Kept is not urgent.** The legal detector's job is to make sure a contract is never ARCHIVED, and it fails open for that reason; it is not a definition of urgency. Section placement is decided by `scripts/urgency.py`, which is fail-closed in the opposite direction: nothing lands in `Legal & Contracts (URGENT)` without a concrete, grounded reason. Urgent means the owner personally must act within roughly 48 hours or something material breaks, and exactly one of these must hold: (A) a hard deadline stated in the source on a legal, financial or principal matter; (B) counsel or a principal asking for their approval or signature on a gating corporate instrument (board consent, stockholder consent, repricing, 409A, term sheet, closing set); (C) an open signature request on a named agreement not yet reported complete; (D) money or access at risk now (fraud, unauthorised, suspended, past due, final notice) where they must act; (E) the judge declared urgency AND gave a reason AND a deadline that appears verbatim in the message. Every urgent line prints `Why urgent:` and `Deadline:` (or `no date stated`). Completed routings ("Everyone has signed") are never urgent and demote their own reminders in the same run; duplicates collapse to one line; routine recurring approvals and notices (payroll, rental returns, statements, brochures, device sign-ins) are never urgent on their own. Hard cap: at most 5 urgent lines, at most 3 of them undated; overflow goes below the fold with an explicit note. Everything kept but not urgent lists one line each under `Legal & Contracts` (legal-shaped) or `For Your Awareness` (the rest), directly below `Important`. Golden fixtures covering urgent and routine messages live in `tests/test_urgency.py` and fail the build if the cap is breached. Disposition is untouched by all of this: the never-archive guarantee above still holds.

**Fictional example.** Counsel for Moonbeam Bakery replies deep in an existing thread asking for review of an attached supply agreement. Surface the request even when the reply is short.

**Presentation failure.** A correctly classified legal request can still go unseen. A flat `## Important` list can bury urgent requests among routine notifications. **The classifier's vocabulary had no concept of priority at all.** Every kept message was equally kept. Correct classification plus flat presentation is indistinguishable from a miss, and any fix aimed at archiving behaviour would have addressed the wrong layer entirely.

**Detection is artifact-shaped, not sender-shaped.** `scripts/legal_review.py` is deterministic, I/O-free and runs on every message before the judge. It fires on any of:
- a document attachment whose filename reads as a legal instrument (agreement, MSA, SOW, NDA, DPA, LOI, term sheet, amendment, consent, charter, cap table, pro forma, option grant, and so on);
- a document attachment carrying a redline, blackline, markup, comparison, clean copy, execution copy, countersign, or version marker, which is the negotiation path;
- a counsel-shaped sender asking for review, approval or comment, where counsel is recognised by domain, display name, signature block morphology (`LLP`, `attorney`, `counsel`, `Partner |`, `Associate |`) or the two-surname-and-ampersand firm-name shape;
- e-signature or CLM routing (Adobe Sign, Dropbox Sign, PandaDoc, Ironclad, Concord and similar) together with a live request;
- an ordinary business domain sending a document with both contract and review language, which is the customer legal-ops and procurement path where no law firm is involved at all.

**No counsel allowlist may ever be load-bearing.** When we redline with a customer, opposing counsel is by definition a domain we have never seen. `KNOWN_COUNSEL_DOMAINS` exists only as a corroborating booster, and `tests/test_legal_review.py` empties it and asserts that both the known-counsel case and an unseen opposing-counsel redline still fire without it. Any change that makes a fixed sender or domain list necessary for a redline to surface is a regression.

**It must fire inside an existing thread.** A review request can arrive deep in an established conversation. Nothing in the detector reads thread position, first-touch or unread state. Attachment filenames are collected thread-wide, because a redline is routinely attached to an earlier message and discussed in the newest one.

**It is decided deterministically, before the judge.** The hard-keep branch sits at the top of `classify()`, ahead of even the unsent-draft gate. Three reasons: no judge sample may ever archive a contract; an unfamiliar opposing-counsel domain sending a first redline must never be readable as `cold-pitch`, which would archive it AND send the customer's lawyer a sales counter-pitch, the single worst outcome this system could produce; and the verdict must not vary between samples. A judge that independently returns shape `legal-review` is also backstopped and can never archive.

**It fails OPEN, in the opposite direction to the rest of the module.** Elsewhere in this skill fail-closed means keep. Here it also means SURFACE. The detector errs toward firing, an internal error returns fires=True, and an ambiguous redline discussion with no parseable attachment still fires. Surfacing a contract they did not need to read costs one line in a section they read; missing one costs a contract.

**Suspected Phishing still outranks it.** The section order is deliberate. An e-signature-shaped lure is a phishing finding first and a legal item second, and the phishing tier must keep winning, since an urgent legal banner on a credential lure would make the lure more convincing, not less.

**Gate:** `tests/test_legal_review.py`, 47 assertions, both directions. It tests a counsel review request with representative attachment names, the unseen-opposing-counsel tracked-changes redline arriving inside an existing thread, the customer procurement redline from a plain business domain, seven other legal shapes that must fire, six ordinary messages that must stay silent (newsletter, credit-card statement, cold pitch, Calendly booking, shipping notice, product brochure), the empty-allowlist independence check, and the structural assertions that the gate precedes the draft gate and that the brief section outranks `Important`. Run it, and the full suite, before shipping any change to `legal_review.py`, `shape_classifier.py` or the section order.

## P0: STANDING ARCHIVE RULES: PERSONAL-EVENT MAIL AND FILE ACCESS REQUESTS

Rule: personal-event emails, except from the owner's designated contacts, are archived and not responded to. Requests for access to private files are archived.

1. **Personal-event mail.** Any personal-event email (venues, planners, vendors, guests, registries) is archived with no reply draft, unless the sender is a designated contact or the event planner. Those contacts run the vendor conversations.
2. **Private-file access requests.** A request for access to any private file or folder is archived. Access is never granted and the requester gets no reply.

**Safety (universal negative intact).** Both rules only ever archive a narrow, positively identified class. A personal-event email carrying an unresolved money or deadline item (invoice, payment or deposit due, contract to sign) stands aside and goes through the normal fail-closed pipeline. The legal hard keep and the unsent-draft keep run first. Anything not clearly in the class returns no verdict.

**Code:** `scripts/standing_rules.py`, called in `shape_classifier._classify_disposition` after hard keeps 1 and 2 and before the reply-owed gate. Test: `tests/test_standing_rules.py` (file access request, event venue mail, designated contacts exempt, event invoice and contract stay, event RSVP and tax-form request untouched).

## P0: GUEST AND SPEAKER INVITATIONS ARE ACCEPT-BY-DEFAULT AND ALWAYS SURFACE

**The rule.** An invitation for the owner to appear as the guest, speaker, panellist or interviewee on a podcast, show, webinar, panel, stage, summit or video series is always surfaced for their reply. It is never archived, never batched into a low-priority digest, and never answered with a counter-pitch draft. The invitation stays eyes-on until the owner replies or explicitly dismisses it. This holds whether the host writes personally or a booking agency, PR firm or producer writes on the host's behalf, and it holds on a first unsolicited contact from a sender nobody has ever heard of.

**What triggered it.** the owner named `person@example.com` and said podcast invites from there should always be accepted.

**Why a sender list alone would have been the wrong fix.** The failure mode is structural, not personal. A booking agency asking for their time on a first contact matches every element of the cold-pitch test: a human wrote it, it is unsolicited, there is no prior relationship, and it is promoting a show. Downstream, a cold-pitch is archived AND answered with a decline-and-pitch-back draft. So an invite they wanted could vanish and be insulted in the same run, and the next such agency would hit the same hole. The fix therefore lives in the judge, where it covers senders nobody has listed yet:
- `scripts/shape_classifier.py` states that an invitation for them to appear is never `cold-pitch` (it is `human-request`), and adds a guest or speaker invitation to the REASONS TO KEEP list.
- `scripts/outbound_eligibility.py` veto **V11** refuses to draft a counter-pitch at a guest or speaker invitation.
- `scripts/outbound_audit.py` carries the same class in the adversarial auditor, with `guest-invitation` as a verdict, so a draft that slips through is deleted before it reaches them.

**The narrow carve-out on the carve-out.** Someone SELLING them podcast production, booking services, guest placement, audience growth or media training is not a guest invitation. That is a normal pitch and the usual tests apply. The line is who is asking for what: they want their time and their voice, or they want their money.

**The sender key as well.** Content-only rules in `rules.md` are by design never compiled and never fire; every compiled rule must include a sender address or domain key. Include the sender address and domain in the rule's title and Condition so it compiles to `Important` eyes-on, and pin them in `auto_process_allowlist_eyes_on` with a documented reason. The list is the belt; the judge carve-out is the braces.

## Standing archive rules (`scripts/standing_rules.py`)

Decided deterministically in `shape_classifier.py`, after the legal and pending-draft keeps and before the judge. Each rule only ever archives a narrow, positively identified class, with no reply and no draft. Tests: `tests/test_standing_rules.py`.

1. **Personal-event mail not from designated contacts**. Archived, no reply. Anything with an unpaid invoice, deposit due or contract to sign stands aside to the normal pipeline.
2. **Private-file access requests**. Archived, never granted, never replied to.
3. **YourProduct abuse detector alerts**. Sender `no-reply@product.example` AND subject starting `[Abuse detector]`. Each alert becomes one line in the daily brief section `## YourProduct Abuse Alerts` (workspace, suspended or flagged for review, reason, creator signup email, plan, action taken), then the email is archived. The section merges in place across runs (deduped by link), so earlier alerts from the same day stay.


4. **Google Workspace alerts** (rules.md "Google Workspace Alerts: Notifications"; match your Workspace alert sender address, if you use Google Workspace). Document the routing of routine administrative notifications separately from actionable security alerts.
5. **Direct job seekers**. A person emailing the owner directly about a job, a role or their application (`is_direct_job_seeker`, staff and your own domains exempt, ATS system mail exempt). Archived to the brief section `## Job Seekers`, decided before reply-owed, on both paths. No personalized reply, ever: no CC to the hiring manager, no "I'll make sure recruiting sees it", no comment on their background. If any reply is drafted (only with the owner's approval of the template text), use the owner-configured canned templates only: `CANNED_JOB_PORTAL_REPLY` (pointing to your company's jobs URL) or, when they say they already applied, `CANNED_ALREADY_APPLIED_REPLY`.
6. **Reply sent**. When the newest sent message in a thread is their own reply (someone else wrote earlier) and no draft of their is pending, the thread is archived to the brief section `## Replied (archived)`. Archive only, never delete; a new reply from them brings it back. It can never fire while the other party wrote last, so the replies-owed keep is untouched. Code: `standing_rules.reply_sent_verdict()` on the legacy runner, the matching hook in `shape_classifier.classify()` on the shape path; guard tests in `tests/test_standing_rules.py`.
7. **Contact context before any decision**. Before standing rules, reply owed, the shape judge or the brief line decide anything, triage looks at every other Gmail thread with the same contact in every connected mailbox, both directions, last 90 days (plus their company domain for non-freemail domains), cached once per contact per run, read-only. Effects: (a) a newer thread with the same contact on the same matter supersedes this one, archived to `## Replied (archived)` (never with a draft open, never the inner circle); (b) their answer in another conversation with them after their latest message counts as replied (a one-way broadcast never does); (c) a two-way conversation elsewhere makes them a known human, so their mail is a reply owed, never a cold pitch; (d) the judge prompt gets the summary and brief lines show "Also talking in: <subject>". Unknown (lookup failed) changes nothing. Code: `scripts/contact_context.py`, wired into both runners; tests in `tests/test_contact_context.py`.

### Move-to-brief instructions are encoded immediately

When the owner says an email class should be "moved to a brief", "go to notifications", "stop showing me X in my inbox", or any equivalent, the agent MUST, in the same turn and without being asked again: (1) add a deterministic standing rule in `scripts/standing_rules.py` (exact sender plus subject or shape, never a keyword guess), (2) give it a brief section or map it to an existing one, (3) wire it into BOTH triage paths, `shape_classifier.py` (the 6x/day LaunchAgent `run-shape-triage.py`) and the legacy `run-auto-process.py` cascade (morning pulse), (4) add tests in `tests/test_standing_rules.py`, (5) record the rule in `rules.md` and this section. Telling the owner "noted" without code is a failure. Two entry points exist: the scheduled job is `run-shape-triage.py`; a manual "run triage" uses `run-shape-triage.py` too. `run-auto-process.py` is the legacy cascade and must not be the manual entry point. Guard: `tests/test_standing_rules_both_paths.py`.