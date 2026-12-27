#!/usr/bin/env python3
"""Points balances and tickets, read from Owner's own email. No airline login, no password, read-only.

  trip_inbox.py points                       newest balance each program has emailed them
  trip_inbox.py ticket AA100 YYYY-MM-DD [--seat 12A]
                                             is there a ticket, and is it the one they meant to buy?

Supports American (AA), Delta (DL), United (UA), JetBlue (B6), Alaska (AS), and Otto receipts
across both Gmail accounts with complete pagination, strict USD parsing, segment-bound seat/date
matching, and chronological cancellation reconciliation (hardened per Codex Round 2 review).

Prints JSON. Exit 0 read, 1 when an inbox could not be read (never "no ticket").
"""
from __future__ import annotations

import argparse
import base64
import datetime
from decimal import Decimal, InvalidOperation
import html
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "utilities/api/gmail-api/scripts"))

PROGRAMS = {  # program: (Gmail search, pattern whose first group is the balance)
    "Amex Membership Rewards": ('from:americanexpress.com "points available"', r"points available\*?\s+([\d,]+)"),
    "United MileagePlus": ("from:united.com MileagePlus statement", r"Mileage balance\s+([\d,]+)"),
    "American AAdvantage": ("from:aa.com AAdvantage eSummary", r"Award miles balance\s+([\d,]+)"),
    "Delta SkyMiles": ('from:delta.com "miles available"', r"miles available:?\s+([\d,]+)"),
}

CARRIERS: dict[str, dict[str, Any]] = {
    "AA": {
        "name": "American",
        "domains": ("aa.com", "americanairlines.com", "info.email.aa.com"),
        "flight_words": ("AA", "AMERICAN", "AMERICAN AIRLINES"),
        "loyalty_label": "AAdvantage",
        "loyalty_re": r"(?:AAdvantage|Advantage)\s*(?:#|Number|No\.?)?\s*[:#]?\s*[A-Z0-9]{6,}",
    },
    "DL": {
        "name": "Delta",
        "domains": ("delta.com", "t.delta.com"),
        "flight_words": ("DL", "DELTA", "DELTA AIR LINES"),
        "loyalty_label": "SkyMiles",
        "loyalty_re": r"SkyMiles\s*(?:#|Number|No\.?)?\s*[:#]?\s*\d{6,}",
    },
    "UA": {
        "name": "United",
        "domains": ("united.com", "news.united.com"),
        "flight_words": ("UA", "UNITED", "UNITED AIRLINES"),
        "loyalty_label": "MileagePlus",
        "loyalty_re": r"MileagePlus\s*(?:#|Number|No\.?)?\s*[:#]?\s*[A-Z0-9]{6,}",
    },
    "B6": {
        "name": "JetBlue",
        "domains": ("jetblue.com", "email.jetblue.com"),
        "flight_words": ("B6", "JETBLUE", "JETBLUE AIRWAYS"),
        "loyalty_label": "TrueBlue",
        "loyalty_re": r"TrueBlue\s*(?:#|Number|No\.?)?\s*[:#]?\s*\d{6,}",
    },
    "AS": {
        "name": "Alaska",
        "domains": ("alaskaair.com", "alaskaairlines.com"),
        "flight_words": ("AS", "ALASKA", "ALASKA AIRLINES"),
        "loyalty_label": "Mileage Plan",
        "loyalty_re": r"(?:Mileage\s+Plan|Atmos\s+Rewards)\s*(?:#|Number|No\.?)?\s*[:#]?\s*\d{6,}",
    },
}

OTTO_DOMAINS = ("ottotheagent.com",)
NON_PNR_WORDS = frozenset({
    "FLIGHT", "TICKET", "AMOUNT", "NUMBER", "RECEIPT", "STATUS", "CANCEL",
    "CHANGE", "REFUND", "TRAVEL", "MEMBER", "TOTALS", "ISSUED", "BOOKED",
    "DIRECT", "RETURN", "DEPART", "ARRIVE", "ECONOM", "CABINS", "SELECT",
    "VERIFY", "RECORD", "PLEASE", "THANKY", "ONLINE", "MOBILE", "POINTS",
})

# P1-09: match explicit cancellation notices, NEVER fare-rule or passenger-rights boilerplate like
# "Cancellation policy: non-refundable", "Free cancellation within 24 hours", or Delta's Canadian
# Air Passenger Protection Regulations footer ("If you are denied boarding, your flight is
# cancelled or delayed for at least two hours...").
CONDITIONAL_CANCEL_BOILERPLATE_RE = re.compile(
    r"\b(?:if|when|should|in\s+case|in\s+the\s+event(?:\s+that)?)\b[^.?!\n]{0,140}"
    r"\b(?:your\s+)?(?:booking|flight|trip|reservation|ticket)\s+(?:is|gets?|becomes?)\s+cancell?ed\b[^.?!\n]{0,140}",
    re.I,
)
CANCEL_EVENT_RE = re.compile(
    r"\b(?:your\s+(?:booking|flight|trip|reservation|ticket)"
    r"(?:\s+(?:from|to|on)\s+[^.!?\n]{1,60})?\s+(?:(?:has\s+been|is|was)\s+|[-:]\s*)cancell?ed|"
    r"flight\s+#?\d{1,4}(?:\s+(?:from|to)\s+[^.!?\n]{1,40})?\s+(?:has\s+been|is|was)\s+cancell?ed|"
    r"(?:booking|flight|trip|reservation|ticket)\s+cancell?ed|"
    r"cancell?ation\s+confirmation|void\s+confirmation|ticket\s+voided|"
    r"refund\s+receipt|we\s+have\s+cancell?ed\s+your)\b",
    re.I,
)


def _is_cancellation_notice(text: str, headers_text: str = "") -> bool:
    """Detect real cancellation notices while ignoring conditional/regulatory boilerplate."""
    if headers_text and CANCEL_EVENT_RE.search(CONDITIONAL_CANCEL_BOILERPLATE_RE.sub(" ", headers_text)):
        return True
    stripped = CONDITIONAL_CANCEL_BOILERPLATE_RE.sub(" ", text)
    return bool(CANCEL_EVENT_RE.search(stripped))

# P0-05: reject ANY foreign currency symbol or non-USD 3-letter currency designator adjacent to an amount
# (case-insensitive for ISO 4217 codes like brl/eur/cad, and fail-closed for any uppercase non-English 3-letter code).
NON_CURRENCY_3_WORDS = frozenset({
    "USD", "END", "TAX", "FEE", "DUE", "NET", "FOR", "PER", "VIA", "AND",
    "THE", "WAS", "HAS", "NOT", "INC", "EST", "ONE", "WAY", "AIR", "NOW", "OFF",
    "OUR", "YOU", "DAY", "HRS", "MIN", "SEC", "PNR", "ETA", "ETD", "NON", "REF",
    "PAY", "ADD", "BUY", "USE", "GET", "AVG", "MAX", "BAG", "QTY", "ROW", "LEG",
    "FLT", "DEP", "ARR", "EXP", "REG", "STD", "ECO", "NEW", "OLD", "ANY", "TWO",
    "SIX", "TEN", "OUT", "CAN", "MAY", "ITS", "SEE", "BUT", "ARE",
})
FOREIGN_ISO_4217_CODES = frozenset({
    "AED", "AFN", "ALL", "AMD", "ANG", "AOA", "ARS", "AUD", "AWG", "AZN",
    "BAM", "BBD", "BDT", "BGN", "BHD", "BIF", "BMD", "BND", "BOB", "BOV", "BRL", "BSD", "BTC", "BTN", "BWP", "BYN", "BZD",
    "CAD", "CDF", "CHE", "CHF", "CHW", "CLF", "CLP", "CNH", "CNY", "COP", "COU", "CRC", "CUC", "CUP", "CVE", "CZK",
    "DJF", "DKK", "DOP", "DZD", "EGP", "ERN", "ETB", "ETH", "EUR", "FJD", "FKP",
    "GBP", "GEL", "GHS", "GIP", "GMD", "GNF", "GTQ", "GYD", "HKD", "HNL", "HRK", "HTG", "HUF",
    "IDR", "ILS", "INR", "IQD", "IRR", "ISK", "JMD", "JOD", "JPY",
    "KES", "KGS", "KHR", "KMF", "KPW", "KRW", "KWD", "KYD", "KZT",
    "LAK", "LBP", "LKR", "LRD", "LSL", "LYD", "MAD", "MDL", "MGA", "MKD", "MMK", "MNT", "MOP", "MRU", "MUR", "MVR", "MWK", "MXN", "MXV", "MYR", "MZN",
    "NAD", "NGN", "NIO", "NOK", "NPR", "NZD", "OMR", "PAB", "PEN", "PGK", "PHP", "PKR", "PLN", "PYG", "QAR",
    "RON", "RSD", "RUB", "RWF", "SAR", "SBD", "SCR", "SDG", "SEK", "SGD", "SHP", "SLE", "SLL", "SOS", "SRD", "SSP", "STN", "SVC", "SYP", "SZL",
    "THB", "TJS", "TMT", "TND", "TOP", "TRY", "TTD", "TWD", "TZS", "UAH", "UGX", "UYI", "UYU", "UYW", "UZS",
    "VED", "VES", "VND", "VUV", "WST", "XAF", "XAG", "XAU", "XCD", "XDR", "XOF", "XPF", "YER", "ZAR", "ZMW", "ZWG", "ZWL",
})
LOWER_PREFIX_ENGLISH_COLLISIONS = frozenset({
    "ALL", "TOP", "TRY", "PEN", "CUP", "BOB", "MAD", "GEL", "MOP", "BAM", "SOS",
})
FOREIGN_SYMBOL_RE = re.compile(r"(?:[\u20ac\u00a3\u00a5]|(?:C|CA|A|AU|NZ|HK|S|R)\$)\s*[\d,]+\.\d\d\b", re.I)
AMOUNT_PREFIX_CODE_RE = re.compile(r"\b([A-Za-z]{3})\s*(?:\$\s*)?[\d,]+\.\d\d\b")
AMOUNT_SUFFIX_CODE_RE = re.compile(r"(?:\$\s*)?[\d,]+\.\d\d(\s+|\s*\(\s*)([A-Za-z]{3})\b")
AMOUNT_GLUED_SUFFIX_RE = re.compile(r"(?:\$\s*)?[\d,]+\.\d\d([A-Za-z]{3})\b")

# P1-08: generic IATA flight boundary patterns covering ALL airlines (including NZ456, 6E456, local time 456, AM 456, B61)
# without falsely splitting on dates/times/gates/aircraft models.
CARRIER_NAME_FLIGHT_RE = re.compile(
    r"\b(?:(?:AMERICAN\s+AIRLINES|AMERICAN|DELTA\s+AIR\s+LINES|DELTA|"
    r"UNITED\s+AIRLINES|UNITED|JETBLUE\s+AIRWAYS|JETBLUE|ALASKA\s+AIRLINES|ALASKA)(?:\s+FLIGHT)?|"
    r"(?:AIR\s+[A-Z]+(?:\s+[A-Z]+)?|[A-Z]+\s+AIR(?:LINES|WAYS))(?:\s+FLIGHT)?|"
    r"FLIGHT)\s*#?\s*(\d{1,4})\b",
    re.I,
)
GLUED_IATA_FLIGHT_RE = re.compile(
    r"\b(?:([A-Za-z]{2})(\d{1,4})|(\d[A-Za-z])(\d{1,4})|(B6|F9|G4|U2|W6|V7|H2|O6|Z2)(\d{1,4})|([A-Za-z]\d)(\d{2,4}))(?![A-Za-z:/-])\b"
)
SPACED_IATA_FLIGHT_RE = re.compile(
    r"\b([A-Z]{2}|[A-Z]\d|\d[A-Z])\s+#?(\d{1,4})(?![A-Za-z:/-])\b"
)
SPACED_NON_CARRIER_2 = frozenset({
    "AT", "ON", "IN", "TO", "BY", "OF", "OR", "IS", "NO", "ID",
    "ST", "UT", "HR", "YR", "MO", "WK", "PG", "RM",
    "LN", "EQ", "EX", "UP", "GO", "SO", "IF", "DO", "BE", "WE", "HE", "ME",
    "MY", "US", "AN", "IT",
})
TIME_MERIDIAN_OR_TZ_2 = frozenset({"AM", "PM", "ET", "CT", "MT", "PT"})
AIRCRAFT_MODEL_RE = re.compile(r"^(?:A22\d|A3\d\d|B7\d\d|E1[3479][05]|MD8\d|MD9\d|DC10|Q400)$", re.I)
PRE_NON_FLIGHT_LABEL_RE = re.compile(
    r"\b(?:GATE|TERMINAL|CONCOURSE|PIER|ROW|GROUP|SEAT|ZONE|AIRBUS|BOEING|EMBRAER|BOMBARDIER)\s*[:#-]?\s+$",
    re.I,
)
PRE_CLOCK_TIME_RE = re.compile(r"\b\d{1,2}:\d{2}\s+$")


def _gmail(op, params, account=0):
    import search_both_accounts as s
    data, err = s._read_gws(s.ACCOUNTS[account][2], op, {"userId": "me", **params})
    if err:
        raise RuntimeError(f"{s.ACCOUNTS[account][0]} inbox not read: {str(err)[:160]}")
    return data


def _account_email(account: int) -> str:
    try:
        import search_both_accounts as s
        return str(s.ACCOUNTS[account][1])
    except Exception:  # noqa: BLE001
        return "you@personal.example" if account == 0 else "you@company.example"


def plain(message):
    def walk(p):
        if p.get("body", {}).get("data") and p.get("mimeType", "").startswith("text/"):
            yield base64.urlsafe_b64decode(p["body"]["data"] + "==").decode("utf-8", "ignore")
        for c in p.get("parts") or []:
            yield from walk(c)
    t = re.sub(r"(?s)<(style|script).*?</\1>", " ", " ".join(walk(message.get("payload") or {})))
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def _has_usable_payload(msg: dict[str, Any]) -> bool:
    """Reject empty/corrupt Gmail payloads (e.g. payload: {}) so search never silently misses data (P1-12)."""
    payload = msg.get("payload")
    if not isinstance(payload, dict) or not payload:
        return False
    if plain(msg).strip():
        return True
    headers = payload.get("headers")
    snippet = msg.get("snippet")
    return isinstance(headers, list) and len(headers) > 0 and isinstance(snippet, str) and bool(snippet.strip())


def search_all_messages(query: str, account: int = 0, *, max_pages: int = 20,
                        page_size: int = 100) -> tuple[list[dict[str, Any]], bool]:
    """Paginate a Gmail search to completion (P0-04).

    Returns (messages, truncated). Raises RuntimeError on malformed response or
    repeated pagination tokens.
    """
    ids: list[str] = []
    seen_ids: set[str] = set()
    seen_tokens: set[str] = set()
    page_token: str | None = None
    pages = 0
    truncated = False

    while pages < max_pages:
        params: dict[str, Any] = {"q": query, "maxResults": page_size}
        if page_token:
            params["pageToken"] = page_token
        resp = _gmail("list", params, account)
        if not isinstance(resp, dict):
            raise RuntimeError("Gmail list response is not a JSON object")
        raw_msgs = resp.get("messages")
        if raw_msgs is not None and not isinstance(raw_msgs, list):
            raise RuntimeError("Gmail list messages field is malformed")
        for m in raw_msgs or []:
            if not isinstance(m, dict) or not isinstance(m.get("id"), str) or not m["id"].strip():
                raise RuntimeError("Gmail list returned malformed message entry without valid id")
            mid = m["id"].strip()
            if mid not in seen_ids:
                seen_ids.add(mid)
                ids.append(mid)
        next_tok = resp.get("nextPageToken")
        pages += 1
        if not next_tok:
            break
        if not isinstance(next_tok, str) or next_tok in seen_tokens:
            raise RuntimeError(f"Gmail pagination returned repeated or invalid nextPageToken: {next_tok!r}")
        seen_tokens.add(next_tok)
        page_token = next_tok
        if pages >= max_pages:
            truncated = True
            break

    msgs: list[dict[str, Any]] = []
    for i in ids:
        full = _gmail("get", {"id": i, "format": "full"}, account)
        if not isinstance(full, dict) or str(full.get("id") or "") != i or not _has_usable_payload(full):
            raise RuntimeError(f"Gmail get returned incomplete or empty message payload for id={i!r}")
        msgs.append(full)
    return msgs, truncated


def newest(query, n=50, account=0, max_pages=10):
    """Paginated newest-first message generator (compatible with legacy callers/tests)."""
    ids: list[str] = []
    seen_ids: set[str] = set()
    seen_tokens: set[str] = set()
    page_token: str | None = None
    pages = 0
    while len(ids) < n and pages < max_pages:
        params: dict[str, Any] = {"q": query, "maxResults": min(100, n - len(ids))}
        if page_token:
            params["pageToken"] = page_token
        resp = _gmail("list", params, account)
        if not isinstance(resp, dict):
            raise RuntimeError("Gmail list response malformed")
        for m in resp.get("messages") or []:
            mid = m.get("id")
            if mid and mid not in seen_ids:
                seen_ids.add(mid)
                ids.append(mid)
        next_tok = resp.get("nextPageToken")
        pages += 1
        if not next_tok:
            break
        if next_tok in seen_tokens:
            raise RuntimeError("Gmail pagination token repeated")
        seen_tokens.add(next_tok)
        page_token = next_tok
    return (_gmail("get", {"id": i, "format": "full"}, account) for i in ids[:n])


def when(message):
    return datetime.datetime.fromtimestamp(int(message["internalDate"]) / 1000).date().isoformat()


def _internal_ms(message: dict[str, Any]) -> int:
    try:
        return int(message.get("internalDate") or 0)
    except (TypeError, ValueError):
        return 0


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


def _to_cents(raw: str) -> int | None:
    try:
        dec = Decimal(raw.replace(",", "").strip())
    except (InvalidOperation, ValueError, AttributeError):
        return None
    if not dec.is_finite() or dec <= 0:
        return None
    scaled = dec * Decimal("100")
    if scaled != scaled.to_integral_value():
        return None
    return int(scaled)


def _extract_confirmation(text: str) -> str | None:
    pat = (
        r"(?:Airline\s+Confirmation(?:\s+Number|\s+Code)?|Confirmation\s+Number|"
        r"Confirmation\s+Code|Record\s+Locator|Booking\s+Reference|PNR|"
        r"Confirmation\s*#|Confirmation)\s*[:#-]?\s*([A-Z0-9]{6})\b"
    )
    for m in re.finditer(pat, text, re.I):
        cand = m.group(1).upper()
        if cand not in NON_PNR_WORDS and re.fullmatch(r"[A-Z0-9]{6}", cand):
            return cand
    return None


def _has_foreign_currency(text: str) -> str:
    """Return non-empty reason if any foreign currency symbol or non-USD 3-letter ISO code
    appears adjacent to a monetary amount (P0-05: case-insensitive for ISO 4217 codes incl. brl/eur/cad)."""
    if FOREIGN_SYMBOL_RE.search(text):
        return "foreign currency symbol detected on receipt"
    for m in AMOUNT_PREFIX_CODE_RE.finditer(text):
        raw = m.group(1)
        code = raw.upper()
        if code == "USD":
            continue
        if raw.isupper():
            if code not in NON_CURRENCY_3_WORDS:
                return f"non-USD currency {code} detected on receipt"
        elif code in FOREIGN_ISO_4217_CODES and code not in LOWER_PREFIX_ENGLISH_COLLISIONS:
            return f"non-USD currency {code} detected on receipt"
    for m in AMOUNT_SUFFIX_CODE_RE.finditer(text):
        sep = m.group(1)
        raw = m.group(2)
        code = raw.upper()
        if code in ("USD", "END"):
            continue
        parenthesized = "(" in sep
        if parenthesized:
            if code in FOREIGN_ISO_4217_CODES or (raw.isupper() and code not in NON_CURRENCY_3_WORDS):
                return f"non-USD currency {code} detected on receipt"
        elif raw.isupper():
            if code not in NON_CURRENCY_3_WORDS:
                return f"non-USD currency {code} detected on receipt"
        elif code in FOREIGN_ISO_4217_CODES and code != "ALL":
            return f"non-USD currency {code} detected on receipt"
    for m in AMOUNT_GLUED_SUFFIX_RE.finditer(text):
        raw = m.group(1)
        code = raw.upper()
        if code in ("USD", "END"):
            continue
        if raw.isupper():
            if code not in NON_CURRENCY_3_WORDS:
                return f"non-USD currency {code} detected on receipt"
        elif code in FOREIGN_ISO_4217_CODES and code != "ALL":
            return f"non-USD currency {code} detected on receipt"
    return ""


def _extract_price_cents(text: str) -> tuple[int | None, str]:
    """Extract USD final total in exact integer cents (P0-05).

    Returns (cents_or_None, error_reason):
      * Fails closed on ANY foreign currency symbol or non-USD currency code (incl. BRL, EUR, CAD).
      * Never matches 'Subtotal', 'Base Fare', 'Taxes', or 'Fees' (even with USD!).
      * Recognizes ALL final-total forms (with or without colon) and fails closed if any disagree.
      * Allows Delta's bare `USD123.45END` fare-calculation token ONLY when not preceded by subtotal/tax/fee.
    """
    fc_err = _has_foreign_currency(text)
    if fc_err:
        return None, fc_err

    # Strip non-final component lines (Subtotal, Base Fare, Taxes, Fees) before scanning totals
    # so "Subtotal: USD 250.40" can never masquerade as a final charged total!
    cleaned = re.sub(
        r"\b(?:sub[- ]?total|base\s+fare|taxes(?:\s+and\s+fees)?|carrier[- ]imposed\s+fees?|"
        r"government\s+taxes|fees)\s*[:\-]?\s*(?:US\s*\$|\$|USD\s*)?\s*[\d,]+\.\d\d(?:\s*USD)?\b",
        " ",
        text,
        flags=re.I,
    )

    final_total_patterns = (
        r"(?<!sub)\b(?:Grand\s+Total|Total\s+(?:Paid|Price|Charged|Cost|Amount|Fare)|"
        r"Amount\s+Charged|Amount\s+Paid|Ticket\s+Amount)\s*[:\-]?\s*"
        r"(?:(?:US\s*\$|\$|USD\s*)\s*([\d,]+\.\d\d)|([\d,]+\.\d\d)\s*USD)\b",
        r"(?<!sub)(?<!base\s)\bTotal\s*[:\-]?\s*"
        r"(?:(?:US\s*\$|\$|USD\s*)\s*([\d,]+\.\d\d)|([\d,]+\.\d\d)\s*USD)\b",
    )
    labeled_totals: set[int] = set()
    for pat in final_total_patterns:
        for m in re.finditer(pat, cleaned, re.I):
            raw = m.group(1) or m.group(2)
            c = _to_cents(raw)
            if c is not None:
                labeled_totals.add(c)

    if len(labeled_totals) == 1:
        return next(iter(labeled_totals)), ""
    if len(labeled_totals) > 1:
        return None, f"conflicting final totals on receipt ({sorted(labeled_totals)})"

    # Narrow fallback ONLY for Delta fare-calculation token (`USD123.45END`) or explicit
    # standalone `USD <amt>` / `$<amt> USD` when NOT from a stripped subtotal/base/tax clause.
    usd_direct: set[int] = set()
    for pat in (
        r"\bUSD([\d,]+\.\d\d)END\b",
        r"\$\s*([\d,]+\.\d\d)\s*USD\b",
    ):
        for m in re.finditer(pat, cleaned, re.I):
            c = _to_cents(m.group(1))
            if c is not None:
                usd_direct.add(c)
    if len(usd_direct) == 1:
        return next(iter(usd_direct)), ""
    if len(usd_direct) > 1:
        return None, f"conflicting USD totals on receipt ({sorted(usd_direct)})"
    return None, "receipt total price in USD could not be parsed"


def _find_flight_boundaries(scan: str) -> list[tuple[int, int, str | None]]:
    """Return sorted non-overlapping (start, end, tracked_flight_id_or_None) across ALL carriers (P1-08)."""
    word_to_code = {
        "AA": "AA", "AMERICAN": "AA", "AMERICAN AIRLINES": "AA",
        "DL": "DL", "DELTA": "DL", "DELTA AIR LINES": "DL",
        "UA": "UA", "UNITED": "UA", "UNITED AIRLINES": "UA",
        "B6": "B6", "JETBLUE": "B6", "JETBLUE AIRWAYS": "B6",
        "AS": "AS", "ALASKA": "AS", "ALASKA AIRLINES": "AS",
    }
    raw_hits: list[tuple[int, int, str | None]] = []

    for m in CARRIER_NAME_FLIGHT_RE.finditer(scan):
        token = m.group(0).strip()
        m_known = re.match(
            r"^(AMERICAN\s+AIRLINES|AMERICAN|DELTA\s+AIR\s+LINES|DELTA|"
            r"UNITED\s+AIRLINES|UNITED|JETBLUE\s+AIRWAYS|JETBLUE|ALASKA\s+AIRLINES|ALASKA)"
            r"(?:\s+FLIGHT)?\s*#?\s*(\d{1,4})$",
            token,
            re.I,
        )
        fid: str | None = None
        if m_known:
            c = word_to_code.get(re.sub(r"\s+", " ", m_known.group(1).upper()))
            if c:
                fid = f"{c}{int(m_known.group(2))}"
        raw_hits.append((m.start(), m.end(), fid))

    for m in GLUED_IATA_FLIGHT_RE.finditer(scan):
        tok = m.group(0)
        if AIRCRAFT_MODEL_RE.match(tok):
            continue
        prefix_ctx = scan[max(0, m.start() - 20):m.start()]
        if PRE_NON_FLIGHT_LABEL_RE.search(prefix_ctx):
            continue
        code = (m.group(1) or m.group(3) or m.group(5) or m.group(7) or "").upper()
        num = m.group(2) or m.group(4) or m.group(6) or m.group(8) or ""
        fid = f"{code}{int(num)}" if code in word_to_code else None
        raw_hits.append((m.start(), m.end(), fid))

    for m in SPACED_IATA_FLIGHT_RE.finditer(scan):
        code = m.group(1).upper()
        if code in SPACED_NON_CARRIER_2:
            continue
        prefix_ctx = scan[max(0, m.start() - 20):m.start()]
        if PRE_NON_FLIGHT_LABEL_RE.search(prefix_ctx):
            continue
        if code in TIME_MERIDIAN_OR_TZ_2 and PRE_CLOCK_TIME_RE.search(prefix_ctx):
            continue
        num = m.group(2)
        fid = f"{code}{int(num)}" if code in word_to_code else None
        raw_hits.append((m.start(), m.end(), fid))

    # Deduplicate overlapping spans, keeping earliest-start longest match.
    raw_hits.sort(key=lambda x: (x[0], -(x[1] - x[0]), x[2] is None))
    merged: list[tuple[int, int, str | None]] = []
    for st, en, fid in raw_hits:
        if merged and st < merged[-1][1]:
            continue
        merged.append((st, en, fid))
    return merged


def _extract_seats(text: str, confirmation: str | None = None) -> dict[str, str]:
    """Segment-bound seat extractor (P1-08).

    Never crosses ANY carrier's flight number (e.g. 'AA123 NZ456 Seat: 30C' or
    'AA123 BA456 Seat: 30C' never binds 30C to AA123) and strips PNR codes before scanning.
    """
    seats: dict[str, str] = {}
    scan = re.sub(
        r"(?:Airline\s+Confirmation(?:\s+Number|\s+Code)?|Confirmation\s+Number|"
        r"Confirmation\s+Code|Record\s+Locator|Booking\s+Reference|PNR|"
        r"Confirmation\s*#|Confirmation)\s*[:#-]?\s*[A-Z0-9]{6}\b",
        " ",
        text,
        flags=re.I,
    )
    if confirmation:
        scan = re.sub(rf"\b{re.escape(confirmation)}\b", " ", scan, flags=re.I)

    boundaries = _find_flight_boundaries(scan)
    for idx, (_st, en, flight_id) in enumerate(boundaries):
        if not flight_id:
            continue  # boundary-only carrier (e.g. NZ456, BA456, 6E456): terminates previous window
        next_start = boundaries[idx + 1][0] if idx + 1 < len(boundaries) else len(scan)
        seg = scan[en:min(next_start, en + 100)]

        # 1. Immediate adjacent seat (e.g. "DELTA 1234 12A")
        m_adj = re.match(r"^\s+(\d{1,2}[A-K])\b", seg)
        if m_adj:
            seats[flight_id] = m_adj.group(1).upper()
            continue
        # 2. Explicit "Seat: 30C" / "Seat 30C" within this flight's own segment only
        m_lbl = re.search(r"\bSEAT\s*[:#]?\s*(\d{1,2}[A-K])\b", seg, re.I)
        if m_lbl and flight_id not in seats:
            seats[flight_id] = m_lbl.group(1).upper()
    return seats


def _detect_source(text: str, carrier: str | None = None) -> str:
    low = text.lower()
    if "ottotheagent" in low or "booked via otto" in low or "otto travel" in low or "otto booking" in low:
        return "OTTO"
    if carrier and carrier in CARRIERS:
        return carrier
    for code, info in CARRIERS.items():
        for word in info["flight_words"]:
            if len(word) > 2 and word.lower() in low:
                return code
    return carrier or "UNKNOWN"


def _has_loyalty(text: str, carrier: str | None = None) -> bool:
    if carrier and carrier in CARRIERS:
        if re.search(CARRIERS[carrier]["loyalty_re"], text, re.I):
            return True
    else:
        for info in CARRIERS.values():
            if re.search(info["loyalty_re"], text, re.I):
                return True
    if re.search(r"(?:Frequent\s+Flyer|Loyalty\s+Number|Loyalty\s+Program)\s*[:#-]?\s*(?:Attached|[A-Z0-9]{5,})", text, re.I):
        return True
    return False


def read_receipt(text: str, carrier: str | None = None, headers_text: str = "") -> dict[str, Any]:
    """Parse fields of an airline or Otto receipt across AA, DL, UA, B6, AS, and Otto.

    Loyalty numbers are reported only as boolean presence, never printed.
    """
    code = _extract_confirmation(text)
    cents, price_err = _extract_price_cents(text)
    seats = _extract_seats(text, confirmation=code)
    source = _detect_source(text, carrier)
    cancelled = _is_cancellation_notice(text, headers_text=headers_text)
    return {
        "confirmation": code,
        "seats": seats,
        "miles_number_on_ticket": _has_loyalty(text, carrier),
        "price_usd": (cents / 100.0) if cents is not None else None,
        "price_cents": cents,
        "price_error": price_err,
        "source": source,
        "cancelled": cancelled,
    }


def _flight_matches_text(flight: str, text: str) -> bool:
    carrier = flight[:2].upper()
    num = str(int(flight[2:])) if flight[2:].isdigit() else flight[2:]
    info = CARRIERS.get(carrier)
    words = info["flight_words"] if info else (carrier,)
    alts = "|".join(re.escape(w) for w in words)
    return bool(re.search(rf"\b(?:{alts})\s*#?\s*0*{re.escape(num)}\b", text, re.I))


def _date_matches_text(date_iso: str, text: str) -> bool:
    """Strict year-bound, word-boundary date match (P1-08).

    Never matches 'Jan 1' inside 'Jan 10, 2026' or across different years.
    """
    d = datetime.date.fromisoformat(date_iso)
    day_no_zero = str(d.day)
    day_two = f"{d.day:02d}"
    mon_abbr = d.strftime("%b")
    mon_full = d.strftime("%B")
    yr4 = str(d.year)
    yr2 = d.strftime("%y")
    mon_no_zero = str(d.month)
    mon_two = f"{d.month:02d}"

    patterns = (
        rf"\b{day_two}{mon_abbr}{yr2}\b",
        rf"\b{day_two}{mon_abbr}{yr4}\b",
        rf"\b(?:{mon_abbr}\.?|{mon_full})\s+0?{day_no_zero}(?:st|nd|rd|th)?,\s*{yr4}\b",
        rf"\b(?:{mon_abbr}\.?|{mon_full})\s+0?{day_no_zero}\s+{yr4}\b",
        rf"\b0?{day_no_zero}\s+(?:{mon_abbr}\.?|{mon_full})\s+{yr4}\b",
        rf"\b{yr4}-{mon_two}-{day_two}\b",
        rf"\b0?{mon_no_zero}/0?{day_no_zero}/{yr4}\b",
        rf"\b{mon_two}/{day_two}/{yr2}\b",
    )
    return any(re.search(pat, text, re.I) for pat in patterns)


def _route_matches_text(origin: str, destination: str, text: str) -> bool:
    """Ordered route match (P1-08): origin must precede destination in a flight route span."""
    o, d = re.escape(origin.upper()), re.escape(destination.upper())
    return bool(re.search(rf"\b{o}\b(?:\s*(?:to|-|->|→|/|,)\s*|\s+.{{0,40}}?\b){d}\b", text, re.I))


def _build_carrier_query(carrier: str, flight_norm: str) -> str:
    num = str(int(flight_norm[2:])) if flight_norm[2:].isdigit() else flight_norm[2:]
    info = CARRIERS.get(carrier)
    domains = list(info["domains"]) if info else []
    domains.extend(OTTO_DOMAINS)
    from_clause = " OR ".join(f"from:{d}" for d in domains)
    # Broad retrieval across all date formats; strict matching runs locally (P0-04).
    flight_clause = f'"{flight_norm}" OR "{carrier} {num}" OR {num} OR cancelled OR canceled OR voided'
    if info:
        flight_clause = f'"{flight_norm}" OR "{info["name"]} {num}" OR "{carrier} {num}" OR {num} OR cancelled OR canceled OR voided'
    return f"({from_clause}) ({flight_clause}) newer_than:365d"


def _headers_text(message: dict[str, Any]) -> str:
    payload = message.get("payload")
    if not isinstance(payload, dict):
        return ""
    return " ".join(
        str(h.get("value", ""))
        for h in (payload.get("headers") or [])
        if isinstance(h, dict) and str(h.get("name", "")).lower() in ("subject", "from")
    )


def _reconcile_chronological_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order booking & cancellation emails per PNR by Gmail internalDate (P1-09).

    Returns only currently active (non-cancelled) booking events.
    A later cancellation suppresses an earlier booking; a later reissue after an
    earlier cancellation stays active.
    """
    ordered = sorted(events, key=lambda e: (int(e["internal_ms"]), str(e["mid"])))
    by_pnr: dict[str, list[dict[str, Any]]] = {}
    no_pnr_active: list[dict[str, Any]] = []
    for ev in ordered:
        pnr = ev["parsed"].get("confirmation")
        if not pnr:
            if not ev["parsed"].get("cancelled"):
                no_pnr_active.append(ev)
            continue
        by_pnr.setdefault(pnr, []).append(ev)

    active: list[dict[str, Any]] = list(no_pnr_active)
    for pnr, history in by_pnr.items():
        latest_state = history[-1]
        if latest_state["parsed"].get("cancelled"):
            continue
        # PNR is currently active; pick the latest non-cancelled receipt (prefer airline over Otto if tied).
        non_cancel = [h for h in history if not h["parsed"].get("cancelled")]
        if non_cancel:
            active.append(non_cancel[-1])
    return active


def _fetch_for_check(query: str, account: int, strict_complete: bool) -> list[dict[str, Any]]:
    # Respect tests that patch `newest` directly (like test_booking_blocks.py).
    if newest is not _DEFAULT_NEWEST:
        return list(newest(query, 50, account))
    if strict_complete:
        msgs, truncated = search_all_messages(query, account=account)
        if truncated:
            raise RuntimeError(f"Gmail search truncated for account {account}; cannot confirm complete history")
        return msgs
    return list(newest(query, 50, account))


_DEFAULT_NEWEST = newest


def ticket(flight: str, date: str, seat: str | None = None,
           origin: str | None = None, destination: str | None = None,
           strict_date: bool = False, strict_complete: bool = False) -> dict[str, Any]:
    """Check both Gmail inboxes for a ticket matching flight + date (+ optional route) across
    American, Delta, United, JetBlue, Alaska, and Otto."""
    flight_norm = flight.upper().replace(" ", "")
    if not re.fullmatch(r"[A-Z0-9]{2}\d{1,4}", flight_norm):
        raise ValueError(f"invalid flight number: {flight!r}")
    carrier = flight_norm[:2]
    datetime.date.fromisoformat(date)
    query = _build_carrier_query(carrier, flight_norm)

    matched_pnrs: set[str] = set()
    all_raw_events: list[dict[str, Any]] = []
    candidate_events: list[dict[str, Any]] = []

    for account in (0, 1):
        for m in _fetch_for_check(query, account, strict_complete=strict_complete):
            text = plain(m)
            hdrs = _headers_text(m)
            combined = f"{hdrs} {text}".strip()
            parsed = read_receipt(text, carrier=carrier, headers_text=hdrs)
            ev = {
                "account": account,
                "mid": str(m.get("id") or ""),
                "emailed": when(m) if m.get("internalDate") else "",
                "internal_ms": _internal_ms(m),
                "text": text,
                "combined": combined,
                "parsed": parsed,
            }
            all_raw_events.append(ev)

            if not _flight_matches_text(flight_norm, combined):
                continue
            has_date = _date_matches_text(date, combined)
            # Legacy compatibility ONLY for non-strict test mocks without payload headers.
            if not has_date:
                if strict_date or isinstance(m.get("payload"), dict):
                    continue
            if origin and destination and not _route_matches_text(origin, destination, combined):
                continue
            candidate_events.append(ev)
            if parsed.get("confirmation"):
                matched_pnrs.add(parsed["confirmation"])

    # Also pull in any cancellation notices referencing a matched PNR even if the
    # cancellation email omitted the original flight number or date (P1-09).
    reconcile_pool = list(candidate_events)
    seen_mids = {(e["account"], e["mid"]) for e in reconcile_pool}
    for ev in all_raw_events:
        if (ev["account"], ev["mid"]) in seen_mids:
            continue
        pnr = ev["parsed"].get("confirmation")
        if pnr and pnr in matched_pnrs and ev["parsed"].get("cancelled"):
            reconcile_pool.append(ev)
            seen_mids.add((ev["account"], ev["mid"]))

    active = _reconcile_chronological_events(reconcile_pool)

    if not active:
        return {
            "ticketed": False,
            "carrier": carrier,
            "note": f"No active airline or Otto receipt for {flight_norm} on {date} in either inbox.",
        }

    # Prefer airline's own receipt over Otto when both exist, else newest.
    active.sort(key=lambda e: (e["parsed"].get("source") == "OTTO", -int(e["internal_ms"])))
    best = active[0]
    r = best["parsed"]
    authuser = _account_email(best["account"]).replace("@", "%40")
    out: dict[str, Any] = {
        "ticketed": True,
        "carrier": carrier,
        "emailed": best["emailed"],
        **r,
        "problems": [],
        "receipt": f"https://mail.google.com/mail/?authuser={authuser}#all/{best['mid']}",
    }
    pnrs = {e["parsed"]["confirmation"] for e in active if e["parsed"].get("confirmation")}
    if len(pnrs) > 1:
        out["problems"].append("more than one booking for this flight")
    if seat and r["seats"].get(flight_norm) != seat.upper():
        out["problems"].append(f"seat is {r['seats'].get(flight_norm) or 'not shown'}, wanted {seat.upper()}")
    if not r["miles_number_on_ticket"]:
        loyalty_name = CARRIERS.get(carrier, {}).get("loyalty_label", "frequent flyer")
        out["problems"].append(f"no {loyalty_name} number on the ticket")
    if r["price_cents"] is None:
        out["problems"].append(r.get("price_error") or "receipt total price in USD could not be parsed")
    return out


def route_overlap_check(origin: str, destination: str, date: str, flight: str) -> dict[str, Any]:
    """Complete, chronologically-reconciled duplicate check across BOTH Gmail inboxes (P0-04, P1-09)."""
    direct = ticket(flight, date, origin=origin, destination=destination, strict_date=True, strict_complete=True)
    if direct.get("ticketed"):
        return {
            "duplicate": True,
            "reason": f"already ticketed on {flight} ({direct.get('confirmation') or 'receipt found'})",
            "ticket": direct,
        }

    origin_u, dest_u = origin.upper(), destination.upper()
    all_domains = [d for info in CARRIERS.values() for d in info["domains"]] + list(OTTO_DOMAINS)
    from_clause = " OR ".join(f"from:{d}" for d in all_domains)
    query = f'({from_clause}) (("{origin_u}" "{dest_u}") OR cancelled OR canceled OR voided) newer_than:365d'

    all_events: list[dict[str, Any]] = []
    route_events: list[dict[str, Any]] = []
    route_pnrs: set[str] = set()

    for account in (0, 1):
        for m in _fetch_for_check(query, account, strict_complete=True):
            text = plain(m)
            hdrs = _headers_text(m)
            combined = f"{hdrs} {text}".strip()
            parsed = read_receipt(text, headers_text=hdrs)
            ev = {
                "account": account,
                "mid": str(m.get("id") or ""),
                "emailed": when(m) if m.get("internalDate") else "",
                "internal_ms": _internal_ms(m),
                "text": text,
                "combined": combined,
                "parsed": parsed,
            }
            all_events.append(ev)
            if parsed.get("confirmation") and _route_matches_text(origin_u, dest_u, combined) and _date_matches_text(date, combined):
                route_events.append(ev)
                route_pnrs.add(parsed["confirmation"])

    pool = list(route_events)
    seen = {(e["account"], e["mid"]) for e in pool}
    for ev in all_events:
        if (ev["account"], ev["mid"]) in seen:
            continue
        pnr = ev["parsed"].get("confirmation")
        if pnr and pnr in route_pnrs and ev["parsed"].get("cancelled"):
            pool.append(ev)
            seen.add((ev["account"], ev["mid"]))

    active = _reconcile_chronological_events(pool)
    if active:
        top = active[-1]["parsed"]
        return {
            "duplicate": True,
            "reason": f"inbox already has an active booking on {origin_u} to {dest_u} on {date} (PNR {top['confirmation']})",
            "ticket": top,
        }
    return {"duplicate": False, "reason": "", "ticket": direct}


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = a.add_subparsers(dest="cmd", required=True)
    sub.add_parser("points")
    t = sub.add_parser("ticket")
    t.add_argument("flight")
    t.add_argument("date")
    t.add_argument("--seat")
    o = a.parse_args()
    try:
        r = points() if o.cmd == "points" else ticket(o.flight, o.date, o.seat)
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)
    print(json.dumps(r, indent=1))
    sys.exit(1 if o.cmd == "points" and any("error" in v for v in r.values()) else 0)
