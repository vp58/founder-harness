"""Is the login Keychain of this Mac open? Exit 0 when it is, 1 when it is locked or cannot be told.

It asks macOS for the state only, with windows switched off for this process first, so it can never raise an unlock prompt.
`security show-keychain-info` can, which is why nothing here uses it.
"""
import ctypes
import sys


def is_open() -> bool:
    try:
        api = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
        if api.SecKeychainSetUserInteractionAllowed(ctypes.c_ubyte(0)):
            return False
        ring, state = ctypes.c_void_p(), ctypes.c_uint32()
        if api.SecKeychainCopyDefault(ctypes.byref(ring)):
            return False
        return not api.SecKeychainGetStatus(ring, ctypes.byref(state)) and bool(state.value & 1)      # 1: unlocked
    except (OSError, AttributeError):
        return False


if __name__ == "__main__":
    sys.exit(0 if is_open() else 1)
