#!/usr/bin/env python3
"""Our own flight search MCP server (stdio, no dependencies), one launcher for every agent.

MCP is the open standard for giving any AI model a tool. Claude, Codex, Cursor and Grok
all start this through `x_System/Scripts/mcp-stdio-server.sh flights`. All the logic is in
fare_check.py, so an agent without MCP gets the same answer from the command line.
Read-only: fares, points balances and ticket checks. No booking or payment tool, on purpose: Owner always pays.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fare_check as fc  # noqa: E402
import trip_inbox as inbox  # noqa: E402

PROTOCOL = "2025-06-18"
TRIP = {
    "origins": {"type": "array", "items": {"type": "string"}, "minItems": 1,
                "description": "Airport codes, e.g. SFO, OAK, SJC for Bay Area or ORD, MDW for Chicago."},
    "destinations": {"type": "array", "items": {"type": "string"}, "minItems": 1,
                     "description": "Airport codes. At most 6 origin and destination pairs per call."},
    "date": {"type": "string", "description": "Outbound date, YYYY-MM-DD"},
    "return_date": {"type": "string", "description": "YYYY-MM-DD. Makes every price a round-trip total."},
    "adults": {"type": "integer", "minimum": 1, "maximum": 9, "default": 1},
    "cabin": {"type": "string", "enum": list(fc.CABINS), "default": "economy"},
    "nonstop": {"type": "boolean", "default": False},
    "airline": {"type": "string", "description": "Two-letter airline code, e.g. DL"},
    "depart_after": {"type": "string", "description": "24-hour local time, e.g. 18:30 (outbound)"},
    "arrive_by": {"type": "string", "description": "24-hour local time, same day (outbound)"},
    "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 15},
}
TOOLS = [{
    "name": "search_flights",
    "description": ("Live fares from Google Flights, cheapest first, with times, flight numbers and links. "
                    "Give the traveller booking_link: it opens that exact flight with a button to the airline's checkout. "
                    "Read-only: it cannot book or pay. Takes about 5 seconds per airport pair. "
                    "A search with an error or warning was not read, which never means there are no flights."),
    "inputSchema": {"type": "object", "required": ["origins", "destinations", "date"],
                    "additionalProperties": False, "properties": TRIP},
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
}, {
    "name": "points_balances",
    "description": ("Latest points balances from statement emails for supported airline programs and Amex, if used, with the email date. "
                    "not_found means no email showed one, never zero. Never sign in to an airline account to check."),
    "inputSchema": {"type": "object", "additionalProperties": False, "properties": {}},
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
}, {
    "name": "check_ticket",
    "description": ("Is there a Delta ticket for this flight in Owner's email, with the right seat and their SkyMiles number? "
                    "Use before suggesting a purchase and after they buy. An error means not checked, never no ticket."),
    "inputSchema": {"type": "object", "required": ["flight", "date"], "additionalProperties": False, "properties": {
        "flight": {"type": "string", "pattern": "^DL ?[0-9]{1,4}$", "description": "e.g. DL1234"},
        "date": {"type": "string", "description": "YYYY-MM-DD"},
        "seat": {"type": "string", "description": "The desired seat, e.g. 14A"}}},
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
}]


def call(name, a):
    if name == "points_balances":
        return inbox.points()
    if name == "check_ticket":
        return inbox.ticket(a["flight"], a["date"], a.get("seat"))
    if name != "search_flights":
        raise ValueError(f"unknown tool {name}")
    unknown = set(a) - set(TRIP)
    if unknown:
        raise ValueError(f"unknown arguments: {', '.join(sorted(unknown))}")
    a = {"limit": 15, **a}
    try:
        return fc.search(a.pop("origins"), a.pop("destinations"), a.pop("date"), **a)
    except KeyError as e:
        raise ValueError(f"missing argument {e}") from None


def handle(msg):
    method, p = msg.get("method"), msg.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": p.get("protocolVersion") or PROTOCOL, "capabilities": {"tools": {}},
                "serverInfo": {"name": "flights", "version": "1.2.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        try:
            out, err = call(p.get("name"), dict(p.get("arguments") or {})), False
            err = "searches" in out and all("error" in s for s in out["searches"])
        except Exception as e:
            out, err = {"error": f"{type(e).__name__}: {str(e)[:400]}"}, True
        return {"content": [{"type": "text", "text": json.dumps(out)}], "isError": err}
    return None


def main():
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(msg, dict) or msg.get("id") is None:
            continue
        res = handle(msg)
        body = {"result": res} if res is not None else {"error": {"code": -32601, "message": "Method not found"}}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": msg["id"], **body}) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
