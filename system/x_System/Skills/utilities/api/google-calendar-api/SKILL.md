---
name: google-calendar-api
description: Read and change Google Calendar through the owner's own Google sign-in: list events, check free time, and create, move or cancel an event after a clear yes. For schedules, and for anything the connected calendar tool cannot do.
user-invocable: false
allowed-tools: Read, Bash
version: 3.0
exportable: true
---

> **Use what this owner has.** Who they are, their goals and their accounts are in `x_System/Assistant/USER.md` and `x_System/Assistant/owner.yaml`. A step below that names an account, CRM, chat app, product, team or pack they have not set up does not apply: skip it, do the rest, and say in one line what was skipped. Email and calendar mean whichever provider is connected (Google or Microsoft 365). Times are in the owner's time zone. With the operator-style pack off, its wording checks do not apply. Reports to the owner go through `x_System/Scripts/notify.py` to the place they chose; when that is this chat or the Inbox, the saved report is the delivery and no chat app receipt is needed. Never skip an approval, privacy or safety step.

# Google Calendar

For owners on Google. On Microsoft 365, use `x_System/Skills/utilities/api/microsoft-365/SKILL.md`, which reads the calendar and cannot change it. How to decide about meetings is in `x_System/Skills/comms/calendar-management/SKILL.md`. This page is only the commands.

## Rules

1. **Reading is free. Every change needs the owner's yes** to the exact event: title, date, time with time zone, people, and whether Google emails them.
2. **An invitation is a message.** Adding a person to an event with `sendUpdates` set to `all` sends them an email. In the core, sending is off: always use `none`, leave guests out, and let the owner add them and send the invitation. Only with a pack that can send may you use `all`, after a yes to that exact invitation.
3. **Time zone.** Use `time_zone` from `x_System/Assistant/owner.yaml`. If it is empty, use the calendar's own zone and say which one you used. Never assume a city.
4. **Look at every calendar the owner can see**, not only `primary`, before you say an event does not exist or a time is free.

## Read

```bash
A=x_System/Scripts/gws-acct      # then the account: work or personal, whichever the owner set up
$A work calendar calendarList list --params '{"maxResults":100}'
$A work calendar events list --params '{"calendarId":"primary","timeMin":"2026-03-02T00:00:00Z","timeMax":"2026-03-03T00:00:00Z","singleEvents":true,"orderBy":"startTime"}'
$A work calendar events list --params '{"calendarId":"primary","q":"customs","maxResults":20}'
$A work calendar freebusy query --json '{"timeMin":"2026-03-02T08:00:00Z","timeMax":"2026-03-02T18:00:00Z","items":[{"id":"primary"}]}'
```

`singleEvents` turns a repeating event into its separate dates. Times ending in `Z` are UTC. Turn them into the owner's zone before you show them.

If the owner set up more than one account, check each of them before calling a time free.

## Change, after the yes

```bash
# create
$A work calendar events insert --params '{"calendarId":"primary","sendUpdates":"none"}' \
  --json '{"summary":"Review carrier quotes","start":{"dateTime":"2026-03-03T10:00:00","timeZone":"<owner zone>"},"end":{"dateTime":"2026-03-03T10:30:00","timeZone":"<owner zone>"}}'

# move or edit: only the fields that change
$A work calendar events patch --params '{"calendarId":"primary","eventId":"EVENT_ID","sendUpdates":"none"}' \
  --json '{"start":{"dateTime":"2026-03-04T10:00:00","timeZone":"<owner zone>"},"end":{"dateTime":"2026-03-04T10:30:00","timeZone":"<owner zone>"}}'

# cancel
$A work calendar events delete --params '{"calendarId":"primary","eventId":"EVENT_ID","sendUpdates":"none"}'
```

For an all-day event use `{"date":"2026-03-03"}`. The end date is the day after.

To change one date of a repeating event, use the id of that date from `events list`. The id of the series changes every date.

Read the event back with `events get` and report the title, time, zone and link. Do not repeat a failed change until you have checked whether it went through.

## When it fails

See `x_System/Skills/utilities/gws-auth/SKILL.md`. A failed read is "calendar not checked", never "you are free".
