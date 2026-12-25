#!/usr/bin/env python3
"""App Store Connect API, read-only helper.

Reads the key bundle (issuer_id, key_id, private_key) from Keychain slot
app-store-connect-api-key through get-secret.sh, never prompts, never prints
the key. Signs a 20 minute ES256 token per run.

  asc.py whoami            value-free key check (key id tail, team access)
  asc.py status            every app, its App Store versions and review states,
                           latest builds and TestFlight beta review state
  asc.py get /v1/apps      raw GET of any read endpoint (JSON)
"""
import base64, json, os, subprocess, sys, time, urllib.error, urllib.request

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

VAULT = os.path.abspath(os.path.join(os.path.dirname(__file__), *[".."] * 6))
GET_SECRET = os.path.join(VAULT, "x_System", "Scripts", "get-secret.sh")
SLOT = "app-store-connect-api-key"
BASE = "https://api.appstoreconnect.apple.com"


def bundle():
    p = subprocess.run([GET_SECRET, SLOT], stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=20, check=False)
    if p.returncode or not p.stdout.strip():
        sys.exit(json.dumps({"ok": False, "error": "key_bundle_unavailable", "slot": SLOT}))
    return json.loads(p.stdout)


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=")


def token(b):
    head = {"alg": "ES256", "kid": b["key_id"], "typ": "JWT"}
    now = int(time.time())
    body = {"iss": b["issuer_id"], "iat": now, "exp": now + 1200, "aud": "appstoreconnect-v1"}
    msg = b64(json.dumps(head).encode()) + b"." + b64(json.dumps(body).encode())
    key = serialization.load_pem_private_key(b["private_key"].encode(), password=None)
    r, s = decode_dss_signature(key.sign(msg, ec.ECDSA(hashes.SHA256())))
    return (msg + b"." + b64(r.to_bytes(32, "big") + s.to_bytes(32, "big"))).decode()


def get(path, tok):
    url = path if path.startswith("http") else BASE + path
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.load(e)
        except Exception:
            return e.code, {"error": str(e)}


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    b = bundle()
    tok = token(b)
    if cmd == "whoami":
        code, j = get("/v1/apps?limit=1", tok)
        print(json.dumps({"ok": code == 200, "http": code, "key_id_tail": b["key_id"][-4:],
                          "errors": j.get("errors")}))
        return 0 if code == 200 else 1
    if cmd == "get":
        code, j = get(sys.argv[2], tok)
        print(json.dumps({"http": code, **j}, indent=1))
        return 0 if code == 200 else 1
    code, apps = get("/v1/apps?limit=50", tok)
    if code != 200:
        print(json.dumps({"ok": False, "http": code, "errors": apps.get("errors")}))
        return 1
    res = []
    for app in apps.get("data", []):
        aid, at = app["id"], app["attributes"]
        _, vers = get(f"/v1/apps/{aid}/appStoreVersions?limit=10", tok)
        _, builds = get(f"/v1/builds?filter[app]={aid}&sort=-uploadedDate&limit=5"
                        "&include=buildBetaDetail,betaAppReviewSubmission", tok)
        inc = {(i["type"], i["id"]): i["attributes"] for i in builds.get("included", [])}
        bl = []
        for bd in builds.get("data", []):
            rel = bd.get("relationships", {})
            def att(name, typ):
                d = (rel.get(name) or {}).get("data")
                return inc.get((typ, d["id"]), {}) if d else {}
            bl.append({"version": bd["attributes"].get("version"),
                       "uploaded": bd["attributes"].get("uploadedDate"),
                       "processing": bd["attributes"].get("processingState"),
                       "expired": bd["attributes"].get("expired"),
                       "external_beta": att("buildBetaDetail", "buildBetaDetails").get("externalBuildState"),
                       "internal_beta": att("buildBetaDetail", "buildBetaDetails").get("internalBuildState"),
                       "beta_review": att("betaAppReviewSubmission", "betaAppReviewSubmissions").get("betaReviewState")})
        res.append({"app_id": aid, "name": at.get("name"), "bundle_id": at.get("bundleId"),
                    "versions": [{"version": v["attributes"].get("versionString"),
                                  "state": v["attributes"].get("appStoreState") or v["attributes"].get("appVersionState"),
                                  "created": v["attributes"].get("createdDate")} for v in vers.get("data", [])],
                    "builds": bl})
    print(json.dumps({"ok": True, "apps": res}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
