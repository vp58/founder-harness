# Travel Skill: Lounge Access
# Reference file for x_System/Skills/personal/travel/SKILL.md
# Amex Platinum lounge benefits and airport lookup tables

## If the traveler holds an Amex Platinum card, verify current lounge benefits for their specific card and itinerary

- **Centurion Lounges** (Amex-owned): verify cardholder access, guest eligibility and any fees.
- **Escape Lounges**: verify whether access is complimentary for this card and location.
- **Plaza Premium Lounges**: complimentary access
- **Delta Sky Clubs**: access only when flying Delta (same-day Delta boarding pass required)
- **Priority Pass**: enrollment included with Platinum; access to 1,400+ lounges worldwide. No guest access (as of 2025 policy changes, verify current terms).

## Centurion Lounge locations (US)

| Airport | Terminal | Notes |
|---------|----------|-------|
| CLT | Concourse B | |
| DEN | Concourse C | |
| DFW | Terminal D | |
| HOU | Terminal A | William P. Hobby |
| IAD | Near Gate B41 | |
| IAH | Terminal D | |
| JFK | Terminal 4 | |
| LAS | Concourse D | |
| LAX | Terminal B (TBIT) | |
| LGA | Terminal B | |
| MIA | Concourse D | |
| ORD | Terminal 3 | |
| PDX | Concourse E | |
| PHL | Terminal B/C | |
| PHX | Terminal 4 | |
| SEA | Concourse B | |
| SFO | Terminal 3 | |
| SYD | International Terminal | |

## Escape Lounge locations (US)

MSP (Terminal 1 & 2), BDL, CVG, FLL, IND, MCO, ONT, PIT, RNO, SAC, SNA

## Lookup process

1. Match departure airport + terminal against the tables above
2. If a Centurion Lounge is in the same terminal, prioritize it (best food/drink/amenities)
3. If no Centurion in-terminal, check if one exists at the airport in a different terminal (note: may require terminal change)
4. Check Escape Lounge availability at the airport
5. For airports not in the tables above, or international airports, use WebFetch to search: `"Priority Pass lounges at [airport code]"` to find available PP lounges
6. For Delta flights specifically, note Delta Sky Club access

## Include in calendar events

Add a **Lounge** section to the Check-in event description:

```
Lounge: Centurion Lounge, Terminal B (TBIT) (may require terminal change from T7)
Priority Pass: [Lounge name] in Terminal 7
```

If multiple options exist, list them in priority order: Centurion > Escape > Priority Pass > Delta Sky Club.

If the Centurion Lounge is in a different terminal than the departure gate, note the terminal transfer and whether there's an airside connection or if it requires re-screening.
