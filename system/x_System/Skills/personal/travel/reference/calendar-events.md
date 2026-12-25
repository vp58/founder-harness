# Travel Skill: Calendar Events
# Reference file for x_System/Skills/personal/travel/SKILL.md
# Covers event creation, multi-account setup, timezone handling, and duplicate detection

## Event 1: "Travel to [Airport Code]"

- **When**: 3 hours before departure time, duration 1 hour
- **Summary**: `Travel to [Airport Code]`
- **Description**:
  ```
  Flight: [Airline] [Flight Number]
  Route: [Departure City] ([Dep Airport]) -> [Arrival City] ([Arr Airport])
  Departure: [Time] [Timezone]
  Arrival: [Time] [Timezone]
  Confirmation: [Confirmation Number]
  Seat: [Seat]
  Terminal: [Terminal, if known]
  ```
- **Location**: [Departure airport name]
- **Reminders**: 15 minutes before

## Event 2: "Check-in: [Airline] [Flight Number]"

- **When**: 2 hours before departure time, duration 2 hours (ends at departure time)
- **Summary**: `Check-in: [Airline] [Flight Number]`
- **Description**:
  ```
  Confirmation: [Confirmation Number]
  Check-in at: [Airline check-in URL if known]

  Flight: [Departure City] -> [Arrival City]
  Departs: [Time]
  Seat: [Seat]
  Terminal: [Terminal, if known]

  Lounge: [Best available lounge + terminal]
  Alt: [Other options if available]
  ```
- **Location**: [Departure airport name]
- **Reminders**: 15 minutes before

## Event 3: "Flight to [City]" (work calendar duplicate)

Gmail auto-created flight events ("fromGmail" type) cannot have attendees added via API. To ensure the flight appears on the work calendar, create a duplicate directly on `you@company.example`:

```bash
x_System/Scripts/gws-acct work calendar events insert --params '{"calendarId": "primary"}' --json '{
  "summary": "Flight to [City] ([Airline] [Flight Number])",
  "description": "Flight details...",
  "location": "[Departure airport]",
  "start": {
    "dateTime": "[departure_time]",
    "timeZone": "[tz]"
  },
  "end": {
    "dateTime": "[arrival_time]",
    "timeZone": "[tz]"
  },
  "reminders": {
    "useDefault": false,
    "overrides": [{"method": "popup", "minutes": 15}]
  }
}'
```

## Multi-account attendee setup

Add both `you@personal.example` and `you@company.example` as attendees to Travel and Check-in events so they appear on both calendars. Use `sendUpdates: none` to avoid sending invitation emails.

```bash
# Create event on personal calendar with both attendees
x_System/Scripts/gws-acct personal calendar events insert --params '{"calendarId": "primary", "sendUpdates": "none"}' --json '{
  "summary": "Travel to [Airport Code]",
  "attendees": [
    {"email": "you@personal.example", "responseStatus": "accepted"},
    {"email": "you@company.example", "responseStatus": "accepted"}
  ],
  "start": {"dateTime": "...", "timeZone": "..."},
  "end": {"dateTime": "...", "timeZone": "..."}
}'

# Update existing event to add attendees
x_System/Scripts/gws-acct personal calendar events patch --params '{"calendarId": "primary", "eventId": "EVENT_ID", "sendUpdates": "none"}' --json '{
  "attendees": [
    {"email": "you@personal.example", "responseStatus": "accepted"},
    {"email": "you@company.example", "responseStatus": "accepted"}
  ]
}'
```

Always auto-accept from **both** accounts:
1. Set `responseStatus: accepted` for both attendees when creating/updating on the personal calendar
2. Then accept from the work calendar side:

```bash
# Find the event on work calendar
x_System/Scripts/gws-acct work calendar events list --params '{
  "calendarId": "primary",
  "timeMin": "...",
  "timeMax": "...",
  "q": "Travel to",
  "singleEvents": true
}'

# Accept from work calendar
x_System/Scripts/gws-acct work calendar events patch --params '{"calendarId": "primary", "eventId": "EVENT_ID", "sendUpdates": "none"}' --json '{
  "attendees": [
    {"email": "you@personal.example", "responseStatus": "accepted"},
    {"email": "you@company.example", "responseStatus": "accepted"}
  ]
}'
```

Setting responseStatus from the organizer side alone is not enough. Each account must accept using its own credentials.

## Timezone handling

- Parse the departure time from the email, including timezone
- Calendar events use the timezone of the **departure city**
- Common airport timezone map:
  - LAX, SFO, SJC, PDX, SEA -> America/Los_Angeles
  - DEN -> America/Denver
  - ORD, MDW -> America/Chicago
  - JFK, LGA, EWR, BOS, PHL, IAD, DCA, MIA, FLL, MCO, ATL -> America/New_York
  - LHR, CDG -> Europe/London / Europe/Paris
  - BCN -> Europe/Madrid
  - SYD, MEL -> Australia/Sydney / Australia/Melbourne

## Calendar API Reference

```bash
# Create event
x_System/Scripts/gws-acct personal calendar events insert --params '{"calendarId": "primary"}' --json '{
  "summary": "Travel to [Airport Code]",
  "description": "Flight details here",
  "location": "[Departure Airport]",
  "start": {
    "dateTime": "2030-01-15T14:00:00-08:00",
    "timeZone": "America/Los_Angeles"
  },
  "end": {
    "dateTime": "2030-01-15T15:00:00-08:00",
    "timeZone": "America/Los_Angeles"
  },
  "reminders": {
    "useDefault": false,
    "overrides": [{"method": "popup", "minutes": 15}]
  }
}'
```

## Duplicate detection

Before creating events, check if similar events already exist within 1 hour of the target times. If a "Travel to" or "Check-in" event already exists for the same flight, skip creation and note it.

```bash
# Check for existing events in time window
x_System/Scripts/gws-acct personal calendar events list --params '{
  "calendarId": "primary",
  "timeMin": "...",
  "timeMax": "...",
  "q": "Travel to LAX",
  "singleEvents": true
}'
```

## Terminal and gate lookup

Terminal/gate data comes from the Live Status Pull. At booking time, run the live pull and include a note: "Terminal/gate info as of [date]. Verify before departure."

On subsequent triggers (check-in emails, status updates, day-of-travel triage), the live pull automatically refreshes terminal/gate data and updates calendar events if anything changed.
