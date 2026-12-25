"""What the scripts may ask Google for. The one list, used by the sign-in, by the token check and by every script.

Mail, calendar and files: the owner picks levels when they sign in (google-setup/setup.py). Reading is the default, and
nothing more is asked for unless the owner names it. A script that needs a level the owner did not allow stops and says so.
The marketing accounts further down have their own sign-in and their own lists.

Never add: https://mail.google.com/ (deletes mail for good), gmail.settings.sharing (lets others into the mailbox),
cloud-platform (controls the whole Google project).
"""

A = 'https://www.googleapis.com/auth/'
EMAIL_ADDRESS = A + 'userinfo.email'
WHO = ('openid', EMAIL_ADDRESS)

# name -> (what it allows, the permissions). Google has no permission for drafts alone: compose and modify both allow sending
# too. No script here can send, see gws-headless.py.
LEVELS = {
    'read': ('read mail, calendar and files', (A + 'gmail.readonly', A + 'calendar.readonly', A + 'drive.readonly')),
    'drafts': ('write email drafts', (A + 'gmail.compose',)),
    'sort': ('label, archive, trash and mark mail', (A + 'gmail.modify',)),
    'calendar': ('add and change events', (A + 'calendar',)),
    'files': ('create, change, share and delete files', (A + 'drive',)),
}

# A wide permission includes the narrow ones. Google accepts the wide one wherever the narrow one is asked for.
_DOCS = ('documents', 'spreadsheets', 'presentations')
INCLUDES = {
    A + 'gmail.modify': {A + n for n in ('gmail.readonly', 'gmail.compose', 'gmail.send', 'gmail.insert', 'gmail.labels')},
    A + 'calendar': {A + n for n in ('calendar.readonly', 'calendar.events', 'calendar.events.readonly', 'calendar.settings.readonly')},
    A + 'drive.readonly': {A + 'drive.metadata.readonly'} | {A + n + '.readonly' for n in _DOCS},
    A + 'drive': {A + n for n in ('drive.readonly', 'drive.file', 'drive.metadata', 'drive.metadata.readonly', *_DOCS)} | {A + n + '.readonly' for n in _DOCS},
    **{A + n: {A + n + '.readonly'} for n in (*_DOCS, 'contacts', 'tasks')},
}


def covers(granted, required):
    """True when the granted permissions include this one, by name or inside a wider one."""
    granted = set(granted)
    return required in granted or any(required in INCLUDES.get(g, ()) for g in granted)


def missing(granted, required):
    """The permissions in `required` that `granted` does not include. Sorted, for reports."""
    return sorted(s for s in required if not covers(granted, s))


def for_levels(names):
    """Every permission for these levels. Reading and the account's own address are always in it."""
    out = set(WHO) | set(LEVELS['read'][1])
    for name in names:
        out |= set(LEVELS[name][1])
    return out


def levels_in(granted):
    """The levels a sign-in allows."""
    return [name for name, (_what, needs) in LEVELS.items() if not missing(granted, needs)]


def describe(granted):
    return '; '.join(LEVELS[name][0] for name in levels_in(granted)) or 'nothing the scripts can use'


# Every permission a sign-in for mail, calendar and files may carry. A token with anything else in it is refused.
ALLOWED = frozenset(WHO) | {s for _what, needs in LEVELS.values() for s in needs} | {s for inside in INCLUDES.values() for s in inside} \
    | {A + n for n in ('userinfo.profile', 'contacts', 'tasks', 'contacts.other.readonly', 'gmail.settings.basic', 'drive.appdata')}
FULL = frozenset(for_levels(LEVELS))      # every level at once

# --------------------------------------------------------------------- seo

# Search Console and GA4. `webmasters` is the write scope and subsumes
# `webmasters.readonly`; both are listed so a readonly-only grant still
# satisfies read routes. Check `siteverification` separately for the
# headless property-verification path.
SEO_CORE = (
    'openid',
    A + 'userinfo.email',
    A + 'analytics.readonly',
    A + 'webmasters.readonly',
)

SEO_WIDE = (
    A + 'userinfo.profile',
    A + 'webmasters',
    A + 'siteverification',
    # Each of these also needs its API turned on in the OAuth client's project.
    A + 'analytics',
    A + 'analytics.edit',
    A + 'analytics.manage.users',
    A + 'analytics.manage.users.readonly',
    A + 'tagmanager.readonly',
    A + 'tagmanager.edit.containers',
    A + 'tagmanager.edit.containerversions',
    A + 'tagmanager.publish',
    A + 'tagmanager.manage.users',
    A + 'tagmanager.manage.accounts',
    A + 'tagmanager.delete.containers',
    A + 'bigquery',
    A + 'adwords',
)

SEO_FULL = frozenset(SEO_CORE + SEO_WIDE)

# ----------------------------------------------------------------- youtube

# Separate OAuth client and separate refresh token for the YourCompany
# channel. force-ssl is the read/write superset used by comment and playlist
# routes; yt-analytics.readonly covers channel reporting.
YOUTUBE_CORE = (
    'openid',
    A + 'userinfo.email',
    A + 'youtube',
    A + 'youtube.upload',
)

YOUTUBE_WIDE = (
    A + 'youtube.force-ssl',
    A + 'youtube.readonly',
    A + 'yt-analytics.readonly',
    A + 'yt-analytics-monetary.readonly',
)

# Uploading captions needs force-ssl. A sign-in without it gets "insufficient permission" from Google.

YOUTUBE_FULL = frozenset(YOUTUBE_CORE + YOUTUBE_WIDE)
