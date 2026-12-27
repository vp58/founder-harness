#!/usr/bin/env python3
"""Opens things for the checker, read only. The model names what it wants, this code opens it, so any subscription
can check work and none of them gets a tool. Git checks whether a path is tracked. Working-tree reads require separate checks for symbolic links and path containment."""
from __future__ import annotations

import base64
import datetime as dt
import importlib.util
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

VAULT = Path(__file__).resolve().parents[5]
API = VAULT / "x_System/Skills/utilities/api"
LINK = re.compile(r"https?://[^\s<>)\]\"'`]+")
# Opening these can do something: they confirm, sign, pay or unsubscribe.
ACTS = re.compile(r"unsubscribe|confirm|verify|approve|accept|magic|sign[_-]?(in|url)|oauth|token=|/pay|checkout|docusign|hellosign", re.I)
LOGIN = re.compile(r"(^|\.)(hubspot\.com|attio\.com|linear\.app|app\.yourcompany\.example|yourproduct\.ai/workspace|linkedin\.com|facebook\.com|instagram\.com)$")
MENU = """open URL            a web page, Google Doc or Sheet, Gmail thread, Slack thread, Discord thread or GitHub link
gmail QUERY         search both mailboxes, Gmail search syntax: who, when, SENT or DRAFT, first lines
vault REGEX :: PATH search our tracked files, code included. PATH is optional and narrows it
file PATH :: LINE   read 220 lines of one of our files from LINE (default 1)
commits PATH        recent commits to a file or folder, or to everything when PATH is ."""


def sh(cmd: list[str], timeout: int = 45) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=VAULT, stdin=subprocess.DEVNULL, errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return "COULD NOT OPEN: it took too long"
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else f"COULD NOT OPEN: {(r.stderr or r.stdout or 'nothing there').strip()[-300:]}"


def _gmail():
    spec = importlib.util.spec_from_file_location("both_accounts", API / "gmail-api/scripts/search_both_accounts.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _body(part: dict) -> str:
    if part.get("mimeType") == "text/plain" and (part.get("body") or {}).get("data"):
        return base64.urlsafe_b64decode(part["body"]["data"] + "==").decode(errors="replace")
    return "\n".join(filter(None, (_body(p) for p in part.get("parts") or [])))


def _mail(msg: dict, size: int) -> str:
    h = {x["name"].lower(): x["value"] for x in (msg.get("payload") or {}).get("headers", [])}
    kind = "SENT" if "SENT" in msg.get("labelIds", []) else "UNSENT DRAFT" if "DRAFT" in msg.get("labelIds", []) else "received"
    when = dt.datetime.fromtimestamp(int(msg.get("internalDate", 0)) / 1000).strftime("%Y-%m-%d %H:%M ET")
    files = [p["filename"] for p in (msg.get("payload") or {}).get("parts") or [] if p.get("filename")]
    text = (_body(msg.get("payload") or {}) or msg.get("snippet", ""))[:size]
    return f"[{kind}] {when} | from {h.get('from')} | to {h.get('to')} | subject {h.get('subject')} | id {msg.get('id')}{' | files ' + ', '.join(files) if files else ''}\n{text}"


def gmail(query: str, before: float | None = None) -> str:
    g, out = _gmail(), []
    if before:
        query = f"({query}) before:{int(before)}"
    for label, _, folder in g.ACCOUNTS:
        data, err = g._read_gws(folder, "list", {"userId": "me", "q": query, "maxResults": 12})
        if err:
            out.append(f"{label}: COULD NOT OPEN: {err[:200]}")
            continue
        ids = [m["id"] for m in data.get("messages", [])]
        with ThreadPoolExecutor(4) as ex:
            got = list(ex.map(lambda i: g._read_gws(folder, "get", {"userId": "me", "id": i, "format": "full"})[0], ids))
        out.append(f"{label}: {len(ids)}{' or more' if data.get('nextPageToken') else ''} messages\n" + "\n".join(_mail(m, 350) for m in got if m))
    return "\n\n".join(out)


def _gmail_link(url: str, before: float | None) -> str:
    g, mid = _gmail(), re.search(r"([0-9a-f]{16})", url)
    if not mid:
        return "COULD NOT OPEN: no message id in the link"
    for label, email, folder in sorted(g.ACCOUNTS, key=lambda a: a[1] not in unquote(url)):
        first, err = g._read_gws(folder, "get", {"userId": "me", "id": mid.group(1), "format": "full"})
        if not first:
            continue
        # Open the whole conversation, including unsent drafts. Searching by subject can miss a draft
        # when the subject contains a "|", making a valid link appear broken.
        raw = sh([str(g.GWS_WRAPPER), label, "gmail", "users", "threads", "get", "--params",
                  json.dumps({"userId": "me", "id": first["threadId"], "format": "full"})])
        try:
            msgs = json.loads(raw[raw.index("{"):])["messages"]
        except (ValueError, KeyError):
            msgs = [first]
        msgs = sorted((m for m in msgs if m and (not before or int(m["internalDate"]) / 1000 <= before)), key=lambda m: int(m["internalDate"]))
        return f"{label} mailbox, {len(msgs)} messages in the thread\n" + "\n\n".join(_mail(m, 2500) for m in msgs[-5:])
    return "COULD NOT OPEN: not in either mailbox"


def _discord(channel: str, message: str | None, before: float | None) -> str:
    cmd = [sys.executable, str(API / "discord-api/scripts/fetch_messages.py"), "--channel-id", channel, "--limit", "40"]
    raw = sh(cmd)
    try:
        rows = json.loads(raw)
    except ValueError:
        return raw[:300]
    lines = []
    for m in reversed(rows if isinstance(rows, list) else []):
        at = ((int(m["id"]) >> 22) + 1420070400000) / 1000
        if before and at > before:
            continue
        card = " ".join(str(e.get("title") or "") + " " + str(e.get("description") or "") for e in m.get("embeds") or [])
        lines.append(f"{dt.datetime.fromtimestamp(at):%m-%d %H:%M} {(m.get('author') or {}).get('username') if isinstance(m.get('author'), dict) else m.get('author')}: {(m.get('content') or '')[:900]} {card[:900]}")
    return "\n".join(lines[-20:]) or "COULD NOT OPEN: nothing there"


def open_url(url: str, before: float | None = None, commit: str | None = None) -> str:
    u = urlparse(url)
    host = (u.hostname or "").lower()
    if host == "mail.google.com":
        return _gmail_link(url, before)
    if ACTS.search(url):
        return "NOT OPENED: opening this link could do something"
    if host in ("docs.google.com", "drive.google.com"):
        m = re.search(r"/d/([\w-]{20,})", url) or re.search(r"[?&]id=([\w-]{20,})", url)
        if not m:
            return "COULD NOT OPEN: a folder, or no file id"
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for account in ("work", "personal"):
                said = sh([sys.executable, str(API / "google-drive-api/scripts/export_file.py"), m.group(1), f"{d}/f",
                           "--mime", "text/csv" if "/spreadsheets/" in url else "text/plain", "--account", account])
                if Path(f"{d}/f").exists():
                    return ("first tab only\n" if "/spreadsheets/" in url else "") + Path(f"{d}/f").read_text(errors="replace")
        return said
    if host.endswith("slack.com") and "/archives/" in u.path:
        m = re.search(r"/archives/(\w+)(?:/p(\d{10})(\d{6}))?", u.path)
        ts = (parse_qs(u.query).get("thread_ts") or [f"{m.group(2)}.{m.group(3)}" if m and m.group(2) else ""])[0]
        return sh([sys.executable, str(API / "slack-api/scripts/slack_read.py"), "thread", "--channel", m.group(1), "--ts", ts]) if m and ts else "COULD NOT OPEN: no message in the link"
    if host.endswith("discord.com") and "/channels/" in u.path:
        p = u.path.strip("/").split("/")
        return _discord(p[2], p[3] if len(p) > 3 else None, before) if len(p) > 2 else "COULD NOT OPEN: no thread in the link"
    if host == "github.com":
        p = u.path.strip("/").split("/")
        if p[:2] == ["your-github-user", "harness"] and len(p) > 4:
            return read_file(unquote("/".join(p[4:])), 1, commit) if p[2] in ("blob", "tree") else sh(["git", "show", "--stat", "-p", p[3]])
        if len(p) > 3 and p[2] in ("pull", "commit", "issues"):
            return sh(["gh", "api", "-X", "GET", f"repos/{p[0]}/{p[1]}/{ {'pull': 'pulls', 'commit': 'commits'}.get(p[2], p[2])}/{p[3]}"])
    if LOGIN.search(host) or LOGIN.search(host + u.path):
        return "COULD NOT OPEN: it needs a sign-in this checker does not have"
    if not host or host == "localhost" or host.endswith((".local", ".ts.net", ".internal")) or re.match(r"^[\d.:\[\]]+$", host):
        return "NOT OPENED: a private address"
    return sh([sys.executable, str(Path(__file__).with_name("look.py")), url], 60)


def read_file(path: str, line: int = 1, commit: str | None = None) -> str:
    path = path.replace(str(VAULT) + "/", "").lstrip("/")
    text = sh(["git", "show", f"{commit}:{path}"]) if commit else (sh(["git", "ls-files", "--error-unmatch", "--", path]))
    if text.startswith("COULD NOT OPEN"):
        return text
    if not commit:
        text = (VAULT / path).read_text(errors="replace") if (VAULT / path).is_file() else text
    rows = text.splitlines()
    return f"{path}, {len(rows)} lines\n" + "\n".join(f"{i}: {r[:400]}" for i, r in enumerate(rows[line - 1:line + 219], line))


def look(ask: str, before: float | None = None, commit: str | None = None) -> str:
    kind, _, rest = ask.strip().partition(" ")
    main, _, extra = (x.strip() for x in rest.partition("::"))
    if kind == "open":
        return open_url(main, before, commit)
    if kind == "gmail":
        return gmail(main, before)
    if kind == "file":
        return read_file(main, int(extra) if extra.isdigit() else 1, commit)
    if kind == "vault":
        where = extra.replace(str(VAULT) + "/", "") or "."
        out = sh(["git", "grep", "-n", "-I", "-i", "-E", "-m", "6", "-e", main, *([commit] if commit else []), "--", where,
                  ":!x_System/Assistant/conversations", ":!x_System/Assistant/logs"], 40)
        return "\n".join(r[:320] for r in out.splitlines()[:45]) if "COULD NOT OPEN: nothing" not in out else "no match"
    if kind == "commits":
        return sh(["git", "log", "-12", "--format=%h %ad %s", "--date=format:%m-%d %H:%M", *([commit] if commit else []), "--", main or "."])
    return "NOT OPENED: not on the menu"


def local_facts(reply: str, commit=None) -> list[tuple[str, str]]:
    """Verify explicit vault paths without transmitting file contents or scanning the vault."""
    paths = list(dict.fromkeys(re.findall(
        r"(?<![\w./-])(?:x_System|Efforts)/[A-Za-z0-9_./-]+\.(?:py|sh|md|js|ts|yaml|json)\b", reply)))[:6]
    facts = []
    for name in paths:
        if ".." in Path(name).parts or "//" in name or name.startswith(("x_System/Assistant/logs/", "x_System/Assistant/conversations/")):
            continue
        if commit:
            exists = sh(["git", "ls-tree", "--name-only", commit, "--", name]) == name
        else:
            target = VAULT / name
            exists = (sh(["git", "ls-files", "--error-unmatch", "--", name]) == name
                      and target.is_file() and not target.is_symlink() and VAULT in target.resolve().parents)
        if exists:
            facts.append(("tracked path " + name, "Exists only. Content, behavior and deployment not verified."))
    return facts


def look_all(asks: list[str], size: int, **kw) -> list[tuple[str, str]]:
    with ThreadPoolExecutor(4) as ex:
        return list(zip(asks, (clip(x, size) for x in ex.map(lambda a: _safe(a, kw), asks))))


def _safe(ask: str, kw: dict) -> str:
    try:
        return look(ask, **kw)
    except Exception as e:  # one unreadable thing never ends a check
        return f"COULD NOT OPEN: {type(e).__name__}"


def clip(text: str, size: int) -> str:
    return text if len(text) <= size else text[:size] + f"\n(cut here, {len(text) - size} more characters)"


def links(text: str) -> list[str]:
    return list(dict.fromkeys(x.rstrip(".,;:*_") for x in LINK.findall(text)))
