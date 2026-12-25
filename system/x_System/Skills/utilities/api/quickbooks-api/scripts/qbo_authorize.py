#!/usr/bin/env python3
"""Interactive QuickBooks authorization is unavailable through this script.

This entry point never opens a browser, listens for callbacks, loads credentials
or calls Intuit. Existing encrypted credentials are retained. Runtime refresh
uses the reviewed consumer and update-only System writer; new provisioning must
first have an approved noninteractive path. A blocked setup is not proof that an
existing QuickBooks token is invalid.
"""
import sys


def exchange_code(*_args, **_kwargs):
    raise RuntimeError("Interactive QuickBooks authorization retired; no credential or network operation")


def main():
    print("Use the attended connection: /usr/bin/python3 qbo_connect.py (run by the owner in a terminal on the computer configured for QuickBooks).", file=sys.stderr)
    return 78


if __name__ == "__main__":
    raise SystemExit(main())
