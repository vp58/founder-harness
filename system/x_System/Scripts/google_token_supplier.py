"""One short-lived Google token for one named account, made in memory, never printed or saved.

The sign-in comes from the key store through get-secret.sh, which never prompts. Every token is checked with Google first: it
must belong to the account that was asked for and allow what the caller needs. Errors are fixed short reasons, never Google's
own text. See developers.google.com/identity/protocols/oauth2.
"""
from dataclasses import dataclass, field
from contextlib import contextmanager
import http.client
import json
import math
import os
import re
import signal
import socket
import threading
from pathlib import Path
import pwd
import subprocess
import time
import urllib.parse

TOKEN_HOST = 'oauth2.googleapis.com'
TOKEN_PATH = '/token'
IDENTITY_HOST = 'openidconnect.googleapis.com'
IDENTITY_PATH = '/v1/userinfo'
READ_HELPER = Path(__file__).resolve().with_name('get-secret.sh')
MAX_BODY = 65536
OPERATION_SECONDS = 20


# On a poor network the first packet of a new connection can get lost. Try a short time, then again on a new socket, instead of
# waiting out one dead attempt. Nothing has been sent before a connection is made, so no request is ever repeated here.
CONNECT_SLICE_SECONDS = 1.0
CONNECT_ATTEMPTS = 5


def fast_create_connection(address, timeout=socket._GLOBAL_DEFAULT_TIMEOUT,
                           source_address=None, *args, **kwargs):
    host, port = address
    infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    if not infos:
        raise OSError('no address')
    total = timeout if isinstance(timeout, (int, float)) else None
    slice_ = CONNECT_SLICE_SECONDS if total is None else min(CONNECT_SLICE_SECONDS, total)
    last = None
    for attempt in range(CONNECT_ATTEMPTS):
        family, kind, proto, _name, sockaddr = infos[attempt % len(infos)]
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(slice_)
            if source_address:
                sock.bind(source_address)
            sock.connect(sockaddr)
            sock.settimeout(total)
            return sock
        except OSError as error:
            last = error
            sock.close()
    raise last


class FastHTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection whose TCP connect fails fast and retries on a new socket."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = fast_create_connection


class TokenUnavailable(Exception):
    """Messages are fixed reason codes, never upstream errors or credentials."""


@dataclass(frozen=True)
class Profile:
    name: str
    email: str
    credential_name: str = ''
    system_approved: bool = False
    allowed_scopes: frozenset = frozenset()


# A Google client id. Your own comes with your sign-in, so there is nothing to fill in here.
CLIENT_ID = re.compile(r'\d{6,20}-[a-z0-9]{10,64}\.apps\.googleusercontent\.com')


# google_scopes.py is the one list of permissions.
# Loaded by explicit path rather than sys.path
# so every embedding context (including `python3 -I -S`) resolves the same file.
def _load_scope_catalogue():
    import importlib.util
    path = Path(__file__).resolve().with_name('google_scopes.py')
    spec = importlib.util.spec_from_file_location('google_scopes', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCOPE_CATALOGUE = _load_scope_catalogue()
_SCOPES = frozenset(SCOPE_CATALOGUE.ALLOWED)

PROFILES = {
    'work': Profile('work', 'you@company.example',
                    credential_name='google-work-oauth-bundle',
                    system_approved=True,
                    allowed_scopes=_SCOPES),
    'personal': Profile('personal', 'you@personal.example',
                        credential_name='google-personal-oauth-bundle',
                        system_approved=True,
                        allowed_scopes=_SCOPES),
}


@dataclass(frozen=True)
class AccessToken:
    value: str = field(repr=False)
    expires_at: float
    email: str


def clean_environment():
    # Do not inherit reader overrides, shell startup, proxies or tracing options. The names kept say where a Linux key store is.
    kept = {k: os.environ[k] for k in ('DBUS_SESSION_BUS_ADDRESS', 'XDG_RUNTIME_DIR', 'PASSWORD_STORE_DIR', 'GNUPGHOME') if os.environ.get(k)}
    return {**kept, 'HOME': pwd.getpwuid(os.getuid()).pw_dir,
            'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LANG': 'en_US.UTF-8'}


def read_system_bundle(name):
    env = clean_environment()
    env.update(THE_SYSTEM_SECRET_SYSTEM_ONLY='1',
               THE_SYSTEM_SECRET_FORCE_NONINTERACTIVE='1',
               THE_SYSTEM_SECRET_ALLOW_OP_FALLBACK='0',
               THE_SYSTEM_SECRET_DISABLE_OP_FALLBACK='1',
               THE_SYSTEM_SECRET_NO_ALERT='1',
               THE_SYSTEM_KEYCHAIN_TIMEOUT_SECONDS='3',
               THE_SYSTEM_KEYCHAIN_MAX_ATTEMPTS='1',
               THE_SYSTEM_KEYCHAIN_LOCK_WAIT_SECONDS='10')
    try:
        result = subprocess.run(['/bin/bash', str(READ_HELPER), name],
                                env=env, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=20, check=False)
        if result.returncode == 65:      # the name is not on the list, so nobody ever signed this account in
            raise TokenUnavailable('profile_not_system_provisioned')
        if result.returncode or len(result.stdout) > MAX_BODY:
            raise TokenUnavailable('system_credential_unavailable')
        return result.stdout
    except (OSError, subprocess.TimeoutExpired):
        raise TokenUnavailable('system_credential_unavailable') from None


@contextmanager
def request_deadline():
    """Bound DNS/TLS/body time too; socket timeouts alone allow slow trickles."""
    if (threading.current_thread() is not threading.main_thread()
            or signal.getitimer(signal.ITIMER_REAL) != (0.0, 0.0)):
        raise TokenUnavailable('deadline_context_unavailable')
    previous = signal.getsignal(signal.SIGALRM)
    def expired(_signum, _frame):
        raise TokenUnavailable('google_request_timed_out')
    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, 10)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def google_json(host, path, body=None, bearer=None):
    # Refresh tokens and identity reads are repeatable. Authorization-code
    # exchange is single-use and must never be replayed after an uncertain result.
    refresh = False
    if isinstance(body, bytes) and (host, path) == (TOKEN_HOST, TOKEN_PATH):
        try:
            refresh = urllib.parse.parse_qs(body.decode()).get('grant_type') == ['refresh_token']
        except (UnicodeError, ValueError):
            pass
    repeatable = refresh or (body is None and (host, path) == (IDENTITY_HOST, IDENTITY_PATH))
    attempts = 3 if repeatable else 1
    for attempt in range(attempts):
        try:
            return _google_json_once(host, path, body=body, bearer=bearer)
        except TokenUnavailable as error:
            if str(error) not in ('google_request_failed', 'google_request_timed_out') or attempt == attempts - 1:
                raise
            time.sleep(0.5 * (attempt + 1))


def _google_json_once(host, path, body=None, bearer=None):
    # Fixed hosts/paths only, direct TLS (no env proxies), no redirects/retries.
    if (host, path) not in ((TOKEN_HOST, TOKEN_PATH), (IDENTITY_HOST, IDENTITY_PATH)):
        raise TokenUnavailable('endpoint_rejected')
    conn = FastHTTPSConnection(host, timeout=5)
    headers = {'Accept': 'application/json'}
    if bearer is not None:
        headers['Authorization'] = 'Bearer ' + bearer
    if body is not None:
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    try:
        with request_deadline():
            conn.request('POST' if body is not None else 'GET', path, body, headers)
            response = conn.getresponse()
            raw = response.read(MAX_BODY + 1)
        if response.status in (400, 401) and body is not None and b'invalid_grant' in raw:
            raise TokenUnavailable('sign_in_ended_owner_must_sign_in_again')
        if response.status != 200 or len(raw) > MAX_BODY:
            raise TokenUnavailable('google_request_rejected')
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError()
        return value
    except (OSError, ValueError, http.client.HTTPException):
        raise TokenUnavailable('google_request_failed') from None
    finally:
        conn.close()


def supply(profile, required_scope, reader=read_system_bundle,
           transport=google_json, clock=time.monotonic):
    # Reject unapproved metadata before touching any credential store.
    if (not profile.system_approved or
            not profile.credential_name or not profile.email or
            required_scope not in profile.allowed_scopes):
        raise TokenUnavailable('profile_not_system_provisioned')
    try:
        raw = reader(profile.credential_name)
        if len(raw) > MAX_BODY:
            raise ValueError()
        bundle = json.loads(raw)
        if not isinstance(bundle, dict):
            raise ValueError()
        if not isinstance(bundle.get('client_id'), str) or not CLIENT_ID.fullmatch(bundle['client_id']):
            raise ValueError()
        if bundle.get('token_uri', 'https://' + TOKEN_HOST + TOKEN_PATH) != 'https://' + TOKEN_HOST + TOKEN_PATH:
            raise TokenUnavailable('endpoint_rejected')
        if any(not isinstance(bundle.get(k), str) or not bundle[k].strip()
               for k in ('refresh_token', 'client_secret')):
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise TokenUnavailable('credential_bundle_invalid') from None
    started = clock()
    body = urllib.parse.urlencode({'grant_type': 'refresh_token',
        'client_id': bundle['client_id'], 'client_secret': bundle['client_secret'],
        'refresh_token': bundle['refresh_token']}).encode()
    result = transport(TOKEN_HOST, TOKEN_PATH, body=body)
    if not isinstance(result, dict):
        raise TokenUnavailable('token_invalid_or_expired')
    value, lifetime = result.get('access_token'), result.get('expires_in')
    kind = result.get('token_type')
    if (not isinstance(value, str) or not value or any(c.isspace() for c in value)
            or len(value) > 16384 or not re.fullmatch(r'[A-Za-z0-9._~+/-]+=*', value)
            or not isinstance(kind, str) or kind.lower() != 'bearer'
            or type(lifetime) not in (int, float) or not math.isfinite(lifetime)
            or not 60 <= lifetime <= 7200):
        raise TokenUnavailable('token_invalid_or_expired')
    granted = result.get('scope')
    if isinstance(granted, str) and not SCOPE_CATALOGUE.covers(granted.split(), required_scope):
        raise TokenUnavailable('owner_did_not_allow_this')
    if (not isinstance(granted, str)
            or not set(granted.split()).issubset(profile.allowed_scopes)):
        raise TokenUnavailable('scope_unverified')
    identity = transport(IDENTITY_HOST, IDENTITY_PATH, bearer=value)
    if (not isinstance(identity, dict) or str(identity.get('email')).casefold() != profile.email.casefold() or identity.get('email_verified') is not True
            or not isinstance(identity.get('sub'), str) or not identity['sub']):
        raise TokenUnavailable('account_unverified')
    expires_at = started + lifetime
    if expires_at - clock() < OPERATION_SECONDS + 15:
        raise TokenUnavailable('token_invalid_or_expired')
    return AccessToken(value, expires_at, profile.email)
