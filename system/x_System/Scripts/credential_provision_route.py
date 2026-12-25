#!/usr/bin/env python3
"""Say where a credential belongs and whether it is there, without showing it.

  credential_provision_route.py <name>

Prints `stored` or `missing: ...` with the one command that fixes it.
"""
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    if len(sys.argv) != 2 or not re.fullmatch(r"[A-Za-z0-9._-]{1,200}", sys.argv[1]):
        print("usage: credential_provision_route.py <name>", file=sys.stderr)
        return 64
    name = sys.argv[1]
    if subprocess.run([str(HERE / "get-secret.sh"), name], capture_output=True, timeout=30).returncode == 0:
        print("stored")
        return 0
    print(f"missing: have the owner run  python3 {HERE / 'keychain_login_write.py'} --prompt {name}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
