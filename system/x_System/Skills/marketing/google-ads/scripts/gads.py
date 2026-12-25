#!/usr/bin/env python3
"""Read-only Google Ads API client for every agent (Claude Code, Codex, cron).

Google Ads access configuration:
  * Identity: the configured Google token, Keychain `harness-secret` /
    `google-seo-token`. Verify that the authorized account has the
    `adwords` scope (google_scopes.py SEO_WIDE).
  * Cloud project: the OAuth client's project, number <PROJECT_NUMBER> (project id
    <PROJECT_ID>), administered by the project admin account rather than
    you@company.example. Google Ads API is enabled there; Explorer access granted
    in the Cloud console (reads work shortly after approval). Since 2026 Google ties API access to the Cloud
    project; no separate developer token is needed for listAccessibleCustomers,
    and production reads need the project's access level to be Explorer or
    higher (Test only reaches test accounts).
  * No metered cost: the Google Ads API is free.

Read only. This client refuses every mutate endpoint by construction: it only
calls customers:listAccessibleCustomers and googleAds:search.

Usage:
  gads.py accounts                     list every account the identity reaches, with names
  gads.py campaigns [--days 30] [--customer ID]   campaigns with spend, clicks, conversions
  gads.py gaql --customer ID "SELECT ..."         any read-only GAQL query (JSON out)
  gads.py probe                        one-line health check (exit 0 ok, 3 access level, 2 other)

Exit codes: 0 ok, 2 error, 3 project access level still Test (needs Explorer).
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT / "x_System/Skills/utilities/api/google-search-performance/scripts"))
from seo_credentials import load_credentials, CredentialError  # noqa: E402

API = "https://googleads.googleapis.com/v23"
SCOPE = ["https://www.googleapis.com/auth/adwords"]
KNOWN = {  # vault-recorded ids; names are always re-read live where access allows
    "5550100100": "YourCompany (active)",
    "5550100101": "OLD - YourCompany (legacy)",
    "5550100102": "Manager account (MCC)",
    "5550100103": "YourProduct",
}
CONSOLE = "https://console.cloud.google.com/apis/api/googleads.googleapis.com/overview?project=<PROJECT_NUMBER>"  # open signed in to the Cloud project admin account


class AccessLevelError(RuntimeError):
    pass


def _token():
    return load_credentials(SCOPE, account="google-seo-token").token


def _call(url, body=None, login_customer=None, tok=None):
    headers = {"Authorization": "Bearer " + (tok or _token()), "Content-Type": "application/json"}
    if login_customer:
        headers["login-customer-id"] = str(login_customer)
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        text = e.read().decode(errors="replace")
        if "only approved for use with test accounts" in text:
            raise AccessLevelError(
                "Cloud project <PROJECT_NUMBER> is at Test access. Apply for Explorer access: " + CONSOLE) from None
        msgs = []
        try:
            for d in json.loads(text)["error"].get("details", []):
                for err in d.get("errors", []):
                    msgs.append(f"{err.get('errorCode')}: {err.get('message')}")
        except Exception:
            msgs.append(text[:400])
        raise RuntimeError(f"HTTP {e.code}: " + "; ".join(msgs)) from None


def accessible(tok=None):
    d = _call(f"{API}/customers:listAccessibleCustomers", tok=tok)
    return [r.split("/")[1] for r in d.get("resourceNames", [])]


def search(customer, query, tok=None, login_customer=None):
    q = query.strip()
    if not q.upper().startswith("SELECT"):
        raise ValueError("read-only client: GAQL must start with SELECT")
    out, page = [], None
    while True:
        body = {"query": q}
        if page:
            body["pageToken"] = page
        try:
            d = _call(f"{API}/customers/{customer}/googleAds:search", body, login_customer, tok)
        except RuntimeError as e:
            if login_customer is None and "USER_PERMISSION_DENIED" in str(e):
                return search(customer, query, tok, login_customer="5550100102")
            raise
        out += d.get("results", [])
        page = d.get("nextPageToken")
        if not page:
            return out


def cmd_accounts(a):
    tok = _token()
    rows = []
    for cid in accessible(tok):
        row = {"id": cid, "vault_label": KNOWN.get(cid, "")}
        try:
            r = search(cid, "SELECT customer.descriptive_name, customer.manager, customer.currency_code, customer.status FROM customer", tok)
            c = r[0]["customer"] if r else {}
            row.update(name=c.get("descriptiveName"), manager=c.get("manager"), currency=c.get("currencyCode"), status=c.get("status"))
        except AccessLevelError:
            raise
        except Exception as e:
            row["error"] = str(e)[:200]
        rows.append(row)
    print(json.dumps(rows, indent=2))


def cmd_campaigns(a):
    tok = _token()
    ids = [a.customer] if a.customer else accessible(tok)
    q = (f"SELECT customer.descriptive_name, campaign.id, campaign.name, campaign.status, metrics.cost_micros, "
         f"metrics.clicks, metrics.impressions, metrics.conversions FROM campaign "
         f"WHERE segments.date DURING LAST_{a.days}_DAYS AND metrics.impressions > 0 ORDER BY metrics.cost_micros DESC")
    if a.days not in (7, 14, 30):
        q = q.replace(f"DURING LAST_{a.days}_DAYS", "DURING LAST_30_DAYS")
    out = []
    for cid in ids:
        try:
            for r in search(cid, q, tok):
                m = r.get("metrics", {})
                out.append({"account": r.get("customer", {}).get("descriptiveName"), "customer_id": cid,
                            "campaign": r["campaign"]["name"], "status": r["campaign"]["status"],
                            "spend": round(int(m.get("costMicros", 0)) / 1e6, 2), "clicks": int(m.get("clicks", 0)),
                            "impressions": int(m.get("impressions", 0)), "conversions": float(m.get("conversions", 0))})
        except AccessLevelError:
            raise
        except Exception as e:
            out.append({"customer_id": cid, "error": str(e)[:200]})
    print(json.dumps(out, indent=2))


def cmd_gaql(a):
    print(json.dumps(search(a.customer, a.query), indent=2))


def cmd_probe(a):
    tok = _token()
    ids = accessible(tok)
    r = search("5550100100", "SELECT customer.descriptive_name FROM customer", tok)
    print(json.dumps({"ok": True, "accounts": ids, "yourcompany_name": r[0]["customer"]["descriptiveName"] if r else None}))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest="cmd", required=True)
    s.add_parser("accounts").set_defaults(f=cmd_accounts)
    c = s.add_parser("campaigns"); c.add_argument("--days", type=int, default=30); c.add_argument("--customer"); c.set_defaults(f=cmd_campaigns)
    g = s.add_parser("gaql"); g.add_argument("--customer", required=True); g.add_argument("query"); g.set_defaults(f=cmd_gaql)
    s.add_parser("probe").set_defaults(f=cmd_probe)
    a = p.parse_args()
    try:
        a.f(a)
    except AccessLevelError as e:
        print(json.dumps({"ok": False, "status": "ACCESS_LEVEL_TEST", "detail": str(e)}))
        sys.exit(3)
    except CredentialError as e:
        print(json.dumps({"ok": False, "status": "CREDENTIAL", "detail": str(e)}))
        sys.exit(2)
    except Exception as e:
        print(json.dumps({"ok": False, "status": "ERROR", "detail": str(e)[:400]}))
        sys.exit(2)


if __name__ == "__main__":
    main()
