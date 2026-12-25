#!/usr/bin/env python3
"""Sign in to Google once, so scheduled jobs and scripts can use your account. You run this, in Terminal. An agent never does.

  setup.py work --client FILE         the first time, with the client file you downloaded from Google
  setup.py work                       reading only: mail, calendar and files
  setup.py work --allow drafts        reading, and writing email drafts
  setup.py work --allow drafts sort calendar files
  setup.py work --read-only           back to reading only
  setup.py seo                        reading Search Console and Analytics, for the marketing packs
  setup.py seo-write                  the same, and handing sitemaps to Search Console
  setup.py work --check               looks at what is ready. It changes nothing and opens nothing

Your browser opens on Google's own page. You sign in there, so this script never sees your password. What Google hands back is
kept in this computer's key store and nowhere else. Run it again at any time to change what is allowed or to renew a sign-in.
"""
import argparse
import base64
import hashlib
import http.server
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import google_scopes as scopes  # noqa: E402
import google_token_supplier as supplier  # noqa: E402

_WORK = supplier.PROFILES['work']
PROFILES = {**supplier.PROFILES, **{
    name: supplier.Profile(name, _WORK.email, credential_name=f'google-{name}-token', system_approved=True, allowed_scopes=scopes.SEO_FULL | scopes.ALLOWED)
    for name in ('seo', 'seo-write')}}
FIXED = {'seo': frozenset(scopes.SEO_CORE), 'seo-write': frozenset(scopes.SEO_CORE) | {scopes.A + 'webmasters'}}      # nothing to choose here
STORE = HERE.parent / 'keychain_login_write.py'
SIGN_IN_PAGE = 'https://accounts.google.com/o/oauth2/v2/auth?'
WAIT_SECONDS = 900


class SetupError(Exception):
    """A plain sentence for the owner. It never holds a key, a code or Google's raw answer."""


def client_file(account):
    return Path.home() / '.config' / ('gws-' + account.replace('seo-write', 'work').replace('seo', 'work')) / 'client_secret.json'


def stored(account, read=supplier.read_system_bundle):
    """What an earlier sign-in kept, or an empty dict."""
    try:
        kept = json.loads(read(PROFILES[account].credential_name))
        return kept if isinstance(kept, dict) else {}
    except (supplier.TokenUnavailable, ValueError):
        return {}


def told(granted):
    """What these permissions allow, in words."""
    return '; '.join(([scopes.describe(granted)] if scopes.levels_in(granted) else [])
                     + [words for s, words in (('analytics.readonly', 'read Analytics'), ('webmasters.readonly', 'read Search Console'), ('webmasters', 'change Search Console')) if scopes.A + s in granted]) \
        or ', '.join(sorted(s.rsplit('/', 1)[-1] for s in granted if s not in scopes.WHO)) or 'nothing yet'


def client_for(path, kept):
    """(client id, client secret): from the file downloaded from Google, else from the last sign-in."""
    if path.is_file():
        try:
            body = json.loads(path.read_bytes())['installed']
            pair = body['client_id'], body['client_secret']
        except (OSError, ValueError, KeyError, TypeError):
            raise SetupError(f'{path} is not the file of a "Desktop app" client. Download it again from https://console.cloud.google.com/auth/clients') from None
    else:
        pair = kept.get('client_id'), kept.get('client_secret')
        if not all(pair):
            raise SetupError(f'Name the client file you downloaded from Google: --client <file>. There is none at {path}. The guide x_System/Skills/_setup_guides/google-workspace.md says how to get it.')
    if not all(isinstance(v, str) and 0 < len(v) < 512 for v in pair) or not supplier.CLIENT_ID.fullmatch(pair[0]):
        raise SetupError('The client id does not look like one from Google.')
    return pair


def wanted(account, levels, kept):
    """The permissions to ask for: what this account already had and what was named now. An empty list means reading only."""
    if account in FIXED:
        return FIXED[account]
    if levels == []:
        return frozenset(scopes.for_levels([]))
    had = scopes.levels_in([s for s in kept.get('scopes', []) if isinstance(s, str)])
    return frozenset(scopes.for_levels({*had, *(levels or [])}))


def sign_in(email, client_id, client_secret, ask, open_page=webbrowser.open, exchange=supplier.google_json, wait=WAIT_SECONDS):
    """Google's answer to one sign-in. The answer comes back to this computer only, and only for the page opened here."""
    state, verifier, answer = secrets.token_urlsafe(32), secrets.token_urlsafe(48), {}
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()

    class Callback(http.server.BaseHTTPRequestHandler):
        timeout = 10

        def do_GET(self):
            page = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(page.query)
            ours = page.path == '/callback' and secrets.compare_digest(query.get('state', [''])[0].encode(), state.encode())
            if ours and ('code' in query or 'error' in query):
                answer.update(query)
            self.send_response(200 if ours else 400)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(b'Done. Go back to Terminal.' if ours else b'This page does not belong to the sign-in that is open.')

        def log_message(self, *_args):      # the address holds the one-time code
            pass

    with http.server.HTTPServer(('127.0.0.1', 0), Callback) as server:
        server.timeout = 1
        back = f'http://127.0.0.1:{server.server_port}/callback'
        url = SIGN_IN_PAGE + urllib.parse.urlencode({
            'client_id': client_id, 'redirect_uri': back, 'response_type': 'code', 'scope': ' '.join(sorted(ask)), 'access_type': 'offline',
            'prompt': 'consent select_account', 'login_hint': email, 'state': state, 'code_challenge': challenge, 'code_challenge_method': 'S256'})
        print(f'\nIn the browser, sign in as {email} and tick the boxes you agree to.\nIf no page opens, paste this address into a browser on this computer:\n\n{url}\n', flush=True)
        open_page(url)
        end = time.monotonic() + wait
        while not answer and time.monotonic() < end:
            server.handle_request()
    if 'code' not in answer:
        raise SetupError('Google did not finish the sign-in. Nothing was stored. Run this again when you are ready.')
    # A code works once, so this request is never repeated.
    return exchange(supplier.TOKEN_HOST, supplier.TOKEN_PATH, body=urllib.parse.urlencode({
        'code': answer['code'][0], 'client_id': client_id, 'client_secret': client_secret, 'redirect_uri': back,
        'grant_type': 'authorization_code', 'code_verifier': verifier}).encode())


def bundle_for(account, client_id, client_secret, tokens, prove=supplier.supply):
    """The text to keep, after proving with Google that it works and belongs to the right account."""
    profile, got = PROFILES[account], str(tokens.get('scope', '')).split()
    if not isinstance(tokens.get('refresh_token'), str) or not tokens['refresh_token']:
        raise SetupError('Google gave no lasting sign-in. Remove the app at https://myaccount.google.com/connections, then run this again.')
    if not scopes.covers(got, scopes.EMAIL_ADDRESS):
        raise SetupError('Google did not say which account this is, so nothing was stored. Run this again and leave that box ticked.')
    text = json.dumps({'client_id': client_id, 'client_secret': client_secret, 'refresh_token': tokens['refresh_token'],
                       'token_uri': 'https://oauth2.googleapis.com/token', 'scopes': got, 'email': profile.email}, separators=(',', ':'))
    try:
        prove(profile, scopes.EMAIL_ADDRESS, reader=lambda _name: text.encode())
    except supplier.TokenUnavailable as error:
        if str(error) == 'account_unverified':
            raise SetupError(f'That was not {profile.email}. Nothing was stored. Run this again and choose that address.') from None
        raise
    return text


def keep(account, text, read=supplier.read_system_bundle):
    """Put it in the key store through the one script that writes there, then read it back the way jobs will."""
    name = PROFILES[account].credential_name
    done = subprocess.run([sys.executable, str(STORE), '--allow-agents', name], input=text, capture_output=True, text=True, timeout=90)
    if done.returncode:
        raise SetupError('The sign-in worked, but this computer\'s key store did not take it: ' + done.stderr.strip()[:300])
    try:
        back = read(name).decode().strip()
    except supplier.TokenUnavailable:
        raise SetupError('The sign-in worked and was stored, but this computer cannot read it back now, so jobs cannot either. Unlock your key store '
                         '(on a Mac, the login Keychain), then run this again with --check. You do not need to sign in again.') from None
    if back != text:
        raise SetupError('The sign-in was stored but does not read back the same. Run this again.')


def check(account, path, ask, kept):
    profile = PROFILES[account]
    print(f'{account}: {profile.email}')
    print('  client file:     ' + (f'found at {path}' if path.is_file() else 'not there' + (', and not needed: the last sign-in kept it' if kept.get('client_id') else f'. Expected at {path}')))
    print('  stored sign-in:  ' + (f'yes, allows {told(kept.get("scopes", []))}' if kept.get('refresh_token') else 'none'))
    print('  next sign-in:    would ask for ' + told(ask))
    client_for(path, kept)
    print('  Ready. Nothing was changed.')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('account', choices=sorted(PROFILES))
    parser.add_argument('--allow', nargs='+', choices=[n for n in scopes.LEVELS if n != 'read'], metavar='WHAT',
                        help='added to what this account already allows: ' + '; '.join(f'{n}: {scopes.LEVELS[n][0]}' for n in scopes.LEVELS if n != 'read'))
    parser.add_argument('--read-only', action='store_true', help='reading only, also when this account was allowed more before')
    parser.add_argument('--client', type=Path, help='the client file you downloaded from Google. Needed the first time only')
    parser.add_argument('--check', action='store_true', help='look only: no sign-in, no change')
    a = parser.parse_args(argv)
    email, path = PROFILES[a.account].email, a.client or client_file(a.account)
    try:
        if email.endswith('.example'):
            raise SetupError(f'Your {a.account} address is not set yet. Run: x_System/Scripts/harness owner {"personal" if a.account == "personal" else "work"}_email=<your address>')
        kept = stored(a.account)
        if not kept and a.account in FIXED:      # the same Google client as your mail
            kept = {k: v for k, v in stored('work').items() if k.startswith('client_')}
        ask = wanted(a.account, [] if a.read_only else a.allow, kept)
        if a.check:
            check(a.account, path, ask, kept)
            return 0
        if not (sys.stdin.isatty() and sys.stdout.isatty()) or os.geteuid() == 0:
            raise SetupError('Only the owner runs this, as themselves, in a Terminal window.')
        client = client_for(path, kept)
        print('Google will be asked for: ' + told(ask))
        tokens = sign_in(email, *client, ask)
        keep(a.account, bundle_for(a.account, *client, tokens))
        got = str(tokens.get('scope', '')).split()
        print(f'Done. {email} is signed in and allows {told(got)}.')
        if short := scopes.missing(got, ask):
            print('You left out: ' + ', '.join(s.rsplit('/', 1)[-1] for s in short) + '. That is fine; the scripts that need it will say so.')
        if path.is_file():
            print(f'The key store now holds what is in {path}. Delete that file, so the client secret is not left on disk.')
        return 0
    except SetupError as error:
        print(error, file=sys.stderr)
    except supplier.TokenUnavailable as error:
        print(f'Google could not be checked ({error}). Nothing new was stored.', file=sys.stderr)
    except KeyboardInterrupt:
        print('\nStopped. Nothing was stored.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
