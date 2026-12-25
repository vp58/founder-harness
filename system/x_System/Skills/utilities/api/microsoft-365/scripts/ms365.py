#!/usr/bin/env python3
"""Read Outlook mail and calendar, and save unsent drafts, through Microsoft Graph. It cannot send or delete.

  ms365.py signin --client-id <id> [--tenant <id>]   you run this one, in your own Terminal
  ms365.py status
  ms365.py mail list [--unread] [--since 2025-01-31] [--folder inbox]
  ms365.py mail search "from:alex invoice"
  ms365.py mail read <message id>
  ms365.py thread <message id>                       the whole conversation, oldest first
  ms365.py draft --to a@example.com --subject "Hi" --body-file note.txt
  ms365.py draft --reply <message id> [--all] --body-file note.txt
  ms365.py events list [--from 2025-01-31] [--to 2025-02-02 | --days 3]
  ms365.py event show <event id>

Add --json to any command except signin. Exit codes: 0 done, 1 failed, 2 wrong usage, 3 you need to sign in.
Standard library only. The sign-in is kept in the Keychain (on Linux, secret-tool or pass) through get-secret.sh and keychain_login_write.py.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import html
import http.client
import json
import os
import re
import secrets
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = next((p for p in Path(__file__).resolve().parents if (p / "x_System").is_dir()), None)
if ROOT is None:
    sys.exit("ms365.py must sit inside your system folder (the one that holds x_System).")
SCRIPTS = ROOT / "x_System/Scripts"
sys.path.insert(0, str(SCRIPTS))
import owner_settings as owner  # noqa: E402

LOGIN = "https://login.microsoftonline.com"
GRAPH = "https://graph.microsoft.com/v1.0"
READING = "offline_access User.Read Mail.Read Calendars.Read"
SCOPES = "offline_access User.Read Mail.ReadWrite Calendars.Read"  # with drafts, when the owner chose them. Mail.Send is left out on purpose
TEST_ENV = "MS365_TEST_BASE"  # tests only, and only a server on this computer

# One Keychain entry holds about 1,900 characters and a Microsoft sign-in can be longer, so it is stored in parts.
# The names carry a mark made from this folder's path, the same mark its scheduled jobs carry, so two system folders
# on one computer never read or replace each other's sign-in.


def part_names(root: Path) -> list[str]:
    mark = hashlib.sha256(str(root).encode()).hexdigest()[:8]
    return [f"microsoft-365-signin-{mark}-{n}" for n in range(1, 5)]


PART_NAMES = part_names(ROOT)
PART_SIZE = 1700

MAX_RETRIES = 3   # after "too many requests"
MAX_WAIT = 60     # seconds, longest single wait
TIMEOUT = 30

# Everything this script may change. Anything else is refused before it leaves the computer.
WRITES = (("POST", re.compile(r"/me/messages")),
          ("POST", re.compile(r"/me/messages/[^/]+/createReply(All)?")),
          ("PATCH", re.compile(r"/me/messages/[^/]+")))

MAIL_FIELDS = "id,conversationId,subject,from,toRecipients,ccRecipients,receivedDateTime,isRead,isDraft,hasAttachments,bodyPreview,webLink"
EVENT_FIELDS = "id,subject,start,end,isAllDay,isCancelled,location,organizer,attendees,responseStatus,onlineMeeting,webLink"

_sleep = time.sleep


class Problem(Exception):
    """A failure the owner can read. No secret ever goes in here."""

    def __init__(self, message: str, code: int = 1):
        super().__init__(message)
        self.code = code


def sign_in_needed(why: str) -> Problem:
    return Problem(f"{why} The owner needs to run this in their own Terminal:\n"
                   f"  python3 \"{Path(__file__).resolve()}\" signin", 3)


# ---------- where the sign-in is kept ----------

class SecretStore:
    """The only path to the Keychain: the package's own two scripts."""

    def __init__(self, scripts: Path = SCRIPTS):
        self.scripts = scripts

    NO_KEYCHAIN = ("There is no key store on this computer, so the sign-in has nowhere safe to live. On Linux, install "
                   "libsecret-tools (a desktop) or set up pass (a server): see \"A computer without a Keychain\" in Atlas/Reference/Secrets Management.md. "
                   "Do not keep the sign-in in a file.")

    def _run(self, cmd: list, value: str | None = None) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(cmd, input=value, capture_output=True, text=True, timeout=90)
        except (OSError, subprocess.TimeoutExpired):
            raise Problem(f"Could not run {Path(cmd[1]).name} in x_System/Scripts. Nothing was changed.") from None

    def get(self, name: str) -> str | None:
        """The value, or None when it was never stored."""
        r = self._run(["bash", str(self.scripts / "get-secret.sh"), name])
        if r.returncode == 0:
            return r.stdout.strip()
        if r.returncode == 1:
            return None
        if r.returncode == 69:
            raise Problem(self.NO_KEYCHAIN)
        if r.returncode == 65:
            raise Problem(f"Agents are not allowed to read the Microsoft sign-in: {name} is not in "
                          ".harness/secret-names.txt. Signing in adds it.", 3)
        if r.returncode == 75:
            raise Problem("The key store is locked, refused or did not answer, so the Microsoft sign-in may still be there. Unlock this computer and run it again. What it said: " + r.stderr.strip()[:300])
        raise Problem(f"The key store could not be read (get-secret.sh ended with code {r.returncode}).")

    def put(self, name: str, value: str) -> None:
        r = self._run([sys.executable, str(self.scripts / "keychain_login_write.py"), "--allow-agents", "--only-here", name], value)
        if r.returncode == 69:
            raise Problem(self.NO_KEYCHAIN)
        if r.returncode:
            raise Problem("The key store did not accept the Microsoft sign-in.")


def pack(session: dict) -> list[str]:
    """Split the sign-in into numbered parts that share a random mark, so parts of two sign-ins are never mixed."""
    text, mark = json.dumps(session, separators=(",", ":")), secrets.token_hex(4)
    chunks = [text[i:i + PART_SIZE] for i in range(0, len(text), PART_SIZE)]
    if len(chunks) > len(PART_NAMES):
        raise Problem("Microsoft returned a sign-in that is too long to store.")
    return [f"{mark}.{n}.{len(chunks)}.{c}" for n, c in enumerate(chunks, 1)]


def load_session(store) -> dict | None:
    first = store.get(PART_NAMES[0])
    if first is None:
        return None
    try:
        mark, _, total, text = first.split(".", 3)
        for n in range(2, int(total) + 1):
            m, number, count, chunk = (store.get(PART_NAMES[n - 1]) or "").split(".", 3)
            if (m, number, count) != (mark, str(n), total):
                raise ValueError
            text += chunk
        session = json.loads(text)
        session["refresh_token"], session["client_id"], session["tenant"]
        return session
    except (ValueError, KeyError, TypeError, IndexError):
        raise sign_in_needed("The stored Microsoft sign-in is incomplete.") from None


def save_session(store, session: dict) -> None:
    for name, part in zip(PART_NAMES, pack(session)):
        store.put(name, part)


@contextlib.contextmanager
def one_at_a_time():
    """Two runs must not swap the sign-in at once. Locks this script file, so no extra file is made."""
    with open(__file__, "rb") as fh:
        for _ in range(240):
            try:
                fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                _sleep(0.5)
        else:
            raise Problem("Another Microsoft 365 command is still running. Try again in a minute.")
        yield


# ---------- talking to Microsoft ----------

def base_urls() -> tuple[str, str, bool]:
    test = os.environ.get(TEST_ENV)
    if not test:
        return LOGIN, GRAPH, False
    if not re.fullmatch(r"http://(localhost|127\.0\.0\.1):\d{1,5}", test):
        raise Problem(f"{TEST_ENV} is for tests and may only point at this computer. Remove it and run again.")
    return test + "/login", test + "/graph", True


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a redirect could carry the access key to another site
        return None


_open = urllib.request.build_opener(_NoRedirect).open


def request(method: str, url: str, headers: dict, data: bytes | None, repeat_safe: bool) -> tuple[int, dict]:
    """One request, with bounded waiting. Returns (status, answer)."""
    failures = 0
    while True:
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with _open(req, timeout=TIMEOUT) as r:
                status, raw, wait = r.status, r.read(), None
        except urllib.error.HTTPError as e:
            with e:
                status, wait = e.code, e.headers.get("Retry-After")
                try:
                    raw = e.read()
                except OSError:
                    raw = b""
        except (OSError, ValueError, urllib.error.URLError, http.client.HTTPException):
            failures += 1
            if repeat_safe and failures <= MAX_RETRIES:
                _sleep(2 ** failures)
                continue
            if repeat_safe:
                raise Problem("Could not reach Microsoft. Check the internet connection and try again.") from None
            raise Problem("The connection dropped while saving the draft. Look in your Drafts folder before trying again, "
                          "it may already be there.") from None
        # 429 means Microsoft did not act on the request, so repeating it is safe. After 503 and 504 only reads repeat.
        if status == 429 or (status in (503, 504) and repeat_safe):
            failures += 1
            seconds = int(wait) if wait and wait.isdigit() else 2 ** failures
            if failures > MAX_RETRIES or seconds > MAX_WAIT:
                raise Problem(f"Microsoft is busy or limiting requests. Try again in {max(seconds, 60)} seconds.")
            _sleep(seconds)
            continue
        try:
            answer = json.loads(raw) if raw else {}
        except ValueError:
            answer = {}
        return status, answer if isinstance(answer, dict) else {}


def login_post(url: str, form: dict) -> tuple[int, dict]:
    return request("POST", url, {"Content-Type": "application/x-www-form-urlencoded"},
                urllib.parse.urlencode(form).encode(), True)


def login_error(answer: dict) -> str:
    """Microsoft's error number with its help page. Never the raw text."""
    m = re.search(r"AADSTS(\d+)", str(answer.get("error_description", "")))
    if m:
        return f"Microsoft error {m[1]}, explained at https://login.microsoftonline.com/error?code={m[1]}"
    return "Microsoft error: " + (re.sub(r"[^a-z_]", "", str(answer.get("error", "")))[:40] or "no reason given")


class Client:
    def __init__(self, store=None):
        self.login, self.graph, testing = base_urls()
        if testing and store is None:
            raise Problem(f"{TEST_ENV} is set, so the real sign-in will not be used. Remove it and run again.")
        self.testing = testing
        self.store = store or SecretStore()
        self.access = None
        self.scopes = ""

    # sign-in

    def sign_in(self, client_id: str | None, tenant: str | None, say=print, drafts: bool = False) -> str:
        if not self.testing and not (sys.stdin and sys.stdin.isatty()):
            raise Problem("Signing in is for the owner, in their own Terminal window. An agent must not run it.", 3)
        old = None
        try:
            old = load_session(self.store)
        except Problem as e:
            if e.code != 3:  # no Keychain, or a locked one: stop before the owner signs in for nothing
                raise
        client_id = client_id or (old or {}).get("client_id")
        tenant = tenant or (old or {}).get("tenant") or "common"
        if not client_id:
            raise Problem("Give the Application (client) ID: signin --client-id <id>. "
                          "x_System/Skills/_setup_guides/microsoft-365.md shows where to find it.", 2)
        if not re.fullmatch(r"[0-9a-fA-F-]{36}", client_id) or not re.fullmatch(r"[A-Za-z0-9.-]{1,120}", tenant):
            raise Problem("That client ID or tenant does not look right. Copy both from the app's Overview page.", 2)
        base = f"{self.login}/{tenant}/oauth2/v2.0"
        status, start = login_post(f"{base}/devicecode", {"client_id": client_id, "scope": SCOPES if drafts else READING})
        if status != 200 or not start.get("device_code"):
            raise Problem(f"Microsoft would not start the sign-in. {login_error(start)}")
        say(f"1. Open {start['verification_uri']}\n2. Enter the code {start['user_code']}\n"
            "3. Sign in with the account you want your agent to read.\nWaiting for you...")
        sys.stdout.flush()
        wait, left = int(start.get("interval", 5)), int(start.get("expires_in", 900))
        while left > 0:
            _sleep(wait)
            left -= wait
            status, answer = login_post(f"{base}/token", {
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                "client_id": client_id, "device_code": start["device_code"]})
            if status == 200:
                break
            error = answer.get("error")
            if error == "slow_down":
                wait += 5
            elif error in ("authorization_declined", "access_denied"):
                raise Problem("The sign-in was declined. Nothing was stored.")
            elif error == "expired_token":
                left = 0
            elif error != "authorization_pending":
                hint = (" In the app's Authentication settings, check that \"Allow public client flows\" is on."
                        if error in ("invalid_client", "unauthorized_client") else "")
                raise Problem(f"The sign-in did not work. {login_error(answer)}.{hint}")
        else:
            raise Problem("The code ran out before the sign-in finished. Run signin again.")
        if not answer.get("refresh_token"):
            raise Problem("Microsoft did not allow a lasting sign-in, so nothing was stored. Ask your Microsoft admin.")
        self.access, self.scopes = answer.get("access_token"), answer.get("scope", "")
        with one_at_a_time():
            new = {"client_id": client_id, "tenant": tenant, "refresh_token": answer["refresh_token"], "drafts": drafts}
            try:
                old = load_session(self.store)
            except Problem:      # there is nothing usable to go back to
                old = None
            if old is None:
                save_session(self.store, new)
            elif not self._replace(old, new):
                raise Problem("The new sign-in could not be stored, so it does not count. Run signin again.")
        return self.get("/me", {"$select": "displayName,mail,userPrincipalName"}).get("userPrincipalName", "")

    def refresh(self) -> None:
        with one_at_a_time():
            session = load_session(self.store)
            if session is None:
                raise sign_in_needed("Microsoft 365 is not connected yet.")
            status, answer = login_post(f"{self.login}/{session['tenant']}/oauth2/v2.0/token", {
                "grant_type": "refresh_token", "client_id": session["client_id"],
                "refresh_token": session["refresh_token"], "scope": SCOPES if session.get("drafts", True) else READING})
            if status != 200 or not answer.get("access_token"):
                if answer.get("error") in ("invalid_grant", "interaction_required", "consent_required"):
                    raise sign_in_needed(f"The Microsoft sign-in has ended. {login_error(answer)}.")
                raise Problem(f"Microsoft did not renew the sign-in. {login_error(answer)}")
            self.access, self.scopes = answer["access_token"], answer.get("scope", "")
            new = answer.get("refresh_token")
            if new and new != session["refresh_token"]:
                self._replace(session, {**session, "refresh_token": new})

    def _replace(self, old: dict, new: dict) -> bool:
        """Store the new sign-in. If that fails, put the old one back: Microsoft still accepts it. True when the new one is stored."""
        for session in (new, new, old):
            try:
                save_session(self.store, session)
            except Problem:
                continue
            if session is old:
                print("Note: the new Microsoft sign-in could not be stored, so the previous one was kept.", file=sys.stderr)
            return session is new
        print("Warning: the Microsoft sign-in could not be stored. You may have to sign in again.", file=sys.stderr)
        return False

    # Graph

    def call(self, method: str, url: str, body: dict | None = None, text_body: bool = False) -> dict:
        path = url.removeprefix(self.graph)
        if path == url or not path.startswith("/"):
            raise Problem("Microsoft's answer pointed to an unexpected address, so it was not followed.")
        if method != "GET" and not any(m == method and p.fullmatch(path) for m, p in WRITES):
            raise Problem("This script only reads and saves drafts. That request was refused.")
        for attempt in (1, 2):
            if not self.access:
                self.refresh()
            headers = {"Authorization": f"Bearer {self.access}", "Accept": "application/json"}
            if text_body:
                headers["Prefer"] = 'outlook.body-content-type="text"'
            data = None
            if method != "GET":
                data = json.dumps(body or {}).encode()
                headers["Content-Type"] = "application/json"
            status, answer = request(method, url, headers, data, method != "POST")
            if status == 401 and attempt == 1:
                self.access = None
                continue
            break
        if 200 <= status < 300:
            return answer
        if status == 401:
            raise sign_in_needed("Microsoft did not accept the sign-in.")
        if status == 403:
            raise Problem("Microsoft refused: this account or your admin has not allowed that access. "
                          "Run status to see what is allowed.")
        if status == 404:
            raise Problem("Not found. An id changes when an item moves to another folder, so list or search again. "
                          "If nothing at all is found, this account may have no Outlook mailbox.")
        error = answer.get("error") if isinstance(answer.get("error"), dict) else {}
        reason = f"{error.get('code', '')} {error.get('message', '')}".strip()[:300]
        raise Problem(f"Microsoft answered with error {status}. {reason}")

    def get(self, path: str, query: dict | None = None, text_body: bool = False) -> dict:
        tail = "?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote) if query else ""
        return self.call("GET", self.graph + path + tail, text_body=text_body)

    def pages(self, path: str, query: dict, limit: int, text_body: bool = False) -> tuple[list, bool]:
        """Up to `limit` items, following Microsoft's next-page links. Second value: True when more exist."""
        answer = self.get(path, {**query, "$top": min(limit, 50)}, text_body)
        items = list(answer.get("value", []))
        link = answer.get("@odata.nextLink")
        while link and len(items) < limit:
            answer = self.call("GET", link, text_body=text_body)
            items += answer.get("value", [])
            following = answer.get("@odata.nextLink")
            if following == link:
                raise Problem("Microsoft kept returning the same page, so the list is incomplete.")
            link = following
        return items[:limit], bool(link) or len(items) > limit


# ---------- times, in the owner's zone ----------

def zone() -> ZoneInfo:
    name = owner.time_zone()
    try:
        return ZoneInfo(name)
    except Exception:
        raise Problem(f"The time zone '{name}' is not known. Set time_zone in x_System/Assistant/owner.yaml, "
                      "for example Europe/Paris.") from None


def local(stamp: str | None) -> str:
    """Microsoft sends UTC when no zone is asked for. Show the owner's zone."""
    if not stamp:
        return ""
    when = dt.datetime.fromisoformat(stamp[:19]).replace(tzinfo=dt.timezone.utc)
    return when.astimezone(zone()).isoformat(timespec="minutes")


def moment(text: str, end_of_day: bool = False) -> dt.datetime:
    """A date or a date and time typed by the owner, read in the owner's zone unless it carries an offset."""
    try:
        when = dt.datetime.fromisoformat(re.sub(r"[zZ]$", "+00:00", text))
    except ValueError:
        raise Problem(f"'{text}' is not a date. Use 2025-01-31 or 2025-01-31T09:00.", 2) from None
    if end_of_day and len(text) <= 10:
        when += dt.timedelta(days=1)
    return when if when.tzinfo else when.replace(tzinfo=zone())


# ---------- shaping answers ----------

def person(entry: dict | None) -> str:
    e = (entry or {}).get("emailAddress") or {}
    name, address = e.get("name") or "", e.get("address") or ""
    return f"{name} <{address}>" if name and name != address else address


# Whoever reads a sign-in code or a password reset can become the owner, so the words of such mail stop here.
_GAP = r"[\s_\-]+"
SIGN_IN_MAIL = re.compile("|".join((
    rf"\b(?:verification|security|sign{_GAP}?in|log{_GAP}?in|access|confirmation|authentication|authori[sz]ation|one{_GAP}time|single{_GAP}use|2fa|mfa|two{_GAP}(?:factor|step)){_GAP}(?:pass)?(?:code|pin|password|link)\b",
    r"\b(?:passcode|otp|one[\s-]time[\s-]pin)\b", rf"\bmagic{_GAP}link\b",
    rf"\b(?:reset|recover|forgot(?:ten)?|change){_GAP}(?:(?:your|the|my|a|account){_GAP})*password", rf"\bpassword{_GAP}(?:reset|recovery)\b", rf"\btemporary{_GAP}password\b",
    r"\bcode\s+(?:de\s+(?:v[ée]rification|s[ée]curit[ée]|connexion|confirmation|validation)|d['’]\s?(?:acc[èe]s|authentification|identification|activation)|(?:[àa]\s+)?usage\s+unique)",
    r"\bmot\s+de\s+passe\s+(?:oubli[ée]|temporaire|provisoire|[àa]\s+usage\s+unique)", r"\br[ée]initialis\w+\s+(?:\w+\s+){0,3}mot\s+de\s+passe",
    r"\b(?:your|votre|ton|voici)\b[^\n.]{0,40}\bcode\b[^\n]{0,30}?\b\d[\d \-]{2,8}\d\b", r"\b\d[\d \-]{2,8}\d\b[^\n.]{0,20}\b(?:is|est)\s+(?:your|votre|ton)\b[^\n.]{0,40}\bcode\b",
    r"\b(?:enter|use|type|saisissez|entrez|utilisez|tapez)\b[^\n.]{0,25}\b\d{4,8}\b", rf"\bsign{_GAP}in{_GAP}to{_GAP}your\b", r"\bnew sign[\s-]in\b",
    r"\bcode\s*(?::|is|est)\s*\d{4,8}\b")), re.I)
HIDDEN = "This looks like a sign-in code or a password reset, so its words are not shown. The owner opens it in Outlook."


def carries_a_code(*parts) -> bool:
    return bool(SIGN_IN_MAIL.search(unicodedata.normalize("NFKC", "\n".join(p or "" for p in parts))))


def message(m: dict, full: bool = False) -> dict:
    if carries_a_code(m.get("subject"), m.get("bodyPreview"), (m.get("body") or {}).get("content")):
        return {"id": m.get("id"), "from": person(m.get("from")), "received": local(m.get("receivedDateTime")), "unread": m.get("isRead") is False, "hidden": HIDDEN}
    out = {"id": m.get("id"), "conversation_id": m.get("conversationId"), "subject": m.get("subject") or "(no subject)",
           "from": person(m.get("from")), "to": [person(p) for p in m.get("toRecipients") or []],
           "cc": [person(p) for p in m.get("ccRecipients") or []], "received": local(m.get("receivedDateTime")),
           "unread": m.get("isRead") is False, "draft": bool(m.get("isDraft")),
           "attachments": bool(m.get("hasAttachments")), "link": m.get("webLink")}
    out["body" if full else "preview"] = (m.get("body") or {}).get("content", "") if full else m.get("bodyPreview", "")
    return out


def event(e: dict, full: bool = False) -> dict:
    # An all-day event is a date, not a moment. Shifting it to another zone would move it to the wrong day.
    day = bool(e.get("isAllDay"))
    start, end = ((e.get(k) or {}).get("dateTime") or "" for k in ("start", "end"))
    out = {"id": e.get("id"), "subject": e.get("subject") or "(no subject)", "all_day": day,
           "start": start[:10] if day else local(start), "end": end[:10] if day else local(end),
           "cancelled": bool(e.get("isCancelled")), "location": (e.get("location") or {}).get("displayName", ""),
           "organizer": person(e.get("organizer")), "my_response": (e.get("responseStatus") or {}).get("response", ""),
           "attendees": [{"who": person(a), "response": (a.get("status") or {}).get("response", "")}
                         for a in e.get("attendees") or []],
           "meeting_link": (e.get("onlineMeeting") or {}).get("joinUrl", ""), "link": e.get("webLink")}
    if full:
        out["body"] = (e.get("body") or {}).get("content", "")
    return out


# ---------- commands ----------

def item_path(kind: str, item_id: str) -> str:
    return f"/me/{kind}/{urllib.parse.quote(item_id, safe='')}"


def cmd_signin(c: Client, a) -> dict:
    drafts = a.allow == "drafts"
    who = c.sign_in(a.client_id, a.tenant, drafts=drafts)
    return {"signed_in_as": who, "next": "Your agent can now read mail and calendar" + (", and save drafts. It cannot send." if drafts else ". To let it save drafts too, run signin --allow drafts.")}


def cmd_status(c: Client, a) -> dict:
    me = c.get("/me", {"$select": "displayName,mail,userPrincipalName"})
    have = {s.rsplit("/", 1)[-1].lower() for s in c.scopes.split()}
    if "mail.readwrite" in have:
        have.add("mail.read")
    missing = [s for s in READING.split() if s != "offline_access" and s.lower() not in have]
    return {"signed_in_as": me.get("mail") or me.get("userPrincipalName"), "name": me.get("displayName"),
            "allowed": c.scopes, "missing": missing, "drafts": "on" if "mail.readwrite" in have else "off, the owner turns them on with signin --allow drafts", "time_zone": str(zone()), "sending": "off, there is no send command"}


def cmd_mail_list(c: Client, a) -> dict:
    query = {"$select": MAIL_FIELDS, "$orderby": "receivedDateTime desc"}
    if a.unread or a.since:
        # Microsoft wants the sorted field first in the filter, so an unread-only list names an early date.
        since = moment(a.since).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if a.since else "1970-01-01T00:00:00Z"
        query["$filter"] = f"receivedDateTime ge {since}" + (" and isRead eq false" if a.unread else "")
    items, more = c.pages(item_path("mailFolders", a.folder) + "/messages", query, a.limit)
    return {"items": [message(m) for m in items], "more": more}


def cmd_mail_search(c: Client, a) -> dict:
    words = a.query.replace("\\", "\\\\").replace('"', '\\"')
    items, more = c.pages("/me/messages", {"$search": f'"{words}"', "$select": MAIL_FIELDS}, a.limit)
    return {"items": [message(m) for m in items], "more": more}


def cmd_mail_read(c: Client, a) -> dict:
    return message(c.get(item_path("messages", a.id), {"$select": MAIL_FIELDS + ",body"}, True), True)


def cmd_thread(c: Client, a) -> dict:
    conversation = c.get(item_path("messages", a.id), {"$select": "conversationId"}).get("conversationId")
    if not conversation:
        raise Problem("Microsoft gave no conversation for that message.")
    quoted = conversation.replace("'", "''")
    items, more = c.pages("/me/messages", {"$filter": f"conversationId eq '{quoted}'", "$select": MAIL_FIELDS + ",body"}, a.limit, True)
    items.sort(key=lambda m: m.get("receivedDateTime") or "")
    return {"items": [message(m, True) for m in items], "more": more}


def read_body(a) -> str:
    if a.body is not None:
        text = a.body
    else:
        try:
            text = sys.stdin.read() if a.body_file == "-" else Path(a.body_file).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            raise Problem(f"Could not read {a.body_file} as text.", 2) from None
    if not text.strip():
        raise Problem("The draft has no text.", 2)
    return text.strip("\n")


def no_keys(text: str) -> None:
    """A draft leaves this computer the moment it is saved, so a password or key in it stops here."""
    try:
        import secret_scan
        found = [h[0] for h in secret_scan.hits(text) if not h[0].startswith("Unsubscribe")]
    except Exception:
        raise Problem("The check for passwords and keys (x_System/Scripts/secret_scan.py) could not run, so nothing was saved.") from None
    if found:
        raise Problem(f"The draft holds what looks like a key or password ({found[0]}), so nothing was saved. Take it out and try again.")


def cmd_draft(c: Client, a) -> dict:
    if (load_session(c.store) or {}).get("drafts") is False:
        raise Problem("Drafts are off for this account on this computer, so nothing was saved. Show the owner the text. To allow drafts, the owner runs: ms365.py signin --allow drafts", 3)
    text = read_body(a)
    no_keys(f"{a.subject or ''}\n{text}")
    if a.reply:
        if a.to or a.cc or a.bcc or a.subject:
            raise Problem("A reply keeps the people and subject of the message it answers. Change them in Outlook.", 2)
        made = c.call("POST", c.graph + item_path("messages", a.reply) + ("/createReplyAll" if a.all else "/createReply"))
        body = made.get("body") or {}
        quoted = body.get("content") or ""
        if (body.get("contentType") or "").lower() == "text":
            new = {"contentType": "Text", "content": f"{text}\n\n{quoted}"}
        else:
            block = "<div>" + html.escape(text, quote=False).replace("\n", "<br>\n") + "</div><br>\n"
            tag = re.search(r"<body[^>]*>", quoted, re.I)
            at = tag.end() if tag else 0
            new = {"contentType": "HTML", "content": quoted[:at] + block + quoted[at:]}
        try:
            c.call("PATCH", c.graph + item_path("messages", made["id"]), {"body": new})
        except Problem as e:
            raise Problem(f"An empty reply was saved in Drafts, but your text could not be added. {e}", e.code) from None
    else:
        if a.all:
            raise Problem("--all goes with --reply.", 2)
        if not a.to or not a.subject:
            raise Problem("A new draft needs --to and --subject. To answer a message use --reply <message id>.", 2)
        people = {k: [{"emailAddress": {"address": x.strip()}} for x in ",".join(v or []).split(",") if x.strip()]
                  for k, v in (("toRecipients", a.to), ("ccRecipients", a.cc), ("bccRecipients", a.bcc))}
        made = c.call("POST", f"{c.graph}/me/messages", {"subject": a.subject, "body": {"contentType": "Text", "content": text}, **people})
    return {"draft_saved": True, "sent": False, "id": made.get("id"), "subject": None if carries_a_code(made.get("subject")) else made.get("subject"),
            "to": [person(p) for p in made.get("toRecipients") or []], "cc": [person(p) for p in made.get("ccRecipients") or []],
            "link": made.get("webLink")}


def cmd_events_list(c: Client, a) -> dict:
    start = moment(a.start) if a.start else dt.datetime.now(zone()).replace(hour=0, minute=0, second=0, microsecond=0)
    end = moment(a.end, True) if a.end else start + dt.timedelta(days=a.days)
    if end <= start:
        raise Problem("The end is not after the start.", 2)
    items, more = c.pages("/me/calendarView", {"startDateTime": start.isoformat(), "endDateTime": end.isoformat(),
                                               "$select": EVENT_FIELDS, "$orderby": "start/dateTime"}, a.limit)
    return {"from": start.isoformat(timespec="minutes"), "to": end.isoformat(timespec="minutes"),
            "items": [event(e) for e in items], "more": more}


def cmd_event_show(c: Client, a) -> dict:
    return event(c.get(item_path("events", a.id), {"$select": EVENT_FIELDS + ",body"}, True), True)


# ---------- output ----------

def show(result: dict) -> str:
    lines = []

    def add(d: dict):
        for key, value in d.items():
            if value in (None, "", [], False) and key not in ("sent",) or key == "conversation_id":
                continue
            if isinstance(value, list):
                value = ", ".join(f"{v['who']} ({v['response']})" if isinstance(v, dict) else str(v) for v in value)
            value = {True: "yes", False: "no"}.get(value, value) if isinstance(value, bool) else value
            lines.append(f"\n{value}" if key == "body" else f"{key.replace('_', ' ')}: {value}")

    add({k: v for k, v in result.items() if k not in ("items", "more")})
    if "items" in result:
        for item in result["items"]:
            lines.append("")
            add(item)
        lines.append(f"\n{len(result['items'])} shown." + (" There are more, raise --limit to see them." if result["more"] else ""))
    # Mail is written by strangers. Drop control characters that could rewrite the terminal.
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", "\n".join(lines)).strip("\n")


def positive(text: str) -> int:
    n = int(text)
    if not 1 <= n <= 20000:
        raise argparse.ArgumentTypeError("use a number from 1 to 20000")
    return n


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ms365.py", description="Outlook mail and calendar. Reads and saves drafts. Cannot send.")
    out = argparse.ArgumentParser(add_help=False)
    out.add_argument("--json", action="store_true", help="answer as JSON")
    many = argparse.ArgumentParser(add_help=False)
    many.add_argument("--limit", type=positive, default=25, help="most items to return (default 25)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("signin", help="connect your account; the owner runs this in Terminal")
    s.add_argument("--client-id", help="Application (client) ID; remembered after the first time")
    s.add_argument("--tenant", help="Directory (tenant) ID; default common")
    s.add_argument("--allow", choices=["drafts"], help="also let agents save drafts; without it they only read")
    s.set_defaults(run=cmd_signin, json=False)
    sub.add_parser("status", parents=[out], help="who is signed in and what is allowed").set_defaults(run=cmd_status)

    mail = sub.add_parser("mail", help="list, search or read mail").add_subparsers(dest="action", required=True)
    s = mail.add_parser("list", parents=[out, many])
    s.add_argument("--folder", default="inbox", help="inbox, sentitems, drafts, archive, or a folder id")
    s.add_argument("--unread", action="store_true")
    s.add_argument("--since", help="2025-01-31 or 2025-01-31T09:00")
    s.set_defaults(run=cmd_mail_list)
    s = mail.add_parser("search", parents=[out, many])
    s.add_argument("query", help='words, or from: to: subject: received:, for example "from:alex invoice"')
    s.set_defaults(run=cmd_mail_search)
    s = mail.add_parser("read", parents=[out])
    s.add_argument("id")
    s.set_defaults(run=cmd_mail_read)

    s = sub.add_parser("thread", parents=[out, many], help="every message in a conversation")
    s.add_argument("id", help="id of any message in it")
    s.set_defaults(run=cmd_thread)

    s = sub.add_parser("draft", parents=[out], help="save an unsent draft")
    s.add_argument("--to", action="append", help="address; repeat it or separate with commas")
    s.add_argument("--cc", action="append")
    s.add_argument("--bcc", action="append")
    s.add_argument("--subject")
    s.add_argument("--reply", metavar="ID", help="answer this message")
    s.add_argument("--all", action="store_true", help="with --reply, answer everyone")
    text = s.add_mutually_exclusive_group(required=True)
    text.add_argument("--body")
    text.add_argument("--body-file", help="a text file, or - for standard input")
    s.set_defaults(run=cmd_draft)

    s = sub.add_parser("events", help="calendar in a time range").add_subparsers(dest="action", required=True).add_parser("list", parents=[out, many])
    s.add_argument("--from", dest="start", help="default: today")
    end = s.add_mutually_exclusive_group()
    end.add_argument("--to", dest="end", help="a date includes that whole day")
    end.add_argument("--days", type=positive, default=1, help="days from the start (default 1)")
    s.set_defaults(run=cmd_events_list)
    s = sub.add_parser("event", help="one event").add_subparsers(dest="action", required=True).add_parser("show", parents=[out])
    s.add_argument("id")
    s.set_defaults(run=cmd_event_show)
    return p


def main(argv: list | None = None, store=None) -> int:
    a = parser().parse_args(argv)
    try:
        result = a.run(Client(store), a)
    except Problem as e:
        print(f"error: {e}", file=sys.stderr)
        return e.code
    except KeyboardInterrupt:
        print("Stopped.", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=1, ensure_ascii=False) if a.json else show(result))
    if a.run is cmd_status and result["missing"]:      # signed in, and still not able to do the work
        print(f"error: the sign-in works, but Microsoft did not give it: {', '.join(result['missing'])}. The owner adds these to the app and runs signin again.", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
