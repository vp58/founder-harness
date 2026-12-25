#!/usr/bin/env python3
"""Does each Google sign-in still work, and what does it allow? Looks only: no sign-in, no prompt, no change.

  google_scope_preflight.py            what is stored
  google_scope_preflight.py --live     also asks Google
  add --json for a script, --quiet to hear only about faults

An account that was never set up is not a fault. Exit 0 when nothing is wrong, 78 when a stored sign-in cannot be used.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import google_scopes as scopes  # noqa: E402
from google_token_supplier import PROFILES, TokenUnavailable, read_system_bundle, supply  # noqa: E402

NAMES = Path(__file__).resolve().with_name('secret-names.txt')


def check(name, live, read=read_system_bundle, listed=None, prove=supply):
    """(state, what to tell the owner). The state is ready, not set up, or fault."""
    profile = PROFILES[name]
    if listed is None:
        listed = NAMES.read_text().split() if NAMES.is_file() else []
    if profile.credential_name not in listed:
        return 'not set up', 'no sign-in is stored, which is fine if you do not use it'
    again = f'The owner runs: python3 x_System/Scripts/google-setup/setup.py {name}'
    try:
        kept = json.loads(read(profile.credential_name))
        allows = scopes.describe(kept['scopes'])
    except TokenUnavailable:
        return 'fault', 'the key store did not give the sign-in. Unlock this computer and try again. If that is not it: ' + again
    except (ValueError, KeyError, TypeError):
        return 'fault', 'what is stored is not a sign-in. ' + again
    if live:
        try:
            prove(profile, scopes.EMAIL_ADDRESS)
        except TokenUnavailable as error:
            return 'fault', f'Google did not accept it ({error}). ' + again
    return 'ready', 'allows: ' + allows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag in ('--live', '--json'):
        parser.add_argument(flag, action='store_true')
    parser.add_argument('--quiet', '-q', action='store_true')
    a = parser.parse_args(argv)
    found = {name: check(name, a.live) for name in PROFILES}
    ok = all(state != 'fault' for state, _ in found.values())
    if a.json:
        print(json.dumps({'ok': ok, 'accounts': {n: {'state': s, 'detail': d} for n, (s, d) in found.items()}}, sort_keys=True))
    elif not (a.quiet and ok):
        for name, (state, detail) in found.items():
            print(f'{name}: {state}, {detail}')
    return 0 if ok else 78


if __name__ == '__main__':
    raise SystemExit(main())
