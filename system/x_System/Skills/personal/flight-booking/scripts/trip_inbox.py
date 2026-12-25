#!/usr/bin/env python3
"""Points balances and tickets, read from Owner's own email. No airline login, no password, read-only.

  trip_inbox.py points                       newest balance each program has emailed the owner
  trip_inbox.py ticket DL1234 2026-06-15 [--seat 14A]   is there a ticket, and is it the one the owner meant to buy?

Why email: Delta's SkyMiles rules bar giving any person, site or app account access, and the penalty can be
losing every mile. A balance is only as fresh as its as_of date. "not_found" means no email showed one, not zero.
The ticket check understands Delta receipts. For other airlines, open the email and read it.
Prints JSON. Exit 0 read, 1 when an inbox could not be read (never "no ticket").
"""
import argparse, base64, datetime, html, json, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "utilities/api/gmail-api/scripts"))

PROGRAMS = {  # program: (Gmail search, pattern whose first group is the balance)
    "Amex Membership Rewards": ("from:americanexpress.com \"points available\"", r"points available\*?\s+([\d,]+)"),
    "United MileagePlus": ("from:united.com MileagePlus statement", r"Mileage balance\s+([\d,]+)"),
    "American AAdvantage": ("from:aa.com AAdvantage eSummary", r"Award miles balance\s+([\d,]+)"),
    "Delta SkyMiles": ("from:delta.com \"miles available\"", r"miles available:?\s+([\d,]+)"),
}


def _gmail(op, params, account=0):
    import search_both_accounts as s
    data, err = s._read_gws(s.ACCOUNTS[account][2], op, {"userId": "me", **params})
    if err:
        raise RuntimeError(f"{s.ACCOUNTS[account][0]} inbox not read: {str(err)[:160]}")
    return data


def plain(message):
    def walk(p):
        if p.get("body", {}).get("data") and p.get("mimeType", "").startswith("text/"):
            yield base64.urlsafe_b64decode(p["body"]["data"] + "==").decode("utf-8", "ignore")
        for c in p.get("parts") or []:
            yield from walk(c)
    t = re.sub(r"(?s)<(style|script).*?</\1>", " ", " ".join(walk(message["payload"])))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))


def newest(query, n, account=0):
    """Newest first, each opened only when needed."""
    ids = [m["id"] for m in _gmail("list", {"q": query, "maxResults": n}, account).get("messages", [])]
    return (_gmail("get", {"id": i, "format": "full"}, account) for i in ids)


def when(message):
    return datetime.datetime.fromtimestamp(int(message["internalDate"]) / 1000).date().isoformat()


def balance(text, pattern):
    m = re.search(pattern, text, re.I)
    return int(m[1].replace(",", "")) if m else None


def points():
    def one(item):
        name, (query, pattern) = item
        try:
            for m in newest(query + " newer_than:1y", 3):
                n = balance(plain(m), pattern)
                if n is not None:
                    return name, {"balance": n, "emailed": when(m)}
            return name, {"not_found": True}
        except Exception as e:
            return name, {"error": str(e)}
    with ThreadPoolExecutor(4) as pool:
        return dict(pool.map(one, PROGRAMS.items()))


def read_receipt(text):
    """Fields of a Delta receipt. SkyMiles is reported as present or not, never printed."""
    price = re.search(r"USD\s?([\d,]+\.\d\d)|\$([\d,]+\.\d\d)\s*USD|TICKET AMOUNT\D{0,12}([\d,]+\.\d\d)", text, re.I)
    code = re.search(r"Confirmation Number\s+([A-Z0-9]{6})\b", text)
    return {"confirmation": code[1] if code else None,
            "seats": dict(("DL" + a, b) for a, b in re.findall(r"DELTA (\d{1,4}) (\d{1,2}[A-K])\b", text)),
            "miles_number_on_ticket": bool(re.search(r"SkyMiles #\d{6,}", text)),
            "price_usd": float(next(g for g in price.groups() if g).replace(",", "")) if price else None}


def ticket(flight, date, seat=None):
    flight, day = flight.upper().replace(" ", ""), datetime.date.fromisoformat(date).strftime("%d%b%y").upper()
    query, found = f"from:delta.com subject:receipt subject:{day}", []
    for account in (0, 1):
        for m in newest(query, 5, account):
            text = plain(m)
            if re.search(rf"DELTA\s?{re.escape(flight[2:])}\b", text):
                found.append((m["id"], when(m), read_receipt(text)))
    if not found:
        return {"ticketed": False, "note": "No Delta receipt for this flight and date in either inbox."}
    mid, emailed, r = found[0]
    out = {"ticketed": True, "emailed": emailed, **r, "problems": [],
           "receipt": f"https://mail.google.com/mail/?authuser=owner%40gmail.com#all/{mid}"}
    if len({c["confirmation"] for _, _, c in found}) > 1:
        out["problems"].append("more than one booking for this flight")
    if seat and r["seats"].get(flight) != seat.upper():
        out["problems"].append(f"seat is {r['seats'].get(flight) or 'not shown'}, wanted {seat.upper()}")
    if not r["miles_number_on_ticket"]:
        out["problems"].append("no SkyMiles number on the ticket")
    return out


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    sub.add_parser("points")
    t = sub.add_parser("ticket"); t.add_argument("flight"); t.add_argument("date"); t.add_argument("--seat")
    o = a.parse_args()
    try:
        r = points() if o.cmd == "points" else ticket(o.flight, o.date, o.seat)
    except Exception as e:
        print(json.dumps({"error": str(e)})); sys.exit(1)
    print(json.dumps(r, indent=1))
    sys.exit(1 if o.cmd == "points" and any("error" in v for v in r.values()) else 0)
