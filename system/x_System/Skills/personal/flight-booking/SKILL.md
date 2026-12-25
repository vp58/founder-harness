---
name: flight-booking
description: "Find and line up the right flight for the owner and any travel companions so buying it takes one tap: reads who is going and why, checks available calendars and the trips sheet, if used, for clashes, compares live fares, recommends one flight with the exact link, and records it once the ticket email arrives. The owner always pays. Use for: book a flight, find flights, flight options, book the same flight as a travel companion, cheapest flight to X, compare fares, use points for a flight, what flights are not booked yet."
user-invocable: true
argument-hint: "<from> <to> <date> [who] or \"same as a travel companion\" or \"what is not booked\""
allowed-tools: Read, Write, Bash, Glob, Grep
version: 0.4
last_updated: 2026-12-23
exportable: false
---

# Flight booking

A workflow for researching, comparing, and preparing flight bookings for one-tap checkout.

Outcome: they are on the right flight, with the people they meant to be with, and their part was one tap. This skill covers the choice and the handoff. Everything after the ticket exists belongs to `personal/travel`.

## What is at stake

A ticket is money that often cannot come back, tied to a day other people are counting on. So a wrong date, a wrong person's plan or a stale price costs more than a slightly higher fare.

## Hard limits

- **The owner pays, every time.** No agent enters a card, uses points, presses a Book or Pay button, or accepts a fare. Payment rule in CLAUDE.md.
- **Any outside booking tool, such as `book_flight` in LetsFG, counts as a booking step.** Do not call it unless the owner named that exact flight and typed the two-digit code for it. Our own server has no booking tool, on purpose.
- **Passport number and date of birth** are typed by the owner into the airline site themselves. Never into chat, a prompt, the vault or git.
- **Never sign in to an airline account for them, or give its login to any person, app or tool.** Many airlines forbid it in their program rules and can close the account and take the miles. Putting their frequent flyer number on a booking is enough to earn.
- **No automation on an airline's own site** unless its terms allow it. Use an authorized API or a travel agency tool.
- **Texted codes** (airline logins) are theirs to enter. Never read them.
- If you use WhatsApp, keep it read-only here. Any message to a travel companion requires the owner's approval through an Approve card.

## Steps

1. **Read the ask at its source.** "Same as a travel companion" means open the chat with that person and read through the newest message, including images. For WhatsApp, use the exact chat JID so a plain name does not resolve to a different contact. For WhatsApp, download an image with `~/.local/bin/wacli --read-only --json media download --chat <jid> --id <msg> --output x_System/Attachments/travel/<name>/`. Note flight number, date, airports, fare type and how long the price holds. A screenshot of an offer is not proof that anyone has a ticket.
2. **Check it is not already booked.** Search the owner's connected email accounts for the airline, city and date. For two configured Gmail accounts, use `search_both_accounts.py`. If the owner uses a Travel sheet (`GOOGLE_FILE_ID`), read the row in the current year's tab (e.g., `Trips 2026`). The tab name carries the year.
3. **Check the dates.** Read both calendars across the whole trip, not only the travel day. Name each event they would miss or have to join remotely. Compare arrival and departure days with the stay either side.
4. **Get live fares** from our own `flights` tool, the same way from any AI model:
   - With MCP: `search_flights` on the `flights` server.
   - Without MCP: `python3 scripts/fare_check.py SFO JFK,LGA,EWR 2026-06-15 --nonstop --depart-after 17:00`. Same engine, same answer.
   - `return_date` prices a round trip. Compare it with two one-way tickets when both dates are known.
   - Check all airports in multi-airport metro areas (e.g., NYC: LGA/JFK/EWR; Bay Area: SFO/OAK/SJC) when the airport is not fixed.
   - An error or warning on a search means it was not read, never that there are no flights.
   - Set the time limits from the calendar: when the last commitment really ends plus the trip to the airport, and what they must arrive for. For something that cannot move, arrive the night before, so a cancelled flight still leaves the next morning's flights.
5. **Compare the real cost.** Fare plus the bags they need for that length of stay, seat choice, change and cancel terms, and airport transfer. Check the airline's own page for the fare rules. The cheapest fare often blocks sitting together and earns no miles.
   - **Sitting with someone?** Read the airline's own seat map now, not an old screenshot, and check the fare type includes choosing a seat. Check live seat maps through an authorized source (such as Otto) or on the airline's site directly, and offer across-the-aisle options when both travelers prefer aisle seats.
6. **Hand over a link that opens that exact flight at checkout.** `booking_link` in the search results opens one flight with its fare types. Better is the airline's own link behind its Continue button: open `booking_link` in the Playwright browser, press Continue, copy the airline address, drop the `vendor*` and `mkcpgn` parts, and open the result once to prove it reaches the trip summary. Pressing Continue only opens the airline's page. Stop before names, seats or payment.
7. **Recommend one flight.** Give the flight number, times, fare type, the price with the time it was read, the direct link, and the one or two facts that could change their mind. Mention a second flight only when it wins on something they care about.
8. **They buy it.** Prefer the airline's own site, so changes and delays are handled by the airline directly.
9. **After the ticket email arrives**, run `personal/travel` for the calendar, the trips sheet and flight status. The trip counts as booked only when that email is found, never because they said they would do it.

## Limits to expect

- A link to one exact flight on Google opens in a normal browser. In a hidden or brand new browser it often lands on the search page. Then give the owner the airline's own page.
- Repeated searches in a short time can bring a robot check. Stop there. Do not work around it, and use another source.
- Never change the date or fare code inside an airline's checkout link.

## Known facts

- Personal bookings go to you@personal.example. Some trips are two separate tickets and some are one shared booking, so confirm who is buying for whom before they pay.
- Traveller and frequent flyer numbers: `Atlas/Reference/Frequent Flyer and Travel Numbers.md`. Card points transfer rates: `Atlas/Reference/Card Points Airline Transfer Rates.md`. Read each file only when needed.
- Unless the traveler specifies otherwise or a documented cabin policy exists, treat economy as the default and ask before assuming anything else.

## The tools

| Need | How |
|---|---|
| Search | `search_flights`, or `scripts/fare_check.py`. It reads Google's public pages, so it can meet a robot check |
| Points | `scripts/trip_inbox.py points` reads the balances airlines email. For the others the owner looks in the app |
| Already booked, right seat | `scripts/trip_inbox.py ticket AA100 2026-06-15 --seat 14C` |
| Calendar, trips, flight status | `personal/travel` |
| Hold an unpaid ticket | `scripts/duffel_api.py`, practice mode only. It needs the owner's own Duffel account |
| Pay | The owner, always |

The search works the same from any AI model: one engine (`scripts/fare_check.py`) and one small server (`scripts/flights_mcp.py`). No key, no login. Change the engine, never one model's own settings.

Tests: `cd scripts && python3 -m unittest test_fare_check test_booking_blocks`, where those test files are present.

## Other sources

- **LetsFG** (https://letsfg.co): optional second source, not needed for the steps above. Its server is a plain web address (`https://letsfg.co/mcp`), so any model could use it, but it needs the owner's sign-in.
- **Seats.aero Pro** (paid): seats bookable with points. Subscribe only with the owner's approval.
- **Amadeus self-service API**: closed July 17, 2026.
- The engine reads Google Flights pages because Google has no public fares API. If Google changes the page, searches return a warning, not wrong prices.
