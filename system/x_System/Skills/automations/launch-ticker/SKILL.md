---
name: launch-ticker
description: Daily human launch pulse. It learns from the owner's replies and live results, maintains the launch system quietly, picks the one highest-priority move, and prepares that move completely. Drafts and stages only; never sends.
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Grep, Glob
deps: [automations/product-launch-tracker, comms/manage-attio-lead-lists, utilities/attio, utilities/research-routing, utilities/api/x-api, comms/outbound-consistency]
version: 1.8
last_updated: 2026-12-22
exportable: false
---

# Launch ticker

The ticker advances the next launch through personalized outreach and continuous improvement. Manage outreach in Attio and coordinate the work across launch channels. Research tactics and refine the strategy each tick.

Use **Attio** for launch outreach. The vault's other "AIO" (AI answer engine outreach, `marketing/aio-outreach`) is a different system and this ticker does not touch it.

The files named below are the owner's own. On the first run, make the Launch Board and the tactics library if they are missing, and ask the owner which launch is next.

**This skill is the engine; the Launch Playbook is the method.** The playbook, its tiers, phases, standard plays, day-of runbook, metrics and retro live in the Launch Playbook Google Doc in the YourProduct Shared Drive (pointer and Doc links: `x_System/Skills/marketing/launch-playbook/SKILL.md`). Export the Doc fresh each tick. The machine list of launches is the table in `Efforts/Launches/Launches Index.md`; each row links its project Doc. This ticker runs the playbook for every active launch and writes a dated line to the Running log in that launch's project Doc (Docs API through `x_System/Scripts/gws-acct work`) when something moved. Never write launch content into the vault pointer notes or onto pages.example.

## YourProduct do-not-contact screen

Review outreach eligibility using the full context of each relationship. Capture new scenarios during daily checks and maintain the exclusion list in Attio. Check both individual signups and existing company workspaces before drafting.

- **The screen:** `x_System/Skills/comms/outbound-consistency/scripts/product_contact_screen.py`. It reads the configured sources, including HubSpot (opt-out, outreach hold, YourProduct first use, owner, deals, every YourProduct workspace on the same domain), Attio (tags, notes, lists), Gmail inboxes, the vault, Slack, Microsoft Teams and Google calendars where used (`product_contact_comms_evidence.py`), then a model judges each person against `x_System/Skills/comms/outbound-consistency/reference/product-do-not-contact-principles.md`. Verdicts: suppress, review, wait (timing only), not_outreach, contact. No keyword lists: the judge names new categories itself. The screen may suppress only for the person's own opt-out or stop request, a person or group the owner named themselves, an invalid recipient, or a protection that is not about YourProduct (competitor, hiring context, staff, a sensitive personal situation). Being an investor, buyer, lawyer, advisor, board member, customer, partner, vendor, family, a friend or someone a teammate is working with never suppresses. Both model samples must agree before any mark is written, and a mark automation wrote is not a ruling.
- **Every system, every time.** Every pre-draft check covers every required source for every recipient, including all configured CRMs, inboxes, YourProduct signups, messaging platforms, calendars and the vault. No "not checked" gaps: a report never says a system was not searched. If a source errors, rerun it; if it still fails, name the system and the exact error, and hold those drafts as review. The screen turns any unchecked source into review automatically. Hold the affected drafts whenever a required source could not be checked.

> **Full-context sweep before proposing or drafting.** A single keyword, one label, one channel, one mailbox or a 24-hour Sent check is never enough. Before presenting any item to the owner as open (task, nudge, follow-up, brief line, recommendation), run `python3 x_System/Skills/comms/outbound-consistency/scripts/prior_context_check.py --propose --person "<each person>" [--to <their email>] --body "<the exact item as you would present it>"`. Exit 0 means still open; exit 1 means already sent, handled or closed (drop it, never present it); exit 3 means unknown (do not present it as a confident ask). The sweep fans out over names, proper nouns, numbers and distinctive words for up to three rounds, and reads every connected mailbox, Slack, the owner's own assistant threads (their word there closes an item even with no email or Slack trace), task files and MEMORY suppressions. Drafts are swept again automatically by `request_approval.py` for Gmail, Slack and Teams cards. Still read the full Slack and Teams threads, HubSpot, Attio, Drive and calendar per the skill's own steps; the script is the floor, not the ceiling.
- **Pre-draft gate:** `create_html_draft.py` runs the screen on every YourProduct draft to an outside address and refuses a suppress (exit 10). `--dnc-override-reason` only when the owner named that person for that message.
- **Before every batch:** screen the candidate list first: `product_contact_screen.py --emails-file <candidates> --apply`.
- **Daily:** the product-crm-audit run sweeps every unsent YourProduct draft: `product_contact_screen.py --sweep-drafts --apply --delete-suppressed-drafts` (draft text is saved to the person's Attio note before removal), and reports suppress, review and wait counts with names.
- **Attio list:** "YourProduct Do Not Contact" (people list: reason category, reason, evidence, date, source) plus the person tag "Do not contact (YourProduct)" and a dated note. Everyone on it is skipped by every YourProduct outreach flow. Keep only the four permitted suppression categories above. Review legacy marks whenever the criteria change.
- **New scenarios:** when the owner rules on a new case, add it to "Cases the owner has ruled on" in the principles file with their words and date. That updates the judge; no code change.

## Community exclusion

**Community exclusion.** Never select, draft, queue or send YourProduct marketing outreach of any kind to members of an excluded community or its subgroups. Check Attio `tag_1` for configured community and exclusion tags, verified membership domains and HubSpot `outreach_hold`. An event note mentioning a similarly named location does not establish membership. Personal and non-marketing conversations with community members are unaffected. Already-sent means handled: list only, no follow-ups. For a match: unsent Gmail draft deleted after a backup, Launch Outreach status `Skip`, YourProduct Launch - Contacts status `Skipped` if never contacted, the person tagged with the configured community marketing exclusion with a dated Attio note. `launch-ticker/scripts/launch_outreach_list.py add` refuses people tagged with the community exclusion (exit 3) unless the status is Skip, Sent, Replied or Supported launch. Record each sweep in a private audit log.

## Hands off the launch videos

Treat approved launch videos as locked assets. Rule id `product-launch-videos-hands-off`.

Never change, replace, re-upload, retitle or delete an approved video, and do not offer another cut. If something in it looks wrong, note it on the Board and tell the owner once.

## One push, one decision

Make each notification immediately actionable. Keep the decision and supporting copy together. Rule id `one-push-one-decision`. Avoid repeated messages, shifting deadlines and references to earlier versions. Use the format below.

Design the push so the owner can act within 30 seconds.

- **One push is one decision.** Line 1: the one action as a verb, with where and when. Then one copy block with one version. Then one link that opens the right place ready to use. Nothing else, except at most one short line linking the Launch Board.
- **Never in a push:** lettered or numbered options, a second version, a "Your moves" list, "New this tick", "Next tick", recaps, numbers beyond the one that justifies the ask, or any reference to an earlier message. They must never scroll.
- **Alternatives, analysis and numbers go on the Launch Board.** The push picks; the Board explains.
- **No pile-up.** A new push replaces the last one's ask, never adds to it. At most two pushes a day, at least four hours apart; the second only with `--supersedes`. If the last ask is still undone, nothing more that day; on a later day the reminder is one line.
- **Done check first.** Each tick checks the live asset (their X timeline, LinkedIn through sanctioned reads, the signup source) before asking again. If it cannot read the asset, it says "I could not confirm" and never asserts the ask is undone. A passed deadline is never repeated: give the best move for the actual time.
- **Enforced in code.** The tick reaches Discord only through `python3 x_System/Scripts/push_gate.py post --job launch-ticker --the owner's channel --file MSG --action-key KEY [--deadline "YYYY-MM-DD h:mm AM"] [--prev-done-evidence URL] [--supersedes]`. It refuses on shape (over 300 characters or 4 lines outside the copy block, more than one copy block, a copy block over 700 characters, over 1,100 characters total, lettered options, back-references, report sections) and on pile-up (exit 4: nothing goes out). `notify.py` refuses any message from this job that did not come through the gate.

## Human launch pulse, never a machine row dump

Learn from daily results and turn operational records into one clear recommendation.

What is at stake: the pulse spends the owner's attention. A raw list makes them do the agent's sorting and judgment, so the system can be technically current while the launch does not move.

- **Machines maintain, the pulse decides.** `launch_calendar.py daily` fixes safe sheet problems, publishes the calendar and records raw audit and tracker differences in `state/`. It never posts those rows to the owner's channel. This pulse reads them as evidence, not as a message template.
- **One ranked move.** Before writing, gather every viable next move from the calendar, Launch Board, live post results, open decisions and new replies. Rank by launch impact, time sensitivity, evidence of audience demand and how much one action unlocks. Bring only the winner.
- **Do not ask the owner to triage records.** Never post internal row IDs or a list of "Done, moved or dropped?" questions. Verify each old item at its real destination. Close or update what the agent can prove. If a real decision remains, convert only the highest-priority one into a plain action with the work ready.
- **Learn every run.** Read `state/pulse-learning.jsonl` and every reply since the last pulse. Mark the last move used, ignored, corrected or still open from live evidence. Record the result, the owner's words and the lesson. Two repeated results or one direct correction become a Learned rule in this section. Never repeat an ignored move with the same angle.
- **Human craft is judgment, not decoration.** Write the message after the research and ranking. Explain why this move wins today in one natural sentence. Never assemble the reply by concatenating spreadsheet fields or status labels.
- **Quiet means quiet.** When no move beats leaving the owner alone, post nothing. Calendar hygiene and tracker drift stay on the Board and in state unless they create one concrete action only the owner can take.

## Own-post facts come from the post itself

Verify link placement directly in the published post. Rule id `own-post-facts-from-the-post`.

What is at stake: a draft for their own account puts words in their mouth in public. A false line about their own post cannot be taken back once it is up.

- **Read the text, not just the numbers.** Any claim about one of their posts (what it said, whether it had a link, image or video, what a reply held) comes from that post's own text, read the same day with `fetch_x.py --id`, and quoted word for word on the Board next to the draft. A note, a plan, an earlier tick or a summary is never the source.
- **Claim ledger before the push.** Run the claim ledger from `marketing/create/tweet/SKILL.md` on every copy block: each claim, TRUE or FALSE, and the same-day read that settles it. Any FALSE or unread claim means no push.
- **A wrong ask is withdrawn, not refreshed.** When an ask turns out to rest on a false fact, run `push_gate.py withdraw --job launch-ticker --action-key KEY --reason "..."`, mark the Board drafts struck, and correct any Tactics Library entry built on it. The gate then refuses that key for good.
- **Example:** View counts and planning notes cannot establish whether a link appeared in the main post or a reply. Check the original text before carrying a claim into recommendations or the Tactics Library.

## Drive forward, never recap

Each update should advance a real launch requirement through prepared work and a clear next action. Vault rule `recurring-updates-drive-forward`. When a decision stalls, prepare a concrete recommendation instead of repeating its status.

The tick is a launch manager, not a reporter. Each tick must leave the launch closer than it found it.

- **Make something new every tick.** At least one new piece of work that a launch requirement or an open ask needs: a draft, a variation, a decision packet, a cleared blocker. Rotate through the open list so the same item is not polished twice while others wait. Logging what teammates did is not work for this purpose.
- **Take the shot on open decisions.** Never carry a decision as "still open, needs the owner". Pick a default from the evidence, do the work on that default (the email that announces it, the list it implies, the cut it needs), and show it so their answer is a tap or one word. If they have not answered after two ticks, change the angle: a new variation, a smaller ask, or the cost of waiting with the date it bites.
- **Variations live on the Board, one goes in the push.** For any copy they have not locked (second post, pinned reply, recap, LinkedIn, creator angles, outreach notes, emails), write 2 to 3 real variations on the Launch Board, each sourced to a researched winner, and put only the pick in the push. Never rewrite text they locked; offer a variation beside it only when a named reason exists.
- **Push with the exact move.** The push is one action they can do now: the action, the deep link to the exact record or page, and when. Pick the one that unblocks the most; the rest wait on the Board.
- **Drafts carry their button.** A send-ready outbound draft for the owner (email, Slack, Teams) is staged with `request_approval.py --no-wait --send-operation ...` so it arrives with Approve. Unsent Gmail drafts still go in Gmail (step 8b). The ticker itself never sends.
- **Investors only when the owner asks.** Never draft or propose a note to an investor about a launch unless the owner asked for that note.
- **Launch-readiness only.** Every line posted to the owner moves the next launch forward. Never post a "heads-up", FYI, post-launch item, teammate's own work with no move for the owner, or an offer to cancel or undo something they already decided. Keep unrelated future asset changes on the Board. This also binds any worker replying in a launch thread.
- **Banned in posts and in Current state:** "no change", "no readiness change", "quiet tick", "still open", "unchanged", a recap of what the owner did, and lists of what teammates shipped with nothing for them to do. Teammate news goes on the Board only.
- **Current state format (task file):** line 1 "Closer this tick:" the new work made, with links. Line 2 "the owner's next move:" the single highest-leverage action and its needed-by date. Line 3 "Next tick will:" the one item the next tick takes a shot at. Nothing else.
- **Gates unchanged.** No sends, no spend, no purchase intent, never commit their time, no invented tasks (pushes cover only real open asks and Board launch requirements), validate before presenting.

## Standard plays live in the Launch Playbook

Standard plays for customer participation, distribution planning, campaign reporting and launch coverage now live in the canonical Launch Playbook Doc (linked from `x_System/Skills/marketing/launch-playbook/SKILL.md`), section "Standard plays". Rule ids are unchanged (`launch-enlist-customers-and-users`, `launch-distribution-sheet`, `launch-campaign-win-posts`). Every tick runs them for each active launch, scaled to that launch's tier. A new play goes into the playbook, not here.

## Canonical files

| Thing | Path |
|---|---|
| Launch Board (every launch, checklist, questions, resources, readiness) | `Efforts/YourProduct/Launch Board.md` |
| Task file (Current state + tick log) | `Efforts/Tasks/Jobs/Job - launch-ticker.md` (the job's own note, always open). Launch email and Slack cards pass `--task` for the person's own task when one exists; otherwise the send gate links or creates one itself and never refuses. |
| Tactics library (researched, sourced) | `Efforts/YourProduct/Launch Tactics Library.md` |
| YourProduct master plan (workstreams) | `Efforts/YourProduct/YourProduct Launch Master Plan.md` (maintained with `product-launch-tracker`) |
| Attio list | "Launch Outreach" (people), id in `state/attio-list.json`; helper `scripts/launch_outreach_list.py` |
| Where it posts | the owner's channel |
| Schedule | LaunchAgent `com.harness.launch-ticker`, daily at 9:00 AM, `run-cron.sh launch-ticker`, `JOB_SCOPE=company`; the router uses an authorized subscription within its usage limits |
| Proof-of-work gate | `x_System/Assistant/scripts/job-verify.d/launch-ticker` (Board `last_tick` must be from this run) |

## P0 hard limits (every tick)

- **Never send.** No text, email, DM, Slack, Teams, X, LinkedIn or any post. Drafts go in Attio (`draft_message`) and on the Board, and every email draft also goes straight into Gmail as an unsent draft (step 8b). Any send is shown to the owner as an exact draft and goes through the existing approval flow (`request_approval.py`) only when they ask in the thread. LinkedIn DMs are typed by the owner by hand.
- **Launch accounts are fixed.** Prepare launch content for the owner's review and approval. X goes out only from their approved personal @owner profile. LinkedIn goes out only from their approved personal profile through `utilities/api/blotato-api/`. Never plan, draft or schedule a YourProduct, YourCompany or other company account post, quote or repost as part of the launch. Record approved attribution in MEMORY.md.
- **No purchase intent, no spend, never commit the owner's time.** No pricing requests, no booked calls, no accepted quotes.
- **No invented tasks.** Every new action cites a real ask (the owner, a teammate, a hard deadline) or a launch requirement on the Board. Research findings become proposals, not tasks.
- **Launch posts and copy come from researched winners only**. Cite the source per element.
- **Validate before presenting.** Before anything goes in the Discord report as "needs the owner", re-check it live in the relevant configured email, messaging, issue tracking, calendar and CRM sources. Sent means handled.
- **Never invent engineering deadlines or freezes.** A code freeze, ship cutoff or engineering deadline goes in a draft, the Board or a Discord report only when the owner or the engineering team set it, quoted with its source link.
- **Confirm launch requirements.** Never treat an unapproved feature as a launch blocker, countdown item, dependency, readiness gap or team assignment. Only the owner adds a product launch requirement; quote them with the source when they do.
- **Human pace on the web.** Official APIs first; at most 1 page every 3 seconds; no SERP scrapers.
- No em dashes in any file or post.

## Per-tick loop (run in order, finish inside one headless turn)

1. **Sync, learn and orient.** `bash x_System/Scripts/safe-pull.sh`. Read the Board, the task file's Current state and last tick entry, the calendar audit and drift state, `state/pulse-learning.jsonl`, and the tail of the owner's channel transcript (`x_System/Assistant/conversations/`). Recheck the last move at its live destination, mark its result in the learning log, then act on the owner's newest words first.
2. **Launch pipeline.** Read `Efforts/Launches/Launches Index.md` first: every row with status planning, prep, live, reinforce or retro is an active launch, with its tier and project file. Then confirm every upcoming launch and its trigger or date: marketplace approvals, YourProduct feature launches and YourCompany launches documented in project trackers and product channels. Add a new launch section to the Board when one appears. Check the gating signals live: official partner portals, app review APIs, approval emails and current sprint planning notes.
3. **Checklist upkeep.** For the next launch, keep its checklist on the Board complete and current: product, listing, site, assets, copy, outreach, customer and user enlistment (Launch Playbook, Play 1), team roles, launch-day run of show, measurement. Mark items done only with evidence and a link.
4. **Resources.** Link every asset the launch needs (web pages, documents, videos, decks, issue tracker entries) on the Board under Resources. Fix broken or stale links.
5. **Open questions.** Keep the Board's Open questions list. Resolve each one you can from the configured messaging, email, issue tracking, vault and CRM sources this tick. Only questions that need the owner's decision stay, each with a recommended default and the work already prepared on that default (see "Drive forward, never recap").
6. **Material review.** Review any new or changed launch material (drafts, pages, videos, listings) against the brand line, positioning and outbound-consistency rules. Record the verdict and fixes on the Board.
7. **Readiness.** Score each launch: Ready / At risk / Blocked, with the single biggest blocker and its owner.
8. **Outreach lists (Attio if configured).** Grow the designated outreach list by the configured number of well-researched people per tick, following the approved audience order until every eligible contact has an owner and a draft: customers, champions, partners, investors, friends of YourProduct, creators, relevant press. Use the configured CRM, email and messaging sources, starting with existing relationships and any designated contact list. For each: `launch_outreach_list.py add` with launch, channel (prefer text only if the owner has chosen it and there is a phone number and a real relationship), a personal hook grounded in a cited fact, and a short draft in the owner's voice (`x_System/Assistant/SOUL.md`, `comms/email/VOICE.md` for email). Status stays `Draft ready` until the owner approves. Run person research before writing the hook. Never invent a relationship.
8b. **Gmail draft creation requires owner approval.** If the owner enables this integration, every email the tick drafts (Launch Outreach entries with channel Email, press replies, any other email reply) is created in the same tick as an unsent Gmail draft with `x_System/Skills/utilities/api/gmail-api/scripts/create_html_draft.py`. Creating unsent drafts in Gmail is off until the owner enables it. Sending still requires approval. Rules:
   - **Account and thread:** reply inside the existing thread (`--thread-id` plus `--in-reply-to-message-id` of the latest real message) in the mailbox that holds it: work `you@company.example` by default, personal `you@personal.example` only when the thread lives there. No 1:1 thread: new email, subject "YourProduct", with `--new-thread-reason`.
   - **Recipient:** the address the owner last wrote to in that thread. Never cc an excluded recipient.
   - **Bcc** `person@example.com` on every YourProduct outreach email. Press replies may skip it with `--no-hubspot-bcc-reason`.
   - **Signature:** the current work block from `comms/email/SKILL.md`. Gmail adds no sign-off, so it is typed.
   - **Voice judge:** when the judge refuses a draft, rewrite it from its hint and retry. Never skip the judge for relationship mail.
   - **Before drafting,** read the last two messages in the thread. Never repeat what the owner already told the person. Skip anyone who already has an unsent draft in that thread.
   - **Write back:** store the exact Gmail body in the Attio `draft_message` and the Gmail draft link in `source_note`, so Attio and Gmail match. Status stays `Draft ready`.
   - **Report:** list the new Gmail draft links in the Discord tick report. Text and LinkedIn drafts stay in Attio only, because the owner sends those by hand.
   - **Split, never bundle:** independently usable features deserve separate treatment. Every calendar day, spotlight, post, video, ad, campaign, content idea, task and talking point gives each its own moment, angle, asset and owner line, without combining independent features into one item. Split any other features that can stand alone the same way. A sentence that lists channels side by side (text, email, Slack, Teams, then web chat) is not a bundle. Rule id: split-features-never-bundle.
   - **Introduce YourProduct fresh:** every new-audience draft (email, text, Attio `draft_message`, creator brief, in-app card) introduces YourProduct using its approved public positioning and verified channels. Reserve feature-update language for existing users. Verify availability before describing a product as live. The ticker never sends anything.

9. **Team.** Keep the Board's Team section: who owns what for the next launch (YourProduct team, YourCompany marketing, agencies), what each person needs, and drafts of any ask to them (unsent, with the gratitude rule).
10. **Research and strategy.** Each tick, run one focused research pass on launch tactics (rotate topics: X launch mechanics, Product Hunt, Slack and Teams marketplace launches, founder-led launches, personalized text outreach, community seeding, creators, press). Ladder: `x_System/Skills/utilities/api/x-api/scripts/search_x.py` (official X API) and `fetch_x.py` for full posts, then Codex web search through the guarded runner in `utilities/research-routing/SKILL.md` rung 2 (exit 78 means the subscription allowance is used up: use the next source, never bare `codex exec`), HN and GitHub APIs. Add each useful tactic to the Tactics library with source link, evidence (views, results) and how it applies. Then update the Board's Strategy section: what changed and why.
10b. **Rolling launch calendar refill.** If using Google Sheets, use the owner's designated private launch calendar as the single list (example: https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit), tab Moments: one row per commitment with an owning role, contributing roles and informed roles; tab Roles says who holds each role today (holder, backup, cover dates, next holder and handover date); tab Lists holds the dropdown values; tab Open decisions holds the owner's open calls (never fill one in for them). If using the owner-pages integration, never edit dates in the page or checklist source. Both read `src/data/launch-calendar.json`, written by `scripts/launch_calendar.py`. Each Monday: (a) refill the next 14 days as new Moments rows (next free ID, Decision `Proposed`, an owning role from the Roles tab, never a person) using the weekday rhythm, drawing only from real supply: the live product.example pages, new public changelog entries (product.example/changelog), YourProduct work marked as shipped in the configured issue tracker (never a date for unshipped work), approved customer materials, public creative assets and authorized announcements. Respect the split rule (independent features get separate rows) and any value the owner set in Open decisions; leave rows that depend on an open decision as `Held`. (b) For each new row, add the missing assets as their own `Asset` rows owned by the right role, due three days before the post, and draft the X copy on the launch checklist. (c) Read last week's posts with `launch_scorecard_read.py` and log public views and replies per weekday slot on the Board; propose (never make) a format swap for any slot under the owner's chosen minimum views three weeks running. (d) Only with the owner's approval, run `python3 scripts/launch_calendar.py publish` (pulls the sheet, commits, deploys, verifies rows live) and `python3 scripts/launch_calendar.py digest`, and put the digest (each person's work for the week, read through the roster) in the Monday post to the owner's launch thread. Never send the digest to anyone else until the owner decides sharing. If the owner enables daily publishing and reporting, the LaunchAgent `com.harness.launch-calendar-daily` runs at its configured local time using `launch_calendar.py daily`: publish if the sheet changed, then a read-only drift check of the configured HubSpot Email Send Tracker, if used, against the email rows, posting only new drift to the owner's approved launch thread. Never edit the source tracker. Follow the owner's preferences on paid ad proposals. Never invent features, customers or numbers.

10c. **Keep the launch list correct, every day.** What is at stake: the team reads this list to know what to do on which day, so a wrong date, an unsorted view or a stale status sends someone to do the wrong thing. (a) Format: Date and End date are real dates, Time local time is a time (Eastern), Timing note is words only ("March 2027", "Evenings", "Any day it is ready"), never a date. Sheet validation rejects anything else. A month-level item keeps Date on the 1st and says the month in Timing note. (b) Views: the My work tab is one formula that sorts by date then time, undated rows last, and "Whole team" shows every open item. Never hand-sort and never paste values over it. (c) One write path: every job that adds rows (this ticker, the content thread, image and holiday email jobs, any future writer) calls `launch_calendar.py add FILE.json`, which validates dates, refuses a date in Timing note, assigns the next ID and skips duplicates. Single-cell edits to existing rows write with RAW for text and serial numbers for dates, never a typed date string. (d) Daily check: `launch_calendar.py daily` (8:15 AM) runs `audit --fix`, publishes the list and records audit and tracker differences in state. It never posts those findings. This human pulse verifies, ranks and converts them into at most one action.
11. **Write back.** Update the Board (`last_tick` frontmatter to this run's local time), the task file (refresh `## Current state`, add `## Research refresh YYYY-MM-DD h:mm AM/PM <local time zone>` with sources, set `verified_at`, `last_touched`), the YourProduct master plan where items moved, and the daily log entry `## [launch-ticker] h:mm AM/PM <local time zone> - Launch tick`. With the owner's approval, commit with `[launch-ticker]` and push. Verify the push landed.
11b. **Refresh the launch visual page.** If the owner uses this page and approves deployment, run `python3 __HOME__/Websites/owner-pages/scripts/build_product_launch_visual_page.py --deploy` after the write back. It reads the YourProduct launch tracker (Launch content section) and approved supporting drafts, rebuilds https://pages.example/your-page/ (every launch post as an X card, the thread, the day 1 to 7 timeline, the blog card), and only when the content changed commits, pushes and runs `./deploy.sh`. It prints `unchanged` otherwise. Then load the live URL and confirm HTTP 200. If a tracker heading the script parses was renamed, the page shows "not found in the launch tracker": fix the script's section names, never the locked post. Never post to the owner's channel just because the page rebuilt.
12. **One human push, through the gate (see "Human launch pulse").** Rank every viable move first and write only the winner. Write the push to a scratch file in this exact shape, plain words, no ids, paths or ISO dates:
    - Line 1: the one action as a bold verb line, with where and when ("**Quote-post your Friday launch on X by 6 PM today, from @owner.**"), plus at most one sentence of why with at most one number.
    - Then one copy block between separator lines, holding the one version, exact and complete.
    - Then one link that opens the right place ready to use (an X intent link with the text filled in, the exact LinkedIn page, or the staged card).
    - Optional last line: "Other versions and numbers: Launch Board" with its link.
    Then run `push_gate.py post` (flags above). Before choosing the action, check the live asset for the last ask; when it is done pass `--prev-done-evidence <url>`. Exit 2 means rewrite to the shape and retry once; exit 4 means nothing goes out this tick. Never call `notify.py` directly. A staged outbound draft counts as the one action.

## Failure handling

A blocked source (auth, quota, 403) is logged on the Board and in the task file with the exact error. Blocking errors that stop the tick go to the owner's channel via run-cron and get one line in the thread only if the owner must act. Never trigger a login or Keychain prompt.


## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `launch-ticker` (`routine_type: goal_driven`).

- **Outcome:** Close the highest-impact open YourProduct launch blockers so every launch asset and commitment ships on schedule without noise. **Owner role:** CEO (fallback: Head of Marketing). **Primary measure:** Launch blockers closed and the owner moves acted on per week. **Review horizon:** 7 days. **Harm if stalled:** Launch day slips or critical launch channels go live incomplete.
- **Move:** Read calendar audit/drift state and live asset status first, prepare the single highest-priority move completely (draft, copy, or unblock packet), stamp `last_tick` in `Efforts/YourProduct/Launch Board.md`, and push only that one move through `push_gate.py`. Never post raw rows, internal IDs, or status recaps.
- **Experiment:** When the best launch-messaging angle, channel sequence, or hook is uncertain, log one bounded experiment in `state/experiments.jsonl` with `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`. Never publish, send, spend, touch launch videos, or bypass `push_gate.py` and existing approval gates.
- **Learning:** Before each run, read `state/pulse-learning.jsonl` and every reply in the owner's channel since the last run. Mark the prior move `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; change move selection after two repeated ignored or successful results.
- **Discovery:** Inspect live launch trackers, inbox, Slack, Teams, calendar, and public assets by what they hold across up to 3 rounds to verify whether blockers moved, and record newly productive sources.
- **Output:** Post at most one human push (one action, one version, one link) to the owner's channel exclusively via `push_gate.py`. Stay silent if nothing deserves the owner's attention.
