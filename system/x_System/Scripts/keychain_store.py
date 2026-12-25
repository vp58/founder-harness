"""Update an existing System entry in memory with verified UI suppression.

Provisioning new entries requires a reviewed protected identity and is held.
This interim writer preserves every existing ACL; it never creates or grants.
"""
import ctypes as C
import os
from pathlib import Path
import sys
import re


def _put_native(account, value, *, store="system"):
    if store != "system" or not re.fullmatch(r"[A-Za-z0-9._-]{1,255}", account):
        raise ValueError("only a named System credential update is permitted")
    raw = value.encode() if isinstance(value, str) else value
    if not raw or len(raw) > 1024 * 1024:
        raise ValueError("invalid credential size")
    sec = C.CDLL("/System/Library/Frameworks/Security.framework/Security")
    cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    ptr = C.c_void_p
    sec.SecKeychainSetUserInteractionAllowed.argtypes = [C.c_bool]
    sec.SecKeychainGetUserInteractionAllowed.argtypes = [C.POINTER(C.c_bool)]
    sec.SecKeychainOpen.argtypes = [C.c_char_p, C.POINTER(ptr)]
    sec.SecKeychainFindGenericPassword.argtypes = [ptr, C.c_uint32, C.c_char_p,
        C.c_uint32, C.c_char_p, ptr, ptr, C.POINTER(ptr)]
    sec.SecKeychainItemModifyAttributesAndData.argtypes = [ptr, ptr, C.c_uint32, C.c_char_p]
    cf.CFRelease.argtypes = [ptr]
    cf.CFRelease.restype = None

    def checked(rc):
        if rc:
            raise OSError("System credential update unavailable (OSStatus %d)" % rc)

    checked(sec.SecKeychainSetUserInteractionAllowed(False))
    allowed = C.c_bool(True)
    checked(sec.SecKeychainGetUserInteractionAllowed(C.byref(allowed)))
    if allowed.value:
        raise OSError("System credential update blocked: UI suppression unverified")
    keychain, item = ptr(), ptr()
    try:
        checked(sec.SecKeychainOpen(b"/Library/Keychains/System.keychain", C.byref(keychain)))
        service, name = b"harness-secret", account.encode()
        # NULL password outputs: identify existing item without reading its value.
        checked(sec.SecKeychainFindGenericPassword(keychain, len(service), service,
            len(name), name, None, None, C.byref(item)))
        checked(sec.SecKeychainItemModifyAttributesAndData(item, None, len(raw), raw))
    finally:
        for ref in (item, keychain):
            if ref:
                cf.CFRelease(ref)


def put_secret(account, value, *, store="system"):
    """Bound the operation; no fallback on missing, denied or timed-out writes."""
    import subprocess
    if store != "system":
        raise ValueError("login credential writes are retired for automation")
    raw = value.encode() if isinstance(value, str) else value
    if not raw or len(raw) > 1024 * 1024:
        raise ValueError("invalid credential size")
    try:
        result = subprocess.run([sys.executable, "-I", "-S", str(Path(__file__).resolve()),
            account, "--store", store, "--native"], input=raw,
            capture_output=True, timeout=8, env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home())})
    except subprocess.TimeoutExpired:
        raise OSError("System credential update timed out; update outcome unverified; no fallback") from None
    if result.returncode:
        raise OSError("System credential update unavailable; update outcome unverified; no fallback")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("account")
    ap.add_argument("--store", choices=["system"], default="system")
    ap.add_argument("--native", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    # Also bound explicit --native invocation before stdin or framework access.
    import signal
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGALRM, lambda *_: os._exit(124))
    signal.alarm(8)
    try:
        data = sys.stdin.buffer.read(1024 * 1024 + 1)
        (_put_native if args.native else put_secret)(args.account, data, store=args.store)
    except (OSError, ValueError):
        print("System credential update unavailable; no store or ACL fallback", file=sys.stderr)
        raise SystemExit(1)
    print("Existing System credential updated; ACL unchanged; value not displayed.")
