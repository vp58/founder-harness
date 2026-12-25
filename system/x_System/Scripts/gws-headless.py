#!/usr/bin/env python3
"""Calls Google for the owner's scripts: one named account, a fixed list of operations, no sign-in and no sending.

  gws-headless.py --profile work gmail users messages list --params '{"q": "is:unread"}'

The token is made in memory for one call, is checked to belong to the account you named, and is never printed or saved.
An operation that is not in the list is refused. Nothing in the list can send an email or a sharing notice, or put a guest on an event. It talks to Google's own
addresses directly, so there is no other program to install.
"""
import http.client
import json
import re
import sys
import time
import urllib.parse

from google_token_supplier import PROFILES, FastHTTPSConnection, TokenUnavailable, supply
from gws_workspace_routes import ROUTES as WORKSPACE_ROUTES, validate as validate_workspace

BLOCKED = 78
# What each operation needs. A read only ever asks for a reading permission.
ROUTES = {
    ('gmail', 'users', 'getProfile'): 'https://www.googleapis.com/auth/gmail.readonly',
    ('gmail', 'users', 'messages', 'list'): 'https://www.googleapis.com/auth/gmail.readonly',
    ('gmail', 'users', 'messages', 'get'): 'https://www.googleapis.com/auth/gmail.readonly',
    ('gmail', 'users', 'threads', 'get'): 'https://www.googleapis.com/auth/gmail.readonly',
    # Read-only draft routes: drafts.update needs a draft id, and
    # messages.list cannot supply one. Same readonly scope as the other reads.
    ('gmail', 'users', 'drafts', 'list'): 'https://www.googleapis.com/auth/gmail.readonly',
    ('gmail', 'users', 'drafts', 'get'): 'https://www.googleapis.com/auth/gmail.readonly',
    ('gmail', 'users', 'drafts', 'create'): 'https://www.googleapis.com/auth/gmail.compose',
    ('gmail', 'users', 'drafts', 'update'): 'https://www.googleapis.com/auth/gmail.compose',
    ('drive', 'files', 'list'): 'https://www.googleapis.com/auth/drive.readonly',
    ('drive', 'files', 'get'): 'https://www.googleapis.com/auth/drive.readonly',
    ('calendar', 'events', 'list'): 'https://www.googleapis.com/auth/calendar.readonly',
    ('calendar', 'calendarList', 'list'): 'https://www.googleapis.com/auth/calendar.readonly',
}
ROUTES.update({route: spec.scope for route, spec in WORKSPACE_ROUTES.items()})
PARAMETERS = {
    ('gmail', 'users', 'getProfile'): {'userId'},
    ('gmail', 'users', 'messages', 'list'): {'userId', 'q', 'maxResults', 'pageToken', 'labelIds'},
    ('gmail', 'users', 'messages', 'get'): {'userId', 'id', 'format'},
    ('gmail', 'users', 'threads', 'get'): {'userId', 'id', 'format'},
    ('gmail', 'users', 'drafts', 'list'): {'userId', 'q', 'maxResults', 'pageToken'},
    ('gmail', 'users', 'drafts', 'get'): {'userId', 'id', 'format'},
    ('gmail', 'users', 'drafts', 'create'): {'userId'},
    ('gmail', 'users', 'drafts', 'update'): {'userId', 'id'},
    ('drive', 'files', 'list'): {'pageSize', 'pageToken', 'q', 'fields', 'spaces', 'orderBy',
                                 'corpora', 'includeItemsFromAllDrives', 'supportsAllDrives'},
    ('drive', 'files', 'get'): {'fileId', 'fields', 'supportsAllDrives'},
    ('calendar', 'events', 'list'): {'calendarId', 'timeMin', 'timeMax', 'maxResults',
                                     'singleEvents', 'orderBy', 'pageToken', 'q'},
    ('calendar', 'calendarList', 'list'): {'maxResults', 'pageToken'},
}

BOOLEAN_PARAMETERS = {
    ('drive', 'files', 'list'): frozenset({'includeItemsFromAllDrives', 'supportsAllDrives'}),
    ('drive', 'files', 'get'): frozenset({'supportsAllDrives'}),
    ('calendar', 'events', 'list'): frozenset({'singleEvents'}),
}

GMAIL, DRIVE, CALENDAR = ('gmail.googleapis.com', '/gmail/v1/users/me'), ('www.googleapis.com', '/drive/v3'), ('www.googleapis.com', '/calendar/v3')
DOCS, SHEETS, SLIDES = ('docs.googleapis.com', '/v1/documents'), ('sheets.googleapis.com', '/v4/spreadsheets'), ('slides.googleapis.com', '/v1/presentations')
EVENTS = '/calendars/{calendarId}/events'
# operation -> address, method, path. A name in braces is taken from --params; the rest of --params goes in the query.
ADDRESS = {
    'gmail users getProfile': (GMAIL, 'GET', '/profile'),
    'gmail users messages list': (GMAIL, 'GET', '/messages'),
    'gmail users messages get': (GMAIL, 'GET', '/messages/{id}'),
    'gmail users messages modify': (GMAIL, 'POST', '/messages/{id}/modify'),
    'gmail users messages trash': (GMAIL, 'POST', '/messages/{id}/trash'),
    'gmail users messages untrash': (GMAIL, 'POST', '/messages/{id}/untrash'),
    'gmail users messages batchModify': (GMAIL, 'POST', '/messages/batchModify'),
    'gmail users messages attachments get': (GMAIL, 'GET', '/messages/{messageId}/attachments/{id}'),
    'gmail users threads list': (GMAIL, 'GET', '/threads'),
    'gmail users threads get': (GMAIL, 'GET', '/threads/{id}'),
    'gmail users threads modify': (GMAIL, 'POST', '/threads/{id}/modify'),
    'gmail users threads trash': (GMAIL, 'POST', '/threads/{id}/trash'),
    'gmail users threads untrash': (GMAIL, 'POST', '/threads/{id}/untrash'),
    'gmail users drafts list': (GMAIL, 'GET', '/drafts'),
    'gmail users drafts get': (GMAIL, 'GET', '/drafts/{id}'),
    'gmail users drafts create': (GMAIL, 'POST', '/drafts'),
    'gmail users drafts update': (GMAIL, 'PUT', '/drafts/{id}'),
    'gmail users drafts delete': (GMAIL, 'DELETE', '/drafts/{id}'),
    'gmail users labels list': (GMAIL, 'GET', '/labels'),
    'gmail users labels get': (GMAIL, 'GET', '/labels/{id}'),
    'gmail users labels create': (GMAIL, 'POST', '/labels'),
    'gmail users labels update': (GMAIL, 'PUT', '/labels/{id}'),
    'gmail users labels patch': (GMAIL, 'PATCH', '/labels/{id}'),
    'drive files list': (DRIVE, 'GET', '/files'),
    'drive files get': (DRIVE, 'GET', '/files/{fileId}'),
    'drive files create': (DRIVE, 'POST', '/files'),
    'drive files update': (DRIVE, 'PATCH', '/files/{fileId}'),
    'drive files copy': (DRIVE, 'POST', '/files/{fileId}/copy'),
    'drive about get': (DRIVE, 'GET', '/about'),
    'drive drives list': (DRIVE, 'GET', '/drives'),
    'drive permissions list': (DRIVE, 'GET', '/files/{fileId}/permissions'),
    'drive permissions get': (DRIVE, 'GET', '/files/{fileId}/permissions/{permissionId}'),
    'drive permissions create': (DRIVE, 'POST', '/files/{fileId}/permissions'),
    'drive permissions update': (DRIVE, 'PATCH', '/files/{fileId}/permissions/{permissionId}'),
    'drive permissions delete': (DRIVE, 'DELETE', '/files/{fileId}/permissions/{permissionId}'),
    'calendar calendarList list': (CALENDAR, 'GET', '/users/me/calendarList'),
    'calendar events list': (CALENDAR, 'GET', EVENTS),
    'calendar events get': (CALENDAR, 'GET', EVENTS + '/{eventId}'),
    'calendar events insert': (CALENDAR, 'POST', EVENTS),
    'calendar events patch': (CALENDAR, 'PATCH', EVENTS + '/{eventId}'),
    'calendar events update': (CALENDAR, 'PUT', EVENTS + '/{eventId}'),
    'calendar events delete': (CALENDAR, 'DELETE', EVENTS + '/{eventId}'),
    'calendar freebusy query': (CALENDAR, 'POST', '/freeBusy'),
    'docs documents create': (DOCS, 'POST', ''),
    'docs documents get': (DOCS, 'GET', '/{documentId}'),
    'docs documents batchUpdate': (DOCS, 'POST', '/{documentId}:batchUpdate'),
    'sheets spreadsheets create': (SHEETS, 'POST', ''),
    'sheets spreadsheets get': (SHEETS, 'GET', '/{spreadsheetId}'),
    'sheets spreadsheets batchUpdate': (SHEETS, 'POST', '/{spreadsheetId}:batchUpdate'),
    'sheets spreadsheets values get': (SHEETS, 'GET', '/{spreadsheetId}/values/{range}'),
    'sheets spreadsheets values batchGet': (SHEETS, 'GET', '/{spreadsheetId}/values:batchGet'),
    'sheets spreadsheets values update': (SHEETS, 'PUT', '/{spreadsheetId}/values/{range}'),
    'sheets spreadsheets values append': (SHEETS, 'POST', '/{spreadsheetId}/values/{range}:append'),
    'sheets spreadsheets values batchUpdate': (SHEETS, 'POST', '/{spreadsheetId}/values:batchUpdate'),
    'sheets spreadsheets values clear': (SHEETS, 'POST', '/{spreadsheetId}/values/{range}:clear'),
    'sheets spreadsheets values batchClear': (SHEETS, 'POST', '/{spreadsheetId}/values:batchClear'),
    'slides presentations create': (SLIDES, 'POST', ''),
    'slides presentations get': (SLIDES, 'GET', '/{presentationId}'),
    'slides presentations batchUpdate': (SLIDES, 'POST', '/{presentationId}:batchUpdate'),
    'slides presentations pages get': (SLIDES, 'GET', '/{presentationId}/pages/{pageObjectId}'),
    'slides presentations pages getThumbnail': (SLIDES, 'GET', '/{presentationId}/pages/{pageObjectId}/thumbnail'),
}
READ_SECONDS, WRITE_SECONDS = (10, 20, 30), (45,)      # a read may be repeated; a write is tried once, because a lost answer may have landed
MAX_ANSWER = 60_000_000


def operation_failure(output, status=0, writing=False):
    """Expose only fixed actionable categories, never Google's response text."""
    if writing and status >= 500:      # Google may have done it before it failed
        return 'google_result_unknown_check_before_repeating'
    try:
        error = json.loads(output).get('error', {})
        code = error.get('code')
        reasons = {item.get('reason') for item in error.get('details', []) if isinstance(item, dict)}
        reasons.update(item.get('reason') for item in error.get('errors', []) if isinstance(item, dict))
        if reasons & {'SERVICE_DISABLED', 'accessNotConfigured'}:
            return 'google_api_not_enabled'
        if reasons & {'rateLimitExceeded', 'userRateLimitExceeded', 'RATE_LIMIT_EXCEEDED', 'dailyLimitExceeded', 'quotaExceeded'}:
            return 'google_rate_limited'
        return {400: 'google_request_invalid', 401: 'google_authentication_rejected',
                403: 'google_permission_denied', 404: 'google_asset_not_found',
                429: 'google_rate_limited'}.get(code, 'google_operation_failed')
    except (ValueError, TypeError, AttributeError):
        return 'google_operation_failed'


def parse_request(args):
    # Account is mandatory and first; never infer it from a credential directory.
    if len(args) < 5 or args[0] != '--profile' or args[1] not in PROFILES:
        raise TokenUnavailable('explicit_work_or_personal_profile_required')
    profile, route, tail = PROFILES[args[1]], None, None
    for width in (5, 4, 3):
        candidate = tuple(args[2:2 + width])
        if candidate in ROUTES:
            route, tail = candidate, args[2 + width:]
            break
    if route is None:
        raise TokenUnavailable('route_not_reviewed')
    json_body = None
    output_format = None
    if not tail:
        params = {}
    else:
        params = None
        cursor = 0
        while cursor < len(tail):
            if tail[cursor] == '--params' and cursor + 1 < len(tail) and params is None:
                try:
                    params = json.loads(tail[cursor + 1])
                except (ValueError, TypeError):
                    raise TokenUnavailable('parameters_rejected') from None
                cursor += 2
            elif tail[cursor] == '--json' and cursor + 1 < len(tail) and json_body is None:
                try:
                    json_body = json.loads(tail[cursor + 1])
                except (ValueError, TypeError):
                    raise TokenUnavailable('json_body_rejected') from None
                cursor += 2
            elif tail[cursor] == '--format' and cursor + 1 < len(tail) and output_format is None:
                output_format = tail[cursor + 1]
                cursor += 2
            else:
                raise TokenUnavailable('options_not_reviewed')
        if params is None:
            params = {}
    if route[0] == 'gmail' and isinstance(params, dict):
        if str(params.get('userId', 'me')).casefold() not in ('me', profile.email.casefold()):
            raise TokenUnavailable('account_parameter_mismatch')
        params['userId'] = 'me'
    if route in WORKSPACE_ROUTES:
        try:
            validate_workspace(route, params, json_body)
        except ValueError as error:
            raise TokenUnavailable(str(error)) from None
        if output_format not in (None, 'json'):
            raise TokenUnavailable('options_not_reviewed')
    else:
        if not isinstance(params, dict) or set(params) - PARAMETERS[route]:
            raise TokenUnavailable('parameters_rejected')
        # Booleans are rejected by default (they are a common type-confusion
        # vector), but a few reviewed parameters are genuinely boolean and the API
        # has no string equivalent: Calendar cannot expand recurring events without
        # singleEvents, and Drive cannot see shared drives without the two
        # supportsAllDrives flags. Allow bool ONLY for those, per route.
        booleans = BOOLEAN_PARAMETERS.get(route, frozenset())
        for key, value in params.items():
            if isinstance(value, bool):
                if key not in booleans:
                    raise TokenUnavailable('parameters_rejected')
            elif not isinstance(value, (str, int)):
                raise TokenUnavailable('parameters_rejected')
        if route[0] == 'gmail':
            if str(params.get('userId', 'me')).casefold() not in ('me', profile.email.casefold()):
                raise TokenUnavailable('account_parameter_mismatch')
            params['userId'] = 'me'
        if route == ('drive', 'files', 'get') and not params.get('fileId'):
            raise TokenUnavailable('file_id_required')
        if route == ('gmail', 'users', 'drafts', 'get') and not params.get('id'):
            raise TokenUnavailable('draft_id_required')
        draft_routes = {('gmail', 'users', 'drafts', 'create'),
                        ('gmail', 'users', 'drafts', 'update')}
        if route in draft_routes:
            if output_format not in (None, 'json'):
                raise TokenUnavailable('options_not_reviewed')
            if not isinstance(json_body, dict) or set(json_body) - {'id', 'message'}:
                raise TokenUnavailable('json_body_rejected')
            message = json_body.get('message')
            if not isinstance(message, dict) or set(message) - {'raw', 'threadId'}:
                raise TokenUnavailable('json_body_rejected')
            raw = message.get('raw')
            if (not isinstance(raw, str) or not raw or len(raw) > 12_000_000
                    or not re.fullmatch(r'[A-Za-z0-9_-]+', raw)):
                raise TokenUnavailable('json_body_rejected')
            thread_id = message.get('threadId')
            if thread_id is not None and (not isinstance(thread_id, str)
                                          or not re.fullmatch(r'[A-Za-z0-9]+', thread_id)):
                raise TokenUnavailable('json_body_rejected')
            if route[-1] == 'create':
                if set(json_body) != {'message'}:
                    raise TokenUnavailable('json_body_rejected')
            else:
                draft_id = params.get('id')
                if (not isinstance(draft_id, str) or not draft_id
                        or json_body.get('id') != draft_id):
                    raise TokenUnavailable('json_body_rejected')
        elif json_body is not None or output_format is not None:
            raise TokenUnavailable('options_not_reviewed')
    return profile, route, params, json_body


def request_for(route, params, body):
    """(host, method, path, body bytes) for one reviewed operation."""
    (host, base), method, path = ADDRESS[' '.join(route)]
    params = {k: v for k, v in params.items() if not (route[0] == 'gmail' and k == 'userId')}

    def fill(match):
        value = str(params.pop(match.group(1), '')).strip()
        if value in ('', '.', '..'):
            raise TokenUnavailable('required_parameter_missing')
        return urllib.parse.quote(value, safe='')
    path = base + re.sub(r'\{(\w+)\}', fill, path)
    if route == ('drive', 'about', 'get'):
        params.setdefault('fields', 'user')      # Google refuses this one without it
    query = urllib.parse.urlencode({k: str(v).lower() if isinstance(v, bool) else v for k, v in params.items()}, doseq=True)
    sent = None if method in ('GET', 'DELETE') else json.dumps(body or {}, separators=(',', ':')).encode()
    return host, method, path + ('?' + query if query else ''), sent


def call(host, method, path, body, token, seconds, connect=FastHTTPSConnection):
    """(status, answer). Raises OSError when the connection failed or ran out of time."""
    connection = connect(host, timeout=seconds)
    try:
        headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json'}
        if body is not None:
            headers['Content-Type'] = 'application/json; charset=utf-8'
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        answer = response.read(MAX_ANSWER + 1)
        if len(answer) > MAX_ANSWER:
            raise TokenUnavailable('google_answer_too_large')
        return response.status, answer
    except http.client.HTTPException as error:
        raise OSError(str(type(error).__name__)) from None
    finally:
        connection.close()


def main(args=None, supplier=supply, connect=FastHTTPSConnection, sleep=time.sleep, out=None):
    args = list(sys.argv[1:] if args is None else args)
    if not args or args[-1] in ('--help', '-h', '--version', '-V'):
        print(__doc__)
        return 0
    try:
        profile, route, params, body = parse_request(args)
        host, method, path, sent = request_for(route, params, body)
        writing = method != 'GET' and route != ('calendar', 'freebusy', 'query')
        token = supplier(profile, ROUTES[route])
        if token.email.casefold() != profile.email.casefold():
            raise TokenUnavailable('account_unverified')
        waits = WRITE_SECONDS if writing else READ_SECONDS
        for turn, seconds in enumerate(waits):
            last = turn == len(waits) - 1
            try:
                status, answer = call(host, method, path, sent, token.value, seconds, connect)
            except OSError:
                if last:
                    raise TokenUnavailable('google_result_unknown_check_before_repeating' if writing else 'google_operation_timed_out') from None
            else:
                if 200 <= status < 300:
                    break
                if last or (status < 500 and status != 429):
                    raise TokenUnavailable(operation_failure(answer, status, writing))
            sleep(turn + 1)
        text = (answer.strip() or b'{}').decode('utf-8', 'replace').replace(token.value, '[removed]')
        print(text, file=out or sys.stdout)
        return 0
    except TokenUnavailable as error:
        print('gws unavailable: ' + str(error), file=sys.stderr)
        return BLOCKED


if __name__ == '__main__':
    raise SystemExit(main())
