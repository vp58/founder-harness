#!/usr/bin/env python3
"""Cross-system reconciliation for obligations whose source of truth is an app.

Policy is universal: an email invitation is only a transport notice. Once the app
that owns the relationship proves acceptance or subsequent two-way activity, the
email obligation is superseded. Provider-specific API mechanics live in adapters;
classification never keys on a sender allowlist.
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path
from urllib import parse, request

GET_SECRET = Path("__HARNESS_HOME__/x_System/Scripts/get-secret.sh")


def connection_invite_identity(subject: str, body: str) -> dict[str, str] | None:
    text = f"{subject}\n{body}"
    low = text.lower()
    invite_shape = (
        "wants to send you direct messages" in low
        or "inviting you to connect" in low
        or "invited you to connect" in low
    )
    if not invite_shape:
        return None
    provider = "slack" if ("slack connect" in low or "join.slack.com" in low) else ""
    if not provider:
        return None
    name_match = re.search(r"^(.+?)\s+wants to send you direct messages", subject, re.I)
    email_match = re.search(r"[\w.+-]+@[\w.-]+\.\w+", text)
    return {
        "kind": "external-direct-message-connection",
        "provider": provider,
        "person_name": (name_match.group(1).strip() if name_match else ""),
        "person_email": (email_match.group(0).lower() if email_match else ""),
    }


def _name_tokens(value: str) -> set[str]:
    return {
        x for x in re.findall(r"[a-z0-9]{3,}", (value or "").lower())
        if x not in {"slack", "connect", "direct", "messages"}
    }


def identity_matches(invited_name: str, slack_names: list[str]) -> bool:
    wanted = _name_tokens(invited_name)
    seen = _name_tokens(" ".join(slack_names))
    return bool(wanted) and (wanted <= seen or len(wanted & seen) >= min(2, len(wanted)))


def accepted_connection_evidence(messages: list[dict], invited_name: str) -> dict | None:
    """Return proof from Slack history. The native acceptance subtype is strongest;
    two-way DM activity is also conclusive because it is impossible pre-acceptance."""
    for msg in messages:
        if msg.get("subtype") == "slack_connect_dm_acceptance" and identity_matches(
            invited_name, [msg.get("text", "")]
        ):
            return {"kind": "accepted", "ts": str(msg.get("ts", "")), "text": msg.get("text", "")}
    users = {str(m.get("user")) for m in messages if m.get("user")}
    if len(users) >= 2:
        newest = messages[0] if messages else {}
        return {"kind": "two-way-activity", "ts": str(newest.get("ts", "")), "text": newest.get("text", "")}
    return None


def _slack_call(token: str, method: str, params: dict) -> dict:
    url = "https://slack.com/api/" + method + "?" + parse.urlencode(
        {k: v for k, v in params.items() if v is not None}
    )
    req = request.Request(url, headers={"Authorization": "Bearer " + token})
    with request.urlopen(req, timeout=30) as response:
        return json.loads(response.read())


def _paged(token: str, method: str, key: str, params: dict) -> list[dict]:
    out: list[dict] = []
    cursor = ""
    while True:
        payload = dict(params)
        payload["cursor"] = cursor or None
        data = _slack_call(token, method, payload)
        if not data.get("ok"):
            raise RuntimeError(f"Slack {method} failed: {data.get('error')}")
        out.extend(data.get(key, []))
        cursor = (data.get("response_metadata") or {}).get("next_cursor") or ""
        if not cursor:
            return out


def verify_slack_connection(identity: dict[str, str], invite_received: datetime | None) -> dict | None:
    secret = subprocess.run(
        ["bash", str(GET_SECRET), "slack-user-token"], capture_output=True, text=True, timeout=20
    )
    if secret.returncode != 0 or not secret.stdout.strip().startswith("xox"):
        raise RuntimeError("Slack user token unavailable")
    token = secret.stdout.strip()
    conversations = _paged(
        token, "conversations.list", "channels",
        {"limit": 200, "types": "im", "exclude_archived": "false"},
    )
    for channel in conversations:
        if not channel.get("is_ext_shared"):
            continue
        user_id = channel.get("user")
        if not user_id:
            continue
        info = _slack_call(token, "users.info", {"user": user_id})
        user = info.get("user") or {}
        profile = user.get("profile") or {}
        names = [user.get("name", ""), user.get("real_name", ""), profile.get("display_name", ""), profile.get("real_name", "")]
        if not identity_matches(identity.get("person_name", ""), names):
            continue
        history = _slack_call(token, "conversations.history", {"channel": channel["id"], "limit": 100})
        if not history.get("ok"):
            raise RuntimeError(f"Slack conversations.history failed: {history.get('error')}")
        evidence = accepted_connection_evidence(history.get("messages", []), identity.get("person_name", ""))
        if evidence:
            evidence.update({"provider": "slack", "channel_id": channel["id"], "person": identity.get("person_name", "")})
            return evidence
    return None


def reconcile(subject: str, body: str, received_at: datetime | None) -> dict | None:
    identity = connection_invite_identity(subject, body)
    if not identity:
        return None
    adapters = {"slack": verify_slack_connection}
    return adapters[identity["provider"]](identity, received_at)
