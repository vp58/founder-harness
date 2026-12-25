"""Google SEO OAuth credentials backed only by Harness Keychain.

Refresh access tokens in memory. The long-lived refresh token remains in
Keychain; Google API libraries do not require a plaintext token file.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[6]
READ_ACCOUNT = "google-seo-token"
WRITE_ACCOUNT = "google-seo-write-token"
REFRESH_ATTEMPTS = 4
REFRESH_BACKOFF = 0.75


class CredentialError(RuntimeError):
    pass


def load_credentials(scopes, account=READ_ACCOUNT, *, refresh=True):
    from google.oauth2.credentials import Credentials
    env = dict(os.environ, THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK="1",
               THE_SYSTEM_SECRET_ALLOW_OP_FALLBACK="0")
    try:
        result = subprocess.run([str(ROOT / "x_System/Scripts/get-secret.sh"), account],
            capture_output=True, text=True, env=env, timeout=100)
    except subprocess.TimeoutExpired:
        raise CredentialError(f"Keychain lookup timed out for {account}") from None
    if result.returncode:
        # get-secret.sh says why and never prints a value.
        slot = "seo-write" if account == WRITE_ACCOUNT else "seo"
        why = {65: "never set up", 1: "never set up", 75: "the key store is locked, unlock this computer"}.get(result.returncode, "the key store did not answer")
        if why == "never set up":
            why += f". The owner runs: python3 x_System/Scripts/google-setup/setup.py {slot}"
        raise CredentialError(f"Keychain credential {account} unavailable: {why}")
    try:
        info = json.loads(result.stdout)
        creds = Credentials.from_authorized_user_info(info, scopes)
        if refresh and creds.expired and creds.refresh_token:
            from google.auth.transport.requests import Request
            # Outbound HTTPS requests can fail intermittently, and
            # a dropped refresh is indistinguishable here from a revoked token:
            # both used to surface as "credential invalid or refresh failed",
            # which sends anyone debugging it straight at the credential when
            # nothing is wrong with it. Retry the transport a few times before
            # believing the credential is bad.
            last = None
            for attempt in range(REFRESH_ATTEMPTS):
                try:
                    creds.refresh(Request())
                    last = None
                    break
                except Exception as error:  # transport or OAuth failure
                    last = error
                    if attempt < REFRESH_ATTEMPTS - 1:
                        time.sleep(REFRESH_BACKOFF * (attempt + 1))
            if last is not None:
                raise last
        if refresh and not creds.valid:
            raise ValueError("invalid credentials")
        return creds
    except Exception:
        # OAuth exceptions may contain upstream payloads; never expose them.
        raise CredentialError(f"Google SEO OAuth credential {account} invalid or refresh failed") from None


