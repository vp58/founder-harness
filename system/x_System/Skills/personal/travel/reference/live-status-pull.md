# Travel Skill: Live Status Pull
# Reference file for x_System/Skills/personal/travel/SKILL.md
# Runs on EVERY trigger (booking, check-in, status alert, any travel email)

## 1. Identify the flight(s)

From the triggering email, extract the airline code, flight number, and date. If the email references a confirmation number, cross-reference with existing calendar events to find the flight details.

## 2. Pull live flight status from FlightStats

```
URL: https://www.flightstats.com/v2/flight-details/{airline_code}/{flight_number}?year={YYYY}&month={M}&date={D}
```

Use `WebFetch` to scrape the page and extract:
- **Flight status**: On Time, Delayed, Cancelled, Diverted, Landed, In Air
- **Departure terminal and gate** (current assignments)
- **Arrival terminal and gate**
- **Actual or estimated departure time** (if different from scheduled)
- **Actual or estimated arrival time**
- **Delay duration** (if delayed)

## 3. Pull weather for departure and arrival cities

Use `WebFetch` on a weather service to get conditions for the departure window:

```
URL: https://wttr.in/{airport_code}?format=j1
```

Extract:
- Current conditions and temperature
- Conditions at departure time (if within forecast window)
- Conditions at arrival time
- Any severe weather alerts (storms, snow, fog, high winds)

## 4. Compare with existing calendar events

Search for existing "Travel to" and "Check-in" events matching this flight. Compare:
- Terminal/gate: has it changed since last update?
- Departure time: has the flight been delayed or rescheduled?
- Status: is the flight cancelled or diverted?

## 5. Update calendar events if anything changed

If any data has changed:
- Update event descriptions with new terminal/gate, delay info, weather
- If departure time changed, shift the "Travel to" and "Check-in" event times accordingly
- Add a change log line to the description: `[Updated YYYY-MM-DD HH:MM] Gate changed from [old gate] to [new gate]`
- If flight is cancelled, prefix event summaries with "CANCELLED: " and add cancellation details

## 6. Report changes in daily brief

Add a line to the daily brief entry for any travel status changes:
- "Flight [number]: Gate changed to [new gate] (was [old gate])"
- "Flight [number]: Delayed [duration], new departure [time and timezone]"
- "Flight [number]: On time. Departure weather: [conditions]. Arrival weather: [conditions]"
