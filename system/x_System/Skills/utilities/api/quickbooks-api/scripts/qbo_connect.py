#!/usr/bin/env python3
"""Attended QuickBooks Online connect for the YourCompany Inc company.

The owner runs this in a terminal on the computer configured for QuickBooks.
It is the only path that mints a new QuickBooks token bundle.

  /usr/bin/python3 qbo_connect.py            # prints the Intuit link, waits
  /usr/bin/python3 qbo_connect.py --open     # also opens it in the browser
  /usr/bin/python3 qbo_connect.py --check    # WARNING: replaces any existing token bundle with a test marker
  /usr/bin/python3 qbo_connect.py --accounting-only   # if Intuit rejects payments scope

Order of operations (consent is the expensive step, so it goes in the middle):
  1. Preflight: client credentials readable from System `qbo-creds`.
  2. Rehearsal: overwrite any existing login token bundle with a random marker
     through keychain_login_write.py and read it back through get-secret.sh.
  3. Consent: Intuit sign-in, pick the company, approve. The app's registered
     redirect is the Intuit OAuth Playground page, so the final page shows the
     code in its address bar. Copy that whole address and paste it at the
     hidden prompt. It is never echoed, logged or written to disk.
  4. Exchange, store, read back, then prove it with CompanyInfo and a
     Profit and Loss report for last month.

Output is value-free. No sudo, no System keychain write, no browser cookies.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import secrets
import subprocess
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import qbo_keychain_token as store  # noqa: E402
import qbo_read as qbo  # noqa: E402

AUTH_URL = "https://appcenter.intuit.com/connect/oauth2"
REDIRECT_URI = "https://developer.intuit.com/v2/OAuth2Playground/RedirectUrl"
EXPECTED_REALM = "0000000000"  # your QuickBooks company id
FULL_SCOPES = ["com.intuit.quickbooks.accounting"]      # this skill only reads the books, so it never asks for payments


def say(msg: str = "") -> None:
    print(msg, flush=True)


def stop(msg: str) -> None:
    say(f"\nSTOPPED: {msg}")
    raise SystemExit(1)


def rehearse() -> None:
    marker = json.dumps({"rehearsal": secrets.token_hex(16)})
    try:
        store._write_login(marker)
        back = store._get_secret(store.TOKEN_ACCOUNT)
    except Exception as e:  # noqa: BLE001
        stop(f"storage rehearsal failed ({type(e).__name__}). No consent spent.")
    if back != marker:
        stop("storage rehearsal read back a different value. No consent spent.")
    say("STAGE 2 of 4: storage rehearsal passed (login slot write and read back).")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--open", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--accounting-only", action="store_true")
    a = ap.parse_args()

    try:
        creds = store.load_creds()
    except Exception:  # noqa: BLE001
        stop("System qbo-creds is not readable without UI. Nothing changed.")
    if not creds.get("client_id") or not creds.get("client_secret"):
        stop("qbo-creds is missing client_id or client_secret. Nothing changed.")
    say("STAGE 1 of 4: client credentials readable.")
    rehearse()
    if a.check:
        say("Storage check complete. The token slot now contains a test marker. Reconnect to restore API access.")
        return 0

    scopes = FULL_SCOPES[:1] if a.accounting_only else FULL_SCOPES
    state = secrets.token_urlsafe(16)
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": creds["client_id"], "response_type": "code", "scope": " ".join(scopes),
        "redirect_uri": REDIRECT_URI, "state": state})
    say("\nSTAGE 3 of 4: Intuit consent.")
    say("Sign in with your Intuit account, pick your company, click Connect.")
    say("Open this link:\n")
    say(url + "\n")
    if a.open:
        subprocess.run(["/usr/bin/open", url], check=False)
    say("You land on an Intuit OAuth Playground page. Copy the FULL address from")
    say("the address bar (it contains code= and realmId=) and paste it below.")
    pasted = getpass.getpass("Paste address (hidden), then Enter: ").strip()
    q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query).items()}
    if "error" in q:
        stop(f"Intuit returned error '{q['error']}'. If it mentions scope, rerun with --accounting-only.")
    if "code" not in q:
        stop("no code in that address. The storage rehearsal replaced the token slot.")
    if q.get("state") != state:
        stop("state mismatch (address is from a different run). The storage rehearsal replaced the token slot.")
    realm = q.get("realmId", "")
    if not realm:
        stop("no realmId in that address. The storage rehearsal replaced the token slot.")
    if realm != EXPECTED_REALM:
        say(f"WARNING: realm {realm} differs from {EXPECTED_REALM}. This script stores the token and reads financial reports before checking the company name. A mismatch only triggers a warning.")

    say("\nSTAGE 4 of 4: exchanging, storing, verifying.")
    try:
        result = qbo.token_request({"grant_type": "authorization_code", "code": q["code"],
                                    "redirect_uri": REDIRECT_URI})
    except qbo.QBOError as e:
        stop(f"{e}. The code is single use and lasts about 10 minutes; rerun to get a fresh one.")
    granted = result.get("scope", " ".join(scopes))
    try:
        store.save_token(qbo.bundle_from_response(result, realm))
    except Exception:  # noqa: BLE001
        stop("token exchange succeeded but storage readback failed. Report to #errors.")
    try:
        c = qbo.company()
        today = dt.date.today().replace(day=1)
        last_end = today - dt.timedelta(days=1)
        rep = qbo.qbo_get("reports/ProfitAndLoss", {"start_date": last_end.replace(day=1).isoformat(),
                                                    "end_date": last_end.isoformat()})
    except qbo.QBOError as e:
        stop(f"stored, but the verification read failed: {e}")
    if "yourcompany" not in (c.get("CompanyName", "") + " " + c.get("LegalName", "")).lower():
        say(f"WARNING: connected company is '{c.get('CompanyName')}', not YourCompany. Rerun and pick YourCompany Inc.")
    say(json.dumps({"connected": True, "company": c.get("CompanyName"), "realm_id": realm,
                    "report": rep.get("Header", {}).get("ReportName"),
                    "report_period": f"{rep.get('Header', {}).get('StartPeriod')} to {rep.get('Header', {}).get('EndPeriod')}",
                    "granted_scopes": granted}, indent=2))
    say("\nDone. QuickBooks is reconnected. Tell the Discord thread 'done'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
