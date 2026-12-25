#!/usr/bin/env python3
"""Is there a Teams sign-in on this computer? The send script asks this before a card is shown. It never prints the sign-in."""
import graph_auth

CredentialUnavailable = graph_auth.ms.Problem


def get(account: str):
    """True when the sign-in is stored and complete, None when there is none. Fails with a plain message when it cannot be read."""
    if account != graph_auth.NAME:
        raise OSError(f"there is one Teams sign-in on this computer, called {graph_auth.NAME}")
    try:
        return True if graph_auth.ms.load_session(graph_auth.ms.SecretStore()) else None
    except graph_auth.ms.Problem as e:
        raise OSError(str(e)) from None
