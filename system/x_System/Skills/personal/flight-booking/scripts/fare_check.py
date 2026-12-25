#!/usr/bin/env python3
"""Flight fare search: builds an exact Google Flights link and reads that page.

The one engine behind both ways in: this command line, and the `flights` MCP server
(flights_mcp.py) that Claude, Codex, Cursor and Grok all load. No model, login,
key or cookie is involved. Read-only: nothing here can book or pay.

  fare_check.py SFO ORD 2026-06-15 [--nonstop] [--airline UA] [--json]
  fare_check.py ORD SFO,OAK,SJC 2026-06-22 --depart-after 18:00 --arrive-by 23:00
  fare_check.py SFO ORD 2026-06-15 --return-date 2026-06-22   (prices are round trip)
  fare_check.py SFO ORD 2026-06-15 --link-only

Pages are read 4 seconds apart across every agent on this Mac, 6 airport pairs at most.
The airline's checkout page is the only final price.

Exit codes: 0 fares read, 2 pages read but no fares matched, 1 a request failed.
"""
import argparse, base64, datetime, fcntl, html, json, os, re, subprocess, sys, time


def _varint(n):
    out = b""
    while True:
        b7, n = n & 0x7F, n >> 7
        out += bytes([b7 | (0x80 if n else 0)])
        if not n:
            return out


def _int(field, n):
    return _varint(field << 3) + _varint(n)


def _bytes(field, data):
    return _varint(field << 3 | 2) + _varint(len(data)) + data


CABINS = {"economy": 1, "premium": 2, "business": 3, "first": 4}


GAP_SECONDS, MAX_PAIRS = 4, 6
PACE_FILE = os.path.expanduser("~/.cache/harness-flights.pace")


def link(origin, dest, date, adults=1, cabin="economy", nonstop=False, airline=None, return_date=None):
    def leg(frm, to, day):
        out = _bytes(2, day.encode())
        if nonstop:
            out += _int(5, 0)
        if airline:
            out += _bytes(6, airline.encode())
        return _bytes(3, out + _bytes(13, _bytes(2, frm.encode())) + _bytes(14, _bytes(2, to.encode())))
    body = leg(origin, dest, date) + (leg(dest, origin, return_date) if return_date else b"")
    body += _bytes(8, bytes([1] * adults)) + _int(9, CABINS[cabin]) + _int(19, 1 if return_date else 2)
    tfs = base64.urlsafe_b64encode(body).decode().rstrip("=")
    return f"https://www.google.com/travel/flights/search?tfs={tfs}&hl=en&gl=US&curr=USD"


def booking_link(flights, adults=1, cabin="economy"):
    """Page for one exact one-way trip, with each fare type and a button to the airline's checkout.
    flights: (from, to, YYYY-MM-DD, airline code, flight number) for each flight, in order."""
    segs = b"".join(_bytes(4, b"".join(_bytes(n, str(v).encode()) for n, v in
                    ((1, o), (2, day), (3, d), (5, al), (6, num)))) for o, d, day, al, num in flights)
    ends = [_bytes(f, _int(1, 1) + _bytes(2, c.encode())) for f, c in ((13, flights[0][0]), (14, flights[-1][1]))]
    body = (_int(1, 28) + _int(2, 2) + _bytes(3, _bytes(2, flights[0][2].encode()) + segs + b"".join(ends))
            + _bytes(8, bytes([1] * adults)) + _int(9, CABINS[cabin]) + _int(14, 1) + _int(19, 2))
    tfs = base64.urlsafe_b64encode(body).decode().rstrip("=")
    return f"https://www.google.com/travel/flights/booking?tfs={tfs}&hl=en&gl=US&curr=USD"


def _itinerary(text):
    """'SFO-DEN-UA-1234-20260615,DEN-ORD-UA-5678-20260615' to booking_link tuples."""
    out = [re.fullmatch(r"([A-Z]{3})-([A-Z]{3})-(\w\w)-(\d+)-(\d{4})(\d\d)(\d\d)", x) for x in text.split(",")]
    return [(m[1], m[2], f"{m[5]}-{m[6]}-{m[7]}", m[3], m[4]) for m in out] if all(out) else None


def _clock(text):
    m = re.fullmatch(r"(\d{1,2}):(\d\d) ([AP])M", text)
    return f"{int(m[1]) % 12 + (12 if m[3] == 'P' else 0):02d}:{m[2]}"


FLIGHT = re.compile(r"(Nonstop|\d+ stops?) flight with (.+?)\. .*?Leaves (.+?) at (\d+:\d\d [AP]M) on (.+?) "
                    r"and arrives at (.+?) at (\d+:\d\d [AP]M) on (.+?)\.")


def parse(page):
    seen, rows = set(), []
    labels = list(re.finditer(r'aria-label="([^"]*US dollars[^"]*)"', page))
    for i, found in enumerate(labels):
        text = re.sub(r"\s+", " ", html.unescape(found[1]))
        price = re.search(r"From ([\d,]+) US dollars", text)
        if not price or "eaves" not in text or text in seen:
            continue
        seen.add(text)
        row = {"price_usd": int(price.group(1).replace(",", ""))}
        m = FLIGHT.search(text)
        if m:
            row.update(airline=m[2], stops=0 if m[1] == "Nonstop" else int(m[1].split()[0]), departs=_clock(m[4]),
                       arrives=_clock(m[7]), arrives_next_day=m[5] != m[8], from_airport=m[3], to_airport=m[6])
        row["detail"] = text
        # the flight numbers sit in the same result, before the next price label
        end = labels[i + 1].start() if i + 1 < len(labels) else len(page)
        it = re.search(r'itinerary=([^"&]+)', page[found.end():end])
        legs = it and _itinerary(it[1])
        if legs:
            row["flight_numbers"], row["legs"] = [f"{x[3]}{x[4]}" for x in legs], legs
        rows.append(row)
    return sorted(rows, key=lambda r: r["price_usd"])


def fetch(url):
    """One page at a time, GAP_SECONDS apart, across every process on this Mac."""
    os.makedirs(os.path.dirname(PACE_FILE), exist_ok=True)
    with open(PACE_FILE, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        wait = os.path.getmtime(PACE_FILE) + GAP_SECONDS - time.time() if f.tell() else 0
        if 0 < wait <= GAP_SECONDS:
            time.sleep(wait)
        try:
            r = subprocess.run(["curl", "-sSL", "--fail", "--compressed", "-m", "30", "-A",
                                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/140 Safari/537.36",
                                url], capture_output=True, text=True, errors="replace")
        finally:
            f.write("."); f.flush()
            if f.tell() > 1000:
                f.truncate(1)
            os.utime(PACE_FILE)
    if r.returncode:
        raise RuntimeError(f"request failed: {r.stderr.strip()[:300]}")
    return r.stdout


def _codes(value):
    codes = [c.strip().upper() for c in (value.split(",") if isinstance(value, str) else value)]
    for c in codes:
        if not re.fullmatch(r"[A-Z]{3}", c):
            raise ValueError(f"{c!r} is not a three-letter airport code")
    return codes


def search(origins, dests, date, return_date=None, adults=1, cabin="economy", nonstop=False,
           airline=None, depart_after=None, arrive_by=None, limit=None, fetcher=fetch):
    """Fares for every origin and destination pair, cheapest first. Errors are listed, never hidden."""
    pairs = [(o, d) for o in _codes(origins) for d in _codes(dests)]
    if len(pairs) > MAX_PAIRS:
        raise ValueError(f"{len(pairs)} airport pairs asked for, {MAX_PAIRS} at most")
    out_day = datetime.date.fromisoformat(date)
    if out_day < datetime.date.today():
        raise ValueError(f"{date} is in the past")
    if return_date and datetime.date.fromisoformat(return_date) < out_day:
        raise ValueError("the return date is before the outbound date")
    if not 1 <= adults <= 9:
        raise ValueError("adults must be 1 to 9")
    for t in (depart_after, arrive_by):
        if t and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
            raise ValueError(f"{t!r} is not a 24-hour time such as 18:30")
    flights, searches = [], []
    for o, d in pairs:
        url = link(o, d, date, adults, cabin, nonstop, airline and airline.upper(), return_date)
        entry = {"from": o, "to": d, "link": url}
        try:
            page = fetcher(url)
            rows = parse(page)
            if not rows:  # the page sometimes arrives before its fares do
                page = fetcher(url)
                rows = parse(page)
            entry["fares_read"] = len(rows)
            if not rows:
                entry["warning"] = f"no fares read ({len(page)} bytes); open the link, this does not mean no flights"
        except RuntimeError as e:
            rows, entry["error"] = [], str(e)
        searches.append(entry)
        for r in rows:
            legs = r.pop("legs", None)
            if legs and not return_date:
                r["booking_link"] = booking_link(legs, adults, cabin)
            if (depart_after or arrive_by) and "departs" not in r:
                entry["unparsed_times"] = entry.get("unparsed_times", 0) + 1
                continue
            if depart_after and r["departs"] < depart_after:
                continue
            if arrive_by and (r["arrives_next_day"] or r["arrives"] > arrive_by):
                continue
            flights.append({**r, "from": o, "to": d, "link": url})
    flights.sort(key=lambda r: (r["price_usd"], r.get("departs", "")))
    return {"checked_at": datetime.datetime.now().astimezone().isoformat(timespec="minutes"),
            "price_covers": f"{'round trip' if return_date else 'one way'}, {adults} adult(s), {cabin}, lowest fare type",
            "matched": len(flights), "flights": flights[:limit] if limit else flights, "searches": searches}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("origin", help="airport code, or several joined by commas")
    a.add_argument("dest", help="airport code, or several joined by commas")
    a.add_argument("date")
    a.add_argument("--return-date")
    a.add_argument("--adults", type=int, default=1)
    a.add_argument("--cabin", choices=CABINS, default="economy")
    a.add_argument("--nonstop", action="store_true")
    a.add_argument("--airline", help="two-letter airline code, e.g. DL")
    a.add_argument("--depart-after", help="24-hour local time, e.g. 18:30")
    a.add_argument("--arrive-by", help="24-hour local time, same day")
    a.add_argument("--link-only", action="store_true")
    a.add_argument("--json", action="store_true")
    o = a.parse_args()
    if o.link_only:
        for f in _codes(o.origin):
            for t in _codes(o.dest):
                print(link(f, t, o.date, o.adults, o.cabin, o.nonstop, o.airline, o.return_date))
        return 0
    try:
        r = search(o.origin, o.dest, o.date, o.return_date, o.adults, o.cabin, o.nonstop, o.airline,
                   o.depart_after, o.arrive_by)
    except ValueError as e:
        print(f"ERROR {e}", file=sys.stderr); return 1
    if o.json:
        print(json.dumps(r, indent=1))
    else:
        print(f"Checked {r['checked_at']}. Price: {r['price_covers']}.")
        for x in r["flights"]:
            print(f"${x['price_usd']}  {x['from']}-{x['to']}  {' '.join(x.get('flight_numbers', []))}  {x['detail']}")
            if x.get("booking_link"):
                print(f"    book: {x['booking_link']}")
        for q in r["searches"]:
            print(f"{q['from']}-{q['to']}: {q.get('error') or q.get('warning') or str(q['fares_read']) + ' fares read'}  {q['link']}")
    if any("error" in q for q in r["searches"]):
        return 1
    return 0 if r["flights"] else 2


if __name__ == "__main__":
    sys.exit(main())
