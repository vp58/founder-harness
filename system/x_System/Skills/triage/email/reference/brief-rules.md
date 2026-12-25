# Mandatory Brief Rules (Email)

Rules for email categories that must always appear in the daily brief before archiving. These are non-negotiable; "archive only" is never valid for these categories.

## Payment Emails (Hard Rule, No Silent Archive for Money)

Any email involving money **always** gets added to the daily brief Payments & Billing section before archiving. No exceptions. Never offer "archive only," "silent archive," or "brief only in Silent Archive audit trail" for a money email. The only valid action is **brief + archive** into the canonical `## Payments & Billing` section of the daily brief (auto, no confirmation needed for routine receipts).

This rule covers the full set of money-adjacent categories. If you can answer "does this email involve money in, money out, account balances, loyalty point balances, or future financial commitments?" with yes, it goes to the brief:

- Receipts, invoices, order/payment confirmations
- Upcoming renewal and auto-pay notices (subscriptions, carriers, insurance, domains, SaaS tools)
- Bill-ready notices, statements (bank, card, brokerage, PayPal, Venmo, crypto, carrier, toll, rental, utility, loyalty/miles/points statements)
- Distributions, payouts, credits, refunds, reimbursements, deposits
- Balance/low-balance/refill notifications (prepaid phone top-up, phone bill, toll account balance)
- Card authorization, payment processed, autopay scheduled, autopay failed
- Loyalty program statements (airline miles, hotel points, rental car eStatements) because balances are money-adjacent
- Proxy/voting/notice emails tied to a held position (broker proxy votes, fund call letters, yearly tax statements)
- Tax documents and tax agency notices across applicable jurisdictions
- Chargeback/dispute notices, fraud alerts tied to a card or account

When the email indicates **money received** (distribution, payout, credit, refund, deposit), extract and include the exact dollar amount directly in the daily brief line. When the email indicates **money out** (charge, renewal, statement balance, upcoming auto-pay), extract the exact amount and due date when available.

Grouping is allowed (e.g. "Bank alerts x7, routine balance pings, no action"), but every money email must still be named in the brief line. Counts-only ("7 routine bank alerts, archived") is not sufficient. The rule is no silent archive for money, not no dedup for money.

Why this rule exists: silent-archiving money emails means the user has no way to audit the trail of financial activity that hit the inbox. Even if the underlying payment is mirrored in finance tracking, the brief line is the daily audit surface. Apply this rule during bulk inbox processing as well.

### Statement-available, operational, and completed-transaction notices are notifications (brief + archive, not eyes-on)

Passive after-the-fact notices are FYI and archive out of the inbox rather than sitting eyes-on in the action bucket. Three families:

1. **Statement-available notices** (bank/card/brokerage "your statement is available/ready") where the notice carries no action beyond the routine due date. Brief them under Payments & Billing, then archive. Carve-out: if autopay is off and a payment is genuinely due, that specific instance stays eyes-on and is flagged.
2. **Vendor/service operational notices** (office-closed, holiday hours, maintenance windows, elevator interruptions, webinar schedules). Brief them under Notifications, then archive.
3. **Completed / in-progress transaction confirmations, receipts, and completed-file notices** (transfer completed or initiated, wire "successfully sent" including a same-day wire-SENT confirmation, Venmo/Zelle sent, investing distribution/funding confirmations, pending "transfer will occur in 3 business days", AND settled-payment / "already paid" confirmations, receipts, and "completed / filed / done" notices). Brief under Payments & Billing with the exact amount, then archive. A same-day wire-transfer-SENT confirmation is a plain NOTIFICATION, not an action item and not a verify-once item; this applies when the owner initiated the wire. A settled receipt or filing or payment confirmation is ALSO a plain notification EVEN WHEN it arrives as a reply inside a thread: being a human reply in a thread does not make an email action-required. Only an unmet obligation on the owner, or a human genuinely awaiting the owner's response, is an action. For example, a filing confirmation with a settled fee and no outstanding request is a notification.

### Past meeting / scheduling references are notifications (brief + archive, not eyes-on)

An email that references a meeting, call, event, or scheduling item that has ALREADY OCCURRED (the event date/time is in the past relative to today) and needs no further action from the owner is a NOTIFICATION: add one line to the daily brief `## Notifications` and archive from the inbox. This covers:

- Past calendar invites and RSVP responses.
- Past meeting recaps or notes with nothing owed.
- Past scheduling-tool confirmations (Cal.com / Calendly / SavvyCal "a new event has been scheduled", "you're booked").
- Reminders and requests to join a call for a meeting whose time has already passed.

Anchor "past" to the event date/time the email exposes (subject, body, or quoted invite) versus today. This is a named sub-case of the "Notification vs Action" deciding test: a past event needs nothing from the owner, so it does not sit eyes-on.

**Guardrail (do not over-broaden):** if the meeting is UPCOMING, or the email genuinely needs the owner to do something (reply a person is awaiting, prep, reschedule, decide, sign), it is NOT auto-archived and stays eyes-on. A real relationship thread that mentions a past call while asking for a next step (proposal, intro, decision) is an ACTION, not a past-event notification. Apply the deciding test, not the surface form.

This GENERALIZES the existing calendar-notice handling. The classifier (`run-auto-process.py`) already routes machine calendar-prefix subjects ("Accepted:/Invitation:/Declined:/Canceled:/Updated invitation:" via `CALENDAR_NOTICE_PREFIXES`) to Notifications + archive, and already silent-archives an event/appointment mention carrying a machine-parseable PAST date (`past-dated event/appointment`). This rule extends the same intent to human-thread past-meeting/scheduling references that carry neither a calendar prefix nor a cleanly parseable past date, resolved at the content/LLM-veto layer via the deciding test. It is kept as a documented rule rather than a new aggressive code detector on purpose: auto-archiving any human email that "mentions a past meeting" would risk sweeping a live relationship thread, which would break the important-recall invariant. For example, archive an old request to join a call when the meeting has passed and nobody is awaiting a response. Canonical spec: `x_System/Assistant/triage/rules.md` "Past meeting / scheduling references" rule.

### Tax documents: file to the Google Drive tax folder, brief the filing, archive (not eyes-on)

File accessible tax documents in Google Drive, brief the filing, and archive the email. For gated documents, brief the retrieval link and archive the email. The handling depends on ACCESSIBILITY (can the assistant get the document itself). Any email carrying a tax document (annual statements, completed returns sent for the record, filing acknowledgements, or other tax packages) is handled as a TAX DOCUMENT:

Branch A, the document is directly accessible (a PDF/attachment on the email, or a file the assistant can fetch/download itself):
1. Save the document to the correct Google Drive tax folder on the personal account (`you@personal.example`): use the appropriate jurisdiction and financial-year subfolders, following the local year-naming convention. Use the relevant tax skill for folder IDs and the Gmail attachment transfer procedure.
2. Add ONE line to the daily brief `## Notifications` noting it was filed and where, with the Drive link.
3. Archive the email from the inbox.

Branch B, the document is link-gated (the owner must click a link, log in, or use a portal, and the assistant cannot fetch it itself):
1. Do NOT attempt to save it.
2. Add ONE line to the daily brief `## Notifications` with the retrieval link.
3. Archive the email from the inbox.

Either branch: file/notify once (dedupe); interim/reminder duplicates are archived silently.

Store sensitive documents in access-controlled Google Drive folders. Keep them outside version-controlled directories.

Action-required carve-out: the notification+archive treatment above (Branch A/B) applies ONLY to a pure FYI tax document, one where nothing is required of the owner (a doc arrived, a statement was issued, money landed in their bank account, a return was filed for the record, an accountant fee was already paid, a "filed successfully" notice). That stays notification + archive. The carve-out into ACTION fires ONLY when there is a genuine unmet obligation on the owner: a signature they must give, a payment they still owe (not one already paid by them or on their behalf), a decision they must make, a reply a person is genuinely awaiting from them (their accountant or a tax authority asking them a question they must answer), or a filing deadline they must personally meet. Apply the deciding test, not the surface form: a settled accountant receipt, a payment confirmation, or any completed-file notice is a NOTIFICATION even when it lands as a reply in an active tax thread. Being a payment/accountant reply in a thread does NOT by itself make it an action. A fee already settled on the owner's behalf creates no outstanding payment obligation. Classify the message by what remains to be done. A receipt or completed filing notice alone requires no action. See the applicable financial statement triage rule.

### Bank fraud-tripwire alerts: keep in the inbox until the owner says it was them

A new payee, a changed or removed payee number, and a transfer the owner did not start are the usual first signs of a taken-over account. Keep each one in the inbox and show it in Payments & Billing as a highlighted **verify line** ("verify this was you"), with the bank, the amount or payee, the time and the email link. Tell the owner to check by opening the bank's own site or app, never a link in the email. Archive it only after the owner says it was them. A wire or transfer the owner started themselves is a plain notification per family 3 above; when it is not clear who started it, treat it as a verify line.

## Documents Awaiting Signature (Hard Rule, Stateful Tracker)

Any inbound email that is a request for the owner's signature is **never** silently archived and **never** filed under `## Confirmations` or `## Important` as a one-shot line. Sign requests are stateful: they persist across days until signed, declined, or expired, and they escalate the longer they sit.

The canonical spec, ledger schema, escalation ladder, and snooze handling are in `triage/reference/pending-signatures.md`. Detection rules and the inline triage flow are in section 4b of `triage/email/SKILL.md`. Daily-nudge consumes the same ledger via the `signature` category.

Daily brief integration: every brief (regardless of whether a new sign request was detected that day) renders the `## Awaiting Signature` section if the ledger has any `pending` items. Section is placed between `Personal` and `Notifications`. Items are sorted by:

1. `expires_date` ascending (soonest first), nulls last
2. `detected_date` ascending (oldest first)

Each line includes the day-count prefix from the escalation ladder (`Day 0` items have no prefix; `Day 1` -> "1 day"; `Day 2` -> "⚠ 2 days"; `Day 3+` -> "🚨 N days"; expiry-imminent -> "🚨 expires in N days"; snoozed -> "💤 snoozed until YYYY-MM-DD").

The day count is an obligation age ONLY when the item is freshly verified-open; otherwise it is "detected N days ago", not "N days unsigned". A stale `status: pending` entry can trigger repeated false alarms after signing. Verify the current status at the source before escalating.

If the ledger has no pending items, omit the section entirely (no "None" placeholder).

## Investing Opportunities

Any email that is an investing opportunity (deal invites, fundraise memos, syndicate opportunities, marketplace listings, investment reminders, for example, deal reminders and syndicate allocation notices) **always** gets added to the daily brief Investing Opportunities section before archiving. No exceptions. Never silently archive investing opportunities.

These are **FYI only, never action-needed**. Do not surface a deal solicitation in the "Needs your reply / action" bucket, do not frame it as a "review and decide" action item, and do not create a task for it. If it is just a deal someone is sending the owner to consider with no required action from them, it is FYI.

**Guardrail (do not over-broaden):** this covers passive deal solicitations only. Genuinely actionable financial items still surface as action-needed and must NOT be buried as FYI: a capital call they must fund, a document they must sign, a wire/payment they must authorize, a tax action or filing, a security/fraud verification, or a tax packet that must be forwarded to the CPA.

### Unsolicited advisory pitches: prepare a decline for approval and brief it

Handle unsolicited professional advisory pitches in three steps:

1. **Politely decline as a HELD DRAFT for approval, never auto-send.** Prepare a brief polite-decline reply as an in-thread Gmail draft and surface it to the owner. It is an outbound third-party message, so it is gated by the P0 outbound rule and sends only on their explicit per-draft approval. No run may auto-send it.
2. **Record the sender and firm in the configured CRM list**, matching the company by domain and adding relevant context.
3. **Add one line to the daily brief** naming the sender, summarizing the offer and confirming the draft and CRM entry. Archive once all three steps are complete.

Distinguish offers of advisory services from invitations to invest. Classify intermediaries separately from direct counterparties. See the applicable sender rule.

## Phishing Emails (Hard Rule, Move to Trash)

When a triage research step, rule check, or classifier determines an incoming email is phishing, move it to **TRASH**. Do not archive. Do not report via Gmail UI. Do not draft a reply. Do not create a follow-up task. Do not put it in the daily brief Payments & Billing or Important sections.

Signals that mean phishing (any is sufficient):
- Fake or lookalike sender domain (e.g. a misspelled domain impersonating an accountant, payment provider, or CompanyA)
- Credential-harvest link (fake CompanyA, fake Microsoft login, fake Google login, "secure your account" with an off-brand URL)
- Mismatched signature block (body claims one name/role, signature shows another, or a leftover template signature from an unrelated entity)
- Subject/body contradictions (subject says "filing extension," body says "please prepare my taxes")
- Unknown domain impersonating a known vendor or relationship
- Spelling errors in brand names or domains (Docusignn, PayPaI)
- Attachments pretending to be tax docs, invoices, or contracts with no prior relationship

Gmail trash mechanics:
- Gmail API: `messages.modify` with `addLabelIds: ["TRASH"]` and `removeLabelIds: ["INBOX", "UNREAD", "CATEGORY_*"]`. Or call `messages.trash` directly.
- Trash auto-purges after 30 days and removes the item from searches. This is intentional; archive keeps the garbage searchable.

Audit trail: single inline line in the daily brief `## Silent Archive` section, format `Phishing from <sender or subject>, trashed`. No task. No draft. No "report phishing" step.

Exception for active counterparties: if the phishing spoofs a real counterparty the owner is actively engaged with (e.g. a sender impersonating an accountant during an active engagement), add a one-line heads-up in the brief so the real counterparty can be verified. The real-counterparty verification is a legitimate follow-up; the phishing email itself still goes to trash.

Why this rule exists: reporting phishing in Gmail adds no value at scale, drafting replies to malicious senders is dangerous, and creating verification tasks clutters the system. Apply the same rule to phishing disguised as routine professional correspondence.

## Security Alert Emails

Any legitimate security-alert email (for example Google Workspace alerts, user-reported phishing notifications, suspicious sender alerts, account security incidents) **always** gets added to the daily brief Notifications section before archiving. Never silently archive security alerts.

This rule is about alerts *about* security, not malicious incoming mail (which follows the Phishing Emails rule above and goes to trash).

If the owner's company has a security team that handles shared admin and security alerts, set that in the owner's rules. Only then does this apply; without such a team, every one of these alerts stays in the inbox for the owner. With such a team, if the alert is sent to multiple admins, a security alias, or a distribution group, the default action is **brief + archive, no task**. The brief line should name the system, actor/sender, affected user or recipient, severity, and why it matters, with the Gmail or admin source link.

Create or keep an owner-owned task for a security alert only when the source explicitly requires the owner's personal action, affects the owner's own account/device/payment/security access, names the owner as the only approver/admin who can remediate, or the owner explicitly asks to investigate. If a shared security-team alert was mistakenly turned into an active the owner task, close or reclassify it as a routing correction and preserve the useful findings in the task log or daily brief.

## Silent Archive

Zero-value emails: archive without presenting or adding to brief. Categories: unsolicited marketing invites, survey panels, cold outreach from unknown companies, "join our community" spam. Full list in `rules.md`.

**Exception:** Payment/money emails (see Payment Emails section above) are **never** silently archived regardless of sender, volume, or perceived routineness. If it involves money in, money out, an account balance, a loyalty/points balance, or a future financial commitment, it goes to `## Payments & Billing` in the brief. "Routine receipts are auto-archive without brief" is explicitly disallowed.

**Audit trail required:** Every silently archived email must be named in the **Silent Archive section** of the daily brief. List every item by name inline, comma-separated (use "xN" for identical duplicates). No links needed. This is not optional. The full item list must exist so the owner can verify nothing was missed. See `triage/reference/daily-brief.md` for the exact format.

[[Work]]
