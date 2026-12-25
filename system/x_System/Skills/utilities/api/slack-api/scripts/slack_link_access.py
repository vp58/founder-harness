#!/usr/bin/env python3
"""Find links in a Slack draft that its recipients cannot open.

Blocks vault and mailbox references outright. A Slack permalink to a private
conversation passes only when every human member of the target conversation
is also a member of the linked one. Unverifiable links fail closed.
"""
import json
import re
from urllib import parse as urlparse, request

PRIVATE_REF_PATTERNS = (
    (re.compile(r"github\.com/your-github-user/harness", re.I), "private vault repo link"),
    (re.compile(r"obsidian://", re.I), "Obsidian link"),
    (re.compile(r"\[\[[^\]\n]+\]\]"), "vault wikilink"),
    (re.compile(r"/Users/[A-Za-z0-9_.-]+/"), "local file path"),
    (re.compile(r"\bx_System/"), "vault path"),
    (re.compile(r"mail\.google\.com/"), "mailbox-scoped Gmail link"),
)
PERMALINK = re.compile(r"https?://[a-z0-9-]+\.slack\.com/archives/([A-Z0-9]+)", re.I)


def _api(token, method, **params):
    req = request.Request(
        f"https://slack.com/api/{method}?{urlparse.urlencode(params)}",
        headers={"Authorization": f"Bearer {token}"},
    )
    with request.urlopen(req, timeout=20) as resp:
        return json.load(resp)


def _members(api, token, channel):
    found, cursor = set(), ""
    while True:
        params = {"channel": channel, "limit": 500}
        if cursor:
            params["cursor"] = cursor
        data = api(token, "conversations.members", **params)
        if not data.get("ok"):
            raise RuntimeError(data.get("error", "unknown"))
        found.update(data.get("members", []))
        cursor = (data.get("response_metadata") or {}).get("next_cursor", "")
        if not cursor:
            return found


def _is_human(api, token, user):
    data = api(token, "users.info", user=user)
    # An unreadable user counts as human, so the check fails closed.
    return not (data.get("ok") and data["user"].get("is_bot"))


def find_private_references(text):
    """Offline check: vault paths, Obsidian links, mailbox links."""
    return [
        f"{label}: {m.group(0)}"
        for pattern, label in PRIVATE_REF_PATTERNS
        for m in pattern.finditer(text)
    ]


def find_inaccessible_links(text, channel, token, api=_api):
    """Return one human-readable offender per link recipients cannot open."""
    offenders = find_private_references(text)
    linked = {c for c in PERMALINK.findall(text) if c != channel}
    target = None
    for linked_channel in sorted(linked):
        try:
            info = api(token, "conversations.info", channel=linked_channel)
            if not info.get("ok"):
                raise RuntimeError(info.get("error", "unknown"))
            chan = info["channel"]
            if not (chan.get("is_private") or chan.get("is_im") or chan.get("is_mpim")):
                continue
            if target is None:
                target = _members(api, token, channel)
            missing = target - _members(api, token, linked_channel)
            humans = [u for u in sorted(missing) if _is_human(api, token, u)]
            if humans:
                offenders.append(
                    f"private conversation {linked_channel}: "
                    f"{len(humans)} recipient(s) cannot open it"
                )
        except Exception as exc:  # noqa: BLE001  fail closed
            offenders.append(f"could not verify access to {linked_channel}: {exc}")
    return offenders
