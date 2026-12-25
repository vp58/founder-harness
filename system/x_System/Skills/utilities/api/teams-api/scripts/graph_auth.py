#!/usr/bin/env python3
"""Sign in to Microsoft Teams as the owner, and make the few requests this skill needs.

  graph_auth.py signin --client-id <id> --tenant <id> [--posting]   you run this one, in your own Terminal
  graph_auth.py status                                               who is signed in and what is allowed

Reading is all it asks for. --posting adds permission to post in channels, for posts the owner approves one by one.
The sign-in is kept in the computer's key store, never in a file, apart from the Outlook sign-in.
Built on the microsoft-365 skill's script: same storage, same limits on waiting, no redirects.
Exit codes: 0 done, 1 failed, 2 wrong usage, 3 you need to sign in.
"""
import argparse
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[2] / "microsoft-365/scripts/ms365.py"
_spec = importlib.util.spec_from_file_location("ms365_for_teams", BASE)
ms = importlib.util.module_from_spec(_spec)      # a copy of its own, so nothing set here reaches the Outlook script
_spec.loader.exec_module(ms)

READ = "offline_access User.Read Team.ReadBasic.All Channel.ReadBasic.All ChannelMessage.Read.All Chat.Read"
POST = "ChannelMessage.Send"
GIVEN = "https://graph.microsoft.com/.default offline_access"      # renew with what the owner allowed, never more
NAME = "microsoft-teams-signin"      # what request_approval.py and the send script call this sign-in
REFRESH_ACCOUNT = os.environ.get("MS_GRAPH_REFRESH_ACCOUNT") or NAME
TENANT_ID = os.environ.get("MS_GRAPH_TENANT_ID", "")
# Everything but reading that may leave this computer: a search, and a post or reply in a channel.
ms.WRITES = (("POST", re.compile(r"/search/query")),
             ("POST", re.compile(r"/teams/[^/?]+/channels/[^/?]+/messages(/[^/?]+/replies)?")))
ms.PART_NAMES = [n.replace("microsoft-365-signin", NAME) for n in ms.PART_NAMES]
ms.__file__ = __file__      # the sign-in advice names this script, and the lock is on this file

_last = {"status": 0}
_request = ms.request


def _watched(*args, **kwargs):
    _last["status"] = 0
    answer = _request(*args, **kwargs)
    _last["status"] = answer[0]
    return answer


ms.request = _watched


class GraphError(SystemExit):
    """A request that failed. It ends a script with a plain message, and a loop can catch it for one item."""

    def __init__(self, message: str, status: int = 0):
        self.status = status
        super().__init__(message)


class Client(ms.Client):
    def sign_in(self, client_id, tenant, posting=False, say=print):
        ms.SCOPES = ms.READING = READ + (" " + POST if posting else "")
        return super().sign_in(client_id, tenant, say)

    def refresh(self):
        asked, named = os.environ.get("MS_GRAPH_REFRESH_ACCOUNT") or NAME, os.environ.get("MS_GRAPH_TENANT_ID")
        if asked != NAME:
            raise ms.Problem(f"There is one Teams sign-in on this computer, called {NAME}, not {asked}. Nothing was sent or read.")
        session = ms.load_session(self.store)
        if named and session and session["tenant"].lower() != named.lower():
            raise ms.Problem("The Teams sign-in belongs to another company than the one named. Nothing was sent or read.")
        ms.SCOPES = ms.READING = GIVEN      # the Outlook script picks one of the two
        super().refresh()


_client = None


def client() -> Client:
    global _client
    _client = _client or Client()
    return _client


def get_access_token() -> str:
    try:
        c = client()
        c.refresh()
        return c.access
    except ms.Problem as e:
        raise GraphError(f"error: {e}") from None


def _req(method: str, path: str, token: str, payload: dict | None = None) -> dict:
    c = client()
    url = path if "://" in path else c.graph + path
    if not url.startswith(c.graph + "/"):
        raise GraphError("Refused: that address is not Microsoft Graph, so the sign-in was not sent.")
    if method != "GET" and not any(m == method and p.fullmatch(url[len(c.graph):]) for m, p in ms.WRITES):
        raise GraphError("Refused: this skill reads Teams and posts approved messages. It changes nothing else.")
    _last["status"] = 0
    try:
        c.access = token or c.access
        return c.call(method, url, payload)
    except ms.Problem as e:
        status = _last["status"]
        if method == "POST" and not status and "dropped" in str(e):
            raise GraphError("The connection dropped. The message may be in the channel already: read the channel before trying again.") from None
        said = {403: "Microsoft refused (403): this account is not in that team or channel, or the permission was not given. Run graph_auth.py status.",
                404: "Not found (404). Look the team and channel up again with list_teams.py --channels."}.get(status, f"error: {e}")
        raise GraphError(said, status) from None


def _with(path: str, params: dict | None) -> str:
    return path + ("&" if "?" in path else "?") + ms.urllib.parse.urlencode(params) if params else path


def graph_get(path, token=None, params=None):
    return _req("GET", _with(path, params), token or get_access_token())


def graph_post(path, payload, token=None):
    return _req("POST", path, token or get_access_token(), payload)


def graph_all(path, token=None, params=None, cap=2000):
    """Up to cap items, following the next-page links."""
    token = token or get_access_token()
    page = graph_get(path, token, params)
    out = list(page.get("value", []))
    while (link := page.get("@odata.nextLink")) and len(out) < cap:
        page = _req("GET", link, token)
        if page.get("@odata.nextLink") == link:
            raise GraphError("Microsoft kept returning the same page, so the list is incomplete.")
        out += page.get("value", [])
    return out[:cap]


def main(argv=None, store=None) -> int:
    global _client
    p = argparse.ArgumentParser(prog="graph_auth.py", description="Microsoft Teams sign-in.")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("signin", aliases=["login"], help="connect your account; the owner runs this in Terminal")
    s.add_argument("--client-id")
    s.add_argument("--tenant")
    s.add_argument("--posting", action="store_true", help="also allow posting in channels, after your yes to each post")
    sub.add_parser("status", aliases=["whoami"], help="who is signed in and what is allowed")
    a = p.parse_args(argv)
    try:
        _client = Client(store) if store else client()
        if a.command in ("signin", "login"):
            print(f"Signed in as {_client.sign_in(a.client_id, a.tenant, a.posting)}. "
                  + ("Posts still need your yes, one by one." if a.posting else "This sign-in can read Teams and cannot post."))
            return 0
        _client.refresh()
        me = _client.get("/me", {"$select": "displayName,mail,userPrincipalName"})
    except ms.Problem as e:
        print(f"error: {e}", file=sys.stderr)
        return e.code
    have = {x.rsplit("/", 1)[-1].lower() for x in _client.scopes.split()}
    print(json.dumps({"signed_in_as": me.get("userPrincipalName"), "name": me.get("displayName"), "allowed": sorted(have),
                      "missing": [x for x in READ.split() if x != "offline_access" and x.lower() not in have],
                      "posting": "on, each post needs the owner's yes" if POST.lower() in have else "off"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
