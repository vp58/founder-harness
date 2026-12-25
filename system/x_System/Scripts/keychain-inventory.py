#!/usr/bin/env python3
"""Metadata-only, no-UI inventory of harness-secret. Never requests item data.

SecKeychainItemCopyAttributesAndData receives NULL length/outData. Each store is
queried in an isolated bounded child; any failure makes comparison unknown.
"""
import argparse
import ctypes as C
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import pwd
import signal

SERVICE = 'harness-secret'
SECURITY = '/System/Library/Frameworks/Security.framework/Security'
CORE = '/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation'
NOT_FOUND = -25300
GENP, SVCE, ACCT = (int.from_bytes(x, 'big') for x in (b'genp', b'svce', b'acct'))
ACCOUNT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:@/+ -]{0,255}\Z')

class InventoryError(Exception):
    def __init__(self, category, status=None):
        self.category, self.status = category, status
        super().__init__(category)

class Attribute(C.Structure):
    _fields_ = [('tag', C.c_uint32), ('length', C.c_uint32), ('data', C.c_void_p)]
class Attributes(C.Structure):
    _fields_ = [('count', C.c_uint32), ('attr', C.POINTER(Attribute))]
class Info(C.Structure):
    _fields_ = [('count', C.c_uint32), ('tag', C.POINTER(C.c_uint32)), ('format', C.POINTER(C.c_uint32))]

def keychain_status(path, load=C.CDLL):
    """Legacy store status only: no item lookup or credential authorization test."""
    sec = load(SECURITY)
    setter = bind(sec, 'SecKeychainSetUserInteractionAllowed', [C.c_bool])
    getter = bind(sec, 'SecKeychainGetUserInteractionAllowed', [C.POINTER(C.c_bool)])
    checked(setter(False), 'ui_policy_failed')
    allowed = C.c_bool(True)
    checked(getter(C.byref(allowed)), 'ui_policy_failed')
    if allowed.value: raise InventoryError('ui_policy_failed')
    core = load(CORE)
    ptr = C.c_void_p
    opening = bind(sec, 'SecKeychainOpen', [C.c_char_p, C.POINTER(ptr)])
    status = bind(sec, 'SecKeychainGetStatus', [ptr, C.POINTER(C.c_uint32)])
    release = bind(core, 'CFRelease', [ptr], None)
    kc, bits = ptr(), C.c_uint32()
    try:
        checked(opening(os.fsencode(path), C.byref(kc)), 'store_unavailable')
        if not kc.value: raise InventoryError('store_unavailable')
        checked(status(kc, C.byref(bits)), 'status_unavailable')
        return {'status': 'ok', 'legacy_status_bits': bits.value,
                'unlocked_observed': bool(bits.value & 1)}
    finally:
        if kc.value: release(kc)

def status_worker(store):
    # Direct worker invocation is also bounded. No alarms trigger recovery paths.
    # Default OS disposition terminates even while ctypes is blocked in native
    # code; a Python callback could be deferred until that native call returns.
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(8)
    try:
        return keychain_status(store_path(store))
    except InventoryError as e:
        return {'status': 'unknown', 'error': e.category, 'os_status': e.status}
    except Exception:
        return {'status': 'unknown', 'error': 'status_unavailable'}
    finally:
        signal.alarm(0)

def collect_status(store, run=subprocess.run):
    try:
        p = run(['/usr/bin/python3', '-I', '-S', str(Path(__file__).resolve()),
                 '--status-worker', store], env={'PATH': '/usr/bin:/bin'},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        if p.returncode in (124, -signal.SIGALRM): return {'status': 'unknown', 'error': 'timeout'}
        data = json.loads(p.stdout)
        if not isinstance(data, dict): raise ValueError()
        if data.get('status') == 'unknown' and data.get('error') in {
                'ui_policy_failed', 'store_unavailable', 'status_unavailable'}:
            result = {'status': 'unknown', 'error': data['error']}
            if type(data.get('os_status')) is int: result['os_status'] = data['os_status']
            return result
        bits = data.get('legacy_status_bits')
        if (p.returncode or data.get('status') != 'ok' or type(bits) is not int
                or not 0 <= bits <= 0xffffffff
                or type(data.get('unlocked_observed')) is not bool
                or data['unlocked_observed'] != bool(bits & 1)):
            raise ValueError()
        return {'status': 'ok', 'legacy_status_bits': bits,
                'unlocked_observed': bool(bits & 1)}
    except subprocess.TimeoutExpired:
        return {'status': 'unknown', 'error': 'timeout'}
    except Exception:
        return {'status': 'unknown', 'error': 'invalid_worker_output'}

def bind(lib, name, args, result=C.c_int32):
    fn = getattr(lib, name); fn.argtypes = args; fn.restype = result
    return fn

def checked(status, category):
    if status: raise InventoryError(category, status)

def enumerate_accounts(path, load=C.CDLL):
    sec = load(SECURITY)
    setter = bind(sec, 'SecKeychainSetUserInteractionAllowed', [C.c_bool])
    getter = bind(sec, 'SecKeychainGetUserInteractionAllowed', [C.POINTER(C.c_bool)])
    checked(setter(False), 'ui_policy_failed')
    allowed = C.c_bool(True)
    checked(getter(C.byref(allowed)), 'ui_policy_failed')
    if allowed.value: raise InventoryError('ui_policy_failed')
    core = load(CORE)
    ptr = C.c_void_p
    release = bind(core, 'CFRelease', [ptr], None)
    opening = bind(sec, 'SecKeychainOpen', [C.c_char_p, C.POINTER(ptr)])
    search = bind(sec, 'SecKeychainSearchCreateFromAttributes', [ptr, C.c_uint32, C.POINTER(Attributes), C.POINTER(ptr)])
    next_item = bind(sec, 'SecKeychainSearchCopyNext', [ptr, C.POINTER(ptr)])
    copy = bind(sec, 'SecKeychainItemCopyAttributesAndData', [ptr, C.POINTER(Info), ptr, C.POINTER(C.POINTER(Attributes)), ptr, ptr])
    free = bind(sec, 'SecKeychainItemFreeAttributesAndData', [C.POINTER(Attributes), ptr])
    kc, cursor = ptr(), ptr()
    try:
        checked(opening(os.fsencode(path), C.byref(kc)), 'store_unavailable')
        service = C.create_string_buffer(SERVICE.encode())
        attr = Attribute(SVCE, len(SERVICE), C.cast(service, ptr))
        query = Attributes(1, C.pointer(attr))
        checked(search(kc, GENP, C.byref(query), C.byref(cursor)), 'search_failed')
        tags, formats = (C.c_uint32 * 2)(SVCE, ACCT), (C.c_uint32 * 2)(0, 0)
        info = Info(2, tags, formats)
        names = set()
        for _ in range(10000):
            item, attrs = ptr(), C.POINTER(Attributes)()
            status = next_item(cursor, C.byref(item))
            if status == NOT_FOUND: return sorted(names)
            checked(status, 'enumeration_failed')
            try:
                # NULL data arguments are intentional: no password bytes requested.
                checked(copy(item, C.byref(info), None, C.byref(attrs), None, None), 'attributes_failed')
                if not attrs or attrs.contents.count != 2: raise InventoryError('invalid_attributes')
                values = {}
                for a in attrs.contents.attr[:2]:
                    if a.tag not in (SVCE, ACCT) or a.tag in values or not a.data or not 0 < a.length <= 256:
                        raise InventoryError('invalid_attributes')
                    try: values[a.tag] = C.string_at(a.data, a.length).decode('utf-8')
                    except UnicodeError: raise InventoryError('invalid_attributes')
                name = values.get(ACCT, '')
                if values.get(SVCE) != SERVICE or not ACCOUNT.fullmatch(name): raise InventoryError('invalid_attributes')
                names.add(name)
            finally:
                if attrs: free(attrs, None)
                if item.value: release(item)
        raise InventoryError('inventory_limit')
    finally:
        if cursor.value: release(cursor)
        if kc.value: release(kc)

def store_path(store):
    if store == 'system': return '/Library/Keychains/System.keychain'
    if store != 'login': raise ValueError('unknown store')
    return str(Path(pwd.getpwuid(os.getuid()).pw_dir) / 'Library/Keychains/login.keychain-db')

def worker(store):
    try:
        names = enumerate_accounts(store_path(store))
        return {'status': 'ok', 'accounts': names}
    except InventoryError as e:
        return {'status': 'unknown', 'error': e.category, 'os_status': e.status, 'accounts': None}
    except Exception:
        return {'status': 'unknown', 'error': 'inventory_unavailable', 'accounts': None}

def collect(store, run=subprocess.run):
    try:
        p = run(['/usr/bin/python3', '-I', '-S', str(Path(__file__).resolve()), '--worker', store],
                env={'HOME': str(Path.home()), 'PATH': '/usr/bin:/bin'},
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=10)
        data = json.loads(p.stdout)
        names = data.get('accounts') if isinstance(data, dict) else None
        if p.returncode != 0 or data.get('status') != 'ok':
            safe_errors = {'ui_policy_failed', 'store_unavailable', 'search_failed',
                           'enumeration_failed', 'attributes_failed', 'invalid_attributes',
                           'inventory_limit', 'inventory_unavailable'}
            if isinstance(data, dict) and data.get('status') == 'unknown' and data.get('error') in safe_errors:
                result = {'status': 'unknown', 'error': data['error'], 'accounts': None}
                if isinstance(data.get('os_status'), int): result['os_status'] = data['os_status']
                return result
            return {'status': 'unknown', 'error': 'worker_failed', 'accounts': None}
        if not isinstance(names, list) or len(names) > 10000 or any(not isinstance(n, str) or not ACCOUNT.fullmatch(n) for n in names) or len(set(names)) != len(names):
            raise ValueError('invalid metadata')
        return {'status': 'ok', 'accounts': names}
    except subprocess.TimeoutExpired:
        return {'status': 'unknown', 'error': 'timeout', 'accounts': None}
    except Exception:
        return {'status': 'unknown', 'error': 'invalid_worker_output', 'accounts': None}

def audit(collect_store=collect, accounts=None):
    stores = {s: collect_store(s) for s in ('login', 'system')}
    complete = all(x['status'] == 'ok' for x in stores.values())
    missing = sorted(set(stores['login']['accounts']) - set(stores['system']['accounts'])) if complete else None
    if accounts:
        scope = set(accounts)
        if missing is not None: missing = [n for n in missing if n in scope]
        for value in stores.values():
            if value['accounts'] is not None: value['accounts'] = [n for n in value['accounts'] if n in scope]
    return {'schema': 1, 'timestamp': datetime.now(timezone.utc).isoformat(), 'service': SERVICE,
            'status': 'ok' if complete else 'unknown', 'stores': stores,
            'login_only_accounts': missing, 'gap_count': len(missing) if missing is not None else None,
            'meaning': 'Metadata presence only; not a test of credential readability or consumer readiness.'}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', choices=('login', 'system'), help=argparse.SUPPRESS)
    parser.add_argument('--summary', action='store_true', help='Omit account names')
    parser.add_argument('--account', action='append', help='Limit reported scope to named consumers')
    parser.add_argument('--status-only', action='store_true', help='Observe one legacy store lock bit, without item enumeration')
    parser.add_argument('--store', choices=('login', 'system'))
    parser.add_argument('--status-worker', choices=('login', 'system'), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.status_worker:
        if args.worker or args.status_only or args.store or args.summary or args.account:
            parser.error('status worker cannot be combined with other modes')
        result = status_worker(args.status_worker)
        print(json.dumps(result)); return 0 if result['status'] == 'ok' else 1
    if args.status_only:
        if not args.store or args.worker or args.summary or args.account:
            parser.error('--status-only requires --store and no inventory options')
        result = collect_status(args.store)
        result.update({'schema': 1, 'store': args.store,
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'meaning': 'Legacy store status in this process at this time; not password equality, item authorization or popup attribution.'})
        print(json.dumps(result, indent=2)); return 0 if result['status'] == 'ok' else 1
    if args.store: parser.error('--store requires --status-only')
    if args.account and any(not ACCOUNT.fullmatch(n) for n in args.account): parser.error('invalid account name')
    if args.worker:
        result = worker(args.worker); print(json.dumps(result)); return 0 if result['status'] == 'ok' else 1
    result = audit(accounts=args.account)
    if args.summary:
        result.pop('login_only_accounts')
        for value in result['stores'].values():
            names = value.pop('accounts'); value['account_count'] = len(names) if names is not None else None
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'ok' else 1

if __name__ == '__main__': raise SystemExit(main())
