#!/usr/bin/env python3
"""Google access, with made-up answers. Nothing here reaches Google, a browser or the key store."""
import contextlib
import importlib.util
import io
import json
import sys
import threading
import unittest
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
sys.dont_write_bytecode = True
import google_scope_preflight as preflight  # noqa: E402
import google_scopes as scopes  # noqa: E402
import google_token_supplier as supplier  # noqa: E402

A = scopes.A
CLIENT = '123456789012-' + 'a' * 32 + '.apps.googleusercontent.com'
WORK = supplier.PROFILES['work']


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


setup, guard = load('google_setup', HERE / 'setup.py'), load('guard', HERE.parent / 'gws-headless.py')


def bundle(granted, **more):
    return json.dumps({'client_id': CLIENT, 'client_secret': 'made-up', 'refresh_token': 'made-up', 'scopes': sorted(granted), **more})


def google(granted, email=WORK.email):
    def answer(host, path, body=None, bearer=None):
        if host == supplier.IDENTITY_HOST:
            return {'email': email, 'email_verified': True, 'sub': '1'}
        return {'access_token': 'made-up-token', 'expires_in': 3600, 'token_type': 'Bearer', 'scope': ' '.join(granted), 'refresh_token': 'made-up'}
    return answer


class Connection:
    """Stands in for the line to Google. Gives the prepared answers in order and remembers what was asked."""
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, host, timeout=None):
        self.host = host
        return self

    def request(self, method, path, body=None, headers=None):
        self.asked.append((method, self.host + path, body))

    def getresponse(self):
        now = self.answers.pop(0)
        if isinstance(now, Exception):
            raise now
        return type('Answer', (), {'status': now[0], 'read': staticmethod(lambda _n: now[1])})

    def close(self):
        pass


def run(*args, answers=(), email=WORK.email):
    line, out, err, asked_for = Connection(*answers), io.StringIO(), io.StringIO(), []

    def token(profile, scope):
        asked_for.append(scope)
        return supplier.AccessToken('made-up-token', 9e9, email)
    with contextlib.redirect_stderr(err):
        code = guard.main(['--profile', 'work', *args], supplier=token, connect=line, sleep=lambda _s: None, out=out)
    return code, out.getvalue(), err.getvalue(), line.asked, asked_for


class Access(unittest.TestCase):
    def test_reading_is_the_default_and_nothing_more_is_asked(self):
        ask = setup.wanted('work', None, {})
        self.assertEqual(scopes.levels_in(ask), ['read'])
        self.assertTrue(all(s in scopes.WHO or s.endswith('.readonly') for s in ask))

    def test_signing_in_again_keeps_the_earlier_choice_and_can_take_it_back(self):
        kept = {'scopes': sorted(scopes.for_levels(['drafts']))}
        self.assertIn(A + 'gmail.compose', setup.wanted('work', None, kept))
        self.assertNotIn(A + 'gmail.compose', setup.wanted('work', [], kept))

    def test_naming_one_more_thing_never_drops_the_earlier_ones(self):
        ask = setup.wanted('work', ['calendar'], {'scopes': sorted(scopes.for_levels(['drafts']))})
        self.assertEqual(scopes.levels_in(ask), ['read', 'drafts', 'calendar'])

    def test_partly_ticked_boxes_are_named(self):
        self.assertIn('gmail.readonly', setup.told(['openid', A + 'gmail.readonly']))

    def test_stored_but_unreadable_is_said_as_it_is(self):
        def locked(_n):
            raise supplier.TokenUnavailable('system_credential_unavailable')
        run_was, setup.subprocess.run = setup.subprocess.run, lambda *_a, **_k: setup.subprocess.CompletedProcess([], 0, '', '')
        try:
            with self.assertRaisesRegex(setup.SetupError, 'was stored, but'):
                setup.keep('work', 'made-up', read=locked)
        finally:
            setup.subprocess.run = run_was

    def test_the_linux_key_store_can_still_be_found(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {'DBUS_SESSION_BUS_ADDRESS': 'unix:path=/x', 'GNUPGHOME': '/g', 'HTTPS_PROXY': 'p'}):
            env = supplier.clean_environment()
        self.assertEqual((env['DBUS_SESSION_BUS_ADDRESS'], env['GNUPGHOME'], 'HTTPS_PROXY' in env), ('unix:path=/x', '/g', False))

    def test_a_wide_permission_includes_the_narrow_one_and_never_the_other_way(self):
        self.assertTrue(scopes.covers([A + 'drive'], A + 'documents'))
        self.assertTrue(scopes.covers([A + 'gmail.modify'], A + 'gmail.readonly'))
        self.assertFalse(scopes.covers([A + 'drive.readonly'], A + 'drive'))
        self.assertFalse(scopes.covers([A + 'gmail.compose'], A + 'gmail.readonly'))

    def test_every_operation_asks_only_for_something_the_owner_can_choose(self):
        full = scopes.for_levels(scopes.LEVELS)
        reading = scopes.for_levels([])
        for route, scope in guard.ROUTES.items():
            self.assertIn(scope, scopes.ALLOWED, route)
            self.assertTrue(scopes.covers(full, scope), route)
            if guard.ADDRESS[' '.join(route)][1] == 'GET':
                self.assertTrue(scopes.covers(reading, scope), route)
        self.assertEqual({' '.join(r) for r in guard.ROUTES}, set(guard.ADDRESS))


class Token(unittest.TestCase):
    def ask(self, granted, scope, email=WORK.email, stored=None):
        return supplier.supply(WORK, scope, reader=lambda _n: (stored or bundle(granted)).encode(), transport=google(granted, email))

    def test_capitals_in_an_address_are_the_same_account(self):
        self.assertTrue(self.ask(scopes.for_levels([]), A + 'gmail.readonly', WORK.email.title()))

    def test_a_token_needs_the_right_account_and_the_right_permission(self):
        read = scopes.for_levels([])
        self.assertEqual(self.ask(read, A + 'gmail.readonly').email, WORK.email)
        for reason, args in {'owner_did_not_allow_this': (read, A + 'gmail.compose'),
                             'scope_unverified': (set(read) | {'https://mail.google.com/'}, A + 'gmail.readonly'),
                             'account_unverified': (read, A + 'gmail.readonly', 'else@other.example'),
                             'credential_bundle_invalid': (read, A + 'gmail.readonly', WORK.email, bundle(read, client_id='x'))}.items():
            with self.assertRaisesRegex(supplier.TokenUnavailable, reason):
                self.ask(*args)


def local_page():
    """Some test boxes allow no connection at all, not even to this computer itself."""
    import socket
    try:
        with socket.create_server(('127.0.0.1', 0)) as server, socket.create_connection(server.getsockname(), 2):
            return True
    except OSError:
        return False


class SignIn(unittest.TestCase):
    def visit(self, change=lambda q: q):
        """A browser that comes back at once. `change` may alter what it brings."""
        def open_page(url):
            q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlparse(url).query).items()}
            self.asked = q
            back = q['redirect_uri'] + '?' + urllib.parse.urlencode(change({'state': q['state'], 'code': 'made-up-code'}))

            def go():
                with contextlib.suppress(urllib.error.HTTPError):
                    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(back, timeout=5).read()
            threading.Thread(target=go, daemon=True).start()
        return open_page

    def sign_in(self, **kw):
        self.sent = []

        def exchange(host, path, body=None):
            self.sent.append(urllib.parse.parse_qs(body.decode()))
            return google(['openid'])(host, path)
        with contextlib.redirect_stdout(io.StringIO()):
            return setup.sign_in(WORK.email, CLIENT, 'made-up', scopes.for_levels([]), exchange=exchange, **kw)

    @unittest.skipUnless(local_page(), 'needs a page on this computer')
    def test_the_code_is_used_once_with_its_proof(self):
        self.assertEqual(self.sign_in(open_page=self.visit())['refresh_token'], 'made-up')
        self.assertEqual(len(self.sent), 1)
        self.assertTrue(self.sent[0]['code_verifier'][0])
        self.assertEqual((self.asked['code_challenge_method'], self.asked['login_hint']), ('S256', WORK.email))

    @unittest.skipUnless(local_page(), 'needs a page on this computer')
    def test_an_answer_from_another_page_or_a_refusal_stores_nothing(self):
        for change in (lambda q: {**q, 'state': 'other'}, lambda q: {'state': q['state'], 'error': 'access_denied'}):
            with self.assertRaisesRegex(setup.SetupError, 'Nothing was stored'):
                self.sign_in(open_page=self.visit(change), wait=2)
            self.assertEqual(self.sent, [])

    def test_the_wrong_account_is_refused_in_words(self):
        granted = scopes.for_levels([])
        prove = lambda p, s, reader: supplier.supply(p, s, reader=reader, transport=google(granted, 'else@other.example'))
        with self.assertRaisesRegex(setup.SetupError, 'Nothing was stored'):
            setup.bundle_for('work', CLIENT, 'made-up', google(granted)('', ''), prove=prove)

    def test_it_will_not_run_without_a_person_at_a_terminal(self):
        err = io.StringIO()
        setup.stored, setup.sign_in, before = (lambda *_a: {}), None, (setup.stored, setup.sign_in)
        was, sys.stdin = sys.stdin, io.StringIO('')
        try:
            with contextlib.redirect_stderr(err):
                self.assertEqual(setup.main(['work']), 1)
        finally:
            (setup.stored, setup.sign_in), sys.stdin = before, was
        self.assertRegex(err.getvalue(), 'Only the owner|address is not set yet')


class Calls(unittest.TestCase):
    def test_a_read_goes_to_the_right_address(self):
        code, out, _err, asked, needs = run('gmail', 'users', 'messages', 'list', '--params', '{"userId":"me","q":"is:unread a&b","maxResults":5}', answers=[(200, b'{"messages":[]}')])
        self.assertEqual((code, json.loads(out)), (0, {'messages': []}))
        self.assertEqual(asked[0][:2], ('GET', 'gmail.googleapis.com/gmail/v1/users/me/messages?q=is%3Aunread+a%26b&maxResults=5'))
        self.assertEqual(needs, [A + 'gmail.readonly'])

    def test_a_name_cannot_climb_out_of_its_place(self):
        _c, _o, _e, asked, _n = run('calendar', 'events', 'list', '--params', '{"calendarId":"../../x?y"}', answers=[(200, b'{}')])
        self.assertEqual(asked[0][1], 'www.googleapis.com/calendar/v3/calendars/..%2F..%2Fx%3Fy/events')
        self.assertEqual(run('drive', 'files', 'get', '--params', '{"fileId":".."}')[0], 78)

    def test_sending_and_unknown_operations_are_refused_before_any_token(self):
        for words in (('gmail', 'users', 'messages', 'send'), ('gmail', 'users', 'drafts', 'send'), ('gmail', 'users', 'messages', 'delete'), ('auth', 'login', 'x')):
            code, _out, err, asked, needs = run(*words, '--params', '{"userId":"me"}', '--json', '{"raw":"eA"}')
            self.assertEqual((code, asked, needs), (78, [], []), words)
            self.assertIn('gws unavailable:', err)

    def test_nothing_makes_google_write_to_someone_and_nothing_is_gone_for_good(self):
        event = '{"start":{"date":"2030-01-01"},"end":{"date":"2030-01-02"},"attendees":[{"email":"a@b.example"}]}'
        for words in (('calendar', 'events', 'insert', '--params', '{"calendarId":"primary","sendUpdates":"all"}', '--json', event),
                      ('calendar', 'events', 'delete', '--params', '{"calendarId":"primary","eventId":"e","sendUpdates":"externalOnly"}'),
                      ('drive', 'permissions', 'create', '--params', '{"fileId":"f","sendNotificationEmail":true}', '--json', '{"role":"reader","type":"user","emailAddress":"a@b.example"}'),
                      ('drive', 'permissions', 'create', '--params', '{"fileId":"f","emailMessage":"x"}', '--json', '{"role":"reader","type":"anyone"}'),
                      ('drive', 'permissions', 'create', '--params', '{"fileId":"f"}', '--json', '{"role":"owner","type":"user","emailAddress":"a@b.example"}'),
                      ('drive', 'files', 'delete', '--params', '{"fileId":"trash"}'), ('drive', 'files', 'update', '--params', '{"fileId":"trash"}')):
            code, _o, _e, asked, needs = run(*words)
            self.assertEqual((code, asked, needs), (78, [], []), words)
        code, _o, _e, asked, _n = run('calendar', 'events', 'insert', '--params', '{"calendarId":"primary"}', '--json', event)
        self.assertEqual((code, asked), (78, []))      # guests, even without an email
        alone = '{"start":{"date":"2030-01-01"},"end":{"date":"2030-01-02"}}'
        _c, _o, _e, asked, _n = run('calendar', 'events', 'insert', '--params', '{"calendarId":"primary"}', '--json', alone, answers=[(200, b'{}')])
        self.assertIn('sendUpdates=none', asked[0][1])

    def test_a_move_needs_no_text(self):
        code, _o, _e, asked, _n = run('drive', 'files', 'update', '--params', '{"fileId":"f","addParents":"a","removeParents":"b"}', answers=[(200, b'{}')])
        self.assertEqual((code, asked[0][0]), (0, 'PATCH'))

    def test_a_failure_says_what_kind_it_is(self):
        draft = ('gmail', 'users', 'drafts', 'create', '--params', '{"userId":"me"}', '--json', '{"message":{"raw":"eA"}}')
        self.assertIn('check_before_repeating', run(*draft, answers=[(503, b'{}')])[2])
        self.assertIn('google_rate_limited', run(*draft, answers=[(403, b'{"error":{"code":403,"errors":[{"reason":"rateLimitExceeded"}]}}')])[2])

    def test_a_read_is_tried_again_and_a_write_is_not(self):
        code, out, *_ = run('gmail', 'users', 'getProfile', '--params', '{"userId":"me"}', answers=[OSError('gone'), (503, b''), (200, b'{"emailAddress":"x"}')])
        self.assertEqual((code, json.loads(out)['emailAddress']), (0, 'x'))
        code, _out, err, asked, _n = run('gmail', 'users', 'drafts', 'create', '--params', '{"userId":"me"}', '--json', '{"message":{"raw":"eA"}}', answers=[OSError('gone'), (200, b'{}')])
        self.assertEqual((code, len(asked)), (78, 1))
        self.assertIn('check_before_repeating', err)

    def test_the_token_never_comes_back_out(self):
        _c, out, *_ = run('gmail', 'users', 'getProfile', '--params', '{"userId":"me"}', answers=[(200, b'{"x":"made-up-token"}')])
        self.assertNotIn('made-up-token', out)

    def test_another_account_is_never_used(self):
        self.assertEqual(run('gmail', 'users', 'getProfile', '--params', '{"userId":"me"}', email='else@other.example')[0], 78)


class Check(unittest.TestCase):
    def test_an_account_nobody_set_up_is_not_a_fault(self):
        self.assertEqual(preflight.check('personal', False, listed=[])[0], 'not set up')
        state, words = preflight.check('work', False, read=lambda _n: bundle(scopes.for_levels(['drafts'])).encode(), listed=[WORK.credential_name])
        self.assertEqual(state, 'ready')
        self.assertIn('drafts', words)

        def locked(_n):
            raise supplier.TokenUnavailable('system_credential_unavailable')
        self.assertEqual(preflight.check('work', False, read=locked, listed=[WORK.credential_name])[0], 'fault')


if __name__ == '__main__':
    unittest.main()
