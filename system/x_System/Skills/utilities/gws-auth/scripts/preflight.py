#!/usr/bin/python3
"""Ask Google which address each account is, and say in one word whether that worked. No sign-in, no prompt."""
import argparse
import json
import os
from pathlib import Path
import pwd
import signal
import subprocess
import sys

WRAPPER = Path(__file__).resolve().parents[5] / 'x_System/Scripts/gws-acct'
ACCOUNTS = {'work': 'you@company.example', 'personal': 'you@personal.example'}
FIX = 'See the table in x_System/Skills/utilities/gws-auth/SKILL.md. Only the owner signs in.'
GUARD_FAILURES = {
    'profile_not_system_provisioned': 'PROVISIONING_HOLD',
    'system_credential_unavailable': 'CREDENTIAL_UNAVAILABLE',
    'credential_bundle_invalid': 'CREDENTIAL_UNAVAILABLE',
    'sign_in_ended_owner_must_sign_in_again': 'CREDENTIAL_UNAVAILABLE',
    'owner_did_not_allow_this': 'SCOPE_UNVERIFIED',
    'account_unverified': 'WRONG_USER',
    'scope_unverified': 'SCOPE_UNVERIFIED',
    'route_not_reviewed': 'ROUTE_UNAVAILABLE',
    'google_api_not_enabled': 'API_UNAVAILABLE',
    'google_authentication_rejected': 'CREDENTIAL_UNAVAILABLE',
    'google_permission_denied': 'SCOPE_UNVERIFIED',
    'google_rate_limited': 'API_UNAVAILABLE',
    'google_operation_timed_out': 'API_UNAVAILABLE',
    'google_operation_failed': 'API_UNAVAILABLE',
    'google_request_failed': 'API_UNAVAILABLE',
    'google_request_rejected': 'API_UNAVAILABLE',
    'google_request_timed_out': 'API_UNAVAILABLE',
}


def run_private(command, env):
    # New process group ensures a deadline also retires any child operation.
    with subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=True) as child:
        try:
            stdout, stderr = child.communicate(timeout=55)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.communicate()
            raise
        return subprocess.CompletedProcess(command, child.returncode, stdout, stderr)


def check_account(account, runner=run_private):
    result = {'account': account, 'status': 'UNKNOWN', 'ok': False,
              'detail': 'read_canary_unavailable', 'fix': FIX}
    env = {**{k: os.environ[k] for k in ('DBUS_SESSION_BUS_ADDRESS', 'XDG_RUNTIME_DIR', 'PASSWORD_STORE_DIR', 'GNUPGHOME') if os.environ.get(k)},      # where a Linux key store is
           'HOME': pwd.getpwuid(os.getuid()).pw_dir,
           'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LANG': 'en_US.UTF-8'}
    try:
        child = runner(['/bin/bash', str(WRAPPER), account, 'gmail', 'users',
                        'getProfile', '--params', '{"userId":"me"}'], env)
    except (OSError, subprocess.TimeoutExpired):
        result['detail'] = 'execution_unavailable_or_timed_out'
        return result
    if child.returncode:
        # Match complete fixed diagnostics only. Never relay arbitrary stderr,
        # tokens, account values, or Google's error response bodies.
        if child.returncode == 78:
            for reason, status in GUARD_FAILURES.items():
                expected = ('gws unavailable: ' + reason).encode()
                if child.stderr.strip() == expected:
                    result.update(status=status, detail=reason)
                    break
        return result
    try:
        if len(child.stdout) > 65536:
            raise ValueError('size')
        body = json.loads(child.stdout)
        if not isinstance(body, dict) or 'error' in body or not isinstance(body.get('emailAddress'), str):
            raise ValueError('shape')
    except (ValueError, UnicodeError):
        result['detail'] = 'response_invalid'
        return result
    if body['emailAddress'].casefold() != ACCOUNTS[account].casefold():
        result.update(status='WRONG_USER', detail='expected_identity_not_verified')
        return result
    result.update(status='OK', ok=True, detail='expected_gmail_identity_verified', fix='')
    return result


def main(args=None, runner=run_private):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quiet', '-q', action='store_true')
    parser.add_argument('--json', action='store_true')
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument('--work', action='store_true')
    profiles.add_argument('--personal', action='store_true')
    options = parser.parse_args(args)
    selected = ('work',) if options.work else ('personal',) if options.personal else tuple(ACCOUNTS)
    results = {account: check_account(account, runner) if account in selected else
               {'account': account, 'status': 'NOT_CHECKED', 'ok': False,
                'detail': 'outside_requested_scope', 'fix': ''} for account in ACCOUNTS}
    report = {'ok': all(results[account]['ok'] for account in selected), **results}
    if options.json:
        print(json.dumps(report, sort_keys=True))
    elif not options.quiet:
        for account in selected:
            item = results[account]
            print(f"{account}: {item['status']} ({item['detail']})", file=sys.stderr)
        if not report['ok']:
            print(FIX, file=sys.stderr)
    return 0 if report['ok'] else 78


if __name__ == '__main__':
    raise SystemExit(main())
