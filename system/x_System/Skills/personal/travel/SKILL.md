---
name: travel
description: Travel logistics automation. Any travel-related email triggers live status pulls, calendar event creation/updates, and proactive alerts. Covers flights, trains, hotels, and ground transport.
argument-hint: [flight-email-id or "process" to scan for recent bookings]
user-invocable: true
allowed-tools: Read, Write, Edit, Bash, Glob, Grep
version: 2.1
last_updated: 2026-12-22
exportable: true
---

# Skill: Travel

Automates travel logistics end-to-end. Any travel-related email triggers this skill, not just initial bookings. Every trigger pulls live data (flight status, terminal/gate, weather) and updates calendar events accordingly.

## One home for trips

Every trip goes in one place: the `Trips` tab of the owner's travel spreadsheet, sorted by start date. The calendar, the flight log and the list of countries follow from it. Attachments go to Google Drive, with the link in the trip's row. Do not start a second list in a note.

## Triggers

This skill activates in two ways:

1. **Triage trigger:** During triage, activate when an email matches ANY travel category: booking confirmations, check-in notifications, status updates, gate changes, ground transport, hotels, or travel disruption. See `reference/trigger-patterns.md` for the full list of subject patterns, sender domains, and categories.

2. **Morning pulse trigger:** Runs daily as part of the morning pulse. Scans email and calendar for flights in the next 14 days, creates pre-flight calendar events if missing, updates flight status, and reports in the Daily Brief. See "Daily Flight Scan" section below.

## Live Status Pull (runs on EVERY trigger)

Every time this skill is triggered, perform a live data pull: identify flights from the email, pull FlightStats status + weather, compare with existing calendar events, update if changed, and report in daily brief.

See `reference/live-status-pull.md` for the full procedure (FlightStats URLs, weather lookup, change detection, update logic).

## Flight Confirmation Processing

When a flight booking is detected (first-time processing):

### 1. Extract flight details
Parse the email for: airline and flight number, departure/arrival airports, times with timezones, confirmation number, seat, cabin class, booking cost, terminal/gate (if available).

### 2. Create calendar events
Create three events per flight:
1. **Travel to [Airport]**: personal calendar, 3h before departure, 1h duration, every connected mailbox as attendees
2. **Check-in: [Airline] [Flight]**: personal calendar, 2h before departure, ends at departure, includes lounge info
3. **Flight to [City]**: duplicate directly onto work calendar (Gmail auto-created events can't be shared)

See `reference/calendar-events.md` for event templates, multi-account attendee setup, timezone handling, API code samples, and duplicate detection.

### 3. Lounge access lookup
After determining the departure airport and terminal, look up lounges the traveler can access through their cards, memberships, airline status or ticket. Check eligibility for the flight and rank eligible options by the traveler's preferences and convenience. Include them in the Check-in event description.

See `reference/lounge-access.md` for the full Centurion/Escape location tables, lookup process, and calendar formatting.

## Triage Integration

**IMPORTANT:** This skill must be invoked during triage for ANY booking confirmation. Do not just archive the email. Always run the full processing chain: extract details, create all 3 calendar events (Travel to, Check-in, Work calendar duplicate), log to Airtable, run live status pull, and, when someone is traveling with the owner, draft their note and stage it as an Approve card (`request_approval.py --no-wait --send-operation gmail_send`). Do every step, but never send that note: it goes out only when the owner taps Approve on the exact draft. The work is complete once the card is staged.

Any travel-related email triggers this skill during triage. The response depends on the email type:

### New booking
1. Process email through normal triage (daily brief Confirmations + archive)
2. Run full Flight Confirmation Processing (extract details, create calendar events)
3. Run Live Status Pull (flight status, terminal/gate, weather)
4. Add to daily brief: "Calendar events created: Travel + Check-in. [Status summary]"

### Check-in notification
1. Process email (daily brief Notifications + archive)
2. Run Live Status Pull (refresh terminal/gate, get latest status and weather)
3. Update existing calendar events with any changes
4. Add to daily brief: "Check-in open for [flight]. [Status: On time / Delayed X min]. [Weather summary]"

### Status update / gate change / delay
1. Process email (daily brief Notifications + archive)
2. Run Live Status Pull
3. Update calendar events (shift times if delayed, update gate/terminal, add cancellation notice)
4. Add to daily brief with change details: "Flight [XX]: [change description]"

### Day-of-travel triage
When triage runs on a day with upcoming flights (check calendar for "Travel to" or "Check-in" events today):
1. Automatically run Live Status Pull for all flights today, even if no new travel email arrived
2. Report status in daily brief: "Today's travel: [Flight] [Status] [Weather at departure/arrival]"

## Daily Flight Scan (Morning Pulse Integration)

This section runs every morning as part of the morning pulse, with the calendar. It proactively finds and prepares for upcoming flights.

### Scan Process

1. **Search email (every connected mailbox) for flight bookings in the next 14 days.** Query Gmail for airline confirmation emails, boarding passes, check-in reminders, and itinerary updates. Look for sender domains matching `reference/trigger-patterns.md` airline patterns. Also check calendar events containing "flight", "Travel to", "Check-in", or airline names.

2. **For each flight found in the next 14 days:**
   - Run Live Status Pull (flight status, terminal/gate, weather forecast)
   - Check if all 3 required calendar events exist (Travel to Airport, Check-in, Work calendar duplicate)
   - If any events are missing, create them using the Flight Confirmation Processing flow
   - Check if Airtable flight log entry exists; create if missing
   - Check if Personal Travel Spreadsheet entry exists; create if missing

3. **Create pre-flight preparation events.** For flights in the next 7 days that don't already have prep events:
   - **Pack for [Destination]**: personal calendar, evening before departure (7 PM to 8 PM local), description includes weather forecast at destination and trip duration
   - **Pre-flight checklist: [Flight]**: personal calendar, morning of departure (2h before "Travel to Airport" event), description includes: passport/ID check, boarding pass downloaded, lounge info, ground transport to airport confirmed, devices charged

4. **Give it to the morning brief.** Its format is `x_System/Skills/triage/reference/daily-brief.md`:
   - A delay, a cancellation or a gate change today or tomorrow goes under `## Exceptions`
   - Something only the owner can do in the next 48 hours, such as check-in, goes under `## Needs you`
   - Other flights in the next 14 days go under `## Good to know`, one line each with status and weather
   - No flights means no line

## Countries Visited Database

Track every country the owner has visited. Updated automatically when new flight bookings are processed.

### Storage

- **Primary:** Reference file at `x_System/Skills/personal/travel/reference/countries-visited.md`
- **Secondary:** Google Sheets tab "Countries Visited" in the Personal Travel Spreadsheet (sheet ID: `GOOGLE_FILE_ID`)

### Reference File Format

```markdown
# Countries Visited

| Country | First Visit | Last Visit | Visit Count | Cities |
|---------|------------|------------|-------------|--------|
| Country A | 2022 | 2025 | 3 | City 1, City 2 |
| Country B | 2023 | 2026 | 5 | City 3, City 4 |
| Country C | 2025 | 2026 | 1 | City 5 |
...
```

### Auto-Update Logic

When processing a new flight booking:
1. Resolve the destination airport's country from IATA code
2. Check if the country exists in `reference/countries-visited.md`
3. If new country: add row with First Visit = flight date, Visit Count = 1, Cities = destination city
4. If existing country: increment Visit Count, update Last Visit date, add city if not already listed
5. Sync the same update to the Google Sheets "Countries Visited" tab

### Backfill

Historical data should be backfilled from:
- Airtable Flights table (`<FLIGHTS_TABLE_ID>`)
- Personal Travel Spreadsheet trip tabs (by year)
- Calendar entries with travel events
- Vault journal entries mentioning travel

Run backfill as a one-time task, then rely on auto-update for new trips.

## Important Dates Check

When adding or modifying trips, always cross-reference against known important dates and flag conflicts or overlaps. This includes birthdays, anniversaries, holidays, and any other personal milestones stored in memory. If a trip overlaps an important date, note it in the output so the user can decide whether to adjust.

Known important dates:
- [Month Day]: The owner's birthday (and other personal milestones from memory)

## Personal Travel Spreadsheet Sync (Mandatory)

For any travel-related update, never stop at note or calendar updates. You must also update the Personal Travel spreadsheet:

- Spreadsheet: https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit
- Sheet/tab: `Trips` (and year tabs when relevant)
- Sheet ID (for API sort operations): `<TRIPS_SHEET_ID>`

### Who field
The "Who" field tracks only the travelers designated for the personal travel spreadsheet. Use the sheet's configured values for each traveler or `Both` if two designated travelers are traveling together. Never include other people's names in this field.

### Sort order
The Trips sheet must always be sorted by Start Date ascending. After every append or update, run a `sortRange` batchUpdate on the sheet (startRowIndex: 1 to skip the header) sorting by column A ascending. Never leave new rows appended out of order.

Apply this to all travel changes, including:
- New trip bookings
- Hotel confirmations or changes
- Flight changes, delays, cancellations, and rebookings
- Date changes and location changes
- Confirmation numbers and key logistics updates

Minimum fields to sync when available:
- Start Date, End Date, Trip, Who, Status, Location
- Flights, Accommodation, Notes
- Supporting links (email, booking page, or internal source link)

Completion gate:
- Do not mark a travel workflow complete until spreadsheet sync is done and verified.

## Airtable Flight Log

Every confirmed flight booking must be logged to the **Personal Tracking Database** in Airtable.

- Base: `<AIRTABLE_BASE_ID>`
- Table: `<FLIGHTS_TABLE_ID>` (Flights)
- People table: `<PEOPLE_TABLE_ID>`

### Field IDs

| Field | ID | Type |
|-------|----|------|
| Date | `<FLD_DATE>` | date |
| From (Airport) | `<FLD_FROM_AIRPORT>` | linked record -> Airports |
| To (Airport) | `<FLD_TO_AIRPORT>` | linked record -> Airports |
| Airline | `<FLD_AIRLINE>` | linked record -> Airlines |
| Notes | `<FLD_NOTES>` | text |
| Frequent Flyer Program | `<FLD_REWARDS_PROGRAM>` | linked record -> Rewards Programs |
| People Traveling With | `<FLD_PEOPLE>` | linked record -> People |
| Boarding Pass | `<FLD_BOARDING_PASS>` | URL |

### Known Record IDs

**People:** the owner `<REC_OWNER>`, a designated travel partner, if any `<REC_PARTNER>`
**Airlines:** Example Airline `<REC_AIRLINE>`
**Key Airports:** AAA `<REC_AIRPORT_1>`, BBB `<REC_AIRPORT_2>`, CCC `<REC_AIRPORT_3>`

If an airport is missing from the Airports table, create it first with: `ident`, `name`, `iso_country`, `municipality`, `iata_code`, `scheduled_service`.

### Linked Record Format (CRITICAL)

Airtable MCP linked fields require a **flat array of string record IDs**, NOT objects with `id` property:

```json
// CORRECT
"People Traveling With": ["recExampleOwner01", "recExampleGuest02"]

// WRONG (silent failure, no error but field not set)
"People Traveling With": [{"id": "recExampleOwner01"}]
```

### Logging Steps

On every new booking:
1. Look up airport record IDs (Airports table, filter by `iata_code`)
2. Look up airline record ID (Airlines table)
3. Create flight record with date, from, to, airline, notes (seat + conf # + price)
4. Link travelers via "People Traveling With". Include the owner, any designated travel partner and other travelers only if they are traveling.
5. Use flat string array format (see above)

### DMV & Vehicle Tracker

Track vehicle registration, title transfers, plate surrender, and DMV tasks:
- **DMV & Vehicle Registration Tracker** (Google Sheets): https://docs.google.com/spreadsheets/d/GOOGLE_FILE_ID/edit
- Example items tracked: registration renewals, title transfers, and plate surrender steps

When a new DMV action is completed (title signed, plates surrendered, vehicle registered), update the relevant row status in this sheet.

## Car Rental and Turo Prices

For any car rental or Turo price question, follow `reference/car-rental-prices.md`. `scripts/turo_prices.py` reads live Turo totals for exact dates. Read-only: The owner books and pays.

## Error Handling

| Failure Mode | Detection | Recovery |
|-------------|-----------|----------|
| Flight not found | Live status source returns empty results | Use booking email data as-is, skip live status |
| Airtable write failure | MCP tool returns error | Log flight details in daily note as fallback, retry later |
| Airtable base full | `TOO_MANY_RECORDS_IN_BASE` (e.g., when unused airport rows exhaust the plan's record cap) | Do not retry or upgrade the plan. Log in the daily note. Room needs the owner's OK to delete airports no flight uses |
| Calendar event creation failure | API returns error | Retry once. If still failing, present manual event details to user |
| Token expired | 401 on Calendar/Gmail API | Run auth script, retry |

## Future Capabilities (not yet implemented)

- Packing list generation based on destination and trip length
- Ground transport booking reminders (Uber/Lyft to airport)
- Return flight detection (pair outbound + inbound)
- Trip grouping (multiple flights = one trip, create a trip note in vault)
- Hotel check-in/check-out calendar blocks
- Timezone adjustment notes for multi-timezone trips
- TSA PreCheck / CLEAR reminders
- Train status lookups (Amtrak API)
- Airport security wait time estimates

[[Work]]
