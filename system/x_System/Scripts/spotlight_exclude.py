#!/usr/bin/python3
"""Add, remove or list folders on Spotlight's Search Privacy list (the Mac's file search).

Usage: spotlight_exclude.py list | add <folder>... | remove <folder>...

Makes the same system call as System Settings > Spotlight > Search Privacy, as the
logged-in user: no sudo, password or prompt. The call is private to Apple, so a macOS
update can change or refuse it. If it is refused, use the settings screen; do not work
around the refusal. The list belongs to this Mac: nothing is written into the folder,
so git and sync never carry it. Tested on macOS 27.2.1.
A `.metadata_never_index` file inside a folder does NOT work on that version.
"""
import ctypes
import os
import sys

UTF8 = 0x08000100
PTR = ctypes.c_void_p
CS = ctypes.CDLL("/System/Library/Frameworks/CoreServices.framework/CoreServices")
CF = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
CF.CFStringCreateWithCString.restype = PTR
CF.CFStringCreateWithCString.argtypes = [PTR, ctypes.c_char_p, ctypes.c_uint32]
CF.CFArrayGetCount.restype = ctypes.c_long
CF.CFArrayGetCount.argtypes = [PTR]
CF.CFArrayGetValueAtIndex.restype = PTR
CF.CFArrayGetValueAtIndex.argtypes = [PTR, ctypes.c_long]
CF.CFStringGetCString.argtypes = [PTR, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]


def excluded():
    CS._MDCopyExclusionList.restype = PTR
    CS._MDCopyExclusionList.argtypes = []
    array = CS._MDCopyExclusionList()
    out = []
    for i in range(CF.CFArrayGetCount(array) if array else 0):
        buf = ctypes.create_string_buffer(4096)
        CF.CFStringGetCString(CF.CFArrayGetValueAtIndex(array, i), buf, 4096, UTF8)
        out.append(buf.value.decode())
    return out


def set_exclusion(path, on):
    CS._MDSetExclusion.restype = ctypes.c_int
    CS._MDSetExclusion.argtypes = [PTR, ctypes.c_int]
    ref = CF.CFStringCreateWithCString(None, path.encode(), UTF8)
    return CS._MDSetExclusion(ref, int(on))


def main(argv):
    if argv == ["list"]:
        print("\n".join(excluded()) or "(empty)")
        return 0
    if len(argv) < 2 or argv[0] not in ("add", "remove"):
        print(__doc__)
        return 2
    on, failed = argv[0] == "add", False
    for raw in argv[1:]:
        path = os.path.realpath(os.path.expanduser(raw))
        home = os.path.realpath(os.path.expanduser("~"))
        if on and (not os.path.isdir(path) or not path.startswith(home + os.sep)):
            print(f"REFUSED {path}: only an existing folder inside your home folder")
            failed = True
            continue
        code = set_exclusion(path, on)
        ok = code == 0 and (path in excluded()) == on
        print(f"{'OK' if ok else 'FAILED'} {argv[0]} {path} (code {code})")
        failed |= not ok
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
