---
name: wellness
description: Health tracking, biomarkers, supplements, fitness, injury management, medical appointments, and preventative screening for the owner's longevity protocol.
argument-hint: review, supplements, injuries, appointments, scan [type]
user-invocable: true
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, WebSearch
version: 1.0
last_updated: 2026-03-01
exportable: true
---

# Skill: Wellness

Tracks and manages all aspects of the owner's health: biomarkers, supplements, fitness, injuries, medical appointments, and preventative screening. Provides health status reviews, surfaces upcoming medical actions, and maintains continuity across providers.

## Dependencies

- `x_System/Skills/vault-ace/SKILL.md` - filing and tagging rules
- `x_System/Skills/task-management/SKILL.md` - health task creation
- `x_System/Skills/utilities/api/google-calendar-api/SKILL.md` - appointment scheduling
- `x_System/Skills/utilities/api/gmail-api/SKILL.md` - medical correspondence

## Vault Locations

- `Efforts/Personal/Wellness/` - main wellness folder (scans, protocols, tracking)
- `Efforts/Tasks/Active/` - health-related tasks (screenings, follow-ups, rehabilitation)
- `Atlas/People/` - medical providers (primary care and physical therapy)
- `Atlas/Reference/` - insurance, medical reference files

## Commands

### /personal/wellness review
Full health status review. Reads all wellness files and presents:
1. **Biomarker summary** - latest blood work, key numbers vs targets
2. **Active protocols** - current supplement stack, dosages, rationale
3. **Injury status** - open injuries, PT progress, restrictions
4. **Upcoming actions** - pending scans, appointments, follow-ups
5. **Screening schedule** - next due dates for each screening type

### /personal/wellness supplements
Display current supplement stack with dosages, timing, and rationale. Flag any that need reordering or dose adjustment based on latest labs.

### /personal/wellness injuries
Review injury history and current status. Cross-reference with PT notes and surface patterns associated with activities or posture.

### /personal/wellness appointments
Check calendar and tasks for upcoming medical appointments. Surface overdue follow-ups.

### /personal/wellness scan [type]
Process a new scan result. Types: `blood`, `mri`, `cardiac`, `cancer`. Creates a structured note in Efforts/Personal/Wellness/ with comparison to previous baselines.

## Biomarker Targets

Example tracking template. Populate values and individual targets from the owner's records. Flag when out of range.

| Marker | Current | Target | Status |
|--------|---------|--------|--------|
| <marker and unit> | <latest result and date> | <target agreed with the doctor> | <in or out of range> |

## Current Supplement Stack (populate from confirmed records)

| Supplement | Dose | Timing | Rationale |
|-----------|------|--------|-----------|
| <supplement> | <confirmed dose> | <timing> | <documented rationale> |






## Screening Schedule

| Screening | Last Done | Frequency | Next Due |
|-----------|-----------|-----------|----------|
| Blood work | <date> | <agreed interval> | <due date> |
| Follow-up labs | <date> | <agreed interval> | <due date> |
| Imaging | <date> | <agreed interval> | <due date> |
| Comparison study | <date> | <agreed interval> | <due date> |
| Specialist follow-up | <date> | As advised | <link to private report> |


| Pending screening | Not yet completed | <agreed interval> | <review date> |


## Injury Tracking Patterns

Track recurring injuries by body region, activity and relevant history:

1. **Body region** - affected side, symptoms and documented findings
2. **History** - onset, previous episodes and recurrence dates
3. **Context** - activities and circumstances surrounding each episode
4. **Progress** - changes in symptoms and functional limitations
5. **Care** - relevant assessments and provider instructions
6. **Follow-up** - next review and outstanding actions

Compare episodes for recurring activity or posture patterns. Record the physical therapist's documented treatment focus.

## Medical Infrastructure

- **PCP:** Link to the private primary care provider record.
- **Insurance:** Link to the private insurance record.
- **PT:** Link to private physical therapy provider records.
- **Gym:** Record facilities and training preferences privately.
- **Imaging:** Link to private imaging provider records by specialty.

## Fitness Protocol

- Strength: Record the current weekly schedule.
- Cardio: Record frequency, preferred activities and any restrictions.
- Primary sport: Track participation, benefits and injury patterns.
- PT exercises: Record prescribed exercises and frequency.
- Diet: Record current dietary goals and preferences.

## Rules

- **AUTO-CREATE WELLNESS ENTRY (STANDING RULE):** Any message from the owner reporting a bodily sensation, symptom, injury, or physical activity (training, gym, surf, physio, soreness, pain, tweak, or similar) MUST result in an automatic wellness entry created at `Efforts/Personal/Wellness/<year>/<slug>-<YYYY-MM-DD>.md` in the same turn. Do NOT merely offer to create it; do it proactively. Use this entry format: frontmatter with `date` and `tags: [Personal/Wellness, ...]`, then sections: What Happened (mechanism and context), Context block (see below), Symptoms (bullets), Likely Issue (reasoned read, not medical advice), Plan (bullets), Red Flags: Escalate to Physio or Doctor If (bullets), Follow-Up (checkbox tasks). Always end with `[[Wellness]]` backlink. This rule applies to cx-chat workers, triage, and any other skill.
- **CAPTURE CONTEXT ON EVERY ENTRY (STANDING RULE):** Every wellness entry MUST include a `## Context` block capturing the clinically useful surrounding facts, because these are what a doctor asks about and what reveals patterns over time. Fill each field when known, mark it `not captured` or `unconfirmed, confirm` when not, and NEVER block entry creation to chase a field. Capture: date + time of day; **location** (city; infer from timezone/calendar/travel signals and label the inference, e.g. "<city> (inferred), unconfirmed"); recent travel status; recent food/drink over the last ~24h (matters for hydration and digestion); sleep quality; exercise that day/recent; current stress level and notable stressors (cross-reference the day's work context); medications/supplements (use the latest confirmed private record and flag any uncertainty); and symptom specifics relevant to the report. When location cannot be established from signals, note it as unconfirmed and ask the owner to confirm.
- Always check Efforts/Personal/Wellness/ and health-related tasks before answering health questions
- When processing scan results, compare against previous baselines in vault
- Flag upcoming or overdue screenings in every review using the current private screening schedule
- When creating health tasks, tag with `Wellness` and appropriate priority
- Never give medical advice. Present data, flag concerns, suggest discussing with PCP
- Cross-reference injury patterns with activity log (including relevant activities from the travel skill)
- Update biomarker table when new labs arrive

## Wellness Goal System

Discord-anchored daily goal loop. The configured private wellness thread is the intake surface; the vault is the source of truth.

**Components:**
- `Efforts/Personal/Wellness/Goals.md`: active goals with set-date and status. Sections: Active Goals, Completed Goals, Dropped Goals. Goal line format: `- [ ] <goal> (set: YYYY-MM-DD, target: <date or ongoing>)`.
- Daily log `Efforts/Personal/Wellness/<year>/wellness-log-YYYY-MM-DD.md` (existing convention) gains two sections when the owner reports: `## Goals for Today` (bullets, their stated goals for that day) and `## Yesterday` (bullets, what they did).
- Morning prompt: `x_System/Skills/personal/wellness/scripts/morning_prompt.py`, run hourly by launchd `com.harness.wellness-morning-prompt`. Deterministic, no LLM. Posts once daily at the configured hour in `morning_prompt_config.json` (timezone-aware; edit `timezone` in the config when the owner's timezone changes, no reload needed). The prompt asks "What are your goals for today? What did you do yesterday?" and recaps yesterday's stated goals plus standing Active Goals.

**Activity prefill:** before posting, the morning prompt runs `scripts/activity_prefill.py` for yesterday. It reads configured accounts' calendar events and confirmation emails (sports bookings, physical therapy, gym sessions and similar activities), writes matches into yesterday's log under `## Detected Activity (auto)` (auto-creating the log), and lists them in the prompt for the owner to confirm. Source failures are named in the prompt as unverified, never silently dropped. Any worker logging a day's activity must also check that day's calendar and email (Gmail connector is a fallback for personal mail) and take times and locations from those sources.

**Worker protocol (any worker handling the owner's reply in the configured wellness thread):**
1. Parse the reply into: new goals, goal status changes (done/dropped/progress), and what they did (yesterday or today).
2. Update `Goals.md`: add new goals to Active Goals with `(set: <today>)`; move finished ones to Completed with `(done: <date>)`; move abandoned ones to Dropped with a one-line reason.
3. Create or update that day's `wellness-log-YYYY-MM-DD.md` (auto-create per the standing rule below, including the Context block): write their stated goals under `## Goals for Today` and their report of what they did under `## Yesterday` (or the day's activity into What Happened if it is a symptom/activity report).
3b. **Backdated reports:** when they report past days ("activity A on Wednesday and Saturday, activity B on Thursday last week"), resolve each weekday to its absolute date ("last week" = the Mon to Sun week before today, local time) and write each session into THAT day's own log, never as lines under today. Run `activity_prefill.py --date <day> --dry-run` per day for times and venues. Never invent durations or details. If a Weekly Wellness Review already covers that week, append a dated `## Update` line with the corrected totals so the weekly numbers stay true.
4. Confirm briefly in the thread, using the plain-language style below. Goals logged, status changes made, one-line nudge if a standing goal has had no progress reported for 3+ days.

## How to Write Wellness Updates

Every message posted into the wellness thread must be written so the owner can forward it straight to their physio, their doctor, or a friend without rewriting it first. Assume a non-technical reader.

Rules:
- Write it as a note to a person, not a system receipt. Lead with what happened to their body and what it means, not with what the system did.
- Banned from the thread: file paths, folder names, file names, internal issue identifiers (ISSUE-01, ISSUE-02), section headings from the vault, script or job names, config keys, exit codes, "logged to", "updated in place", "registry", "frontmatter".
- Say the plain-English version instead: "saved it", "added it to your notes", the affected body region instead of an internal issue identifier.
- Keep it short. Two to four sentences. One useful observation or suggestion is welcome; a list of everything the system touched is not.
- No jargon unless the owner used the word first. If a muscle or condition name is genuinely useful, say it once and explain it in a few words.
- Never make them do cleanup work on our output. If they would have to rewrite it before sending it on, it is wrong.

Example, before and after:

Too technical:
"Logged to wellness-log-YYYY-MM-DD.md. Activity completed with mild stiffness. Updated ISSUE-01 and the corresponding registry entry."

Friendly:
"Saved today's session. You felt good overall and noticed a little stiffness afterward. You've mentioned that a few times after this activity, so it may be worth bringing up with your physio."

The vault file names and issue codes still get used behind the scenes. They just never appear in the message.

The morning prompt script parses `## Goals for Today` from yesterday's log and `## Active Goals` from Goals.md, so keeping those exact headings and bullet formats is load-bearing.

## Triage Integration

During email triage, activate this skill for:
- Medical appointment confirmations or reminders
- Lab results or imaging reports
- Insurance EOBs or claims
- Pharmacy/supplement order confirmations
- PT appointment scheduling

Route to appropriate action: create task, update calendar, file to Wellness folder.

## Related

- [[personal/travel]] - travel and activity-related injury correlation
- [[task-management]] - health task lifecycle
- [[google-calendar-api]] - appointment scheduling
- [[personal/insurance-claim]] - health insurance claims (if applicable)
