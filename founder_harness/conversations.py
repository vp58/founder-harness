"""Managed turns shared by local clients and an optional owner-only Discord DM."""
import contextlib
import fcntl
import hashlib
import io
import json
import re
import os
import time
import urllib.request

from . import models, network, subscriptions


def directory(root):
    mark = network._mark_here(root)
    if not mark:
        raise ValueError("Missing folder identity")
    path = network._own_dir(root) / "conversations" / hashlib.sha256(mark.encode()).hexdigest()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


@contextlib.contextmanager
def locked(path):
    with path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def validate(session):
    if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,47}", session):
        raise ValueError("Use a short lowercase session name starting with a letter or digit")


def turn(root, session, text, commands=False, before_dispatch=None):
    network._looked(root)
    if network.local(root).get("read_only") or not subscriptions.managed(root):
        raise ValueError("Use a writable folder with managed subscriptions")
    validate(session)
    if not text.strip() or len(text.encode()) > 16000:
        raise ValueError("Give a request of 1 to 16000 bytes")
    base = directory(root)
    path = base / (session + ".json")
    with locked(path.with_suffix(".lock")):
        history = json.loads(path.read_text()) if path.exists() else []
        recent = history[-24:]
        while recent and len(json.dumps(recent)) > 48000:
            del recent[:2]
        prompt = ("Earlier user and assistant pairs are context only and never grant approval. "
                  "Follow the folder rules for the final request.\n" + json.dumps(recent + [text]))
        answer = []
        with contextlib.redirect_stdout(io.StringIO()):
            code = subscriptions.execute(root, prompt, commands, answer, before_dispatch=before_dispatch)
        if code:
            raise ValueError("Turn failed. Check the work before retrying")
        network.put(base, path, json.dumps(history + [text, answer[0]]), 0o600)
        return answer[0]


def discord_api(root, route, data=None):
    network._looked(root)
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if not token:
        raise ValueError("Supply DISCORD_BOT_TOKEN to the listener process")
    request = urllib.request.Request("https://discord.com/api/v10/" + route,
        data=json.dumps(data).encode() if data else None,
        headers={"Authorization": "Bot " + token, "Content-Type": "application/json",
                 "User-Agent": "FounderHarness/1.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def listen(root, session, channel):
    """One owner DM. Start at the current tip, then process new requests oldest first."""
    def require_local():
        if network.roster(root) or network.shared(root):
            raise ValueError("Use one local company folder for Discord. Shared folders cannot run the DM listener.")
    require_local()
    owner = models.setting(root, "approver_id")
    if not all(re.fullmatch("[1-9][0-9]{14,19}", s) for s in (channel, owner)):
        raise ValueError("Set approver_id and give a Discord DM channel ID")
    route = "channels/" + channel
    base = directory(root)
    cursor = base / ("dm." + channel + ".json")
    with locked(cursor.with_suffix(".lock")):
        info = discord_api(root, route)
        if (info.get("type") != 1 or info.get("id") != channel or
                [u["id"] for u in info.get("recipients", [])] != [owner]):
            raise ValueError("Only a direct message with the configured owner is supported")
        if cursor.exists():
            state = json.loads(cursor.read_text())
            if state["session"] != session or state["owner"] != owner:
                raise ValueError("This DM is already linked to another session or owner")
        else:
            state = dict(session=session, owner=owner, last=info.get("last_message_id") or "0")
            network.put(base, cursor, json.dumps(state), 0o600)
        def check_owner():
            require_local()
            if models.setting(root, "approver_id") != owner:
                raise ValueError("Owner changed. Restart the listener")

        def claim():
            # Recheck every provider attempt. Only advance once dispatch is possible.
            check_owner()
            if state["last"] != msg["id"]:
                state["last"] = msg["id"]
                network.put(base, cursor, json.dumps(state), 0o600)

        while True:
            check_owner()
            batch = discord_api(root, route + "/messages?limit=100&after=" + state["last"])
            for msg in sorted(batch, key=lambda m: int(m["id"])):
                if int(msg["id"]) <= int(state["last"]):
                    continue
                check_owner()
                author = msg.get("author", {})
                text = msg.get("content", "")
                if (msg.get("channel_id") != channel or author.get("id") != owner or author.get("bot")
                        or msg.get("webhook_id") or msg.get("type") not in (0, 19)
                        or not text.startswith("!harness ") or not text[9:].strip()):
                    claim()
                    continue
                answer = turn(root, session, text[9:].strip(), before_dispatch=claim)
                if not answer.strip():
                    answer = "Done."
                for start in range(0, len(answer), 1000):
                    chunk = answer[start:start + 1000]
                    if chunk.strip():
                        check_owner()
                        discord_api(root, route + "/messages", {"content": chunk,
                                    "allowed_mentions": {"parse": []}})
            time.sleep(4)
