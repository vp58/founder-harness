# All Hands: daily prep push (contract)

Job: `all-hands-prep` (LaunchAgent `com.harness.all-hands-prep`). Runs at 9:00 AM strictly bounded to the 7 days before this month's Monthly All-Hands Meeting (exits silently outside that window and after the meeting).
Use the configured monthly all-hands preparation thread on Discord only with the owner's approval.
Skill: `x_System/Skills/yourcompany/all-hands/SKILL.md`. Monthly builder mode runs at 5:00 AM on the 1st and builds the owner's 3 slides in a private copy.

## Why

Send daily preparation reminders during the configured window until the meeting is complete.

Every day from the 1st of each month until that month's all hands meeting has happened, this job pushes the owner's all-hands section forward. After the meeting it stays silent until the next 1st.

## What a run does, in order

1. `bash x_System/Scripts/safe-pull.sh`.
2. **Find this month's meeting on the live calendar.** Work account, `x_System/Scripts/gws-acct work calendar events list` on `primary` from the 1st to the end of the month, `q` "All-Hands", `singleEvents` true. The meeting is the event titled "Monthly All-Hands Meeting" (not "Overage", not "All Hands Prep"). If the calendar cannot be read, say so in the post and use the date the skill or your leadership channel gives, labelled unverified.
3. **Stop silently** (post nothing, exit 0) if the meeting's end time has passed, or if the meeting was cancelled. The all hands is complete once it has happened.
4. **Read the state, fresh, every run:**
   - The thread transcript (or its archived copy), from the 1st onward: open questions the builder asked, and every answer the owner gave since.
   - The owner's private copy for this month and its last edit.
   - The shared deck for this month ("<Month YYYY> (<prior month> data) Monthly All Hands"): does it exist yet, and do the owner's 3 slides already sit in it (export the text read-only and compare)? Never write to it.
   - Anything new since the builder ran (Slack and Teams, last 24 hours) that changes a line on the 3 slides: a new customer, a deal moved, a fresh number. Verify at source before using it.
5. **Do the work before posting.** If the owner answered a question, apply it to the private copy with `section_slides.py set` (text only, the skill's rules), then show the changed lines. If a fresh fact beats a weaker line, rewrite that line in the private copy and say which line changed and why. Never touch the live deck.
6. **Post to the thread, action-first.** A run with no new move for the owner still posts one short line, to maintain the daily reminder cadence: days left, and the single next move.

## Post template (Discord, scannable)

Line 1: `All hands in N days (Weekday Mon D, time ET). Your section: <state in 5 words>.`

**Your moves today** (each one a tap, a word or a paste):
- The one most important move, with the deep link (private copy, the shared deck, the slide).
- Each open question with the default the run already picked: "Reply X to change it, otherwise I keep Y."

**Changed since yesterday** (only lines the run itself edited in the private copy, with the reason). Omit the section when nothing changed.

Banned: recaps of what happened, "no change", re-listing answered questions, nags with no link.

## Rules that still apply

Never write to the live shared deck (the owner pastes their slides themselves). No renewals or expansions. No repeats from earlier months. No new formatting. Every number verified at source and every line credits people. Read-only on Slack, Teams, Gmail, calendar and CRM. Never send anything outside this thread. No em dashes. Plain-English explainers for any term the owner might not know.

## Active-agent contract

Loads `x_System/Skills/thinking/proactive-skill-design/SKILL.md` first. Applies to `all-hands-daily-reminder` (`routine_type: goal_driven`).

- **Outcome:** Close remaining CEO All-Hands prep blockers ahead of each month's meeting without nagging after the meeting passes. **Owner role:** CEO (fallback: Operations Lead). **Primary measure:** Days before All-Hands that CEO slides are verified and approved. **Review horizon:** 30 days (monthly All-Hands cycle). **Harm if stalled:** All-Hands prep drifts until the morning of the meeting.
- **Move:** Check the live work calendar first, exit silently if this month's meeting already passed, otherwise prepare the single next move with defaults and deep links.
- **Experiment:** When testing countdown timing or default-decision framing for faster slide sign-off, log one bounded experiment in x_System/Skills/yourcompany/all-hands/state/experiments.jsonl (never touch live decks). Required fields: `hypothesis`, `baseline`, `changed_variable`, `primary_measure`, `guardrail_measure`, `review_date_or_min_sample`, `stop_rule`, and `result_and_next_decision`.
- **Learning:** Before each run, read x_System/Skills/yourcompany/all-hands/state/active-agent-learning.jsonl and the owner's channel replies since the last run. Mark prior moves `used`, `ignored`, `corrected`, `successful`, `failed`, or `still_running`. Apply direct corrections immediately; update playbook rules after two repeated results.
- **Discovery:** Check live work calendar, private slide copy, Slack, and thread replies across up to 3 rounds to verify open blockers.
- **Output:** Post one concise daily push with days left, next move, and deep links to the owner's channel; exit quietly once done or after the meeting.
