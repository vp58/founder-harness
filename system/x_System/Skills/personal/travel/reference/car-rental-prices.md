# Car rental and Turo prices

Read-only. Never book, pay or sign in. The owner books.

## Turo prices, exact dates
1. Start the browser: `bash x_System/Skills/utilities/browser-access/scripts/browser_route.py connect NAME`
2. `python3 x_System/Skills/personal/travel/scripts/turo_prices.py --from YYYY-MM-DD --to YYYY-MM-DD`
   It loads one Kayak page (about 25 seconds). Kayak lists Turo cars beside normal rentals. Pass Kayak's place string for your destination with `--place`.
3. The total leaves out Turo's protection plan, which is chosen at checkout. Say so. Kayak does not say whether delivery is included, and hides the exact address until booking.

If turo.com presents a Cloudflare bot check, stop. Do not try to get past it. If a script receives a 403 from Turo's official connector (`https://mcp.turo.com/v1/mcp`, listed at https://claude.com/marketplace/connectors/turo), stop that route. If the owner uses Claude, check whether the connector is available in their connector settings. Install it only with the owner's approval.

## Normal rentals
Otto `search_cars` (read skill `car_search` first). Prices are estimates if a birth date is not on the Otto profile. City branches can be far cheaper than the airport for multi-week rentals.

## Cover
Many credit card policies cover only a "commercial car rental agency", typically up to 30 days, damage to the rental only, and no liability to others. Turo itself warns card cover may not apply. Compare Turo with its protection plan added.

## Destination parking
- Check local meter rates, hours, and maximum stay signs before booking a multi-day rental.
- Check residential permit zone hours and restrictions near your destination.
- Verify municipal overnight parking and continuous-stay limits (some municipal code portals return 403 to scripts).
