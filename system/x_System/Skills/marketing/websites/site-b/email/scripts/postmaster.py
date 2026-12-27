#!/usr/bin/python3
"""Google Postmaster Tools for the site-b sending domain (Gmail's view of mail from that domain).

Setup is optional when the domain is verified and `read` can use an authorized
dashboard session. Avoid requesting setup when an authorized read already works.

setup   Attended setup requires an authorized operator in Terminal, local authentication and
        Google consent as you@company.example (through provision-system-credentials.py),
        then `ensure`, then one real read. Never run by an agent or a job.
ensure  Idempotent. Adds the domain to Postmaster, adds Google's one TXT record in
        Cloudflare if it is missing, asks Google to verify, reads the state back.
        The DNS step can only ADD one google-site-verification TXT on DOMAIN; it
        compares the whole zone before and after. Obtain explicit authorization for
        the verification record before changing DNS.
read    Read-only. Verification state and the last 14 days of Gmail stats. Uses the API when
        its permission exists, else the dashboard in an authorized browser session
        (postmaster_dashboard.py). `source` says which one answered.

Standard library only, so any python3 (Terminal, launchd) can run it. Values of
credentials are never printed. API v2 has spam rate, authentication and delivery
errors. It has no domain or IP reputation label; that shows only on the dashboard.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pwd
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VAULT = Path(__file__).resolve().parents[7]
SCRIPTS = VAULT / "x_System/Scripts"
DOMAIN = "news.site-b.example"   # the d= domain used for HubSpot's DKIM signature
ZONE = "site-b.example"
ACCOUNT = "you@company.example"
API = "https://gmailpostmastertools.googleapis.com/v2"
CF = "https://api.cloudflare.com/client/v4"
PREFIX = "google-site-verification="
METRICS = {"spam_rate": "SPAM_RATE", "delivery_error_rate": "DELIVERY_ERROR_RATE"}


class NeedsConsent(RuntimeError):
    """Raised when Postmaster permission is missing. An authorized account holder must grant it."""


class ApiError(RuntimeError):
    def __init__(self, code, reason):
        super().__init__(f"HTTP {code}: {reason}")
        self.code = code


def http(method, url, headers=None, body=None, form=None):
    data = None
    headers = dict(headers or {})
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
    # Only reads are retried: a dropped POST may have landed.
    tries = 4 if method == "GET" or form is not None else 1
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            with urllib.request.urlopen(req, timeout=25) as r:
                raw = r.read()
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            if "ACCESS_TOKEN_SCOPE_INSUFFICIENT" in raw:
                raise NeedsConsent(f"{ACCOUNT} has not granted the Postmaster permission yet") from None
            try:
                err = json.loads(raw)
                msg = (err.get("error") or {}).get("message") or json.dumps(err.get("errors"))
            except (ValueError, AttributeError):
                msg = "non-JSON error"
            raise ApiError(e.code, msg) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if i == tries - 1:
                raise RuntimeError(f"network failure on {method} {url.split('?')[0]}: {e}") from None
            time.sleep(1 + i)


def real_home():
    """The OS user's real home directory, even when an agent runner overrides $HOME."""
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except Exception:
        return Path.home()


def secret(name):
    env = {**os.environ, "HOME": str(real_home())}
    r = subprocess.run(["/bin/bash", str(SCRIPTS / "get-secret.sh"), name],
                       capture_output=True, text=True, timeout=60, env=env)
    if r.returncode or not r.stdout.strip():
        raise RuntimeError(f"credential {name} unavailable (reader exit {r.returncode})")
    return r.stdout.strip()


def google_headers():
    b = json.loads(secret("google-seo-token"))
    tok = http("POST", "https://oauth2.googleapis.com/token", form={
        "client_id": b["client_id"], "client_secret": b["client_secret"],
        "refresh_token": b["refresh_token"], "grant_type": "refresh_token"})
    return {"Authorization": "Bearer " + tok["access_token"]}


def find_domain(h):
    page = ""
    while True:
        r = http("GET", f"{API}/domains?pageSize=200" + (f"&pageToken={urllib.parse.quote(page)}" if page else ""), h)
        for d in r.get("domains", []):
            if d.get("name") == f"domains/{DOMAIN}":
                return d
        page = r.get("nextPageToken")
        if not page:
            return None


def zone_records(h, zid):
    out, page = {}, 1
    while True:
        r = http("GET", f"{CF}/zones/{zid}/dns_records?per_page=100&page={page}", h)
        out.update({x["id"]: (x["type"], x["name"], x["content"]) for x in r["result"]})
        if page >= r["result_info"]["total_pages"]:
            return out
        page += 1


def add_txt(token):
    """Add exactly one verification TXT on DOMAIN and prove nothing else changed."""
    if not token.startswith(PREFIX) or len(token) > 120 or any(c.isspace() or c == '"' for c in token):
        raise RuntimeError("Google returned something that is not a site-verification token; DNS untouched")
    h = {"Authorization": "Bearer " + secret("cloudflare-owner-yourcompany")}
    zones = http("GET", f"{CF}/zones?name={ZONE}", h)["result"]
    if len(zones) != 1:
        raise RuntimeError(f"expected one Cloudflare zone for {ZONE}, found {len(zones)}")
    zid = zones[0]["id"]
    before = zone_records(h, zid)
    want = ("TXT", DOMAIN, token)
    if want in [(t, n, c.strip('"')) for t, n, c in before.values()]:
        return {"dns": "already present", "records": len(before)}
    http("POST", f"{CF}/zones/{zid}/dns_records", h, {
        "type": "TXT", "name": DOMAIN, "content": token, "ttl": 1,
        "comment": "Google Postmaster Tools verification, you@company.example"})
    after = zone_records(h, zid)
    added = [v for k, v in after.items() if k not in before]
    changed = [k for k, v in before.items() if after.get(k) != v]
    if len(added) != 1 or (added[0][0], added[0][1], added[0][2].strip('"')) != want or changed:
        raise RuntimeError(f"zone differs from expected: {len(added)} added, {len(changed)} changed; check {ZONE} DNS")
    return {"dns": "added 1 TXT, nothing else changed", "records_before": len(before), "records_after": len(after)}


def dns_has(token):
    for ns in ("192.0.2.146", "192.0.2.174"):
        r = subprocess.run(["dig", "+short", "TXT", DOMAIN, "@" + ns], capture_output=True, text=True, timeout=15)
        if token not in r.stdout:
            return False
    return True


def ensure():
    h = google_headers()
    out = {"domain": DOMAIN}
    d = find_domain(h)
    if d is None:
        http("POST", f"{API}/domains", h, {"domainId": DOMAIN})
        d = find_domain(h) or {}
        out["added_to_postmaster"] = True
    if d.get("verificationState") != "VERIFIED":
        t = http("GET", f"{API}/domains/{DOMAIN}/verificationToken?verificationMethod=TXT", h)["token"].strip().strip('"')
        token = t if t.startswith(PREFIX) else PREFIX + t
        out.update(add_txt(token))
        for _ in range(12):
            if dns_has(token):
                break
            time.sleep(10)
        out["public_dns"] = dns_has(token)
        for i in range(4):
            try:
                http("POST", f"{API}/domains/{DOMAIN}:verify", h, {"verificationMethod": "TXT"})
                break
            except ApiError as e:
                out["last_verify_error"] = str(e)
                if i < 3:
                    time.sleep(20)
        d = find_domain(h) or {}
    out["state"] = d.get("verificationState", "UNKNOWN")
    return out


def dashboard(days):
    """The same facts from the signed-in dashboard. Use two tries to tolerate transient failures."""
    home = real_home()
    venv = home / ".local/share/harness/venv/bin/python3"
    if not venv.exists():
        venv = Path.home() / ".local/share/harness/venv/bin/python3"
    env = {**os.environ, "HOME": str(home)}
    for i in range(2):
        try:
            r = subprocess.run([str(venv), str(Path(__file__).with_name("postmaster_dashboard.py")), DOMAIN, str(days)],
                               capture_output=True, text=True, timeout=120, env=env)
            if r.returncode == 0:
                return json.loads(r.stdout)
            err = (r.stderr.strip().splitlines() or ["no output"])[-1]
        except subprocess.TimeoutExpired:
            err = "timed out after 120 seconds"
        if i == 0:
            time.sleep(5)
    raise RuntimeError("Postmaster dashboard: " + err)


def num(v):
    for k in ("doubleValue", "floatValue", "intValue"):
        if k in (v or {}):
            return float(v[k])
    return None


def read(days=14, today=None):
    """Never raises: the daily loop records whatever this returns."""
    out = {"ok": False, "domain": DOMAIN, "verified": False, "source": "api", "data": "unknown", "error": None}
    try:
        h = google_headers()
        d = find_domain(h)
        out["verified"] = bool(d) and d.get("verificationState") == "VERIFIED"
        if not out["verified"]:
            out.update(ok=True, data="none", error=None, state=(d or {}).get("verificationState", "NOT_ADDED"))
            return out
        today = today or dt.date.today()
        def day(x):
            return {"year": x.year, "month": x.month, "day": x.day}
        rows, page = [], None
        while True:
            body = {"metricDefinitions": [{"name": k, "baseMetric": {"standardMetric": v}} for k, v in METRICS.items()],
                    "timeQuery": {"dateRanges": {"dateRanges": [{"start": day(today - dt.timedelta(days=days)), "end": day(today)}]}},
                    "aggregationGranularity": "DAILY", "pageSize": 200}
            if page:
                body["pageToken"] = page
            r = http("POST", f"{API}/domains/{DOMAIN}/domainStats:query", h, body)
            for s in r.get("domainStats", []):
                x = s.get("date") or {}
                rows.append({"date": "%04d-%02d-%02d" % (x.get("year", 0), x.get("month", 0), x.get("day", 0)),
                             "metric": s.get("metric"), "value": num(s.get("value"))})
            page = r.get("nextPageToken")
            if not page:
                break
        out["stats"] = sorted(rows, key=lambda r: (r["date"], str(r["metric"])))
        spam = [r["value"] for r in rows if r["metric"] == "spam_rate" and r["value"] is not None]
        out["data"] = "yes" if spam else "none"
        # The API returns a ratio (0.001 is 0.1%); the gate works in percent.
        out["max_spam_pct"] = round(max(spam) * 100, 4) if spam else None
        try:
            c = http("GET", f"{API}/domains/{DOMAIN}/complianceStatus", h)
            rows_c = (c.get("subdomainComplianceData") or c.get("complianceData") or {}).get("rowData", [])
            out["needs_work"] = [r["requirement"] for r in rows_c if (r.get("status") or {}).get("status") == "NEEDS_WORK"]
        except ApiError as e:
            out["compliance_error"] = str(e)
        out["ok"] = True
    except NeedsConsent:
        try:
            d = dashboard(days)
            spam = [r["value"] for r in d["stats"]]
            out.update(d, ok=True, source="dashboard", data="yes" if spam else "none",
                       max_spam_pct=round(max(spam) * 100, 4) if spam else None)
        except Exception as e:  # noqa: BLE001
            out["error"] = str(e)
    except Exception as e:  # noqa: BLE001
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def setup():
    if not sys.stdin.isatty():
        print("setup requires an authorized person at a local Terminal window.")
        return 64
    if read()["needs_consent"]:
        print(f"Step 1: your Mac password, then sign in to Google as {ACCOUNT}, Select all, Continue.\n")
        rc = subprocess.run(["sudo", "/usr/bin/python3", str(SCRIPTS / "provision-system-credentials.py"),
                             "--only", "google-seo-token", "--apply"]).returncode
        if rc:
            print("\nNOT DONE: the Google sign-in did not finish. Run the same command again.")
            return rc
    print("\nStep 2: adding and verifying the domain. This takes up to 4 minutes.")
    res = ensure()
    print(json.dumps(res, indent=2))
    print(json.dumps(read(), indent=2))
    done = res["state"] == "VERIFIED"
    print("\nDONE: " + DOMAIN + " is verified." if done else "\nNOT VERIFIED YET. Resume verification through the configured workflow.")
    return 0 if done else 1


def main():
    cmd = sys.argv[1] if len(sys.argv) == 2 else ""
    if cmd == "setup":
        return setup()
    if cmd == "ensure":
        try:
            res = ensure()
        except (NeedsConsent, ApiError, RuntimeError) as e:
            print(json.dumps({"state": "NEEDS_CONSENT" if isinstance(e, NeedsConsent) else "ERROR", "error": str(e)}))
            return 1
        print(json.dumps(res, indent=2))
        return 0 if res["state"] == "VERIFIED" else 1
    if cmd == "read":
        res = read()
        print(json.dumps(res, indent=2))
        return 0 if res["ok"] else 1
    print(__doc__)
    return 64


if __name__ == "__main__":
    sys.exit(main())
