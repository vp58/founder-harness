#!/usr/bin/env python3
"""Does the Search Console and Analytics sign-in work? Looks only. The owner signs in with google-setup/setup.py seo."""
from seo_credentials import CredentialError, load_credentials

SCOPES = ["https://www.googleapis.com/auth/analytics.readonly", "https://www.googleapis.com/auth/webmasters.readonly"]


def main():
    try:
        load_credentials(SCOPES)
    except CredentialError as exc:
        print(exc)
        return 1
    print("The sign-in works.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
