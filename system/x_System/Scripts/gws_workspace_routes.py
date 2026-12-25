"""The Google operations scripts may use, with the permission and the options each one takes.

Being in this list means a script can do it, not that it may: the skill and the owner decide that.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re

BASE = 'https://www.googleapis.com/auth/'


@dataclass(frozen=True)
class Route:
    scope: str
    params: frozenset
    required: frozenset = frozenset()
    body_fields: frozenset | None = None
    body_required: frozenset = frozenset()
    booleans: frozenset = frozenset()
    arrays: frozenset = frozenset()
    write: bool = False


ROUTES = {}


def add(name, scope, params='', required='', body=None, body_required='',
        booleans='', arrays='', write=False):
    if not write and scope in ('drive', 'calendar'):      # looking needs only a permission to look
        scope += '.readonly'
    ROUTES[tuple(name.split())] = Route(
        BASE + scope, frozenset(params.split()) | {'fields'},
        frozenset(required.split()),
        None if body is None else frozenset(body.split()),
        frozenset(body_required.split()), frozenset(booleans.split()),
        frozenset(arrays.split()), write)


add('docs documents create', 'drive', body='title', body_required='title', write=True)
add('docs documents get', 'drive', 'documentId includeTabsContent suggestionsViewMode',
    'documentId', booleans='includeTabsContent')
add('docs documents batchUpdate', 'drive', 'documentId', 'documentId',
    'requests writeControl', 'requests', write=True)

add('sheets spreadsheets create', 'drive', body='properties sheets namedRanges', write=True)
add('sheets spreadsheets get', 'drive', 'spreadsheetId ranges includeGridData',
    'spreadsheetId', booleans='includeGridData', arrays='ranges')
add('sheets spreadsheets batchUpdate', 'drive', 'spreadsheetId', 'spreadsheetId',
    'requests includeSpreadsheetInResponse responseRanges responseIncludeGridData',
    'requests', write=True)
add('sheets spreadsheets values get', 'drive',
    'spreadsheetId range majorDimension valueRenderOption dateTimeRenderOption',
    'spreadsheetId range')
add('sheets spreadsheets values batchGet', 'drive',
    'spreadsheetId ranges majorDimension valueRenderOption dateTimeRenderOption',
    'spreadsheetId', arrays='ranges')
for method in ('update', 'append'):
    add('sheets spreadsheets values ' + method, 'drive',
        'spreadsheetId range valueInputOption insertDataOption includeValuesInResponse '
        'responseValueRenderOption responseDateTimeRenderOption', 'spreadsheetId range valueInputOption',
        'range majorDimension values', 'values', booleans='includeValuesInResponse', write=True)
add('sheets spreadsheets values batchUpdate', 'drive', 'spreadsheetId', 'spreadsheetId',
    'valueInputOption data includeValuesInResponse responseValueRenderOption responseDateTimeRenderOption',
    'valueInputOption data', write=True)
add('sheets spreadsheets values clear', 'drive', 'spreadsheetId range',
    'spreadsheetId range', '', write=True)
add('sheets spreadsheets values batchClear', 'drive', 'spreadsheetId',
    'spreadsheetId', 'ranges', 'ranges', write=True)

add('slides presentations create', 'drive', body='title', body_required='title', write=True)
add('slides presentations get', 'drive', 'presentationId', 'presentationId')
add('slides presentations batchUpdate', 'drive', 'presentationId', 'presentationId',
    'requests writeControl', 'requests', write=True)
add('slides presentations pages get', 'drive', 'presentationId pageObjectId',
    'presentationId pageObjectId')
add('slides presentations pages getThumbnail', 'drive',
    'presentationId pageObjectId thumbnailProperties.mimeType thumbnailProperties.thumbnailSize',
    'presentationId pageObjectId')

FILE_BODY = ('name mimeType parents description appProperties properties '
             'starred trashed copyRequiresWriterPermission writersCanShare')
add('drive files create', 'drive', 'supportsAllDrives', body=FILE_BODY,
    booleans='supportsAllDrives', write=True)
add('drive files update', 'drive', 'fileId supportsAllDrives addParents removeParents',
    'fileId', FILE_BODY, booleans='supportsAllDrives', write=True)
add('drive files copy', 'drive', 'fileId supportsAllDrives', 'fileId',
    FILE_BODY, booleans='supportsAllDrives', write=True)
# No `files delete`: it cannot be undone, and its address with the id `trash` empties the whole bin. `files update` with
# {"trashed": true} moves a file to the bin, where the owner can get it back.
add('drive about get', 'drive')
add('drive drives list', 'drive', 'pageSize pageToken q')
add('drive permissions list', 'drive', 'fileId supportsAllDrives pageSize pageToken',
    'fileId', booleans='supportsAllDrives')
add('drive permissions get', 'drive', 'fileId permissionId supportsAllDrives',
    'fileId permissionId', booleans='supportsAllDrives')
add('drive permissions create', 'drive',
    'fileId supportsAllDrives sendNotificationEmail', 'fileId',
    'role type emailAddress domain allowFileDiscovery expirationTime', 'role type',
    booleans='supportsAllDrives sendNotificationEmail', write=True)
add('drive permissions update', 'drive',
    'fileId permissionId supportsAllDrives removeExpiration', 'fileId permissionId',
    'role expirationTime', booleans='supportsAllDrives removeExpiration', write=True)
add('drive permissions delete', 'drive', 'fileId permissionId supportsAllDrives',
    'fileId permissionId', booleans='supportsAllDrives', write=True)

EVENT_BODY = ('summary description location start end attendees reminders recurrence '
              'conferenceData attachments transparency visibility colorId status '
              'extendedProperties guestsCanInviteOthers guestsCanModify guestsCanSeeOtherGuests')
add('calendar events get', 'calendar', 'calendarId eventId timeZone', 'calendarId eventId')
add('calendar events insert', 'calendar',
    'calendarId sendUpdates conferenceDataVersion supportsAttachments', 'calendarId',
    EVENT_BODY, 'start end', booleans='supportsAttachments', write=True)
for method in ('patch', 'update'):
    add('calendar events ' + method, 'calendar',
        'calendarId eventId sendUpdates conferenceDataVersion supportsAttachments', 'calendarId eventId',
        EVENT_BODY, booleans='supportsAttachments', write=True)
add('calendar events delete', 'calendar', 'calendarId eventId sendUpdates',
    'calendarId eventId', write=True)
add('calendar freebusy query', 'calendar', body='timeMin timeMax timeZone groupExpansionMax calendarExpansionMax items',
    body_required='timeMin timeMax items')

# Nothing in this list makes Google write to anyone: no send, no guests on an event, and no notices. A change to a meeting
# that already has guests sends no email, but they can see it in their own calendar.
# A draft is the furthest a script can go.
add('gmail users drafts delete', 'gmail.compose', 'userId id', 'id', write=True)
add('gmail users messages attachments get', 'gmail.readonly', 'userId messageId id', 'messageId id')
add('gmail users threads list', 'gmail.readonly', 'userId q maxResults pageToken labelIds includeSpamTrash',
    arrays='labelIds', booleans='includeSpamTrash')
for resource in ('messages', 'threads'):
    add('gmail users ' + resource + ' modify', 'gmail.modify', 'userId id', 'id',
        'addLabelIds removeLabelIds', write=True)
    for method in ('trash', 'untrash'):
        add('gmail users ' + resource + ' ' + method, 'gmail.modify', 'userId id', 'id', write=True)
add('gmail users messages batchModify', 'gmail.modify', 'userId',
    body='ids addLabelIds removeLabelIds', body_required='ids', write=True)
add('gmail users labels list', 'gmail.readonly', 'userId')
add('gmail users labels get', 'gmail.readonly', 'userId id', 'id')
add('gmail users labels create', 'gmail.modify', 'userId',
    body='name messageListVisibility labelListVisibility color', body_required='name', write=True)
for method in ('update', 'patch'):
    add('gmail users labels ' + method, 'gmail.modify', 'userId id', 'id',
        'name messageListVisibility labelListVisibility color', write=True)


def validate(route, params, body):
    """Validate argument shape without touching credentials or the network."""
    spec = ROUTES[route]
    if not isinstance(params, dict) or set(params) - spec.params:
        raise ValueError('parameters_rejected')
    if any(not isinstance(params.get(k), str) or not params[k].strip() for k in spec.required):
        raise ValueError('required_parameter_missing')
    for key, value in params.items():
        if key in {'documentId', 'fileId', 'spreadsheetId', 'presentationId', 'pageObjectId', 'permissionId'}:
            if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', value) or value in ('trash', 'generateIds'):
                raise ValueError('parameters_rejected')
        if isinstance(value, bool):
            if key not in spec.booleans:
                raise ValueError('parameters_rejected')
        elif isinstance(value, list):
            if key not in spec.arrays or not all(isinstance(x, str) for x in value):
                raise ValueError('parameters_rejected')
        elif not isinstance(value, (str, int)):
            raise ValueError('parameters_rejected')
    if spec.body_fields is None:
        if body is not None:
            raise ValueError('json_body_rejected')
    elif body is None and not spec.body_required:
        pass      # a move, a copy or a clear says it all in its parameters
    elif (not isinstance(body, dict) or set(body) - spec.body_fields
          or not spec.body_required.issubset(body)):
        raise ValueError('json_body_rejected')
    if isinstance(body, dict):
        if route[:2] == ('drive', 'permissions') and body.get('type') in ('anyone', 'domain'):
            raise ValueError('open_link_is_for_the_owner')      # a file anyone can open is the owner's own click in Drive
        if 'requests' in body and (not isinstance(body['requests'], list)
                or not body['requests'] or any(not isinstance(x, dict) or len(x) != 1
                for x in body['requests'])):
            raise ValueError('json_body_rejected')
        if 'title' in body and (not isinstance(body['title'], str) or not body['title'].strip()):
            raise ValueError('json_body_rejected')
    if route[:3] == ('sheets', 'spreadsheets', 'values'):
        enums = {'majorDimension': {'ROWS', 'COLUMNS'},
                 'valueRenderOption': {'FORMATTED_VALUE', 'UNFORMATTED_VALUE', 'FORMULA'},
                 'valueInputOption': {'RAW', 'USER_ENTERED'}}
        for key, options in enums.items():
            if key in params and params[key] not in options:
                raise ValueError('parameters_rejected')
        if 'range' in params and params['range'].startswith('='):
            raise ValueError('parameters_rejected')
        if isinstance(body, dict) and 'values' in body:
            if 'range' in body and body['range'] != params.get('range'):
                raise ValueError('json_body_rejected')
            values = body['values']
            if not isinstance(values, list) or not values or any(not isinstance(row, list) for row in values):
                raise ValueError('json_body_rejected')
            for row in values:
                for value in row:
                    if value is not None and not isinstance(value, (str, int, float, bool)):
                        raise ValueError('json_body_rejected')
                    if isinstance(value, float) and not math.isfinite(value):
                        raise ValueError('json_body_rejected')
    if route == ('drive', 'permissions', 'create'):
        if params.setdefault('sendNotificationEmail', False) is not False:
            raise ValueError('google_would_email_someone')
        if body.get('role') == 'owner':      # Google always emails the new owner
            raise ValueError('google_would_email_someone')
    if route[0] == 'drive' and isinstance(body, dict) and body.get('role') == 'owner':
        raise ValueError('google_would_email_someone')
    if route[:2] == ('calendar', 'events') and isinstance(body, dict) and body.get('attendees'):      # the event would show up in their calendar
        raise ValueError('guests_are_the_owners_step')
    if 'sendUpdates' in spec.params and params.setdefault('sendUpdates', 'none') != 'none':
        raise ValueError('google_would_email_someone')
    return spec
