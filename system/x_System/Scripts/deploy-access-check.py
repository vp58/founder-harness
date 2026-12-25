#!/usr/bin/env python3
"""deploy-access-check: prove which credential on THIS host can ship each site.

Run this BEFORE telling anyone a deploy is blocked. It exists because agents kept
testing ONE credential, watching it fail, and reporting the whole deploy blocked
while a different credential on the same host could ship (for example,
on several occasions).

What it does, value-free and without any prompt:
  1. Lists every Cloudflare credential NAME in the System keychain through the
     metadata-only keychain-inventory.py (never reads item data for the listing).
  2. Reads each one through get-secret.sh (System keychain, no UI, bounded), keeps
     it in memory only, and never prints, logs or writes it.
  3. Probes the Cloudflare API with each: token status, visible accounts, and per
     site the exact permission the deploy needs:
       pages  -> GET pages/projects/<p>/upload-token (the first call wrangler
                 makes; needs Pages Edit; issues a short-lived upload JWT, changes
                 nothing; the JWT is discarded unread)
       worker -> GET workers/scripts/<name>/settings (read access only; edit is
                 not provable without a write, so it reports LIKELY)
       ci     -> latest GitHub Actions run of the deploy workflow via gh
  4. Prints the working route per site plus the last successful production
     deploy (the "explain the past successes" evidence), and writes a value-free
     stamp to ~/.cache/harness-deploy-access/last.json for the Discord gate.

Exit 0: every checked site has a route. Exit 2: at least one site has NO route
(only then is a blocker report justified, and it must quote this output).
Exit 1: the resolver itself could not run.

Usage:
  deploy-access-check.py                 # all sites
  deploy-access-check.py --site owner-blog [--site owner-pages]
  deploy-access-check.py --json
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTRY = HERE / "deploy-routes.json"
GET_SECRET = HERE / "get-secret.sh"
INVENTORY = HERE / "keychain-inventory.py"
STAMP_DIR = Path.home() / ".cache" / "harness-deploy-access"
STAMP = STAMP_DIR / "last.json"
API = "https://api.cloudflare.com/client/v4"
NAME_RE = re.compile(r"cloudflare", re.I)


def cf_names():
    """Cloudflare credential names in the System keychain, metadata only."""
    try:
        p = subprocess.run([sys.executable, str(INVENTORY)], capture_output=True,
                           text=True, timeout=90)
        d = json.loads(p.stdout)
    except Exception as e:  # noqa: BLE001
        return None, f"inventory unavailable ({type(e).__name__})"
    sysstore = d.get("stores", {}).get("system", {})
    if sysstore.get("status") != "ok":
        return None, f"system store status {sysstore.get('status')!r}"
    return sorted(a for a in sysstore.get("accounts", []) if NAME_RE.search(a)), None


def read_secret(name):
    """Returns (value|None, category). Value never leaves this process."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLOUDFLARE_")}
    try:
        p = subprocess.run(["/bin/bash", "--noprofile", "--norc", str(GET_SECRET), name],
                           capture_output=True, text=True, timeout=60, env=env)
    except subprocess.TimeoutExpired:
        return None, "timeout (transient, not a credential fault)"
    val = p.stdout.strip()
    if p.returncode == 0 and val:
        return val, "read ok"
    err = (p.stderr or "").lower()
    if "transient" in err or "breaker" in err or "busy" in err:
        return None, "keychain busy (transient, retry later)"
    if "not found" in err or "missing" in err:
        return None, "not present"
    return None, f"unreadable (rc {p.returncode})"


def cf_get(token, path, timeout=20):
    req = urllib.request.Request(API + path, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read() or b"{}")
        except Exception:  # noqa: BLE001
            body = {}
        return e.code, body
    except (urllib.error.URLError, socket.timeout, TimeoutError) as e:
        return 0, {"errors": [{"message": f"network: {type(e).__name__}"}]}


def err_text(body):
    errs = body.get("errors") or []
    return "; ".join(str(e.get("message", ""))[:80] for e in errs)[:160] or "no detail"


def probe_token(name, token):
    info = {"token": name, "status": None, "accounts": []}
    code, body = cf_get(token, "/user/tokens/verify")
    info["status"] = (body.get("result") or {}).get("status") if code == 200 else f"verify HTTP {code}"
    code, body = cf_get(token, "/accounts?per_page=50")
    if code == 200:
        info["accounts"] = [a["id"] for a in body.get("result", [])]
    if info["status"] != "active" and info["accounts"]:
        info["status"] = "usable (account-scoped)"
    return info


def probe_pages(token, acct, project):
    code, body = cf_get(token, f"/accounts/{acct}/pages/projects/{project}")
    if code != 200:
        return False, f"project read HTTP {code}: {err_text(body)}", None
    res = body.get("result") or {}
    last = (res.get("canonical_deployment") or res.get("latest_deployment") or {}).get("created_on")
    code, body = cf_get(token, f"/accounts/{acct}/pages/projects/{project}/upload-token")
    body = None  # discard the upload JWT immediately, never inspect or print it
    if code != 200:
        return False, f"Pages Edit denied (upload-token HTTP {code})", last
    return True, "Pages Edit proven (upload-token issued, discarded)", last


def probe_worker(token, acct, script):
    code, body = cf_get(token, f"/accounts/{acct}/workers/scripts/{script}/settings")
    if code != 200:
        return False, f"Workers script read HTTP {code}: {err_text(body)}", None
    code, body = cf_get(token, f"/accounts/{acct}/workers/deployments/by-script/{script}")
    last = None
    if code == 200:
        deps = (body.get("result") or {}).get("items") or []
        if deps:
            last = deps[0].get("metadata", {}).get("created_on")
    return True, "Workers script readable (edit LIKELY, not provable without a write)", last


def probe_ci(site):
    try:
        p = subprocess.run(["gh", "run", "list", "-R", site["github_repo"], "--workflow",
                            site["workflow"], "-L", "5", "--json",
                            "conclusion,createdAt,status,headBranch"],
                           capture_output=True, text=True, timeout=45)
        runs = json.loads(p.stdout or "[]")
    except Exception as e:  # noqa: BLE001
        return False, f"gh unavailable ({type(e).__name__})", None
    if p.returncode != 0:
        return False, f"gh rc {p.returncode}: {(p.stderr or '').strip()[:120]}", None
    ok = [r for r in runs if r.get("conclusion") == "success"]
    last = ok[0]["createdAt"] if ok else None
    if not runs:
        return False, "no workflow runs found", None
    latest = runs[0]
    if latest.get("conclusion") in ("success", None, ""):
        return True, f"CI route, latest run {latest.get('status')}/{latest.get('conclusion') or 'pending'}", last
    return False, f"CI latest run {latest.get('conclusion')} (see gh run view)", last


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", action="append", help="limit to site(s) from deploy-routes.json")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    reg = json.loads(REGISTRY.read_text())
    sites = reg["sites"]
    if a.site:
        want = {s.lower() for s in a.site}
        sites = [s for s in sites if s["site"] in want or any(x in want for x in s.get("aliases", []))]
        if not sites:
            print(f"unknown site(s) {a.site}; registry has: {[s['site'] for s in reg['sites']]}", file=sys.stderr)
            return 1

    host = socket.gethostname()
    names, inv_err = cf_names()
    tokens, token_report = {}, []
    if names is None:
        token_report.append({"token": "(inventory)", "status": inv_err, "accounts": []})
        names = sorted({s.get("preferred_token") for s in sites if s.get("preferred_token")})
    need_cf = any(s["kind"] in ("pages", "worker") for s in sites)
    for n in (names if need_cf else []):
        val, cat = read_secret(n)
        if val is None:
            token_report.append({"token": n, "status": cat, "accounts": []})
            continue
        info = probe_token(n, val)
        tokens[n] = (val, info)
        token_report.append(info)

    results = []
    for s in sites:
        r = {"site": s["site"], "domain": s.get("domain"), "kind": s["kind"],
             "command": s.get("command"), "attempts": [], "route": None, "last_success": None}
        if s["kind"] == "ci":
            ok, why, last = probe_ci(s)
            r["attempts"].append({"via": f"GitHub Actions {s['github_repo']}", "ok": ok, "detail": why})
            r["last_success"] = last
            if ok:
                r["route"] = {"via": "ci", "repo": s["github_repo"], "workflow": s["workflow"]}
        else:
            order = sorted(tokens, key=lambda t: (t != s.get("preferred_token"), t))
            for t in order:
                val, info = tokens[t]
                accts = [s["account_id"]] if s.get("account_id") in info["accounts"] else []
                accts += [x for x in info["accounts"] if x not in accts]
                if not accts:
                    r["attempts"].append({"via": t, "ok": False, "detail": "sees no account"})
                    continue
                for acct in accts:
                    fn = probe_pages if s["kind"] == "pages" else probe_worker
                    ok, why, last = fn(val, acct, s["project"])
                    if not ok and "HTTP 404" in why and acct != s.get("account_id"):
                        continue  # project simply is not in this other account
                    r["attempts"].append({"via": t, "account": reg["accounts"].get(acct, acct), "ok": ok, "detail": why})
                    r["last_success"] = r["last_success"] or last
                    if ok and not r["route"]:
                        r["route"] = {"via": "token", "token": t, "account": reg["accounts"].get(acct, acct), "account_id": acct}
                    if ok:
                        break
                if r["route"]:
                    break
        r["status"] = "OK" if r["route"] else "NO_ROUTE"
        results.append(r)

    for t in list(tokens):
        tokens[t] = None  # drop values
    out = {"schema": 1, "host": host, "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "tokens": token_report, "sites": results}
    for r in results:
        r["checked_at"] = out["checked_at"]
    try:
        STAMP_DIR.mkdir(parents=True, exist_ok=True)
        prev = {}
        if STAMP.exists() and a.site:
            prev = {x["site"]: x for x in json.loads(STAMP.read_text()).get("sites", [])}
        merged = dict(prev)
        merged.update({x["site"]: x for x in results})
        STAMP.write_text(json.dumps({**out, "sites": list(merged.values())}, indent=1))
    except Exception:  # noqa: BLE001
        pass

    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print(f"deploy-access-check on {host} at {out['checked_at']} (values never shown)")
        print("\nCloudflare credentials in the System keychain:")
        for t in token_report:
            accts = ", ".join(reg["accounts"].get(x, x) for x in t["accounts"]) or "none"
            print(f"  {t['token']:34} {str(t['status']):28} accounts: {accts}")
        print("\nRoutes:")
        for r in results:
            if r["route"]:
                via = r["route"].get("token") or f"CI {r['route'].get('repo')}"
                acct = r["route"].get("account", "")
                print(f"  OK       {r['site']:16} via {via} {('(' + acct + ')') if acct else ''}")
                print(f"           run: {r['command']}")
            else:
                print(f"  NO_ROUTE {r['site']:16} tried:")
                for at in r["attempts"] or [{"via": "(no usable credential)", "detail": "nothing to try"}]:
                    print(f"           - {at['via']}: {at['detail']}")
            print(f"           last successful deploy: {r['last_success'] or 'unknown'}")
        bad = [r["site"] for r in results if not r["route"]]
        print()
        if bad:
            print(f"NO ROUTE on this host for: {', '.join(bad)}. Before reporting it blocked, also check any other")
            print("computers you use and how the last successful deploy above authenticated. Quote this output.")
        else:
            print("Every site has a working deploy route on this host. Do NOT report any of them as blocked.")
    return 2 if any(not r["route"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
