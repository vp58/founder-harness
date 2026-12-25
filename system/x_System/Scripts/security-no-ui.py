#!/usr/bin/env python3
"""Read one generic credential with Security.framework authorization UI disabled.

Only get-secret.sh calls this helper. Credential bytes go directly to its pipe,
never a file, argument, log, or error. There is no CLI or other-store fallback here.
No keychain, ACL, device lock, or parent session is changed.

The suppression applies in this process, so the read must also stay here. System
items provisioned for any application remain eligible; CLI-only trusted-app ACLs
can refuse this reader. Report that gap instead of retrying with interactive CLI.

Apple API documentation:
https://developer.apple.com/documentation/security/seckeychainsetuserinteractionallowed(_:)
https://developer.apple.com/documentation/security/seckeychaingetuserinteractionallowed(_:)
https://developer.apple.com/documentation/security/seckeychainfindgenericpassword

SessionCreate was evaluated to retain the CLI identity, but the credential-free
smoke returned OSStatus 100001 on this host. That unsupported path is not used.
"""
from __future__ import annotations

import ctypes
import os
import re
import signal
import stat
import resource
import sys

FRAMEWORK = "/System/Library/Frameworks/Security.framework/Security"
CORE_FOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
NOT_FOUND = -25300
SYSTEM_STORE = "/Library/Keychains/System.keychain"
SERVICE = "harness-secret"
GOOGLE_HELPER = "/Library/Application Support/Harness/google-keychain"


def native_google_command(command, exists=os.path.lexists, metadata=os.lstat):
    """Use the dedicated Google identity once installed; never downgrade it."""
    validate_command(command)
    profiles = {'google-work-oauth-bundle': 'work',
                'google-personal-oauth-bundle': 'personal'}
    account = profiles.get(command[5])
    if account is None or not exists(GOOGLE_HELPER):
        return None
    for path in ('/Library', '/Library/Application Support',
                 '/Library/Application Support/Harness', GOOGLE_HELPER):
        info = metadata(path)
        valid_type = stat.S_ISREG(info.st_mode) if path == GOOGLE_HELPER else stat.S_ISDIR(info.st_mode)
        if info.st_uid != 0 or info.st_mode & 0o022 or not valid_type:
            raise NoUIReadError(-50)
    return [GOOGLE_HELPER, account, '--read']


class NoUIReadError(RuntimeError):
    def __init__(self, status):
        self.status = status
        super().__init__("keychain read failed without interaction")


def checked(status):
    if status != 0:
        raise NoUIReadError(status)


def bind(library, name, args, result=ctypes.c_int32):
    function = getattr(library, name)
    function.argtypes = args
    function.restype = result
    return function


def disable_ui(security):
    setter = bind(security, "SecKeychainSetUserInteractionAllowed", [ctypes.c_bool])
    getter = bind(security, "SecKeychainGetUserInteractionAllowed", [ctypes.POINTER(ctypes.c_bool)])
    checked(setter(False))
    allowed = ctypes.c_bool(True)
    checked(getter(ctypes.byref(allowed)))
    if allowed.value:
        raise NoUIReadError(-25308)


def read_secret(service, account, keychain=None, load=ctypes.CDLL):
    if (service != SERVICE or keychain != SYSTEM_STORE
            or not re.fullmatch(r"[A-Za-z0-9._-]{1,255}", account)):
        raise NoUIReadError(-50)
    security = load(FRAMEWORK)
    disable_ui(security)  # Must precede opening or searching any keychain.
    core = load(CORE_FOUNDATION)
    pointer = ctypes.c_void_p
    open_keychain = bind(security, "SecKeychainOpen", [ctypes.c_char_p, ctypes.POINTER(pointer)])
    find = bind(security, "SecKeychainFindGenericPassword", [
        pointer, ctypes.c_uint32, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_char_p,
        ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(pointer), pointer])
    free = bind(security, "SecKeychainItemFreeContent", [pointer, pointer])
    release = bind(core, "CFRelease", [pointer], None)
    keychain_ref = pointer()
    data = pointer()
    size = ctypes.c_uint32()
    try:
        if keychain:
            checked(open_keychain(os.fsencode(keychain), ctypes.byref(keychain_ref)))
        service_bytes, account_bytes = service.encode(), account.encode()
        checked(find(keychain_ref, len(service_bytes), service_bytes,
                     len(account_bytes), account_bytes, ctypes.byref(size), ctypes.byref(data), None))
        if size.value > 1024 * 1024 or (size.value and not data.value):
            raise NoUIReadError(-50)
        return ctypes.string_at(data, size.value)
    finally:
        if data.value:
            free(None, data)
        if keychain_ref.value:
            release(keychain_ref)


def validate_command(command):
    # Dedicated lookup helper, never a generic privilege/session launcher.
    if (len(command) != 8
            or command[:3] != ["/usr/bin/security", "find-generic-password", "-s"]
            or command[4] != "-a" or command[6] != "-w"
            or command[3] != SERVICE or not re.fullmatch(r"[A-Za-z0-9._-]{1,255}", command[5])
            or any("\x00" in arg for arg in command)
            or command[7] != SYSTEM_STORE):
        raise NoUIReadError(-50)


def run(command, reader=read_secret, write=os.write):
    validate_command(command)
    value = reader(command[3], command[5], command[7] if len(command) == 8 else None)
    if not value or b"\x00" in value:
        raise NoUIReadError(-50)
    # Handle short writes without any plaintext scratch files.
    view = memoryview(value)
    while view:
        written = write(1, view)
        if written <= 0:
            raise OSError("credential pipe closed")
        view = view[written:]


def main(argv):
    try:
        # Covers direct use too, before framework access. A pipe reduces
        # accidental terminal/file exposure; it cannot prevent a hostile caller
        # from persisting pipe output and is not caller authorization.
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        signal.signal(signal.SIGALRM, lambda *_: os._exit(124))
        signal.alarm(8)
        if not stat.S_ISFIFO(os.fstat(1).st_mode):
            raise NoUIReadError(-50)
        native = native_google_command(argv)
        if native:
            os.execve(native[0], native, {'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8'})
        run(argv)
    except NoUIReadError as exc:
        if exc.status == NOT_FOUND:
            print("The specified item could not be found in the keychain.", file=sys.stderr)
            return 44
        print("keychain read denied without authorization UI (OSStatus %d); no CLI fallback" % exc.status,
              file=sys.stderr)
        return 126
    except Exception:
        print("keychain no-UI reader unavailable; no CLI fallback was attempted", file=sys.stderr)
        return 126
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
