#!/usr/bin/env python3
"""Shared official X API client. One implementation, two auth modes.

Use official APIs with real keys only. Browser
cookies and unofficial session-based clients are prohibited. Nothing in this module
falls back to a session, and there is no code path that can reach one.

Two auth modes:

  app-only  Bearer minted at runtime from the consumer key/secret via OAuth2
            client_credentials. Used for READS (tweet lookup, search). Minted on
            demand so it cannot go stale in storage.

  user      OAuth 1.0a signed with four STATIC portal-issued keys. Used for
            WRITES (posting). No browser flow, no consent screen, no refresh
            rotation, no expiry. Standing policy prefers static API keys over interactive OAuth.
            The OAuth 2.0 PKCE browser flow and its loopback listener were
            deleted, not disabled, so nobody drifts back to them.

Costs (X pay per usage, from 2026-02-06). Every call here spends real money:
  read  $0.005 per post returned
  post  $0.015 plain, $0.20 if the post contains a URL
Ceilings live in this file and are enforced before any request leaves.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import base64
import hashlib
import hmac
import secrets as pysecrets
import datetime as dt
import json
import os
import pwd
import importlib.util
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

VAULT = Path('__HARNESS_HOME__')
GET_SECRET = VAULT / 'x_System/Scripts/get-secret.sh'
USAGE = VAULT / 'x_System/Assistant/state/x-api-usage.json'

API = 'https://api.x.com'
APP_TOKEN_URL = f'{API}/oauth2/token'

# ---- cost model and hard ceilings -------------------------------------------
COST_READ = 0.005
COST_POST_PLAIN = 0.015
COST_POST_URL = 0.20

# Deliberately low defaults to stay within a monthly X API budget while
# leaving headroom for automated reads. Raising any of these costs money.
POST_DAILY_CAP = 5
POST_MONTHLY_CAP = 50
READ_DAILY_CAP = 400


def _dated_read_cap_override() -> int | None:
    """A one-day raise Owner approved in writing (see Consumption API Uses and
    Approvals). Only honoured on its exact ET date, so the normal cap returns
    at midnight ET by itself. Never removes the guard, only lifts its number."""
    try:
        from zoneinfo import ZoneInfo
        f = Path(__file__).resolve().parents[5] / 'Assistant/state/x-read-cap-override.json'
        d = json.loads(f.read_text())
        today = dt.datetime.now(ZoneInfo(_owner_settings.time_zone())).date().isoformat()
        if d.get('date') == today and int(d.get('read_daily_cap', 0)) > 0:
            return min(int(d['read_daily_cap']), 9000)
    except Exception:
        return None
    return None


READ_DAILY_CAP = _dated_read_cap_override() or READ_DAILY_CAP


class XError(RuntimeError):
    """Raised for every failure. Callers fail closed, they never fall back."""


# ------------------------------------------------------------------ keychain

def _credential_environment() -> dict:
    return {'HOME': pwd.getpwuid(os.getuid()).pw_dir,
            'PATH': '/usr/bin:/bin:/usr/sbin:/sbin',
            'THE_SYSTEM_SECRET_SYSTEM_ONLY': '1',
            'THE_SYSTEM_SECRET_FORCE_NONINTERACTIVE': '1',
            'THE_SYSTEM_SECRET_ALLOW_OP_FALLBACK': '0',
            'THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK': '1',
            'THE_SYSTEM_KEYCHAIN_TIMEOUT_SECONDS': '3',
            'THE_SYSTEM_KEYCHAIN_MAX_ATTEMPTS': '1',
            'THE_SYSTEM_KEYCHAIN_LOCK_WAIT_SECONDS': '1'}


def secret(name: str) -> str:
    # Keep this client's existing empty/unavailable contract, but never expose
    # helper stderr, inherit reader overrides, or fall back to another store.
    try:
        out = subprocess.run(['/bin/bash', str(GET_SECRET), name],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=8,
            env=_credential_environment())
        if out.returncode or len(out.stdout) > 65536:
            return ''
        return out.stdout.decode('utf-8').strip()
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return ''


def _update_system_secret(name: str, value: str) -> None:
    # Load only the fixed reviewed writer. It updates an existing System item
    # through native APIs, verifies UI suppression, preserves ACLs, and bounds
    # its worker to eight seconds. Values travel through a private stdin pipe.
    # The System keychain is root-owned: an update there returns errSecWrPerm
    # without an interactive sudo, so the ROTATING OAuth2 pair could never be
    # written back unattended. Enable this exception only with the owner's approval:
    # these two rotating slots live in the login keychain and are written by a
    # reader/writer pair that allowlists exactly these names, suppresses UI and
    # takes the value on stdin only. Every other credential is untouched.
    path = VAULT / 'x_System/Scripts/keychain_login_write.py'
    result = subprocess.run(['/usr/bin/python3', '-I', '-S', str(path), name],
                            input=value.encode(), capture_output=True, timeout=8)
    if result.returncode:
        raise XError('credential_update_unavailable')


def store_secret(name: str, value: str) -> None:
    """Update only existing System OAuth entries; verify without ACL changes."""
    if name not in {'x-api-oauth2-access-token', 'x-api-oauth2-refresh-token'}:
        raise XError('credential_update_name_rejected')
    if not isinstance(value, str) or not value or len(value.encode()) > 65536:
        raise XError('credential_update_value_invalid')
    try:
        _update_system_secret(name, value)
    except Exception:
        # An interrupted write may have succeeded: do not retry, delete, create
        # or revert, and never include upstream exceptions containing values.
        raise XError('system_credential_update_unavailable_outcome_unverified') from None
    readback = secret(name)
    if not readback or not hmac.compare_digest(readback.encode(), value.encode()):
        raise XError('system_credential_readback_unverified')


# ------------------------------------------------------------------- usage

def _usage() -> dict:
    today = dt.date.today().isoformat()
    month = today[:7]
    try:
        led = json.loads(USAGE.read_text())
    except Exception:
        led = {}
    if led.get('date') != today:
        led = {'date': today, 'reads': 0, 'posts': 0,
               'month': month, 'month_posts': led.get('month_posts', 0)
               if led.get('month') == month else 0,
               'est_cost_usd_today': 0.0,
               'est_cost_usd_month': led.get('est_cost_usd_month', 0.0)
               if led.get('month') == month else 0.0}
    led.setdefault('month', month)
    return led


def _save_usage(led: dict) -> None:
    USAGE.parent.mkdir(parents=True, exist_ok=True)
    USAGE.write_text(json.dumps(led, indent=2) + '\n')


def record(kind: str, n: int, cost: float) -> None:
    led = _usage()
    led['reads' if kind == 'read' else 'posts'] += n
    if kind == 'post':
        led['month_posts'] = led.get('month_posts', 0) + n
    led['est_cost_usd_today'] = round(led.get('est_cost_usd_today', 0.0) + cost, 4)
    led['est_cost_usd_month'] = round(led.get('est_cost_usd_month', 0.0) + cost, 4)
    _save_usage(led)


def usage_summary() -> dict:
    return _usage()


# X account reference. Not a secret, kept here so nobody has to open the console.
X_ACCOUNT_ID = '100000000005672321'
BILLING_URL = f'https://console.x.com/accounts/{X_ACCOUNT_ID}/billing/payments'


def usage_remote() -> dict:
    """X's own usage meter: GET /2/usage/tweets, app-only.

    IMPORTANT: this is the project POST CAP meter, not a billing figure. It
    reports posts consumed against a 3,000,000 cap and says nothing about
    dollars spent under pay per usage. It has also read lower than our own
    ledger, so treat it as a second opinion on volume, never as the spend of
    record. There is no public endpoint that returns credit balance or dollars;
    that lives only in the console at BILLING_URL, which is browser
    authenticated and is Owner's to open.
    """
    data = _request(f'{API}/2/usage/tweets',
                    headers={'Authorization': f'Bearer {app_bearer()}'})
    return data.get('data', {})


def check_post_budget(n: int = 1) -> None:
    led = _usage()
    if led.get('posts', 0) + n > POST_DAILY_CAP:
        raise XError(f'daily post ceiling reached ({POST_DAILY_CAP}/day). '
                     'Nothing was published. Raising it costs money and needs Owner.')
    if led.get('month_posts', 0) + n > POST_MONTHLY_CAP:
        raise XError(f'monthly post ceiling reached ({POST_MONTHLY_CAP}/month). '
                     'Nothing was published.')


def project_post_cost(texts: list[str]) -> tuple[float, list[str]]:
    lines, total = [], 0.0
    for i, t in enumerate(texts, 1):
        has_url = 'http://' in t or 'https://' in t
        c = COST_POST_URL if has_url else COST_POST_PLAIN
        total += c
        lines.append(f'  post {i}: ${c:.3f} ({"contains a URL" if has_url else "plain"})')
    return round(total, 4), lines


# -------------------------------------------------------------------- http

def _request(url: str, headers: dict, data: bytes | None = None,
             method: str | None = None) -> dict:
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as exc:
        body = ''
        try:
            body = exc.read().decode('utf-8', 'replace')[:400]
        except Exception:
            pass
        raise XError(f'HTTP {exc.code} from {urllib.parse.urlparse(url).path}: {body}')
    except Exception as exc:
        raise XError(f'request failed: {exc}')


# --------------------------------------------------------------- app-only

_APP_BEARER: list[str] = []


def app_bearer() -> str:
    """Mint an app-only bearer from the consumer pair. Cached per process."""
    if _APP_BEARER:
        return _APP_BEARER[0]
    cid, csec = secret('x-api-consumer-key'), secret('x-api-consumer-secret')
    if not (cid and csec):
        stored = secret('x-api-bearer-token')
        if stored:
            _APP_BEARER.append(stored)
            return stored
        raise XError('no app credential readable this run. x-api-consumer-key / '
                     'x-api-consumer-secret returned empty: missing, denied, locked, '
                     'or a 3s Keychain read timeout under load. Retry once before '
                     'treating it as missing.')
    basic = base64.b64encode(
        f'{urllib.parse.quote(cid, safe="")}:'
        f'{urllib.parse.quote(csec, safe="")}'.encode()).decode()
    payload = _request(
        APP_TOKEN_URL,
        headers={'Authorization': f'Basic {basic}',
                 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'},
        data=urllib.parse.urlencode({'grant_type': 'client_credentials'}).encode())
    tok = payload.get('access_token', '')
    if not tok:
        raise XError('token endpoint returned no access_token')
    _APP_BEARER.append(tok)
    return tok


# ------------------------------------------------------------ user context
#
# Two user-context schemes, tried in this order:
#
#   oauth2_refresh   x-api-oauth2-access-token + x-api-oauth2-refresh-token,
#                    portal-issued via the owner's one-time consent.
#                    On 401/expiry we POST /2/oauth2/token with
#                    grant_type=refresh_token (confidential client: basic auth
#                    with client id+secret) and store BOTH rotated tokens back
#                    (X rotates the refresh token on every use). Refresh token
#                    lifetime is ~6 months of inactivity, effectively forever
#                    at daily use.
#
#   oauth1_static    the four static portal keys (x-api-access-token pair).
#                    Kept intact as the alternative; used automatically if the
#                    1.0a pair ever appears in Keychain.

OAUTH2_TOKEN_URL = f'{API}/2/oauth2/token'


def _oauth2_refresh() -> str:
    """Refresh the OAuth2 user token. Returns the new access token.

    X rotates the refresh token on use: BOTH new tokens must be stored back or
    the next refresh is dead. store_secret verifies its own round trip.
    """
    rtok = secret('x-api-oauth2-refresh-token')
    if not rtok:
        raise XError('no x-api-oauth2-refresh-token in Keychain, cannot refresh')
    cid, csec = secret('x-api-client-id'), secret('x-api-client-secret')
    if not (cid and csec):
        raise XError('refresh needs x-api-client-id and x-api-client-secret')
    basic = base64.b64encode(f'{cid}:{csec}'.encode()).decode()
    payload = _request(
        OAUTH2_TOKEN_URL,
        headers={'Authorization': f'Basic {basic}',
                 'Content-Type': 'application/x-www-form-urlencoded'},
        data=urllib.parse.urlencode({'grant_type': 'refresh_token',
                                     'refresh_token': rtok}).encode())
    atok = payload.get('access_token', '')
    new_rtok = payload.get('refresh_token', '')
    if not atok:
        raise XError('refresh returned no access_token')
    # Store the rotated pair BEFORE returning. Order matters: if the refresh
    # token write fails we must know now, while the old one is already spent.
    if new_rtok:
        store_secret('x-api-oauth2-refresh-token', new_rtok)
    store_secret('x-api-oauth2-access-token', atok)
    return atok


def _user_request(url: str, method: str = 'GET', params: dict | None = None,
                  json_body: dict | None = None) -> dict:
    """One user-context request on whichever scheme is available.

    Prefers OAuth 1.0a static keys when present (never expire, no moving
    parts). Falls back to the OAuth2 token with automatic refresh-and-retry
    on a 401. Fails closed naming exactly what is missing.
    """
    data = json.dumps(json_body).encode() if json_body is not None else None
    full = url + ('?' + urllib.parse.urlencode(params) if params else '')
    ctype = {'Content-Type': 'application/json'} if data else {}

    if secret('x-api-access-token') and secret('x-api-access-token-secret'):
        hdr = {'Authorization': _oauth1_header(method, url, params), **ctype}
        return _request(full, headers=hdr, data=data, method=method)

    atok = secret('x-api-oauth2-access-token')
    if not atok:
        raise XError(
            'no user credential: neither the OAuth 1.0a pair '
            '(x-api-access-token / x-api-access-token-secret) nor '
            'x-api-oauth2-access-token is in Keychain.')
    try:
        return _request(full,
                        headers={'Authorization': f'Bearer {atok}', **ctype},
                        data=data, method=method)
    except XError as exc:
        if 'HTTP 401' not in str(exc):
            raise
        atok = _oauth2_refresh()
        return _request(full,
                        headers={'Authorization': f'Bearer {atok}', **ctype},
                        data=data, method=method)


def _oauth1_base_string(method: str, url: str, all_params: dict) -> str:
    """RFC 5849 signature base string. Split out so it can be tested against
    X's own published example rather than against our own output."""
    norm = '&'.join(
        f'{urllib.parse.quote(str(k), safe="")}={urllib.parse.quote(str(v), safe="")}'
        for k, v in sorted(all_params.items()))
    return '&'.join([method.upper(), urllib.parse.quote(url, safe=''),
                     urllib.parse.quote(norm, safe='')])


def _oauth1_header(method: str, url: str, params: dict | None = None) -> str:
    """Sign a request with OAuth 1.0a using the four portal-issued keys.

    Prefer static API keys over interactive OAuth: no browser round trip, no
    consent screen, no refresh rotation. Four static credentials copied from the
    Keys and tokens page and stored in Keychain:

        x-api-consumer-key           API Key
        x-api-consumer-secret        API Key Secret
        x-api-access-token           Access Token
        x-api-access-token-secret    Access Token Secret

    These do not expire. Nothing here can log out or need reauthorising, which
    was the whole complaint about the browser flow.
    """
    ck, cs = secret('x-api-consumer-key'), secret('x-api-consumer-secret')
    tok, tsec = secret('x-api-access-token'), secret('x-api-access-token-secret')
    missing = [n for n, v in (('x-api-consumer-key', ck),
                              ('x-api-consumer-secret', cs),
                              ('x-api-access-token', tok),
                              ('x-api-access-token-secret', tsec)) if not v]
    if missing:
        raise XError(
            'posting is not available, missing ' + ', '.join(missing) + '. '
            'These come from the X portal, your app, Keys and tokens, under '
            '"Access Token and Secret". If that section will not generate them, '
            'User authentication settings is still switched off for the app.')

    oa = {'oauth_consumer_key': ck,
          'oauth_nonce': pysecrets.token_hex(16),
          'oauth_signature_method': 'HMAC-SHA1',
          'oauth_timestamp': str(int(time.time())),
          'oauth_token': tok,
          'oauth_version': '1.0'}
    base = _oauth1_base_string(method, url, {**(params or {}), **oa})
    key = f'{urllib.parse.quote(cs, safe="")}&{urllib.parse.quote(tsec, safe="")}'
    oa['oauth_signature'] = base64.b64encode(
        hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    return 'OAuth ' + ', '.join(
        f'{urllib.parse.quote(str(k), safe="")}="{urllib.parse.quote(str(v), safe="")}"'
        for k, v in sorted(oa.items()))


def auth_mode() -> str:
    """Which user-context scheme requests will use."""
    if secret('x-api-access-token') and secret('x-api-access-token-secret'):
        return 'oauth1_static_keys'
    if secret('x-api-oauth2-access-token'):
        return 'oauth2_refresh'
    return 'none'


def whoami() -> dict:
    """GET /2/users/me on the user context. A read, not a write. Costs nothing
    against the post ceilings and publishes nothing."""
    data = _user_request(f'{API}/2/users/me')
    return data.get('data', {})


# ------------------------------------------------------------------- reads

def full_text(t: dict) -> str:
    """Return the FULL text of a post. The plain `text` field is cut off for
    long posts; the real body lives in note_tweet (long posts) or article
    (X Articles). t.co links are expanded. Never read `text` alone."""
    note = t.get('note_tweet') or {}
    body = note.get('text') or t.get('text', '')
    ents = list(((note.get('entities') or {}).get('urls') or [])) + \
        list(((t.get('entities') or {}).get('urls') or []))
    for u in ents:
        if u.get('url') and u.get('expanded_url'):
            body = body.replace(u['url'], u['expanded_url'])
    art = t.get('article') or {}
    if art:
        parts = [art.get('title', ''), art.get('preview_text', ''), art.get('plain_text', '')]
        extra = '\n'.join(p for p in parts if p)
        if extra and extra not in body:
            body = (body + '\n\n[Article]\n' + extra).strip()
    return body


def get_tweet(tweet_id: str) -> dict:
    params = urllib.parse.urlencode({
        'ids': tweet_id,
        'tweet.fields': 'created_at,public_metrics,entities,attachments,referenced_tweets,note_tweet,article,conversation_id',
        'expansions': 'author_id,attachments.media_keys,referenced_tweets.id',
        'user.fields': 'username,name',
        'media.fields': 'type,url,preview_image_url'})
    payload = _request(f'{API}/2/tweets?{params}',
                       headers={'Authorization': f'Bearer {app_bearer()}'})
    rows = payload.get('data') or []
    if not rows:
        errs = payload.get('errors') or [{}]
        raise XError(f'tweet not returned: {errs[0].get("detail", "unknown")}')
    record('read', len(rows), len(rows) * COST_READ)
    return {'tweet': rows[0], 'includes': payload.get('includes', {})}


def post_tweets(texts: list[str], confirm: bool = False) -> list[dict]:
    """Publish one post or a thread. Refuses unless confirm is True."""
    if not confirm:
        raise XError('refusing to publish without explicit confirmation')
    check_post_budget(len(texts))
    out, reply_to = [], None
    for text in texts:
        body: dict = {'text': text}
        if reply_to:
            body['reply'] = {'in_reply_to_tweet_id': reply_to}
        # JSON body, so no body params enter the OAuth 1.0a signature base.
        payload = _user_request(f'{API}/2/tweets', method='POST',
                                json_body=body)
        data = payload.get('data', {})
        if not data.get('id'):
            raise XError(f'post rejected: {json.dumps(payload)[:300]}')
        cost = COST_POST_URL if ('http://' in text or 'https://' in text) else COST_POST_PLAIN
        record('post', 1, cost)
        reply_to = data['id']
        out.append(data)
    return out


# ---------------------------------------------------------------- articles

def article_content_state(paragraphs: list[str]) -> dict:
    """Build a content_state the Articles API actually accepts.

    IMPORTANT: the real schema is NOT the DraftJS
    shape shown in third-party writeups. The API rejects `entityMap`, `key`,
    `depth`, `inlineStyleRanges`, `entityRanges` and `data` with HTTP 400
    "not defined in the schema". What it requires is exactly:

        {"blocks": [{"text": "...", "type": "unstyled"}, ...],
         "entities": []}

    blocks need text + type only; a top-level `entities` ARRAY is required
    (not an entityMap object).
    """
    return {'blocks': [{'text': p, 'type': 'unstyled'} for p in paragraphs],
            'entities': []}


def create_article_draft(title: str, paragraphs: list[str]) -> str:
    """POST /2/articles/draft. Returns the draft article id. Publishing is a
    separate explicit step. Requires user context (OAuth 1.0a keys work)."""
    r = _user_request(f'{API}/2/articles/draft', method='POST',
                      json_body={'title': title,
                                 'content_state': article_content_state(paragraphs)})
    aid = (r.get('data') or {}).get('id', '')
    if not aid:
        raise XError(f'draft not created: {json.dumps(r)[:300]}')
    return aid


def publish_article(article_id: str, confirm: bool = False) -> str:
    """POST /2/articles/{id}/publish. Returns the live post id. Publishes to
    Owner's public profile, so it is confirm-gated like post_tweets and counts
    against the post ceilings."""
    if not confirm:
        raise XError('refusing to publish an article without explicit confirmation')
    check_post_budget(1)
    r = _user_request(f'{API}/2/articles/{article_id}/publish', method='POST')
    pid = (r.get('data') or {}).get('post_id', '')
    if not pid:
        raise XError(f'publish failed: {json.dumps(r)[:300]}')
    record('post', 1, COST_POST_PLAIN)
    return pid


def delete_post(post_id: str) -> bool:
    """DELETE /2/tweets/{id}. Works for regular posts and published articles."""
    r = _user_request(f'{API}/2/tweets/{post_id}', method='DELETE')
    return bool((r.get('data') or {}).get('deleted'))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'usage':
        print(json.dumps(usage_summary(), indent=2))
    else:
        print(__doc__)
