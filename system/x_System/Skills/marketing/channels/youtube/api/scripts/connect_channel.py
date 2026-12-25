#!/usr/bin/env python3
"""Attended, one-time connection of a YouTube channel to the vault.

This script is scoped to interactive setup
of approved channels. It is the user-assisted setup
exception in security/credential-access/SKILL.md, never a runtime path: normal
jobs read the stored refresh token through get-secret.sh with UI suppressed and
never launch this script.

What it does, in one process:
  1. Reads the existing desktop OAuth client (Keychain youtube-oauth-client)
     privately through get-secret.sh.
  2. Builds a Google consent URL (PKCE S256, random state, offline access,
     forced consent and account chooser) requesting the FULL YouTube scope set
     from google_scopes.YOUTUBE_FULL, and waits on a 127.0.0.1 loopback for the
     single redirect. Owner signs in and picks the channel themselves, in a browser
     on THIS Mac.
  3. Exchanges the code in memory, then refuses to store anything unless the
     grant carries every required scope AND channels.list mine=true returns the
     expected channel id for the label.
  4. Writes the refresh token over a private stdin pipe to
     keychain_login_write.py (UI suppressed, named slot only), reads it back
     through get-secret.sh, refreshes again and re-checks the channel.

Nothing secret is printed, logged, passed as an argument or written to a file.
Output is value-free JSON: stage, channel id and title, Google account email
and granted scope names.

Usage (at the Mac that will run the jobs):
  /usr/bin/python3 connect_channel.py product-demos        # prints URL, waits
  /usr/bin/python3 connect_channel.py product-demos --open     # also opens browser
  /usr/bin/python3 connect_channel.py product-demos --check    # validate, no auth
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.server
import json
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VAULT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), Path("__HARNESS_HOME__"))      # this folder, wherever it is
GET_SECRET = VAULT / "x_System/Scripts/get-secret.sh"
WRITER = VAULT / "x_System/Scripts/keychain_login_write.py"
sys.path.insert(0, str(VAULT / "x_System/Scripts"))
import google_scopes as CAT  # noqa: E402

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"

# label -> (expected channel id, Keychain account). Only listed channels can be
# connected; anything else the user picks is refused before any write.
CHANNELS = {
    "product-demos": ("UC_YOUR_DEMO_CHANNEL_ID", "youtube-refresh-token-product-demos"),
    # Official YourProduct channel @yourproductai. Connected via the attended
    # OAuth flow so uploads can be published directly
    # as private or scheduled drafts.
    "yourproductai": ("UC_YOUR_MAIN_CHANNEL_ID", "youtube-refresh-token-yourproductai"),
    # YourProduct language channels (@yourproduct_es, @yourproduct_pt, @yourproduct_fr)
    # configured for localized video uploads.
    "yourproduct-es": ("UC_YOUR_ES_CHANNEL_ID", "youtube-refresh-token-yourproduct-es"),
    "yourproduct-pt": ("UC_YOUR_PT_CHANNEL_ID", "youtube-refresh-token-yourproduct-pt"),
    "yourproduct-fr": ("UC_YOUR_FR_CHANNEL_ID", "youtube-refresh-token-yourproduct-fr"),
}
SCOPES = sorted(CAT.YOUTUBE_FULL)


def emit(stage, **kw):
    print(json.dumps({"stage": stage, **kw}), flush=True)


def secret(name: str) -> str:
    out = subprocess.run(["/bin/bash", str(GET_SECRET), name], capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        emit("error", detail=f"credential {name} unavailable (reader exit {out.returncode})")
        raise SystemExit(75)
    return out.stdout.strip()


def client() -> tuple[str, str]:
    c = json.loads(secret("youtube-oauth-client"))
    c = c.get("installed", c)
    return c["client_id"], c["client_secret"]


def fetch(req):
    """Transient network drops can interrupt HTTPS calls. Without retries a finished
    approval is lost if the token exchange fails. HTTP errors are never retried."""
    for i in range(6):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError:
            raise
        except OSError:
            if i == 5:
                raise
            time.sleep(2)


def post(url, data):
    return fetch(urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST"))


def mine(access_token):
    req = urllib.request.Request(f"{API}/channels?part=id,snippet&mine=true",
                                 headers={"Authorization": f"Bearer {access_token}"})
    items = fetch(req).get("items", [])
    return [(i["id"], i["snippet"]["title"]) for i in items]


def id_token_email(tok):
    try:
        payload = tok.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload)).get("email")
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("label", choices=sorted(CHANNELS))
    ap.add_argument("--open", action="store_true", help="open the consent URL in this Mac's browser")
    ap.add_argument("--login-hint", default="", help="Google account email to preselect")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--check", action="store_true", help="validate client + config only; no consent, no write")
    a = ap.parse_args()

    expect_id, slot = CHANNELS[a.label]
    cid, csecret = client()
    if a.check:
        emit("check_ok", label=a.label, expect_channel=expect_id, slot=slot, scopes=SCOPES)
        return 0

    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    result: dict = {}
    done = threading.Event()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if not hmac.compare_digest(q.get("state", [""])[0], state):
                self.send_response(400); self.end_headers()
                self.wfile.write(b"State mismatch. Ignored.")
                return
            result["code"] = q.get("code", [""])[0]
            result["error"] = q.get("error", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<h2>Received. You can close this tab.</h2>"
                             b"<p>Harness is verifying the channel and storing access now.</p>")
            done.set()

    # Threaded so a browser's idle spare connection cannot block the real one.
    # If the approving browser is on another Mac, its 127.0.0.1 is that Mac:
    # forward this port to it first (see "Approving from the laptop", SKILL.md).
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), H)
    srv.daemon_threads = True
    redirect = f"http://127.0.0.1:{srv.server_address[1]}"
    params = {
        "client_id": cid, "redirect_uri": redirect, "response_type": "code",
        "scope": " ".join(SCOPES), "access_type": "offline",
        "prompt": "consent select_account", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    }
    if a.login_hint:
        params["login_hint"] = a.login_hint
    url = AUTH_URL + "?" + urllib.parse.urlencode(params)
    emit("awaiting_consent", label=a.label, expect_channel=expect_id, url=url, timeout_s=a.timeout)
    if a.open:
        subprocess.run(["/usr/bin/open", url], check=False)

    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    ok = done.wait(a.timeout)
    srv.shutdown()
    if not ok:
        emit("error", detail="timed out waiting for consent; nothing stored")
        return 75
    if result.get("error") or not result.get("code"):
        emit("error", detail=f"consent not granted: {result.get('error') or 'no code'}; nothing stored")
        return 77

    tok = post(TOKEN_URL, {"code": result.pop("code"), "client_id": cid, "client_secret": csecret,
                           "redirect_uri": redirect, "grant_type": "authorization_code",
                           "code_verifier": verifier})
    refresh = tok.get("refresh_token")
    granted = set((tok.get("scope") or "").split())
    email = id_token_email(tok.get("id_token", ""))
    missing = sorted(s for s in SCOPES if s not in granted and not
                     (s == "openid" and "openid" in granted))
    if not refresh:
        emit("error", detail="Google returned no refresh token; nothing stored", google_account=email)
        return 1
    if missing:
        emit("error", detail="grant is missing required scopes; nothing stored",
             missing=missing, google_account=email)
        return 78
    chans = mine(tok["access_token"])
    if expect_id not in [c[0] for c in chans]:
        emit("error", detail="wrong channel picked; nothing stored. Rerun and choose the expected channel.",
             got=chans, expect_channel=expect_id, google_account=email)
        return 65

    w = subprocess.run(["/usr/bin/python3", "-I", "-S", str(WRITER), slot],
                       input=refresh.encode(), capture_output=True)
    if w.returncode != 0:
        emit("error", detail=f"keychain write failed (exit {w.returncode}): {w.stderr.decode().strip()}")
        return 1
    back = secret(slot)
    if not hmac.compare_digest(back, refresh):
        emit("error", detail="keychain readback mismatch")
        return 1
    fresh = post(TOKEN_URL, {"client_id": cid, "client_secret": csecret,
                             "refresh_token": back, "grant_type": "refresh_token"})
    chans2 = mine(fresh["access_token"])
    if expect_id not in [c[0] for c in chans2]:
        emit("error", detail="stored token refreshed but channel check failed")
        return 1
    emit("connected", label=a.label, slot=slot, channel=chans2, google_account=email,
         scopes=sorted(granted))
    return 0


if __name__ == "__main__":
    sys.exit(main())
