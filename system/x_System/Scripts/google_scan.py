#!/usr/bin/env python3
"""Headless, read-only Gmail and Calendar scan for scheduled jobs.

Used by evening-recap, midday-ping and daily-nudge (smart-skip check).

Route: the reviewed token supplier (x_System/Scripts/google_token_supplier.py:
System keychain bundle, no UI, account proved by userinfo) plus the Gmail v1
and Calendar v3 REST APIs over urllib. The same pattern works for other scheduled
readers that use Google REST APIs.

Direct `gws` calls that rely on
GOOGLE_WORKSPACE_CLI_CONFIG_DIR can lack usable credentials,
and parallel `gws-acct` calls can encounter
system_credential_unavailable. To reduce partial results, this script replaces
both with one bounded, sequential, retrying reader.

Read-only: only GET requests to messages.list, messages.get (metadata) and
events.list. Never sends, labels, marks read or writes a calendar. Tokens stay
in memory and are never printed. Each account and source degrades
independently; the JSON output says which.

Exit codes: 0 every requested source ok, 1 at least one degraded (partial
output still printed), 2 every requested source failed.
"""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(next(p for p in _Path(__file__).resolve().parents if (p / "x_System").is_dir()) / "x_System/Scripts"))
import owner_settings as _owner_settings      # the owner's time zone (owner.yaml), read each time this runs

import argparse
import http.client
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
from google_token_supplier import (PROFILES, TokenUnavailable, supply,  # noqa: E402
                                   FastHTTPSConnection)

ET = ZoneInfo(_owner_settings.time_zone())
GMAIL_SCOPE = 'https://www.googleapis.com/auth/gmail.readonly'
CAL_SCOPE = 'https://www.googleapis.com/auth/calendar.readonly'
GMAIL_API = 'https://gmail.googleapis.com/gmail/v1/users/me/'
CAL_API = 'https://www.googleapis.com/calendar/v3/calendars/'
ATTEMPTS = 3
BACKOFF_SECS = (1, 3, 8)
TIMEOUT = 25
TRANSIENT_CODES = {408, 429, 500, 502, 503, 504}
PACE_SECS = 0.2


class Unavailable(RuntimeError):
    """Fixed reason plus short detail. Never contains a credential."""


_tokens: dict = {}


def token(profile_name: str, scope: str) -> str:
    key = (profile_name, scope)
    cached = _tokens.get(key)
    if cached is not None and cached.expires_at - time.monotonic() > 120:
        return cached.value
    last = ''
    for attempt in range(ATTEMPTS):
        try:
            _tokens[key] = supply(PROFILES[profile_name], scope)
            return _tokens[key].value
        except TokenUnavailable as error:
            last = str(error)
            # Only a dropped transport is worth retrying; everything else is final.
            if last not in {'google_request_failed', 'google_request_timed_out',
                            'token_invalid_or_expired'}:
                break
        if attempt < ATTEMPTS - 1:
            time.sleep(BACKOFF_SECS[attempt])
    raise Unavailable(f'credential_unavailable: {last}')


_connections: dict = {}


def _drop(host: str) -> None:
    conn = _connections.pop(host, None)
    if conn is not None:
        conn.close()


def get(url: str, profile_name: str, scope: str, query=None) -> dict:
    """GET over one kept-alive connection per host.

    Reusing the TLS connection means a scan opens about one new TCP flow per
    host instead of one per message, and each new flow uses the supplier's
    fast-fail connect. When connection attempts intermittently lose their
    initial SYN packets, connection reuse reduces exposure to delays. Any transport
    error drops the connection and the retry starts a fresh one.
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname:
        raise Unavailable('invalid_request: https only')
    host = parts.hostname
    path = parts.path + ('?' + parts.query if parts.query else '')
    if query:
        path += ('&' if '?' in path else '?') + urllib.parse.urlencode(query, doseq=True)
    last = 'unknown'
    for attempt in range(ATTEMPTS):
        headers = {'Authorization': 'Bearer ' + token(profile_name, scope),
                   'Accept': 'application/json'}
        try:
            conn = _connections.get(host)
            if conn is None:
                conn = _connections[host] = FastHTTPSConnection(host, timeout=TIMEOUT)
            conn.request('GET', path, headers=headers)
            response = conn.getresponse()
            body = response.read()
            if response.status == 200:
                return json.loads(body)
            detail = body[:200].decode('utf-8', errors='replace')
            if response.status not in TRANSIENT_CODES:
                raise Unavailable(f'google_request_rejected: HTTP {response.status} {detail}')
            last = f'HTTP {response.status}'
            _drop(host)
        except Unavailable:
            raise
        except ValueError:
            raise Unavailable('invalid_response: non-JSON body') from None
        except (http.client.HTTPException, TimeoutError, OSError) as error:
            last = f'{type(error).__name__}: {error}'
            _drop(host)
        if attempt < ATTEMPTS - 1:
            time.sleep(BACKOFF_SECS[attempt])
    raise Unavailable(f'google_request_failed after {ATTEMPTS} attempts: {last}')


def scan_calendar(profile_name: str, day: datetime, from_now: bool = False,
                  window_minutes: int | None = None) -> dict:
    start = day.replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    if from_now or window_minutes:
        start = datetime.now(ET).replace(microsecond=0)
    if window_minutes:
        end = start + timedelta(minutes=window_minutes)
    data = get(CAL_API + 'primary/events', profile_name, CAL_SCOPE, {
        'timeMin': start.isoformat(), 'timeMax': end.isoformat(),
        'singleEvents': 'true', 'orderBy': 'startTime', 'maxResults': 100})
    events = []
    for item in data.get('items', []):
        if item.get('status') == 'cancelled':
            continue
        me = next((a for a in item.get('attendees', []) if a.get('self')), {})
        start_dt = item.get('start', {}).get('dateTime')
        starts_in_window = False
        if start_dt:
            begins = datetime.fromisoformat(start_dt.replace('Z', '+00:00'))
            starts_in_window = start <= begins < end
        events.append({
            'all_day': not start_dt,
            'starts_in_window': starts_in_window,
            'summary': item.get('summary', '(no title)'),
            'start': item.get('start', {}).get('dateTime') or item.get('start', {}).get('date'),
            'end': item.get('end', {}).get('dateTime') or item.get('end', {}).get('date'),
            'attendee_count': len(item.get('attendees', [])),
            'my_response': me.get('responseStatus'),
            'event_type': item.get('eventType'),
            'link': item.get('htmlLink'),
        })
    # meeting_imminent: a timed, non-declined event that STARTS inside the window.
    # All-day items (birthdays, OOO) and meetings already under way do not count.
    imminent = any(e['starts_in_window'] and e['my_response'] != 'declined'
                   and e['event_type'] not in ('birthday', 'workingLocation', 'outOfOffice')
                   for e in events)
    return {'status': 'ok', 'count': len(events), 'meeting_imminent': imminent,
            'events': events}


def scan_gmail(profile_name: str, since: datetime, limit: int) -> dict:
    query = f'after:{int(since.timestamp())} -in:sent -in:chats'
    listing = get(GMAIL_API + 'messages', profile_name, GMAIL_SCOPE,
                  {'q': query, 'maxResults': limit, 'labelIds': 'INBOX'})
    refs = listing.get('messages', [])
    messages, failed = [], 0
    for ref in refs:
        time.sleep(PACE_SECS)
        try:
            msg = get(GMAIL_API + 'messages/' + urllib.parse.quote(ref['id']), profile_name,
                      GMAIL_SCOPE, {'format': 'metadata',
                                    'metadataHeaders': ['From', 'Subject', 'Date']})
        except Unavailable:
            failed += 1
            continue
        headers = {h.get('name', '').lower(): h.get('value', '')
                   for h in msg.get('payload', {}).get('headers', [])}
        labels = msg.get('labelIds', [])
        messages.append({
            'id': msg.get('id'), 'thread_id': msg.get('threadId'),
            'from': headers.get('from', ''), 'subject': headers.get('subject', ''),
            'date': headers.get('date', ''), 'unread': 'UNREAD' in labels,
            'important': 'IMPORTANT' in labels,
            'category': next((l for l in labels if l.startswith('CATEGORY_')), None),
            'snippet': msg.get('snippet', '')[:200],
        })
    status = 'ok' if not failed else 'partial'
    return {'status': status, 'query': query, 'listed': len(refs),
            'truncated': bool(listing.get('nextPageToken')),
            'unread_count': sum(1 for m in messages if m['unread']),
            'metadata_failures': failed, 'messages': messages}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--date', help='ET date YYYY-MM-DD for the calendar (default today)')
    parser.add_argument('--since', help='ET time HH:MM for the Gmail window on --date (default 13:00)',
                        default='13:00')
    parser.add_argument('--accounts', default='work,personal')
    parser.add_argument('--sources', default='calendar,gmail')
    parser.add_argument('--max-messages', type=int, default=50)
    parser.add_argument('--calendar-from-now', action='store_true',
                        help='calendar window starts now instead of midnight (still ends at midnight)')
    parser.add_argument('--calendar-window-minutes', type=int,
                        help='calendar window is now to now+N minutes (meeting-imminent checks)')
    args = parser.parse_args(argv)

    day = (datetime.strptime(args.date, '%Y-%m-%d').replace(tzinfo=ET)
           if args.date else datetime.now(ET))
    hour, minute = (int(x) for x in args.since.split(':'))
    since = day.replace(hour=hour, minute=minute, second=0, microsecond=0)
    accounts = [a.strip() for a in args.accounts.split(',') if a.strip()]
    sources = [s.strip() for s in args.sources.split(',') if s.strip()]

    out = {'route': 'token_supplier_rest', 'date': day.strftime('%Y-%m-%d'),
           'gmail_since_et': since.isoformat(), 'calendar': {}, 'gmail': {}, 'degraded': []}
    ok = total = 0
    for account in accounts:
        if account not in PROFILES:
            parser.error(f'unknown account {account}')
        for source in sources:
            total += 1
            try:
                if source == 'calendar':
                    result = scan_calendar(account, day, args.calendar_from_now,
                                           args.calendar_window_minutes)
                elif source == 'gmail':
                    result = scan_gmail(account, since, args.max_messages)
                else:
                    parser.error(f'unknown source {source}')
            except Unavailable as error:
                result = {'status': 'degraded', 'reason': str(error)}
            out[source][account] = result
            if result['status'] == 'ok':
                ok += 1
            else:
                out['degraded'].append(f'{source}:{account}')
    print(json.dumps(out, indent=2))
    if ok == total:
        return 0
    return 1 if any(out[s][a]['status'] != 'degraded' for s in sources for a in accounts) else 2


if __name__ == '__main__':
    sys.exit(main())
