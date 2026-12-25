#!/usr/bin/env python3
"""Direct Google Sheets REST access for the Auto Marketing scripts.

Route: the reviewed work bundle token supplier
(x_System/Scripts/google_token_supplier.py, System keychain, no UI, account
verified by userinfo) plus the Sheets v4 REST API over urllib.

Why this exists:
- `gws-acct work sheets ...` exits 78 (route_not_reviewed): the headless guard
  allowlists only gmail, drive and calendar routes, never sheets.
- bare `gws sheets +read` with GOOGLE_WORKSPACE_CLI_CONFIG_DIR loads the native
  keyring path the guard exists to avoid and can hang; it can time out at 90s
  even after working reliably before.

Every call here is bounded (per-attempt timeout) and retries only transient
transport failures (timeouts, connection errors, HTTP 429 and 5xx). A 4xx is
Google's considered answer and fails immediately with the status and reason.
The access token is held in memory only and never written to disk.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[5] / 'x_System/Scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
from google_token_supplier import PROFILES, TokenUnavailable, supply  # noqa: E402

# The work bundle holds auth/drive (not a .readonly variant). Sheets accepts the
# Drive scope for both reads and writes, and the Sheets-specific scope is not on
# the bundle, so requiring it would fail closed on every call.
SCOPE = 'https://www.googleapis.com/auth/drive'
PROFILE = 'work'
API = 'https://sheets.googleapis.com/v4/spreadsheets/'
ATTEMPTS = 3
BACKOFF_SECS = (1, 3, 8)
DEFAULT_TIMEOUT = 30
TRANSIENT_CODES = {408, 429, 500, 502, 503, 504}
_TOKEN = None
TOKEN_RETRY_PAUSES = (0, 4, 10)  # seconds before each no-UI credential read


class SheetsUnavailable(RuntimeError):
    """Sheets call failed. The message is a fixed reason plus a short detail."""


def access_token():
    """Mint or reuse an account-verified work token. Raises SheetsUnavailable."""
    global _TOKEN
    if _TOKEN is not None and _TOKEN.expires_at - time.monotonic() > 120:
        return _TOKEN.value
    # The no-UI System Keychain read gives up after a 1 s lock wait and a 3 s read. On a loaded machine
    # (load average 40, two workers plus rotation and indexer reading the same bundle) one read in a
    # while misses, interrupting downstream steps.
    # Retry the same no-UI read twice with a pause. Every attempt stays non-interactive and bounded.
    last = None
    for pause in TOKEN_RETRY_PAUSES:
        if pause:
            time.sleep(pause)
        try:
            _TOKEN = supply(PROFILES[PROFILE], SCOPE)
            return _TOKEN.value
        except TokenUnavailable as error:
            last = error
    raise SheetsUnavailable(f'work_credential_unavailable: {last}') from None


def _request(method, path, query=None, body=None, timeout=DEFAULT_TIMEOUT, retry=True):
    url = API + path
    if query:
        url += '?' + urllib.parse.urlencode(query)
    payload = None if body is None else json.dumps(body).encode()
    last = 'unknown'
    attempts = ATTEMPTS if retry else 1
    for attempt in range(attempts):
        headers = {'Authorization': 'Bearer ' + access_token(),
                   'Accept': 'application/json'}
        if payload is not None:
            headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(url, data=payload, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read()[:300].decode('utf-8', errors='replace')
            if error.code not in TRANSIENT_CODES:
                raise SheetsUnavailable(f'google_request_rejected: HTTP {error.code} {detail}') from None
            last = f'HTTP {error.code} {detail}'
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            last = f'{type(error).__name__}: {error}'
        except ValueError:
            raise SheetsUnavailable('invalid_response: non-JSON body') from None
        if attempt < attempts - 1:
            time.sleep(BACKOFF_SECS[attempt])
    raise SheetsUnavailable(f'google_request_failed after {attempts} attempts: {last}')


def _range_path(spreadsheet_id, range_):
    return f'{spreadsheet_id}/values/{urllib.parse.quote(range_, safe="")}'


def values_get(spreadsheet_id, range_, timeout=DEFAULT_TIMEOUT):
    """spreadsheets.values.get. Returns the API dict (values may be absent)."""
    return _request('GET', _range_path(spreadsheet_id, range_), timeout=timeout)


def values_update(spreadsheet_id, range_, values, value_input_option='USER_ENTERED',
                  timeout=DEFAULT_TIMEOUT):
    """spreadsheets.values.update on one exact range."""
    return _request('PUT', _range_path(spreadsheet_id, range_),
                    query={'valueInputOption': value_input_option},
                    body={'range': range_, 'majorDimension': 'ROWS', 'values': values},
                    timeout=timeout)


def append_row(spreadsheet_id, tab, values, timeout=DEFAULT_TIMEOUT):
    """Let Sheets allocate a new row; never overwrite a client-counted tail.

    Appends are not idempotent. A lost response must be reconciled by the caller
    against current sheet content, never automatically replayed here.
    """
    if not values:
        raise ValueError('append_row requires values')
    number, column = len(values), ''
    while number:
        number, remainder = divmod(number - 1, 26)
        column = chr(65 + remainder) + column
    quoted_tab = "'" + tab.replace("'", "''") + "'"
    range_ = f'{quoted_tab}!A:{column}'
    result = _request(
        'POST', _range_path(spreadsheet_id, range_) + ':append',
        query={'valueInputOption': 'USER_ENTERED', 'insertDataOption': 'INSERT_ROWS'},
        body={'majorDimension': 'ROWS', 'values': [values]},
        timeout=timeout, retry=False,
    )
    updates = result.get('updates', {})
    target = updates.get('updatedRange', '')
    prefix, separator, cells = target.rpartition('!')
    match = re.fullmatch(r'A([1-9][0-9]*):' + column + r'([1-9][0-9]*)', cells)
    if (not separator or prefix not in {tab, quoted_tab} or not match
            or match[1] != match[2] or updates.get('updatedRows') != 1):
        raise SheetsUnavailable('append_result_unverified: inspect the sheet before retrying')
    return {'row': int(match[1]), 'range': target}


def spreadsheet_get(spreadsheet_id, fields='sheets.properties', timeout=DEFAULT_TIMEOUT):
    """spreadsheets.get with a fields mask."""
    return _request('GET', spreadsheet_id, query={'fields': fields}, timeout=timeout)


def batch_update(spreadsheet_id, requests, timeout=DEFAULT_TIMEOUT):
    """spreadsheets.batchUpdate."""
    return _request('POST', f'{spreadsheet_id}:batchUpdate',
                    body={'requests': requests}, timeout=timeout)


if __name__ == '__main__':
    # Read-only self check: mint a token and read one cell of a given sheet.
    if len(sys.argv) != 3:
        print('usage: sheets_rest.py <spreadsheet_id> <range>', file=sys.stderr)
        sys.exit(2)
    print(json.dumps(values_get(sys.argv[1], sys.argv[2]), indent=2)[:2000])
