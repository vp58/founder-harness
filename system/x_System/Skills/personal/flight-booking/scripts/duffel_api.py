#!/usr/bin/env python3
"""Book by API instead of a browser: Duffel. Verify current airline coverage before booking.

Practice mode only. hold() refuses any token that is not a Duffel test token, and there is no function that
pays. Live payments require the owner's approval (see SKILL.md, "The booking system").
Validate the request and response shapes against the Duffel API before live use. See duffel.com/docs/guides.
"""
import json, subprocess, urllib.error, urllib.request
from pathlib import Path

API = "https://api.duffel.com/air"
SECRET = Path(__file__).resolve().parents[4] / "Scripts/get-secret.sh"


def token():
    r = subprocess.run([str(SECRET), "duffel-test-token"], capture_output=True, text=True, timeout=30)
    if r.returncode or not r.stdout.strip():
        raise RuntimeError("no Duffel test token yet")
    return r.stdout.strip()


def call(method, path, body=None, tok=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps({"data": body}).encode() if body else None,
                                 headers={"Authorization": f"Bearer {tok or token()}", "Duffel-Version": "v2",
                                          "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["data"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Duffel {e.code}: {e.read().decode()[:300]}") from None


def search(origin, dest, date, passenger, cabin="economy", tok=None):
    """passenger: {"type":"adult"} plus given_name, family_name and loyalty_programme_accounts to earn miles."""
    offers = call("POST", "/offer_requests", {"slices": [{"origin": origin, "destination": dest, "departure_date": date}],
                                              "passengers": [passenger], "cabin_class": cabin}, tok)["offers"]
    return sorted(offers, key=lambda o: float(o["total_amount"]))


def can_hold(offer):
    return offer.get("payment_requirements", {}).get("requires_instant_payment") is False


def seats(offer_id, tok=None):
    """{seat: service} for every seat that can be chosen."""
    out = {}
    for m in call("GET", f"/seat_maps?offer_id={offer_id}", tok=tok):
        for row in (r for c in m["cabins"] for r in c["rows"]):
            for e in (e for s in row["sections"] for e in s["elements"]):
                for svc in e.get("available_services") or []:
                    out[e["designator"]] = svc
    return out


def hold(offer, passenger, tok=None):
    """Reserve without paying. passenger needs id, title, names, born_on, gender, email, phone_number."""
    tok = tok or token()
    if not tok.startswith("duffel_test_"):
        raise PermissionError("practice mode only: live booking is not approved")
    if not can_hold(offer):
        raise ValueError("this fare has to be paid for at once, so it cannot be held")
    return call("POST", "/orders", {"type": "hold", "selected_offers": [offer["id"]], "passengers": [passenger]}, tok)


def cancel_quote(order_id, tok=None):
    """What a cancellation would refund. Asking does not cancel."""
    return call("POST", "/order_cancellations", {"order_id": order_id}, tok)
