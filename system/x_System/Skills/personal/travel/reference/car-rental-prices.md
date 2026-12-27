# Car rental and Turo prices

Read-only. Never book, pay or sign in. The owner books.

## Turo prices, exact dates
1. On the computer running the browser: `bash x_System/Skills/utilities/browser-access/scripts/browser_route.py connect NAME`
2. `python3 x_System/Skills/personal/travel/scripts/turo_prices.py --from YYYY-MM-DD --to YYYY-MM-DD`
   It loads one Kayak page (about 25 seconds). Kayak lists Turo cars beside normal rentals. For another city pass Kayak's own place string with `--place`.
3. The total leaves out Turo's protection plan, which is chosen at checkout. Say so. Kayak does not say whether delivery is included, and hides the exact address until booking.

If turo.com presents a Cloudflare bot check, do not try to bypass it. Turo's official connector (`https://mcp.turo.com/v1/mcp`, listed at https://claude.com/marketplace/connectors/turo, no sign-in) may return 403 to scripts. If the owner uses Claude, install the connector in Claude's connector settings only with the owner's approval.

## Normal rentals
Otto `search_cars` (read skill `car_search` first). Prices are estimates because their birth date is not on the Otto profile. City branches can be much cheaper than the airport for multi-week rentals.

## Airport Uber threshold
- Source: Owner's standing rule for comparing airport vs. local car rentals.
- Rule: Factor in round-trip airport rideshare costs (e.g., ~$50 each way, $100 round-trip). Do not surface one-way airport drop-offs or airport pickups as options unless they beat local round-trip on true door-to-door cost and clear the owner's >$100 savings hurdle.
- Apples-to-apples airport Uber math (example assuming $50 each way):
  - Off-airport round-trip (next-day pickup after evening arrival, return to same local branch): add **$100** for airport Ubers ($50 arrival from the airport + $50 departure back to the airport).
  - Local pickup + one-way drop-off at the airport: add **$50** for the arrival Uber (skips only the $50 departure Uber, never saves $100). Cut any one-way option whose rental premium exceeds $50 over the best comparable local round-trip.
  - Full-stay airport pickup + return: **$0** airport Ubers (skips both $50 airport Ubers = $100 saved). Worth considering on cost only if within $100 of the best local round-trip; otherwise flag clearly as a convenience premium, not a cost option.

## Cover
If you use a card with rental coverage, check its policy for eligible rental providers, maximum rental duration, vehicle damage and liability to others. Turo itself warns card cover may not apply. Compare Turo with its protection plan added.

## Local street parking checklist
- Check municipal parking meter rates, enforcement hours, and posted maximum stay limits on the city's official site.
- Check whether the neighborhood has residential permit zones and confirm current enforcement hours and pilot status.
- Check local municipal code and city FAQs for overnight parking rules, public-property storage bans, and maximum consecutive hours in one space.
