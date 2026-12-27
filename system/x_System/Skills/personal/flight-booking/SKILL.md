---
name: flight-booking
description: "Find and line up the right flight for the owner and any requested travel companions so buying it takes one tap: reads who is going and why, checks both calendars and the trips sheet for clashes, compares live fares, recommends one flight with the exact link, and records it once the ticket email arrives. Payment requires direct action by the authorized payer. Use for: book a flight, find flights, flight options, match a travel companion's flight, cheapest flight to X, compare fares, use points for a flight, what flights are not booked yet."
user-invocable: true
argument-hint: "<from> <to> <date> [who] or \"same as <traveler>\" or \"what is not booked\""
allowed-tools: Read, Write, Bash, Glob, Grep
version: 0.5
last_updated: 2026-12-24
exportable: false
---

# Flight booking

Use this skill to research flights and prepare a purchase handoff.

Outcome: they are on the right flight, with the people they meant to be with, and their part was one tap. This skill covers the choice and the handoff. Everything after the ticket exists belongs to `personal/travel`.

## What is at stake

A ticket is money that often cannot come back, tied to a day other people are counting on. So a wrong date, a wrong person's plan or a stale price costs more than a slightly higher fare.

## Hard limits

- **Only the authorized payer may complete payment.** No agent enters a card, uses points, presses a Book or Pay button, or accepts a fare. Payment rule in CLAUDE.md.
- **Any outside booking tool, such as `book_flight` in LetsFG, counts as a booking step.** Do not call it unless the owner named that exact flight and typed the two-digit code for it. Our own server has no booking tool, on purpose.
- **Passport number and date of birth** are typed by the owner into the airline site themselves. Never into chat, a prompt, the vault or git.
- **Never sign in to a traveler's loyalty account or give its login to any person, app or tool.** Respect the airline's loyalty-program access rules, including restrictions on tracking services. Use the traveler's loyalty number on eligible bookings without signing in.
- **Airline website automation** requires checking the provider's rules and obtaining any required permission before using `delta_seat.py` or `seat_watch.py`, even when signed out. Run a check or schedule only when both the provider's requirements and the owner's approval are satisfied.
- **Texted codes** (airline logins) are theirs to enter. Never read them.
- WhatsApp is read-only here. A message to a travel companion goes through an Approve card.

## Steps

1. **Read the ask at its source.** "Same as <traveler>" means open the chat with the named traveler (read to the newest message, images included; verify the chat identifier because display names can be ambiguous) and any image in it. Download an image with `~/.local/bin/wacli --read-only --json media download --chat <jid> --id <msg> --output x_System/Attachments/travel/<name>/`. Note flight number, date, airports, fare type and how long the price holds. A screenshot of an offer is not proof that anyone has a ticket.
2. **Check it is not already booked.** Search every connected mailbox (`search_both_accounts.py`) for the airline, city and date, and read the row in the relevant `Trips <year>` tab of the shared travel sheet (`GOOGLE_FILE_ID`). The tab name carries the year.
3. **Check the dates.** Read both calendars across the whole trip, not only the travel day. Name each event they would miss or have to join remotely. Compare arrival and departure days with the stay either side.
4. **Get live fares** from our own `flights` tool, the same way from any AI model:
   - With MCP: `search_flights` on the `flights` server.
   - Without MCP: `python3 scripts/fare_check.py <origin> <destination-list> <date> --nonstop --depart-after <time>`. Same engine, same answer.
   - `return_date` prices a round trip. Compare it with two one-way tickets when both dates are known.
   - New York means LGA, JFK and EWR. Miami means MIA and FLL. Check the alternatives when they have not fixed the airport.
   - An error or warning on a search means it was not read, never that there are no flights.
   - Set the time limits from the calendar: when the last commitment really ends plus the trip to the airport, and what they must arrive for. For something that cannot move, arrive the night before, so a cancelled flight still leaves the next morning's flights.
5. **Compare the real cost.** Fare plus the bags they need for that length of stay, seat choice, change and cancel terms, and airport transfer. Check the airline's own page for the fare rules. The cheapest fare often blocks sitting together and earns no miles.
   - **Sitting with someone?** Read the airline's own seat map now, not an old screenshot, and check the fare type includes choosing a seat. Delta: `python3 scripts/delta_seat.py "<delta link>" 31E`. Offer the across-the-aisle seat too: Two aisle seats across from one another can suit travelers who both prefer the aisle.
6. **Hand over a link that opens that exact flight at checkout.** `booking_link` in the search results opens one flight with its fare types. Better is the airline's own link behind its Continue button: open `booking_link` in the Playwright browser, press Continue, copy the airline address, drop the `vendor*` and `mkcpgn` parts, and open the result once to prove it reaches the trip summary. Pressing Continue only opens the airline's page. Stop before names, seats or payment.
7. **Recommend one flight.** Give the flight number, times, fare type, the price with the time it was read, the direct link, and the one or two facts that could change their mind. Mention a second flight only when it wins on something they care about.
8. **They buy it.** Prefer the airline's own site, so changes and delays are handled by the airline directly.
9. **After the ticket email arrives**, run `personal/travel` for the calendar, the trips sheet and flight status. The trip counts as booked only when that email is found, never because they said they would do it.

## Watching a seat until they buy

`scripts/seat_watch.py <watches/x.json>` runs from a LaunchAgent every 30 minutes. It looks for the airline's receipt in every connected mailbox, reads the seat and price on Delta, posts one line, stays quiet from 11 PM to 7 AM unless something changed, and removes its own schedule when the receipt lands or the flight leaves. Use a watch configuration template for each new trip. It opens an ordinary Chrome window for about a minute.

Test receipt detection, automatic removal and scheduled seat notifications separately. A manual seat lookup verifies only the lookup.

## Flight search options and limitations

| Path | Result |
|---|---|
| Google exact-flight link, normal browser | Works, shows every fare type |
| Google exact-flight link, headless, phone or brand new browser | Lands on the search home or "Oops, something went wrong". Give the owner the Delta link instead |
| Google, after repeated browser visits in 15 minutes | Robot check. Stop, do not work around it. Use the airline instead |
| Delta link with the fare code (`fareBasis`), normal browser | Verify that the link opens the trip summary and seat map |
| Getting the fare code | In the Playwright browser, open `booking_link` and press Continue on Main Classic. Delta opens in a new tab: read `fareBasis`, `cabin` and `itinSegment` from its address, then close that tab |
| Reusing a fare code (`fareBasis`) from another date on the same route | Obtain the fare code for the selected offer. Verify the fare type, booking class (`booking_code` in Otto), price and itinerary against the airline's trip summary |
| Mini agent browser (Firefox) | Opens Delta's trip summary. Google's booking page fails there, by link and by click |
| Delta link whose fare has sold out | Check for a "Fare Change" notice and obtain fresh approval for any price change before proceeding |
| Delta link without the fare code | Falls back to an empty search form |
| Delta, headless browser | Stop if access is refused. Never disguise the browser or bypass checks. Use an authorized source |

## Known facts

- Confirm the intended receipt inbox for each booking. Some trips are two separate tickets and some are one shared booking, so confirm who is buying for whom before they pay.
- Read traveler identifiers and card points transfer rates from approved private records only when needed.
- When the cabin policy cannot be verified, use economy as the default and confirm before selecting another cabin.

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
- **Network restrictions:** Stop when a network security control blocks a provider. Successful resolution elsewhere does not establish safety. Do not bypass the restriction. Refer any access decision to the authorized network administrator.
- **Seats.aero Pro** can help identify seats bookable with points.
- **Amadeus self-service API** is unavailable.
- The engine reads Google Flights pages because Google has no public fares API. If Google changes the page, searches return a warning, not wrong prices.
