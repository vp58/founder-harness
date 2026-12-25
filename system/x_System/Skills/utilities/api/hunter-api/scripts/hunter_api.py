#!/usr/bin/env python3
"""Thin, noninteractive Hunter.io v2 API client.

Reads the API key from macOS Keychain through the vault's approved helper
(x_System/Scripts/get-secret.sh hunter-api-key). Never prints the key.
Never triggers a Keychain, Touch ID or 1Password prompt: if the helper
returns nothing the script exits 2 with a bounded error.

Usage
  hunter_api.py account
  hunter_api.py usage
  hunter_api.py GET  /v2/domain-search domain=example.com limit=5
  hunter_api.py GET  /v2/email-finder domain=example.com first_name=Jane last_name=Doe
  hunter_api.py GET  /v2/email-verifier email=someone@example.com
  hunter_api.py GET  /v2/companies/find domain=example.com
  hunter_api.py POST /v2/discover --json '{"headcount":["11-50"],"headquarters_location":{"include":[{"country":"US"}]}}'
  hunter_api.py POST /v2/discover --json-file body.json
  hunter_api.py --credits POST /v2/discover --json-file body.json   # prints search/verification credits before and after

Query params are k=v pairs. Repeat a key for array params (industry[include][]=A industry[include][]=B).
Exit codes: 0 ok, 1 HTTP error (body printed), 2 no credential, 3 usage error.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.hunter.io"
SECRET_HELPER = "__HARNESS_HOME__/x_System/Scripts/get-secret.sh"
SECRET_NAME = "hunter-api-key"


def get_key() -> str:
    try:
        out = subprocess.run([SECRET_HELPER, SECRET_NAME], capture_output=True, text=True, timeout=20)
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write(f"hunter_api: credential helper failed: {exc}\n")
        sys.exit(2)
    key = out.stdout.strip()
    if not key:
        sys.stderr.write("hunter_api: hunter-api-key not available via get-secret.sh (bounded failure, no prompt)\n")
        sys.exit(2)
    return key


def call(method: str, path: str, params: list, body=None, key: str = ""):
    if not path.startswith("/"):
        path = "/" + path
    qs = urllib.parse.urlencode(params, doseq=False) if params else ""
    url = f"{BASE}{path}" + (f"?{qs}" if qs else "")
    data = None
    headers = {"X-API-KEY": key, "Accept": "application/json", "User-Agent": "Harness hunter_api.py"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method.upper(), headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:  # noqa: BLE001
            return e.code, {"raw": raw.decode(errors="replace")}


def credits(key: str):
    st, d = call("GET", "/v2/account", [], key=key)
    if st != 200:
        return None
    r = d["data"]["requests"]
    return {k: v.get("remaining") for k, v in r.items()}


def main(argv):
    if not argv:
        print(__doc__)
        return 3
    show_credits = False
    if argv[0] == "--credits":
        show_credits = True
        argv = argv[1:]
    key = get_key()
    if argv[0] in ("account", "usage"):
        st, d = call("GET", f"/v2/{argv[0]}", [], key=key)
        print(json.dumps(d, indent=2))
        return 0 if st == 200 else 1
    if len(argv) < 2:
        print(__doc__)
        return 3
    method, path, rest = argv[0], argv[1], argv[2:]
    body = None
    params = []
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "--json":
            body = json.loads(rest[i + 1]); i += 2; continue
        if a == "--json-file":
            with open(rest[i + 1]) as fh:
                body = json.load(fh)
            i += 2; continue
        if "=" in a:
            k, v = a.split("=", 1)
            params.append((k, v))
        else:
            sys.stderr.write(f"hunter_api: unrecognised argument {a!r}\n")
            return 3
        i += 1
    before = credits(key) if show_credits else None
    st, d = call(method, path, params, body, key=key)
    print(json.dumps(d, indent=2))
    if show_credits:
        after = credits(key)
        sys.stderr.write(f"credits before {before} after {after}\n")
    return 0 if 200 <= st < 300 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
